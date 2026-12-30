#!/usr/bin/env python3
"""Replay a recording through ``core.rope_source.RopeSource`` exactly as the app would (walldance#t-092).

Raw frames are decoded (as the app's playback: cv2.VideoCapture, channel 0 of the mono picture), turned by
the take's own ``InputTransform`` (its ``.meta`` config), and offered to the source at the recording's clock
(``--fps``, default 30: the container rate the recorder writes, so with the default 10 Hz the source takes
one frame in 3, the research's step).  The plate is the one the app had loaded when the take started (the
newest ``plates/plate_<stamp>.npz`` before it), unless ``--plate`` says otherwise.

Pacing:
  * ``sim`` (default): the source's clock is the recording's; the next frame waits until the worker is
    idle, so the run goes as fast as the worker allows and takes exactly one frame in 3 (the research's
    frames, so runs compare sample for sample); ``timing.json`` counts the samples that cost more than the
    sample period (live, the next frame would have gone by: the grid shifts by a frame).  ``--busy`` models
    that: frames that arrive while the worker is busy go by untaken.  The anchor searches run inline and
    are released on the recording's clock once their measured duration has gone by (live they run on their
    own thread while the sampling goes on): the same samples see them as live would.
  * ``realtime``: frames offered on the wall clock at ``--fps``; the source and its search thread run as in
    the app.  Needs a machine that decodes faster than ``--fps``.

Writes in ``--out``:
  * ends.csv -- frame, group, anchor, rope, order, hidden, loaded, fg, theta, z, end_x, end_y, in the RAW
    (recorded, unrotated) frame's px and angle (the transform's inverse), so tmp_analysis/t087/score_ropes.py
    scores it unchanged;
  * summary.json -- video, size [w, h] raw, frames_list (every sample taken), first / last, params (step 3),
    anchors (raw px) and their log, the plate, the transform, when the source was ready;
  * learned/ -- the same, from the first ready sample on (score_ropes.py <out>/learned: the following alone);
  * timing.json -- the worker's cost per sample (median / mean / p95; learning and following apart), the
    searches' durations, learning time (frames, seconds of take at the recording's actual fps), the finder's
    largest arrays and the process's peak RSS, submit()'s cost, a GIL probe (realtime: a thread sleeping
    2 ms, its overshoot is how long another thread held the interpreter), the searches' log, which wall
    the loaded flags used, and (sim: decoded on one thread, nothing runs beside the worker) the finder's
    process CPU by stage in core-seconds per second of take, learning and following apart.

  rope_source_replay.py <video> --out DIR [--frames N] [--plate auto|none|PATH] [--pace sim|realtime]
                        [--hz 10] [--fps 30] [--set key=value ...]
"""
from __future__ import annotations

import argparse
import collections
import csv
import json
import math
import re
import resource
import sys
import threading
import time
from pathlib import Path

import cv2
import numpy as np

_SRC = Path(__file__).resolve().parent.parent / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from core.config import CV2_NUM_THREADS  # noqa: E402
from core.foreground import CleanPlate  # noqa: E402
from core.input_transform import InputTransform  # noqa: E402
from core.rope_source import RopeParams, RopeSource  # noqa: E402

cv2.setNumThreads(CV2_NUM_THREADS)   # the app's process-wide setting


def plate_for(video: Path, started_at: str):
    """The plate the app had loaded when the take started: the newest plates/plate_<stamp>.npz of the
    take's project before its start (tmp_analysis/t087/replay1212.py)."""
    stamp = started_at.replace("-", "").replace(":", "").replace("T", "_")[:15]
    best = None
    for p in sorted((video.parent.parent / "plates").glob("plate_*.npz")):
        if p.stem[6:] <= stamp:
            best = p
    return best


def plate_of_take(video: Path, xf: InputTransform, n_frames: int, k: int = 150, ds: int = 4):
    """An empty-wall picture made of the take itself (v1.1's background: the median of ``k`` frames spread
    over it), as a CleanPlate at 1/ds of the transformed frame -- for takes whose project has no plate that
    fits them (08/10 « mur »: the 20:06 plate was taken at 25 ms, the takes at ~12 ms; mur 5 another size)."""
    from types import SimpleNamespace
    cap = cv2.VideoCapture(str(video))
    stack = []
    for i in sorted(set(np.linspace(0, n_frames - 1, k).round().astype(int).tolist())):
        cap.set(cv2.CAP_PROP_POS_FRAMES, i)       # FFV1: every frame is a key frame
        ok, fr = cap.read()
        if not ok:
            break
        g = xf.apply(np.ascontiguousarray(fr[:, :, 0]))
        h, w = g.shape
        stack.append(cv2.resize(g[:h // ds * ds, :w // ds * ds].astype(np.float32), (w // ds, h // ds),
                                interpolation=cv2.INTER_AREA))
    h, w = g.shape
    return SimpleNamespace(plate=np.median(np.stack(stack), axis=0).astype(np.float32), ds=ds, frame_size=(w, h))


def parse_set(items):
    fields = RopeParams.__dataclass_fields__
    out = {}
    for kv in items:
        k, v = kv.split("=", 1)
        if k not in fields:
            raise SystemExit(f"unknown parameter {k!r}")
        cur = getattr(RopeParams(), k)
        out[k] = (v.lower() in ("1", "true", "yes", "on")) if isinstance(cur, bool) else type(cur)(v)
    return out


class GilProbe:
    """A thread asleep 2 ms at a time; its overshoot is how long it waited for the interpreter."""

    def __init__(self):
        self.over: list = []
        self._stop = False
        self._th = threading.Thread(target=self._run, daemon=True)
        self._th.start()

    def _run(self):
        while not self._stop:
            t = time.perf_counter()
            time.sleep(0.002)
            self.over.append((time.perf_counter() - t - 0.002) * 1000)

    def stop(self):
        self._stop = True
        self._th.join()
        o = np.array(self.over) if self.over else np.zeros(1)
        return {"p50": round(float(np.median(o)), 2), "p99": round(float(np.percentile(o, 99)), 2),
                "max": round(float(o.max()), 1), "n": len(self.over)}


def cpu_table(rows, hz):
    """[(ready, {stage: cpu s})] -> {phase: {stage: core-s per s of take, ..., total}}."""
    out = {}
    for name, keep in (("learning", lambda r: not r), ("following", lambda r: r)):
        sel = [d for r, d in rows if keep(r)]
        if not sel:
            continue
        secs = len(sel) / hz
        tot: dict = {}
        for d in sel:
            for k, v in d.items():
                tot[k] = tot.get(k, 0.0) + v
        ph = {k: round(v / secs, 4) for k, v in sorted(tot.items())}
        ph["total"] = round(sum(tot.values()) / secs, 4)
        ph["seconds"] = round(secs, 1)
        out[name] = ph
    return out


def stats(v):
    v = np.asarray(v, float)
    if not v.size:
        return None
    return {"median": round(float(np.median(v)), 2), "mean": round(float(v.mean()), 2),
            "p95": round(float(np.percentile(v, 95)), 2), "max": round(float(v.max()), 1), "n": int(v.size)}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video")
    ap.add_argument("--out", required=True)
    ap.add_argument("--frames", type=int, default=None, help="the first N frames only")
    ap.add_argument("--plate", default="auto", help="auto (the take's), take (made of the take: the median of "
                    "150 frames, v1.1's background), none, or a plate .npz")
    ap.add_argument("--pace", choices=("sim", "realtime"), default="sim")
    ap.add_argument("--hz", type=float, default=10.0)
    ap.add_argument("--fps", type=float, default=30.0, help="the clock frames are offered at (container rate)")
    ap.add_argument("--set", dest="sets", action="append", default=[], help="RopeParams key=value")
    ap.add_argument("--busy", action="store_true", help="sim: frames arriving while the worker is busy go by")
    a = ap.parse_args()

    video = Path(a.video)
    meta = json.loads(Path(str(video) + ".meta").read_text())
    xf = InputTransform.from_config(meta.get("config") or {})
    inv = xf.inverse()
    actual_fps = float(meta.get("actual_fps") or a.fps)
    params = parse_set(a.sets)
    sim = a.pace == "sim"
    params.setdefault("search_thread", not sim)

    plate_path = None
    if a.plate == "auto":
        plate_path = plate_for(video, meta.get("started_at", "9999"))
    elif a.plate not in ("none", "take"):
        plate_path = Path(a.plate)
    plate = CleanPlate.load(plate_path) if plate_path else None
    if a.plate == "take":
        cap0 = cv2.VideoCapture(str(video))
        n0 = a.frames or int(cap0.get(cv2.CAP_PROP_FRAME_COUNT))
        cap0.release()
        plate = plate_of_take(video, xf, n0)
        plate_path = "take"

    clock_now = [0.0]
    src = RopeSource(a.hz, clock=(lambda: clock_now[0]) if sim else None, **params)
    if plate is not None:
        src.set_plate(plate.plate, plate.ds, tuple(plate.frame_size))
    probe = None if sim else GilProbe()     # sim: no other thread, so the finder's CPU by stage is its own
    cpu_rows: list = []

    # sim: decoded on this thread only (FFmpeg's own threads would decode ahead while the worker runs and
    # count in its CPU); realtime: as the app
    cap = (cv2.VideoCapture(str(video), cv2.CAP_FFMPEG, [cv2.CAP_PROP_N_THREADS, 1]) if sim
           else cv2.VideoCapture(str(video)))
    w_raw = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h_raw = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    W, H = xf.output_size(w_raw, h_raw)
    n_max = a.frames or int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) or 10 ** 9

    def to_raw(x, y):
        rx, ry = inv.map_point(x + 0.5, y + 0.5, W, H)
        return rx - 0.5, ry - 0.5

    rows, frames, states = [], [], []
    submit_ms, cost_learn, cost_follow = [], [], []
    peak_mem = 0
    busy_until = -1.0
    last_sample = 0
    t_wall = time.time()
    t0_wall = time.perf_counter()
    walls: list = []

    def record(st):
        nonlocal peak_mem
        if st is None or st.frame_number is None:
            return
        frames.append(int(st.frame_number))
        (cost_follow if st.ready else cost_learn).append(st.cost_ms)
        states.append((st.frame_number, st.ready, st.status))
        walls.append((int(st.frame_number), st.ready, st.wall))
        order = {}
        for e in sorted(st.ends, key=lambda e: (e.group, e.theta, e.hidden)):
            order[e.group] = order.get(e.group, 0) + 1
            ex, ey = to_raw(e.x, e.y)
            t = math.radians(e.theta)
            bx, by = to_raw(e.x - 10 * math.cos(t), e.y - 10 * math.sin(t))
            rows.append({"frame": int(st.frame_number), "group": e.group + 1, "anchor": e.anchor + 1,
                         "rope": e.rope_id, "order": order[e.group], "hidden": int(e.hidden),
                         "loaded": int(e.loaded), "fg": round(e.fg, 3),
                         "theta": round(math.degrees(math.atan2(ey - by, ex - bx)), 2), "z": round(e.z, 1),
                         "end_x": round(ex, 1), "end_y": round(ey, 1)})

    i = -1
    try:
        while i + 1 < n_max:
            if not cap.grab():
                break
            i += 1
            if sim:
                now = i / a.fps
                clock_now[0] = now
                if now < busy_until or not src.wants_frame(now):
                    continue
            else:
                lag = t0_wall + i / a.fps - time.perf_counter()
                if lag > 0:
                    time.sleep(lag)
            ok, fr = cap.retrieve()
            if not ok:
                break
            g = xf.apply(fr)
            ts = time.perf_counter()
            taken = src.submit(g, i)
            submit_ms.append((time.perf_counter() - ts) * 1000)
            if sim and taken:
                src.wait_idle()
                st = src.latest()
                if st is not None and st.sample != last_sample:
                    last_sample = st.sample
                    if a.busy:
                        busy_until = now + st.cost_ms / 1000.0
                    record(st)
                    cpu_rows.append((st.ready, dict(src.finder.cpu_sample)))
                peak_mem = max(peak_mem, src.finder.memory_bytes())
            elif not sim:
                st = src.latest()
                if st is not None and st.sample != last_sample:
                    last_sample = st.sample
                    record(st)
                if i % 30 == 0:
                    peak_mem = max(peak_mem, src.finder.memory_bytes())
            if src.error:
                break
        if not sim:
            src.wait_idle(2.0)
            st = src.latest()
            if st is not None and st.sample != last_sample:
                record(st)
    finally:
        wall = time.time() - t_wall
        gil = probe.stop() if probe is not None else None
        ru = resource.getrusage(resource.RUSAGE_SELF)
        f = src.finder
        stats_f = dict(f.stats)
        anchors_t = [(a_["x"], a_["y"], a_["zref"], a_["confirm"]) for a_ in f.anchors]
        src.close()
    if src.error:
        print(f"[rope replay] FAILED: {src.error}", file=sys.stderr)

    out = Path(a.out)
    (out / "learned").mkdir(parents=True, exist_ok=True)
    cols = ["frame", "group", "anchor", "rope", "order", "hidden", "loaded", "fg", "theta", "z", "end_x", "end_y"]
    ready_frame = stats_f.get("ready_frame")
    p_all = dict(vars(RopeParams(**params)), step=3, hz=a.hz, fps=a.fps)
    p_all["gain_range"] = list(p_all["gain_range"])
    anchors = []
    for x, y, zref, confirm in anchors_t:
        rx, ry = to_raw(x, y)
        anchors.append({"x": round(rx, 1), "y": round(ry, 1), "x_frame": round(x, 1), "y_frame": round(y, 1),
                        "zref": round(zref, 1), "kept": True, "confirmed": confirm <= 0})
    log = []
    for e in stats_f.get("anchor_log", []):
        rx, ry = to_raw(e["x"], e["y"])
        log.append(dict(e, x=round(rx, 1), y=round(ry, 1), x_frame=e["x"], y_frame=e["y"],
                        s_take=round(e["frame"] / actual_fps, 1) if e.get("frame") is not None else None))
    base = {"video": str(video), "size": [w_raw, h_raw], "frame_size": [W, H], "transform": xf.to_config(),
            "plate": str(plate_path) if plate_path else None, "params": p_all, "anchors": anchors,
            "anchor_log": log, "ready_frame": ready_frame, "pace": a.pace, "error": src.error,
            "frames_offered": i + 1}
    for sub, keep in (("", lambda fr: True), ("learned", lambda fr: ready_frame is not None and fr >= ready_frame)):
        fl = [fr for fr in frames if keep(fr)]
        rr = [r for r in rows if keep(r["frame"])]
        d = out / sub if sub else out
        with open(d / "ends.csv", "w", newline="") as fh:
            wr = csv.DictWriter(fh, fieldnames=cols)
            wr.writeheader()
            wr.writerows(rr)
        (d / "summary.json").write_text(json.dumps(dict(base, frames_list=fl, frames_read=len(fl),
                                                        first=fl[0] if fl else 0, last=fl[-1] if fl else 0),
                                                   indent=1))
    timing = {
        "cost_ms_following": stats(cost_follow), "cost_ms_learning": stats(cost_learn),
        "search_s": stats_f.get("search_s", []),
        "learning": {"ready_frame": ready_frame,
                     "ready_s_take": round(ready_frame / actual_fps, 1) if ready_frame is not None else None,
                     "ready_s_container": round(ready_frame / a.fps, 1) if ready_frame is not None else None,
                     "actual_fps": actual_fps,
                     "first_anchor_frame": (stats_f.get("anchor_log") or [{}])[0].get("frame")},
        "memory_mb": {"finder_peak": round(peak_mem / 1e6, 1),
                      "process_peak_rss": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1)},
        "over_period": int(sum(c > 1000.0 / a.hz for c in cost_follow + cost_learn)),
        "submit_ms": stats(submit_ms), "gil_probe_ms": gil, "samples": len(frames),
        "wall_s": round(wall, 1), "cv2_threads": cv2.getNumThreads(), "pace": a.pace,
        # sim: the finder's process CPU by stage, core-seconds per second of take (10 samples a second at
        # --hz 10), learning (before ready) and following; the searches' at their adoption
        "cpu_core_s_per_s": cpu_table(cpu_rows, a.hz),
        "search_log": stats_f.get("search_log", []),
        "process_cpu_s": round(ru.ru_utime + ru.ru_stime, 1),
        # the wall the loaded flags were measured against, over the samples once ready; the status kinds
        "wall": {"ready_samples": dict(collections.Counter(w or "none" for _, rd, w in walls if rd)),
                 "first_stream_frame": next((fr for fr, _, w in walls if w == "stream"), None),
                 "first_plate_frame": next((fr for fr, _, w in walls if w == "plate"), None),
                 "status_kinds": dict(collections.Counter(re.sub(r"\d+", "N", st) for _, _, st in states)
                                      .most_common(8))},
    }
    (out / "timing.json").write_text(json.dumps(timing, indent=1))
    print(json.dumps({k: timing[k] for k in ("cost_ms_following", "learning", "memory_mb", "samples", "wall_s",
                                             "wall")}))


if __name__ == "__main__":
    main()
