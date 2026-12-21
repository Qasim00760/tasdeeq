"""Report invoice number accuracy without changing the evaluator or its inputs."""

import json
from collections import defaultdict

from .evaluate import ROOT, baseline, digest, scores


def main():
    groups = defaultdict(list)
    for sample in json.loads((ROOT / "truth.json").read_text(encoding="utf8")):
        if sample["split"] != "test":
            continue
        path = ROOT / sample["file"]
        raw = path.read_bytes()
        if digest(raw) != sample["digest"]:
            raise ValueError("Dataset changed. Regenerate it.")
        groups[sample["layout"], path.suffix, sample["language"]].append(
            {**sample, "prediction": baseline(raw)}
        )
    for group, entries in sorted(groups.items()):
        print(
            *group, len(entries), "files", scores(entries, [])["Field · invoice_number"]
        )


if __name__ == "__main__":
    main()
