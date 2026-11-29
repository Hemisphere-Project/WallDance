#!/usr/bin/env python3
"""Score replay JSONL against the 08/10 truth with the app's tests/truth_score.py (frozen 64d4dc7), at many
confidences from ONE matching pass.

truth_score.score_replay matches boxes to dancers by centre and score (Hungarian, all boxes >= 0.02) independently of
the shipped confidence, then reads « detector on her » as matched-box conf >= conf. So one pass at conf 0.02 gives:
  on(c)  = share of on-wall dancer-frames (state < 2, off the roof) whose matched box has conf >= c
  fp(c)  = boxes >= c, unmatched, inside the wall polygon and on no dancer, per replayed frame
which equal take_summary's det.wall and fp_boxes_per_frame at conf c (checked by --check-summary).

  score.py <dir> <tag> [--stems ...] [--every k] [--confs 0.1,0.15,...] [--json out.json]
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

import numpy as np

D = Path("/data/WallDance/tmp_analysis/detector-research")
APP = Path(os.environ.get("WD_APP", D / "code/app-64d4dc7/application"))
sys.path.insert(0, str(APP / "tests"))
import truth_score as TS  # noqa: E402

LONG4 = ["jeudi0809_mur__slot_5_20261008_210402", "jeudi0809_mur2__slot_6_20261008_215704",
         "jeudi0809_mur2__slot_7_20261008_220951", "jeudi0809_mur2__slot_8_20261008_221927"]
R1_2 = ["jeudi0809_mur__slot_5_20261008_210402", "jeudi0809_mur2__slot_7_20261008_220951"]
ALL13 = TS.ORDER
CONFS = (0.005, 0.01, 0.02, 0.03, 0.04, 0.05, 0.06, 0.07, 0.08, 0.09, 0.10, 0.12, 0.15, 0.20, 0.25, 0.30, 0.35, 0.40, 0.50)
FP_TARGETS = (0.02, 0.05)
_TRUTH = {}


def truth(stem):
    if stem not in _TRUTH:
        _TRUTH[stem] = TS.Truth.load(TS.TRUTH_DIR / f"{stem}.npz")
    return _TRUTH[stem]


def score_take(jsonl, stem, every=1, confs=CONFS, frames=None):
    T = truth(stem)
    rows = [r for r in TS.read_jsonl(jsonl) if int(r["frame"]) % every == 0
            and (frames is None or int(r["frame"]) in frames)]
    Z = TS.score_replay(T, rows, 0.02)
    roof = Z["y"] < TS.ROOF[T.size] + 100
    base = (Z["state"] < 2) & ~roof
    lc = Z["low_conf"][base]
    nfr = max(1, len(Z["f_frame"]))
    fpc = Z["fp"][:, 4] if len(Z["fp"]) else np.zeros(0)
    out = {"frames": int(len(Z["f_frame"])), "n_wall": int(base.sum()),
           "on": {f"{c:.2f}": float((lc >= c).mean()) if len(lc) else None for c in confs},
           "hits": {f"{c:.2f}": int((lc >= c).sum()) for c in confs},
           "fp": {f"{c:.2f}": float((fpc >= c).sum() / nfr) for c in confs},
           "fpn": {f"{c:.2f}": int((fpc >= c).sum()) for c in confs}}
    return out


def score_tag(d, tag, stems, every=1, confs=CONFS):
    S = {}
    for s in stems:
        p = Path(d) / f"{s}.{tag}.jsonl"
        if p.exists():
            r = score_take(p, s, every, confs)
            if r["n_wall"] > 0:          # a take with no on-wall dancer-frame has no « on her » (mur2 1 on 08/10)
                S[s] = r
    if not S:
        return S
    pool = {"frames": sum(v["frames"] for v in S.values()), "n_wall": sum(v["n_wall"] for v in S.values())}
    pool["on"] = {k: sum(v["hits"][k] for v in S.values()) / max(1, pool["n_wall"]) for k in S[next(iter(S))]["on"]}
    pool["fp"] = {k: sum(v["fpn"][k] for v in S.values()) / max(1, pool["frames"]) for k in S[next(iter(S))]["fp"]}
    pool["worst_on"] = {k: min(v["on"][k] for v in S.values() if v["on"][k] is not None) for k in pool["on"]}
    # calibration-free comparison: the best on-her whose false boxes per frame stay <= target (pooled)
    pool["at_fp"] = {}
    for t in FP_TARGETS:
        ok = [(pool["on"][k], k) for k in pool["on"] if pool["fp"][k] <= t]
        if ok:
            v, k = max(ok)
            pool["at_fp"][f"{t:.2f}"] = {"on": v, "conf": k, "fp": pool["fp"][k], "worst": pool["worst_on"][k]}
    S["_pooled"] = pool
    return S


def short(stem):
    return TS.short(stem) if hasattr(TS, "short") else stem


def table(S, confs=("0.15",)):
    lines = []
    for s, v in S.items():
        cells = "  ".join(f"on@{c} {100 * v['on'][c]:5.1f} fp {v['fp'][c]:.3f}" for c in confs)
        extra = "".join(f"  @fp<={t}: {100 * a['on']:5.1f} (c {a['conf']})" for t, a in v.get("at_fp", {}).items())
        lines.append(f"{(s if s == '_pooled' else short(s)):28s} fr {v['frames']:5d} wall {v['n_wall']:6d}  {cells}{extra}")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dir"); ap.add_argument("tag")
    ap.add_argument("--stems", nargs="*", default=None)
    ap.add_argument("--set", default="long4", choices=["long4", "r1", "all13"])
    ap.add_argument("--every", type=int, default=1)
    ap.add_argument("--show", default="0.15")
    ap.add_argument("--json", default=None)
    a = ap.parse_args()
    stems = a.stems or {"long4": LONG4, "r1": R1_2, "all13": ALL13}[a.set]
    S = score_tag(a.dir, a.tag, stems, a.every)
    print(table(S, a.show.split(",")))
    if a.json:
        Path(a.json).write_text(json.dumps(S, indent=1))


if __name__ == "__main__":
    main()
