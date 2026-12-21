import pytest
from fastapi.testclient import TestClient

from app.db import engine, session, sql
from app.main import app


@pytest.fixture
def team():
    orgs = []

    def create():
        with engine.begin() as c:
            o = str(
                sql(
                    c, "INSERT INTO organizations(name) VALUES('test') RETURNING id"
                ).scalar()
            )
            orgs.append(o)
            clients = {}
            for name in ["clerk", "approver", "second", "admin"]:
                sql(
                    c,
                    "INSERT INTO memberships VALUES(:o,:n,:n,:r)",
                    o=o,
                    n=name,
                    r=name if name != "second" else "approver",
                )
                clients[name] = TestClient(
                    app,
                    headers={"Authorization": "Bearer " + session(c, o, name)["token"]},
                )
            return o, clients

    yield create
    with engine.begin() as c:
        for o in orgs:
            sql(c, "DELETE FROM organizations WHERE id=:o", o=o)
