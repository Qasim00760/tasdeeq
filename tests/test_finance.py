import pytest

from app.db import cfg
from app.extract import Fake, Fallback, Gemini
from app.local_read import Local, candidates
from app.worker import tick

from .test_orders import vote
from .test_providers import scan
from .test_read import upload


def test_local_candidates_arabic_and_conflicting_labels():
    r = candidates(
        [
            "رقم الفاتورة: INV-٢٠١\nالإجمالي: ١٬٣٨٠٫٠٠\nالعملة: SAR\nSupplier: Wadi Paper",
            "Invoice number: INV-202",
        ]
    )
    assert r.fields.invoice_number is None
    assert r.multiple
    assert r.fields.total.value == "1380.00"
    assert r.fields.currency.value == "SAR"
    assert r.fields.supplier.value == "Wadi Paper"
    assert not r.lines and r.fields.tax_number is None


def test_private_provider_privacy_guard(team, monkeypatch):
    _, t = team()
    c = t["clerk"]
    assert c.post("/api/v1/invoices", files={"file": scan()}).status_code == 403
    monkeypatch.setattr(cfg, "private_provider", "local")
    # Simulate unprocessed private job as a deployment changes provider.
    r = c.post("/api/v1/invoices", files={"file": scan()})
    assert r.status_code == 202
    monkeypatch.setattr(cfg, "private_provider", "gemini")
    monkeypatch.setattr(
        Gemini, "read", lambda *args: pytest.fail("Private image transmitted")
    )
    monkeypatch.setattr(
        Fallback, "read", lambda *args: pytest.fail("Private image transmitted")
    )
    assert c.post("/api/v1/invoices", files={"file": scan()}).status_code == 403
    assert tick()
    inv = c.get("/api/v1/invoices/" + r.json()["id"]).json()
    assert inv["status"] == "failed" and "permission" in inv["failure"]


def configure_finance(t, monkeypatch):
    monkeypatch.setattr(cfg, "private_provider", "local")
    monkeypatch.setattr(Local, "read", lambda self, data, mime: Fake().read(data, mime))
    a = t["admin"]
    for kind, data in [
        ("suppliers", "name,country,tax_number,iban\nWadi Paper,SA,300000000000003,"),
        (
            "orders",
            "number,supplier,currency,sku,description,quantity,price\nPO-82,Wadi Paper,SAR,BX1,Archive boxes,5,600",
        ),
    ]:
        assert a.post("/api/v1/catalog/" + kind, files={"file": data}).is_success


def receipt(t, reference, qty):
    return t["admin"].post(
        "/api/v1/catalog/receipts",
        files={
            "file": f"reference,po,sku,received_on,quantity\n{reference},PO-82,BX1,2026-03-09,{qty}"
        },
    )


def review(t, path, *, confirmed=True, **changes):
    c = t["clerk"]
    inv = c.get(path).json()
    result = c.put(
        path,
        json={
            "version": inv["version"],
            "fields": {**inv["fields"], "tax_mode": "exclusive", **changes},
            "lines": inv["lines"],
            "finance_review": confirmed,
        },
    )
    assert result.is_success, result.text
    return result.json()


def test_financial_receipts_attestation_approval_export(team, monkeypatch):
    _, t = team()
    configure_finance(t, monkeypatch)
    path = upload(t)
    c = t["clerk"]
    assert c.get("/api/v1/me").json()["financial_mode"]
    inv = review(t, path, confirmed=False)
    assert inv["status"] == "needs_review"
    assert {"finance_review", "receipt_shortage"} <= {x["code"] for x in inv["checks"]}
    assert (
        t["admin"]
        .post(
            path + "/override",
            json={
                "version": inv["version"],
                "code": "receipt_shortage",
                "reason": "test",
            },
        )
        .status_code
        == 403
    )
    assert vote(t, path).status_code == 409
    assert receipt(t, "GRN-01", 1).is_success
    assert receipt(t, "GRN-01", 1).status_code == 422
    assert receipt(t, "GRN-99", 5).status_code == 422
    assert review(t, path)["status"] == "needs_review"
    assert receipt(t, "GRN-02", 1).is_success
    # Incorrect tax amount plus matching header total cannot pass.
    inv = review(t, path, tax_amount="100", total="1300")
    assert any(x["code"] == "finance_tax" for x in inv["checks"])
    inv = review(t, path, tax_amount="180", total="1380")
    assert inv["status"] == "ready_for_approval", inv["checks"]
    # Confirmation does not persist across unconfirmed edits.
    assert review(t, path, confirmed=False)["status"] == "needs_review"
    assert review(t, path)["status"] == "ready_for_approval"
    approved = vote(t, path).json()
    assert approved["status"] == "approved" and approved["detail"]["finance_approved"]
    r = c.post("/api/v1/exports", json={"format": "xlsx", "ids": [approved["id"]]})
    assert r.is_success
    assert c.get(path).json()["status"] == "exported"


def test_financial_mode_does_not_export_old_demo_style_approval(team, monkeypatch):
    _, t = team()
    path = upload(t, "instructions")
    approved = vote(t, path).json()
    assert approved["status"] == "approved"
    monkeypatch.setattr(cfg, "private_provider", "local")
    assert (
        t["clerk"]
        .post("/api/v1/exports", json={"format": "xlsx", "ids": [approved["id"]]})
        .status_code
        == 409
    )


def test_receipt_tenant_isolation_and_supplier_id(team, monkeypatch):
    _, t = team()
    _, other = team()
    configure_finance(t, monkeypatch)
    assert receipt(t, "GRN-01", 2).is_success
    assert other["clerk"].get("/api/v1/catalog/receipts").json() == []
    assert receipt(other, "GRN-02", 2).status_code == 422
    bad = t["admin"].post(
        "/api/v1/catalog/suppliers",
        files={
            "file": "name,country,tax_number,iban\nDifferent name,SA,300000000000003,"
        },
    )
    assert bad.status_code == 422
    path = upload(t)
    inv = review(t, path, tax_number="300000000000013")
    assert inv["status"] == "needs_review"
    assert "finance_supplier_tax" in {x["code"] for x in inv["checks"]}


def test_local_provider_reads_digital_pdf(monkeypatch):
    import pymupdf as pdf

    monkeypatch.setattr("app.local_read.ocr", lambda *args: "")
    with pdf.open() as doc:
        page = doc.new_page()
        page.insert_text(
            (50, 70),
            "Invoice\nInvoice number: INV-201\nSupplier: Wadi Paper\nTotal: 1380.00 SAR\nCurrency: SAR",
        )
        data = doc.tobytes()
    r, usage = Local().read(data, "application/pdf")
    assert not usage
    assert r.fields.invoice_number.value == "INV-201"
    assert r.fields.total.value == "1380.00"
    assert r.fields.supplier.value == "Wadi Paper"
    assert r.fields.type.value == "invoice"


def test_real_local_ocr_of_clean_scan():
    import shutil

    import pymupdf as pdf

    from app.extract import render

    if shutil.which("tesseract") is None:
        pytest.skip("Local OCR binary not installed; CI installs both language packs.")
    with pdf.open() as doc:
        page = doc.new_page(width=420, height=240)
        page.insert_text(
            (20, 35),
            "Invoice number: QC-201\nSupplier: Wadi Paper\nSubtotal: 1200.00\nTax amount: 180.00\nTotal: 1380.00 SAR",
            fontsize=16,
        )
        data = doc.tobytes()
    import io

    output = io.BytesIO()
    render(data, "application/pdf").save(output, format="PNG")
    r, _ = Local().read(output.getvalue(), "image/png")
    assert r.fields.invoice_number.value == "QC-201"
    assert r.fields.subtotal.value == "1200.00"
    assert r.fields.total.value == "1380.00"


def test_financial_pilot_does_not_ignore_material_warnings(team, monkeypatch):
    _, t = team()
    configure_finance(t, monkeypatch)
    path = upload(t)
    assert receipt(t, "GRN-01", 2).is_success
    result = review(t, path, issue_date="2099-01-01")
    assert result["status"] == "needs_review"
    assert any(
        x["code"] == "future" and x["severity"] == "block" for x in result["checks"]
    )
    assert vote(t, path).status_code == 409
    result = review(
        t, path, issue_date="2026-03-10", tax_rate="10", tax_amount="120", total="1320"
    )
    assert any(
        x["code"] == "rate" and x["severity"] == "block" for x in result["checks"]
    )
    assert result["status"] == "needs_review"


def test_local_reader_never_treats_buyer_tax_id_as_supplier_tax_id():
    r = candidates(["Buyer tax number: 301111111111113\n300000000000003 الرقم الضريبي"])
    assert r.fields.tax_number.value == "300000000000003"
    assert r.fields.buyer_tax_number.value == "301111111111113"
    r = candidates(["Buyer tax number: 301111111111113"])
    assert r.fields.tax_number is None


def test_financial_pilot_holds_excess_money_and_unit_precision():
    from app.finance import financial_checks

    issues = []
    financial_checks({"total": "1380.005"}, [], None, [], {}, issues)
    assert {x["code"] for x in issues} == {"finance_precision"}
    issues = []
    financial_checks({"total": "1234567890123456.78"}, [], None, [], {}, issues)
    assert {x["code"] for x in issues} == {"finance_precision"}
    issues = []
    financial_checks(
        {"total": "1380.00"}, [{"quantity": "1.0000001"}], None, [], {}, issues
    )
    assert {x["code"] for x in issues} == {"finance_precision"}


def test_financial_source_integrity_blocks_approval_and_export(team, monkeypatch):
    from app.files import storage

    org, t = team()
    configure_finance(t, monkeypatch)
    path = upload(t)
    c = t["clerk"]
    invoice_id = path.split("/")[-1]
    original = storage("get", org, invoice_id)
    assert receipt(t, "GRN-source", 2).is_success
    assert review(t, path)["status"] == "ready_for_approval"
    storage("put", org, invoice_id, b"changed original", "application/pdf")
    link = "/api/v1" + c.get(path + "/ticket").json()["path"]
    assert c.get(link).status_code == 409
    decision = vote(t, path)
    assert decision.status_code == 409
    assert "recorded hash" in decision.json()["error"]["message"]
    assert not c.get(path).json()["approvals"]
    storage("put", org, invoice_id, original, "application/pdf")
    assert vote(t, path).json()["status"] == "approved"
    payload = {"format": "xlsx", "ids": [invoice_id]}
    first = c.post("/api/v1/exports", json=payload)
    assert first.is_success
    storage("delete", org, invoice_id)
    blocked = c.post("/api/v1/exports", json=payload)
    assert blocked.status_code == 409
    assert "missing" in blocked.json()["error"]["message"]
    storage("put", org, invoice_id, original, "application/pdf")
    assert c.post("/api/v1/exports", json=payload).content == first.content


def test_reader_rejects_replaced_original_before_provider_call(team, monkeypatch):
    from app.files import storage

    from .test_read import sample

    org, t = team()
    c = t["clerk"]
    r = c.post("/api/v1/invoices", files={"file": sample()})
    assert r.status_code == 202
    i = r.json()["id"]
    storage("put", org, i, sample("instructions"), "application/pdf")
    monkeypatch.setattr(
        Fake, "read", lambda *a: pytest.fail("Reader called on mismatched source")
    )
    assert tick()
    inv = c.get("/api/v1/invoices/" + i).json()
    assert inv["status"] == "failed"
    assert "recorded hash" in inv["failure"]
