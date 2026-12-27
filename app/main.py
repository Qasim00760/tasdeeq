import httpx
from fastapi import APIRouter, Depends, FastAPI, Header, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, SecretStr
from starlette.exceptions import HTTPException as WebError

from . import admin, bank, demo, exports, invoices, orders, workflow
from .db import User, cfg, digest, engine, limit, rows, session, sql, user

app = FastAPI(title="Invoice processing", version="1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[cfg.frontend_url],
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
    expose_headers=["Content-Disposition"],
)
api = APIRouter(prefix="/api/v1")


@app.exception_handler(WebError)
@app.exception_handler(RequestValidationError)
@app.exception_handler(Exception)
async def error(request, exc):
    status = (
        exc.status_code
        if isinstance(exc, WebError)
        else 422
        if isinstance(exc, RequestValidationError)
        else 500
    )
    msg = (
        exc.detail
        if isinstance(exc, WebError)
        else "Check the submitted fields."
        if status == 422
        else "Service unavailable. Try again."
    )
    return JSONResponse(
        {"error": {"status": status, "message": msg}}, status_code=status
    )


@app.middleware("http")
async def request_limits(request: Request, call_next):
    if request.method in ("PUT", "POST"):
        size = request.headers.get("content-length", "")
        if not size.isdigit() or len(size) > 10 or int(size) > 11 * 1024 * 1024:
            return JSONResponse(
                {
                    "error": {
                        "status": 413,
                        "message": "Send a file up to 10 MB with a known length.",
                    }
                },
                status_code=413,
            )
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    return response


class Login(BaseModel):
    email: str
    password: SecretStr
    organization_id: str | None = None


@api.post("/login")
def login(body: Login, request: Request):
    limit("login:" + str(request.client.host if request.client else "guest"), 10)
    limit("account:" + body.email.lower(), 10)
    if not cfg.supabase_url:
        raise HTTPException(
            503, "Supabase sign-in is not configured. Use the sample demo."
        )
    r = httpx.post(
        cfg.supabase_url.rstrip("/") + "/auth/v1/token?grant_type=password",
        headers={"apikey": cfg.supabase_service_role_key},
        json={"email": body.email, "password": body.password.get_secret_value()},
    )
    if r.status_code != 200:
        raise HTTPException(401, "Sign-in failed.")
    actor = r.json()["user"]["id"]
    with engine.begin() as c:
        orgs = rows(
            c,
            "SELECT o.id,o.name FROM organizations o JOIN memberships m ON o.id=m.organization_id WHERE m.actor=:a AND o.expires_at IS NULL",
            a=actor,
        )
        if len(orgs) > 1 and not body.organization_id:
            return {"organizations": orgs}
        for o in orgs:
            if not body.organization_id or str(o["id"]) == body.organization_id:
                return session(c, o["id"], actor)
    raise HTTPException(403, "Ask an administrator for workspace access.")


@api.post("/logout")
def logout(authorization: str = Header("")):
    with engine.begin() as c:
        sql(
            c,
            "DELETE FROM sessions WHERE token_hash=:h",
            h=digest(authorization.removeprefix("Bearer ").encode()),
        )
    return {"ok": True}


@api.get("/me")
def me(u: User = Depends(user)):
    return {
        "user": u,
        "provider": cfg.provider_for(demo=u.demo),
        "financial_mode": cfg.financial_mode(demo=u.demo),
    }


@api.get("/health")
def health():
    with engine.connect() as c:
        return {"ok": bool(sql(c, "select 1").scalar())}


api.include_router(invoices.router)
api.include_router(workflow.router)
api.include_router(orders.router)
api.include_router(admin.router)
api.include_router(bank.router)
api.include_router(exports.router)
api.include_router(demo.router)
app.include_router(api)
