import base64

import pytest

from app.rules import check

from .test_read import upload

F = dict(
    type="invoice",
    supplier="Sample",
    invoice_number="INV-123",
    currency="SAR",
    total="115",
    issue_date="2025-01-01",
    due_date="2025-02-01",
    tax_number="300000000000003",
    tax_rate="15",
    tax_amount="15",
    iban="SA00",
    subtotal="100",
)
L = dict(quantity="2", unit_price="50", line_total="100")
S = dict(name="Sample", country="SA", iban="SA00")


def qr(total="115", stamp="2025-01-01T12:00:00Z"):
    return base64.b64encode(
        b"".join(
            bytes([i, len(x)]) + x.encode()
            for i, x in enumerate(["Sample", F["tax_number"], stamp, total, "15"], 1)
        )
    ).decode()


VALID_QR = qr()


@pytest.mark.parametrize(
    "code,change",
    [
        *(
            ("missing_" + k, {k: None})
            for k in ["supplier", "invoice_number", "issue_date", "currency", "total"]
        ),
        ("line", {"price": "45"}),
        ("subtotal", {"subtotal": "200"}),
        ("total", {"total": "10"}),
        ("file", {"digest": "same"}),
        ("duplicate", {"number": "inv 123"}),
        ("similar", {"number": "INV-124"}),
        ("iban", {"iban": "SA99"}),
        ("unknown", {"supplier_record": None}),
        ("tax_number", {"tax_number": "345"}),
        ("rate", {"tax_rate": "18"}),
        ("future", {"issue_date": "2099-02-02"}),
        ("due", {"due_date": "2024-02-02"}),
        ("qr", {"qr": qr("118")}),
        ("qr", {"qr": qr(stamp="2025-02-01T00:00:00Z")}),
        ("original", {"type": "credit_note"}),
    ],
)
def test_pair(code, change):
    def run(
        price="50", digest="new", number="XYZ", supplier_record=S, qr=VALID_QR, **kw
    ):
        return {
            x["code"]
            for x in check(
                {**F, **kw},
                [{**L, "unit_price": price}],
                supplier=supplier_record,
                prior=[
                    {
                        "digest": "same",
                        "fields": {**F, "invoice_number": number},
                        "id": "1",
                    }
                ],
                digest=digest,
                meta={"qr": [qr]},
            )
        }

    assert run() == {"qr_match"}
    assert code in run(**change)


def test_special():
    for f in [
        dict(tax_rate="0", tax_amount="0", total="100"),
        dict(tax_mode="inclusive", total="100"),
        dict(tax_mode="exempt", tax_rate=None, tax_amount=None, total="100"),
    ]:
        assert not check({**F, **f}, [L], supplier=S)
    assert not check(
        {
            **F,
            "type": "credit_note",
            "original_invoice": "XYZ",
            "total": "-115",
            "subtotal": "-100",
            "tax_amount": "-15",
        },
        [{**L, "quantity": "-2", "line_total": "-100"}],
        supplier=S,
    )


def test_review(team):
    _, t = team()
    url = upload(t, "correct")
    clerk = t["clerk"]
    x = clerk.get(url).json()
    assert x["status"] == "needs_review"
    body = dict(
        version=x["version"],
        fields={**x["fields"], "subtotal": "840"},
        lines=x["lines"],
    )
    assert t["approver"].put(url, json=body).status_code == 403
    changed = clerk.put(url, json=body).json()
    assert changed["status"] == "ready_for_approval"
    assert clerk.put(url, json=body).status_code == 409
    assert any(
        event["action"] == "Edited"
        and event["old_value"]["fields"]["subtotal"] == "870"
        for event in changed["history"]
    )
    dup = clerk.get(upload(t, "correct")).json()
    assert {"file", "duplicate"} <= {x["code"] for x in dup["checks"]}
    assert dup["status"] == "needs_review"
    injected = clerk.get(upload(t, "instructions")).json()
    assert injected["status"] == "ready_for_approval" and not injected["approvals"]


def test_duplicate_number_is_blocked_despite_changed_amount_or_currency():
    for change in ({"total": "120"}, {"currency": "AED"}, {"total": None}):
        found = check(
            F,
            [L],
            supplier=S,
            prior=[{"id": "previous", "digest": "old", "fields": {**F, **change}}],
        )
        assert any(i["code"] == "duplicate" and i["severity"] == "block" for i in found)
    other = {**F, "supplier": "Different supplier"}
    assert not check(
        F, [L], supplier=S, prior=[{"id": "previous", "digest": "old", "fields": other}]
    )


def test_unverified_financial_evidence_requires_confirmation():
    ev = {
        "iban": {"state": "not independently checked", "source": F["iban"], "page": 1}
    }
    assert any(
        x["code"] == "source_iban" and x["severity"] == "block"
        for x in check(F, [L], supplier=S, ev=ev)
    )
    assert not check(F, [L], supplier=S, ev=ev, meta={"corrected": ["iban"]})


def test_line_arithmetic_discrepancy_blocks_approval():
    issues = check(F, [{**L, "unit_price": "45"}], supplier=S)
    assert any(x["code"] == "line" and x["severity"] == "block" for x in issues)


def test_existing_verified_evidence_with_mismatching_literal_blocks_recheck():
    ev = {"total": {"state": "Verified", "source": "118", "page": 1}}
    assert any(
        x["code"] == "source_total" and x["severity"] == "block"
        for x in check(F, [L], supplier=S, ev=ev)
    )
