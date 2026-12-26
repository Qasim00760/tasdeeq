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
