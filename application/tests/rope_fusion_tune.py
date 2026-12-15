#!/usr/bin/env python3
"""#t-092 tune: ``core.rope_fusion.RopeFusion`` replayed offline as the gate runs it live, scored like the gate.

The fusion is OUTPUT ONLY and the rest of the app is deterministic, so the 12/12 build's sent stream with the box
OFF (``tmp_analysis/t087/a1212/<take>``: every frame, sent order, the copy flag; timeline.json for the sent box
heights) IS the stream the fusion saw live.  The rope states come from a ``tests/rope_source_replay.py`` run
(ends.csv in RAW px, every sample; summary.json: frames_list, ready_frame): by default ``tune/rope_app/<take>``,
replayed at the APP's frame clock (the stream fps the gate's replay used), so its samples land on the frames the
gate's live source took (``--ropes .../rope/w2`` = the 30 fps clock, a sample every 3 frames).

Live-like: H = the running median of the sent box heights; a rope sample reaches the fusion ``--lag`` frames after
its own frame; the clock = frame / fps (the gate's); every frame written (the gate's ends.csv format), scored with
``tmp_analysis/t087/score_ropes.py --label rope``; 8/12 take 6 (no truth): « two positions >= 30 px apart » on the
rope frames of #t-087 (``fused3/t6_0812``), as gate_table.py.  With ``--gate DIR`` (default the t092 gate's
``gate/on``), the share of frames whose sent points (ids and positions) equal the gate's.

  rope_fusion_tune.py [takes ...] [--ropes DIR] [--lag K] [--set key=value ...] [--out DIR] [--label NAME]
                      [--frames-max N] [--jobs 2]

``--set sep=0 --set hold=0``: fuse2's rules (the port, before rules 5-6).  The loop against the gate (15/12, box on,
fuse2's rules): mur2 8 17 vs 21 name changes, mur2 6 73.8 vs 73.8 % both covered and 28 vs 29, mur5 12 vs 8, take 6
67.2 vs 67.8 % (lag 1; lag 0: mur5 8, mur2 6 31, take 6 68.5): the gate placed on the sample of the frame itself
about as often as on the previous frame's, so ``--lag 0`` and ``--lag 1`` bracket it.
"""
from __future__ import annotations

import argparse
import csv
import itertools
import json
import math
import subprocess
import sys
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, fields
from pathlib import Path
from typing import Optional

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from core.rope_fusion import RopeFusion, RopeFusionParams, SentPoint  # noqa: E402

T087 = Path("/data/WallDance/tmp_analysis/t087")
T092 = Path("/data/WallDance/tmp_analysis/t092")
PY = "/data/WallDance/application/.venv/bin/python"
TAKES = ["mur2_8", "mur2_6", "mur5", "mur2_7", "mur3", "mur4", "t6_0812"]
# the stream fps the gate's replay ran each take at (gate/on/<take>.log, « fps= »): its output clock
FPS = {"mur2_8": 18.345, "mur2_6": 16.939, "mur5": 16.884, "mur2_7": 17.074, "mur3": 18.514, "mur4": 18.867,
       "t6_0812": 18.703, "mur2_5": 15.731, "mur2_4": 16.593, "mur2": 18.407, "mur2_3": 17.784}
KEYS = ("both_on_2", "recall", "precision", "id_changes", "id_checks")


@dataclass(frozen=True)
class RopeEnd:   # core.rope_source.RopeEnd's shape (that module is being edited elsewhere: not imported)
    rope_id: int
    x: float
    y: float
    theta: float
    loaded: bool
    hidden: bool
    fg: float
    z: float
    anchor: int = -1
    group: int = -1


@dataclass(frozen=True)
class RopeState:
    frame_number: Optional[int]
    t: float
    ends: tuple
    status: str
    ready: bool
    anchors: tuple = ()
    cost_ms: float = 0.0
    t_frame: float = 0.0
    sample: int = 0
    wall: str = "plate"


def load_app(take: str):
    adir = T087 / "a1212" / take
    asum = json.loads((adir / "summary.json").read_text())
    app = defaultdict(list)
    for r in csv.DictReader(open(adir / "ends.csv")):
        app[int(r["frame"])].append(r)
    tl = json.loads((adir / "timeline.json").read_text())
    heights = {int(row["frame"]): [float(t["bbox"][3]) if t.get("bbox") else 0.0
                                   for t in (row.get("emitted") or {}).get("tracks", [])] for row in tl}
    return asum, app, sorted(set(asum["frames_list"])), heights


def load_ropes(rdir: Path):
    rs = json.loads((rdir / "summary.json").read_text())
    ropes = defaultdict(list)
    for r in csv.DictReader(open(rdir / "ends.csv")):
        ropes[int(r["frame"])].append(r)
    frames = rs.get("frames_list") or list(range(rs["first"], rs["last"] + 1, rs["params"]["step"]))
    ready = rs.get("ready_frame")
    return rs, ropes, frames, ready


def rope_state(fr: int, rows, fps: float, ready: bool, sample: int) -> RopeState:
    ends = tuple(RopeEnd(rope_id=int(r["rope"]), x=float(r["end_x"]), y=float(r["end_y"]), theta=float(r["theta"]),
                         loaded=r["loaded"] == "1", hidden=r["hidden"] == "1", fg=float(r["fg"]), z=float(r["z"]),
                         anchor=int(r.get("anchor") or 0) - 1, group=int(r.get("group") or 0) - 1)
                 for r in rows)
    return RopeState(frame_number=fr, t=fr / fps, ends=ends, status=f"{len(ends)} ropes", ready=ready,
                     t_frame=fr / fps, sample=sample)


def run_take(take: str, ropes_root: Path, lag: int, sets: dict, out_root: Optional[Path], frames_max: Optional[int],
             gate: Optional[Path]) -> dict:
    asum, app, app_frames, heights = load_app(take)
    rdir = ropes_root / take
    rs, ropes, rframes, ready_frame = load_ropes(rdir)
    if frames_max:
        app_frames = [f for f in app_frames if f < frames_max]
    elif rframes:   # a partial rope run (w2/mur3: 6000 frames): score its span only
        app_frames = [f for f in app_frames if f <= rframes[-1] + 3]
    fps = FPS.get(take, 20.0)
    params = RopeFusionParams(**sets)
    fus = RopeFusion(params, body_h=None, n_max=int(asum["n"]))
    arrive = {}
    for k, fr in enumerate(rframes):
        arrive.setdefault(fr + lag, []).append((k, fr))
    state = None
    rows_out = []
    placed_frames = 0
    for f in app_frames:
        rows = app.get(f, [])
        hh = heights.get(f, [])
        if len(hh) != len(rows):
            raise SystemExit(f"{take} frame {f}: {len(rows)} sent points vs {len(hh)} boxes")
        pts = [SentPoint(sid=int(r["rope"]), x=float(r["end_x"]), y=float(r["end_y"]), h=h, copy=r["copy"] == "1")
               for r, h in zip(rows, hh)]
        for k, fr in arrive.get(f, []):
            state = rope_state(fr, ropes.get(fr, []), fps, ready_frame is not None and fr >= ready_frame, k + 1)
        res = fus.update(pts, state, f, f / fps)
        placed_frames += bool(res.moved)
        for i, (r, sp) in enumerate(zip(rows, pts)):
            if i in res.moved:
                x, y, _vx, _vy = res.moved[i]
                rows_out.append({"frame": f, "rope": res.ids[i], "loaded": 1, "theta": 0.0, "end_x": round(x, 2),
                                 "end_y": round(y, 2), "copy": 0, "from_rope": 1})
            else:
                rows_out.append({"frame": f, "rope": res.ids[i], "loaded": 1, "theta": 0.0, "end_x": sp.x,
                                 "end_y": sp.y, "copy": int(sp.copy), "from_rope": 0})
    res = {"take": take, "lag": lag, "frames": len(app_frames), "placed_frames": placed_frames,
           "acts": dict(fus.acts)}
    if out_root is None:
        return res
    od = out_root / take
    od.mkdir(parents=True, exist_ok=True)
    with open(od / "ends.csv", "w", newline="") as fh:
        wr = csv.DictWriter(fh, fieldnames=["frame", "rope", "loaded", "theta", "end_x", "end_y", "copy", "from_rope"])
        wr.writeheader()
        wr.writerows(rows_out)
    s2 = dict(asum, frames_list=app_frames, first=app_frames[0], last=app_frames[-1],
              fused_from=[str(rdir), str(T087 / "a1212" / take)], fusion="core.rope_fusion (tune)", lag=lag,
              sets=sets)
    (od / "summary.json").write_text(json.dumps(s2, indent=1))
    (od / "acts.json").write_text(json.dumps(res["acts"], indent=1))
    if take == "t6_0812":
        fr = json.loads((T087 / "fused3" / "t6_0812" / "summary.json").read_text())["frames_list"]
        res["two_apart"] = round(two_apart(od, fr), 3)
    else:
        sc = score(od)
        res.update({k: sc[k] for k in KEYS})
        res["change_frames"] = sc["change_frames"]
    if gate is not None and (gate / take / "ends.csv").exists():
        res["gate_match"] = round(match(od, gate / take, set(app_frames)), 4)
    return res


def score(run: Path, frames: Optional[set] = None) -> dict:
    r = subprocess.run([PY, str(T087 / "score_ropes.py"), str(run), "--label", "rope"], capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit(r.stderr)
    return json.loads(r.stdout)


def two_apart(run: Path, frames) -> float:
    b = defaultdict(list)
    for r in csv.DictReader(open(run / "ends.csv")):
        if r.get("loaded", "1") == "1":
            b[int(r["frame"])].append((float(r["end_x"]), float(r["end_y"])))
    return sum(any(math.dist(p, q) >= 30 for p, q in itertools.combinations(b[f], 2)) for f in frames) / len(frames)


def by_frame(path: Path):
    b = defaultdict(list)
    for r in csv.DictReader(open(path / "ends.csv")):
        b[int(r["frame"])].append((int(r["rope"]), float(r["end_x"]), float(r["end_y"])))
    return b


def match(a: Path, b: Path, frames: set) -> float:
    A, B = by_frame(a), by_frame(b)
    same = 0
    for f in frames:
        x, y = sorted(A.get(f, [])), sorted(B.get(f, []))
        same += len(x) == len(y) and all(p[0] == q[0] and abs(p[1] - q[1]) < 0.6 and abs(p[2] - q[2]) < 0.6
                                         for p, q in zip(x, y))
    return same / max(1, len(frames))


def baseline(take: str, frames_max: Optional[int], ropes_root: Path) -> dict:
    """The box-off stream (a1212) and the gate's box-on stream, scored on the same span (cached)."""
    cache = T092 / "tune" / "baseline.json"
    db = json.loads(cache.read_text()) if cache.exists() else {}
    rs = json.loads((ropes_root / take / "summary.json").read_text())
    last = frames_max or ((rs.get("frames_list") or [0])[-1] + 3)
    key = f"{take}:{last}"
    if key in db:
        return db[key]
    out = {}
    for name, d in (("off", T087 / "a1212" / take), ("gate", T092 / "gate" / "on" / take)):
        if not (d / "ends.csv").exists():
            continue
        if take == "t6_0812":
            fr = json.loads((T087 / "fused3" / "t6_0812" / "summary.json").read_text())["frames_list"]
            out[name] = {"two_apart": round(two_apart(d, fr), 3)}
            continue
        s = json.loads((d / "summary.json").read_text())
        fl = [f for f in s["frames_list"] if f < last]
        if len(fl) != len(s["frames_list"]):   # score the span only: a cut copy
            cut = T092 / "tune" / "cut" / f"{name}_{take}_{last}"
            cut.mkdir(parents=True, exist_ok=True)
            with open(d / "ends.csv") as fi, open(cut / "ends.csv", "w", newline="") as fo:
                rd = csv.DictReader(fi)
                wr = csv.DictWriter(fo, fieldnames=rd.fieldnames)
                wr.writeheader()
                wr.writerows(r for r in rd if int(r["frame"]) < last)
            (cut / "summary.json").write_text(json.dumps(dict(s, frames_list=fl, first=fl[0], last=fl[-1])))
            d = cut
        sc = score(d)
        out[name] = {k: sc[k] for k in KEYS}
        out[name]["change_frames"] = sc["change_frames"]
    db[key] = out
    cache.write_text(json.dumps(db, indent=1))
    return out


def parse_sets(items):
    flds = {f.name: f for f in fields(RopeFusionParams)}
    out = {}
    for kv in items:
        k, v = kv.split("=", 1)
        if k not in flds:
            raise SystemExit(f"unknown parameter {k!r}")
        cur = getattr(RopeFusionParams(), k)
        out[k] = (v.lower() in ("1", "true", "yes", "on")) if isinstance(cur, bool) else type(cur)(v)
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("takes", nargs="*", default=TAKES)
    ap.add_argument("--ropes", default=str(T092 / "tune" / "rope_app"))
    ap.add_argument("--lag", type=int, default=1)
    ap.add_argument("--set", dest="sets", action="append", default=[])
    ap.add_argument("--out", default=None)
    ap.add_argument("--label", default="run")
    ap.add_argument("--frames-max", type=int, default=None)
    ap.add_argument("--gate", default=str(T092 / "gate" / "on"))
    ap.add_argument("--jobs", type=int, default=2)
    ap.add_argument("--json", default=None)
    a = ap.parse_args()
    sets = parse_sets(a.sets)
    ropes_root = Path(a.ropes)
    out_root = Path(a.out) if a.out else T092 / "tune" / "runs" / a.label
    gate = Path(a.gate) if a.gate else None
    takes = [t for t in a.takes if (ropes_root / t / "summary.json").exists()]
    with ProcessPoolExecutor(max_workers=max(1, a.jobs)) as ex:
        futs = {t: ex.submit(run_take, t, ropes_root, a.lag, sets, out_root, a.frames_max, gate) for t in takes}
        results = {t: f.result() for t, f in futs.items()}
    print(f"# {a.label}: ropes={ropes_root.name} lag={a.lag} sets={sets}")
    print("| take | both_on_2 off/gate/run | recall off/run | precision off/run | name changes off/gate/run "
          "(checks run) | gate match |")
    allres = []
    for t in takes:
        r = results[t]
        b = baseline(t, a.frames_max, ropes_root)
        r["off"], r["gate"] = b.get("off"), b.get("gate")
        allres.append(r)
        if t == "t6_0812":
            print(f"| {t} | two apart {b.get('off', {}).get('two_apart')} / {b.get('gate', {}).get('two_apart')} / "
                  f"{r['two_apart']} | | | | {r.get('gate_match')} |")
            continue
        o, g = b.get("off", {}), b.get("gate", {})
        print(f"| {t} | {o.get('both_on_2')} / {g.get('both_on_2')} / {r['both_on_2']} | {o.get('recall')} / "
              f"{r['recall']} | {o.get('precision')} / {r['precision']} | {o.get('id_changes')} / "
              f"{g.get('id_changes')} / {r['id_changes']} ({r['id_checks']}) | {r.get('gate_match')} |")
    if a.json:
        Path(a.json).write_text(json.dumps(allres, indent=1))
    (out_root / "results.json").write_text(json.dumps(allres, indent=1))


if __name__ == "__main__":
    main()
