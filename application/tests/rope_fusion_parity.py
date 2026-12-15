"""#t-092 parity: ``core.rope_fusion.RopeFusion`` against ``tmp_analysis/t087/fuse2.py`` (the offline spec).

Feeds the fusion, frame by frame as the pipeline does, with the inputs fuse2 used: the 12/12 build's sent stream
(``a1212/<take>``: ends.csv in sent order with the copy flag, timeline.json for the sent box heights) and the rope
finder's ends (``v11/<take>``, mur2_8 -> ``v11/mur2_8s``) as a RopeState at each rope frame (time = frame / 20 s,
so every state is fresh where fuse2 decided).  Compares the output at the rope frames with fuse2's
(``fused3/<take>/ends.csv``, ``fuse2.py <take> --ids`` at the settled bars) and writes the same files, for
``score_ropes.py <dir>/<take> --label rope``.

  rope_fusion_parity.py [takes ...] [--h take|running] [--lag K] [--every-frame] [--out DIR] [--t087 DIR]

``--h take``: H = fuse2's (the median sent box height over the whole take) -- the exact port.
``--h running``: H = the live running median (what the app does).
``--lag K``: a rope sample reaches the fusion K frames after its own frame (the rope thread's latency), as live;
the decision is still taken on the points of the sample's frame, applied from frame f + K on.
``--every-frame``: write every sent frame (from the first rope frame on), not only the rope frames: the live
stream, a placement held until the next sample (score it the same way; the comparison with fuse2 stays at the
rope frames).
``--rules fuse2`` (default): the rules added after the port off (``sep=0``, ``hold=0``: the exact port);
``--rules current``: RopeFusionParams' defaults (rules 5-6 on: the comparison with fuse2 then shows their effect).
For the tuning loop on the live rope states, see ``rope_fusion_tune.py``.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from core.rope_fusion import RopeFusion, RopeFusionParams, SentPoint  # noqa: E402

try:
    from core.rope_source import RopeEnd, RopeState  # noqa: E402
except Exception:  # noqa: BLE001 - the rope source not there yet: the same shape
    @dataclass(frozen=True)
    class RopeEnd:  # type: ignore[no-redef]
        rope_id: int
        x: float
        y: float
        theta: float
        loaded: bool
        hidden: bool
        fg: float
        z: float

    @dataclass(frozen=True)
    class RopeState:  # type: ignore[no-redef]
        frame_number: int | None
        t: float
        ends: tuple
        status: str
        ready: bool

T087 = Path("/data/WallDance/tmp_analysis/t087")
TAKES = ["mur2_6", "mur3", "mur4", "mur5", "mur2_7", "mur2_8"]
ROPES_TAKE = {"mur2_8": "mur2_8s"}
FPS = 20.0


def load(t087: Path, take: str):
    rdir, adir = t087 / "v11" / ROPES_TAKE.get(take, take), t087 / "a1212" / take
    rs, asum = json.loads((rdir / "summary.json").read_text()), json.loads((adir / "summary.json").read_text())
    ropes, app = defaultdict(list), defaultdict(list)
    for r in csv.DictReader(open(rdir / "ends.csv")):
        ropes[int(r["frame"])].append(r)
    for r in csv.DictReader(open(adir / "ends.csv")):
        app[int(r["frame"])].append(r)
    rope_frames = rs.get("frames_list") or list(range(rs["first"], rs["last"] + 1, rs["params"]["step"]))
    app_frames = sorted(set(asum["frames_list"]))
    frames = [f for f in rope_frames if f in set(app_frames)]
    tl = json.loads((adir / "timeline.json").read_text())
    heights = {int(row["frame"]): [float(t["bbox"][3]) if t.get("bbox") else 0.0
                                   for t in (row.get("emitted") or {}).get("tracks", [])] for row in tl}
    return rs, asum, ropes, app, app_frames, frames, heights, rdir, adir


def rope_state(f: int, rows) -> RopeState:
    ends = tuple(RopeEnd(rope_id=int(r["rope"]), x=float(r["end_x"]), y=float(r["end_y"]), theta=float(r["theta"]),
                         loaded=r["loaded"] == "1", hidden=r["hidden"] == "1", fg=float(r["fg"]), z=float(r["z"]))
                 for r in rows)
    return RopeState(frame_number=f, t=f / FPS, ends=ends, status=f"{len(ends)} ropes", ready=True)


FUSE2 = {"sep": 0.0, "hold": 0}     # the rules added after the port (rope_fusion.py rules 5-6) off


def run(take: str, t087: Path, hmode: str, out_dir: Path | None, lag: int = 0, every: bool = False,
        rules: str = "fuse2") -> dict:
    rs, asum, ropes, app, app_frames, frames, heights, rdir, adir = load(t087, take)
    hs = [h for f in app_frames for h in heights.get(f, []) if h > 0]
    H_take = float(np.median(hs)) if hs else 100.0
    params = RopeFusionParams(**(FUSE2 if rules == "fuse2" else {}))
    fus = RopeFusion(params, body_h=H_take if hmode == "take" else None, n_max=int(asum["n"]))
    rope_set = set(frames)
    arrive = {f + lag: f for f in frames}          # the frame a sample reaches the fusion -> its own frame
    state = None
    out_rows = []
    all_rows = []
    for f in app_frames:
        rows = app.get(f, [])
        hh = heights.get(f, [])
        if len(hh) != len(rows):
            raise SystemExit(f"{take} frame {f}: {len(rows)} sent points vs {len(hh)} boxes")
        pts = [SentPoint(sid=int(r["rope"]), x=float(r["end_x"]), y=float(r["end_y"]), h=h, copy=r["copy"] == "1")
               for r, h in zip(rows, hh)]
        if f in arrive:
            fr = arrive[f]
            st = rope_state(fr, ropes.get(fr, []))
            state = RopeState(frame_number=fr, t=f / FPS, ends=st.ends, status=st.status, ready=True,
                              **({"t_frame": fr / FPS} if "t_frame" in RopeState.__dataclass_fields__ else {}))
        res = fus.update(pts, state, f, f / FPS)
        rows_f = []
        for i, (r, sp) in enumerate(zip(rows, pts)):
            if i in res.moved:
                x, y, _vx, _vy = res.moved[i]
                e = next(e for e in state.ends if (e.x, e.y) == (x, y))
                rows_f.append({"frame": f, "rope": res.ids[i], "loaded": 1, "theta": e.theta, "end_x": x,
                               "end_y": y, "copy": 0, "from_rope": 1})
            else:
                rows_f.append({"frame": f, "rope": res.ids[i], "loaded": 1, "theta": 0.0, "end_x": sp.x,
                               "end_y": sp.y, "copy": int(sp.copy), "from_rope": 0})
        if f in rope_set:
            out_rows.extend(rows_f)
        if frames and f >= frames[0]:
            all_rows.extend(rows_f)
    # compare with fuse2's (fused3)
    ref = defaultdict(list)
    for r in csv.DictReader(open(t087 / "fused3" / take / "ends.csv")):
        ref[int(r["frame"])].append(r)
    mine = defaultdict(list)
    for r in out_rows:
        mine[r["frame"]].append(r)
    same = diff = 0
    diffs = []
    for f in frames:
        a, b = mine.get(f, []), ref.get(f, [])
        ok = len(a) == len(b) and all(
            int(x["rope"]) == int(y["rope"]) and abs(float(x["end_x"]) - float(y["end_x"])) < 1e-6
            and abs(float(x["end_y"]) - float(y["end_y"])) < 1e-6 and int(x["from_rope"]) == int(y["from_rope"])
            for x, y in zip(a, b))
        if ok:
            same += 1
        else:
            diff += 1
            if len(diffs) < 8:
                diffs.append({"frame": f, "mine": [(r["rope"], r["end_x"], r["end_y"], r["from_rope"]) for r in a],
                              "fuse2": [(r["rope"], r["end_x"], r["end_y"], r["from_rope"]) for r in b]})
    placed_mine = sum(r["from_rope"] for r in out_rows)
    placed_ref = sum(int(r["from_rope"]) for rr in ref.values() for r in rr)
    ref_acts = json.loads((t087 / "fused3" / take / "acts.json").read_text())
    res = {"take": take, "h": hmode, "lag": lag, "H": round(fus._H or H_take, 1), "H_take": round(H_take, 1),
           "frames": len(frames), "same": same, "differ": diff, "match_pct": round(100.0 * same / max(1, len(frames)), 2),
           "placed": placed_mine, "placed_fuse2": placed_ref,
           "acts": {k: fus.acts.get(k) for k in ("samples", "short", "acted", "acted_near", "acted_far",
                                                  "id_swaps_undone", "refused_disagree", "refused_dead")},
           "acts_fuse2": {k: ref_acts.get(k) for k in ("samples", "short", "acted", "acted_near", "acted_far",
                                                        "id_swaps_undone", "refused_disagree", "refused_dead")},
           "first_diffs": diffs}
    if out_dir is not None:
        od = out_dir / take
        od.mkdir(parents=True, exist_ok=True)
        with open(od / "ends.csv", "w", newline="") as fh:
            wr = csv.DictWriter(fh, fieldnames=["frame", "rope", "loaded", "theta", "end_x", "end_y", "copy",
                                                "from_rope"])
            wr.writeheader()
            wr.writerows(all_rows if every else out_rows)
        fl = [f for f in app_frames if f >= frames[0]] if every else frames
        s2 = dict(asum, frames_list=fl, first=fl[0], last=fl[-1],
                  fused_from=[str(rdir), str(adir)], fusion="core.rope_fusion", h=hmode, lag=lag)
        (od / "summary.json").write_text(json.dumps(s2, indent=1))
        (od / "acts.json").write_text(json.dumps(dict(fus.acts, H=res["H"]), indent=1))
    return res


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("takes", nargs="*", default=TAKES)
    ap.add_argument("--h", choices=("take", "running"), default="take")
    ap.add_argument("--lag", type=int, default=0)
    ap.add_argument("--every-frame", action="store_true")
    ap.add_argument("--out", default=None)
    ap.add_argument("--t087", default=str(T087))
    ap.add_argument("--rules", choices=("fuse2", "current"), default="fuse2")
    a = ap.parse_args()
    out = Path(a.out) if a.out else None
    allres = []
    for take in a.takes:
        r = run(take, Path(a.t087), a.h, out, lag=a.lag, every=a.every_frame, rules=a.rules)
        allres.append(r)
        print(json.dumps(r))
    tot = sum(r["frames"] for r in allres)
    same = sum(r["same"] for r in allres)
    print(f"# {a.h}: {same}/{tot} rope frames identical ({100.0 * same / max(1, tot):.2f} %)")


if __name__ == "__main__":
    main()
