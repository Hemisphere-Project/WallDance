"""Two dancers the whole take, no truth file: how often do the ropes give two separate positions?

For the 8/12 take 6 (Thomas 11/12: two dancers the whole take; the detector sees one body for the pair
most of it, so the app had 2 points 32 % of the take, and « Exactly N » 99.6 % but the second point then
rides on the first). Per sampled frame: loaded ropes, the distance between two rope ends, and the rope
ids, so the share with two distinct positions can be set against the app's 32 %.

  take_two.py <run dir> [--apart 30]
"""
from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

import numpy as np


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("run")
    ap.add_argument("--apart", type=float, default=30.0, help="two ends this far apart = two positions, px")
    a = ap.parse_args()
    run = Path(a.run)
    s = json.loads((run / "summary.json").read_text())
    rows = [r for r in csv.DictReader(open(run / "ends.csv")) if r.get("loaded", "1") == "1"]
    by = defaultdict(list)
    for r in rows:
        by[int(r["frame"])].append(r)
    frames = list(range(s["first"], s["last"] + 1, s["params"]["step"]))
    n = len(frames)
    counts = np.array([len(by.get(f, [])) for f in frames])
    dist = []
    two_apart = 0
    for f in frames:
        rs = [r for r in by.get(f, []) if r.get("hidden", "0") == "0"]
        if len(rs) >= 2:
            p = np.array([[float(r["end_x"]), float(r["end_y"])] for r in rs])
            d = float(np.min([np.hypot(*(p[i] - p[j])) for i in range(len(p)) for j in range(i + 1, len(p))]))
            dist.append(d)
            two_apart += d >= a.apart
    res = {
        "run": str(run), "samples": n,
        "loaded_ropes_per_sample": {str(k): int((counts == k).sum()) for k in range(int(counts.max()) + 1)},
        "two_or_more": round(float((counts >= 2).mean()), 3),
        "two_seen_apart": round(two_apart / n, 3),
        "end_distance_median": round(float(np.median(dist)), 1) if dist else None,
        "end_distance_p10_p90": [round(float(np.percentile(dist, q)), 1) for q in (10, 90)] if dist else None,
        "rope_ids": len({r["rope"] for r in rows}),
    }
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
