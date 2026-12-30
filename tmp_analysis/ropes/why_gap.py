#!/usr/bin/env python3
"""Why the 12/12 build + ropes stays below the ropes alone: at each sample where the ropes cover every dancer
and the fused stream does not, the fusion's reason (why.json from fuse2.py) and the app's state
against the 08/10 truth.  why_gap.py <fused dir> <take>  (fuse2.py writes why.json)"""
import csv, json, math, sys
from collections import Counter, defaultdict
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "application" / "tests"))
from truth_score import Truth, on, assign  # noqa: E402
fdir, take = sys.argv[1], sys.argv[2]
s = json.loads((HERE / "a1212" / take / "summary.json").read_text())
w_raw, h_raw = s["size"]
stem = f"{Path(s['video']).parent.parent.name}__{Path(s['video']).stem}"
T = Truth.load(HERE.parents[1] / "application" / "tests" / "truth0810" / f"{stem}.npz")
H = T.h_take
P = lambda x, y: (h_raw - 1 - float(y), float(x))
def load(d, loaded_only=False):
    by = defaultdict(list)
    for r in csv.DictReader(open(HERE / d / take / "ends.csv")):
        if loaded_only and r.get("loaded") == "0":
            continue
        by[int(r["frame"])].append(P(r["end_x"], r["end_y"]) + (1.0,))
    return by
rope, fused, app = load("v11", True), load(fdir), load("a1212")
why = {int(k): v for k, v in json.loads((HERE / fdir / take / "why.json").read_text()).items()}
c = Counter(); sub = defaultdict(Counter); n = 0
for f in sorted(why):
    if f >= T.frames:
        continue
    dz = [((p[0], p[1]), b) for _, p, b, _, _ in T.at(f)]
    if not dz:
        continue
    n += 1
    full = lambda pts: len(assign(pts, dz, H)) == len(dz)
    if not full(rope[f]) or full(fused[f]):
        continue
    w = why[f]; r = w["reason"]
    c[r] += 1
    cl = w["clusters"]
    ondz = lambda x, y: [i for i, (p, b) in enumerate(dz) if on(*P(x, y), p, b, H)]
    if r == "no_doubled" or r == "app_shows_n":
        hits = [ondz(x, y) for x, y, _ in cl]
        if any(not h for h in hits):
            sub[r]["an app point on no dancer"] += 1
        elif len({i for h in hits for i in h}) < len(dz):
            sub[r]["two app points on one dancer, > 0.3 H apart"] += 1
        else:
            sub[r]["other"] += 1
    elif r == "disagree":
        for x, y, ok in cl:
            if not ok:
                if not ondz(x, y):
                    sub[r]["the unmatched app point is on no dancer"] += 1
                else:
                    near = min((math.hypot(x - ex, y - ey) for ex, ey, _ in w["ends"]), default=1e9) / H
                    raw = min((math.hypot(x - ex, y - ey) for ex, ey, _, _ in w["raw_loaded"]), default=1e9) / H
                    sub[r][f"app point on a dancer; nearest kept rope end {'<1' if near < 1 else '>=1'} H; "
                           f"nearest loaded end {'<0.5' if raw < 0.5 else '>=0.5'} H"] += 1
                break
    elif r == "acted":
        sub[r]["placed, still not every dancer"] += 1
gap = sum(c.values())
print(f"{take}: {n} samples with a dancer; ropes cover all and 12/12 + ropes does not: {gap} ({100 * gap / n:.1f} pts)")
for k, v in c.most_common():
    print(f"  {k:12s} {v:4d}  ({100 * v / n:.1f} pts)")
    for k2, v2 in sub[k].most_common():
        print(f"      {v2:4d}  {k2}")
