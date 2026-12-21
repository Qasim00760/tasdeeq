from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from app.db import engine, sql
from app.orders import HEADERS

from .test_read import upload


def load(t, qty=3):
    a = t["admin"]
    for k, data in [
        ("suppliers", "Wadi Paper,SA,,SA00"),
        ("orders", f"PO-82,Wadi Paper,SAR,BX1,Archive boxes,{qty},600"),
    ]:
        path = "/api/v1/catalog/" + k
        assert (
            a.post(path, files={"file": HEADERS[k] + "\nbad"})
            .json()["error"]["message"]
            .startswith("Row 2")
        )
        assert a.post(path, files={"file": HEADERS[k] + "\n" + data}).is_success


def vote(t, url, actor="approver", approve=True):
    c = t[actor]
    return c.post(
        url + "/decision",
        json={
            "version": c.get(url).json()["version"],
            "approve": approve,
            "comment": "Checked",
        },
    )


def change(t, url, **changes):
    c = t["clerk"]
    x = c.get(url).json()
    return c.put(
        url,
        json=dict(
            version=x["version"], fields={**x["fields"], **changes}, lines=x["lines"]
        ),
    ).json()


def test_race(team):
    _, t = team()
    load(t)
    a = upload(t)
    b = upload(t, "instructions")
    inv = t["clerk"].get(b).json()
    other = t["clerk"].get(a).json()
    assert inv["detail"]["suggestions"] == ["PO-82"]
    data = dict(
        version=inv["version"],
        fields={**other["fields"], "invoice_number": "INV-999"},
        lines=[{**other["lines"][0], "sku": None}],
    )
    assert t["clerk"].put(b, json=data).json()["status"] == "ready_for_approval"
    barrier = Barrier(2)

    def consume(path):
        barrier.wait()
        return vote(t, path).json()

    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(consume, [a, b]))
    assert sorted(x["status"] for x in results) == ["approved", "needs_review"]
    assert any(c["code"] == "overbilling" for x in results for c in x["checks"])
    assert t["clerk"].get("/api/v1/catalog/orders").json()[0]["lines"][0]["used"] == "2"


def test_limits(team):
    o, t = team()
    load(t)
    url = upload(t)
    assert vote(t, url, "clerk").status_code == 403
    inv = change(t, url, iban="SA11")
    assert inv["status"] == "needs_review" and any(
        x["code"] == "iban" for x in inv["checks"]
    )
    assert vote(t, url).status_code == 409
    change(t, url, iban="SA00")
    with engine.begin() as c:
        sql(
            c,
            "UPDATE memberships SET role='approver' WHERE actor='clerk' AND organization_id=:o",
            o=o,
        )
        sql(c, """INSERT INTO settings VALUES(:o,'{"approval":"20"}')""", o=o)
    assert vote(t, url, "clerk").status_code == 403
    assert vote(t, url).json()["status"] == "ready_for_approval"
    assert vote(t, url).status_code == 409
    assert vote(t, url, "second").json()["status"] == "approved"
    with engine.begin() as c:
        sql(
            c,
            "UPDATE memberships SET role='clerk' WHERE actor='clerk' AND organization_id=:o",
            o=o,
        )
    revised = change(t, url, buyer="Sample")
    assert not revised["approvals"] and revised["status"] == "ready_for_approval"
    assert vote(t, url, approve=False).json()["status"] == "rejected"


def test_override_and_other_org(team):
    _, t = team()
    _, others = team()
    path = upload(t, "instructions")
    inv = change(t, path, supplier=None)
    body = {
        "code": "missing_supplier",
        "version": inv["version"],
        "reason": "Verified separately",
    }
    assert (
        others["clerk"]
        .put(
            path,
            json=dict(version=inv["version"], fields=inv["fields"], lines=inv["lines"]),
        )
        .status_code
        == 404
    )
    assert t["clerk"].post(path + "/override", json=body).status_code == 403
    assert (
        t["admin"].post(path + "/override", json={**body, "reason": " "}).status_code
        == 422
    )
    result = t["admin"].post(path + "/override", json=body).json()
    assert result["status"] == "ready_for_approval"
    assert result["overrides"]["missing_supplier"] == body["reason"]


def test_rejected_duplicate_and_tenant_boundary(team):
    _, t = team()
    _, other = team()
    load(t)
    one = upload(t)
    assert vote(t, one, approve=False).json()["status"] == "rejected"
    two = upload(t)
    repeated = t["clerk"].get(two).json()
    assert {"file", "duplicate"} <= {x["code"] for x in repeated["checks"]}
    assert repeated["status"] == "needs_review"
    assert vote(t, two).status_code == 409
    foreign = other["approver"].post(
        two + "/decision",
        json={"version": repeated["version"], "comment": "Check", "approve": True},
    )
    assert foreign.status_code == 404
    # Same bytes and PO number, with no supplier or PO imported in this workspace.
    own = other["clerk"].get(upload(other)).json()
    codes = {x["code"] for x in own["checks"]}
    assert "po_missing" in codes and not codes.intersection({"file", "duplicate"})
    assert other["clerk"].get("/api/v1/catalog/orders").json() == []


def test_repeat_sku_lines_cannot_each_claim_all_remaining_units(team):
    _, t = team()
    load(t, qty=3)
    url = upload(t)
    c = t["clerk"]
    inv = c.get(url).json()
    body = dict(version=inv["version"], fields=inv["fields"], lines=inv["lines"] * 2)
    result = c.put(url, json=body).json()
    issue = next(x for x in result["checks"] if x["code"] == "overbilling")
    assert issue["facts"]["current"] == "4"
    assert vote(t, url).status_code == 409
