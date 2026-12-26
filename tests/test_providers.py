"""Contract tests use controlled HTTP responses, never the external provider."""

import io
import secrets

import httpx
import pytest
from PIL import Image
from pydantic import ValidationError

from app.db import cfg, engine, sql
from app.extract import Fake, Fallback, Gemini, inspect, observe
from app.worker import tick

from .test_read import sample


def scan():
    stream = io.BytesIO()
    Image.new("RGB", (100, 100), "white").save(stream, "PNG")
    return stream.getvalue()


@pytest.mark.parametrize("provider", [Gemini(), Fallback()])
@pytest.mark.parametrize("bad", [False, True])
def test_contract(provider, bad, monkeypatch):
    data = scan()
    recorded = Fake().read(sample(), "application/pdf")[0]
    payload = '{"approve":true}' if bad else recorded.model_dump_json()

    def respond(url, headers, json, timeout):
        if provider.name == "gemini":
            assert (
                json["contents"][0]["parts"][1]["inlineData"]["mimeType"] == "image/png"
            )
            schema = str(json["generationConfig"]["responseJsonSchema"])
            for limit in ("maxLength", "minLength", "maxItems", "minimum", "maximum"):
                assert limit not in schema
            body = {"candidates": [{"content": {"parts": [{"text": payload}]}}]}
        else:
            assert json["messages"][0]["content"][1]["image_url"]["url"].startswith(
                "data:image/jpeg"
            )
            body = {"choices": [{"message": {"content": payload}}]}
        return httpx.Response(200, request=httpx.Request("POST", url), json=body)

    monkeypatch.setattr(cfg, "fallback_url", "https://example.invalid/chat")
    monkeypatch.setattr(cfg, "gemini_api_key", secrets.token_urlsafe())
    monkeypatch.setattr(httpx, "post", respond)
    if bad:
        with pytest.raises(ValidationError):
            provider.read(data, "image/png")
    else:
        reading, _ = provider.read(data, "image/png")
        assert reading == recorded
        ev = observe(reading, data, "image/png")[2]
        assert all(
            e["state"] == "not independently checked" and "box" not in e
            for e in ev.values()
        )


def test_failure_retry(team, monkeypatch):
    o, t = team()
    c = t["clerk"]
    url = (
        "/api/v1/invoices/"
        + c.post("/api/v1/invoices", files={"file": sample()}).json()["id"]
    )
    with monkeypatch.context() as patch:

        def fail(*args):
            raise httpx.TimeoutException("timed out")

        patch.setattr(Fake, "read", fail)
        for _attempt in range(3):
            assert tick()
            assert not tick()
            with engine.begin() as conn:
                sql(
                    conn,
                    "UPDATE jobs SET available=now() WHERE organization_id=:o",
                    o=o,
                )
        result = c.get(url).json()
        assert result["status"] == "failed" and len(result["ai_runs"]) == 3
    assert c.post(url + "/retry").is_success
    assert tick()
    assert c.get(url).json()["fields"]["invoice_number"] == "INV-201"


def test_boundaries():
    import pymupdf as pdf

    d = pdf.open()
    for _ in range(11):
        d.new_page()
    with pytest.raises(ValueError, match="10 pages"):
        inspect(d.tobytes())
    with pytest.raises(ValueError, match="encrypted"):
        inspect(
            d.tobytes(
                encryption=pdf.PDF_ENCRYPT_AES_256,
                user_pw=secrets.token_hex(12),
                owner_pw=secrets.token_hex(12),
            )
        )
    assert inspect(scan()) == ("image/png", 1)


@pytest.mark.parametrize("attempt", [1, 3])
def test_public_jobs_never_use_live_readers(monkeypatch, attempt):
    from fastapi.testclient import TestClient

    from app.demo import cleanup
    from app.main import app

    monkeypatch.setattr(cfg, "private_provider", "gemini")
    monkeypatch.setattr(cfg, "fallback_url", "https://example.invalid")
    monkeypatch.setattr(Gemini, "read", lambda *args: pytest.fail("live demo call"))
    monkeypatch.setattr(Fallback, "read", lambda *args: pytest.fail("demo fallback"))
    demo = TestClient(app)
    auth = demo.post("/api/v1/demo", json={"role": "clerk"}).json()
    demo.headers.update({"Authorization": "Bearer " + auth["token"]})
    profile = demo.get("/api/v1/me").json()
    org = profile["user"]["org"]
    try:
        assert profile["provider"] == "fake"
        assert demo.post("/api/v1/settings/test-gemini").status_code == 403
        # Public recorded mode rejects unknown bytes before storage or processing.
        with monkeypatch.context() as parser:
            parser.setattr(
                "app.invoices.inspect",
                lambda *args: pytest.fail("Untrusted public bytes parsed"),
            )
            blocked = demo.post("/api/v1/invoices", files={"file": scan()})
            assert blocked.status_code == 403
            malformed = demo.post("/api/v1/invoices", files={"file": b"%PDF-malformed"})
            assert malformed.status_code == 403
        for data, expected in [(sample(), "ready_for_approval")]:
            j = demo.post("/api/v1/invoices", files={"file": data}).json()["id"]
            with engine.begin() as c:
                sql(
                    c,
                    "UPDATE jobs SET attempts=:a WHERE organization_id=:o",
                    a=attempt - 1,
                    o=org,
                )
            assert tick()
            result = demo.get("/api/v1/invoices/" + j).json()
            assert result["ai_runs"][0]["provider"] == "fake"
            assert result["status"] == expected
        from app.db import digest

        with engine.begin() as c:
            assert not sql(
                c,
                "SELECT 1 FROM rate_limits WHERE key=:k",
                k=digest(("ai:" + org).encode()),
            ).scalar()
    finally:
        with engine.begin() as c:
            sql(c, "UPDATE organizations SET expires_at=now() WHERE id=:o", o=org)
        cleanup()


def test_private_reader_and_admin_check(team, monkeypatch):
    from .test_read import upload

    _, clients = team()
    admin, clerk = clients["admin"], clients["clerk"]
    path = "/api/v1/settings/test-gemini"
    assert admin.post(path).status_code == 403
    monkeypatch.setattr(cfg, "private_provider", "gemini")
    monkeypatch.setattr(cfg, "gemini_api_key", secrets.token_urlsafe())
    monkeypatch.setattr(cfg, "daily_requests", 2)
    calls = []

    def read(self, data, mime):
        calls.append(data)
        return Fake().read(data, mime)

    monkeypatch.setattr(Gemini, "read", read)
    assert clerk.get("/api/v1/me").json()["provider"] == "gemini"
    assert clerk.post(path).status_code == 403
    assert admin.post(path).json() == {"matched": True, "model": cfg.gemini_model}
    invoice = clerk.get(upload(clients, "correct")).json()
    assert invoice["ai_runs"][0]["provider"] == "gemini"
    assert admin.post(path).status_code == 429
    assert calls == [sample(), sample("correct")]
