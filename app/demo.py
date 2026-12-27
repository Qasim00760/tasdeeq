import secrets
from pathlib import Path
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, Request
from pydantic import BaseModel

from .db import User, audit, digest, engine, limit, row, rows, session, sql
from .extract import Fake, observe
from .files import delete_objects, storage
from .invoices import enqueue

router = APIRouter()
SPARE = "Spare sample workspace"
SPARES = 2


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


def prepare():
    """Seed one spare workspace if too few are waiting. Nobody can sign in to it
    until a visitor claims it, and unclaimed ones expire like any other demo."""
    with engine.begin() as c:
        # One worker at a time, also while an old and a new release overlap.
        if not sql(c, "SELECT pg_try_advisory_xact_lock(8272001)").scalar():
            return False
        ready = sql(
            c,
            """SELECT count(*) FROM organizations WHERE name=:n AND demo_key IS NULL
            AND NOT deleting AND expires_at>now()+interval '1 hour'""",
            n=SPARE,
        ).scalar_one()
        if ready >= SPARES:
            return False
        org = sql(
            c,
            "INSERT INTO organizations(name,expires_at) VALUES(:n,now()+interval '12 hours') RETURNING id",
            n=SPARE,
        ).scalar_one()
        seed(c, str(org))
        return True


def claim_spare(c, h):
    """Give one waiting workspace to a single visitor and start its hour."""
    org = sql(
        c,
        """UPDATE organizations SET name='Sample workspace',demo_key=:h,expires_at=now()+interval '1 hour'
        WHERE id=(SELECT id FROM organizations WHERE name=:n AND demo_key IS NULL AND NOT deleting
        AND expires_at>now() ORDER BY expires_at LIMIT 1 FOR UPDATE SKIP LOCKED) RETURNING id""",
        h=h,
        n=SPARE,
    ).scalar()
    if org:
        # A spare can be prepared just before a new month starts.
        sql(
            c,
            "UPDATE invoices SET approved_at=now() WHERE organization_id=:o AND status='approved'",
            o=org,
        )
    return org


@router.post("/demo")
def demo(body: Entry, request: Request):
    limit("demo:" + str(request.client.host if request.client else "guest"), 30)
    with engine.begin() as c:
        org = None
        secret = body.workspace
        if secret:
            org = sql(
                c,
                "SELECT id FROM organizations WHERE demo_key=:h AND expires_at>now() AND NOT deleting",
                h=digest(secret.encode()),
            ).scalar()
        renewed = bool(secret and not org)
        if not org:
            # A returning demo visitor may still hold the expired workspace key.
            # Allocate a new isolated workspace with a fresh server-generated key.
            # Never reuse an expired, forged, or client-chosen key to create one.
            secret = secrets.token_urlsafe(32)
            h = digest(secret.encode())
            if not (org := claim_spare(c, h)):
                org = sql(
                    c,
                    "INSERT INTO organizations(name,expires_at,demo_key) VALUES('Sample workspace',now()+interval '1 hour',:h) RETURNING id",
                    h=h,
                ).scalar_one()
                seed(c, str(org))
        return {
            **session(c, org, "sample-" + body.role),
            "workspace": secret,
            "renewed": renewed,
        }


CLEANUP_CHUNK = 1000


def cleanup():
    """Claim one expired workspace/one storage batch, then release DB locks."""
    with engine.begin() as c:
        sql(c, "DELETE FROM sessions WHERE expires_at<now()")
        sql(c, "DELETE FROM rate_limits WHERE expires_at<now()")
        claimed = row(
            c,
            """WITH next AS (
                SELECT id FROM organizations WHERE expires_at<now()
                AND (cleanup_after IS NULL OR cleanup_after<=now())
                ORDER BY expires_at LIMIT 1 FOR UPDATE SKIP LOCKED
            )
            UPDATE organizations o SET deleting=true,
                cleanup_lease=gen_random_uuid(),cleanup_attempts=cleanup_attempts+1,
                cleanup_after=now()+interval '2 minutes'
            FROM next WHERE o.id=next.id
            RETURNING o.id,o.cleanup_lease,o.cleanup_attempts,o.cleanup_cursor""",
        )
        if not claimed:
            return False
        org, lease = claimed["id"], claimed["cleanup_lease"]
        ids = [
            doc["id"]
            for doc in rows(
                c,
                """SELECT id FROM documents WHERE organization_id=:o
                AND (cast(:cursor as uuid) IS NULL OR id>cast(:cursor as uuid))
                ORDER BY id LIMIT :n""",
                o=org,
                cursor=claimed["cleanup_cursor"],
                n=CLEANUP_CHUNK,
            )
        ]
    try:
        # Inaccessibility and lease are already committed. No open DB transaction
        # during a slow Storage request, and retries may repeat removed keys.
        delete_objects(org, ids)
    except Exception as exc:
        delay = min(900, 60 * 2 ** min(claimed["cleanup_attempts"] - 1, 4))
        with engine.begin() as c:
            sql(
                c,
                """UPDATE organizations SET cleanup_lease=null,
                cleanup_after=now()+:delay*interval '1 second'
                WHERE id=:o AND cleanup_lease=:lease AND deleting""",
                o=org,
                lease=lease,
                delay=delay,
            )
        print("Demo cleanup retry", type(exc).__name__, flush=True)
        return True

    with engine.begin() as c:
        if len(ids) < CLEANUP_CHUNK:
            sql(
                c,
                """DELETE FROM organizations WHERE id=:o AND expires_at<now()
                AND cleanup_lease=:lease AND deleting""",
                o=org,
                lease=lease,
            )
        else:
            # Preserve rows and continue in a later bounded operation.
            sql(
                c,
                """UPDATE organizations SET cleanup_cursor=:cursor,cleanup_after=now(),
                cleanup_lease=null,cleanup_attempts=0 WHERE id=:o AND cleanup_lease=:lease
                AND deleting""",
                o=org,
                lease=lease,
                cursor=ids[-1],
            )
    return True
