"""Score held-out layouts. Live calls are opt-in and independently resumable."""

import argparse
import json
import math
import re
import statistics
import time
from collections import Counter
from decimal import Decimal
from pathlib import Path

import pymupdf as pdf

from app.db import cfg, digest, js
from app.extract import (
    HEAD,
    NUM,
    PROMPT,
    VERSION,
    Gemini,
    Reading,
    estimate,
    norm,
    observe,
)
from app.rules import check, key

from .generate import ROOT, generate


def baseline(data):
    result = dict.fromkeys(HEAD, None)
    if data.startswith(b"%PDF"):
        with pdf.open(stream=data, filetype="pdf") as doc:
            text = "\n".join(p.get_text() for p in doc)
            for k in HEAD:
                m = re.search(
                    "^" + k.replace("_", " ").title() + r"\n([^\n]+)", text, re.M
                )
                if m:
                    result[k] = norm(k, m.group(1))
            if "\nINVOICE\n" in text:
                result["type"] = "invoice"
            if "\nCREDIT NOTE\n" in text:
                result["type"] = "credit_note"
    return result


def canonical(k, v):
    return Decimal(v) if k in NUM and v else v


def scores(entries, codes):
    def rate(a, b):
        return f"{100 * a / b:.1f}% ({a}/{b})" if b else "N/A (0)"

    total = len(entries)
    metrics = {}
    for k in HEAD:
        present = [
            r
            for r in entries
            if r["fields"][k] is not None or r["prediction"].get(k) is not None
        ]
        metrics["Field · " + k] = rate(
            sum(
                canonical(k, r["fields"][k]) == canonical(k, r["prediction"].get(k))
                for r in present
            ),
            len(present),
        )
    if not total or "detected" not in entries[0]:
        return metrics
    found = expected = tp = correct = wrong = escaped = 0
    for r in entries:

        def items(lines):
            return Counter(
                tuple(sorted((k, canonical(k, v)) for k, v in x.items())) for x in lines
            )

        target, got = items(r["lines"]), items(r["predicted_lines"])
        tp += sum((target & got).values())
        expected += sum(target.values())
        found += sum(got.values())
        exact = target == got and all(
            canonical(k, r["fields"][k]) == canonical(k, r["prediction"].get(k))
            for k in HEAD
        )
        correct += int(exact)
        bad = not exact or bool(r["expected"])
        wrong += int(bad)
        escaped += int(bad and r["ready"])
    metrics.update(
        {
            "Line precision": rate(tp, found),
            "Line recall": rate(tp, expected),
            "Line F1": rate(2 * tp, expected + found),
            "No extraction correction": rate(correct, total),
            "Wrong reaching ready": rate(escaped, wrong),
        }
    )
    for code in codes:
        positives = [r for r in entries if code in r["expected"]]
        negatives = [r for r in entries if code not in r["expected"]]
        metrics["Detected · " + code] = rate(
            sum(code in r["detected"] for r in positives), len(positives)
        )
        metrics["False alarms · " + code] = rate(
            sum(code in r["detected"] for r in negatives), len(negatives)
        )
    lat = sorted(r["ms"] for r in entries)
    costs = [Decimal(r["cost"]) for r in entries if r.get("cost") is not None]
    metrics.update(
        {
            "Median ms": str(statistics.median(lat)),
            "p95 ms": str(lat[math.ceil(0.95 * total) - 1]),
            "List price USD / invoice": str(sum(costs) / total)
            if len(costs) == total
            else "Unavailable",
        }
    )
    return metrics


def evaluate(live=False, refresh=False):
    path = ROOT / "truth.json"
    data = (
        generate()
        if refresh or not path.exists()
        else json.loads(path.read_text(encoding="utf8"))
    )
    held = [t for t in data if t["split"] == "test"]
    codes = sorted({v for t in data for v in t["expected"]})
    base = []
    responses = []
    cache = Path(".local/responses")
    cache.mkdir(parents=True, exist_ok=True)
    stopped = False
    for t in held:
        raw = (ROOT / t["file"]).read_bytes()
        if digest(raw) != t["digest"]:
            raise ValueError("Dataset changed. Regenerate it.")
        base.append({**t, "prediction": baseline(raw)})
        mime = "application/pdf" if t["file"].endswith("pdf") else "image/jpeg"
        dest = cache / (
            digest((cfg.gemini_model + VERSION + PROMPT + t["digest"]).encode())
            + ".json"
        )
        if live and cfg.gemini_api_key and not stopped and not dest.exists():
            for attempt in range(3):
                try:
                    start = time.monotonic()
                    result, usage = Gemini().read(raw, mime)
                    entry = {
                        "reading": result.model_dump(),
                        "ms": int(1000 * (time.monotonic() - start)),
                        "usage": usage,
                        "cost": estimate(cfg.gemini_model, usage),
                    }
                    temp = dest.with_suffix(".tmp")
                    temp.write_text(js(entry), encoding="utf8")
                    temp.replace(dest)
                    break
                except Exception as e:
                    print("Reader interrupted:", type(e).__name__)
                    if attempt == 2:
                        stopped = True
                    else:
                        time.sleep(2**attempt)
        if not dest.exists():
            continue
        entry = json.loads(dest.read_text(encoding="utf8"))
        f, lines, ev, meta = observe(
            Reading.model_validate(entry["reading"]), raw, mime
        )
        supplier = t["supplier"]
        if supplier and key(f["supplier"]) != key(supplier["name"]):
            supplier = None
        issues = check(
            f,
            lines,
            supplier=supplier,
            prior=t["prior"],
            digest=t["digest"],
            meta=meta,
            ev=ev,
            today="2026-12-21",
        )
        responses.append(
            {
                **t,
                **entry,
                "prediction": f,
                "predicted_lines": lines,
                "detected": [i["code"] for i in issues],
                "ready": not any(i["severity"] == "block" for i in issues),
            }
        )

    def breakdown(items):
        return {
            k: scores(
                [r for r in items if k in ("All", r["quality"], r["language"])], codes
            )
            for k in ["All", "en", "ar", "bilingual", "clean", "degraded"]
        }

    state = (
        "not yet run"
        if not responses
        else "partial"
        if len(responses) < len(held)
        else "complete"
    )
    intro = f"""{len(data)} synthetic invoices across 12 layouts. Development uses layouts 00–08. Test uses 09–11 ({len(held)} files). English, Arabic and bilingual samples cover Saudi Arabia, the UAE and Pakistan. Files include multi-page PDFs, simulated camera degradation and credit notes.

Gemini ({cfg.gemini_model}) is {state}. {len(responses)} of {len(held)} test responses are cached. The baseline reads English labels followed by a newline in the PDF text layer. It has no OCR or line parser. Results on synthetic documents may not generalize to real invoices.

Field scores exclude pairs where both values are absent. Lines require an exact normalized row match. Wrong means a transcription error or a planted issue, including warnings. Wrong reaching ready uses all wrong cases as denominator. Detection and false alarm rates use positive and negative cases separately. Latency measures successful provider calls. Estimated cost uses published token prices, not a bill. Partial runs exclude missing responses."""
    report = {
        "state": state,
        "description": intro,
        "baseline": breakdown(base),
        "gemini": breakdown(responses) if responses else {},
    }
    Path("public/quality.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf8"
    )
    md = ["# Extraction evaluation", intro]
    for label, section in [
        ("Text-layer baseline", report["baseline"]),
        ("Gemini", report["gemini"]),
    ]:
        md.append("## " + label)
        if not section:
            md.append("Not yet run.")
            continue
        table = [
            "| Metric | " + " | ".join(section) + " |",
            "|---|" + "---|" * len(section),
        ]
        for name in section["All"]:
            table.append(
                "| "
                + name
                + " | "
                + " | ".join(v.get(name, "N/A (0)") for v in section.values())
                + " |"
            )
        md.append("\n".join(table))
    Path("docs/evaluation.md").write_text("\n\n".join(md) + "\n", encoding="utf8")
    print(intro)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--refresh", action="store_true")
    args = parser.parse_args()
    evaluate(args.live, args.refresh)
