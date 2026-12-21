import zxingcpp

from app.extract import inspect, render
from app.rules import check
from scripts.generate import CASES, document, truth


def test_ground_truth():
    layouts = {"development": set(), "test": set()}
    for layout in range(12):
        for n, case in enumerate(CASES):
            t = truth(layout, n)
            layouts[t["split"]].add(t["layout"])
            if case in ("file", "duplicate", "similar"):
                continue
            qr = []
            if case == "qr":
                raw, _ = document(t)
                mime, page = inspect(raw)
                qr = [r.text for r in zxingcpp.read_barcodes(render(raw, mime, page))]
            issues = check(
                t["fields"],
                t["lines"],
                supplier=t["supplier"],
                meta={"qr": qr},
                today="2026-12-21",
            )
            assert set(t["expected"]) == {x["code"] for x in issues}, (
                layout,
                case,
                issues,
            )
    assert layouts["development"].isdisjoint(layouts["test"])
