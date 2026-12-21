from fastapi.testclient import TestClient

from app.db import engine, sql
from app.demo import cleanup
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
