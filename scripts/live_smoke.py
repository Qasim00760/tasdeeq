"""Use only fictional documents and an actual photo of a printed sample."""

import argparse
import json
import time
from pathlib import Path

from app.db import cfg
from app.extract import Gemini, inspect, observe
from app.rules import check

from .generate import document, truth


def run(photo: Path):
    if not cfg.gemini_api_key:
        raise SystemExit("Set GEMINI_API_KEY locally first.")
    samples = {
        "English PDF": document(truth(0, 0))[0],
        "Arabic PDF": document(truth(1, 0))[0],
        "Bilingual scan": document(truth(1, 10))[0],
        "Phone photo": photo.read_bytes(),
        "Instruction sample": Path("public/samples/instructions.pdf").read_bytes(),
    }
    out = Path(".local/live-smoke.json")
    out.parent.mkdir(exist_ok=True)
    results = []
    for name, raw in samples.items():
        mime, pages = inspect(raw)
        start = time.monotonic()
        reading, usage = Gemini().read(raw, mime)
        f, lines, ev, meta = observe(reading, raw, mime)
        issues = check(f, lines, ev=ev, meta=meta)
        status = (
            "needs_review"
            if any(x["severity"] == "block" for x in issues)
            else "ready_for_approval"
        )
        entry = {
            "sample": name,
            "model": cfg.gemini_model,
            "mime": mime,
            "pages": pages,
            "latency_ms": int((time.monotonic() - start) * 1000),
            "usage": usage,
            "issues": [x["code"] for x in issues],
            "status": status,
            "populated": sum(v is not None for v in f.values()),
        }
        results.append(entry)
        print(name, status)
        out.write_text(json.dumps(results, indent=2), encoding="utf8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("sample_photo", type=Path)
    run(parser.parse_args().sample_photo)
