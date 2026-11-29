#!/usr/bin/env python3
"""INT8 calibration tensors: frames from façade recordings OUTSIDE the scored 08/10 takes (mur25m-ceinture-0610, the
06/10 night on another wall), through the app's own preprocessing at the cell's input / enhancement / framing.
Saved as float16 (N, 3, H, W) .npy for ModelOpt's INT8 Q/DQ calibration.

  calib_frames.py --shape 640 --enh off --roi on --every 8 --max 512 --out cache/calib_640_off.npy STEM...
"""
import argparse, json, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import wdr  # noqa: E402
import cv2  # noqa: E402
import numpy as np  # noqa: E402
import torch  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("stems", nargs="+")
    ap.add_argument("--shape", required=True); ap.add_argument("--enh", default="off"); ap.add_argument("--roi", default="on")
    ap.add_argument("--every", type=int, default=8); ap.add_argument("--max", type=int, default=512)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    cv2.setNumThreads(4)
    per = a.max // len(a.stems)
    xs, src = [], []
    gpu = wdr.Gpu(chunk_s=280, gap_s=0)
    for stem in a.stems:
        proc, config, filled, video, meta, xf = wdr.build_proc(stem, a.shape, a.enh, a.roi)
        cap = cv2.VideoCapture(str(video))
        i, n, frames = 0, 0, []
        while n < per:
            ok, f = cap.read()
            if not ok:
                break
            if i % a.every == 0:
                frames.append((i, xf.apply(f))); n += 1
            i += 1
        cap.release()
        gpu.acquire(need_gb=1)
        for i, f in frames:
            proc._sync_gpu_settings()
            yt, _, gt = proc._gpu_pipeline.process(f, preview_enabled=False)
            xs.append(yt[0].half().cpu().numpy()); src.append([stem, i])
        gpu.release(gap=False)
        print(stem, len(frames), "frames", flush=True)
    X = np.stack(xs)
    np.save(a.out, X)
    Path(a.out + ".json").write_text(json.dumps({"shape": list(X.shape), "cell": [a.shape, a.enh, a.roi], "frames": src,
                                                  "app_code": wdr.APP_SHA, "made": time.strftime("%Y-%m-%d %H:%M")}))
    print("saved", a.out, X.shape, flush=True)


if __name__ == "__main__":
    main()
