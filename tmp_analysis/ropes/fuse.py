#!/usr/bin/env python3
"""The rope as a co-detector, offline (walldance#t-087, step A; Thomas 14/12: used only where clearly useful,
never the primary detection).

Inputs: the 12/12 build's emitted stream on a take (a1212/<take>, replay1212.py) and the rope finder's ends
(v11/<take>, or a live_ropes.py run). Output, at the rope samples, the stream TouchDesigner would get:

  * the app's own points are never moved;
  * anti-merge / a lost dancer: when the app shows fewer distinct dancers than « Max dancers » (« Exactly N »
    then sends the missing id as a copy on a seen dancer), a copied id goes to a rope end that no own point
    covers -- only a loaded rope (a dancer at its end), seen loaded on 3 of its last 4 samples, not coasting
    on another rope, its end at least --min-sep px from every own point;
  * which copied id takes which rope end: the id last placed on that rope, else the nearest to the id's last
    own position.

  fuse.py <take> [--ropes v11] [--app a1212] [--out fused] [--min-sep 25]

Writes <out>/<take>/ends.csv + summary.json (score_ropes.py --label rope reads them) and acts.json (how often it
acted).
"""
from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict, deque
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("take")
    ap.add_argument("--ropes", default="v11")
    ap.add_argument("--app", default="a1212")
    ap.add_argument("--out", default="fused")
    ap.add_argument("--min-sep", type=float, default=25.0, help="a rope end this far from every own point, px")
    ap.add_argument("--stable", type=int, default=3, help="loaded on this many of the rope's last 4 samples")
    ap.add_argument("--fg", type=float, default=0.1, help="a rope end with at least this foreground share")
    ap.add_argument("--near", type=float, default=1.0,
                    help="anti-merge: a rope end at most this many body heights from an own point")
    ap.add_argument("--no-place", action="store_true", help="never place a copied id on a rope (rule C alone)")
    ap.add_argument("--ids", action="store_true",
                    help="rule C: two ids that trade places between two continuous ropes are swapped back")
    ap.add_argument("--pair", type=float, default=0.5, help="rule C: an own point on a rope end within this x H")
    ap.add_argument("--clean", type=int, default=10, help="rule C: a rope not hidden (merged) for this many samples")
    ap.add_argument("--far", type=float, default=0.0,
                    help="a lost dancer: also rope ends farther than --near, with foreground >= this (0 = never)")
    a = ap.parse_args()

    rdir, adir = HERE / a.ropes / a.take, HERE / a.app / a.take
    rs, asum = json.loads((rdir / "summary.json").read_text()), json.loads((adir / "summary.json").read_text())
    n_max = int(asum["n"])
    ropes = defaultdict(list)
    for r in csv.DictReader(open(rdir / "ends.csv")):
        ropes[int(r["frame"])].append(r)
    app = defaultdict(list)
    for r in csv.DictReader(open(adir / "ends.csv")):
        app[int(r["frame"])].append(r)
    rope_frames = rs.get("frames_list") or list(range(rs["first"], rs["last"] + 1, rs["params"]["step"]))
    app_frames = set(asum["frames_list"])
    frames = [f for f in rope_frames if f in app_frames]
    # the app's body height: the median height of its own emitted boxes (portrait px)
    hs = [t["bbox"][3] for row in json.loads((adir / "timeline.json").read_text())
          for t in (row.get("emitted") or {}).get("tracks", []) if t.get("bbox")]
    H_app = float(np.median(hs)) if hs else 100.0

    hist: dict[str, deque] = defaultdict(lambda: deque(maxlen=4))  # rope -> loaded flags of its last samples
    last_own: dict[str, tuple] = {}  # app id -> its last own position
    id_on_rope: dict[str, str] = {}  # rope -> the copied id last placed on it
    perm: dict[str, str] = {}       # app id -> output id (rule C)
    rope_of: dict[str, str] = {}    # output id -> the rope it was last seen on (rule C)
    last_hidden: dict[str, int] = {}  # rope -> the last sample it was hidden on another rope
    out_rows = []
    acts = {"samples": 0, "short": 0, "acted": 0, "ids_moved": 0}
    for f in frames:
        acts["samples"] += 1
        rr = ropes.get(f, [])
        seen = {r["rope"] for r in rr}
        for r in rr:
            hist[r["rope"]].append(r["loaded"] == "1" and r["hidden"] == "0")
        for k in list(hist):
            if k not in seen:
                hist[k].append(False)
        good = [r for r in rr if r["loaded"] == "1" and r["hidden"] == "0" and sum(hist[r["rope"]]) >= a.stable]
        pts = app.get(f, [])
        own = [p for p in pts if p["copy"] == "0"]
        copies = [p for p in pts if p["copy"] == "1"]
        for p in own:
            last_own[p["rope"]] = (float(p["end_x"]), float(p["end_y"]))
        # rule C -- who is who: the output id of an app id goes through `perm`; an own point sitting on a
        # stable rope end pairs that output id with the rope; two output ids that trade ropes while both ropes
        # stayed continuous (never hidden on another rope in the last --clean samples) are swapped back
        for r in rr:
            if r["hidden"] == "1":
                last_hidden[r["rope"]] = acts["samples"]
        if a.ids and len(own) >= 2:
            ends_ok = [r for r in good if acts["samples"] - last_hidden.get(r["rope"], -10 ** 9) > a.clean]
            pairs = {}
            used = set()
            cand = []
            for p in own:
                px, py = float(p["end_x"]), float(p["end_y"])
                for r in ends_ok:
                    dd = np.hypot(px - float(r["end_x"]), py - float(r["end_y"]))
                    if dd <= a.pair * H_app:
                        cand.append((dd, perm.get(p["rope"], p["rope"]), r["rope"]))
            for dd, oid, rid in sorted(cand):
                if oid in pairs or rid in used:
                    continue
                pairs[oid] = rid
                used.add(rid)
            for oa, ra in list(pairs.items()):
                for ob, rb in list(pairs.items()):
                    if oa < ob and rope_of.get(oa) == rb and rope_of.get(ob) == ra:
                        inv = {v: k for k, v in perm.items()}
                        aa, bb = inv.get(oa, oa), inv.get(ob, ob)
                        perm[aa], perm[bb] = ob, oa
                        pairs[oa], pairs[ob] = rope_of[oa], rope_of[ob]  # back on their own ropes
                        acts["id_swaps_undone"] = acts.get("id_swaps_undone", 0) + 1
            for oid, rid in pairs.items():
                rope_of[oid] = rid
        placed = {}
        if own and copies and len(own) < n_max and not a.no_place:
            acts["short"] += 1
            ox = np.array([[float(p["end_x"]), float(p["end_y"])] for p in own])
            def gate(r):
                dmin = np.hypot(ox[:, 0] - float(r["end_x"]), ox[:, 1] - float(r["end_y"])).min()
                fg = float(r["fg"])
                if dmin < a.min_sep or fg < a.fg:
                    return False
                if dmin <= a.near * H_app:
                    return True               # anti-merge: a second dancer right beside the seen one
                return a.far > 0 and fg >= a.far  # a dancer the app lost, far from the seen one
            free = [r for r in good if gate(r)]
            # free rope ends must also be apart from each other (one dancer, two ropes seen: keep one)
            kept = []
            for r in sorted(free, key=lambda r: -float(r["z"])):
                if all(np.hypot(float(r["end_x"]) - float(q["end_x"]), float(r["end_y"]) - float(q["end_y"])) >= a.min_sep
                       for q in kept):
                    kept.append(r)
            todo = [p["rope"] for p in copies]
            for r in list(kept):  # the id last placed on this rope keeps it
                sid = id_on_rope.get(r["rope"])
                if sid in todo:
                    placed[sid] = r
                    todo.remove(sid)
                    kept.remove(r)
            for sid in list(todo):
                if not kept:
                    break
                lo = last_own.get(sid)
                r = (min(kept, key=lambda r: np.hypot(float(r["end_x"]) - lo[0], float(r["end_y"]) - lo[1]))
                     if lo else kept[0])
                placed[sid] = r
                todo.remove(sid)
                kept.remove(r)
            if placed:
                acts["acted"] += 1
                acts["ids_moved"] += len(placed)
                for sid, r in placed.items():
                    id_on_rope[r["rope"]] = sid
        for p in pts:
            app_id = p["rope"]
            if a.ids:
                p = dict(p, rope=perm.get(app_id, app_id))
            if app_id in placed:
                r = placed[app_id]
                dmin = (float(np.hypot(ox[:, 0] - float(r["end_x"]), ox[:, 1] - float(r["end_y"])).min())
                        if len(own) else -1.0)
                out_rows.append({"frame": f, "rope": p["rope"], "loaded": 1, "theta": r["theta"],
                                 "end_x": r["end_x"], "end_y": r["end_y"], "copy": 0, "from_rope": 1,
                                 "fg": r["fg"], "z": r["z"], "cover": r["cover"], "ext": r.get("ext", 0),
                                 "end_r": r["end_r"], "d_own": round(dmin, 1), "n_good": len(good),
                                 "rope_id": r["rope"], "group": r["group"]})
            else:
                out_rows.append({"frame": f, "rope": p["rope"], "loaded": 1, "theta": 0.0,
                                 "end_x": p["end_x"], "end_y": p["end_y"], "copy": p["copy"], "from_rope": 0})
    od = HERE / a.out / a.take
    od.mkdir(parents=True, exist_ok=True)
    with open(od / "ends.csv", "w", newline="") as fh:
        wr = csv.DictWriter(fh, fieldnames=["frame", "rope", "loaded", "theta", "end_x", "end_y", "copy", "from_rope",
                                            "fg", "z", "cover", "ext", "end_r", "d_own", "n_good", "rope_id", "group"])
        wr.writeheader()
        wr.writerows(out_rows)
    s2 = dict(asum, frames_list=frames, first=frames[0], last=frames[-1], fused_from=[str(rdir), str(adir)])
    (od / "summary.json").write_text(json.dumps(s2, indent=1))
    acts["H_app"] = round(H_app, 1)
    (od / "acts.json").write_text(json.dumps(acts, indent=1))
    print(json.dumps(acts))


if __name__ == "__main__":
    main()
