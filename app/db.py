import hashlib
import json
import secrets
from dataclasses import dataclass
from typing import Literal

from fastapi import Header, HTTPException
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL, Connection, make_url


class Config(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    database_url: str = ""
    database_password: str = ""
    frontend_url: str = "http://localhost:5173"
    supabase_url: str = ""
    supabase_service_role_key: str = ""
    storage_bucket: str = "invoices"
    local_files: bool = False
    provider: Literal["fake", "gemini", "local"] = "fake"
    private_provider: Literal["fake", "gemini", "local"] | None = None
    # Explicit deployment consent after applicable data-processing terms are verified.
    private_external_documents_approved: bool = False
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"
    fallback_url: str = ""
    fallback_api_key: str = ""
    fallback_model: str = ""
    webhook_secret: str = ""
    file_signing_secret: str = ""
    daily_requests: int = 40

    def provider_for(self, *, demo: bool) -> Literal["fake", "gemini", "local"]:
        # An older release ignores PRIVATE_PROVIDER, so PROVIDER can stay fake.
        return "fake" if demo else self.private_provider or self.provider

    def financial_mode(self, *, demo: bool) -> bool:
        provider = self.provider_for(demo=demo)
        return not demo and (
            provider == "local"
            or (provider == "gemini" and self.private_external_documents_approved)
        )


def database_connection(config: Config) -> URL:
    """Accept a copied Session pooler URI and a separate, unescaped password."""
    url = make_url(config.database_url.strip())
    if url.drivername in {"postgresql", "postgres"}:
        url = url.set(drivername="postgresql+psycopg")
    if config.database_password:
        url = url.set(password=config.database_password)
    if url.host and url.host.endswith(".pooler.supabase.com"):
        url = url.update_query_dict({"sslmode": "require"})
    return url


cfg = Config()
engine = create_engine(
    database_connection(cfg),
    pool_pre_ping=True,
    hide_parameters=True,
    connect_args={"prepare_threshold": None},
)


def js(obj):
    return json.dumps(obj, default=str, ensure_ascii=False, sort_keys=True)


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sql(c: Connection, query: str, **values):
    return c.execute(text(query), values)


def row(c, query, **values):
    r = sql(c, query, **values).mappings().first()
    return dict(r) if r else None


def rows(c, query, **values):
    return list(map(dict, sql(c, query, **values).mappings()))


@dataclass
class User:
    org: str
    actor: str
    label: str
    role: str
    demo: bool = False

    def require(self, *roles: str):
        if self.role not in roles:
            raise HTTPException(403, "Your role cannot perform this action.")


def audit(c, u: User, action: str, i=None, old=None, new=None, reason=None):
    sql(
        c,
        """INSERT INTO audit_events(organization_id,invoice_id,actor,action,old_value,new_value,reason)
    VALUES(:o,:i,:actor,:action,cast(:old as jsonb),cast(:new as jsonb),:reason)""",
        o=u.org,
        i=i,
        actor=u.actor,
        action=action,
        old=js(old),
        new=js(new),
        reason=reason,
    )


def session(c, org, actor):
    token = secrets.token_urlsafe(36)
    sql(
        c,
        "INSERT INTO sessions VALUES(:h,:o,:a,now()+interval '1 hour')",
        h=digest(token.encode()),
        o=org,
        a=actor,
    )
    return {"token": token}


def user(authorization: str = Header("")) -> User:
    with engine.begin() as c:
        r = row(
            c,
            """SELECT m.*,(o.expires_at IS NOT NULL OR o.demo_key IS NOT NULL) AS demo FROM sessions s JOIN memberships m USING(organization_id,actor)
        JOIN organizations o ON o.id=m.organization_id WHERE token_hash=:h AND s.expires_at>now()
        AND NOT o.deleting AND (o.expires_at IS NULL OR o.expires_at>now())""",
            h=digest(authorization.removeprefix("Bearer ").encode()),
        )
        if not r:
            raise HTTPException(401, "Sign in again to continue.")
        return User(
            str(r["organization_id"]), r["actor"], r["label"], r["role"], r["demo"]
        )


def limit(key: str, maximum: int, seconds: int = 60):
    with engine.begin() as c:
        n = sql(
            c,
            """INSERT INTO rate_limits VALUES(:k,1,now()+:s*interval '1 second')
        ON CONFLICT(key) DO UPDATE SET count=CASE WHEN rate_limits.expires_at<now() THEN 1 ELSE rate_limits.count+1 END,
        expires_at=CASE WHEN rate_limits.expires_at<now() THEN excluded.expires_at ELSE rate_limits.expires_at END RETURNING count""",
            k=digest(key.encode()),
            s=seconds,
        ).scalar_one()
    if n > maximum:
        raise HTTPException(429, "Request limit reached. Try again later.")
