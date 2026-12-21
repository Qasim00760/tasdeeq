import secrets
from pathlib import Path
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from .db import User, audit, digest, engine, limit, row, rows, session, sql
from .extract import Fake, observe
from .files import storage
from .invoices import enqueue

router = APIRouter()


class Entry(BaseModel):
    role: Literal["clerk", "approver"]
    workspace: str | None = None


def seed(c, org):
    from .worker import save

    u = User(org, "sample-import", "Sample import", "system", True)
    for role in ["clerk", "approver"]:
        sql(
            c,
            "INSERT INTO memberships VALUES(:o,:a,:l,:r)",
            o=org,
            a="sample-" + role,
            l="Demo " + role,
            r=role,
        )
    for name in ["Wadi Paper", "Palm Stationery", "Atlas Pack"]:
        sql(
            c,
            "INSERT INTO suppliers VALUES(:o,:name,'SA','300000000000003','XX00SAMPLE')",
            o=org,
            name=name,
        )
    sql(c, "INSERT INTO purchase_orders VALUES(:o,'PO-82','Wadi Paper','SAR')", o=org)
    sql(
        c,
        "INSERT INTO purchase_order_lines VALUES(:o,'PO-82','BX1','Archive boxes',8,600)",
        o=org,
    )
    for name in ["approved", "ready", "review"]:
        data = Path("public/samples", name + ".pdf").read_bytes()
        mime = "application/pdf"
        i = uuid4()
        enqueue(c, u, name + ".pdf", data, i, mime, 1)
        storage("put", org, i, data, mime)
        sql(
            c, "DELETE FROM jobs WHERE organization_id=:o AND invoice_id=:i", o=org, i=i
        )
        result = observe(Fake().read(data, mime)[0], data, mime)
        audit(
            c,
            u,
            "Prepared synthetic example",
            i,
            new={"provider": "fake", "model": "recorded-v1"},
        )
        save(c, u, i, result)
        if name == "approved":
            sql(
                c,
                "UPDATE invoices SET status='approved',approved_at=now() WHERE organization_id=:o AND id=:i",
                o=org,
                i=i,
            )
            sql(
                c,
                "INSERT INTO approvals VALUES(:o,:i,'sample-history','Synthetic example')",
                o=org,
                i=i,
            )
            audit(
                c,
                u,
                "Prepared approval example",
                i,
                "ready_for_approval",
                "approved",
                "Synthetic history",
            )


@router.post("/demo")
def demo(body: Entry, request: Request):
    limit("demo:" + str(request.client.host if request.client else "guest"), 30)
    secret = body.workspace or secrets.token_urlsafe(32)
    h = digest(secret.encode())
    with engine.begin() as c:
        if body.workspace:
            org = sql(
                c,
                "SELECT id FROM organizations WHERE demo_key=:h AND expires_at>now() AND NOT deleting",
                h=h,
            ).scalar()
            if not org:
                raise HTTPException(401, "Sample workspace expired. Start a new demo.")
        else:
            org = sql(
                c,
                "INSERT INTO organizations(name,expires_at,demo_key) VALUES('Sample workspace',now()+interval '1 hour',:h) RETURNING id",
                h=h,
            ).scalar_one()
            seed(c, str(org))
        return {**session(c, org, "sample-" + body.role), "workspace": secret}


def cleanup():
    with engine.begin() as c:
        sql(c, "DELETE FROM sessions WHERE expires_at<now()")
        sql(c, "DELETE FROM rate_limits WHERE expires_at<now()")
        r = row(
            c,
            "SELECT id FROM organizations WHERE expires_at<now() ORDER BY expires_at LIMIT 1 FOR UPDATE SKIP LOCKED",
        )
        if not r:
            return False
        org = r["id"]
        sql(c, "UPDATE organizations SET deleting=true WHERE id=:o", o=org)
        for doc in rows(c, "SELECT id FROM documents WHERE organization_id=:o", o=org):
            storage("delete", org, doc["id"])
        sql(c, "DELETE FROM organizations WHERE id=:o AND expires_at<now()", o=org)
        return True
