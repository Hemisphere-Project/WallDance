#!/usr/bin/env python3
"""Step A's table (walldance#t-087): per 08/10 take, the 08/10 build (counter-0810 replay of 63f4989), the 12/12
build (16482ee, a1212/), the ropes alone (v1.1, v11/) and the ropes as a co-detector of the 12/12 build
(fuse2.py, --fused), all scored by score_ropes.py at the rope samples (every 3rd frame).

  stepA_table.py [--fused fused2_0.1] [--json out.json]
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PY = sys.executable
TAKES = ["mur4", "mur2_6", "mur3", "mur2_5", "mur2_7", "mur5", "mur2_8", "mur2_4", "mur2", "mur2_3"]
ROPES_RUN = {"mur2_8": "mur2_8s"}  # the run with the saturated walk
COUNTER = HERE.parent / "counter-0810" / "score" / "summary.json"


def score(run, label=None):
    cmd = [PY, str(HERE / "score_ropes.py"), str(run)] + (["--label", label] if label else [])
    return json.loads(subprocess.run(cmd, capture_output=True, text=True, check=True).stdout)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fused", default="fused2_0.1")
    ap.add_argument("--json")
    a = ap.parse_args()
    counter = json.loads(COUNTER.read_text())
    rows = []
    for t in TAKES:
        if not (HERE / "a1212" / t / "ends.csv").exists():
            continue
        subprocess.run([PY, str(HERE / "fuse.py"), t, "--out", "fused_base", "--stable", "5"], capture_output=True,
                       check=True)
        subprocess.run([PY, str(HERE / "fuse2.py"), t, "--ids", "--far", "0.1", "--fg", "0.05", "--out", a.fused,
                        "--ropes-take", ROPES_RUN.get(t, t)],
                       capture_output=True, check=True)
        app, rop, fus = score(HERE / "fused_base" / t, "rope"), score(HERE / "v11" / ROPES_RUN.get(t, t)), score(HERE / a.fused / t, "rope")
        stem = app["truth"]
        old = counter.get(stem, {})
        two = (old.get("two") or {}).get("emit_on_0_1_2")
        acts = json.loads((HERE / a.fused / t / "acts.json").read_text())
        rows.append({"take": t, "samples": app["samples"], "samples_2": app["samples_2"],
                     "b0810_recall": (old.get("replay") or {}).get("emit_on"), "b0810_both": two[2] if two else None,
                     "app": {k: app[k] for k in ("recall", "precision", "all_on", "both_on_2", "id_changes", "id_checks",
                                                 "count_equal_distinct")},
                     "ropes": {k: rop[k] for k in ("recall", "precision", "all_on", "both_on_2", "id_changes",
                                                   "count_equal_distinct")},
                     "fused": {k: fus[k] for k in ("recall", "precision", "all_on", "both_on_2", "id_changes",
                                                   "count_equal_distinct")},
                     "acts": acts})
    P = lambda v: "–" if v is None else f"{100 * v:.1f}"
    print("| take | 2-dancer samples | both covered: 08/10 build · 12/12 build · ropes · 12/12 + ropes | "
          "dancers covered (recall): 08/10 · 12/12 · ropes · 12/12 + ropes | name changes while apart: 12/12 · "
          "ropes · 12/12 + ropes | points from a rope |")
    print("|---|---|---|---|---|---|")
    for r in rows:
        A, R, F = r["app"], r["ropes"], r["fused"]
        print(f"| {r['take']} | {r['samples_2']} | {P(r['b0810_both'])} · {P(A['both_on_2'])} · {P(R['both_on_2'])} · "
              f"{P(F['both_on_2'])} | {P(r['b0810_recall'])} · {P(A['recall'])} · {P(R['recall'])} · {P(F['recall'])} | "
              f"{A['id_changes']} · {R['id_changes']} · {F['id_changes']} | "
              f"{r['acts']['acted_near'] + r['acts']['acted_far']} |")
    if a.json:
        Path(a.json).write_text(json.dumps(rows, indent=1))


if __name__ == "__main__":
    main()
