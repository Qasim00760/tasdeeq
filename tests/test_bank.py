from app.db import engine, sql

from .test_finance import configure_finance, receipt, review
from .test_orders import vote
from .test_read import upload


def fictional_iban(seed):
    account = ("0" * 19) + str(seed)
    check = (
        98 - int(account + "281000") % 97
    )  # SA -> 28,10; check digits initially zero
    return "SA" + f"{check:02d}" + account


def request(t, iban):
    return t["admin"].post(
        "/api/v1/bank-changes",
        json={
            "supplier": "Wadi Paper",
            "iban": iban,
            "reason": "Fictional change ticket CH-001",
        },
    )


def resolve(client, identifier, approve=True, verified=True):
    return client.post(
        "/api/v1/bank-changes/" + identifier + "/decision",
        json={
            "approve": approve,
            "verified_independently": verified,
            "reason": "Fictional independent callback reference",
        },
    )


def test_bank_change_dual_control_and_stale_export(team, monkeypatch):
    o, t = team()
    _, other = team()
    configure_finance(t, monkeypatch)
    assert receipt(t, "GRN-01", 3).is_success
    assert request(t, "SA00").status_code == 422
    initial = request(t, fictional_iban(1))
    assert initial.status_code == 201, initial.text
    i = initial.json()["id"]
    assert request(t, fictional_iban(2)).status_code == 409
    assert t["clerk"].get("/api/v1/bank-changes").status_code == 403
    assert resolve(other["approver"], i).status_code == 404
    assert resolve(t["admin"], i).status_code == 403
    assert resolve(t["approver"], i, verified=False).status_code == 422
    # Even if the requester acquires the approver role, they may not resolve it.
    with engine.begin() as c:
        sql(
            c,
            "UPDATE memberships SET role='approver' WHERE organization_id=:o AND actor='admin'",
            o=o,
        )
    assert resolve(t["admin"], i).status_code == 403
    with engine.begin() as c:
        sql(
            c,
            "UPDATE memberships SET role='admin' WHERE organization_id=:o AND actor='admin'",
            o=o,
        )
    path = upload(t)
    assert "finance_bank_pending" in {
        x["code"] for x in review(t, path, iban=fictional_iban(1))["checks"]
    }
    assert resolve(t["approver"], i).json()["status"] == "approved"
    assert resolve(t["second"], i).status_code == 409
    assert review(t, path, iban=fictional_iban(1))["status"] == "ready_for_approval"
    approved = vote(t, path).json()
    assert approved["status"] == "approved"
    change = request(t, fictional_iban(2)).json()["id"]
    body = {"ids": [approved["id"]], "format": "xlsx"}
    assert t["clerk"].post("/api/v1/exports", json=body).status_code == 409
    assert resolve(t["second"], change).json()["status"] == "approved"
    assert t["clerk"].post("/api/v1/exports", json=body).status_code == 409
    assert review(t, path, iban=fictional_iban(2))["status"] == "ready_for_approval"
