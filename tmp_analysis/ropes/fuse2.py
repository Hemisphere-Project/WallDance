#!/usr/bin/env python3
"""The rope as a co-detector, offline, v2 (walldance#t-087, step A; Thomas 14/12: used only where clearly
useful -- hard tracking, who is who, anti-merge -- never the primary detection).

Inputs: the 12/12 build's emitted stream on a take (a1212/<take>, replay1212.py) and the rope finder's ends
(v11/<take>, or a live_ropes.py run). At each rope sample:

  1. The app's points are grouped by dancer: points closer than --dup x H (H = the app's median box height)
     are one dancer (« Exactly N » copies, or two tracks on one body).
  2. The ropes' evidence: loaded rope ends (a dancer at the end), seen loaded on 3 of their last 4 samples,
     not coasting on another rope, foreground >= --fg; one end per dancer (--min-sep).
  3. Acts only when it is clearly useful: the app shows fewer dancers than its points (a doubled id) or than
     « Max dancers », every dancer the app shows sits on a rope end (within --pair x H: the ropes agree with
     it), and a rope end is left free that is ALIVE (its end moved --alive px within the last --alive-n
     samples: a rope left hanging still by a dancer who went is not one). Near the seen dancer (<= --near x H):
     two dancers side by side (anti-merge); farther: a dancer the app lost, only with foreground >= --far.
     The doubled id goes there: the id last seen on that rope, else the one farthest from its dancer's rope.
     The app's own points are never moved, only its doubled ids.
  4. Who is who (--ids): two ids that trade places between two ropes, both continuous (not hidden on another
     rope for --clean samples), are swapped back for the rest of the take.

  fuse2.py <take> [--ropes v11] [--app a1212] [--out fused2] [--ids] [--no-place]

Writes <out>/<take>/ends.csv + summary.json (score_ropes.py --label rope reads them), acts.json, and why.json
(per sample: why it acted or not, read by why_gap.py).

Bars (Thomas 14/12): --far 0.05 (was 0.1: a lost dancer's free rope end shows little foreground): mur2 6 both
covered 71.8 -> 77.2 %. --pair stays 0.5 H: 1 H gave mur2 6 81.0 % but +17 name changes over six takes (mur2 8
12 -> 21), and a name change (the visuals jumping dancer) shows more than a few points of coverage.
"""
from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict, deque
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent


def xy(r) -> np.ndarray:
    return np.array([float(r["end_x"]), float(r["end_y"])])


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("take")
    ap.add_argument("--ropes", default="v11")
    ap.add_argument("--ropes-take", help="the rope run's name when it differs (mur2_8 -> mur2_8s)")
    ap.add_argument("--app", default="a1212")
    ap.add_argument("--out", default="fused3")
    ap.add_argument("--dup", type=float, default=0.3)
    ap.add_argument("--fg", type=float, default=0.05)
    ap.add_argument("--stable", type=int, default=3)
    ap.add_argument("--min-sep", type=float, default=25.0)
    ap.add_argument("--pair", type=float, default=0.5)
    ap.add_argument("--near", type=float, default=1.0)
    ap.add_argument("--far", type=float, default=0.05)
    ap.add_argument("--alive", type=float, default=8.0)
    ap.add_argument("--alive-n", type=int, default=10)
    ap.add_argument("--ids", action="store_true")
    ap.add_argument("--clean", type=int, default=10)
    ap.add_argument("--no-place", action="store_true")
    a = ap.parse_args()

    rdir, adir = HERE / a.ropes / (a.ropes_take or a.take), HERE / a.app / a.take
    rs, asum = json.loads((rdir / "summary.json").read_text()), json.loads((adir / "summary.json").read_text())
    n_max = int(asum["n"])
    ropes, app = defaultdict(list), defaultdict(list)
    for r in csv.DictReader(open(rdir / "ends.csv")):
        ropes[int(r["frame"])].append(r)
    for r in csv.DictReader(open(adir / "ends.csv")):
        app[int(r["frame"])].append(r)
    rope_frames = rs.get("frames_list") or list(range(rs["first"], rs["last"] + 1, rs["params"]["step"]))
    app_frames = set(asum["frames_list"])
    frames = [f for f in rope_frames if f in app_frames]
    hs = [t["bbox"][3] for row in json.loads((adir / "timeline.json").read_text())
          for t in (row.get("emitted") or {}).get("tracks", []) if t.get("bbox")]
    H = float(np.median(hs)) if hs else 100.0

    hist: dict[str, deque] = defaultdict(lambda: deque(maxlen=4))
    trail: dict[str, deque] = defaultdict(lambda: deque(maxlen=a.alive_n))
    last_hidden: dict[str, int] = {}
    rope_of: dict[str, str] = {}   # output id -> the rope it was last on
    perm: dict[str, str] = {}      # app id -> output id (who is who)
    out_rows = []
    why: dict[int, dict] = {}  # sample -> why it acted or not (why_gap.py)
    acts = {"samples": 0, "short": 0, "acted": 0, "acted_near": 0, "acted_far": 0, "id_swaps_undone": 0,
            "refused_disagree": 0, "refused_dead": 0}
    for si, f in enumerate(frames):
        acts["samples"] += 1
        rr = ropes.get(f, [])
        seen = {r["rope"] for r in rr}
        for r in rr:
            hist[r["rope"]].append(r["loaded"] == "1" and r["hidden"] == "0")
            if r["hidden"] == "1":
                last_hidden[r["rope"]] = si
            else:
                trail[r["rope"]].append(xy(r))
        for k in list(hist):
            if k not in seen:
                hist[k].append(False)
        good = [r for r in rr if r["loaded"] == "1" and r["hidden"] == "0" and sum(hist[r["rope"]]) >= a.stable
                and float(r["fg"]) >= a.fg]
        ends: list[dict] = []
        for r in sorted(good, key=lambda r: -float(r["z"])):
            if all(np.linalg.norm(xy(r) - xy(q)) >= a.min_sep for q in ends):
                ends.append(r)

        pts = [dict(p, oid=perm.get(p["rope"], p["rope"])) for p in app.get(f, [])]
        # 1. dancers the app shows: clusters of its points
        clusters: list[list[dict]] = []
        for p in pts:
            for c in clusters:
                if np.linalg.norm(xy(p) - xy(c[0])) < a.dup * H:
                    c.append(p)
                    break
            else:
                clusters.append([p])
        # each cluster on a rope end (the ropes agree with the app)
        c_end: dict[int, dict] = {}
        used = set()
        for ci, c in sorted(enumerate(clusters), key=lambda t: -len(t[1])):
            cands = [(np.linalg.norm(xy(c[0]) - xy(e)), e) for e in ends if e["rope"] not in used]
            cands = [t for t in cands if t[0] <= a.pair * H]
            if cands:
                e = min(cands, key=lambda t: t[0])[1]
                c_end[ci] = e
                used.add(e["rope"])

        # 4. who is who: output ids trading ropes, both ropes continuous
        if a.ids:
            on = {}
            for ci, e in c_end.items():
                if len(clusters[ci]) == 1 and si - last_hidden.get(e["rope"], -10 ** 9) > a.clean:
                    on[clusters[ci][0]["oid"]] = e["rope"]
            for oa, ra in list(on.items()):
                for ob, rb in list(on.items()):
                    if oa < ob and rope_of.get(oa) == rb and rope_of.get(ob) == ra:
                        inv = {v: k for k, v in perm.items()}
                        aa, bb = inv.get(oa, oa), inv.get(ob, ob)
                        perm[aa], perm[bb] = ob, oa
                        for p in pts:
                            if p["rope"] == aa:
                                p["oid"] = ob
                            elif p["rope"] == bb:
                                p["oid"] = oa
                        on[oa], on[ob] = rb, ra
                        acts["id_swaps_undone"] += 1
            for oid, rid in on.items():
                rope_of[oid] = rid

        # 2-3. a doubled id onto a free, alive rope end
        moved: dict[int, dict] = {}  # index in pts -> rope end
        doubled = [p for c in clusters for p in c[1:]]
        why[f] = {'reason': 'no_doubled' if not doubled else ('app_shows_n' if len(clusters) >= max(n_max, 1) else ''),
                  'clusters': [[float(c[0]['end_x']), float(c[0]['end_y']), ci in c_end] for ci, c in enumerate(clusters)],
                  'ends': [[float(e['end_x']), float(e['end_y']), e['rope'] in used] for e in ends],
                  'raw_loaded': [[float(r['end_x']), float(r['end_y']), float(r['fg']), sum(hist[r['rope']])] for r in rr if r['loaded'] == '1' and r['hidden'] == '0']}
        if doubled and not a.no_place and len(clusters) < max(n_max, 1):
            acts["short"] += 1
            if len(c_end) < len(clusters):
                acts["refused_disagree"] += 1
                why[f]['reason'] = 'disagree'
            else:
                free = [e for e in ends if e["rope"] not in used]
                alive = []
                for e in free:
                    tr = trail[e["rope"]]
                    if len(tr) >= 3 and float(np.ptp(np.array(tr), axis=0).max()) >= a.alive:
                        alive.append(e)
                if free and not alive:
                    acts["refused_dead"] += 1
                why[f]['reason'] = 'no_free_end' if not free else ('dead' if not alive else 'far_low_fg')
                for e in alive:
                    d_seen = min(np.linalg.norm(xy(e) - xy(c[0])) for c in clusters)
                    if d_seen > a.near * H and float(e["fg"]) < a.far:
                        continue
                    left = [p for p in pts if p in doubled and pts.index(p) not in moved]
                    if not left:
                        break
                    mine = [p for p in left if rope_of.get(p["oid"]) == e["rope"]]
                    p = mine[0] if mine else left[0]
                    moved[pts.index(p)] = e
                    rope_of[p["oid"]] = e["rope"]
                    acts["acted_near" if d_seen <= a.near * H else "acted_far"] += 1
                if moved:
                    acts["acted"] += 1
                    why[f]['reason'] = 'acted'

        for i, p in enumerate(pts):
            if i in moved:
                e = moved[i]
                out_rows.append({"frame": f, "rope": p["oid"], "loaded": 1, "theta": e["theta"], "end_x": e["end_x"],
                                 "end_y": e["end_y"], "copy": 0, "from_rope": 1})
            else:
                out_rows.append({"frame": f, "rope": p["oid"], "loaded": 1, "theta": 0.0, "end_x": p["end_x"],
                                 "end_y": p["end_y"], "copy": p["copy"], "from_rope": 0})
    od = HERE / a.out / a.take
    od.mkdir(parents=True, exist_ok=True)
    with open(od / "ends.csv", "w", newline="") as fh:
        wr = csv.DictWriter(fh, fieldnames=["frame", "rope", "loaded", "theta", "end_x", "end_y", "copy", "from_rope"])
        wr.writeheader()
        wr.writerows(out_rows)
    s2 = dict(asum, frames_list=frames, first=frames[0], last=frames[-1], fused_from=[str(rdir), str(adir)])
    (od / "summary.json").write_text(json.dumps(s2, indent=1))
    acts["H_app"] = round(H, 1)
    (od / "acts.json").write_text(json.dumps(acts, indent=1))
    print(json.dumps(acts))
    (od / 'why.json').write_text(json.dumps(why))


if __name__ == "__main__":
    main()
