"""Dual-control supplier account changes. No bank contact or payment is made."""

from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from .db import User, audit, cfg, engine, row, rows, sql, user
from .extract import norm
from .finance import iban_valid
from .invoices import lock

router = APIRouter()


def allowed(u):
    if not cfg.financial_mode(demo=u.demo):
        raise HTTPException(
            403, "Bank changes are available only in the private financial pilot."
        )


@router.get("/bank-changes")
def list_changes(u: User = Depends(user)):
    allowed(u)
    u.require("admin", "approver")
    with engine.begin() as c:
        return rows(
            c,
            "SELECT id,supplier,old_iban,new_iban,requested_by,request_reason,created_at,status,decided_by,decision_reason,decided_at FROM supplier_bank_changes WHERE organization_id=:o ORDER BY created_at DESC LIMIT 100",
            o=u.org,
        )


class RequestChange(BaseModel):
    supplier: str = Field(min_length=1, max_length=250)
    iban: str = Field(min_length=1, max_length=100)
    reason: str = Field(min_length=10, max_length=1500)


@router.post("/bank-changes", status_code=201)
def request_change(body: RequestChange, u: User = Depends(user)):
    allowed(u)
    u.require("admin")
    new_iban = norm("iban", body.iban)
    if not iban_valid(new_iban) or len(body.reason.strip()) < 10:
        raise HTTPException(
            422, "Include a valid IBAN and a specific change request reference."
        )
    with engine.begin() as c:
        lock(c, u.org)
        supplier = row(
            c,
            "SELECT iban FROM suppliers WHERE organization_id=:o AND name=:s",
            o=u.org,
            s=body.supplier,
        )
        if not supplier:
            raise HTTPException(404, "Supplier not found.")
        if norm("iban", supplier["iban"]) == new_iban:
            raise HTTPException(422, "This is already the supplier bank account.")
        if row(
            c,
            "SELECT id FROM supplier_bank_changes WHERE organization_id=:o AND supplier=:s AND status='pending'",
            o=u.org,
            s=body.supplier,
        ):
            raise HTTPException(409, "Resolve the existing pending bank change first.")
        i = uuid4()
        sql(
            c,
            "INSERT INTO supplier_bank_changes(organization_id,id,supplier,old_iban,new_iban,requested_by,request_reason) VALUES(:o,:i,:s,:old,:new,:actor,:reason)",
            o=u.org,
            i=i,
            s=body.supplier,
            old=supplier["iban"],
            new=new_iban,
            actor=u.actor,
            reason=body.reason.strip(),
        )
        audit(
            c,
            u,
            "Bank change requested",
            new={
                "id": str(i),
                "supplier": body.supplier,
                "old_iban": supplier["iban"],
                "new_iban": new_iban,
            },
            reason=body.reason.strip(),
        )
        return {"id": i, "status": "pending"}


class Resolve(BaseModel):
    approve: bool
    reason: str = Field(min_length=10, max_length=1500)
    verified_independently: bool = False


@router.post("/bank-changes/{i}/decision")
def decide_change(i: UUID, body: Resolve, u: User = Depends(user)):
    allowed(u)
    u.require("approver")
    if len(body.reason.strip()) < 10 or (
        body.approve and not body.verified_independently
    ):
        raise HTTPException(
            422,
            "Record independent verification via an established supplier contact or reject the request.",
        )
    with engine.begin() as c:
        lock(c, u.org)
        request = row(
            c,
            "SELECT * FROM supplier_bank_changes WHERE organization_id=:o AND id=:i",
            o=u.org,
            i=i,
        )
        if not request:
            raise HTTPException(404, "Bank change not found.")
        if request["status"] != "pending":
            raise HTTPException(409, "Bank change has already been decided.")
        if request["requested_by"] == u.actor:
            raise HTTPException(403, "An independent approver is required.")
        if body.approve:
            supplier = row(
                c,
                "SELECT iban FROM suppliers WHERE organization_id=:o AND name=:s",
                o=u.org,
                s=request["supplier"],
            )
            if not supplier or supplier["iban"] != request["old_iban"]:
                raise HTTPException(
                    409, "Supplier master changed. Reject and raise a current request."
                )
            sql(
                c,
                "UPDATE suppliers SET iban=:iban WHERE organization_id=:o AND name=:s",
                o=u.org,
                s=request["supplier"],
                iban=request["new_iban"],
            )
        status = "approved" if body.approve else "rejected"
        sql(
            c,
            "UPDATE supplier_bank_changes SET status=:status,decided_by=:actor,decision_reason=:reason,decided_at=now() WHERE organization_id=:o AND id=:i",
            status=status,
            actor=u.actor,
            reason=body.reason.strip(),
            o=u.org,
            i=i,
        )
        audit(
            c,
            u,
            "Bank change " + status,
            old={"id": str(i), "iban": request["old_iban"]},
            new={
                "supplier": request["supplier"],
                "iban": request["new_iban"],
                "independent_confirmation": body.verified_independently,
            },
            reason=body.reason.strip(),
        )
        return {"id": i, "status": status}


def pending(c, org, supplier):
    return bool(
        sql(
            c,
            "SELECT 1 FROM supplier_bank_changes WHERE organization_id=:o AND supplier=:s AND status='pending'",
            o=org,
            s=supplier,
        ).scalar()
    )


def current_bank_ok(c, org, fields):
    """Export check: do not send stale approved bank data after master changes."""
    supplier = row(
        c,
        "SELECT * FROM suppliers WHERE organization_id=:o AND name=:s",
        o=org,
        s=fields.get("supplier"),
    )
    if not supplier or norm("tax_number", supplier["tax_number"]) != fields.get(
        "tax_number"
    ):
        return False
    return not pending(c, org, supplier["name"]) and (
        not fields.get("iban") or norm("iban", supplier["iban"]) == fields["iban"]
    )
