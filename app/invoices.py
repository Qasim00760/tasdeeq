import hmac
import io
import secrets
import time
from typing import Literal
from uuid import UUID, uuid4

from fastapi import (
    APIRouter,
    Depends,
    Header,
    HTTPException,
    Query,
    Response,
    UploadFile,
)

from .db import User, audit, cfg, digest, engine, limit, row, rows, sql, user
from .extract import inspect, known_sample, render
from .files import SourceIntegrityError, storage, verified_storage

router = APIRouter()
SIGNING_KEY = cfg.file_signing_secret.encode() or secrets.token_bytes(32)


def lock(c, org):
    if not row(
        c, "SELECT id FROM organizations WHERE id=:o AND NOT deleting FOR UPDATE", o=org
    ):
        raise HTTPException(404, "Workspace expired.")


def enqueue(c, u, name, data, i, mime, pages):
    sql(
        c,
        "INSERT INTO documents VALUES(:o,:i,:n,:m,:h,:p)",
        o=u.org,
        i=i,
        n=name,
        m=mime,
        h=digest(data),
        p=pages,
    )
    sql(
        c,
        "INSERT INTO invoices(organization_id,id,uploader) VALUES(:o,:i,:a)",
        o=u.org,
        i=i,
        a=u.actor,
    )
    sql(c, "INSERT INTO jobs(organization_id,invoice_id) VALUES(:o,:i)", o=u.org, i=i)
    audit(c, u, "Uploaded", i, new=name)


@router.post("/invoices", status_code=202)
def upload(file: UploadFile, u: User = Depends(user)):
    u.require("clerk", "admin")
    limit("upload:" + u.org, 30)
    data = file.file.read(10 * 1024 * 1024 + 1)
    if len(data) > 10 * 1024 * 1024:
        raise HTTPException(422, "File exceeds 10 MB.")
    mode = cfg.provider_for(demo=u.demo)
    # Reject unknown recorded/demo bytes BEFORE invoking PDF/image parsers.
    # Only authenticated approved private processing handles new documents.
    if mode == "fake" and not known_sample(data):
        raise HTTPException(
            403, "Recorded mode accepts bundled fictional samples only."
        )
    if (
        mode == "gemini"
        and not cfg.private_external_documents_approved
        and not known_sample(data)
    ):
        raise HTTPException(
            403,
            "Private Gemini is restricted to bundled fictional samples. "
            "Configure local reading or authorized confidential-data processing.",
        )
    try:
        mime, pages = inspect(data)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    i = uuid4()
    with engine.begin() as c:
        lock(c, u.org)
        if (
            u.demo
            and sql(
                c,
                "SELECT count(*) FROM invoices WHERE organization_id=:o AND uploader=:a",
                o=u.org,
                a=u.actor,
            ).scalar_one()
            >= 5
        ):
            raise HTTPException(
                429, "Five uploads used. Review the prepared samples instead."
            )
        enqueue(c, u, (file.filename or "Invoice")[:150], data, i, mime, pages)
        storage("put", u.org, i, data, mime)
    return {"id": i, "status": "queued"}


SELECT = """SELECT i.*, d.mime,d.name,d.pages,d.digest,j.phase FROM invoices i JOIN documents d USING(organization_id,id)
 LEFT JOIN jobs j ON j.invoice_id=i.id AND j.organization_id=i.organization_id AND j.kind='read'
 WHERE i.organization_id=:o"""


def invoice(c, u, i, write=False):
    r = row(
        c, SELECT + " AND i.id=:i" + (" FOR UPDATE OF i" if write else ""), o=u.org, i=i
    )
    if not r:
        raise HTTPException(404, "Invoice not found.")
    return r


@router.get("/invoices")
def invoices(
    q: str = "",
    status: str = "",
    sort: Literal["newest", "oldest", "amount", "supplier"] = "newest",
    page: int = Query(1, ge=1),
    size: int = Query(30, ge=1, le=100),
    u: User = Depends(user),
):
    order = {
        "newest": "i.created DESC",
        "oldest": "i.created",
        "amount": "i.currency,i.total DESC",
        "supplier": "i.fields->>'supplier'",
    }[sort]
    with engine.begin() as c:
        return rows(
            c,
            SELECT
            + """ AND (:s='' OR i.status=:s OR (:s='approved_this_month' AND i.approved_at>=date_trunc('month',now())))
        AND concat_ws(' ',d.name,i.fields->>'supplier',i.fields->>'invoice_number',i.fields->>'po_number') ILIKE :q
        ORDER BY """
            + order
            + ",i.id LIMIT :n OFFSET :start",
            o=u.org,
            s=status,
            q="%" + q + "%",
            n=size,
            start=(page - 1) * size,
        )


def detail(c, u, i):
    inv = invoice(c, u, i)

    def children(table, cols="*", order=""):
        return rows(
            c,
            f"SELECT {cols} FROM {table} WHERE organization_id=:o AND invoice_id=:i "
            + order,
            o=u.org,
            i=i,
        )

    return {
        **inv,
        "lines": [
            x["fields"]
            for x in children("invoice_lines", "fields", "ORDER BY position")
        ],
        "evidence": {x["field"]: x["evidence"] for x in children("field_evidence")},
        "checks": children("check_results"),
        "approvals": children("approvals"),
        "history": rows(
            c,
            """SELECT e.*,CASE e.actor WHEN 'system' THEN 'System' ELSE coalesce(m.label,e.actor) END AS label
            FROM audit_events e LEFT JOIN memberships m ON m.organization_id=e.organization_id AND m.actor=e.actor
            WHERE e.organization_id=:o AND e.invoice_id=:i ORDER BY e.id DESC""",
            o=u.org,
            i=i,
        ),
        "ai_runs": children("ai_runs"),
    }


@router.get("/invoices/{i}")
def get_invoice(i: UUID, u: User = Depends(user)):
    with engine.begin() as c:
        return detail(c, u, i)


@router.post("/invoices/{i}/retry")
def retry(i: UUID, u: User = Depends(user)):
    u.require("clerk", "admin")
    limit("retry:" + u.org, 10)
    with engine.begin() as c:
        if invoice(c, u, i, True)["status"] != "failed":
            raise HTTPException(409, "Only failed invoices can be retried.")
        sql(
            c,
            "UPDATE invoices SET status='queued',failure=null,version=version+1 WHERE id=:i AND organization_id=:o",
            i=i,
            o=u.org,
        )
        sql(
            c,
            "INSERT INTO jobs(organization_id,invoice_id) VALUES(:o,:i)",
            o=u.org,
            i=i,
        )
        audit(c, u, "Retried", i, old="failed", new="queued")
        return detail(c, u, i)


def signature(u, i, page, expiry, token):
    return hmac.digest(
        SIGNING_KEY, f"{u.org}/{i}/{page}/{expiry}/{token}".encode(), "sha256"
    ).hex()


@router.get("/invoices/{i}/ticket")
def ticket(
    i: UUID,
    page: int = Query(0, ge=0),
    u: User = Depends(user),
    authorization: str = Header(""),
):
    with engine.begin() as c:
        if page > invoice(c, u, i)["pages"]:
            raise HTTPException(404, "Page not found.")
    expiry = int(time.time()) + 90
    return {
        "path": f"/files/{i}?page={page}&expiry={expiry}&sig={signature(u, i, page, expiry, authorization)}"
    }


def verified_source(u, i, inv):
    try:
        return verified_storage(u.org, i, inv["digest"])
    except SourceIntegrityError as exc:
        raise HTTPException(409, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(503, "Original invoice file is unavailable. Try again.") from exc


@router.get("/files/{i}")
def download(
    i: UUID,
    page: int,
    expiry: int,
    sig: str,
    u: User = Depends(user),
    authorization: str = Header(""),
):
    if (
        expiry < int(time.time())
        or page < 0
        or not sig.isascii()
        or not hmac.compare_digest(sig, signature(u, i, page, expiry, authorization))
    ):
        raise HTTPException(403, "File link expired or invalid.")
    with engine.begin() as c:
        inv = invoice(c, u, i)
    mime = inv["mime"]
    data = verified_source(u, i, inv)
    if page:
        f = io.BytesIO()
        render(data, mime, page).save(f, format="PNG")
        data, mime = f.getvalue(), "image/png"
    return Response(
        data,
        media_type=mime,
        headers={
            "Cache-Control": "private, no-store",
            "Content-Disposition": "attachment",
            "X-Content-Type-Options": "nosniff",
        },
    )
