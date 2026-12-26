import io
from datetime import datetime

import openpyxl
import pytest
from fastapi import HTTPException

from app.exports import endpoint
from app.extract import HEAD

from .test_orders import change, vote
from .test_read import upload


def test_exports(team):
    _, t = team()
    _, other = team()
    path = upload(t, "instructions")
    c = t["clerk"]

    def export(fmt, client=c):
        return client.post(
            "/api/v1/exports", json={"ids": [path.split("/")[-1]], "format": fmt}
        )

    assert export("xlsx").status_code == 409
    change(t, path, buyer=" =1+1")
    assert vote(t, path).json()["status"] == "approved"
    assert export("json", other["clerk"]).status_code == 404
    b = export("xlsx")
    assert b.is_success and export("xlsx").content == b.content
    w = openpyxl.load_workbook(io.BytesIO(b.content))
    assert len(w.sheetnames) == 3

    def value(k):
        return w.worksheets[0].cell(2, HEAD.index(k) + 2).value

    assert isinstance(value("issue_date"), datetime) and value("total") == 552
    assert value("buyer").startswith("'")
    assert "'=1+1" in export("csv").content.decode()
    assert export("json").json()[0]["fields"]["total"] == "552"
    assert c.get("/api/v1/overview").json()["totals"] == [
        {"currency": "SAR", "total": "552"}
    ]
    assert (
        c.put(
            path,
            json={"version": c.get(path).json()["version"], "fields": {}, "lines": []},
        ).status_code
        == 409
    )


@pytest.mark.parametrize(
    "url",
    [
        "https://127.0.0.1",
        "https://10.1.2.3",
        "https://[::1]",
        "http://example.com",
        "https://169.254.169.254",
    ],
)
def test_private(url):
    with pytest.raises(HTTPException):
        endpoint(url)


def test_settings(team):
    _, t = team()
    assert t["clerk"].get("/api/v1/settings").status_code == 403
    a = t["admin"]
    conf = a.get("/api/v1/settings").json()["config"]
    conf["price"] = "0.5"
    assert a.put("/api/v1/settings", json=conf).is_success
    assert a.get("/api/v1/settings").json()["config"] == conf


def test_signed_webhook_with_transient_failure(team, monkeypatch):
    import hmac
    import secrets
    import socket
    from unittest.mock import MagicMock

    from app import exports
    from app.db import cfg, engine, sql
    from app.worker import tick

    o, t = team()
    path = upload(t, "instructions")
    assert vote(t, path).json()["status"] == "approved"
    monkeypatch.setattr(cfg, "webhook_secret", secrets.token_urlsafe())
    monkeypatch.setattr(
        exports.socket,
        "getaddrinfo",
        lambda *a, **kw: [(socket.AF_INET, 0, 0, "", ("8.8.8.8", 443))],
    )
    pool = MagicMock()
    pool.return_value.__enter__.return_value.urlopen.side_effect = [
        MagicMock(status=503),
        MagicMock(status=204),
    ]
    monkeypatch.setattr(exports.urllib3, "HTTPSConnectionPool", pool)
    a = t["admin"]
    config = a.get("/api/v1/settings").json()["config"]
    assert a.put(
        "/api/v1/settings",
        json={**config, "webhook": "https://example.invalid/payables"},
    ).is_success
    payload = {"format": "webhook", "ids": [path.split("/")[-1]]}
    for _ in range(2):
        assert a.post("/api/v1/exports", json=payload).is_success
    assert tick() and not tick()
    with engine.begin() as c:
        sql(c, "UPDATE jobs SET available=now() WHERE organization_id=:o", o=o)
    assert tick() and not tick()
    post = pool.return_value.__enter__.return_value.urlopen
    assert post.call_count == 2
    for call in post.call_args_list:
        h = call.kwargs["headers"]
        assert (
            h["X-Signature"]
            == hmac.digest(
                cfg.webhook_secret.encode(),
                h["X-Timestamp"].encode() + b"." + call.kwargs["body"],
                "sha256",
            ).hex()
        )
        assert not call.kwargs["redirect"]
    assert [e["action"] for e in a.get(path).json()["history"]][:2] == [
        "Webhook delivered",
        "Webhook failed",
    ]


def test_excel_preserves_amount_beyond_excel_precision():
    from app.exports import encode

    data = encode(
        [
            {
                "id": "fictional",
                "fields": {
                    "total": "1234567890123456.78",
                    "subtotal": "123456789012.34",
                },
                "lines": [],
                "checks": [],
            }
        ],
        "xlsx",
    )
    sheet = openpyxl.load_workbook(io.BytesIO(data))["Invoices"]
    assert sheet.cell(2, HEAD.index("total") + 2).value == "1234567890123456.78"
    assert sheet.cell(2, HEAD.index("subtotal") + 2).value == 123456789012.34
