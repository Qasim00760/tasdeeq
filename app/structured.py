"""Read a small, untrusted UBL attachment; never execute it or verify signatures.

An XML candidate is an additional source, not proof of ZATCA compliance.
Unrecognized attachments, DTDs and ambiguous values fail closed.
"""

from decimal import Decimal
from xml.etree.ElementTree import ParseError

from defusedxml.common import DefusedXmlException
from defusedxml.ElementTree import fromstring

from .extract import HEAD, LINE, Header, Item, Observation, Reading, norm

MAX_XML = 1024 * 1024
NS = {
    "b": "urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2",
    "a": "urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2",
}
ROOT = "{urn:oasis:names:specification:ubl:schema:xsd:Invoice-2}Invoice"


def ubl(data):
    if not 0 < len(data) <= MAX_XML:
        raise ValueError("UBL attachment exceeds the 1 MB XML limit.")
    try:
        root = fromstring(
            data, forbid_dtd=True, forbid_entities=True, forbid_external=True
        )
    except (DefusedXmlException, ParseError, ValueError) as exc:
        raise ValueError("Unsafe or unreadable XML attachment.") from exc
    if root.tag != ROOT:
        raise ValueError("Only a UBL standard invoice XML attachment is supported.")
    # Strict bounds for the subset used here. This isn't full UBL XSD or
    # country-specific signature/clearance validation.
    count = sum(1 for _ in root.iter())
    if count > 12_000:
        raise ValueError("UBL attachment contains too many elements.")
    warnings = []

    def one(node, path, *, currency=None, equivalent_amounts=False):
        values = [
            el.text.strip()
            for el in node.findall(path, NS)
            if el.text
            and el.text.strip()
            and (currency is None or el.get("currencyID") == currency)
        ]
        if len(values) > 1 and equivalent_amounts:
            normalized = [norm("tax_amount", value) for value in values]
            if all(normalized) and len({Decimal(value) for value in normalized}) == 1:
                return values[0]
        if len(values) > 1:
            warnings.append("Repeated XML path: " + path)
            return None
        if values and len(values[0]) <= 3000:
            return values[0]
        return None

    currency = one(root, "b:DocumentCurrencyCode")
    party = "a:AccountingSupplierParty/a:Party/"
    money = "a:LegalMonetaryTotal/"

    # ZATCA uses the same Invoice root for invoices, notes and prepayments.
    # Count actual elements, even empty duplicates; a type cannot be guessed
    # from the root, the displayed label or the settlement currency.
    def strict_code(path):
        nodes = root.findall(path, NS)
        if len(nodes) != 1 or len(nodes[0]) or not nodes[0].text:
            return None, None
        text = nodes[0].text.strip()
        return (text, nodes[0]) if text and len(text) <= 100 else (None, None)

    code, type_node = strict_code("b:InvoiceTypeCode")
    subtype = type_node.get("name") if type_node is not None else None
    profile, _ = strict_code("b:ProfileID")
    country, _ = strict_code(party + "a:PostalAddress/a:Country/b:IdentificationCode")
    document_type = {
        "code": code,
        "subtype": subtype if subtype and len(subtype) <= 100 else None,
        "profile": profile,
        "supplier_country": country,
    }
    if code is None:
        warnings.append("Exactly one explicit XML InvoiceTypeCode is required.")
    elif code != "388":
        warnings.append("XML invoice type is outside the standard tax-invoice pilot.")
    elif subtype != "0100000":
        warnings.append(
            "XML invoice subtype must be standard with no special transaction flags."
        )
    if profile != "reporting:1.0" or country != "SA":
        warnings.append(
            "Only the explicitly identified Saudi standard XML profile is supported."
        )
    prepaid = root.findall(money + "b:PrepaidAmount", NS)
    if (
        any(
            norm("amount_due", n.text) is None
            or Decimal(norm("amount_due", n.text)) != 0
            for n in prepaid
        )
        or len(prepaid) > 1
        or any(
            (n.text or "").strip() == "386"
            for n in root.findall(
                "a:InvoiceLine/a:DocumentReference/b:DocumentTypeCode", NS
            )
        )
    ):
        warnings.append(
            "XML prepayment adjustment requires a separate reconciliation workflow."
        )
    mapped = {
        "type": {
            "388": "invoice",
            "381": "credit_note",
            "383": "other",
            "386": "other",
        }.get(code),
        "invoice_number": one(root, "b:ID"),
        "issue_date": one(root, "b:IssueDate"),
        "issue_time": one(root, "b:IssueTime"),
        "due_date": one(root, "b:DueDate"),
        "currency": currency,
        "po_number": one(root, "a:OrderReference/b:ID"),
        "supplier": one(root, party + "a:PartyLegalEntity/b:RegistrationName")
        or one(root, party + "a:PartyName/b:Name"),
        "tax_number": one(root, party + "a:PartyTaxScheme/b:CompanyID"),
        "buyer": one(
            root,
            "a:AccountingCustomerParty/a:Party/a:PartyLegalEntity/b:RegistrationName",
        ),
        "subtotal": one(root, money + "b:LineExtensionAmount", currency=currency),
        "total": one(root, money + "b:TaxInclusiveAmount", currency=currency),
        "amount_due": one(root, money + "b:PayableAmount", currency=currency),
        "tax_amount": one(
            root, "a:TaxTotal/b:TaxAmount", currency=currency, equivalent_amounts=True
        ),
        "discount": one(root, money + "b:AllowanceTotalAmount", currency=currency),
        "shipping": one(root, money + "b:ChargeTotalAmount", currency=currency),
    }
    fields = {k: norm(k, mapped.get(k)) for k in HEAD}
    for k in (
        "currency",
        "invoice_number",
        "issue_date",
        "supplier",
        "subtotal",
        "total",
        "tax_amount",
    ):
        if not fields[k]:
            warnings.append("Missing or invalid XML " + k)
    nodes = root.findall("a:InvoiceLine", NS)
    if not 1 <= len(nodes) <= 500:
        raise ValueError("UBL invoice must have 1 to 500 lines.")
    lines = []
    for node in nodes:
        qty = node.find("b:InvoicedQuantity", NS)
        base = one(node, "a:Price/b:BaseQuantity")
        if base not in (None, "1", "1.0", "1.00"):
            warnings.append("XML price base quantity is not one.")
        if node.findall("a:AllowanceCharge", NS) or node.findall(
            "a:Price/a:AllowanceCharge", NS
        ):
            warnings.append(
                "XML line allowance or charge requires specialized reconciliation."
            )
        mapped_line = {
            "description": one(node, "a:Item/b:Name"),
            "sku": one(node, "a:Item/a:SellersItemIdentification/b:ID"),
            "quantity": one(node, "b:InvoicedQuantity"),
            "unit": qty.get("unitCode") if qty is not None else None,
            "unit_price": one(node, "a:Price/b:PriceAmount", currency=currency)
            if base in (None, "1", "1.0", "1.00")
            else None,
            "tax_rate": one(node, "a:Item/a:ClassifiedTaxCategory/b:Percent"),
            "line_total": one(node, "b:LineExtensionAmount", currency=currency),
        }
        lines.append({k: norm(k, mapped_line.get(k)) for k in LINE})
    # UBL LineExtensionAmount is net of line VAT; local financial arithmetic
    # still verifies the header total, tax and any supported conditions.
    fields["tax_mode"] = "exclusive"
    return {
        "fields": fields,
        "lines": lines,
        "warnings": sorted(set(warnings)),
        "document_type": document_type,
    }


def attachment(doc):
    count = doc.embfile_count()
    if not count:
        return None
    if count != 1:
        raise ValueError("Upload a PDF with a single UBL XML attachment only.")
    info = doc.embfile_info(0)
    if (
        not str(info.get("filename", "")).lower().endswith(".xml")
        or not 0 < int(info.get("size", 0)) <= MAX_XML
        or not 0 < int(info.get("length", 0)) <= MAX_XML
    ):
        raise ValueError("Unsupported or oversized PDF attachment.")
    return ubl(doc.embfile_get(0))


def reading(candidate):
    # XML values are suggestions with provenance, not verified PDF locations.
    fields = {
        k: Observation(value=v, page=1, source=v) if v else None
        for k, v in candidate["fields"].items()
    }
    return Reading(
        fields=Header.model_validate(fields),
        lines=[Item.model_validate(line) for line in candidate["lines"]],
        multiple=False,
    )
