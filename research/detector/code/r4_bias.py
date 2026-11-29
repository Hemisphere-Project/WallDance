#!/usr/bin/env python3
"""R4: signed centroid error (emitted point - truth centroid) / H on own-group frames, per pipeline; and the emitted /
reported tracks around a frame window. r4_bias.py <runs dir> <tag>... [--window stem f0 f1]"""
import argparse, sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).parent))
import score as SC  # noqa: E402
TS = SC.TS
ap = argparse.ArgumentParser(); ap.add_argument("runs"); ap.add_argument("tags", nargs="+")
ap.add_argument("--window", nargs=3, default=None)
a = ap.parse_args()
for tag in a.tags:
    if a.window:
        s, f0, f1 = a.window[0], int(a.window[1]), int(a.window[2])
        for r in TS.read_jsonl(Path(a.runs) / tag / f"{s}.{tag}.jsonl"):
            if f0 <= r["frame"] <= f1 and r["frame"] % 60 == 0:
                rep = [(t["id"], [round(v) for v in t["centroid"]], t.get("fss"), t.get("tsu"), t.get("src")) for t in r.get("tracks", [])]
                em = [(t["id"], [round(v) for v in t["centroid"]], t.get("state")) for t in (r.get("emitted") or {}).get("tracks", [])]
                print(tag, r["frame"], "reported", rep, "emitted", em)
        continue
    dx, dy, bw, bh = [], [], [], []
    for s in SC.LONG4:
        T = SC.truth(s); H = T.h_take; roof = TS.ROOF[T.size] + 100
        for r in TS.read_jsonl(Path(a.runs) / tag / f"{s}.{tag}.jsonl"):
            em = (r.get("emitted") or {}).get("tracks", [])
            pts = [(t["centroid"][0], t["centroid"][1], 1.0) for t in em]
            pres = T.at(int(r["frame"]))
            m = TS.assign(pts, [((p[0], p[1]), b) for _, p, b, _, _ in pres], H)
            for i, (d, p, b, _, _) in enumerate(pres):
                if i in m and p[2] == 0 and p[1] >= roof:
                    x, y, _ = pts[m[i]]; dx.append((x - p[0]) / H); dy.append((y - p[1]) / H)
                    bw.append(em[m[i]]["bbox"][2] / H); bh.append(em[m[i]]["bbox"][3] / H)
    dx, dy = np.array(dx), np.array(dy)
    print(f"{tag:16s} n {len(dx)}  dx med {np.median(dx):+.3f}  dy med {np.median(dy):+.3f} (+ = below)  "
          f"|d| med {np.median(np.hypot(dx, dy)):.3f}  after removing the median offset {np.median(np.hypot(dx - np.median(dx), dy - np.median(dy))):.3f}  "
          f"box w/H {np.median(bw):.2f} h/H {np.median(bh):.2f}")
