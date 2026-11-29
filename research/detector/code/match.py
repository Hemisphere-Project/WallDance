#!/usr/bin/env python3
"""Thomas 29/11: does ONE YOLO-World config match or beat yolo11's best config in each sample situation?

Per situation (a façade take, a hangar scenario):
  World point   = (dancers found, wrong boxes per frame) of the one World config at its one confidence
  yolo11 best   = the most dancers found by ANY yolo11 config of the grid (model, input, enhancement, framing) at ANY
                  confidence, among those that make NO MORE wrong boxes than World does in that situation —
                  i.e. a perfect swipe plus a per-situation confidence, chosen with hindsight
  matched       = World found >= yolo11 best - TOL points
Façade: found = « on her » (truth_score), wrong = false boxes on no dancer inside the wall. Hangar: found = share of the
known dancers with a box, wrong = boxes beyond the known count (may include real crew: the hangar truth is a count).

  match.py --world TAGPREFIX_OR_TAG[@conf] ... [--yolo-facade p2_l,p2_x] [--yolo-hangar r3y_] [--tol 1]
  match.py --search p2_wx,p2_wl --hangar-prefix r3w_   (every World cell x conf: rank by situations matched)
"""
import argparse, json, re, sys
from pathlib import Path
import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import score as SC  # noqa: E402
import score_hangar as SH  # noqa: E402

D = Path("/data/WallDance/tmp_analysis/detector-research")
RUNS = D / "results/runs"
FCONFS = ("0.01", "0.02", "0.03", "0.04", "0.05", "0.06", "0.07", "0.08", "0.09", "0.10", "0.12", "0.15",
          "0.20", "0.25", "0.30", "0.35", "0.40", "0.50")
HCONFS = (0.02, 0.03, 0.05, 0.07, 0.10, 0.15, 0.20, 0.25, 0.35, 0.50)
_F, _H = {}, {}


CACHE = D / "results/cache_scores"


def facade(tag, stem):
    """score_take once per (run, take), cached on disk next to the results (keyed on the jsonl's mtime)"""
    k = (tag, stem)
    if k not in _F:
        p = RUNS / tag / f"{stem}.{tag}.jsonl"
        if not p.exists():
            _F[k] = None
            return None
        c = CACHE / tag / f"{stem}.json"
        if c.exists() and c.stat().st_mtime >= p.stat().st_mtime:
            _F[k] = json.loads(c.read_text())
        else:
            _F[k] = SC.score_take(p, stem, 1, tuple(float(x) for x in FCONFS))
            c.parent.mkdir(parents=True, exist_ok=True)
            c.write_text(json.dumps(_F[k]))
    return _F[k]


def hangar(tag, name):
    k = (tag, name)
    if k not in _H:
        _H[k] = SH.score(RUNS, tag, name, HCONFS)
    return _H[k]


def tags_with(prefixes):
    out = []
    for pre in prefixes:
        out += sorted(d.name for d in RUNS.glob(pre + "*") if d.is_dir())
    return out


def fpoint(tag, stem, c):
    r = facade(tag, stem)
    if not r or r["n_wall"] == 0:
        return None
    k = f"{float(c):.2f}"
    return (100 * r["on"][k], r["fp"][k]) if k in r["on"] and r["on"][k] is not None else None


def hpoint(tag, name, c):
    r = hangar(tag, name)
    if not r:
        return None
    k = f"{float(c):.2f}"
    return (100 * r["found"][k], r["excess"][k]) if k in r["found"] and r["found"][k] is not None else None


FP_TOL = 0.005   # wrong boxes per frame: one every 200 frames (10 s at 20 fps)


def yolo_best(points, wrong_max):
    ok = [(on, fp, lab) for on, fp, lab in points if fp <= wrong_max + 1e-9]
    return max(ok) if ok else (0.0, 0.0, "none")


def yolo_cleanest(points, found_min):
    """the fewest wrong boxes any yolo11 config makes while finding at least found_min"""
    ok = [(fp, -on, lab) for on, fp, lab in points if on >= found_min - 1e-9]
    if not ok:
        return (None, None, "none")
    fp, mon, lab = min(ok)
    return (-mon, fp, lab)


def judge(name, wp, pts, tol, fp_tol=FP_TOL):
    """World on or above yolo11's best trade-off, from both sides"""
    yb = yolo_best(pts, wp[1])                    # yolo11's most dancers at <= World's wrong boxes
    yc = yolo_cleanest(pts, wp[0] - tol)          # yolo11's fewest wrong boxes at >= World's dancers - tol
    dancers_ok = wp[0] >= yb[0] - tol
    wrong_ok = yc[1] is None or wp[1] <= yc[1] + fp_tol
    return {"situation": name, "world": [round(wp[0], 1), round(wp[1], 3)],
            "yolo_best": [round(yb[0], 1), round(yb[1], 3)], "yolo_cfg": yb[2], "delta": round(wp[0] - yb[0], 1),
            "yolo_cleanest": [None if yc[0] is None else round(yc[0], 1), None if yc[1] is None else round(yc[1], 3)],
            "yolo_clean_cfg": yc[2], "wrong_excess": None if yc[1] is None else round(wp[1] - yc[1], 3),
            "dancers_ok": dancers_ok, "wrong_ok": wrong_ok, "matched": dancers_ok and wrong_ok}


def evaluate(world, wconf, ytags_f, ytags_h, wtags_h=None, tol=1.0, stems=None, scen=None):
    stems = stems or [s for s in SC.ALL13]
    scen = scen or SH.HANGAR
    rows = []
    for s in stems:
        wp = fpoint(world, s, wconf)
        if wp is None:
            continue
        pts = [(*fpoint(t, s, c), f"{t}@{c}") for t in ytags_f for c in FCONFS if fpoint(t, s, c)]
        rows.append(judge("façade " + SC.short(s), wp, pts, tol))
    wh = wtags_h if wtags_h is not None else None
    if wh:
        for n in scen:
            wp = hpoint(wh, n, wconf)
            if wp is None:
                continue
            pts = [(*hpoint(t, n, c), f"{t}@{c}") for t in ytags_h for c in HCONFS if hpoint(t, n, c)]
            rows.append(judge("hangar " + n, wp, pts, tol, fp_tol=0.02))
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--world", nargs="*", default=[], help="TAG@conf[:HANGARTAG]")
    ap.add_argument("--yolo-facade", default="p2_l_,p2_x_")
    ap.add_argument("--yolo-hangar", default="r3y_,r3_yolo11l_,r3_yolox_")
    ap.add_argument("--search", default=None, help="façade tag prefixes of World cells to rank")
    ap.add_argument("--hangar-map", default=None, help="json {façade tag: hangar tag} for the search")
    ap.add_argument("--tol", type=float, default=1.0)
    ap.add_argument("--confs", default="0.01,0.02,0.03,0.05,0.07,0.10")
    ap.add_argument("--out", default=None)
    ap.add_argument("--merge", action="store_true", help="hangar: duplicates merged before counting (0.3 body height)")
    a = ap.parse_args()
    SH.MERGE = a.merge
    ytf = tags_with(a.yolo_facade.split(","))
    yth = tags_with(a.yolo_hangar.split(","))
    res = {}
    if a.search:
        hm = json.loads(Path(a.hangar_map).read_text()) if a.hangar_map else {}
        cands = tags_with(a.search.split(","))
        ranking = []
        for t in cands:
            for c in a.confs.split(","):
                rows = evaluate(t, c, ytf, yth, hm.get(t), a.tol)
                if not rows:
                    continue
                n = sum(r["matched"] for r in rows)
                worst = min(r["delta"] for r in rows)
                ranking.append((n, worst, t, c, len(rows)))
        ranking.sort(reverse=True)
        for n, worst, t, c, tot in ranking[:25]:
            print(f"{t:28s} @{c:5s} matched {n:2d}/{tot}  worst delta {worst:+6.1f}")
        res["ranking"] = ranking
    for spec in a.world:
        t, rest = spec.split("@")
        c, _, ht = rest.partition(":")
        rows = evaluate(t, c, ytf, yth, ht or None, a.tol)
        res[spec] = rows
        n = sum(r["matched"] for r in rows)
        print(f"\n== {spec}: matched {n}/{len(rows)} (tol {a.tol} point)")
        for r in rows:
            print(f"  {r['situation']:26s} World {r['world'][0]:5.1f} / {r['world'][1]:.3f} | yolo11 most found {r['yolo_best'][0]:5.1f} / "
                  f"{r['yolo_best'][1]:.3f} ({r['yolo_cfg']}) {r['delta']:+.1f} | yolo11 cleanest {r['yolo_cleanest'][1]} "
                  f"({r['yolo_clean_cfg']}) | {'OK' if r['matched'] else 'NO: ' + ('dancers ' if not r['dancers_ok'] else '') + ('wrong boxes' if not r['wrong_ok'] else '')}")
    if a.out:
        Path(a.out).write_text(json.dumps(res, indent=1, default=str))


if __name__ == "__main__":
    main()
