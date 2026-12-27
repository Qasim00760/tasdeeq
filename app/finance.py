"""Fail-closed controls for the private, human-reviewed AP pilot."""

import re
from decimal import ROUND_HALF_UP, Decimal

from .extract import NUM, norm
from .rules import key, money


def iban_valid(value):
    iban = norm("iban", value)
    if not iban or not re.fullmatch(r"[A-Z]{2}[0-9]{2}[A-Z0-9]+", iban):
        return False
    sizes = {"SA": 24, "AE": 23, "PK": 24}
    if sizes.get(iban[:2]) != len(iban):
        return False
    moved = iban[4:] + iban[:4]
    number = "".join(str(ord(c) - 55) if c.isalpha() else c for c in moved)
    return int(number) % 97 == 1


def structured_profile_ok(embedded, supplier):
    # Legacy candidates without explicit type evidence must be reread rather
    # than inheriting approval eligibility. Jurisdiction comes from the
    # source and verified supplier master, not the settlement currency.
    if not embedded:
        return True
    return (
        bool(supplier)
        and supplier.get("country") == "SA"
        and embedded.get("document_type")
        == {
            "code": "388",
            "subtype": "0100000",
            "profile": "reporting:1.0",
            "supplier_country": "SA",
        }
        and embedded.get("fields", {}).get("type") == "invoice"
        and not embedded.get("warnings")
        and not embedded.get("visual_conflicts")
    )


def financial_checks(f, lines, supplier, prior, meta, issues):
    def hold(code, msg, **facts):
        issues.append(
            {"code": code, "message": msg, "severity": "block", "facts": facts}
        )

    # These currencies settle to two decimal places. Require exact cent amounts
    # and bounded quantities/prices so a spreadsheet cannot silently lose cents.
    # Additional precision requires a separately supported workflow.
    def supported_precision(k, value):
        if value is None:
            return True
        amount = money(value).normalize()
        decimals = max(0, -amount.as_tuple().exponent)
        if k in {"quantity", "unit_price"}:
            return abs(amount) < Decimal("1000000000") and decimals <= 6
        if k == "tax_rate":
            return abs(amount) <= 100 and decimals <= 6
        return abs(amount) < Decimal("1000000000000") and decimals <= 2

    unsupported = [
        k for k in sorted(NUM & f.keys()) if not supported_precision(k, f[k])
    ] + [
        f"line_{n}_{k}"
        for n, line in enumerate(lines, 1)
        for k in sorted(NUM & line.keys())
        if not supported_precision(k, line[k])
    ]
    if unsupported:
        hold(
            "finance_precision",
            "Amounts must use currency cent precision; quantities and unit prices are limited to six decimals and supported magnitudes.",
            fields=unsupported,
        )
        return

    if not meta.get("finance_review"):
        hold(
            "finance_review",
            "A clerk must compare every header and line with the source, then explicitly confirm the full review.",
        )
    if f.get("type") != "invoice":
        hold(
            "finance_type",
            "This pilot handles standard positive invoices only. Reconcile credit or debit notes separately.",
        )
    if f.get("currency") not in ("SAR", "AED", "PKR"):
        hold("finance_currency", "Use a supported currency (SAR, AED or PKR).")
    if money(f.get("total")) <= 0:
        hold("finance_total", "Enter a positive invoice total.")
    if (
        f.get("subtotal") is None
        or f.get("tax_amount") is None
        or not f.get("tax_mode")
    ):
        hold(
            "finance_amounts",
            "Enter subtotal, tax amount (including zero), and tax mode.",
        )
    if f.get("tax_mode") not in ("exclusive", "exempt"):
        hold(
            "finance_tax_mode",
            "Only explicitly tax-exclusive or exempt invoices are supported by this pilot.",
        )
    if money(f.get("discount")) or money(f.get("shipping")):
        hold(
            "finance_adjustments",
            "Header discounts and shipping require separate tax reconciliation outside this pilot.",
        )
    if f.get("amount_due") is not None and not 0 <= money(f["amount_due"]) <= money(
        f.get("total")
    ):
        hold(
            "finance_due_amount",
            "Amount due must be between zero and the invoice total.",
        )
    if not supplier:
        hold("finance_supplier", "Supplier must exist in the verified supplier master.")
    else:
        if supplier.get("name") and supplier["name"] != f.get("supplier"):
            hold(
                "finance_supplier_name",
                "Use the verified supplier master name exactly.",
            )
        tax = norm("tax_number", supplier.get("tax_number"))
        if not tax or tax != f.get("tax_number"):
            hold(
                "finance_supplier_tax",
                "Supplier tax ID must match the verified supplier master.",
                registered=tax,
                printed=f.get("tax_number"),
            )
        if f.get("iban") and (
            not iban_valid(f["iban"]) or norm("iban", supplier.get("iban")) != f["iban"]
        ):
            hold(
                "finance_bank",
                "Printed IBAN must be valid and match the verified supplier master. Confirm any change through an independent channel.",
            )
    for other in prior:
        old = other["fields"]
        if (
            f.get("tax_number")
            and f.get("tax_number") == old.get("tax_number")
            and f.get("invoice_number")
            and key(f.get("invoice_number")) == key(old.get("invoice_number"))
            and key(f.get("supplier")) != key(old.get("supplier"))
        ):
            hold(
                "finance_duplicate_tax",
                "Invoice number already exists for this supplier tax ID under another name.",
                invoice=str(other["id"]),
            )
    if not f.get("po_number"):
        hold(
            "finance_po", "This pilot requires an approved purchase order and receipts."
        )
    if not lines:
        hold("finance_lines", "Enter all invoice lines; totals alone are insufficient.")
    tax_sum = Decimal(0)
    subtotal = Decimal(0)
    complete = bool(lines)
    for n, line in enumerate(lines, 1):
        if any(
            line.get(k) is None
            for k in ("description", "sku", "quantity", "unit_price", "line_total")
        ):
            hold(
                "finance_line_fields",
                f"Line {n}: enter description, exact PO SKU, quantity, unit price and line total.",
                line=n,
            )
            complete = False
            continue
        qty, price, amount = (
            money(line[k]) for k in ("quantity", "unit_price", "line_total")
        )
        rate_text = (
            line.get("tax_rate")
            if line.get("tax_rate") is not None
            else f.get("tax_rate")
        )
        if f.get("tax_mode") == "exempt" and rate_text is None:
            rate_text = "0"
        if rate_text is None:
            hold(
                "finance_line_tax",
                f"Line {n}: confirm the tax rate, including zero.",
                line=n,
            )
            complete = False
            continue
        rate = money(rate_text)
        if (
            qty <= 0
            or price < 0
            or amount < 0
            or rate < 0
            or rate > 100
            or money(line.get("discount")) < 0
            or (f.get("tax_mode") == "exempt" and rate != 0)
            or (f.get("tax_mode") == "exclusive" and rate == 0)
        ):
            hold(
                "finance_line_value",
                f"Line {n}: quantity, price, discount or tax rate is outside the supported range.",
                line=n,
            )
            complete = False
            continue
        expected_line = qty * price - money(line.get("discount"))
        if abs(amount - expected_line) > Decimal("0.02"):
            hold(
                "finance_line_arithmetic",
                f"Line {n}: quantity times price minus discount does not equal its total.",
                line=n,
            )
        subtotal += amount
        tax_sum += (amount * rate / 100).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
    if complete:
        if abs(
            money(f.get("total"))
            - money(f.get("subtotal"))
            - money(f.get("tax_amount"))
        ) > Decimal("0.02"):
            hold("finance_header_total", "Subtotal plus tax must reconcile to total.")
        if abs(subtotal - money(f.get("subtotal"))) > Decimal("0.02"):
            hold(
                "finance_subtotal",
                "Reviewed line totals must reconcile to the subtotal.",
            )
        if abs(tax_sum - money(f.get("tax_amount"))) > Decimal("0.02"):
            hold(
                "finance_tax",
                "Tax amount does not reconcile with reviewed line rates.",
                calculated=str(tax_sum),
                printed=f.get("tax_amount"),
            )
    embedded = meta.get("embedded_ubl")
    if embedded:
        if not structured_profile_ok(embedded, supplier):
            hold(
                "finance_xml_source",
                "Embedded XML is incomplete, unsupported, not a verified supplier-country profile, or conflicts with the visible invoice. Request a corrected source document.",
                warnings=embedded.get("warnings"),
                conflicts=embedded.get("visual_conflicts"),
            )

        def agrees(k, expected, actual):
            if expected is None:
                return True
            if actual is None:
                return False
            if k in NUM:
                return money(expected) == money(actual)
            return norm(k, expected) == norm(k, actual)

        differences = [
            k
            for k in (
                "type",
                "invoice_number",
                "issue_date",
                "currency",
                "po_number",
                "tax_number",
                "subtotal",
                "tax_amount",
                "total",
                "amount_due",
                "discount",
                "shipping",
            )
            if not agrees(k, embedded["fields"].get(k), f.get(k))
        ]
        if len(lines) != len(embedded["lines"]):
            differences.append("line_count")
        else:
            for n, (actual, source) in enumerate(
                zip(lines, embedded["lines"], strict=True), 1
            ):
                for k in ("sku", "quantity", "unit_price", "tax_rate", "line_total"):
                    current = actual.get(k)
                    if current is None and k == "tax_rate":
                        current = f.get("tax_rate")
                    if not agrees(k, source.get(k), current):
                        differences.append(f"line_{n}_{k}")
        if differences:
            hold(
                "finance_xml_disagreement",
                "Reviewed fields do not match the embedded structured invoice.",
                differences=differences,
            )
    # Warnings about taxes, dates, duplicates and unreadable QR become holds.
    for issue in issues:
        if issue["code"] in {
            "unknown",
            "future",
            "due",
            "tax_number",
            "rate",
            "similar",
            "qr_invalid",
        }:
            issue["severity"] = "block"
