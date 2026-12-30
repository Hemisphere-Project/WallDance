#!/usr/bin/env python3
"""Replay the 12/12 show build (cordee-r2 16482ee, `git archive` in build1212/) on one 08/10 take and write
its emitted stream (the identity-slot points sent to TouchDesigner) in the rope finder's run format, so
score_ropes.py scores the app and the ropes the same way (walldance#t-087, step A).

Settings: the take's own .meta config (the detection settings Calibrate chose that evening, the plate the
app had loaded), then the show's identity layer of 11-12/12: Stable IDs on, « Max dancers » = the take's
known N with exact N on (the code default), Markers on, Stability 1.25.

  replay1212.py <take.avi> <out dir> --n N [--frames K] [--set KEY=VALUE ...]

Writes <out>/ends.csv (frame, rope = slot id, loaded, theta, end_x, end_y in raw px), <out>/summary.json and
<out>/timeline.json (the replay's own rows).
"""
import argparse
import csv
import json
import os
import sys
import time
from pathlib import Path

CODE = Path(__file__).resolve().parent / "build1212" / "application"
os.environ.setdefault("WD_ENGINE_DIR", "/data/WallDance/models")
sys.path.insert(0, str(CODE / "tests"))
import replay as R  # noqa: E402  (re-execs once with the venv's CUDA libs)
import core.config_schema as config_schema  # noqa: E402

PROJECTS = Path("/data/WallDance/projects")


def plate_for(project: str, started_at: str):
    """The plate the app had loaded when the take started (counter-0810's rule): the newest
    plates/plate_<stamp>.npz before the take's start."""
    stamp = started_at.replace("-", "").replace(":", "").replace("T", "_")[:15]
    best = None
    for p in sorted((PROJECTS / project / "plates").glob("plate_*.npz")):
        if p.stem[6:] <= stamp:
            best = p
    return best


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("video")
    ap.add_argument("out")
    ap.add_argument("--n", type=int, required=True, help="the take's known number of dancers")
    ap.add_argument("--frames", type=int, default=None)
    ap.add_argument("--set", dest="sets", action="append", default=[])
    a = ap.parse_args()

    video = Path(a.video)
    meta = json.loads(Path(str(video) + ".meta").read_text())
    project = video.parent.parent.name
    config = config_schema.flatten(meta["config"])
    config.update(identity_slots_enabled=True, max_dancers=a.n, marker_source=True, stability=1.25)
    plate = plate_for(project, meta["started_at"])
    if plate is not None:
        config["fg_plate_path"] = str(plate)
        config["marker_plate_path"] = str(plate)
    R.apply_overrides(config, a.sets)
    config, filled = R.fill_detection_defaults(config)
    model, imgsz = config["model"], int(config["yolo_imgsz"])
    fps = R._stream_fps(None, video)
    print(f"[1212] {video.name}: {model}@{imgsz} conf={config['confidence']} plate={plate.name if plate else None} "
          f"n={a.n} fps={fps} filled={filled}", file=sys.stderr)

    t0 = time.time()
    summ = R.replay_recording(str(video), config, model_name=model, imgsz=imgsz, max_frames=a.frames,
                              track_details=True, use_gpu_path=True, use_trt=True, fps=fps)
    dt = time.time() - t0
    rows = summ.get("per_frame") or summ.get("timeline") or []
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "timeline.json").write_text(json.dumps(rows))
    w_raw, h_raw = meta["size"] if "size" in meta else (None, None)
    rot = int(config.get("input_rotation", 0))
    with open(out / "ends.csv", "w", newline="") as fh:
        wr = csv.writer(fh)
        wr.writerow(["frame", "rope", "loaded", "theta", "end_x", "end_y", "copy"])
        for r in rows:
            em = r.get("emitted") or {}
            seen = []
            for t in em.get("tracks", []):
                px, py = t["centroid"]          # portrait px (the app's rotated frame)
                copy = any(abs(px - qx) < 1e-6 and abs(py - qy) < 1e-6 for qx, qy in seen)
                seen.append((px, py))
                if rot == 270:  # portrait (px, py) = (y, w_raw - 1 - x)
                    x, y = w_raw - 1 - py, px
                else:           # 90: portrait (px, py) = (h_raw - 1 - y, x)
                    x, y = py, h_raw - 1 - px
                wr.writerow([r["frame"], t["id"], 1, 0.0, round(x, 2), round(y, 2), int(copy)])
    frames = [int(r["frame"]) for r in rows]
    (out / "summary.json").write_text(json.dumps({
        "video": str(video), "size": [w_raw, h_raw], "rotation": rot, "model": model, "imgsz": imgsz,
        "plate": str(plate) if plate else None, "n": a.n, "frames_list": frames,
        "first": min(frames) if frames else 0, "last": max(frames) if frames else 0,
        "params": {"step": 1}, "wall_s": round(dt, 1), "build": "16482ee"}, indent=1))
    print(f"[1212] {len(rows)} frames in {dt:.0f} s -> {out}", file=sys.stderr)


if __name__ == "__main__":
    main()
