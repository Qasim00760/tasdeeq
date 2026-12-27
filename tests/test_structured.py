import pymupdf as pdf
import pytest

from app.extract import inspect, observe
from app.finance import financial_checks
from app.local_read import Local
from app.structured import ubl

XML = b"""<Invoice xmlns="urn:oasis:names:specification:ubl:schema:xsd:Invoice-2"
xmlns:cbc="urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2"
xmlns:cac="urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2">
<cbc:ProfileID>reporting:1.0</cbc:ProfileID>
<cbc:ID>TEST-001</cbc:ID><cbc:IssueDate>2026-03-10</cbc:IssueDate>
<cbc:InvoiceTypeCode name="0100000">388</cbc:InvoiceTypeCode>
<cbc:DocumentCurrencyCode>SAR</cbc:DocumentCurrencyCode>
<cac:OrderReference><cbc:ID>PO-82</cbc:ID></cac:OrderReference>
<cac:AccountingSupplierParty><cac:Party>
  <cac:PostalAddress><cac:Country><cbc:IdentificationCode>SA</cbc:IdentificationCode></cac:Country></cac:PostalAddress>
  <cac:PartyLegalEntity><cbc:RegistrationName>Wadi Paper</cbc:RegistrationName></cac:PartyLegalEntity>
  <cac:PartyTaxScheme><cbc:CompanyID>300000000000003</cbc:CompanyID></cac:PartyTaxScheme>
</cac:Party></cac:AccountingSupplierParty>
<cac:TaxTotal><cbc:TaxAmount currencyID="SAR">180.00</cbc:TaxAmount></cac:TaxTotal>
<cac:TaxTotal><cbc:TaxAmount currencyID="SAR">180</cbc:TaxAmount></cac:TaxTotal>
<cac:LegalMonetaryTotal><cbc:LineExtensionAmount currencyID="SAR">1200.00</cbc:LineExtensionAmount>
<cbc:TaxInclusiveAmount currencyID="SAR">1380.00</cbc:TaxInclusiveAmount>
<cbc:PayableAmount currencyID="SAR">1380.00</cbc:PayableAmount></cac:LegalMonetaryTotal>
<cac:InvoiceLine><cbc:InvoicedQuantity unitCode="EA">2</cbc:InvoicedQuantity>
<cbc:LineExtensionAmount currencyID="SAR">1200.00</cbc:LineExtensionAmount>
<cac:Item><cbc:Name>Archive boxes</cbc:Name><cac:SellersItemIdentification><cbc:ID>BX1</cbc:ID></cac:SellersItemIdentification>
<cac:ClassifiedTaxCategory><cbc:Percent>15</cbc:Percent></cac:ClassifiedTaxCategory></cac:Item>
<cac:Price><cbc:PriceAmount currencyID="SAR">600.00</cbc:PriceAmount></cac:Price></cac:InvoiceLine>
</Invoice>"""


def embedded(data=XML, total="1380.00", name="invoice.xml"):
    with pdf.open() as doc:
        page = doc.new_page()
        page.insert_text(
            (40, 50),
            f"Invoice\nInvoice number: TEST-001\nSupplier: Wadi Paper\nTotal: {total} SAR\nCurrency: SAR",
        )
        doc.embfile_add(name, data, filename=name)
        return doc.tobytes()


def test_structured_without_external_provider():
    candidate = ubl(XML)
    assert candidate["warnings"] == []
    assert candidate["fields"]["total"] == "1380.00"
    assert candidate["lines"][0]["sku"] == "BX1"
    assert candidate["lines"][0]["tax_rate"] == "15"
    data = embedded()
    assert inspect(data) == ("application/pdf", 1)
    reading, usage = Local().read(data, "application/pdf")
    assert not usage and reading.fields.invoice_number.value == "TEST-001"
    f, lines, _, meta = observe(reading, data, "application/pdf")
    assert meta["embedded_ubl"]["visual_conflicts"] == []
    meta["finance_review"] = True
    supplier = {"name": "Wadi Paper", "tax_number": "300000000000003", "country": "SA"}
    issues = []
    financial_checks(f, lines, supplier, [], meta, issues)
    assert not any(x["code"].startswith("finance_xml") for x in issues)
    financial_checks({**f, "total": "1300"}, lines, supplier, [], meta, issues)
    assert any(x["code"] == "finance_xml_disagreement" for x in issues)


def test_visible_pdf_and_xml_disagree():
    data = embedded(total="1300.00")
    reading, _ = Local().read(data, "application/pdf")
    f, lines, _, meta = observe(reading, data, "application/pdf")
    assert "total" in meta["embedded_ubl"]["visual_conflicts"]
    issues = []
    financial_checks(f, lines, None, [], {**meta, "finance_review": True}, issues)
    assert any(x["code"] == "finance_xml_source" for x in issues)


@pytest.mark.parametrize(
    "raw,name",
    [
        (
            b'<!DOCTYPE Invoice [<!ENTITY x SYSTEM "file:///etc/passwd">]><Invoice>&x;</Invoice>',
            "invoice.xml",
        ),
        (XML, "executable.bin"),
        (b"x" * (1024 * 1024 + 1), "invoice.xml"),
    ],
)
def test_unsafe_attachments_rejected(raw, name):
    with pytest.raises(ValueError):
        inspect(embedded(raw, name=name))


TYPE = b'<cbc:InvoiceTypeCode name="0100000">388</cbc:InvoiceTypeCode>'
TYPE_CASES = [
    (b"", None),
    (b"<cbc:InvoiceTypeCode/>" + TYPE, None),
    (TYPE + TYPE, None),
    (TYPE.replace(b"388", b"381"), "credit_note"),
    (TYPE.replace(b"388", b"383"), "other"),
    (TYPE.replace(b"388", b"386"), "other"),
    (TYPE.replace(b"388", b"380"), None),
    (TYPE.replace(b"388", b"999"), None),
    (b"<cbc:InvoiceTypeCode>388</cbc:InvoiceTypeCode>", "invoice"),
    (TYPE.replace(b"0100000", b"0200000"), "invoice"),
    (TYPE.replace(b"0100000", b"0100100"), "invoice"),
]


@pytest.mark.parametrize("type_xml, expected", TYPE_CASES)
def test_structured_document_type_boundary(type_xml, expected):
    raw = XML.replace(TYPE, type_xml)
    candidate = ubl(raw)
    assert candidate["fields"]["type"] == expected
    assert candidate["warnings"]
    data = embedded(raw)
    reading, _ = Local().read(data, "application/pdf")
    f, lines, _, meta = observe(reading, data, "application/pdf")
    # Relabeling a source cannot turn a note or unclear type into an invoice.
    issues = []
    supplier = {"name": "Wadi Paper", "tax_number": "300000000000003", "country": "SA"}
    financial_checks(
        {**f, "type": "invoice"},
        lines,
        supplier,
        [],
        {**meta, "finance_review": True},
        issues,
    )
    assert any(
        x["code"] == "finance_xml_source" and x["severity"] == "block" for x in issues
    )


@pytest.mark.parametrize(
    "raw",
    [
        XML.replace(b"reporting:1.0", b"unknown"),
        XML.replace(b"<cbc:ProfileID>reporting:1.0</cbc:ProfileID>", b""),
        XML.replace(b">SA</cbc:IdentificationCode>", b">AE</cbc:IdentificationCode>"),
        XML.replace(
            b"<cbc:PayableAmount",
            b'<cbc:PrepaidAmount currencyID="SAR">10</cbc:PrepaidAmount><cbc:PayableAmount',
        ),
        XML.replace(
            b"<cac:InvoiceLine>",
            b"<cac:InvoiceLine><cac:DocumentReference><cbc:DocumentTypeCode>386</cbc:DocumentTypeCode></cac:DocumentReference>",
        ),
    ],
)
def test_structured_unsupported_profile_and_prepayment(raw):
    assert ubl(raw)["warnings"]


def test_structured_supplier_master_country_not_currency():
    candidate = ubl(XML)
    assert not candidate["warnings"]
    source = {"embedded_ubl": candidate, "finance_review": True}
    for country in ("AE", "PK", None):
        issues = []
        supplier = {
            "name": "Wadi Paper",
            "tax_number": "300000000000003",
            "country": country,
        }
        financial_checks(
            candidate["fields"], candidate["lines"], supplier, [], source, issues
        )
        assert any(x["code"] == "finance_xml_source" for x in issues)


@pytest.mark.parametrize(
    "type_xml",
    [
        b"",
        TYPE.replace(b"388", b"381"),
        TYPE.replace(b"388", b"383"),
        TYPE.replace(b"388", b"386"),
        TYPE.replace(b"0100000", b"0200000"),
    ],
)
def test_out_of_scope_source_cannot_be_approved_or_exported(
    team, monkeypatch, type_xml
):
    from app.db import engine, sql
    from app.worker import tick

    from .test_finance import configure_finance, receipt, review
    from .test_orders import vote

    org, t = team()
    original = Local.read
    configure_finance(t, monkeypatch)
    monkeypatch.setattr(Local, "read", original)
    assert receipt(t, "STRUCT-GRN", 2).is_success
    r = t["clerk"].post(
        "/api/v1/invoices",
        files={"file": ("structured.pdf", embedded(XML.replace(TYPE, type_xml)))},
    )
    assert r.status_code == 202, r.text
    assert tick()
    i = r.json()["id"]
    path = "/api/v1/invoices/" + i
    result = review(t, path, type="invoice")
    assert result["status"] == "needs_review"
    assert any(x["code"] == "finance_xml_source" for x in result["checks"])
    assert vote(t, path).status_code == 409
    # A stored record approved by an older implementation also cannot export.
    with engine.begin() as c:
        sql(
            c,
            "UPDATE invoices SET status='approved',detail=detail || jsonb_build_object('finance_approved',true) WHERE organization_id=:o AND id=:i",
            o=org,
            i=i,
        )
    result = t["clerk"].post("/api/v1/exports", json={"format": "xlsx", "ids": [i]})
    assert result.status_code == 409
    assert "profile" in result.json()["error"]["message"]
