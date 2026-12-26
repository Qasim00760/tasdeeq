"""Local, deliberately conservative reading without transmitting documents.

The reader proposes unambiguous labelled fields. Reviewers always inspect the
original and fill omissions/line items before the financial approval gate.
"""

import csv
import io
import re
import subprocess
import unicodedata
from collections import defaultdict
from decimal import Decimal

import pymupdf as pdf
from PIL import Image, ImageFilter, ImageOps

from .extract import (
    DAMAGED,
    HEAD,
    NUM,
    Header,
    Observation,
    Reading,
    canon,
    digits,
    norm,
    printed,
    render,
)

LABELS = {
    "invoice_number": ("invoice number", "invoice no", "invoice #", "رقم الفاتورة"),
    "issue_date": ("issue date", "invoice date", "تاريخ الإصدار", "تاريخ الفاتورة"),
    "due_date": ("due date", "تاريخ الاستحقاق"),
    "po_number": ("purchase order", "po number", "رقم أمر الشراء", "أمر الشراء"),
    "currency": ("currency", "العملة"),
    "supplier": ("supplier", "seller", "المورد", "البائع"),
    "supplier_ar": ("supplier ar", "arabic supplier name", "الاسم العربي"),
    "tax_number": ("supplier tax number", "vat number", "tax number", "الرقم الضريبي"),
    "buyer_tax_number": (
        "buyer tax number",
        "customer tax number",
        "رقم المشتري",
        "الرقم الضريبي للمشتري",
    ),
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


def plain(text):
    return re.sub(
        r"[\u0640\u064b-\u065f\u200e\u200f\u061c\u202a-\u202e\u2066-\u2069]",
        "",
        unicodedata.normalize("NFKC", text),
    ).strip()


def label_patterns():
    patterns = []
    for field, labels in LABELS.items():
        for a in labels:
            patterns.append((field, re.escape(a), len(a)))
            for b in labels:
                if a != b and bool(re.search(r"[\u0620-\u064a]", a)) != bool(
                    re.search(r"[\u0620-\u064a]", b)
                ):
                    patterns.append(
                        (
                            field,
                            re.escape(a) + r"\s*(?:[/|]\s*|\s+)" + re.escape(b),
                            len(a) + len(b),
                        )
                    )
    return sorted(patterns, key=lambda x: -x[2])


PATTERNS = label_patterns()
ALL_LABELS = {plain(label).casefold() for group in LABELS.values() for label in group}


def labelled_row(line, next_line=""):
    # Arabic OCR frequently returns the value to the left of the logical label.
    # Longest label first prevents "Supplier Ar" becoming a supplier name.
    for field, label, _ in PATTERNS:
        if re.fullmatch(label + r"[.:：#]?", line, flags=re.I):
            return field, next_line
        for pattern in (
            label + r"(?:[.:：#]\s*|\s+)(.+)",
            r"(.+?)(?:\s+|\s*[:：])" + label + r"[.:：#]?",
        ):
            match = re.fullmatch(pattern, line, flags=re.I)
            if match:
                return field, match[1].strip()
    return None, None


def literal(field, source):
    if (
        not source
        or len(source) > 3000
        or source.rstrip(".:：#").strip().casefold() in ALL_LABELS
    ):
        return None
    if any(source.casefold().startswith(label + ":") for label in ALL_LABELS):
        return None
    s = digits(source)
    # Numeric snippets are accepted only if the labelled value is unambiguous.
    # Strip nonnumeric bilingual label remnants instead of guessing a digit.
    if field in NUM:
        cleaned = re.sub(r"^(?:SAR|AED|PKR)\s+|\s+(?:SAR|AED|PKR)$", "", s, flags=re.I)
        value = norm(field, cleaned)
        if value is not None:
            return value, cleaned
        matches = re.findall(
            r"(?<![\w.,/-])[-+]?\d+(?:[.,]\d+)*(?:[%٪])?(?![\w.,/-])", s
        )
        if len(matches) == 1 and (value := norm(field, matches[0])) is not None:
            return value, matches[0]
        return None
    if field in ("issue_date", "due_date"):
        matches = re.findall(r"(?<!\d)\d{1,4}[-/]\d{1,2}[-/]\d{1,4}(?!\d)", s)
        if len(matches) == 1 and (value := norm(field, matches[0])) is not None:
            return value, matches[0]
        return None
    if field == "currency":
        matches = re.findall(r"(?<![A-Za-z])[A-Z]{3}(?![A-Za-z])", s)
        return (matches[0], matches[0]) if len(matches) == 1 else None
    if field in {"tax_number", "buyer_tax_number"}:
        matches = re.findall(r"(?<!\d)[0-9]{8,20}(?!\d)", s)
        return (matches[0], matches[0]) if len(matches) == 1 else None
    if field == "iban":
        # An actual IBAN must start with a country/check-digit prefix, but also
        # retain fictional examples for measurement; the financial gate validates it.
        matches = re.findall(
            r"(?<![A-Za-z0-9])[A-Za-z]{2}[0-9]{2}[A-Za-z0-9]{5,30}(?![A-Za-z0-9])",
            s.replace(" ", ""),
        )
        if len(matches) == 1:
            return matches[0].upper(), matches[0]
        return None
    if field in {"supplier", "supplier_ar", "buyer"} and not any(
        c.isalpha() for c in source
    ):
        return None
    if field == "invoice_number":
        # Reject plain label words or OCR text with multiple IDs.
        matches = re.findall(
            r"(?<![\w.-])[A-Za-z0-9\u0620-\u064a][A-Za-z0-9\u0620-\u064a./_-]{0,70}(?![\w.-])",
            s,
        )
        ids = [m for m in matches if any(c.isdigit() for c in m)]
        if len(ids) != 1:
            return None
        return ids[0], ids[0]
    value = norm(field, source)
    return (value, source) if value else None


def candidates(pages):
    found: dict[str, list[Observation]] = defaultdict(list)
    for n, text in enumerate(pages, 1):
        lines = [plain(line) for line in text.splitlines() if plain(line)]
        for i, line in enumerate(lines[:5000]):
            field, source = labelled_row(
                line, lines[i + 1] if i + 1 < len(lines) else ""
            )
            if field and source:
                proposed = literal(field, source)
                if proposed:
                    val, literal_source = proposed
                    found[field].append(
                        Observation(value=val, source=literal_source, page=n)
                    )
    result: dict[str, Observation | None] = dict.fromkeys(HEAD)
    for field, reads in found.items():
        distinct = {norm(field, r.value) for r in reads}
        if field in NUM:
            distinct = {Decimal(v) for v in distinct if v is not None}
        if len(distinct) == 1:
            result[field] = reads[0]
    titles = [
        Observation(value=value, page=n, source=line.strip())
        for n, page in enumerate(pages, 1)
        for line in page.splitlines()
        for value, pattern in [
            ("invoice", r"(?:tax\s+)?invoice|فاتورة(?:\s+ضريبية)?"),
            ("credit_note", r"credit note|إشعار دائن"),
        ]
        if re.fullmatch(pattern, plain(line), re.I)
    ]
    if titles and len({t.value for t in titles}) == 1:
        result["type"] = titles[0]
    # Different labelled invoice IDs may indicate several invoices in one file.
    # The reviewer cannot simply select one ID and approve the combined source.
    multiple = (
        len({norm("invoice_number", r.value) for r in found["invoice_number"]}) > 1
    )
    return Reading(fields=Header.model_validate(result), lines=[], multiple=multiple)


NATIVE_FIELDS = NUM | {
    "invoice_number",
    "issue_date",
    "due_date",
    "tax_number",
    "buyer_tax_number",
    "iban",
    "currency",
}


def native_rows(page):
    for run in printed(page):
        if not run:
            continue
        top = min(c["bbox"][1] for c in run)
        bottom = max(c["bbox"][3] for c in run)
        raw = "".join(canon(c["c"]) or (" " if c["c"].isspace() else "") for c in run)
        # Native text supplies numeric glyph values only; OCR independently
        # identifies the label. Do not take supplier names from broken maps.
        if re.fullmatch(r"[A-Za-z0-9 .,%+/_-]+", raw) and raw.strip():
            yield (top + bottom) / 2, raw


def ocr(data, mime, page, native_page=None):
    buf = io.BytesIO()
    img = render(data, mime, page)
    # Real camera scans often arrive too small for printed Arabic-Indic glyphs.
    # Enlarge only raster documents and keep the original review image untouched.
    if mime != "application/pdf":
        img = ImageOps.autocontrast(img.convert("L"))
        scale = min(2, 2400 / max(img.size))
        if scale > 1:
            img = img.resize(
                (round(img.width * scale), round(img.height * scale)),
                Image.Resampling.LANCZOS,
            )
        img = img.filter(ImageFilter.UnsharpMask(radius=2, percent=125, threshold=3))
    img.save(buf, format="PNG")
    try:
        res = subprocess.run(
            [
                "tesseract",
                "stdin",
                "stdout",
                "-l",
                "eng+ara",
                "--psm",
                "6",
                "-c",
                "tessedit_create_tsv=1",
            ],
            input=buf.getvalue(),
            capture_output=True,
            timeout=8,
            check=True,
        )
        out = res.stdout[:1_000_000].decode("utf-8", "replace")
    except (OSError, subprocess.SubprocessError):
        return ""
    if not out.startswith("level\tpage_num"):
        return ""
    groups: dict[tuple[str, str, str], list[dict]] = defaultdict(list)
    for word in csv.DictReader(io.StringIO(out), delimiter="\t"):
        if word.get("level") == "5" and word.get("text"):
            groups[(word["block_num"], word["par_num"], word["line_num"])].append(word)
    native = (
        list(native_rows(native_page))
        if native_page is not None and native_page.rotation == 0
        else []
    )
    lines = []
    for words in groups.values():
        line = plain(" ".join(w["text"] for w in words))
        field, source = labelled_row(line)
        if field in NATIVE_FIELDS and native:
            # OCR identifies the row despite a damaged Unicode font map, while
            # native positioned glyphs preserve Arabic-Indic zeros correctly.
            y0 = (
                min(int(w["top"]) for w in words) * native_page.rect.height / img.height
            )
            y1 = (
                max(int(w["top"]) + int(w["height"]) for w in words)
                * native_page.rect.height
                / img.height
            )
            options = {}
            for y, raw in native:
                if y0 - 8 <= y <= y1 + 8:
                    proposed = literal(field, raw)
                    if proposed:
                        v, src = proposed
                        # A date/ID row must consist of one complete candidate.
                        options[v] = src
            if len(options) == 1:
                value, src = next(iter(options.items()))
                observed = literal(field, source)
                confident = False
                if observed:
                    # The OCR reading must not silently lose a disagreement
                    # with a confident independently recognized value.
                    tokens = [
                        w for w in words if plain(w["text"]) in plain(source).split()
                    ]
                    confident = (
                        bool(tokens) and min(float(w["conf"]) for w in tokens) >= 85
                    )
                if (
                    observed
                    and confident
                    and norm(field, observed[0]) != norm(field, value)
                ):
                    if field not in NUM or Decimal(observed[0]) != Decimal(value):
                        continue
                lines.append(LABELS[field][0] + ": " + src)
                continue
        if field in NATIVE_FIELDS:
            observed = literal(field, source)
            if observed is None:
                continue
            source_tokens = [
                w for w in words if plain(w["text"]) in plain(source).split()
            ]
            if not source_tokens or min(float(w["conf"]) for w in source_tokens) < 65:
                # Keep uncertain numeric fields blank; a reviewer reads the original.
                continue
        lines.append(line)
    return "\n".join(lines)[:200_000]


class Local:
    name = "local"
    model = "local-labels-ocr-v4"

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
                        text = ocr(data, mime, n, page) or text
                    pages.append(text)
        else:
            pages.append(ocr(data, mime, 1))
        return candidates(pages), {}
