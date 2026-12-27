"""Prepare/delete a disposable private workspace for the local Playwright run."""

import json
import sys
from pathlib import Path

import pymupdf as pdf

from app.db import cfg, engine, session, sql
from app.extract import render

from .test_structured import embedded


def arabic_scan():
    """Fictional bilingual raster document; no XML or searchable text."""
    import io

    values = [
        ("فاتورة ضريبية / TAX INVOICE", ""),
        ("رقم الفاتورة", "SCAN-901"),
        ("تاريخ الإصدار", "2026-03-10"),
        ("المورد", "Wadi Paper"),
        ("الرقم الضريبي", "300000000000003"),
        ("أمر الشراء", "PO-82"),
        ("العملة", "SAR"),
        ("المجموع الفرعي", "1200.00"),
        ("نسبة الضريبة", "15"),
        ("الضريبة", "180.00"),
        ("الإجمالي", "1380.00"),
        ("نظام الضريبة", "exclusive"),
        ("BX1 - صناديق أرشيف", "2 x 600.00 = 1200.00"),
    ]
    with pdf.open() as doc:
        page = doc.new_page(width=650, height=760)
        page.insert_text((30, 30), "FICTIONAL SAMPLE - DO NOT PAY", fontsize=12)
        for i, (label, value) in enumerate(values):
            y = 48 + i * 48
            page.insert_htmlbox(
                pdf.Rect(25, y, 350, y + 44),
                f'<div dir="rtl" style="font-size:19px">{label}</div>',
            )
            page.insert_text((370, y + 24), value, fontsize=17)
        raw = doc.tobytes()
    output = io.BytesIO()
    render(raw, "application/pdf").save(output, format="PNG")
    return output.getvalue()


def verify_export(path, filename):
    from openpyxl import load_workbook

    with open(path, "rb") as source:
        book = load_workbook(source, read_only=True, data_only=True)
        summary = book["Batch summary"]
        assert book.sheetnames[0] == "Batch summary"
        assert filename == f"invoices-{summary['B2'].value}.xlsx"
        assert summary["B3"].value == 1 and summary["B4"].value == 1
        assert list(summary.values)[7] == (
            "SAR",
            1,
            1,
            "1200.00",
            "180.00",
            "1380.00",
            "INCOMPLETE (1 missing)",
        )
        sheets = {}
        for name in ("Invoices", "Line items"):
            rows = list(book[name].values)
            assert len(rows) == 2, name
            sheets[name] = dict(zip(rows[0], rows[1], strict=True))
        invoice = sheets["Invoices"]
        line = sheets["Line items"]
        assert invoice["invoice_number"] == "SCAN-901"
        assert invoice["currency"] == "SAR"
        assert invoice["subtotal"] == 1200
        assert invoice["tax_amount"] == 180
        assert invoice["total"] == 1380
        assert line["sku"] == "BX1"
        assert line["quantity"] == 2
        assert line["unit_price"] == 600
        assert line["line_total"] == 1200


if __name__ == "__main__":
    if not cfg.local_files or cfg.provider != "fake":
        raise SystemExit("Use a disposable local database only")
    if len(sys.argv) == 4 and sys.argv[1] == "verify-export":
        verify_export(sys.argv[2], sys.argv[3])
    elif len(sys.argv) == 3 and sys.argv[1] == "cleanup":
        with engine.begin() as c:
            sql(
                c,
                "DELETE FROM organizations WHERE id=:o AND name='Browser private tests'",
                o=sys.argv[2],
            )
    else:
        with engine.begin() as c:
            org = sql(
                c,
                "INSERT INTO organizations(name) VALUES('Browser private tests') RETURNING id",
            ).scalar_one()
            tokens = {}
            for role in ("admin", "approver"):
                sql(
                    c,
                    "INSERT INTO memberships VALUES(:o,:a,:label,:a)",
                    o=org,
                    a=role,
                    label="Test " + role,
                )
                tokens[role] = session(c, org, role)["token"]
            sql(
                c,
                "INSERT INTO suppliers VALUES(:o,'Wadi Paper','SA','300000000000003',NULL)",
                o=org,
            )
            sql(
                c,
                "INSERT INTO purchase_orders VALUES(:o,'PO-82','Wadi Paper','SAR')",
                o=org,
            )
            sql(
                c,
                "INSERT INTO purchase_order_lines VALUES(:o,'PO-82','BX1','Archive boxes',5,600)",
                o=org,
            )
        scanned = sys.argv[1:] == ["scan"]
        path = Path(".local") / (
            "browser-" + str(org) + (".png" if scanned else ".pdf")
        )
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(arabic_scan() if scanned else embedded())
        print(json.dumps({"org": str(org), "file": str(path), **tokens}))
