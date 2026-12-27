from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from .bank import pending
from .db import User, audit, cfg, engine, js, rows, sql, user
from .extract import HEAD, LINE, norm
from .finance import financial_checks
from .invoices import detail, lock, verified_source
from .orders import match
from .rules import DEFAULTS, check, key

router = APIRouter()


def settings(c, o):
    return {
        **DEFAULTS,
        **(
            sql(c, "SELECT config FROM settings WHERE organization_id=:o", o=o).scalar()
            or {}
        ),
    }


def recheck(c, u, i, f, lines):
    inv = detail(c, u, i)
    opts = settings(c, u.org)
    suppliers = rows(c, "SELECT * FROM suppliers WHERE organization_id=:o", o=u.org)
    supplier = next(
        (s for s in suppliers if key(s["name"]) == key(f.get("supplier"))), None
    )
    existing = rows(
        c,
        """SELECT i.id,fields,d.digest FROM invoices i JOIN documents d USING(organization_id,id)
        WHERE i.organization_id=:o AND i.id<>:i AND ((i.created,i.id)<(:at,:i) OR i.status IN ('approved','exported'))""",
        o=u.org,
        i=i,
        at=inv["created"],
    )
    sha = sql(
        c,
        "SELECT digest FROM documents WHERE organization_id=:o AND id=:i",
        o=u.org,
        i=i,
    ).scalar()
    issues = check(
        f,
        lines,
        supplier=supplier,
        prior=existing,
        digest=sha,
        settings=opts,
        meta=inv["detail"],
        ev=inv["evidence"],
    )
    financial = cfg.financial_mode(demo=u.demo)
    if financial:
        # The controlled pilot has no exception-approval workflow. Unresolved
        # tax, date, similarity and QR warnings therefore also hold readiness.
        for issue in issues:
            if issue["severity"] == "warn":
                issue["severity"] = "block"
        financial_checks(f, lines, supplier, existing, inv["detail"], issues)
        if supplier and pending(c, u.org, supplier["name"]):
            issues.append(
                {
                    "code": "finance_bank_pending",
                    "message": "Supplier bank change is pending independent verification.",
                    "severity": "block",
                    "facts": {},
                }
            )
        if (
            supplier
            and supplier.get("tax_number")
            and sum(
                norm("tax_number", s.get("tax_number"))
                == norm("tax_number", supplier.get("tax_number"))
                for s in suppliers
            )
            > 1
        ):
            issues.append(
                {
                    "code": "finance_supplier_identity",
                    "message": "More than one supplier record has this tax ID. Resolve the master data.",
                    "severity": "block",
                    "facts": {},
                }
            )
    comparison, links = match(c, u.org, f, lines, opts, issues, financial=financial)
    sql(
        c,
        "UPDATE invoices SET detail=detail || cast(:m as jsonb) WHERE organization_id=:o AND id=:i",
        m=js(comparison),
        o=u.org,
        i=i,
    )
    for table in ["invoice_lines", "check_results"]:
        sql(
            c,
            f"DELETE FROM {table} WHERE organization_id=:o AND invoice_id=:i",
            o=u.org,
            i=i,
        )
    for n, x in enumerate(lines):
        sql(
            c,
            "INSERT INTO invoice_lines VALUES(:o,:i,:n,cast(:x as jsonb),:q,:p,:t,:po,:sku)",
            o=u.org,
            i=i,
            n=n,
            x=js(x),
            q=x["quantity"],
            p=x["unit_price"],
            t=x["line_total"],
            po=f.get("po_number"),
            sku=links.get(n),
        )
    for issue in issues:
        sql(
            c,
            "INSERT INTO check_results VALUES(:o,:i,:code,:severity,:message,cast(:facts as jsonb))",
            o=u.org,
            i=i,
            **{**issue, "facts": js(issue["facts"])},
        )
    blocked = any(
        x["severity"] == "block" and (financial or x["code"] not in inv["overrides"])
        for x in issues
    )
    status = "needs_review" if blocked else "ready_for_approval"
    sql(
        c,
        "UPDATE invoices SET fields=cast(:f as jsonb),total=:t,currency=:cur,status=:s,version=version+1 WHERE organization_id=:o AND id=:i",
        f=js(f),
        t=f.get("total"),
        cur=f.get("currency"),
        o=u.org,
        i=i,
        s=status,
    )
    audit(
        c,
        u,
        "Checked",
        i,
        old=inv["status"],
        new=status,
        reason=", ".join(x["code"] for x in issues),
    )
    return status


class Version(BaseModel):
    version: int


class Edit(Version):
    fields: dict[str, str | None]
    lines: list[dict[str, str | None]] = Field(max_length=500)
    confirmed: list[str] = Field(default_factory=list, max_length=len(HEAD))
    finance_review: bool = False


def current(c, u, i, body, allowed):
    lock(c, u.org)
    inv = detail(c, u, i)
    if inv["version"] != body.version:
        raise HTTPException(409, "Someone changed this invoice. Reload before editing.")
    if inv["status"] not in allowed:
        raise HTTPException(409, "Action unavailable for this invoice status.")
    return inv


def normalize(obj, keys):
    if set(obj) - set(keys):
        raise HTTPException(422, "Unexpected field.")
    result = {}
    for k in keys:
        v = obj.get(k)
        result[k] = norm(k, v)
        if v and (result[k] is None or len(v) > 3000):
            raise HTTPException(
                422, "Check " + k + ". Use ISO dates and decimal amounts."
            )
    return result


@router.put("/invoices/{i}")
def edit(i: UUID, body: Edit, u: User = Depends(user)):
    u.require("clerk", "admin")
    with engine.begin() as c:
        old = current(
            c,
            u,
            i,
            body,
            ["needs_review", "ready_for_approval", "approved", "rejected"],
        )
        f = normalize(body.fields, HEAD)
        lines = [normalize(x, LINE) for x in body.lines]
        meta = old["detail"]
        financial = cfg.financial_mode(demo=u.demo)
        if set(body.confirmed) - set(HEAD):
            raise HTTPException(422, "Unexpected confirmation field.")
        # No prior financial attestation survives any edit, even if a server
        # is temporarily switched to recorded/test mode.
        if financial or "finance_review" in meta or "finance_approved" in meta:
            meta["finance_review"] = financial and body.finance_review
            meta["finance_approved"] = False
        if financial:
            # Attestation is tied to the exact saved revision.

            if body.finance_review:
                meta["corrected"] = sorted(set(meta.get("corrected", []) + HEAD))
            else:
                meta["corrected"] = []
        meta["corrected"] = sorted(
            set(
                meta.get("corrected", [])
                + body.confirmed
                + [k for k in HEAD if old["fields"].get(k) != f[k]]
            )
        )
        sql(
            c,
            "DELETE FROM approvals WHERE organization_id=:o AND invoice_id=:i",
            o=u.org,
            i=i,
        )
        sql(
            c,
            "UPDATE invoices SET status='needs_review',approved_at=null,overrides='{}',detail=cast(:m as jsonb) WHERE organization_id=:o AND id=:i",
            o=u.org,
            i=i,
            m=js(meta),
        )
        audit(
            c,
            u,
            "Edited",
            i,
            old={k: old[k] for k in ["fields", "lines", "approvals"]},
            new={
                "fields": f,
                "lines": lines,
                "confirmed": body.confirmed,
                "finance_review": body.finance_review if financial else False,
            },
        )
        recheck(c, u, i, f, lines)
        return detail(c, u, i)


class Override(Version):
    code: str
    reason: str = Field(min_length=1, max_length=1000)


@router.post("/invoices/{i}/override")
def override(i: UUID, body: Override, u: User = Depends(user)):
    u.require("admin")
    if cfg.financial_mode(demo=u.demo):
        raise HTTPException(
            403, "Financial pilot holds require correction; overrides are disabled."
        )
    with engine.begin() as c:
        inv = current(c, u, i, body, ["needs_review"])
        if not body.reason.strip() or not any(
            x["severity"] == "block" and x["code"] == body.code for x in inv["checks"]
        ):
            raise HTTPException(422, "Select an active block and give a reason.")
        overrides = {**inv["overrides"], body.code: body.reason}
        sql(
            c,
            "UPDATE invoices SET overrides=cast(:v as jsonb) WHERE organization_id=:o AND id=:i",
            v=js(overrides),
            o=u.org,
            i=i,
        )
        audit(c, u, "Override", i, inv["overrides"], overrides, body.reason)
        recheck(c, u, i, inv["fields"], inv["lines"])
        return detail(c, u, i)


class Decision(Version):
    comment: str = Field(min_length=1, max_length=1500)
    approve: bool


@router.post("/invoices/{i}/decision")
def decide(i: UUID, body: Decision, u: User = Depends(user)):
    from .rules import money

    u.require("approver")
    if not body.comment.strip():
        raise HTTPException(422, "Include a decision comment.")
    with engine.begin() as c:
        inv = current(c, u, i, body, ["ready_for_approval"])
        if body.approve and (
            inv["uploader"] == u.actor
            or any(
                h["actor"] == u.actor and h["action"] in ["Edited", "Override"]
                for h in inv["history"]
            )
        ):
            raise HTTPException(403, "An independent approver is required.")
        if any(x["actor"] == u.actor for x in inv["approvals"]):
            raise HTTPException(409, "Another approver must decide.")
        status = "rejected"
        if body.approve:
            if cfg.financial_mode(demo=u.demo):
                verified_source(u, i, inv)
            # Workspace row remains locked through recomputation and allocation.
            if recheck(c, u, i, inv["fields"], inv["lines"]) == "needs_review":
                sql(
                    c,
                    "DELETE FROM approvals WHERE organization_id=:o AND invoice_id=:i",
                    o=u.org,
                    i=i,
                )
                return detail(c, u, i)
            sql(
                c,
                "INSERT INTO approvals VALUES(:o,:i,:a,:m)",
                o=u.org,
                i=i,
                a=u.actor,
                m=body.comment,
            )
            required = (
                2
                if abs(money(inv["total"])) > money(settings(c, u.org)["approval"])
                else 1
            )
            status = (
                "approved"
                if len(inv["approvals"]) + 1 >= required
                else "ready_for_approval"
            )
        if cfg.financial_mode(demo=u.demo) and status == "approved":
            sql(
                c,
                "UPDATE invoices SET detail=detail || jsonb_build_object('finance_approved', true) WHERE organization_id=:o AND id=:i",
                o=u.org,
                i=i,
            )
        sql(
            c,
            """UPDATE invoices SET status=:s,approved_at=CASE WHEN :s='approved' THEN now() ELSE NULL END,
        version=version+1 WHERE organization_id=:o AND id=:i""",
            o=u.org,
            i=i,
            s=status,
        )
        audit(
            c,
            u,
            "Approval" if body.approve else "Rejected",
            i,
            inv["status"],
            status,
            body.comment,
        )
        return detail(c, u, i)
