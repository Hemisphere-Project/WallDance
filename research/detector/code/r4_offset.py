#!/usr/bin/env python3
"""R4: a constant box-centre offset (k x box height, upward), fitted leave-one-take-out: for each long take, k = the
median of dy/box_h over the other three takes' own-group matched frames, applied to this take; scored with r4_score."""
import sys, json
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).parent))
import score as SC  # noqa: E402
import r4_score as RS  # noqa: E402
TS = SC.TS
runs = Path(sys.argv[1]); out = {}
for tag in sys.argv[2:]:
    ratio = {}
    for s in SC.LONG4:
        T = SC.truth(s); H = T.h_take; roof = TS.ROOF[T.size] + 100; r_ = []
        for r in TS.read_jsonl(runs / tag / f"{s}.{tag}.jsonl"):
            em = (r.get("emitted") or {}).get("tracks", [])
            pts = [(t["centroid"][0], t["centroid"][1], 1.0) for t in em]
            pres = T.at(int(r["frame"]))
            m = TS.assign(pts, [((p[0], p[1]), b) for _, p, b, _, _ in pres], H)
            for i, (d, p, b, _, _) in enumerate(pres):
                if i in m and p[2] == 0 and p[1] >= roof and em[m[i]]["bbox"][3] > 1:
                    r_.append((pts[m[i]][1] - p[1]) / em[m[i]]["bbox"][3])
        ratio[s] = np.array(r_)
    res = {}
    for s in SC.LONG4:
        k = float(np.median(np.concatenate([ratio[o] for o in SC.LONG4 if o != s])))
        v = RS.score_take(runs / tag / f"{s}.{tag}.jsonl", s, shift_k=k)
        res[s] = {"k": round(k, 3), **{x: v[x] for x in ("point_on", "err_med_H", "err_p95_H", "off_per_frame", "dancer_frames", "frames")}}
    dfr = sum(v["dancer_frames"] for v in res.values())
    pool_on = sum(v["point_on"] * v["dancer_frames"] for v in res.values()) / dfr
    off = sum(v["off_per_frame"] * v["frames"] for v in res.values()) / sum(v["frames"] for v in res.values())
    out[tag] = {"takes": res, "point_on": pool_on, "off_per_frame": off}
    em_ = ", ".join("%.3f" % v["err_med_H"] for v in res.values()); ep_ = ", ".join("%.2f" % v["err_p95_H"] for v in res.values())
    ks = ", ".join(str(v["k"]) for v in res.values())
    print(f"{tag:16s} k {ks}  on {100 * pool_on:.1f}%  off {off:.3f}/fr  err med per take {em_}  p95 {ep_}")
(runs / "offset_loto.json").write_text(json.dumps(out, indent=1))
