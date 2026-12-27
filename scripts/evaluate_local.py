"""Measure local extraction on the fixed synthetic development or held-out split.

No remote requests, no truth-based inference, and no production accuracy claim.
The unstructured local reader deliberately leaves line extraction to reviewers.
"""

import argparse
import json
import subprocess
from pathlib import Path

from app.db import digest
from app.extract import norm
from app.local_read import Local
from scripts.evaluate import KEY_FIELDS, canonical
from scripts.generate import ROOT, generate


def evaluate(split):
    languages = subprocess.check_output(["tesseract", "--list-langs"], text=True)
    if not {"eng", "ara"} <= set(languages.splitlines()):
        raise RuntimeError(
            "Install and verify the English and Arabic OCR language packs."
        )
    manifest = ROOT / "truth.json"
    docs = (
        json.loads(manifest.read_text(encoding="utf8"))
        if manifest.exists()
        else generate()
    )
    results = []
    reader = Local()
    for t in (x for x in docs if x["split"] == split):
        raw = (ROOT / t["file"]).read_bytes()
        if digest(raw) != t["digest"]:
            raise ValueError("Synthetic document digest changed.")
        mime = "application/pdf" if t["file"].endswith("pdf") else "image/jpeg"
        reading, _ = reader.read(raw, mime)
        fields = {
            k: norm(k, getattr(reading.fields, k).value)
            if getattr(reading.fields, k)
            else None
            for k in KEY_FIELDS
        }
        results.append((t, fields))

    def score(rows, keys):
        pairs = [
            (canonical(k, t["fields"][k]), canonical(k, f[k]))
            for t, f in rows
            for k in keys
            if t["fields"][k] is not None or f[k] is not None
        ]
        exact = sum(a == b for a, b in pairs)
        missing = sum(a is not None and b is None for a, b in pairs)
        return {
            "exact": exact,
            "denominator": len(pairs),
            "missing": missing,
            "wrong_nonempty": len(pairs) - exact - missing,
        }

    return {
        "split": split,
        "documents": len(results),
        "reader": reader.model,
        "ocr": subprocess.check_output(
            ["tesseract", "--version"], text=True
        ).splitlines()[0],
        "combined": {
            grp: score(
                [
                    (t, f)
                    for t, f in results
                    if grp in ("All", t["language"], t["quality"])
                ],
                KEY_FIELDS,
            )
            for grp in ("All", "en", "ar", "bilingual", "clean", "degraded")
        },
        "fields": {k: score(results, [k]) for k in KEY_FIELDS},
        "note": "Synthetic layouts only. Missing fields reduce exact match; all financial records require human verification, and unstructured lines are not extracted by this reader.",
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--split", choices=["development", "test"], default="test")
    parser.add_argument("--output", type=Path)
    opts = parser.parse_args()
    result = json.dumps(evaluate(opts.split), indent=2) + "\n"
    if opts.output:
        opts.output.write_text(result, encoding="utf8")
    print(result)
