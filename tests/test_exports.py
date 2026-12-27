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


def test_batch_summary_marks_missing_and_preserves_exact_totals():
    from app.exports import encode

    docs = [
        {
            "id": str(n),
            "fields": {
                "currency": currency,
                "invoice_number": "000127",
                "subtotal": subtotal,
                "tax_amount": "0",
                "total": subtotal,
                "amount_due": due,
            },
            "lines": [],
            "checks": [],
        }
        for n, (currency, subtotal, due) in enumerate(
            [
                ("SAR", "999999999999999999.12345678", "0"),
                ("SAR", "0.01", None),
                (None, "5.00", "5.00"),
            ]
        )
    ]
    w = openpyxl.load_workbook(io.BytesIO(encode(docs, "xlsx", reference="fictional")))
    assert w.sheetnames == ["Batch summary", "Invoices", "Line items", "Check results"]
    summary = w["Batch summary"]
    assert summary["B2"].value == "fictional"
    assert summary["B3"].value == 3 and summary["B4"].value == 0
    assert list(summary.values)[7] == (
        "SAR",
        2,
        0,
        "999999999999999999.13345678",
        "0.00",
        "999999999999999999.13345678",
        "INCOMPLETE (1 missing)",
    )
    assert list(summary.values)[8] == (
        "UNSPECIFIED",
        1,
        0,
        *["INCOMPLETE (currency)"] * 4,
    )
    cell = w["Invoices"].cell(2, HEAD.index("invoice_number") + 2)
    assert cell.value == "000127" and cell.data_type == "s"


def test_private_mixed_currency_batch_identity_and_legacy_cache(team, monkeypatch):
    from uuid import UUID

    import pymupdf as pdf

    from app.db import cfg, digest, engine, js, sql
    from app.exports import encode
    from app.worker import tick

    org, t = team()
    monkeypatch.setattr(cfg, "private_provider", "local")
    monkeypatch.setattr("app.local_read.ocr", lambda *args: "")
    a, c = t["admin"], t["clerk"]
    rows = [
        (
            "000127",
            "Fictional Riyadh A",
            "SA",
            "300000000000003",
            "SAR",
            "100.10",
            "15",
            "15.02",
            "115.12",
            "110.12",
        ),
        (
            "QA-208",
            "Fictional Riyadh B",
            "SA",
            "300000000000013",
            "SAR",
            "200.00",
            "15",
            "30.00",
            "230.00",
            "230.00",
        ),
        (
            "QA-309",
            "Fictional Dubai C",
            "AE",
            "100000000000001",
            "AED",
            "100.00",
            "5",
            "5.00",
            "105.00",
            "100.00",
        ),
    ]
    ids = []
    for n, (
        number,
        supplier,
        country,
        tax_id,
        currency,
        subtotal,
        rate,
        tax,
        total,
        due,
    ) in enumerate(rows):
        po = f"QA-PO-{n}"
        for kind, data in [
            (
                "suppliers",
                f"name,country,tax_number,iban\n{supplier},{country},{tax_id},",
            ),
            (
                "orders",
                f"number,supplier,currency,sku,description,quantity,price\n{po},{supplier},{currency},ITEM,Sample item,1,{subtotal}",
            ),
            (
                "receipts",
                f"reference,po,sku,received_on,quantity\nGRN-{n},{po},ITEM,2026-03-09,1",
            ),
        ]:
            result = a.post("/api/v1/catalog/" + kind, files={"file": data})
            assert result.is_success, result.text
        fields = {
            "type": "invoice",
            "invoice_number": number,
            "supplier": supplier,
            "tax_number": tax_id,
            "currency": currency,
            "issue_date": "2026-03-10",
            "po_number": po,
            "subtotal": subtotal,
            "tax_rate": rate,
            "tax_amount": tax,
            "total": total,
            "amount_due": due,
            "tax_mode": "exclusive",
        }
        with pdf.open() as doc:
            page = doc.new_page()
            page.insert_text(
                (40, 50),
                "FICTIONAL QA - DO NOT PAY\nInvoice\n"
                + "\n".join(
                    f"{k.replace('_', ' ').title()}: {v}" for k, v in fields.items()
                )
                + f"\nITEM Sample item 1 x {subtotal} = {subtotal}",
                fontsize=12,
            )
            raw = doc.tobytes()
        upload_result = c.post(
            "/api/v1/invoices", files={"file": ("fictional.pdf", raw)}
        )
        assert upload_result.status_code == 202, upload_result.text
        assert tick()
        i = upload_result.json()["id"]
        path = "/api/v1/invoices/" + i
        inv = c.get(path).json()
        edited = c.put(
            path,
            json={
                "version": inv["version"],
                "fields": fields,
                "lines": [
                    {
                        "sku": "ITEM",
                        "description": "Sample item",
                        "quantity": "1",
                        "unit_price": subtotal,
                        "line_total": subtotal,
                        "tax_rate": rate,
                    }
                ],
                "finance_review": True,
            },
        )
        assert edited.is_success and edited.json()["status"] == "ready_for_approval", (
            edited.text
        )
        approved = vote(t, path)
        assert approved.is_success and approved.json()["status"] == "approved", (
            approved.text
        )
        ids.append(i)

    def download(selected, fmt="xlsx"):
        response = c.post(
            "/api/v1/exports",
            json={"format": fmt, "ids": selected},
            headers={"Origin": cfg.frontend_url},
        )
        assert response.is_success, response.text
        return response

    def decode(response):
        book = openpyxl.load_workbook(io.BytesIO(response.content))
        summary = book["Batch summary"]
        ref = summary["B2"].value
        assert (
            response.headers["content-disposition"]
            == f'attachment; filename="invoices-{ref}.xlsx"'
        )
        assert (
            "content-disposition"
            in response.headers["access-control-expose-headers"].lower()
        )
        invoice_rows = list(book["Invoices"].values)
        return summary, {
            x[0]: dict(zip(invoice_rows[0], x, strict=True)) for x in invoice_rows[1:]
        }

    first = download(ids)
    repeat = download([ids[2], ids[1], ids[0], ids[0]])
    assert (
        repeat.content == first.content
        and repeat.headers["content-disposition"]
        == first.headers["content-disposition"]
    )
    summary, invoice_rows = decode(first)
    assert summary["B3"].value == 3 and summary["B4"].value == 3
    assert list(summary.values)[7:] == [
        ("AED", 1, 1, "100.00", "5.00", "105.00", "100.00"),
        ("SAR", 2, 2, "300.10", "45.02", "345.12", "340.12"),
    ]
    assert invoice_rows[ids[0]]["invoice_number"] == "000127"
    assert invoice_rows[ids[0]]["total"] == 115.12
    second, overlap = decode(download(ids[:2]))
    assert second["B2"].value != summary["B2"].value
    assert second["B3"].value == 2 and second["B4"].value == 2
    assert list(second.values)[7:] == [
        ("SAR", 2, 2, "300.10", "45.02", "345.12", "340.12")
    ]
    assert overlap[ids[0]] == invoice_rows[ids[0]]

    # Existing cached workbook stays byte-identical. Seed a historical-format
    # snapshot of an already approved/exported invoice in the same fixture org.
    stored = c.get("/api/v1/invoices/" + ids[2]).json()
    legacy = encode(
        [{k: stored[k] for k in ("id", "fields", "lines", "checks")}], "xlsx"
    )
    key = digest(js(["xlsx", [UUID(ids[2])]]).encode())
    with engine.begin() as conn:
        sql(
            conn,
            "INSERT INTO exports(organization_id,key,format,ids,data) VALUES(:o,:k,'xlsx',cast(:ids as jsonb),:d)",
            o=org,
            k=key,
            ids=js([ids[2]]),
            d=legacy,
        )
    assert download([ids[2]]).content == legacy
    assert "Batch summary" not in openpyxl.load_workbook(io.BytesIO(legacy)).sheetnames
