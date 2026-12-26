import base64
import re
from datetime import date, datetime
from decimal import Decimal as D
from difflib import SequenceMatcher

from .extract import digits, norm, source_disagrees

# These fields can change who is paid, how much, or whether a bill is duplicated.
REVIEW_FIELDS = frozenset(
    (
        "invoice_number",
        "supplier",
        "tax_number",
        "iban",
        "issue_date",
        "currency",
        "subtotal",
        "tax_amount",
        "total",
        "amount_due",
    )
)

DEFAULTS = {
    "rules": [
        {
            "country": country,
            "effective": when,
            "rate": rate,
            "format": pattern,
            "rounding": "0.02",
        }
        for country, when, rate, pattern in [
            ("SA", "2018-01-01", "5", "3#############3"),
            ("SA", "2020-07-01", "15", "3#############3"),
            ("AE", "2018-01-01", "5", "###############"),
            ("PK", "2023-02-14", "18", "#############"),
        ]
    ],
    "quantity": "0",
    "price": "0.01",
    "approval": "10000",
    "webhook": "",
}


def key(s):
    return re.sub(r"[\W_]+", "", (s or "").casefold())


def similarity(x, y):
    return SequenceMatcher(None, key(x), key(y), autojunk=False).ratio()


def money(x):
    return D(x or "0")


def tlv(s):
    b = base64.b64decode(s, validate=True)
    fields = {}
    while b:
        if len(b) < 2 or len(b) < 2 + b[1] or b[0] in fields:
            raise ValueError("Invalid TLV")
        if b[0] <= 5:
            fields[b[0]] = b[2 : 2 + b[1]].decode()
        b = b[2 + b[1] :]
    return [fields[k] for k in range(1, 6)]


def check(
    f,
    lines,
    *,
    supplier=None,
    prior=(),
    digest="",
    settings=DEFAULTS,
    meta=None,
    ev=None,
    today=None,
):
    issues = []
    ev = ev or {}

    def add(code, msg, level="block", **facts):
        issues.append(dict(code=code, message=msg, severity=level, facts=facts))

    def unreadable(k):
        name, source = k.replace("_", " ").capitalize(), digits(ev[k]["source"])
        if k in ("issue_date", "due_date"):
            return (
                f"{name} {source} is ambiguous or unreadable. Enter it as YYYY-MM-DD."
            )
        return f"{name} {source} could not be read. Enter it."

    missing = set()
    for k in ["supplier", "invoice_number", "issue_date", "currency", "total"]:
        if not f.get(k):
            missing.add(k)
            add(
                "missing_" + k,
                unreadable(k) if k in ev else f"Enter {k.replace('_', ' ')}.",
                field=k,
                value=f.get(k),
            )
    if f.get("currency") and not re.fullmatch("[A-Z]{3}", f["currency"]):
        add("currency", "Use a three-letter currency code.", value=f["currency"])
    if f.get("type") == "credit_note" and not f.get("original_invoice"):
        add("original", "Credit note needs the original invoice number.", value=None)
    if f.get("type") not in ("invoice", "credit_note"):
        add("document_type", "Confirm the document type.", value=f.get("type"))
    meta = meta or {}
    if meta.get("multiple"):
        add(
            "multiple",
            "Multiple invoices detected. Upload them separately.",
            multiple=True,
        )
    for k, x in ev.items():
        if k in missing or k in meta.get("corrected", []):
            continue
        if (
            x["state"] == "Check this"
            or source_disagrees(k, f.get(k), x["source"])
            or (
                k in REVIEW_FIELDS
                and f.get(k)
                and x["state"] == "not independently checked"
            )
        ):
            add(
                "source_" + k,
                unreadable(k)
                if not f.get(k)
                else "Check "
                + k.replace("_", " ")
                + ". The source or format could not be verified.",
                source=x["source"],
                page=x["page"],
            )
    today = today or date.today().isoformat()
    day = f.get("issue_date") or today
    if day > today:
        add(
            "future",
            f"Issue date {day} is in the future.",
            "warn",
            issue=day,
            today=today,
        )
    if f.get("due_date") and f.get("issue_date") and f["due_date"] < day:
        add(
            "due",
            "Due date is before issue date.",
            "warn",
            due=f["due_date"],
            issue=day,
        )
    country = (supplier or {}).get("country") or {
        "PKR": "PK",
        "SAR": "SA",
        "AED": "AE",
    }.get(f.get("currency"))
    rule = max(
        (
            r
            for r in settings["rules"]
            if r["country"] == country and r["effective"] <= day
        ),
        key=lambda r: r["effective"],
        default=None,
    )
    tol = money(rule["rounding"] if rule else "0.02")
    if not supplier:
        add(
            "unknown",
            "Supplier is absent from the supplier list.",
            "warn",
            supplier=f.get("supplier"),
        )
    elif (
        supplier.get("iban")
        and f.get("iban")
        and norm("iban", supplier["iban"]) != f["iban"]
    ):
        add(
            "iban",
            "Bank account differs from supplier record. Verify possible payment fraud.",
            record=supplier["iban"],
            printed=f["iban"],
        )
    if rule:
        if f.get("tax_number") and not re.fullmatch(
            rule["format"].replace("#", "[0-9]"), f["tax_number"]
        ):
            add(
                "tax_number",
                f"Check the {country} tax number format.",
                "warn",
                value=f["tax_number"],
                format=rule["format"],
            )
        rates = {x.get("tax_rate") for x in [f, *lines]}
        for rate in sorted(filter(None, rates)):
            if f.get("tax_mode") != "exempt" and money(rate) not in (
                0,
                money(rule["rate"]),
            ):
                add(
                    "rate",
                    f"Tax rate {rate}% differs from {rule['rate']}% for {country}.",
                    "warn",
                    rate=rate,
                    expected=rule["rate"],
                )
    inclusive = f.get("tax_mode") == "inclusive"
    net = D(0)
    for n, x in enumerate(lines, 1):
        amount = money(x.get("line_total"))
        rate = money(x.get("tax_rate") or f.get("tax_rate"))
        factor = 1 + rate / 100 if inclusive and rate > 0 else D(1)
        net += amount / factor
        if all(x.get(k) for k in ["quantity", "unit_price", "line_total"]):
            expected = money(x["quantity"]) * money(x["unit_price"]) - money(
                x.get("discount")
            )
            if min(abs(expected - amount), abs(expected * factor - amount)) > tol:
                add(
                    "line",
                    f"Line {n} computes to {expected:,.2f}, printed {amount:,.2f}.",
                    line=n,
                    expected=str(expected),
                    printed=str(amount),
                )
    sub = money(f.get("subtotal"))
    if f.get("subtotal") and lines and all(x.get("line_total") for x in lines):
        summed = sum((money(x["line_total"]) for x in lines), D(0))
        if min(abs(sub - summed), abs(sub - net)) > tol:
            add(
                "subtotal",
                f"Line items add up to {summed:,.2f} but the subtotal says {sub:,.2f}.",
                sum=str(summed),
                subtotal=str(sub),
            )
    total = money(f.get("total"))
    tax = money(f.get("tax_amount"))
    expected = sub - money(f.get("discount")) + money(f.get("shipping")) + tax
    if (
        f.get("subtotal")
        and f.get("total")
        and abs(total - expected) > tol
        and not (inclusive and abs(total - expected + tax) <= tol)
    ):
        add(
            "total",
            f"Calculated total {expected:,.2f} differs from printed {total:,.2f}.",
            expected=str(expected),
            total=str(total),
        )
    for other in prior:
        old = other["fields"]
        if digest and digest == other["digest"]:
            add(
                "file",
                "Identical file already uploaded.",
                invoice=str(other["id"]),
                sha256=digest,
            )
        # An invoice identifier is scoped to the supplier, not the amount.
        # A changed amount/currency must not let a resubmitted invoice escape.
        if not (
            old.get("supplier")
            and key(old["supplier"]) == key(f.get("supplier"))
            and old.get("invoice_number")
            and f.get("invoice_number")
        ):
            continue
        a, b = old["invoice_number"], f["invoice_number"]
        facts = dict(
            invoice=str(other["id"]),
            previous=a,
            current=b,
            total=str(total),
            previous_total=old.get("total"),
            previous_currency=old.get("currency"),
            currency=f.get("currency"),
        )
        if key(a) == key(b):
            add(
                "duplicate",
                f"Invoice {a} was already recorded for this supplier. Check for a duplicate or amendment.",
                **facts,
            )
        elif (
            old.get("currency") == f.get("currency")
            and old.get("total")
            and money(old["total"]) == total
            and old.get("issue_date")
            and abs(
                (date.fromisoformat(old["issue_date"]) - date.fromisoformat(day)).days
            )
            <= 7
            and similarity(a, b) >= 0.75
        ):
            add(
                "similar",
                f"Possible duplicate of {a} within seven days.",
                "warn",
                **facts,
            )
    for s in meta.get("qr", []):
        if country != "SA" and not s.startswith("AQ"):
            continue
        try:
            seller, vat, stamp, gross, amount_tax = tlv(s)
            at = datetime.fromisoformat(stamp)
            printed = day + ("T" + f["issue_time"] if f.get("issue_time") else "")
            match = (
                at == datetime.fromisoformat(printed)
                if "T" in printed
                else at.date().isoformat() == day
            )
            ok = (
                f.get("issue_date")
                and match
                and key(seller) in {key(f.get("supplier")), key(f.get("supplier_ar"))}
                and seller
                and vat == f.get("tax_number")
                and norm("total", gross)
                and norm("total", amount_tax)
                and f.get("tax_amount")
                and money(norm("total", gross)) == total
                and money(norm("total", amount_tax)) == tax
            )
            add(
                "qr_match" if ok else "qr",
                "QR data matches the printed invoice"
                if ok
                else "QR data differs from the printed invoice.",
                "info" if ok else "block",
                qr=[seller, vat, stamp, gross, amount_tax],
                printed=[
                    f.get("supplier"),
                    f.get("tax_number"),
                    printed,
                    f.get("total"),
                    f.get("tax_amount"),
                ],
            )
        except (ValueError, KeyError):
            add(
                "qr_invalid",
                "Unable to decode QR data. Check the original.",
                "warn",
                format="TLV",
            )
    return issues
