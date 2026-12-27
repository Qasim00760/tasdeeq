"""CI-only two-part recovery exercise, using one fictional invoice.

Never point this at a hosted or existing customer database. The workflow creates
two empty loopback databases and isolated source and target directories.
"""

import argparse
import io
import json
from pathlib import Path

import openpyxl
from fastapi.testclient import TestClient
from pytest import MonkeyPatch

from app.db import cfg, digest, engine, session, sql
from app.extract import HEAD
from app.main import app

from .test_finance import configure_finance, receipt, review
from .test_orders import vote
from .test_read import sample, upload


def guard(mode):
    expected = "tasdeeq_restore_source" if mode == "seed" else "tasdeeq_restore_target"
    if (
        engine.url.host != "127.0.0.1"
        or engine.url.database != expected
        or not cfg.local_files
        or cfg.provider != "fake"
        or cfg.private_provider != "local"
        or cfg.supabase_url
        or cfg.private_external_documents_approved
    ):
        raise SystemExit(
            "Recovery drill needs the dedicated disposable local fixture only."
        )


def organization(name):
    with engine.begin() as c:
        org = str(
            sql(
                c, "INSERT INTO organizations(name) VALUES(:n) RETURNING id", n=name
            ).scalar()
        )
        for actor in ("admin", "clerk", "approver"):
            sql(c, "INSERT INTO memberships VALUES(:o,:a,:a,:a)", o=org, a=actor)
    return org


def clients(org):
    with engine.begin() as c:
        return {
            actor: TestClient(
                app,
                headers={"Authorization": "Bearer " + session(c, org, actor)["token"]},
            )
            for actor in ("admin", "clerk", "approver")
        }


def export(t, invoice_id):
    return t["clerk"].post(
        "/api/v1/exports", json={"ids": [invoice_id], "format": "xlsx"}
    )


def seed(manifest):
    with engine.begin() as c:
        assert sql(c, "SELECT count(*) FROM organizations").scalar() == 0
    org, other = organization("Restore drill"), organization("Isolation fixture")
    t = clients(org)
    # Recorded reading is deliberate: this is a recovery test, not an OCR test.
    with MonkeyPatch.context() as mp:
        configure_finance(t, mp)
        path = upload(t)
        assert receipt(t, "RESTORE-GRN", 2).is_success
        assert review(t, path)["status"] == "ready_for_approval"
        assert vote(t, path).json()["status"] == "approved"
    i = path.split("/")[-1]
    r = export(t, i)
    assert r.is_success
    invoice = t["clerk"].get(path).json()
    assert invoice["status"] == "exported"
    assert invoice["fields"]["total"] == "1380"
    manifest.write_text(
        json.dumps(
            {
                "organization": org,
                "other": other,
                "id": i,
                "file_sha256": digest(sample()),
                "export_sha256": digest(r.content),
                "total": "1380",
                "events": invoice["history"],
            }
        )
    )
    print("Seeded a fictional reviewed invoice and exported it.")


def verify(manifest, missing):
    m = json.loads(manifest.read_text())
    org, other, i = m["organization"], m["other"], m["id"]
    t, outsider = clients(org), clients(other)
    c = t["clerk"]
    path = "/api/v1/invoices/" + i
    assert outsider["clerk"].get(path).status_code == 404
    assert outsider["clerk"].get(path + "/ticket").status_code == 404
    assert export(outsider, i).status_code == 404
    invoice = c.get(path).json()
    assert invoice["status"] == "exported"
    assert invoice["fields"]["total"] == m["total"]
    assert invoice["history"] == m["events"]
    assert invoice["approvals"][0]["actor"] == "approver"
    assert invoice["detail"]["finance_approved"]
    link = "/api/v1" + c.get(path + "/ticket").json()["path"]
    if missing:
        assert c.get(link).status_code == 409
        assert export(t, i).status_code == 409
        print(
            "Database-only recovery cannot preview or export the invoice: source missing (expected)."
        )
        return
    raw = c.get(link)
    assert raw.is_success and digest(raw.content) == m["file_sha256"]
    assert invoice["digest"] == m["file_sha256"]
    assert outsider["clerk"].get(link).status_code == 403
    preview = "/api/v1" + c.get(path + "/ticket", params={"page": 1}).json()["path"]
    png = c.get(preview)
    assert png.is_success and png.headers["content-type"] == "image/png"
    assert png.content.startswith(b"\x89PNG")
    assert outsider["clerk"].get(preview).status_code == 403
    result = export(t, i)
    assert result.is_success and digest(result.content) == m["export_sha256"]
    sheet = openpyxl.load_workbook(io.BytesIO(result.content))["Invoices"]
    assert str(sheet.cell(2, HEAD.index("total") + 2).value) == m["total"]
    assert c.get(path).json()["history"] == m["events"]
    assert c.get("/api/v1/catalog/orders").json()[0]["lines"][0]["used"] == "2"
    print(
        "DB + original verified: 1 object, 0 missing, 0 mismatched; private source/preview, isolation, approval, audit, PO usage and XLSX reconcile."
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["seed", "missing", "verify"])
    parser.add_argument("manifest", type=Path)
    args = parser.parse_args()
    guard(args.mode)
    if args.mode == "seed":
        seed(args.manifest)
    else:
        verify(args.manifest, args.mode == "missing")


if __name__ == "__main__":
    main()
