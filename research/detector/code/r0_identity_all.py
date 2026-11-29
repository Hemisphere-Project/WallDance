"""R0: the harness rows against the P3 night's rows (same engine, same frames): frames compared, frames whose boxes
differ, max coordinate / confidence difference."""
import json, sys
from pathlib import Path
D = Path("/data/WallDance/tmp_analysis/detector-research")
N = Path("/data/WallDance/tmp_analysis/night-1126/p3")
out = {}
for tag, ref in (("r0_l1920", "l1920"), ("r0_x1920", "x1920"), ("p2_l_1920x1056_off_on", "l1920"), ("p2_x_1920x1056_off_on", "x1920"), ("r1_ref_l1920", "l1920"), ("r1_ref_x1920", "x1920")):
    for p in sorted((D / "results/runs" / tag).glob("*.jsonl")):
        stem = p.name.split(".")[0]
        mine = {}
        for line in open(p):
            try:
                r = json.loads(line); mine[r["frame"]] = r["low"]
            except ValueError:
                break
        n = diff = 0; md = mc = 0.0
        for line in open(N / f"{stem}.{ref}.jsonl"):
            r = json.loads(line)
            a = mine.get(r["frame"])
            if a is None:
                continue
            n += 1
            b = r["low"]
            if a != b:
                diff += 1
                if len(a) == len(b):
                    for x, y in zip(sorted(a, key=lambda q: -q[4]), sorted(b, key=lambda q: -q[4])):
                        md = max(md, max(abs(u - v) for u, v in zip(x[:4], y[:4]))); mc = max(mc, abs(x[4] - y[4]))
        out[f"{tag}:{stem}"] = {"frames": n, "differ": diff, "max_coord": md, "max_conf": round(mc, 4)}
        print(tag, stem, out[f"{tag}:{stem}"], flush=True)
(D / "results/r0_identity.json").write_text(json.dumps(out, indent=1))
