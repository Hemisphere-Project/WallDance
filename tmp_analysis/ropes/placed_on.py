#!/usr/bin/env python3
"""Share of the fusion's rope-placed points that land on a dancer, and on one no app point covered (useful),
against the 08/10 truth.  placed_on.py <fused dir> <take>..."""
import csv, json, sys
from collections import defaultdict
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "application" / "tests"))
from truth_score import Truth, on  # noqa: E402
d0 = HERE / sys.argv[1]
for take in sys.argv[2:]:
    s = json.loads((d0 / take / "summary.json").read_text())
    w_raw, h_raw = s["size"]
    stem = f"{Path(s['video']).parent.parent.name}__{Path(s['video']).stem}"
    T = Truth.load(HERE.parents[1] / "application" / "tests" / "truth0810" / f"{stem}.npz")
    byf = defaultdict(list)
    for r in csv.DictReader(open(d0 / take / "ends.csv")):
        byf[int(r["frame"])].append(r)
    n = n_on = n_use = 0
    for f, rr in byf.items():
        if f >= T.frames:
            continue
        dz = [((p[0], p[1]), b) for _, p, b, _, _ in T.at(f)]
        P = lambda r: (h_raw - 1 - float(r["end_y"]), float(r["end_x"]))
        own = [P(r) for r in rr if r["from_rope"] == "0"]
        cov = {i for i, (p, b) in enumerate(dz) if any(on(x, y, p, b, T.h_take) for x, y in own)}
        for r in rr:
            if r["from_rope"] != "1":
                continue
            x, y = P(r)
            hits = [i for i, (p, b) in enumerate(dz) if on(x, y, p, b, T.h_take)]
            n += 1; n_on += bool(hits); n_use += any(i not in cov for i in hits)
    print(f"{take:8s} placed {n:5d}  on a dancer {n_on / max(n, 1):.2f}  on one the app missed {n_use / max(n, 1):.2f}")
