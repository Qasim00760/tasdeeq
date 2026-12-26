"""Local, deliberately conservative reading without transmitting documents.

The reader proposes unambiguous labelled fields. Reviewers always inspect the
original and fill omissions/line items before the financial approval gate.
"""

import io
import re
import subprocess
import unicodedata
from collections import defaultdict

import pymupdf as pdf

from .extract import DAMAGED, HEAD, Header, Observation, Reading, digits, norm, render

LABELS = {
    "invoice_number": ("invoice number", "invoice no", "invoice #", "رقم الفاتورة"),
    "issue_date": ("issue date", "invoice date", "تاريخ الإصدار", "تاريخ الفاتورة"),
    "due_date": ("due date", "تاريخ الاستحقاق"),
    "po_number": ("purchase order", "po number", "رقم أمر الشراء", "أمر الشراء"),
    "currency": ("currency", "العملة"),
    "supplier": ("supplier", "seller", "المورد", "البائع"),
    "tax_number": ("supplier tax number", "vat number", "tax number", "الرقم الضريبي"),
    "iban": ("iban", "آيبان", "رقم الآيبان", "رقم الحساب", "الحساب"),
    "buyer": ("buyer", "customer", "المشتري", "العميل"),
    "subtotal": ("subtotal", "sub total", "المجموع الفرعي"),
    "discount": ("discount", "الخصم"),
    "shipping": ("shipping", "الشحن"),
    "tax_amount": ("tax amount", "vat amount", "مبلغ الضريبة", "الضريبة"),
    "tax_rate": ("tax rate", "vat rate", "نسبة الضريبة"),
    "total": ("grand total", "invoice total", "total", "الإجمالي", "المجموع الكلي"),
    "amount_due": ("amount due", "المبلغ المستحق", "المستحق"),
}


def candidates(pages):
    found: dict[str, list[Observation]] = defaultdict(list)
    all_labels = {label.casefold() for group in LABELS.values() for label in group}

    def plain(text):
        return re.sub(
            r"[\u0640\u064b-\u065f]", "", unicodedata.normalize("NFKC", text)
        ).strip()

    for n, text in enumerate(pages, 1):
        # Labels are deliberately anchored; don't confuse a buyer's VAT number
        # with a supplier or an arbitrary occurrence of the word "total".
        lines = [plain(line) for line in text.splitlines() if line.strip()]
        for i, line in enumerate(lines):
            for field, labels in LABELS.items():
                bilingual = [
                    a + " / " + b
                    for a in labels
                    for b in labels
                    if a != b
                    and bool(re.search(r"[\u0620-\u064a]", a))
                    != bool(re.search(r"[\u0620-\u064a]", b))
                ]
                for label in sorted([*bilingual, *labels], key=len, reverse=True):
                    match = re.fullmatch(
                        rf"{re.escape(label)}(?:[.:：#]\s*|\s+)(.+)", line, re.I
                    )
                    if match:
                        source = match[1].strip()
                    elif line.rstrip(
                        ".:：#"
                    ).strip().casefold() == label.casefold() and i + 1 < len(lines):
                        source = lines[i + 1]
                    else:
                        continue
                    if (
                        len(source) > 200
                        or source.rstrip(".:：#").strip().casefold() in all_labels
                    ):
                        continue
                    if field in {"supplier", "buyer"} and not any(
                        c.isalpha() for c in source
                    ):
                        continue
                    if any(
                        source.casefold().startswith(label + ":")
                        for label in all_labels
                    ):
                        continue
                    if field in {
                        "total",
                        "subtotal",
                        "tax_amount",
                        "amount_due",
                        "shipping",
                        "discount",
                    }:
                        source = re.sub(
                            r"^(?:SAR|AED|PKR)\s+|\s+(?:SAR|AED|PKR)$",
                            "",
                            source,
                            flags=re.I,
                        )
                    value = norm(field, source)
                    if not value or (
                        field == "currency" and not re.fullmatch("[A-Z]{3}", value)
                    ):
                        continue
                    if field == "tax_number" and not re.fullmatch(
                        r"[0-9]{8,20}", value
                    ):
                        continue
                    found[field].append(Observation(value=value, source=source, page=n))
                    break
    result: dict[str, Observation | None] = dict.fromkeys(HEAD)
    for field, reads in found.items():
        if len({norm(field, r.value) for r in reads}) == 1:
            result[field] = reads[0]
    # Type is filled only if the title is explicit. No inferred totals or dates.
    titles = [
        Observation(value=value, page=n, source=line.strip())
        for n, page in enumerate(pages, 1)
        for line in page.splitlines()
        for value, pattern in [
            ("invoice", r"(?:tax\s+)?invoice|فاتورة(?:\s+ضريبية)?"),
            ("credit_note", r"credit note|إشعار دائن"),
        ]
        if re.fullmatch(pattern, line.strip(), re.I)
    ]
    if titles and len({t.value for t in titles}) == 1:
        result["type"] = titles[0]
    return Reading(fields=Header.model_validate(result), lines=[], multiple=False)


def ocr(data, mime, page):
    buf = io.BytesIO()
    render(data, mime, page).save(buf, format="PNG")
    try:
        res = subprocess.run(
            ["tesseract", "stdin", "stdout", "-l", "eng+ara", "--psm", "6"],
            input=buf.getvalue(),
            capture_output=True,
            timeout=8,
            check=True,
        )
        return res.stdout[:200_000].decode("utf-8", "replace")
    except (OSError, subprocess.SubprocessError):
        # No fabricated fields if the local OCR engine fails. Manual review is
        # still possible because the original remains available in the desk.
        return ""


class Local:
    name = "local"
    model = "local-labels-ocr-v1"

    def read(self, data, mime):
        pages = []
        if mime == "application/pdf":
            with pdf.open(stream=data, filetype="pdf") as doc:
                if doc.embfile_count():
                    from .structured import attachment, reading

                    structured = attachment(doc)
                    if structured is not None:
                        return reading(structured), {}
                for n, page in enumerate(doc, 1):
                    text = page.get_text(sort=True)[:200_000]
                    # Scans and broken embedded-font encodings need OCR.
                    if (
                        len(digits(text)) < 50
                        or DAMAGED.search(text)
                        or re.search(r"[\ufb50-\ufdff\ufe70-\ufeff]", text)
                    ):
                        text = ocr(data, mime, n) or text
                    pages.append(text)
        else:
            pages.append(ocr(data, mime, 1))
        return candidates(pages), {}
