import pymupdf as pdf
import pytest

from app.extract import inspect, observe
from app.finance import financial_checks
from app.local_read import Local
from app.structured import ubl

XML = b"""<Invoice xmlns="urn:oasis:names:specification:ubl:schema:xsd:Invoice-2"
xmlns:cbc="urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2"
xmlns:cac="urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2">
<cbc:ID>TEST-001</cbc:ID><cbc:IssueDate>2026-03-10</cbc:IssueDate>
<cbc:DocumentCurrencyCode>SAR</cbc:DocumentCurrencyCode>
<cac:OrderReference><cbc:ID>PO-82</cbc:ID></cac:OrderReference>
<cac:AccountingSupplierParty><cac:Party>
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
    supplier = {"name": "Wadi Paper", "tax_number": "300000000000003"}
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
