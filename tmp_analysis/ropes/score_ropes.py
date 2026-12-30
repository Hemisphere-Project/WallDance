"""Score a rope_finder run against the 08/10 presence truth (walldance#t-087, step 2).

The truth (application/tests/truth0810/<stem>.npz) gives, for every frame of a take, each dancer's
centroid and group box in portrait px, from background subtraction and hand-declared entries and exits.
It says where dancers are, not which is which after a contact: its ids may swap when two dancers touch.

The finder works on the raw (unrotated) frame; the camera lies on its side with the roof on the left,
so a raw point (x, y) is portrait (h_raw - 1 - y, x).

Per sampled frame:
  * count   -- loaded ropes found (a dancer at the end, the finder's `loaded`) vs dancers in the truth;
  * on      -- rope ends matched to dancers (truth_score.on: the dancer's group box grown by 0.35 H, or
               within 0.75 H of her centroid; one end per dancer, Hungarian); recall = dancers with an end
               on them, precision = ends on a dancer;
  * offset  -- the matched end's distance to the centroid, and its part along the rope (+ = past her);
  * identity -- each rope label (the finder's `label`, else its track id) followed through the truth:
               while every dancer is in her own group (state 0) and none is uncertain, the label on a
               truth dancer must not change. A change there is a rope id error, not a truth swap.

  score_ropes.py <run dir> [--truth <stem>] [--json out.json]
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

WD = Path(__file__).resolve().parents[2] / "application" / "tests"  # tmp_analysis/<dir>/ -> the repo
sys.path.insert(0, str(WD))
from truth_score import ROOF, Truth, assign, on  # noqa: E402


def stem_of(video: str) -> str:
    p = Path(video)
    return f"{p.parent.parent.name}__{p.stem}"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("run")
    ap.add_argument("--truth", help="truth stem or npz (default: from the run's video)")
    ap.add_argument("--label", default=None, help="column naming a rope (default: label if present, else rope; "
                    "'group' = the anchor group: one rope per group makes it the dancer's name)")
    ap.add_argument("--all-ropes", action="store_true", help="count spare ropes too (no loaded check)")
    ap.add_argument("--json")
    a = ap.parse_args()

    run = Path(a.run)
    summ = json.loads((run / "summary.json").read_text())
    w_raw, h_raw = summ["size"]
    stem = a.truth or stem_of(summ["video"])
    tp = Path(stem) if stem.endswith(".npz") else WD / "truth0810" / f"{stem}.npz"
    T = Truth.load(tp)
    H = T.h_take
    if T.size != (h_raw, w_raw):
        raise SystemExit(f"truth size {T.size} is not the raw {w_raw}x{h_raw} turned")

    rows = list(csv.DictReader(open(run / "ends.csv")))
    spare = 0
    if rows and "loaded" in rows[0] and not a.all_ropes:
        spare = sum(1 for r in rows if r["loaded"] == "0")
        rows = [r for r in rows if r["loaded"] == "1"]  # a spare rope (nobody at its end) is not a dancer
    col = a.label or ("label" if rows and "label" in rows[0] else "rope")
    by_frame: dict[int, list[dict]] = defaultdict(list)
    for r in rows:
        by_frame[int(r["frame"])].append(r)
    frames = sorted(set(summ.get("frames_list") or []) | set(by_frame)) if summ.get("frames_list") else None
    if frames is None:
        step = summ["params"]["step"]
        frames = list(range(summ["first"], summ["last"] + 1, step))

    n_eq = n_more = n_less = 0
    roof = ROOF.get(T.size)
    n_wall = n_wall_eq = 0  # samples with no dancer within 100 px of the roof line (truth_score's « on the roof »)
    tot_d = rec = tot_e = prec = 0
    offs, along = [], []
    count_pairs = defaultdict(int)
    label_on = {}  # truth dancer -> label at the previous clean sample
    id_checks = id_changes = 0
    changes = []
    n_any = n_all = n_two = n_two_all = n_dist_eq = 0  # every dancer covered; distinct points (copies merged)
    for f in frames:
        if f >= T.frames:
            break
        present = T.at(f)
        ends = by_frame.get(f, [])
        nt, nr = len(present), len(ends)
        count_pairs[(nt, nr)] += 1
        n_eq += nt == nr
        if roof is None or all(p[1] - roof > 100 for _, p, _, _, _ in present):
            n_wall += 1
            n_wall_eq += nt == nr
        n_more += nr > nt
        n_less += nr < nt
        pts = []
        for e in ends:
            x, y = float(e["end_x"]), float(e["end_y"])
            pts.append((h_raw - 1 - y, x, 1.0))
        dz = [((p[0], p[1]), b) for _, p, b, _, _ in present]
        m = assign(pts, dz, H)
        distinct = []
        for x, y, _ in pts:
            if all(math.hypot(x - u, y - v) > 1.0 for u, v in distinct):
                distinct.append((x, y))
        n_dist_eq += len(distinct) == nt
        if nt:
            n_any += 1
            n_all += len(m) == nt
        if nt == 2:
            n_two += 1
            n_two_all += len(m) == 2
        tot_d += nt
        rec += len(m)
        tot_e += nr
        prec += sum(1 for j, (x, y, _) in enumerate(pts) if any(on(x, y, p, b, H) for p, b in dz))
        for i, j in m.items():
            (px, py), _ = dz[i]
            ex, ey, _ = pts[j]
            offs.append(math.hypot(ex - px, ey - py))
            e = ends[j]
            th = math.radians(float(e["theta"]))
            # the rope direction in portrait: raw (cos, sin) -> portrait (-sin, cos)
            ux, uy = -math.sin(th), math.cos(th)
            along.append((ex - px) * ux + (ey - py) * uy)
        clean = all(p[2] == 0 for _, p, _, _, _ in present)
        if not clean:
            label_on = {}
            continue
        # identity: « Exactly N » copies are not identity claims -- match the other points only
        keep = [j for j, e in enumerate(ends) if e.get("copy") != "1"]
        m_id = {i: keep[j] for i, j in assign([pts[j] for j in keep], dz, H).items()} if keep else {}
        for i, j in m_id.items():
            d = present[i][0]
            lab = ends[j][col]
            if d in label_on:
                id_checks += 1
                if label_on[d] != lab:
                    id_changes += 1
                    changes.append((f, d, label_on[d], lab))
            label_on[d] = lab
        for d in list(label_on):
            if d not in {present[i][0] for i in m_id}:
                del label_on[d]

    n = len([f for f in frames if f < T.frames])
    res = {
        "run": str(run), "truth": T.stem, "samples": n, "H": round(H, 1),
        "count_equal": round(n_eq / n, 3), "count_more": round(n_more / n, 3), "count_less": round(n_less / n, 3),
        "count_equal_off_roof": round(n_wall_eq / max(n_wall, 1), 3), "samples_off_roof": n_wall,
        "count_pairs": {f"{k[0]}t{k[1]}r": v for k, v in sorted(count_pairs.items())},
        "recall": round(rec / max(tot_d, 1), 3), "precision": round(prec / max(tot_e, 1), 3),
        "all_on": round(n_all / max(n_any, 1), 3), "both_on_2": round(n_two_all / max(n_two, 1), 3) if n_two else None,
        "samples_2": n_two, "count_equal_distinct": round(n_dist_eq / n, 3),
        "offset_median": round(float(np.median(offs)), 1) if offs else None,
        "offset_p90": round(float(np.percentile(offs, 90)), 1) if offs else None,
        "along_median": round(float(np.median(along)), 1) if along else None,
        "along_p10": round(float(np.percentile(along, 10)), 1) if along else None,
        "spare_rows_left_out": spare,
        "id_checks": id_checks, "id_changes": id_changes, "label_column": col,
        "labels": len({r[col] for r in rows}),
        "first_changes": changes[:12], "change_frames": sorted({c[0] for c in changes}),
    }
    print(json.dumps(res, indent=1))
    if a.json:
        Path(a.json).write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
