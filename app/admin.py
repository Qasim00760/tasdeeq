from datetime import date
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID

import httpx
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from .db import User, audit, cfg, engine, limit, row, rows, sql, user
from .exports import endpoint
from .extract import Gemini
from .invoices import lock
from .workflow import settings

router = APIRouter()
DecimalText = Annotated[str, Field(pattern=r"^\d{1,15}(\.\d{1,8})?$")]


@router.post("/settings/test-gemini")
def test_gemini(u: User = Depends(user)):
    """Send only the bundled fictional invoice, never a workspace document."""
    u.require("admin")
    if u.demo or cfg.provider_for(demo=u.demo) != "gemini":
        raise HTTPException(403, "Gemini is disabled for this workspace.")
    if not cfg.gemini_api_key:
        raise HTTPException(503, "Gemini API key is missing on the server.")
    data = Path("public/samples/clean.pdf").read_bytes()
    limit("ai:" + u.org, cfg.daily_requests, 86400)
    with engine.begin() as c:
        audit(c, u, "Gemini sample test requested", new={"model": cfg.gemini_model})
    try:
        reading, _ = Gemini().read(data, "application/pdf")
    except httpx.HTTPStatusError as exc:
        status = exc.response.status_code
        if status == 429:
            raise HTTPException(
                429, "Gemini quota reached. Check Google AI Studio."
            ) from None
        raise HTTPException(
            502, f"Gemini returned HTTP {status}. Check the API key and model."
        ) from None
    except (httpx.HTTPError, ValueError, LookupError, TypeError):
        raise HTTPException(
            502, "Gemini did not return a valid invoice. Try again later."
        ) from None
    number = reading.fields.invoice_number
    return {
        "model": cfg.gemini_model,
        "matched": bool(number and number.value == "INV-201"),
    }


class Rule(BaseModel):
    country: Literal["SA", "AE", "PK"]
    effective: date
    rate: DecimalText
    format: str = Field(pattern=r"^[#0-9]{1,25}$")
    rounding: DecimalText


class Options(BaseModel):
    rules: list[Rule] = Field(min_length=1, max_length=100)
    quantity: DecimalText
    price: DecimalText
    approval: DecimalText
    webhook: str = Field(max_length=500)


@router.get("/settings")
def read_settings(u: User = Depends(user)):
    u.require("admin")
    with engine.begin() as c:
        return {
            "config": settings(c, u.org),
            "users": rows(
                c,
                "SELECT actor,label,role FROM memberships WHERE organization_id=:o ORDER BY label",
                o=u.org,
            ),
        }


@router.put("/settings")
def configure(body: Options, u: User = Depends(user)):
    u.require("admin")
    if body.webhook:
        endpoint(body.webhook)
    if len({(r.country, r.effective) for r in body.rules}) != len(body.rules):
        raise HTTPException(422, "Each country and effective date must be unique.")
    with engine.begin() as c:
        lock(c, u.org)
        old = settings(c, u.org)
        sql(
            c,
            "INSERT INTO settings VALUES(:o,cast(:s as jsonb)) ON CONFLICT(organization_id) DO UPDATE SET config=excluded.config",
            o=u.org,
            s=body.model_dump_json(),
        )
        audit(c, u, "Settings updated", old=old, new=body.model_dump(mode="json"))
        return body


class Member(BaseModel):
    actor: UUID
    label: str = Field(min_length=1, max_length=80)
    role: Literal["admin", "clerk", "approver"]


@router.put("/users")
def member(body: Member, u: User = Depends(user)):
    u.require("admin")
    if str(body.actor) == u.actor:
        raise HTTPException(409, "Ask another admin to edit your role.")
    with engine.begin() as c:
        lock(c, u.org)
        old = row(
            c,
            "SELECT * FROM memberships WHERE organization_id=:o AND actor=:a",
            o=u.org,
            a=str(body.actor),
        )
        sql(
            c,
            "INSERT INTO memberships VALUES(:o,:a,:l,:r) ON CONFLICT(organization_id,actor) DO UPDATE SET label=excluded.label,role=excluded.role",
            o=u.org,
            a=str(body.actor),
            l=body.label,
            r=body.role,
        )
        sql(
            c,
            "DELETE FROM sessions WHERE organization_id=:o AND actor=:a",
            o=u.org,
            a=str(body.actor),
        )
        audit(c, u, "Membership updated", old=old, new=body.model_dump(mode="json"))
        return body


@router.get("/overview")
def overview(u: User = Depends(user)):
    with engine.begin() as c:
        return {
            **row(
                c,
                """SELECT count(*) AS count,count(*) FILTER(WHERE status='needs_review') AS review,
        count(*) FILTER(WHERE status='ready_for_approval') AS ready,
        count(*) FILTER(WHERE approved_at>=date_trunc('month',now())) AS approved,
        round(avg(extract(epoch FROM processed-created)) FILTER(WHERE uploader!='sample-import'),2)::text AS seconds FROM invoices WHERE organization_id=:o""",
                o=u.org,
            ),
            "totals": rows(
                c,
                "SELECT currency,sum(total)::text AS total FROM invoices WHERE organization_id=:o AND status IN ('approved','exported') AND currency IS NOT NULL GROUP BY currency ORDER BY currency",
                o=u.org,
            ),
            "problems": rows(
                c,
                "SELECT code,count(*) AS count FROM check_results WHERE organization_id=:o AND severity!='info' GROUP BY code ORDER BY count(*) DESC,code LIMIT 6",
                o=u.org,
            ),
            "cost": sql(
                c,
                "SELECT CASE WHEN count(cost)=count(*) THEN sum(cost)::text END FROM ai_runs WHERE organization_id=:o",
                o=u.org,
            ).scalar(),
            "webhook": bool(
                settings(c, u.org)["webhook"]
                and cfg.webhook_secret
                and not u.demo
                and not cfg.financial_mode(demo=u.demo)
            ),
        }
