#!/usr/bin/env python3
"""Thomas 29/11, the decision view: for a wrong-box budget, the best SINGLE config of each family (one model, input,
enhancement and confidence for every situation): its mean and worst dancers found, façade and hangar, and both at once."""
import json, sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).parent))
import single as SG, score_hangar as SH, match as MT  # noqa: E402

def summary(pts):
    f = [v for k, v in pts.items() if k.startswith("façade")]; h = [v for k, v in pts.items() if k.startswith("hangar")]
    return {"f_on": float(np.mean([x[0] for x in f])), "f_worst": float(min(x[0] for x in f)), "f_fp": float(np.mean([x[1] for x in f])),
            "f_fpmax": float(max(x[1] for x in f)), "h_on": float(np.mean([x[0] for x in h])), "h_worst": float(min(x[0] for x in h)),
            "h_ex": float(np.mean([x[1] for x in h]))}

def main(merge):
    SH.MERGE = merge; MT._H.clear()
    S = {}
    for fam, D_ in (("yolo11", SG.YOLO), ("World", SG.WORLD)):
        for name, (ft, ht) in D_.items():
            for c in SG.CONFS:
                p = SG.points(ft, ht, c)
                if len(p) >= 21:
                    S[(fam, name, c)] = summary(p)
    out = {}
    print(f"=== {'duplicates merged' if merge else 'strict'} hangar count; best single config per family under the budget")
    for fb in (0.01, 0.015, 0.02, 0.03):
        for hb in (0.15, 0.30, 0.50):
            line = f"façade wrong ≤ {fb:.3f}/frame (mean) & hangar extra ≤ {hb:.2f}/frame:"
            for fam in ("yolo11", "World"):
                ok = [(v["f_on"] + v["h_on"], k, v) for k, v in S.items() if k[0] == fam and v["f_fp"] <= fb and v["h_ex"] <= hb]
                if ok:
                    _, k, v = max(ok)
                    line += f"\n    {fam:7s} {k[1]:40s} @{k[2]}: façade {v['f_on']:.1f} (worst {v['f_worst']:.1f}, wrong {v['f_fp']:.3f}) · hangar {v['h_on']:.1f} (worst {v['h_worst']:.1f}, extra {v['h_ex']:.2f})"
                    out[f"{fb}|{hb}|{fam}"] = {"config": k[1], "conf": k[2], **v}
                else:
                    line += f"\n    {fam:7s} none within both budgets"
            print(line)
    Path(MT.D / f"results/fronts_{'merged' if merge else 'strict'}.json").write_text(json.dumps(out, indent=1))

if __name__ == "__main__":
    main("--merge" in sys.argv)
