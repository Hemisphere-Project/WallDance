#!/usr/bin/env python3
"""R4 (walldance#t-064, Thomas 29/11 « ok lets test it »): the centroid through the real pipeline.

Every frame of a take, in order, goes through the app's own FrameProcessor (enhancement, letterbox, network, duplicate
filter, foreground, tracker, identity slots, output) of the rehearsal build frozen at code/app-2588cfa (origin/cordee-r2
on 29/11). Several jobs run on the same decoded stream, each with its own processor:

  real    the pose model's own keypoints (today: keypoint-weighted centroid)
  synth   a research copy for box-only detectors: each person box becomes a canonical 17-point skeleton scaled into
          the box at confidence SYNTH_CONF, whose mean is the box centre. The tracker's keypoint-weighted centroid is
          then the box centre and every skeleton gate sees a well-formed skeleton, so ghost protection rests on the box
          and the foreground (F3 veto, static guard) — the plan's « keypoint gates swapped for box and foreground ».

Rows: R.per_frame_record(details) — the reported tracks and the emitted (identity-slot) stream with slot id, smoothed
centroid and state, scored by r4_score.py against the 08/10 truth. Config: the take's .meta + the build's defaults
(fill_detection_defaults) + the plate the app would have loaded, as cx_replay.py; the job overrides model / input /
enhancement / confidence. GPU lock in chunks (wdr.Gpu), never held while the decoder is behind.

  r4_replay.py --stem S --stack DIR --job "tag|spec|shape|enh|conf|mode" [--job ...] [--out results/r4]
"""
import argparse, json, os, sys, time
from pathlib import Path

D = Path("/data/WallDance/tmp_analysis/detector-research")
os.environ["WD_APP"] = str(D / "code/app-2588cfa/application")
sys.path.insert(0, str(D / "code"))
import wdr  # noqa: E402  (imports the 2588cfa tree's tests/replay.py and src/)
R = wdr.R
import cv2  # noqa: E402
import numpy as np  # noqa: E402

PROJECTS = Path("/data/WallDance/projects")
SYNTH_CONF = 0.9
# COCO-17 in a box (x, y in [0, 1]), a standing figure; shifted below so the mean is the box centre
_CANON = np.array([[.50, .08], [.47, .06], [.53, .06], [.44, .07], [.56, .07], [.38, .22], [.62, .22], [.33, .38],
                   [.67, .38], [.30, .52], [.70, .52], [.42, .55], [.58, .55], [.42, .75], [.58, .75], [.42, .95],
                   [.58, .95]], np.float32)
CANON = _CANON - _CANON.mean(0) + 0.5


def plate_for(project, started_at):
    stamp = started_at.replace("-", "").replace(":", "").replace("T", "_")[:15]
    best = None
    for p in sorted((PROJECTS / project / "plates").glob("plate_*.npz")):
        if p.stem[6:] <= stamp:
            best = p
    return best


class Job:
    def __init__(self, stem, spec_line, outdir):
        tag, spec, shape, enh, conf, mode = spec_line.split("|")
        self.tag, self.spec, self.mode = tag, spec, mode
        project, take = stem.split("__")
        video, meta = wdr.take_meta(stem)
        config = json.loads(json.dumps(meta["config"]))
        config.update(wdr.ENH[enh])
        config["confidence"] = float(conf)
        config.pop("yolo_shape", None)
        shp, imgsz = wdr.parse_shape(shape)
        if imgsz:
            config["yolo_imgsz"] = imgsz
        plate = plate_for(project, meta["started_at"])
        if plate is not None and config.get("fg_enabled", True) and "fg_plate_path" not in config:
            config["fg_plate_path"] = str(plate)
        config, filled = R.fill_detection_defaults(config)
        self.proc = R._build_processor(config, config.get("model", "yolo11x-pose"), int(config.get("yolo_imgsz", 1280)),
                                       load_model=False, use_gpu_path=True, use_trt=False)
        if not self.proc.gpu_path_active:
            raise SystemExit("GPU path not active")
        p = self.proc
        p.settings.use_fp16 = True
        p.settings.yolo_shape = shp
        if imgsz:
            p.settings.imgsz = imgsz
        self.det = wdr._load_detector(spec, p)         # its own engine instance (two PoseRunners must not share one predictor)
        if mode == "synth":
            p._extract_detections = self._synth_extract
        p.tracker.reset()
        self.tnow = [0.0]
        p.set_output_clock(lambda: self.tnow[0])
        self.out = Path(outdir) / tag
        self.out.mkdir(parents=True, exist_ok=True)
        ev = self.out / f"{stem}.events"; ev.mkdir(exist_ok=True)
        for f in ev.glob("tracking_events*.jsonl"):
            f.unlink()
        p.tracker.logger.start_session(str(ev))
        self.jl = open(self.out / f"{stem}.{tag}.jsonl", "w")
        self.info = {"stem": stem, "tag": tag, "spec": spec, "mode": mode, "cell": [shape, enh, conf],
                     "app_code": "2588cfa (origin/cordee-r2, 29/11)", "plate": str(plate) if plate else None,
                     "filled_defaults": filled, "synth_conf": SYNTH_CONF if mode == "synth" else None, "config": config}
        self.n, self.t_proc = 0, 0.0

    def _synth_extract(self, results):
        """box -> canonical skeleton (mean = box centre), confidence SYNTH_CONF; person class only"""
        p = self.proc
        dets = []
        p._last_box_confs = {}
        p._extract_transfer_timing = {}
        for r in results:
            b = r.boxes
            if b is None or len(b) == 0:
                continue
            keep = b.cls == 0
            xyxy = b.xyxy[keep].float().cpu().numpy()
            conf = b.conf[keep].float().cpu().numpy()
            for (x1, y1, x2, y2), c in zip(xyxy, conf):
                w, h = x2 - x1, y2 - y1
                bbox = (x1, y1, w, h)
                kp = (CANON * np.array([w, h], np.float32) + np.array([x1, y1], np.float32)).astype(np.float32)
                p._last_box_confs[p._bbox_conf_key(bbox)] = float(c)
                dets.append((kp, np.full(17, SYNTH_CONF, np.float32), np.array(bbox)))
        return dets

    def run(self, i, frame, t):
        self.tnow[0] = t
        t0 = time.perf_counter()
        tracks, _enh, timing, _lat = self.proc.process(frame, need_preview=False, frame_number=i)
        self.t_proc += time.perf_counter() - t0
        rec = R.per_frame_record(i, i, tracks, True, emitted=getattr(self.proc, "last_emitted", None))
        rec["t"] = round(t, 3)
        self.jl.write(json.dumps(rec, separators=(",", ":")) + "\n")
        self.n += 1

    def close(self, extra):
        self.jl.close()
        self.proc.tracker.logger.close()
        self.info.update(extra, frames=self.n, proc_ms_per_frame=round(1000 * self.t_proc / max(1, self.n), 1))
        (self.out / f"{self.info['stem']}.{self.tag}.info.json").write_text(json.dumps(self.info, indent=1, default=str))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stem", required=True); ap.add_argument("--stack", required=True)
    ap.add_argument("--job", action="append", required=True); ap.add_argument("--out", default=str(D / "results/r4"))
    ap.add_argument("--fps", type=float, default=20.0, help="the uniform output clock (cx_replay's default)")
    ap.add_argument("--delete", action="store_true")
    ap.add_argument("--chunk-s", type=float, default=280); ap.add_argument("--gap-s", type=float, default=30)
    a = ap.parse_args()
    cv2.setNumThreads(4)
    log = lambda *m: print(time.strftime("%H:%M:%S"), *m, flush=True)  # noqa: E731
    gpu = wdr.Gpu(a.chunk_s, a.gap_s, 6.0, log)
    gpu.acquire(need_gb=3)
    jobs = [Job(a.stem, j, a.out) for j in a.job]
    log(f"{a.stem}: {len(jobs)} pipeline(s) built")
    t0, n, expect = time.time(), 0, 0
    for idx, frames, paths in wdr.segments(a.stack, on_wait=lambda: gpu.release(gap=False)):
        for f, g in zip(idx, frames):
            if int(f) != expect:
                raise SystemExit(f"frame {f} out of order (expected {expect}): the pipeline needs every frame")
            expect += 1
            frame = cv2.cvtColor(np.asarray(g), cv2.COLOR_GRAY2BGR)
            if not gpu.held:
                gpu.acquire()
            for j in jobs:
                j.run(int(f), frame, int(f) / a.fps)
            if gpu.due():
                log(f"chunk {gpu.chunks}: {n} frames")
                gpu.release()
            n += 1
        if a.delete:
            for p in paths:
                p.unlink(missing_ok=True)
    gpu.release(gap=False)
    el = time.time() - t0
    for j in jobs:
        j.close({"elapsed_s": round(el, 1), "gpu_chunks": gpu.chunks})
    log(f"{a.stem}: {n} frames x {len(jobs)} pipeline(s) in {el:.0f} s")


if __name__ == "__main__":
    main()
