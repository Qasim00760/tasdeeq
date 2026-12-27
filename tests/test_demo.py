from fastapi.testclient import TestClient

from app.db import engine, sql
from app.demo import SPARE, SPARES, cleanup, prepare
from app.main import app


def test_demo():
    c = TestClient(app)
    orgs = []
    for role in ["clerk", "approver"]:
        r = c.post("/api/v1/demo", json={"role": role}).json()
        c.headers.update({"Authorization": "Bearer " + r["token"]})
        orgs.append(c.get("/api/v1/me").json()["user"]["org"])
        assert len(c.get("/api/v1/invoices").json()) == 3
    assert orgs[0] != orgs[1]
    with engine.begin() as db:
        for o in orgs:
            sql(
                db,
                "UPDATE organizations SET expires_at=now()-interval '1 minute' WHERE id=:o",
                o=o,
            )
    assert cleanup() and cleanup()
    assert c.get("/api/v1/me").status_code == 401


def test_spare_workspaces():
    def spares():
        with engine.begin() as db:
            return {
                str(x)
                for x in sql(
                    db,
                    "SELECT id FROM organizations WHERE name=:n AND demo_key IS NULL",
                    n=SPARE,
                ).scalars()
            }

    # A worker used with this database earlier may have left spares behind.
    with engine.begin() as db:
        sql(
            db,
            "UPDATE organizations SET expires_at=now()-interval '1 minute' WHERE name=:n",
            n=SPARE,
        )
    while cleanup():
        pass
    made = [prepare() for _ in range(SPARES + 1)]
    assert made == [True] * SPARES + [False]
    waiting = spares()
    assert len(waiting) == SPARES
    seen = []
    try:
        # One visitor more than there are spares still gets a workspace.
        for _ in range(SPARES + 1):
            c = TestClient(app)
            r = c.post("/api/v1/demo", json={"role": "clerk"}).json()
            c.headers.update({"Authorization": "Bearer " + r["token"]})
            seen.append(c.get("/api/v1/me").json()["user"]["org"])
            assert c.get("/api/v1/me").json()["provider"] == "fake"
            assert len(c.get("/api/v1/invoices").json()) == 3
            assert c.get("/api/v1/overview").json()["approved"] == 1
            # Switching roles stays in the same workspace.
            again = c.post(
                "/api/v1/demo",
                json={"role": "approver", "workspace": r["workspace"]},
            ).json()
            c.headers.update({"Authorization": "Bearer " + again["token"]})
            assert c.get("/api/v1/me").json()["user"]["org"] == seen[-1]
        assert len(set(seen)) == SPARES + 1 and waiting < set(seen)
        assert not spares()
        with engine.begin() as db:
            left = sql(
                db,
                "SELECT max(extract(epoch FROM expires_at-now())) FROM organizations WHERE id=ANY(cast(:o as uuid[]))",
                o=seen,
            ).scalar()
        assert left <= 3600
    finally:
        with engine.begin() as db:
            sql(
                db,
                "UPDATE organizations SET expires_at=now()-interval '1 minute' WHERE id=ANY(cast(:o as uuid[]))",
                o=[*seen, *waiting],
            )
        while cleanup():
            pass


def test_expired_demo_key_creates_new_isolated_workspace():
    c = TestClient(app)
    prior = c.post("/api/v1/demo", json={"role": "clerk"}).json()
    c.headers["Authorization"] = "Bearer " + prior["token"]
    old = c.get("/api/v1/me").json()["user"]["org"]
    with engine.begin() as db:
        sql(
            db,
            "UPDATE organizations SET expires_at=now()-interval '1 minute' WHERE id=:o",
            o=old,
        )
    result = c.post(
        "/api/v1/demo", json={"role": "approver", "workspace": prior["workspace"]}
    )
    assert result.is_success, result.text
    fresh = result.json()
    assert fresh["renewed"] is True and fresh["workspace"] != prior["workspace"]
    c.headers["Authorization"] = "Bearer " + fresh["token"]
    profile = c.get("/api/v1/me").json()
    assert profile["user"]["org"] != old and profile["user"]["role"] == "approver"
    assert len(c.get("/api/v1/invoices").json()) == 3
    with engine.begin() as db:
        sql(
            db,
            "UPDATE organizations SET expires_at=now()-interval '1 minute' WHERE id=:o",
            o=profile["user"]["org"],
        )
    while cleanup():
        pass


def test_cleanup_failure_does_not_delay_private_claim_or_healthy_expiry(
    team, monkeypatch
):
    from pathlib import Path

    from app import demo
    from app.db import session
    from app.files import delete_objects
    from app.worker import work_cycle

    from .test_read import sample

    def workspace(name, minutes):
        with engine.begin() as db:
            org = str(
                sql(
                    db,
                    "INSERT INTO organizations(name,expires_at) VALUES(:n,now()+:m*interval '1 minute') RETURNING id",
                    n=name,
                    m=minutes,
                ).scalar_one()
            )
            demo.seed(db, org)
            token = session(db, org, "sample-clerk")["token"]
        return org, TestClient(app, headers={"Authorization": "Bearer " + token})

    oldest, old_client = workspace("Oldest expired demo", -2)
    healthy, _ = workspace("Healthy expired demo", -1)
    active, active_client = workspace("Active demo", 10)
    private, t = team()
    private_client = t["clerk"]
    queued = private_client.post("/api/v1/invoices", files={"file": sample()})
    assert queued.status_code == 202
    invoice = "/api/v1/invoices/" + queued.json()["id"]
    attempts = []
    originals = Path(".local/private")
    old_files = list((originals / oldest).iterdir())
    assert len(old_files) == 3

    def fail_once(org, ids):
        attempts.append(str(org))
        # The claim/deleting flag must be committed and its lock released before
        # the slow I/O. A separate transaction can acquire the row NOWAIT.
        with engine.begin() as db:
            state = sql(
                db,
                "SELECT deleting FROM organizations WHERE id=:o FOR UPDATE NOWAIT",
                o=org,
            ).scalar_one()
            assert state
        assert private_client.get(invoice).json()["status"] not in (
            "queued",
            "processing",
        )
        if str(org) == oldest and attempts.count(oldest) == 1:
            delete_objects(org, ids[:1])
            raise TimeoutError("Synthetic partial storage failure")
        delete_objects(org, ids)

    monkeypatch.setattr(demo, "delete_objects", fail_once)
    try:
        # The oldest expired demo also has a stale queued read. It must not
        # take the invoice claim away from the private workspace.
        with engine.begin() as db:
            sql(
                db,
                """INSERT INTO jobs(organization_id,invoice_id,available)
                SELECT organization_id,id,now()-interval '1 hour' FROM invoices
                WHERE organization_id=:o LIMIT 1""",
                o=oldest,
            )
        assert work_cycle(True) == (True, True)
        assert attempts == [oldest]
        assert old_client.get("/api/v1/me").status_code == 401
        assert len(list((originals / oldest).iterdir())) == 2
        with engine.begin() as db:
            row_state = sql(
                db,
                """SELECT deleting,cleanup_attempts,
                cleanup_after>now() AS deferred,cleanup_cursor IS NULL AS no_cursor
                FROM organizations WHERE id=:o""",
                o=oldest,
            ).one()
            assert tuple(row_state) == (True, 1, True, True)
            assert (
                sql(
                    db,
                    "SELECT count(*) FROM documents WHERE organization_id=:o",
                    o=oldest,
                ).scalar_one()
                == 3
            )
        assert work_cycle(True) == (False, True)
        assert attempts == [oldest, healthy]
        assert not list((originals / healthy).iterdir())
        with engine.begin() as db:
            assert (
                sql(
                    db, "SELECT count(*) FROM organizations WHERE id=:o", o=healthy
                ).scalar_one()
                == 0
            )
            sql(
                db,
                "UPDATE organizations SET cleanup_after=now()-interval '1 second' WHERE id=:o",
                o=oldest,
            )
        assert work_cycle(True) == (False, True)
        assert attempts == [oldest, healthy, oldest]
        assert not list((originals / oldest).iterdir())
        assert work_cycle(True) == (False, False)
        assert active_client.get("/api/v1/me").is_success
        assert len(list((originals / active).iterdir())) == 3
        assert (originals / private / queued.json()["id"]).exists()
    finally:
        monkeypatch.setattr(demo, "delete_objects", delete_objects)
        with engine.begin() as db:
            sql(
                db,
                "UPDATE organizations SET expires_at=now()-interval '1 minute',cleanup_after=NULL WHERE id=ANY(cast(:o as uuid[]))",
                o=[oldest, healthy, active],
            )
        while cleanup():
            pass


def test_cleanup_chunk_cursor_retries_without_dropping_document_rows(monkeypatch):
    from pathlib import Path

    from app import demo
    from app.files import delete_objects

    with engine.begin() as db:
        org = str(
            sql(
                db,
                "INSERT INTO organizations(name,expires_at) VALUES('Chunked demo',now()-interval '1 minute') RETURNING id",
            ).scalar_one()
        )
        demo.seed(db, org)
    monkeypatch.setattr(demo, "CLEANUP_CHUNK", 2)
    calls = []

    def remove(org, ids):
        calls.append(list(ids))
        delete_objects(org, ids)

    monkeypatch.setattr(demo, "delete_objects", remove)
    try:
        assert cleanup()
        assert len(calls[0]) == 2
        with engine.begin() as db:
            assert (
                sql(
                    db, "SELECT cleanup_cursor FROM organizations WHERE id=:o", o=org
                ).scalar_one()
                == calls[0][-1]
            )
            assert (
                sql(
                    db, "SELECT count(*) FROM documents WHERE organization_id=:o", o=org
                ).scalar_one()
                == 3
            )
        assert len(list((Path(".local/private") / org).iterdir())) == 1
        assert cleanup()
        assert len(calls[1]) == 1 and not set(calls[0]) & set(calls[1])
        assert not list((Path(".local/private") / org).iterdir())
        with engine.begin() as db:
            assert (
                sql(
                    db, "SELECT count(*) FROM organizations WHERE id=:o", o=org
                ).scalar_one()
                == 0
            )
    finally:
        with engine.begin() as db:
            sql(db, "UPDATE organizations SET cleanup_after=NULL WHERE id=:o", o=org)
        while cleanup():
            pass


def test_remote_cleanup_uses_single_exact_key_batch(monkeypatch):
    from uuid import uuid4

    import httpx
    import pytest

    from app.db import cfg
    from app.files import delete_objects

    org, first, second = uuid4(), uuid4(), uuid4()
    monkeypatch.setattr(cfg, "local_files", False)
    monkeypatch.setattr(cfg, "supabase_url", "https://storage.example.invalid")
    monkeypatch.setattr(cfg, "storage_bucket", "fictional")
    calls = []

    def request(method, url, **kwargs):
        calls.append((method, url, kwargs["json"], kwargs["timeout"]))
        return httpx.Response(
            200 if len(calls) == 1 else 503, request=httpx.Request(method, url)
        )

    monkeypatch.setattr("app.files.httpx.request", request)
    delete_objects(org, [first, second])
    assert calls == [
        (
            "DELETE",
            "https://storage.example.invalid/storage/v1/object/fictional",
            {"prefixes": [f"{org}/{first}", f"{org}/{second}"]},
            25,
        )
    ]
    with pytest.raises(httpx.HTTPStatusError):
        delete_objects(org, [first, second])
    assert len(calls) == 2
    with pytest.raises(ValueError):
        delete_objects(org, [first] * 1001)
    assert len(calls) == 2


def test_work_cycle_alternates_invoice_claim_and_bounded_cleanup(monkeypatch):
    from app.worker import work_cycle

    log = []
    monkeypatch.setattr("app.worker.tick", lambda: log.append("invoice") or True)
    monkeypatch.setattr("app.demo.cleanup", lambda: log.append("cleanup") or True)
    assert work_cycle(True) == (True, True)
    assert work_cycle(False) == (True, False)
    assert work_cycle(True) == (True, True)
    assert log == ["invoice", "cleanup", "invoice", "invoice", "cleanup"]
