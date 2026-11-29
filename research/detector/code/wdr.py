#!/usr/bin/env python3
"""Detector research harness (walldance#t-064, R0): any detector's boxes in the truth scorer's replay format.

Every model is fed by THE APP'S OWN preprocessing, imported from the frozen tree code/app-64d4dc7 (git archive of
64d4dc7, the tip of origin/cordee-r2 on 27/11 12:52): tests/replay.py builds the FrameProcessor from the take's .meta
config exactly as the P1 night did, and core.gpu_pipeline.GpuPipeline.process does the upload, the ROI crop, the
enhancement and the letterbox. Only the network call changes:

  ul:<engine>      an ultralytics engine (YOLO / RTDETR object), called through the app's own FrameProcessor._run_yolo
                   (PoseRunner, conf 0.02, iou 0.45, half) -- the path the show runs; person class only.
  trt:<engine>:<family>   a plain TensorRT engine (no ultralytics header needed) and a decoder per family:
                   rfdetr (ImageNet-normalised input, 91 sparse COCO logits, person = 1), hfdetr (D-FINE / RT-DETRv2,
                   [0, 1] input, 80 logits, person = 0), rfdetr_kp (the keypoint preview, 2 logits).
                   DETRs: no NMS, every query's person score >= 0.02 is kept.

Rows: {"frame": f, "low": [[x0, y0, x1, y1, conf, n_kp], ...]} in portrait px (n_kp 0 for a detect-only model), the
format of tmp_analysis/counter-0810/scripts/cx_replay.py; <stem>.<tag>.info.json carries config.confidence (0.15) for
tests/truth_score.py.

GPU courtesy (BRIEF.md, cordee-r2's terms): each chunk of GPU work runs under flock(/tmp/wd-gpu.lock), at most
--chunk-s seconds, then the lock is released for --gap-s seconds; a chunk starts only with >= --min-free-gb free.
"""
from __future__ import annotations

import argparse
import fcntl
import json
import os
import sys
import time
from pathlib import Path

D = Path("/data/WallDance/tmp_analysis/detector-research")
APP = Path(os.environ.get("WD_APP", D / "code/app-64d4dc7/application"))
APP_SHA = APP.parent.name.replace("app-", "")
os.environ.setdefault("WD_ENGINE_DIR", "/data/WallDance/models")
os.environ.setdefault("YOLO_AUTOINSTALL", "0")
sys.path.insert(0, str(APP / "tests"))
import replay as R  # noqa: E402  (puts the frozen src/ on sys.path; no re-exec once gpuenv.sh is sourced)

import cv2  # noqa: E402
import numpy as np  # noqa: E402
import torch  # noqa: E402

PROJECTS = Path("/data/WallDance/projects")
LOW = float(os.environ.get("WDR_LOW", "0.02"))   # the low list floor (P1: 0.02)
LOCK = "/tmp/wd-gpu.lock"
IMNET_MEAN = (0.485, 0.456, 0.406)
IMNET_STD = (0.229, 0.224, 0.225)


# ── GPU courtesy ───────────────────────────────────────────────────────────────────────────────────────────────
class Gpu:
    def __init__(self, chunk_s=290.0, gap_s=30.0, min_free_gb=6.0, log=print):
        self.chunk_s, self.gap_s, self.min_free = chunk_s, gap_s, min_free_gb
        self.fd = open(LOCK, "a+")
        self.held, self.t, self.log = False, 0.0, log
        self.chunks, self.wait_s = 0, 0.0

    def acquire(self, need_gb=0.0):
        """Memory first (polled), then a BLOCKING flock, queued in the kernel like the other sessions' flock(1)
        waiters: a LOCK_NB poll lost every release to them and starved for an hour on 28/11 (12:08-13:01)."""
        import signal
        t0 = time.time()
        while torch.cuda.mem_get_info()[0] / 2**30 < self.min_free + need_gb:
            if time.time() - t0 > 4 * 3600:
                raise SystemExit("GPU memory wait over 4 h")
            time.sleep(5)

        def _timeout(signum, frame):
            raise TimeoutError
        old = signal.signal(signal.SIGALRM, _timeout)
        try:
            while True:
                signal.alarm(3600)
                try:
                    fcntl.flock(self.fd, fcntl.LOCK_EX)
                    break
                except TimeoutError:
                    self.log("GPU lock: still waiting after 1 h")
                    if time.time() - t0 > 4 * 3600:
                        raise SystemExit("GPU lock wait over 4 h")
                finally:
                    signal.alarm(0)
        finally:
            signal.signal(signal.SIGALRM, old)
        self.wait_s += time.time() - t0
        self.t, self.held = time.time(), True
        self.chunks += 1

    def due(self):
        return self.held and time.time() - self.t > self.chunk_s

    def release(self, gap=True):
        if not self.held:
            return
        torch.cuda.synchronize()
        fcntl.flock(self.fd, fcntl.LOCK_UN)
        self.held = False
        if gap and self.gap_s > 0:
            time.sleep(self.gap_s)


# ── config ─────────────────────────────────────────────────────────────────────────────────────────────────────
def take_meta(stem):
    project, take = stem.split("__")
    for ext in (".avi", ".mp4"):
        p = PROJECTS / project / "recordings" / (take + ext)
        if p.exists():
            return p, json.loads(Path(str(p) + ".meta").read_text())
    raise FileNotFoundError(stem)


def parse_shape(s):
    """'1920x1056' -> ((1920, 1056), None); '640' -> (None, 640)."""
    s = str(s).lower()
    if "x" in s:
        h, w = s.split("x")
        return (int(h), int(w)), None
    return None, int(s)


ENH = {
    # the take's own config (on the 08/10 takes: enhancement off)
    "cfg": {},
    "off": {"enhance_enabled": False},
    # the app's CLAHE on Y + gamma, forced (no brightness bypass), with the take's own clip / gamma
    "on": {"enhance_enabled": True, "enhance_force": True, "enhance_lite": False},
    # the app's defaults (core.config) rather than the take's values
    "def": {"enhance_enabled": True, "enhance_force": True, "enhance_lite": False, "clahe_clip": 3.0, "gamma": 1.2},  # core.config CLAHE_CLIP_LIMIT, GAMMA_CORRECTION
    "strong": {"enhance_enabled": True, "enhance_force": True, "enhance_lite": False, "clahe_clip": 4.0, "gamma": 1.5},
}


def build_proc(stem, shape_s, enh="cfg", roi="on", conf_ship=0.15, scenario=None):
    """The app's FrameProcessor (no model) for this take and cell; its GpuPipeline gives the network's input.
    scenario: a tests/scenarios manifest path -> its pinned config (replay.scenario_config), as replay.py runs it."""
    video, meta = take_meta(stem)
    if scenario:
        config = R.scenario_config(json.loads(Path(scenario).read_text()))
    else:
        config = json.loads(json.dumps(meta["config"]))
    shape, imgsz = parse_shape(shape_s)
    config.update(ENH[enh])
    if roi == "off":
        config["roi_enabled"] = False
    config["confidence"] = conf_ship
    config.pop("yolo_shape", None)
    if imgsz:
        config["yolo_imgsz"] = imgsz
    config, filled = R.fill_detection_defaults(config)
    model_name = config.get("model", "yolo11x-pose")
    proc = R._build_processor(config, model_name, int(config.get("yolo_imgsz", 1280)), load_model=False,
                              use_gpu_path=True, use_trt=False)
    if not proc.gpu_path_active:
        raise SystemExit("GPU path not active")
    proc.settings.use_fp16 = True           # as the TRT replay (use_trt=True): half=True on every call
    proc.settings.yolo_shape = shape        # any (h, w), the app's letterbox does not need multiples of 32
    if imgsz:
        proc.settings.imgsz = imgsz
    proc.settings.confidence = LOW          # the low list: the split call of the P1 night, kept whole
    xf = R.input_transform_for(config)
    config["yolo_shape"] = f"{shape[0]}x{shape[1]}" if shape else ""
    return proc, config, filled, video, meta, xf


# ── detectors ──────────────────────────────────────────────────────────────────────────────────────────────────
def engine_header(path):
    with open(path, "rb") as f:
        n = int.from_bytes(f.read(4), "little")
        if 0 < n <= f.seek(0, 2) - 4:
            f.seek(4)
            try:
                return 4 + n, json.loads(f.read(n))
            except ValueError:
                pass
    return 0, {}


class UlDetector:
    """An ultralytics engine called the app's way (FrameProcessor._run_yolo -> PoseRunner)."""
    kind = "ul"

    def __init__(self, path, proc):
        from ultralytics import YOLO, RTDETR
        _, meta = engine_header(path)
        task = meta.get("task", "pose")
        if "rtdetr" in Path(path).name.lower():
            self.model = RTDETR(str(path))
        else:
            self.model = YOLO(str(path), task=task)
        self.task = task
        self.meta = {k: meta.get(k) for k in ("task", "imgsz", "stride", "end2end", "kpt_shape")}
        self.names = meta.get("names") or {}
        self.attach(proc)

    def attach(self, proc):
        proc.model = self.model

    def __call__(self, proc, yt):
        r = proc._run_yolo(yt)[0]
        b = r.boxes
        if b is None or len(b) == 0:
            return np.zeros((0, 6), np.float32)
        keep = b.cls == 0
        xyxy = b.xyxy[keep].float()
        conf = b.conf[keep].float()[:, None]
        if getattr(r, "keypoints", None) is not None and r.keypoints is not None and r.keypoints.data is not None \
                and r.keypoints.data.shape[0] == len(b):
            nk = (r.keypoints.data[keep][:, :, 2] > 0.5).sum(1).float()[:, None]
        else:
            nk = torch.zeros_like(conf)
        return torch.cat([xyxy, conf, nk], 1).cpu().numpy()


_NP2T = {np.float32: torch.float32, np.float16: torch.float16, np.int32: torch.int32, np.int64: torch.int64,
         np.bool_: torch.bool, np.int8: torch.int8, np.uint8: torch.uint8}


class TrtEngine:
    """A static TensorRT engine on torch buffers (TRT 11 named I/O tensors)."""

    def __init__(self, path):
        import tensorrt as trt
        off, self.meta = engine_header(path)
        self.logger = trt.Logger(trt.Logger.WARNING)
        self.rt = trt.Runtime(self.logger)
        with open(path, "rb") as f:
            f.seek(off)
            self.engine = self.rt.deserialize_cuda_engine(f.read())
        if self.engine is None:
            raise RuntimeError(f"cannot deserialize {path}")
        self.ctx = self.engine.create_execution_context()
        self.inputs, self.outputs = {}, {}
        for i in range(self.engine.num_io_tensors):
            n = self.engine.get_tensor_name(i)
            dt = _NP2T[np.dtype(trt.nptype(self.engine.get_tensor_dtype(n))).type]
            shp = tuple(self.ctx.get_tensor_shape(n))
            if any(d < 0 for d in shp):
                raise RuntimeError(f"{path}: dynamic tensor {n} {shp}")
            t = torch.empty(shp, dtype=dt, device="cuda")
            (self.inputs if self.engine.get_tensor_mode(n) == trt.TensorIOMode.INPUT else self.outputs)[n] = t
            self.ctx.set_tensor_address(n, t.data_ptr())
        self.in_name = next(iter(self.inputs))
        self.in_shape = tuple(self.inputs[self.in_name].shape)

    def __call__(self, x):
        self.inputs[self.in_name].copy_(x)
        if not self.ctx.execute_async_v3(torch.cuda.current_stream().cuda_stream):
            raise RuntimeError("TensorRT execute failed")
        return self.outputs


def _cxcywh_norm_to_xyxy(b, w, h):
    cx, cy, bw, bh = b.unbind(-1)
    return torch.stack([(cx - bw / 2) * w, (cy - bh / 2) * h, (cx + bw / 2) * w, (cy + bh / 2) * h], -1)


class TrtDetector:
    kind = "trt"

    def __init__(self, path, family):
        self.eng = TrtEngine(path)
        self.family = family
        self.names = {}
        self.meta = {"family": family, "in_shape": self.eng.in_shape,
                     "outputs": {k: tuple(v.shape) for k, v in self.eng.outputs.items()}}
        dev = "cuda"
        self.mean = torch.tensor(IMNET_MEAN, device=dev).view(1, 3, 1, 1)
        self.std = torch.tensor(IMNET_STD, device=dev).view(1, 3, 1, 1)

    def attach(self, proc):
        pass

    def prep(self, yt):
        return (yt - self.mean) / self.std if self.family.startswith("rfdetr") else yt

    def decode(self, out, h, w):
        o = {k: v.float() for k, v in out.items()}
        if self.family == "rfdetr":
            boxes, logits = o["dets"][0], o["labels"][0]
            score = logits[:, 1].sigmoid()                 # sparse COCO ids: 1 = person
        elif self.family == "rfdetr_kp":
            boxes, logits = o["dets"][0], o["labels"][0]
            score = logits[:, int(os.environ.get("WDR_KP_SLOT", "1"))].sigmoid()
        elif self.family == "hfdetr":
            boxes, logits = o["boxes"][0], o["logits"][0]
            score = logits[:, 0].sigmoid()                 # COCO 80, 0 = person
        else:
            raise ValueError(self.family)
        keep = score >= LOW
        xyxy = _cxcywh_norm_to_xyxy(boxes[keep], w, h)
        s = score[keep]
        order = s.argsort(descending=True)
        return torch.cat([xyxy[order], s[order, None], torch.zeros_like(s[order, None])], 1)

    def __call__(self, proc, yt):
        _, _, h, w = yt.shape
        if tuple(yt.shape) != self.eng.in_shape:
            raise RuntimeError(f"input {tuple(yt.shape)} vs engine {self.eng.in_shape}")
        out = self.eng(self.prep(yt))
        return self.decode(out, h, w).cpu().numpy()


_DET_CACHE = {}


def load_detector(spec, proc):
    """One loaded engine per spec in a process: jobs (cells) that share an engine share it (an ultralytics model's
    predictor is the same for every proc, and each proc's PoseRunner wraps it)."""
    if spec in _DET_CACHE:
        det = _DET_CACHE[spec]
        det.attach(proc)
        return det
    det = _load_detector(spec, proc)
    _DET_CACHE[spec] = det
    return det


def _load_detector(spec, proc):
    kind, rest = spec.split(":", 1)
    if kind == "ul":
        return UlDetector(rest, proc)
    if kind == "trt":
        path, family = rest.rsplit(":", 1)
        return TrtDetector(path, family)
    raise ValueError(spec)


def to_portrait(a, gt):
    """Network-input px -> portrait frame px (the inverse of the app's letterbox and ROI crop)."""
    lb, roi = gt["letterbox"], gt["roi"]
    s = float(lb["scale"]) or 1.0
    a = a.copy()
    a[:, [0, 2]] = (a[:, [0, 2]] - float(lb["pad_x"])) / s + float(roi.get("x", 0))
    a[:, [1, 3]] = (a[:, [1, 3]] - float(lb["pad_y"])) / s + float(roi.get("y", 0))
    return a


def low_list(a):
    return [[round(float(v), 1) for v in r[:4]] + [round(float(r[4]), 3), int(r[5])] for r in a]


# ── jobs ───────────────────────────────────────────────────────────────────────────────────────────────────────
class Job:
    """One (model, cell) on one take: its own FrameProcessor (its own GpuPipeline settings) and its own output."""

    def __init__(self, stem, tag, spec, shape, enh, roi, outdir, resume=False, name=None, scenario=None):
        self.stem, self.tag, self.spec = stem, tag, spec
        self.name = name or stem
        self.proc, self.config, self.filled, self.video, self.meta, self.xf = build_proc(stem, shape, enh, roi,
                                                                                         scenario=scenario)
        self.cell = {"shape": shape, "enh": enh, "roi": roi, "scenario": scenario}
        self.det = None
        self.out = Path(outdir) / tag
        self.out.mkdir(parents=True, exist_ok=True)
        self.jl_path = self.out / f"{self.name}.{tag}.jsonl"
        self.done = set()
        if resume and self.jl_path.exists():
            for line in open(self.jl_path):
                try:
                    self.done.add(json.loads(line)["frame"])
                except ValueError:
                    break
        self.jl = None
        self.n = 0
        self.t_net = 0.0
        self.resume = resume

    def load(self):
        self.det = load_detector(self.spec, self.proc)
        self.jl = open(self.jl_path, "a" if self.resume else "w")

    def run(self, f, frame):
        if f in self.done:
            return
        p = self.proc
        p._sync_gpu_settings()
        yt, _, gt = p._gpu_pipeline.process(frame, preview_enabled=False)
        a = self.det(p, yt)
        a = to_portrait(a, gt) if len(a) else a
        self.jl.write(json.dumps({"frame": int(f), "low": low_list(a)}, separators=(",", ":")) + "\n")
        self.n += 1
        if self.n == 1:
            self.first_gt = {"letterbox": gt["letterbox"], "roi": gt["roi"], "enhance_active": gt.get("enhance_active"),
                             "tensor": list(yt.shape)}

    def close(self, extra=None):
        if self.jl:
            self.jl.close()
        info = {"stem": self.stem, "tag": self.tag, "spec": self.spec, "cell": self.cell, "app_code": APP_SHA,
                "app_tree": str(APP), "low_conf": LOW, "frames_done": self.n, "filled_defaults": self.filled,
                "det_meta": getattr(self.det, "meta", None), "first": getattr(self, "first_gt", None),
                "config": self.config}
        if extra:
            info.update(extra)
        (self.out / f"{self.name}.{self.tag}.info.json").write_text(json.dumps(info, indent=1, default=str))


def segments(stack, wait=True, on_wait=None):
    """Yield (idx, frames, paths) per segment, in order, waiting for the producer until DONE (on_wait() is called
    before each wait: the GPU lock is never held while the CPU decoder is behind)."""
    stack = Path(stack)
    k = 0
    while True:
        u8 = stack / f"seg_{k:05d}.u8.npy"
        ix = stack / f"seg_{k:05d}.idx.npy"
        if u8.exists() and ix.exists():
            yield np.load(ix), np.load(u8, mmap_mode="r"), (u8, ix)
            k += 1
            continue
        if (stack / "DONE").exists():
            if not u8.exists():
                return
        if not wait:
            return
        if on_wait is not None:
            on_wait()
        time.sleep(1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stem", required=True)
    ap.add_argument("--stack", required=True, help="dir of decode.py segments")
    ap.add_argument("--job", action="append", required=True, help="tag|spec|shape|enh|roi")
    ap.add_argument("--out", default=str(D / "results/runs"))
    ap.add_argument("--every", type=int, default=1, help="keep frames with f %% every == 0 (stack may be denser)")
    ap.add_argument("--max", type=int, default=None)
    ap.add_argument("--delete", action="store_true", help="delete each segment once every job ran it")
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--chunk-s", type=float, default=290)
    ap.add_argument("--gap-s", type=float, default=30)
    ap.add_argument("--min-free-gb", type=float, default=6.0)
    ap.add_argument("--name", default=None, help="output file stem (default: the take's stem)")
    ap.add_argument("--scenario", default=None, help="tests/scenarios manifest: use its pinned config")
    ap.add_argument("--range", default=None, help="a:b, keep frames a <= f < b")
    a = ap.parse_args()

    cv2.setNumThreads(4)
    log = lambda *m: print(time.strftime("%H:%M:%S"), *m, flush=True)  # noqa: E731
    gpu = Gpu(a.chunk_s, a.gap_s, a.min_free_gb, log)
    jobs = []
    for js in a.job:
        tag, spec, shape, enh, roi = js.split("|")
        jobs.append(Job(a.stem, tag, spec, shape, enh, roi, a.out, a.resume, a.name, a.scenario))
    lo, hi = (int(x) for x in a.range.split(":")) if a.range else (0, 1 << 30)
    need = sum(Path(sp.split(":")[1]).stat().st_size for sp in {j.spec for j in jobs}) / 2**30 * 2.0
    gpu.acquire(need_gb=need)
    for j in jobs:
        j.load()
    log(f"{a.stem}: {len(jobs)} job(s) loaded, {torch.cuda.memory_allocated() / 2**30:.1f} GB allocated by torch, "
        f"{torch.cuda.mem_get_info()[0] / 2**30:.1f} GB free")
    t0, n = time.time(), 0
    for idx, frames, paths in segments(a.stack, on_wait=lambda: gpu.release(gap=False)):
        for f, g in zip(idx, frames):
            if a.max is not None and n >= a.max:
                break
            if int(f) % a.every or not lo <= int(f) < hi:
                continue
            frame = cv2.cvtColor(np.asarray(g), cv2.COLOR_GRAY2BGR)
            for j in jobs:
                if not gpu.held:
                    gpu.acquire()
                j.run(int(f), frame)
                if gpu.due():
                    log(f"chunk {gpu.chunks}: {n} frames, releasing the lock for {a.gap_s:.0f} s")
                    gpu.release()
            n += 1
        if a.delete:
            for p in paths:
                p.unlink(missing_ok=True)
        if a.max is not None and n >= a.max:
            break
    gpu.release(gap=False)
    el = time.time() - t0
    for j in jobs:
        j.close({"elapsed_s": round(el, 1), "gpu_chunks": gpu.chunks, "lock_wait_s": round(gpu.wait_s, 1)})
    log(f"{a.stem}: {n} frames x {len(jobs)} job(s) in {el:.0f} s ({gpu.chunks} chunks, lock wait {gpu.wait_s:.0f} s)")


if __name__ == "__main__":
    main()
