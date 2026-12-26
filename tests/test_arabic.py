"""Arabic-Indic numbers are stored reversed in many PDFs. Check what is printed."""

import pymupdf as pdf
import pytest

from app.extract import HEAD, LINE, Reading, norm, observe
from app.rules import check


def page(*values):
    doc = pdf.open()
    p = doc.new_page()
    for n, value in enumerate(values):
        p.insert_htmlbox(
            pdf.Rect(50, 50 + n * 40, 500, 85 + n * 40), f'<div dir="ltr">{value}</div>'
        )
    return doc.tobytes()


def reading(**items):
    fields = dict.fromkeys(HEAD)
    for k, (value, source) in items.items():
        fields[k] = dict(value=value, page=1, source=source)
    return Reading.model_validate(
        dict(fields=fields, lines=[dict.fromkeys(LINE)], multiple=False)
    )


def read(data, mime="application/pdf", **items):
    return observe(reading(**items), data, mime)


@pytest.mark.parametrize(
    "printed,value,expected",
    [
        ("٢٦٤,٣٢", "٢٦٤,٣٢", "264.32"),
        ("٢٦٤٫٣٢", "264.32", "264.32"),
        ("٢٢٤", "٢٢٤", "224"),
    ],
)
def test_arabic_amounts(printed, value, expected):
    f, _, ev, _ = read(page(printed), total=(value, printed))
    assert f["total"] == ev["total"]["value"] == expected
    assert ev["total"]["state"] == "Verified" and ev["total"]["box"]


def test_reversed_or_partial_amount_is_not_verified():
    data = page("٢٢٤", "٢٦٤٫٣٢")
    for wrong in ["٤٢٢", "٢٦٤", "٣٢"]:
        ev = read(data, total=(wrong, wrong))[2]
        assert ev["total"]["state"] == "Check this", wrong


def test_decimal_and_thousands_commas():
    assert norm("total", "264,32") == "264.32"
    assert norm("total", "12,400") == "12400"
    assert norm("total", "12,400.50") == "12400.50"
    assert norm("total", "1,2,3") is None


def test_dotted_zeros_need_review():
    from .test_providers import scan

    for value in ["XX..SAMPLE", "......1"]:
        ev = read(scan(), "image/png", iban=(value, value))[2]
        assert ev["iban"]["state"] == "Check this"
    ev = read(page("XX٠٠SAMPLE"), iban=("XX00SAMPLE", "XX٠٠SAMPLE"))[2]
    assert ev["iban"]["state"] == "Verified"


def test_language_never_blocks():
    data = page("INVOICE 1")
    f, lines, ev, meta = read(data, language=("en", "The document is English"))
    assert ev["language"]["state"] == "not independently checked"
    assert "source_language" not in {x["code"] for x in check(f, lines, ev=ev)}
    # An unexpected value still needs a person.
    ev = read(data, language=("French", "French"))[2]
    assert ev["language"]["state"] == "Check this"


def test_arabic_supplier_is_used():
    name = "مؤسسة الورق"
    f, lines, ev, _ = read(page(name), supplier_ar=(name, name))
    assert f["supplier"] == f["supplier_ar"] == name
    assert ev["supplier"]["source"] == name
    assert "missing_supplier" not in {x["code"] for x in check(f, lines, ev=ev)}


def test_ambiguous_date_is_explained_once():
    source = "٠٥-٠١-٢٠٢٥"
    f, lines, ev, _ = read(page(source), issue_date=(source, source))
    found = [x for x in check(f, lines, ev=ev) if "issue_date" in x["code"]]
    assert len(found) == 1 and found[0]["severity"] == "block"
    assert "05-01-2025 is ambiguous" in found[0]["message"]


def test_source_must_match_normalized_extracted_value():
    data = page("٢٦٤٫٣٢", "INV-101", "2025-01-05")
    _, _, ev, _ = read(
        data,
        total=("264.30", "٢٦٤٫٣٢"),
        invoice_number=("INV-102", "INV-101"),
        issue_date=("2025-01-06", "2025-01-05"),
    )
    assert all(
        ev[k]["state"] == "Check this"
        for k in ("total", "invoice_number", "issue_date")
    )
    ev = read(data, total=("264.320", "٢٦٤٫٣٢"))[2]
    assert ev["total"]["state"] == "Verified"
