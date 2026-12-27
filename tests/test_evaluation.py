import json
from pathlib import Path

import httpx
import pymupdf as pdf
import pytest

from app.extract import Fake, Gemini, locate
from scripts import evaluate
from scripts.evaluate import scores
from scripts.generate import CASES, document, stabilize, truth

from .test_read import sample


def test_metrics():
    t = truth(0, 0)
    row = {
        **t,
        "prediction": t["fields"],
        "predicted_lines": t["lines"],
        "detected": [],
        "ms": 20,
        "ready": True,
    }
    wrong = {
        **row,
        "prediction": {**t["fields"], "total": "0"},
        "ms": 50,
        "expected": ["total"],
    }
    result = scores([row, wrong], ["total"])
    assert result["Wrong reaching ready"] == "100.0% (1/1)"
    assert result["Clean reaching ready"] == "100.0% (1/1)"
    assert result["Line F1"] == "100.0% (4/4)"
    assert result["Field · total"] == "50.0% (1/2)"
    assert result["Detected · total"] == "0.0% (0/1)"
    assert result["p95 ms"] == "50"


def test_report_matches_ui():
    data = json.loads(Path("public/quality.json").read_text(encoding="utf8"))
    md = Path("docs/evaluation.md").read_text(encoding="utf8")
    assert data["description"] in md
    for group in [data["baseline"], data["gemini"]]:
        for metric in group.get("All", {}):
            assert (
                "| "
                + metric
                + " | "
                + " | ".join(v.get(metric, "N/A (0)") for v in group.values())
                + " |"
                in md
            )


def test_arabic_samples_print_in_reading_order():
    t = truth(0, 7)
    assert t["language"] == "ar" and t["fields"]["issue_date"] == "2025-01-05"
    with pdf.open(stream=document(t)[0], filetype="pdf") as doc:
        assert locate(doc[0], "٢٠٢٥-٠١-٠٥")[0]
        assert locate(doc[0], "S-٠٠-٠٠٧")[0]
        assert not locate(doc[0], "٠٥-٠١-٢٠٢٥")[0]


def answers(monkeypatch, *steps):
    queue = list(steps)

    def read(self, data, mime):
        step = queue.pop(0)
        if isinstance(step, int):
            call = httpx.Request("POST", "https://example.invalid")
            raise httpx.HTTPStatusError(
                "error", request=call, response=httpx.Response(step, request=call)
            )
        if step == "bad":
            raise ValueError("invalid")
        return Fake().read(sample(), "application/pdf")

    monkeypatch.setattr(Gemini, "read", read)
    monkeypatch.setattr(evaluate.time, "sleep", lambda s: None)
    return evaluate.request(b"", "application/pdf"), queue


def test_live_request_retries_then_succeeds(monkeypatch):
    entry, _ = answers(monkeypatch, *[503] * 5, "bad", "ok")
    assert entry["reading"]["fields"]["invoice_number"]["value"] == "INV-201"


@pytest.mark.parametrize("steps", [[429] * 7, ["bad", *[503] * 6], [403, "ok"]])
def test_unavailable_service_is_not_scored(monkeypatch, steps):
    assert answers(monkeypatch, *steps)[0] is None


def test_unusable_answer_counts_as_wrong(monkeypatch):
    entry, _ = answers(monkeypatch, *["bad"] * 4)
    assert entry["failed"] == "ValueError"
    t = truth(0, 0)
    row = {
        **t,
        **entry,
        "prediction": {},
        "predicted_lines": [],
        "detected": [],
        "ready": False,
    }
    result = scores([row], [])
    assert result["Ten key fields combined"] == "0.0% (0/10)"
    assert result["Unusable answers"] == "100.0% (1/1)"
    assert result["Wrong reaching ready"] == "0.0% (0/1)"


def test_samples_are_identical_on_every_run():
    for case in (0, 7, 8, CASES.index("qr")):
        assert document(truth(0, case))[0] == document(truth(0, case))[0]


@pytest.mark.parametrize("name", ["FOB1YQR-8M", "FOBzKCg-zwk", "a-1-b2"])
def test_random_item_names_of_any_length_are_removed(name):
    with pdf.open() as d:
        d.new_page()
        xref = d.get_new_xref()
        d.update_object(xref, f"<</fzFrm-{name}-12 1 0 R/fzImg-{name}-9 1 0 R>>")
        stabilize(d)
        assert d.xref_object(xref, compressed=True) == "<</item-1 1 0 R/item-0 1 0 R>>"
