import pytest
from sqlalchemy.exc import DBAPIError

from app.db import engine, sql


def test_session(team):
    org, t = team()
    client = t["clerk"]
    assert client.get("/api/v1/me").json()["user"]["org"] == org
    assert client.post("/api/v1/logout").is_success
    assert client.get("/api/v1/me").status_code == 401


def test_immutable(team):
    org, _ = team()
    with engine.begin() as c:
        sql(
            c,
            "INSERT INTO audit_events(organization_id,actor,action) VALUES(:o,'test','test')",
            o=org,
        )
    for stmt in ["UPDATE audit_events SET actor='changed'", "DELETE FROM audit_events"]:
        with pytest.raises(DBAPIError), engine.begin() as c:
            sql(c, stmt + " WHERE organization_id=:o", o=org)


def test_audit_trigger_has_fixed_search_path():
    with engine.connect() as c:
        config = sql(
            c, "SELECT proconfig FROM pg_proc WHERE oid='public.immutable_event()'::regprocedure"
        ).scalar_one()
    assert "search_path=pg_catalog, public, pg_temp" in config
