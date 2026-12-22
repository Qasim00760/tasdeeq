from pathlib import Path

import pytest
from pydantic import ValidationError

from app.db import cfg
from app.extract import Fake, Reading, inspect, norm
from app.worker import tick


def sample(name="clean"):
    return Path("public/samples/" + name + ".pdf").read_bytes()


def upload(t, name="clean"):
    r = t["clerk"].post("/api/v1/invoices", files={"file": ("x.png", sample(name))})
    assert r.status_code == 202, r.text
    assert tick()
    return "/api/v1/invoices/" + r.json()["id"]


def test_read(team):
    assert cfg.provider == "fake" and cfg.local_files
    _, t = team()
    _, other = team()
    url = upload(t)
    x = t["clerk"].get(url).json()
    assert x["fields"]["total"] == "1380", x
    assert x["evidence"]["supplier"]["box"]
    assert x["ai_runs"][0]["provider"] == "fake"
    assert [h["label"] for h in x["history"]] == ["System"] * 3 + ["clerk"]
    assert other["admin"].get(url).status_code == 404
    assert other["clerk"].get(url + "/ticket").status_code == 404
    link = "/api/v1" + t["clerk"].get(url + "/ticket").json()["path"]
    assert t["clerk"].get(link).content == sample()
    assert other["clerk"].get(link).status_code == 403
    assert (
        t["approver"].post("/api/v1/invoices", files={"file": sample()}).status_code
        == 403
    )


def test_admin_can_prepare_but_not_approve(team):
    _, t = team()
    r = t["admin"].post("/api/v1/invoices", files={"file": ("x.pdf", sample())})
    assert r.status_code == 202, r.text
    assert tick()
    url = "/api/v1/invoices/" + r.json()["id"]
    x = t["admin"].get(url).json()
    assert x["fields"]["total"] == "1380"
    decision = {"comment": "ok", "approve": True, "version": x["version"]}
    assert t["admin"].post(url + "/decision", json=decision).status_code == 403


def test_invalid():
    for data in [b"bad", b"%PDF-bad", b"x" * (10 * 1024 * 1024 + 1)]:
        with pytest.raises(ValueError):
            inspect(data)
    assert norm("total", "١٢٬٤٠٠٫٠٠") == "12400.00"
    assert norm("issue_date", "03/04/2026") is None
    assert norm("issue_date", "١٤٤٥/١/١") == "2023-07-19"
    msg = Fake().read(sample(), "application/pdf")[0].model_dump()
    with pytest.raises(ValidationError):
        Reading.model_validate({**msg, "approved": True})


def test_worker_restart(team):
    import subprocess
    import sys

    from app.db import engine, sql

    org, t = team()
    i = t["clerk"].post("/api/v1/invoices", files={"file": sample()}).json()["id"]
    # End an actual Python process after durable claim. Advance the expiry instead of sleeping three minutes.
    crash = subprocess.run(
        [
            sys.executable,
            "-c",
            "from app.worker import claim; import os; assert claim(); os._exit(9)",
        ]
    )
    assert crash.returncode == 9
    assert not tick()
    with engine.begin() as c:
        sql(c, "UPDATE jobs SET available=now() WHERE organization_id=:o", o=org)
    subprocess.run(
        [
            sys.executable,
            "-c",
            "from app.worker import tick; assert tick(); assert not tick()",
        ],
        check=True,
    )
    result = t["clerk"].get("/api/v1/invoices").json()
    assert (
        len(result) == 1
        and result[0]["id"] == i
        and result[0]["fields"]["total"] == "1380"
    )


def test_ambiguous_source():
    from app.extract import observe

    reading, _ = Fake().read(sample(), "application/pdf")
    reading.fields.issue_date.source = "03/04/2026"
    assert (
        observe(reading, sample(), "application/pdf")[2]["issue_date"]["state"]
        == "Check this"
    )
