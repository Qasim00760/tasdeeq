import json
from pathlib import Path

from scripts.evaluate import scores
from scripts.generate import truth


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
