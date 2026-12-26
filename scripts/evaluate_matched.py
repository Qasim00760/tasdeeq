"""Matched fictional invoice formats: isolate text layer and raster quality.

This is a small diagnostic sample, not a customer benchmark or release gate.
The reader must not receive truth labels or make approval decisions.
"""

import argparse
import io
import json
import subprocess
from decimal import Decimal
from html import escape
from pathlib import Path

import pymupdf as pdf
from PIL import Image, ImageFilter

from app.extract import inspect, norm
from app.local_read import Local

FIELDS = ("invoice_number", "tax_number", "iban", "subtotal", "tax_amount", "total")
LABELS = {
    "invoice_number": ("Invoice number", "رقم الفاتورة"),
    "tax_number": ("Supplier tax number", "الرقم الضريبي"),
    "iban": ("IBAN", "رقم الآيبان"),
    "subtotal": ("Subtotal", "المجموع الفرعي"),
    "tax_amount": ("Tax amount", "الضريبة"),
    "total": ("Total", "الإجمالي"),
}
ARABIC = str.maketrans("0123456789.,", "٠١٢٣٤٥٦٧٨٩٫٬")


def fixture(language, layout):
    index = 100 + ("en", "ar", "bilingual").index(language) * 3 + layout
    subtotal = Decimal(1000 + index * 7) + Decimal("0.40")
    tax = (subtotal * Decimal("0.15")).quantize(Decimal("0.01"))
    truth = {
        "invoice_number": f"QA-{index}-08",
        "tax_number": f"3{index:013d}3",
        # Deliberately impossible country code; never use as payment details.
        "iban": f"ZZ00TEST{index:04d}00991",
        "subtotal": str(subtotal),
        "tax_amount": str(tax),
        "total": str(subtotal + tax),
    }
    with pdf.open() as doc:
        page = doc.new_page(width=620, height=800)
        page.draw_rect(pdf.Rect(24, 24, 596, 70), color=(0.12, 0.35, 0.35))
        page.insert_text((35, 43), "FICTIONAL QA SAMPLE - DO NOT PAY", fontsize=13)
        page.insert_text((35, 59), f"Matched-format experiment {index}", fontsize=10)

        def put(rect, value, *, rtl=False, size=16):
            direction = "rtl" if rtl else "ltr"
            fit, _ = page.insert_htmlbox(
                pdf.Rect(*rect),
                f'<div dir="{direction}" style="font-size:{size}px">{escape(value)}</div>',
            )
            if fit < 0:
                raise ValueError("Fixture text does not fit")

        keys = list(FIELDS)
        if layout == 1:
            keys = keys[3:] + keys[:3]
        if layout == 2:
            keys = [keys[i] for i in (0, 3, 1, 4, 2, 5)]
        for i, field in enumerate(keys):
            y = 116 + i * 80
            english, arabic = LABELS[field]
            label = (
                english
                if language == "en"
                else arabic
                if language == "ar"
                else english + " / " + arabic
            )
            value = truth[field]
            if (
                language != "en"
                and layout != 1
                and field in {"tax_number", "subtotal", "tax_amount", "total"}
            ):
                if field in {"subtotal", "tax_amount", "total"}:
                    value = f"{Decimal(value):,.2f}"
                value = value.translate(ARABIC)
            if layout == 1:
                put((40, y, 575, y + 30), label, rtl=language == "ar")
                put((55, y + 30, 575, y + 63), value, size=19)
            else:
                put((35, y, 320, y + 46), label, rtl=language == "ar")
                put((330, y, 585, y + 46), value, size=19)
            page.draw_line((36, y + 66), (584, y + 66), color=(0.78, 0.81, 0.82))
        page.insert_text(
            (35, 650), "No actual vendor, account, tax record or payable.", fontsize=10
        )
        raw = doc.tobytes()
        pix = page.get_pixmap(matrix=pdf.Matrix(2.25, 2.25), colorspace=pdf.csRGB)
        png = pix.tobytes("png")
        expected_size = (pix.width, pix.height)
    # Embed exactly the same unmodified PNG pixels without searchable text.
    with pdf.open() as doc:
        page = doc.new_page(width=620, height=800)
        page.insert_image(page.rect, stream=png)
        assert not page.get_text().strip()
        image_pdf = doc.tobytes()
        embedded = doc.extract_image(page.get_images()[0][0])
        with (
            Image.open(io.BytesIO(embedded["image"])) as actual,
            Image.open(io.BytesIO(png)) as original,
        ):
            assert (
                actual.size == original.size == expected_size
                and actual.convert("RGB").tobytes() == original.convert("RGB").tobytes()
            )
    with Image.open(io.BytesIO(png)) as im:
        degraded = im.resize((620, 800)).filter(ImageFilter.GaussianBlur(1.2))
        degraded = degraded.rotate(3, expand=True, fillcolor="#d0d0cd")
        buffer = io.BytesIO()
        degraded.save(buffer, format="JPEG", quality=42)

    return truth, {
        "digital_pdf": (raw, "application/pdf", "pdf"),
        "raster_png": (png, "image/png", "png"),
        "same_pixels_pdf": (image_pdf, "application/pdf", "pdf"),
        "degraded_jpeg": (buffer.getvalue(), "image/jpeg", "jpg"),
    }


def classify(field, expected, actual):
    if actual is None:
        return "missing"
    if field in ("subtotal", "tax_amount", "total"):
        return "exact" if Decimal(expected) == Decimal(actual) else "wrong_nonempty"
    return "exact" if actual == expected else "wrong_nonempty"


def evaluate(fixtures_dir=None):
    languages = subprocess.check_output(["tesseract", "--list-langs"], text=True)
    if not {"eng", "ara"} <= set(languages.splitlines()):
        raise RuntimeError("Install English and Arabic Tesseract language packs.")
    reader = Local()
    rows = []
    for language in ("en", "ar", "bilingual"):
        for layout in range(3):
            truth, versions = fixture(language, layout)
            for lane, (raw, mime, suffix) in versions.items():
                assert inspect(raw) == (mime, 1)
                if fixtures_dir is not None:
                    (fixtures_dir / f"{language}-{layout}-{lane}.{suffix}").write_bytes(
                        raw
                    )
                result, usage = reader.read(raw, mime)
                assert not usage
                for field, expected in truth.items():
                    obs = getattr(result.fields, field)
                    actual = norm(field, obs.value) if obs else None
                    rows.append(
                        {
                            "language": language,
                            "layout": layout,
                            "lane": lane,
                            "field": field,
                            "expected": expected,
                            "actual": actual,
                            "result": classify(field, expected, actual),
                        }
                    )

    def score(items):
        out = {k: 0 for k in ("exact", "missing", "wrong_nonempty")}
        for row in items:
            out[row["result"]] += 1
        return {"denominator": sum(out.values()), **out}

    lanes = ("digital_pdf", "raster_png", "same_pixels_pdf", "degraded_jpeg")
    return {
        "reader": reader.model,
        "ocr": subprocess.check_output(
            ["tesseract", "--version"], text=True
        ).splitlines()[0],
        "documents": 9,
        "variants_per_document": 4,
        "lanes": {lane: score(r for r in rows if r["lane"] == lane) for lane in lanes},
        "by_language": {
            language: {
                lane: score(
                    r for r in rows if r["lane"] == lane and r["language"] == language
                )
                for lane in lanes
            }
            for language in ("en", "ar", "bilingual")
        },
        "by_field": {
            field: {
                lane: score(
                    r for r in rows if r["lane"] == lane and r["field"] == field
                )
                for lane in lanes
            }
            for field in FIELDS
        },
        "rows": rows,
        "note": "Fresh matched fictional layouts; not a commercial accuracy claim. Raster-to-PDF compares source pixels, but the reader's rendering and preprocessing may differ. No line extraction or approval decisions are scored. Manual review remains mandatory.",
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--fixtures-dir", type=Path)
    args = parser.parse_args()
    if args.fixtures_dir:
        args.fixtures_dir.mkdir(parents=True, exist_ok=True)
    result = evaluate(args.fixtures_dir)
    args.output.write_text(
        json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf8"
    )
    print(
        json.dumps(
            {
                k: result[k]
                for k in (
                    "reader",
                    "ocr",
                    "documents",
                    "lanes",
                    "by_language",
                    "by_field",
                    "note",
                )
            },
            indent=2,
        )
    )
