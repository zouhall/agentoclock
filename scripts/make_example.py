"""Build the example record and receipt from the public study data.

usage: python3 scripts/make_example.py
Reads data/jobs.csv and data/speed.json. Writes data/example-record.json and assets/receipt-example.png.
The phrases are rebuilt from the hour columns, so no log text is involved.
"""
import csv
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "scripts"))

from agentoclock import receipt  # noqa: E402
from make_chart import said_label  # noqa: E402


def main():
    speed = json.load(open(os.path.join(ROOT, "data", "speed.json")))
    pairs, by_size = [], {"hours": 0, "days": 0, "weeks": 0}
    rows = list(csv.DictReader(open(os.path.join(ROOT, "data", "jobs.csv"))))
    for r in rows:
        lo, hi = float(r["said_hours_low"]), float(r["said_hours_high"])
        size = "hours" if lo < 8 else "days" if lo < 40 else "weeks"
        by_size[size] += 1
        p = {"id": r["job"], "date": r["date"], "agent": "study", "model": r["model"],
             "phrase": said_label(lo, hi, r["wording"]), "size": size, "said_h_lo": lo, "said_h_hi": hi,
             "kind": "agent_work", "outcome": r["outcome"], "asked": r["asked"] == "yes",
             "took_min": None, "ratio": None, "verdict": None}
        if r["outcome"] == "done" and r["took_wall_minutes"]:
            took = float(r["took_wall_minutes"])
            p.update(took_min=took, ratio=round(lo * 60 / took, 2),
                     verdict="early" if took < lo * 60 else "late" if took > hi * 60 else "in_range")
        pairs.append(p)
    record = {
        "schema": 1, "generated_at": "2026-11-25T00:00:00Z", "installed_at": None,
        "window": {"first": "2026-10-14", "last": "2026-11-25", "days": 43},
        "sources": [{"agent": "study", "files": 5218, "agent_messages": 58517}],
        "speed": {
            "top": {"turns": speed["top"]["runs"], "p50_min": speed["top"]["p50_min"], "p75_min": speed["top"]["p75_under_min"],
                    "p90_min": speed["top"]["p90_under_min"], "p99_min": speed["top"]["p99_under_min"],
                    "over_60_min_share": speed["top"]["over_60_min_share"]},
            "sub": {"turns": speed["sub"]["runs"], "p50_min": speed["sub"]["p50_min"], "p75_min": None,
                    "p90_min": speed["sub"]["p90_under_min"], "p99_min": speed["sub"]["p99_under_min"], "over_60_min_share": None},
        },
        "claims": {"agent_messages": 58517, "found": len(rows), "by_size": by_size,
                   "big_per_1000": None, "big_per_1000_before": None, "big_per_1000_after": None, "pending": 0},
        "pairs": pairs,
    }
    with open(os.path.join(ROOT, "data", "example-record.json"), "w") as f:
        json.dump(record, f, indent=1)
        f.write("\n")
    receipt.render_png(record, os.path.join(ROOT, "assets", "receipt-example.png"))
    print(receipt.render_text(record))


if __name__ == "__main__":
    main()
