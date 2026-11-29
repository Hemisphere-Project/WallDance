#!/usr/bin/env python3
"""Decode one 08/10 take (or any slot recording) into grey portrait segments on tmpfs, CPU only.

The app's own InputTransform (from the take's .meta config) turns the raw sensor frame portrait; the frames are mono
(B = G = R, checked), so one channel is kept. Segments: <out>/seg_<k>.idx.npy (frame numbers) and seg_<k>.u8.npy
((n, H, W) uint8), written under a temporary name and renamed, then DONE (total count) at the end. With --ahead N the
producer waits while N segments are pending (a consumer deletes them as it goes).

  decode.py <project> <take.avi> --every 8 --out /dev/shm/wdr/<stem>.k8 [--seg 500] [--ahead 0] [--start a --stop b]
Use the app venv's python (its cv2 decodes FFV1 at ~50 fps with 8 threads).
"""
import argparse, json, os, sys, time
from pathlib import Path

D = Path("/data/WallDance/tmp_analysis/detector-research")
APP = Path(os.environ.get("WD_APP", D / "code/app-64d4dc7/application"))
sys.path.insert(0, str(APP / "src"))
import cv2  # noqa: E402
import numpy as np  # noqa: E402
from core.input_transform import InputTransform  # noqa: E402

PROJECTS = Path("/data/WallDance/projects")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("project"); ap.add_argument("take")
    ap.add_argument("--every", type=int, default=1)
    ap.add_argument("--start", type=int, default=0)
    ap.add_argument("--stop", type=int, default=None)
    ap.add_argument("--out", required=True)
    ap.add_argument("--seg", type=int, default=500)
    ap.add_argument("--ahead", type=int, default=0, help="max pending segments (0 = no limit)")
    ap.add_argument("--scenario", default=None, help="tests/scenarios manifest: its pinned config gives the transform")
    a = ap.parse_args()
    video = PROJECTS / a.project / "recordings" / a.take
    meta = json.loads(Path(str(video) + ".meta").read_text())
    if a.scenario:   # a scenario's pinned config (the hangar takes' .meta predate the "config" key)
        cfg = json.loads(Path(a.scenario).read_text()).get("config") or {}
    else:
        cfg = meta.get("config") or {}
    xf = InputTransform.from_config(cfg)
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    (out / "DONE").unlink(missing_ok=True)
    cv2.setNumThreads(8)
    cap = cv2.VideoCapture(str(video))
    i, k, buf, idx, total, t0, checked = 0, 0, [], [], 0, time.time(), 0

    def flush():
        nonlocal k, buf, idx
        if not buf:
            return
        while a.ahead and len(list(out.glob("seg_*.u8.npy"))) >= a.ahead:
            time.sleep(0.5)
        np.save(out / f".seg_{k:05d}.idx.npy", np.array(idx, np.int32))
        np.save(out / f".seg_{k:05d}.u8.npy", np.stack(buf))
        os.rename(out / f".seg_{k:05d}.idx.npy", out / f"seg_{k:05d}.idx.npy")
        os.rename(out / f".seg_{k:05d}.u8.npy", out / f"seg_{k:05d}.u8.npy")
        k += 1; buf, idx = [], []

    while True:
        if a.stop is not None and i >= a.stop:
            break
        ok, f = cap.read()
        if not ok:
            break
        if i >= a.start and (i - a.start) % a.every == 0:
            f = xf.apply(f)
            if checked < 5 or i % 997 == 0:
                if not (np.array_equal(f[..., 0], f[..., 1]) and np.array_equal(f[..., 0], f[..., 2])):
                    raise SystemExit(f"frame {i}: channels differ, not a mono frame")
                checked += 1
            buf.append(np.ascontiguousarray(f[..., 0])); idx.append(i); total += 1
            if len(buf) >= a.seg:
                flush()
        i += 1
    flush()
    cap.release()
    (out / "DONE").write_text(json.dumps({"frames": total, "read": i, "every": a.every, "take": str(video),
                                          "elapsed_s": round(time.time() - t0, 1)}))
    print(f"[decode] {video.name} every {a.every}: {total} frames of {i} in {time.time() - t0:.0f} s", flush=True)


if __name__ == "__main__":
    main()
