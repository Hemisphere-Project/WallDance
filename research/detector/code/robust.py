#!/usr/bin/env python3
"""The robustness figures of the detector research note (walldance#t-064, R2), from the coarse-grid runs.

A cell = (input, enhancement, framing, confidence). Grid runs are tagged p2_<model>_<input>_<enh>_<roi>; the confidence
is read off each run by the scorer (CONFS below). Per take:
  good cell   on her within 3 points of that take's best cell, with <= 0.05 false boxes per frame (the plan's rule)
  ceiling     the best cell (<= 0.05 false boxes): the most a perfect swipe could get
Per lead:
  one setting for all   the cell with the best worst take on the four long takes (ties: best pooled), every take at
                        <= 0.05 false boxes; then scored, without retuning, on whatever other takes are given
  regret      ceiling - one setting, per take (mean, worst)
  plateau     share of good cells per take (mean), and the worst cell of the grid (pooled on her)
  knob by knob   from the one setting, one knob changed at a time: points lost
Plus the bar's two roads, against YOLO (yolo11l-pose @ 1920x1056 = the build's setting; YOLO's ceiling over its cells).

  robust.py --lead NAME=TAGPREFIX [--lead ...] --yolo-build TAG [--stems long4|all13] [--out results/robust]
"""
import argparse, json, re, sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import score as SC  # noqa: E402

D = Path("/data/WallDance/tmp_analysis/detector-research")
RUNS = D / "results/runs"
CONFS = ("0.01", "0.02", "0.03", "0.05", "0.10", "0.15", "0.25", "0.35", "0.50")
GOOD_PTS, FP_MAX = 3.0, 0.05
_CACHE = {}


def take_scores(tag, stem):
    key = (tag, stem)
    if key not in _CACHE:
        p = RUNS / tag / f"{stem}.{tag}.jsonl"
        _CACHE[key] = SC.score_take(p, stem, 1) if p.exists() else None
    return _CACHE[key]


def cells_of(prefix):
    """grid tags of a lead: p2_<m>_<input>_<enh>_<roi> -> {(input, enh, roi): tag}"""
    out = {}
    for d in RUNS.glob(prefix + "_*"):
        m = re.fullmatch(re.escape(prefix) + r"_(\w+?)_(off|def|cfg|on|strong)_(on|off)", d.name)
        if m and m.group(1) not in ("640",):
            out[(m.group(1), m.group(2), m.group(3))] = d.name
    return out


def table(prefix, stems):
    """{(input, enh, roi, conf): {stem: (on, fp)}} for every grid cell present on every stem"""
    T = {}
    for (inp, enh, roi), tag in sorted(cells_of(prefix).items()):
        per = {s: take_scores(tag, s) for s in stems}
        if any(v is None for v in per.values()):
            continue
        per = {s: v for s, v in per.items() if v["n_wall"] > 0}   # a take with no on-wall dancer-frame has no « on her »
        for c in CONFS:
            T[(inp, enh, roi, c)] = {s: (100 * per[s]["on"][c], per[s]["fp"][c], per[s]["n_wall"], per[s]["frames"])
                                     for s in per}
    return T


def pooled(cell_vals):
    n = sum(v[2] for v in cell_vals.values())
    fr = sum(v[3] for v in cell_vals.values())
    on = sum(v[0] * v[2] for v in cell_vals.values()) / max(1, n)
    fp = sum(v[1] * v[3] for v in cell_vals.values()) / max(1, fr)
    return on, fp


def figures(T, stems, choose_on):
    stems = [s for s in stems if s in next(iter(T.values()))]
    ok = lambda v: v[1] <= FP_MAX  # noqa: E731
    ceiling = {s: max((T[c][s][0] for c in T if ok(T[c][s])), default=0.0) for s in stems}
    good = {s: [c for c in T if ok(T[c][s]) and T[c][s][0] >= ceiling[s] - GOOD_PTS] for s in stems}
    # one setting for all: best worst take on choose_on, all those takes within the false-box limit
    cand = [c for c in T if all(ok(T[c][s]) for s in choose_on)]
    one = max(cand, key=lambda c: (min(T[c][s][0] for s in choose_on), pooled({s: T[c][s] for s in choose_on})[0]),
              default=None)
    res = {"cells": len(T), "ceiling": ceiling, "plateau_share": {s: len(good[s]) / max(1, len(T)) for s in stems}}
    res["plateau_mean"] = float(np.mean(list(res["plateau_share"].values())))
    worst = min(T, key=lambda c: pooled(T[c])[0])
    res["worst_cell"] = {"cell": worst, "on": pooled(T[worst])[0]}
    if one is not None:
        res["one"] = {"cell": one, "per_take": {s: T[one][s][:2] for s in stems}, "pooled": pooled(T[one]),
                      "worst_take": min(T[one][s][0] for s in stems)}
        reg = {s: ceiling[s] - T[one][s][0] for s in stems}
        res["regret"] = {"per_take": reg, "mean": float(np.mean(list(reg.values()))), "worst": max(reg.values())}
        knobs = {}
        inp, enh, roi, conf = one
        for k, alts in (("input", sorted({c[0] for c in T})), ("enh", sorted({c[1] for c in T})),
                        ("roi", sorted({c[2] for c in T})), ("conf", CONFS)):
            for a in alts:
                c2 = {"input": (a, enh, roi, conf), "enh": (inp, a, roi, conf), "roi": (inp, enh, a, conf),
                      "conf": (inp, enh, roi, a)}[k]
                if c2 != one and c2 in T:
                    knobs[f"{k}={a}"] = round(pooled(T[c2])[0] - pooled(T[one])[0], 2)
        res["knobs"] = knobs
    return res


def plateau_png(T, stems, name, out):
    stems = [s for s in stems if s in next(iter(T.values()))]
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    inputs = sorted({c[0] for c in T}, key=lambda s: int(s.split("x")[0]))
    enhs = sorted({c[1] for c in T})
    rois = sorted({c[2] for c in T})
    fig, axes = plt.subplots(1, len(rois), figsize=(3.2 * len(rois), 2.6), squeeze=False)
    for ax, roi in zip(axes[0], rois):
        M = np.zeros((len(enhs), len(inputs)))
        for i, e in enumerate(enhs):
            for j, inp in enumerate(inputs):
                # share of takes where the best confidence of this (input, enh, roi) is a good cell
                n = 0
                for s in stems:
                    # the cell's best confidence WITHIN the false-box limit (a max over all confidences picked YOLO's
                    # 0.01, whose false boxes fail, and showed 0 where another confidence is good)
                    best = max(((T[(inp, e, roi, c)][s][0], T[(inp, e, roi, c)][s][1]) for c in CONFS
                                if (inp, e, roi, c) in T and T[(inp, e, roi, c)][s][1] <= FP_MAX), default=(0, 1))
                    ceil = max((T[c][s][0] for c in T if T[c][s][1] <= FP_MAX), default=0)
                    n += best[1] <= FP_MAX and best[0] >= ceil - GOOD_PTS
                M[i, j] = n / len(stems)
        im = ax.imshow(M, vmin=0, vmax=1, cmap="viridis")
        ax.set_xticks(range(len(inputs)), inputs, fontsize=7)
        ax.set_yticks(range(len(enhs)), enhs, fontsize=7)
        ax.set_title(f"{name} · ROI {roi}", fontsize=8)
        for i in range(len(enhs)):
            for j in range(len(inputs)):
                ax.text(j, i, f"{M[i, j]:.2f}", ha="center", va="center", fontsize=7, color="w" if M[i, j] < .6 else "k")
    fig.colorbar(im, ax=axes[0].tolist(), shrink=0.8, label="share of takes where the cell is good")
    fig.savefig(out, dpi=110, bbox_inches="tight")
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--lead", action="append", required=True, help="NAME=TAGPREFIX (e.g. yolo11l=p2_l)")
    ap.add_argument("--yolo", default="yolo11l", help="the lead NAME that is YOLO's reference")
    ap.add_argument("--yolo-build", default="p2_l_1920x1056_off_on", help="the build's setting (conf 0.15)")
    ap.add_argument("--stems", default="long4", choices=["long4", "all13"])
    ap.add_argument("--out", default=str(D / "results/robust"))
    ap.add_argument("--fp-max", type=float, default=0.05, help="false boxes per frame a good cell may have (plan: 0.05)")
    a = ap.parse_args()
    global FP_MAX
    FP_MAX = a.fp_max
    stems = SC.LONG4 if a.stems == "long4" else SC.ALL13
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    R = {}
    for spec in a.lead:
        name, prefix = spec.split("=")
        T = table(prefix, stems)
        if not T:
            print(name, "no complete grid on", a.stems); continue
        R[name] = figures(T, stems, SC.LONG4)
        R[name]["prefix"] = prefix
        plateau_png(T, stems, name, out / f"plateau_{name}_{a.stems}{'' if FP_MAX == 0.05 else f'_fp{FP_MAX:g}'}.png")
    # the bar
    b = {s: take_scores(a.yolo_build, s) for s in stems}
    if all(b.values()):
        build = {s: (100 * b[s]["on"]["0.15"], b[s]["fp"]["0.15"], b[s]["n_wall"], b[s]["frames"]) for s in stems if b[s]["n_wall"] > 0}
        bon, bfp = pooled(build)
        R["_build"] = {"tag": a.yolo_build, "pooled_on": bon, "pooled_fp": bfp, "worst_take": min(v[0] for v in build.values())}
    Y = R.get(a.yolo)
    for name, r in R.items():
        if name.startswith("_") or name == a.yolo or "one" not in r or Y is None or "_build" not in R:
            continue
        one_on, one_fp = r["one"]["pooled"]
        ys = [s for s in stems if s in Y["ceiling"]]
        yc = float(np.average([Y["ceiling"][s] for s in ys], weights=[take_scores(a.yolo_build, s)["n_wall"] for s in ys]))
        r["bar"] = {
            "road1_better": {"one_vs_build_pts": round(one_on - R["_build"]["pooled_on"], 2),
                             "fp_one": round(one_fp, 4), "fp_build": round(R["_build"]["pooled_fp"], 4),
                             "met": one_on - R["_build"]["pooled_on"] >= 3 and one_fp <= R["_build"]["pooled_fp"]},
            "road2_forgiving": {"one_vs_yolo_ceiling_pts": round(one_on - yc, 2),
                                "worst_take": round(r["one"]["worst_take"], 2), "yolo_worst_at_its_one": round(Y["one"]["worst_take"], 2),
                                "plateau": round(r["plateau_mean"], 3), "yolo_plateau": round(Y["plateau_mean"], 3),
                                "regret_mean": round(r["regret"]["mean"], 2), "regret_worst": round(r["regret"]["worst"], 2),
                                "met_facade": (one_on >= yc - 1 and r["one"]["worst_take"] >= Y["one"]["worst_take"]
                                               and r["plateau_mean"] >= 2 * Y["plateau_mean"]
                                               and r["regret"]["mean"] <= 2 and r["regret"]["worst"] <= 5),
                                "hangar": "R3"}}
    sfx = "" if FP_MAX == 0.05 else f"_fp{FP_MAX:g}"
    (out / f"robust_{a.stems}{sfx}.json").write_text(json.dumps(R, indent=1, default=lambda o: list(o) if isinstance(o, tuple) else str(o)))
    for name, r in R.items():
        if name.startswith("_"):
            print(name, {k: (round(v, 2) if isinstance(v, float) else v) for k, v in r.items()}); continue
        one = r.get("one", {})
        print(f"{name:10s} cells {r['cells']:3d}  one={one.get('cell')} pooled on {one.get('pooled', (0, 0))[0]:.1f} fp {one.get('pooled', (0, 0))[1]:.3f} "
              f"worst take {one.get('worst_take', 0):.1f}  plateau {r['plateau_mean']:.2f}  regret mean {r.get('regret', {}).get('mean', 0):.1f} "
              f"worst {r.get('regret', {}).get('worst', 0):.1f}  worst cell {r['worst_cell']['on']:.1f}")
        if "bar" in r:
            print("   bar:", json.dumps(r["bar"]))


if __name__ == "__main__":
    main()
