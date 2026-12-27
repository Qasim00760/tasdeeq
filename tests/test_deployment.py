import secrets
from uuid import uuid4

import httpx
from fastapi.testclient import TestClient

from app.db import Config, cfg, database_connection
from app.files import storage
from app.main import app


def test_session_pooler():
    password = secrets.token_urlsafe() + "@:/%?#"
    uri = (
        "postgresql://postgres.ref@"
        + "aws-0-us-east-1.pooler.supabase.com:5432/postgres"
    )
    url = database_connection(
        Config(
            database_url=uri.replace("@", ":[YOUR-PASSWORD]@"),
            database_password=password,
        )
    )
    assert url.drivername == "postgresql+psycopg"
    assert url.password == password
    assert url.username == "postgres.ref"
    assert url.host == "aws-0-us-east-1.pooler.supabase.com"
    assert url.port == 5432 and url.database == "postgres"
    assert url.query["sslmode"] == "require"
    assert password not in str(url)


def test_storage_private_read(monkeypatch):
    key = "sb_secret_" + secrets.token_urlsafe()
    monkeypatch.setattr(cfg, "local_files", False)
    monkeypatch.setattr(cfg, "supabase_url", "https://project.example/")
    monkeypatch.setattr(cfg, "supabase_service_role_key", key)
    monkeypatch.setattr(cfg, "storage_bucket", "invoices")
    org, invoice = uuid4(), uuid4()

    def download(url, headers, timeout):
        assert (
            url
            == f"https://project.example/storage/v1/object/authenticated/invoices/{org}/{invoice}"
        )
        assert headers == {"apikey": key}
        return httpx.Response(200, request=httpx.Request("GET", url), content=b"sample")

    monkeypatch.setattr(httpx, "get", download)
    assert storage("get", org, invoice) == b"sample"


def test_cors_only_configured_origin():
    client = TestClient(app)
    for origin in (cfg.frontend_url, "https://unrelated.invalid"):
        response = client.options(
            "/api/v1/demo",
            headers={
                "Origin": origin,
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "authorization,content-type",
            },
        )
        if origin == cfg.frontend_url:
            assert response.headers["access-control-allow-origin"] == origin
        else:
            assert "access-control-allow-origin" not in response.headers


def test_verified_storage_hash_and_missing(tmp_path, monkeypatch):
    import pytest

    from app.db import digest
    from app.files import SourceIntegrityError, verified_storage

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(cfg, "local_files", True)
    org, invoice = uuid4(), uuid4()
    with pytest.raises(SourceIntegrityError, match="missing"):
        verified_storage(org, invoice, digest(b"correct"))
    storage("put", org, invoice, b"correct")
    assert verified_storage(org, invoice, digest(b"correct")) == b"correct"
    storage("put", org, invoice, b"wrong")
    with pytest.raises(SourceIntegrityError, match="recorded hash"):
        verified_storage(org, invoice, digest(b"correct"))
