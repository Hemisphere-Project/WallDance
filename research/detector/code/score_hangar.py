#!/usr/bin/env python3
"""R3 hangar scorer, detector level (walldance#t-064): the scenarios' known dancer count N per frame against the boxes
a detector gives at a confidence, from wdr.py's replay rows. No positional truth exists for these takes, so:
  found  = mean over frames of min(n_det, N) / N        (the detector-level twin of 1 - drop rate)
  excess = mean over frames of max(n_det - N, 0)        (boxes beyond the known count: ghosts, doubles)
  zero   = share of frames with N >= 1 and no box
over the scenario's window after its warmup. A detect-only model scores like a pose model (no tracker involved).

  score_hangar.py <runs dir> <tag> [--confs 0.15,0.25,0.5] [--json out]
"""
import argparse, json, os
from pathlib import Path
import numpy as np

D = Path("/data/WallDance/tmp_analysis/detector-research")
APP = Path(os.environ.get("WD_APP", D / "code/app-64d4dc7/application"))
SC = APP / "tests/scenarios"
HANGAR = ["hangar-floor", "hangar-aerial", "texture-duo", "texture-wallhang", "texture-aerial", "white-duo",
          "white-walkers", "blur-runner", "bdx1005-s5-ghost", "bdx1005-s8-shadows"]
CONFS = (0.05, 0.10, 0.15, 0.20, 0.25, 0.35, 0.50)


def n_of(sc, k):
    """N at window frame k (0-based inside the scenario window)."""
    e = sc["expected_count"]
    if isinstance(e, int):
        return e
    default = next((r["default"] for r in e if "default" in r), None)
    for r in e:
        if "from" in r and r["from"] <= k <= r["to"]:
            return r["n"]
    return default


def stem_of(name):
    sc = json.loads((SC / f"{name}.json").read_text())
    take = Path(sc["recording_fingerprint"]["file"]).stem
    return sc, f"{sc['project']}__{take}"


MERGE = False      # set by match.py / --merge: duplicates merged (a box whose centre is within 0.3 body height of a
                   # stronger kept box is dropped: the box-only half of the app's merge rule, the same for every model)


def merged(boxes, c, H):
    keep = []
    for b in sorted((b for b in boxes if b[4] >= c), key=lambda b: -b[4]):
        cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
        if all(np.hypot(cx - k[0], cy - k[1]) > 0.3 * H for k in keep):
            keep.append((cx, cy))
    return len(keep)


def score(runs, tag, name, confs=CONFS):
    sc, stem = stem_of(name)
    H = float(sc["config"].get("person_height_px", 150))
    p = Path(runs) / tag / f"{name}.{tag}.jsonl"
    if not p.exists():
        return None
    start, warm = int(sc["start"]), int(sc.get("warmup", 0))
    rows = [json.loads(l) for l in open(p) if l.strip()]
    out = {"frames": 0}
    for c in confs:
        f_, e_, z_, n = [], [], [], 0
        for r in rows:
            k = int(r["frame"]) - start
            if k < warm or k >= int(sc["frames"]):
                continue
            N = n_of(sc, k)
            nd = merged(r["low"], c, H) if MERGE else sum(1 for b in r["low"] if b[4] >= c)
            if N:
                f_.append(min(nd, N) / N); z_.append(nd == 0)
            e_.append(max(nd - N, 0))
            n += 1
        key = f"{c:.2f}"
        out.setdefault("found", {})[key] = float(np.mean(f_)) if f_ else None
        out.setdefault("excess", {})[key] = float(np.mean(e_)) if e_ else None
        out.setdefault("zero", {})[key] = float(np.mean(z_)) if z_ else None
        out["frames"] = n
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("runs"); ap.add_argument("tag")
    ap.add_argument("--scenarios", nargs="*", default=HANGAR)
    ap.add_argument("--show", default="0.15,0.25,0.50")
    ap.add_argument("--json")
    a = ap.parse_args()
    S = {}
    for n in a.scenarios:
        r = score(a.runs, a.tag, n)
        if r:
            S[n] = r
    if S:
        ks = next(iter(S.values()))["found"].keys()
        S["_mean"] = {"frames": sum(v["frames"] for v in S.values()),
                      "found": {k: float(np.mean([v["found"][k] for v in S.values() if v["found"][k] is not None])) for k in ks},
                      "excess": {k: float(np.mean([v["excess"][k] for v in S.values()])) for k in ks},
                      "worst_found": {k: float(min(v["found"][k] for v in S.values() if v["found"][k] is not None)) for k in ks}}
    for n, v in S.items():
        print(f"{n:22s}", "  ".join(f"@{c}: found {100 * v['found'][c]:5.1f} excess {v['excess'][c]:.3f}" for c in a.show.split(",")))
    if a.json:
        Path(a.json).write_text(json.dumps(S, indent=1))


if __name__ == "__main__":
    main()
