#!/usr/bin/env python3
"""TensorRT timings at batch 1, as the app runs (walldance#t-064). Two times per lead, p50 / p95 over >= 500 frames
after a warmup:
  engine    the engine alone on a resident input (TrtEngine.execute_async_v3 + sync), header skipped for ul engines;
  pipeline  a real decoded frame (numpy, portrait) -> the app's GpuPipeline.process (upload, ROI, enhancement,
            letterbox) -> the network call the harness scores (ul: FrameProcessor._run_yolo at the shipped 0.15, NMS
            included; trt: engine + DETR decode) -> boxes on the host.
Run under the GPU lock with no other WallDance process on the card (worker.py aside, noted).

  timing.py --stem S --stack DIR --lead "tag|spec|shape|enh|roi" [--lead ...] [--n 600] [--warm 60]
"""
import argparse, json, os, subprocess, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import wdr  # noqa: E402
import cv2  # noqa: E402
import numpy as np  # noqa: E402
import torch  # noqa: E402


def pct(v):
    v = np.asarray(v)
    return {"p50": round(float(np.percentile(v, 50)), 2), "p95": round(float(np.percentile(v, 95)), 2),
            "mean": round(float(v.mean()), 2), "n": int(len(v))}


def gpu_others():
    out = subprocess.run(["nvidia-smi", "--query-compute-apps=pid,process_name,used_memory", "--format=csv,noheader"],
                         capture_output=True, text=True).stdout.strip().splitlines()
    me = str(os.getpid())
    return [l for l in out if not l.startswith(me + ",")]


def time_engine(path, n, warm):
    eng = wdr.TrtEngine(path)
    x = torch.rand(eng.in_shape, device="cuda")
    for _ in range(warm):
        eng(x)
    torch.cuda.synchronize()
    ts = []
    for _ in range(n):
        t = time.perf_counter()
        eng(x)
        torch.cuda.synchronize()
        ts.append((time.perf_counter() - t) * 1000)
    del eng
    torch.cuda.empty_cache()
    return pct(ts)


def time_pipeline(stem, lead, frames, n, warm):
    tag, spec, shape, enh, roi, *rest = lead.split("|")
    conf = float(rest[0]) if rest else 0.15    # the lead's operating confidence (NMS cost depends on it)
    proc, config, *_ = wdr.build_proc(stem, shape, enh, roi)
    det = wdr.load_detector(spec, proc)
    if det.kind == "ul":
        proc.settings.confidence = conf
    ts = []
    k = 0
    for i in range(warm + n):
        g = frames[k % len(frames)]; k += 1
        frame = cv2.cvtColor(np.asarray(g), cv2.COLOR_GRAY2BGR)
        torch.cuda.synchronize()
        t = time.perf_counter()
        proc._sync_gpu_settings()
        yt, _, gt = proc._gpu_pipeline.process(frame, preview_enabled=False)
        a = det(proc, yt)
        if len(a):
            a = wdr.to_portrait(a, gt)
        torch.cuda.synchronize()
        if i >= warm:
            ts.append((time.perf_counter() - t) * 1000)
    del det, proc
    wdr._DET_CACHE.clear()        # one engine in memory at a time (the harness cache would keep every lead's)
    import gc; gc.collect()
    torch.cuda.empty_cache()
    return pct(ts)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stem", required=True); ap.add_argument("--stack", required=True)
    ap.add_argument("--lead", action="append", required=True)
    ap.add_argument("--n", type=int, default=600); ap.add_argument("--warm", type=int, default=60)
    ap.add_argument("--out", default=str(wdr.D / "results/timings.jsonl"))
    ap.add_argument("--repeat", type=int, default=1, help="interleave the leads this many rounds")
    ap.add_argument("--hold-s", type=float, default=200, help="release the lock once a hold passes this")
    a = ap.parse_args()
    cv2.setNumThreads(4)
    frames = []
    for idx, fr, _ in wdr.segments(a.stack, wait=False):
        frames.extend(fr[i] for i in range(len(fr)))
        if len(frames) >= a.n:
            break
    frames = [np.array(f) for f in frames[: a.n]]
    gpu = wdr.Gpu(chunk_s=a.hold_s, gap_s=0)
    for rnd in range(a.repeat):
        for lead in a.lead:
            tag, spec = lead.split("|")[:2]
            path = spec.split(":")[1]
            # the lock is held for a group of leads, released once a hold passes hold_s (< the 5 min hold rule)
            if gpu.held and gpu.due():
                gpu.release(gap=False)
            if not gpu.held:
                gpu.acquire(need_gb=2 * Path(path).stat().st_size / 2**30)
            others = gpu_others()
            t0 = time.time()
            rec = {"tag": tag, "lead": lead, "round": rnd, "stem": a.stem, "app_code": wdr.APP_SHA,
                   "when": time.strftime("%Y-%m-%d %H:%M:%S"), "gpu_others": others,
                   "engine": time_engine(path, a.n, a.warm), "pipeline": time_pipeline(a.stem, lead, frames, a.n, a.warm)}
            rec["s"] = round(time.time() - t0, 1)
            print(json.dumps(rec), flush=True)
            with open(a.out, "a") as fh:
                fh.write(json.dumps(rec) + "\n")
    gpu.release(gap=False)


if __name__ == "__main__":
    main()
