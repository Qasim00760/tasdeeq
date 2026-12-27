import time
from decimal import Decimal

from fastapi import HTTPException

from .db import User, audit, cfg, engine, js, limit, row, sql
from .extract import (
    VERSION,
    Fake,
    Fallback,
    Gemini,
    Provider,
    estimate,
    known_sample,
    observe,
)
from .files import SourceIntegrityError, verified_storage
from .invoices import lock
from .local_read import Local
from .workflow import recheck


def claim():
    with engine.begin() as c:
        j = row(
            c,
            """WITH next AS (SELECT j.organization_id,j.invoice_id,j.kind FROM jobs j
        JOIN organizations o ON o.id=j.organization_id
        WHERE j.available<=now() AND NOT o.deleting AND (o.expires_at IS NULL OR o.expires_at>now())
        ORDER BY j.available FOR UPDATE OF j SKIP LOCKED LIMIT 1)
        UPDATE jobs j SET lease=gen_random_uuid(),attempts=attempts+1,phase=CASE WHEN j.kind='read' THEN 'reading' ELSE j.phase END,available=now()+interval '3 minutes'
        FROM next WHERE j.organization_id=next.organization_id AND j.invoice_id=next.invoice_id AND j.kind=next.kind RETURNING j.*""",
        )
        if j and j["kind"] == "read":
            sql(
                c,
                "UPDATE invoices SET status='processing' WHERE organization_id=:o AND id=:i",
                o=j["organization_id"],
                i=j["invoice_id"],
            )
        return j


def save(c, u, i, result):
    fields, lines, ev, meta = result
    for k, v in ev.items():
        sql(
            c,
            "INSERT INTO field_evidence VALUES(:o,:i,:k,cast(:v as jsonb))",
            o=u.org,
            i=i,
            k=k,
            v=js(v),
        )
    sql(
        c,
        "UPDATE invoices SET detail=cast(:d as jsonb),processed=now(),failure=null WHERE organization_id=:o AND id=:i",
        o=u.org,
        i=i,
        d=js(meta),
    )
    recheck(c, u, i, fields, lines)
    audit(c, u, "Extracted", i, new={"fields": fields, "lines": lines})


def process(j):
    if j["kind"].startswith("webhook:"):
        from .exports import deliver

        return deliver(j)
    org, i = str(j["organization_id"]), j["invoice_id"]
    # Resolve the workspace on every attempt, including retries of queued jobs.
    with engine.begin() as c:
        doc = row(
            c,
            """SELECT d.mime, d.digest, (o.expires_at IS NOT NULL OR o.demo_key IS NOT NULL) AS demo
            FROM documents d JOIN organizations o ON d.organization_id=o.id
            WHERE d.organization_id=:o AND d.id=:i AND NOT o.deleting
            AND (o.expires_at IS NULL OR o.expires_at>now())""",
            o=org,
            i=i,
        )
    if not doc:
        return
    u = User(org, "system", "Worker", "system", demo=doc["demo"])
    attempt = j["attempts"]
    mode = cfg.provider_for(demo=u.demo)
    p: Provider = (
        Fake()
        if mode == "fake"
        else Local()
        if mode == "local"
        else Fallback()
        if attempt >= 3 and cfg.fallback_url and not cfg.financial_mode(demo=u.demo)
        else Gemini()
    )
    start = time.monotonic()
    usage: dict = {}
    error = None
    retry = False
    try:
        mime = doc["mime"]
        data = verified_storage(org, i, doc["digest"])
        if p.name in ("gemini", "fallback"):
            if not cfg.private_external_documents_approved and not known_sample(data):
                raise LookupError("Confidential-document permission is not configured.")
            limit("ai:" + org, cfg.daily_requests, 86400)
        reading, usage = p.read(data, mime)
        with engine.begin() as c:
            sql(c, "UPDATE jobs SET phase='checking' WHERE lease=:l", l=j["lease"])
        result = observe(reading, data, mime)
    except SourceIntegrityError as e:
        error = str(e)
    except HTTPException:
        error = "Daily AI request limit reached. Try again tomorrow."
    except LookupError as e:
        error = str(e) if type(e) is LookupError else "Malformed provider response."
        retry = type(e) is not LookupError
    except Exception as e:
        error = (
            "Provider rate limit reached."
            if getattr(getattr(e, "response", None), "status_code", None) == 429
            else "Reading failed. Check the document or service and retry."
        )
        retry = True
    ms = int((time.monotonic() - start) * 1000)
    with engine.begin() as c:
        lock(c, org)
        if not row(c, "SELECT lease FROM jobs WHERE lease=:l FOR UPDATE", l=j["lease"]):
            return
        cost = Decimal(0) if p.name in ("fake", "local") else estimate(p.model, usage)
        sql(
            c,
            """INSERT INTO ai_runs VALUES(:o,:i,now(),:p,:m,:v,cast(:t as jsonb),:ms,:cost,:outcome)""",
            o=org,
            i=i,
            p=p.name,
            m=p.model,
            v=VERSION,
            t=js(usage),
            ms=ms,
            cost=cost,
            outcome=error or "success",
        )
        audit(
            c,
            u,
            "Reader run",
            i,
            new=dict(
                provider=p.name,
                model=p.model,
                prompt=VERSION,
                tokens=usage,
                latency_ms=ms,
                cost=cost,
            ),
            reason=error,
        )
        if error and retry and attempt < 3:
            sql(
                c,
                "UPDATE jobs SET lease=null,phase='queued',available=now()+:s*interval '1 second' WHERE lease=:l",
                s=2**attempt,
                l=j["lease"],
            )
            return
        if error:
            sql(
                c,
                "UPDATE invoices SET status='failed',failure=:e,version=version+1 WHERE organization_id=:o AND id=:i",
                e=error,
                o=org,
                i=i,
            )
        else:
            save(c, u, i, result)
        sql(c, "DELETE FROM jobs WHERE lease=:l", l=j["lease"])


def tick():
    j = claim()
    if j:
        process(j)
    return bool(j)


def work_cycle(sweep_due):
    # Give the invoice queue a turn before each bounded housekeeping batch.
    from .demo import cleanup

    worked = tick()
    cleaned = cleanup() if sweep_due else False
    return worked, cleaned


def run():
    print("Worker ready", flush=True)
    from .demo import prepare

    sweep = spare = 0.0
    while True:
        try:
            due = time.monotonic() > sweep
            if due:
                sweep = time.monotonic() + 60
            worked, cleaned = work_cycle(due)
            if cleaned:
                sweep = time.monotonic() + 5
            if worked:
                continue
            # Refill demos only when no invoice is waiting. Back off if it fails.
            if time.monotonic() > spare:
                spare = time.monotonic() + 60
                prepare()
                spare = time.monotonic() + 5
            time.sleep(1)
        except Exception as exc:
            print("Worker exception", type(exc).__name__, flush=True)
            time.sleep(2)


if __name__ == "__main__":
    run()
