#!/usr/bin/env python3
"""Thomas 29/11, second view: one fixed config against one fixed config, over all 21 situations (11 façade takes with
dancers, 10 hangar scenarios). A config = model + input + enhancement + confidence, ROI as drawn (it exists on both the
façade grid and the hangar grid). For each World config and each yolo11 config: the situations where World matches or
beats it (dancers within TOL points, wrong boxes no more than FP_TOL above), plus each config's per-situation match
against yolo11's best per situation (the oracle of match.py).

  single.py [--merge] [--tol 1] [--out results/single.json]
"""
import argparse, json, sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).parent))
import match as MT  # noqa: E402
import score as SC  # noqa: E402
import score_hangar as SH  # noqa: E402

YOLO = {  # name: (façade tag, hangar tag)
    "yolo11l 1920x1056 enh off (the build)": ("p2_l_1920x1056_off_on", "r3_yolo11l_build"),
    "yolo11l 1920x1056 enh def full frame": ("p2_l_1920x1056_def_off", "r3_yolo11l_facade"),
    "yolo11l 1280 enh off": ("p2_l_1280_off_on", "r3y_l_1280_off"),
    "yolo11l 1280 enh def": ("p2_l_1280_def_on", "r3y_l_1280_def"),
}
WORLD = {
    "World x 640 enh off": ("p2_wx_640_off_on", "r3w_x_640_off"),
    "World x 640 enh def": ("p2_wx_640_def_on", "r3w_x_640_def"),
    "World x 1280 enh off": ("p2_wx_1280_off_on", "r3w_x_1280_off"),
    "World x 1280 enh def": ("p2_wx_1280_def_on", "r3w_x_1280_def"),
    "World x 1760x960 enh def": ("p2_wx_1760x960_def_on", "r3w_x_1760x960_def"),
    "World l 640 enh off": ("p2_wl_640_off_on", "r3w_l_640_off"),
    "World l 1280 enh off": ("p2_wl_1280_off_on", "r3w_l_1280_off"),
    "World l 1280 enh def": ("p2_wl_1280_def_on", "r3w_l_1280_def"),
    "World l 1760x960 enh def": ("p2_wl_1760x960_def_on", "r3w_l_1760x960_def"),
}
for p in ("dancer", "acrobat", "climber", "human", "rope", "wall", "ens5", "ensaer"):
    WORLD[f"World x 1280 enh def, prompt {p}"] = (f"p2_wxp_{p}_1280_def_on", f"r3w_xp_{p}_1280_def")
CONFS = ("0.02", "0.03", "0.05", "0.07", "0.10", "0.15", "0.20", "0.25", "0.35")


def points(ft, ht, c):
    out = {}
    for s in SC.ALL13:
        p = MT.fpoint(ft, s, c)
        if p is not None:
            out["façade " + SC.short(s)] = p
    for n in SH.HANGAR:
        p = MT.hpoint(ht, n, c)
        if p is not None:
            out["hangar " + n] = p
    return out


def beats(w, y, tol, fp_tol_f=MT.FP_TOL, fp_tol_h=0.02):
    """per situation: World dancers >= yolo - tol and World wrong boxes <= yolo + fp_tol"""
    res = {}
    for k in y:
        if k in w:
            ft = fp_tol_h if k.startswith("hangar") else fp_tol_f
            res[k] = w[k][0] >= y[k][0] - tol and w[k][1] <= y[k][1] + ft
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--merge", action="store_true"); ap.add_argument("--tol", type=float, default=1.0)
    ap.add_argument("--out", default=str(MT.D / "results/single.json"))
    a = ap.parse_args()
    SH.MERGE = a.merge
    ytf = MT.tags_with(["p2_l_", "p2_x_"]); yth = MT.tags_with(["r3y_", "r3_yolo11l_", "r3_yolox_"])
    P = {}
    for name, (ft, ht) in {**YOLO, **WORLD}.items():
        for c in CONFS:
            pts = points(ft, ht, c)
            if len(pts) >= 21:
                P[(name, c)] = pts
    yk = [k for k in P if k[0] in YOLO]
    wk = [k for k in P if k[0] in WORLD]
    out = {"yolo_configs": len(yk), "world_configs": len(wk), "world": []}
    for w in wk:
        # against every single yolo11 config: situations matched; keep the yolo11 config World beats the least
        vs = []
        for y in yk:
            b = beats(P[w], P[y], a.tol)
            vs.append((sum(b.values()), len(b), y, [k for k, v in b.items() if not v]))
        worst = min(vs)
        # against the per-situation oracle
        orc = 0
        for k, (on, fp) in P[w].items():
            if k.startswith("façade"):
                s = next(x for x in SC.ALL13 if "façade " + SC.short(x) == k)
                pts = [(*MT.fpoint(t, s, c), f"{t}@{c}") for t in ytf for c in MT.FCONFS if MT.fpoint(t, s, c)]
                r = MT.judge(k, (on, fp), pts, a.tol)
            else:
                n = k[len("hangar "):]
                pts = [(*MT.hpoint(t, n, c), f"{t}@{c}") for t in yth for c in MT.HCONFS if MT.hpoint(t, n, c)]
                r = MT.judge(k, (on, fp), pts, a.tol, fp_tol=0.02)
            orc += r["matched"]
        fac = [v for k, v in P[w].items() if k.startswith("façade")]
        han = [v for k, v in P[w].items() if k.startswith("hangar")]
        out["world"].append({"config": w[0], "conf": w[1], "vs_worst_single_yolo": [worst[0], worst[1], worst[2][0], worst[2][1], worst[3]],
                             "vs_all_single_yolo_min": worst[0], "oracle_matched": orc,
                             "facade_mean": [round(float(np.mean([x[0] for x in fac])), 1), round(float(np.mean([x[1] for x in fac])), 3)],
                             "hangar_mean": [round(float(np.mean([x[0] for x in han])), 1), round(float(np.mean([x[1] for x in han])), 3)]})
    out["world"].sort(key=lambda r: (r["vs_all_single_yolo_min"], r["oracle_matched"]), reverse=True)
    yb = {}
    for y in yk:
        fac = [v for k, v in P[y].items() if k.startswith("façade")]; han = [v for k, v in P[y].items() if k.startswith("hangar")]
        yb[f"{y[0]} @{y[1]}"] = {"facade_mean": [round(float(np.mean([x[0] for x in fac])), 1), round(float(np.mean([x[1] for x in fac])), 3)],
                                 "hangar_mean": [round(float(np.mean([x[0] for x in han])), 1), round(float(np.mean([x[1] for x in han])), 3)]}
    out["yolo"] = yb
    Path(a.out).write_text(json.dumps(out, indent=1, default=str))
    print(f"{len(wk)} World configs x {len(yk)} yolo11 configs, 21 situations ({'duplicates merged' if a.merge else 'strict'} hangar count)")
    for r in out["world"][:15]:
        v = r["vs_worst_single_yolo"]
        print(f"  {r['config']:42s} @{r['conf']}: vs EVERY single yolo11 config >= {v[0]}/{v[1]} (hardest: {v[2]} @{v[3]}; "
              f"misses {', '.join(x[:16] for x in v[4][:4])}) | vs yolo11's per-situation best {r['oracle_matched']}/21 | "
              f"façade {r['facade_mean'][0]}/{r['facade_mean'][1]} hangar {r['hangar_mean'][0]}/{r['hangar_mean'][1]}")


if __name__ == "__main__":
    main()
