#!/usr/bin/env python3
"""R3 summary: per lead, the façade one setting on the hangar scenarios (at its façade confidence) against its hangar
ceiling (its best cell and confidence with <= 0.05 extra boxes per frame), and YOLO's own settings (the scenarios'
pinned model / input / enhancement / confidence) as the hangar's reference."""
import json, sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).parent))
import score_hangar as SH  # noqa: E402

RUNS = SH.D / "results/runs"
CONFS = ("0.05", "0.10", "0.15", "0.20", "0.25", "0.35", "0.50")
LEADS = {  # lead: (façade tag, façade conf, neighbour tags)
    "yolo11l": ("r3_yolo11l_facade", "0.10", ["r3_yolo11l_build", "r3_yolo11l_1280_off", "r3_yolo11l_1280_def"]),
    "worldx": ("r3_worldx_facade", "0.05", ["r3_worldx_1280_off", "r3_worldx_1280_def", "r3_worldx_640_def"]),
    "worldl": ("r3_worldl_facade", "0.10", ["r3_worldl_1280_off", "r3_worldl_1280_def"]),
}
EXCESS_MAX = 0.05


def mean_scores(tag):
    per = {n: SH.score(RUNS, tag, n, tuple(float(c) for c in CONFS)) for n in SH.HANGAR}
    per = {n: v for n, v in per.items() if v}
    if not per:
        return None
    return {c: {"found": float(np.mean([v["found"][c] for v in per.values() if v["found"][c] is not None])),
                "excess": float(np.mean([v["excess"][c] for v in per.values()])),
                "worst": float(min(v["found"][c] for v in per.values() if v["found"][c] is not None)),
                "n": len(per)} for c in CONFS}, per


def best(ms):
    ok = [(v["found"], c) for c, v in ms.items() if v["excess"] <= EXCESS_MAX]
    return max(ok) if ok else (None, None)


def own_yolo():
    """the scenarios' own settings: x-pose at each scenario's imgsz, its enhancement, read at its own confidence"""
    rows = {}
    for n in SH.HANGAR:
        sc = json.loads((SH.SC / f"{n}.json").read_text())
        c = float(sc["config"].get("confidence", 0.15))
        r = SH.score(RUNS, "r3_yolox_own", n, (c,))
        if r:
            k = f"{c:.2f}"
            rows[n] = {"conf": c, "found": r["found"][k], "excess": r["excess"][k]}
    return rows


def main():
    out = {}
    for lead, (ftag, fconf, nbrs) in LEADS.items():
        f = mean_scores(ftag)
        if not f:
            continue
        fm, fper = f
        cells = {ftag: fm}
        for t in nbrs:
            m = mean_scores(t)
            if m:
                cells[t] = m[0]
        ceil = max(((best(m)[0] or 0, t, best(m)[1]) for t, m in cells.items()), default=(0, None, None))
        out[lead] = {"facade_tag": ftag, "facade_conf": fconf, "facade": fm[fconf],
                     "facade_per_scenario": {n: {"found": v["found"][fconf], "excess": v["excess"][fconf]} for n, v in fper.items()},
                     "ceiling": {"found": ceil[0], "tag": ceil[1], "conf": ceil[2]},
                     "gap_to_ceiling": round(ceil[0] - fm[fconf]["found"], 2) if ceil[0] else None,
                     "cells": {t: {c: {k: round(v, 3) for k, v in m[c].items()} for c in CONFS} for t, m in cells.items()}}
    oy = own_yolo()
    out["_yolo_own"] = {"per_scenario": oy, "found": float(np.mean([v["found"] for v in oy.values()])) if oy else None,
                        "excess": float(np.mean([v["excess"] for v in oy.values()])) if oy else None}
    (SH.D / "results/r3_summary.json").write_text(json.dumps(out, indent=1))
    for lead, r in out.items():
        if lead.startswith("_"):
            print(lead, {k: (round(v, 3) if isinstance(v, float) else v) for k, v in r.items() if k != "per_scenario"})
            for n, v in r["per_scenario"].items():
                print(f"    {n:20s} found {100 * v['found']:5.1f} excess {v['excess']:.3f} (own conf {v['conf']})")
            continue
        fa = r["facade"]
        print(f"{lead:8s} façade {r['facade_tag']} @{r['facade_conf']}: found {100 * fa['found']:.1f} (worst scenario "
              f"{100 * fa['worst']:.1f}) excess {fa['excess']:.3f} | hangar ceiling {100 * (r['ceiling']['found'] or 0):.1f} "
              f"({r['ceiling']['tag']} @{r['ceiling']['conf']}) | gap {100 * (r['gap_to_ceiling'] or 0):.1f} points")
        for n, v in r["facade_per_scenario"].items():
            print(f"    {n:20s} found {100 * v['found']:5.1f} excess {v['excess']:.3f}")


if __name__ == "__main__":
    main()
