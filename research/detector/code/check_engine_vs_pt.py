"""Sanity check: a candidate engine against its PyTorch weights on the same app-preprocessed tensors (GPU, FP16 .pt).
usage: check_engine_vs_pt.py <stem> <stack> <engine> <weights.pt> <shape> [n]"""
import sys, json
sys.path.insert(0, "/data/WallDance/tmp_analysis/detector-research/code")
import wdr, cv2, numpy as np, torch
stem, stack, eng, pt, shape = sys.argv[1:6]; n = int(sys.argv[6]) if len(sys.argv) > 6 else 40
from ultralytics import YOLO
gpu = wdr.Gpu(chunk_s=280, gap_s=0); gpu.acquire(need_gb=3)
proc, *_ = wdr.build_proc(stem, shape)
det = wdr.load_detector("ul:" + eng, proc)
m = YOLO(pt)
k = 0; res = []
for idx, fr, _ in wdr.segments(stack, wait=False):
    for f, g in zip(idx, fr):
        if f % 64: continue
        frame = cv2.cvtColor(np.asarray(g), cv2.COLOR_GRAY2BGR)
        proc._sync_gpu_settings(); yt, _, gt = proc._gpu_pipeline.process(frame, preview_enabled=False)
        a = det(proc, yt)
        r = m(yt, imgsz=tuple(yt.shape[2:]), conf=0.02, iou=0.45, half=True, verbose=False, classes=[0])[0]
        b = r.boxes; pb = torch.cat([b.xyxy, b.conf[:, None]], 1).cpu().numpy() if len(b) else np.zeros((0, 5))
        top_e = sorted(a[:, 4].tolist(), reverse=True)[:3]; top_p = sorted(pb[:, 4].tolist(), reverse=True)[:3]
        res.append((int(f), [round(x, 3) for x in top_e], [round(x, 3) for x in top_p]))
        k += 1
        if k >= n: break
    if k >= n: break
gpu.release(gap=False)
for r in res: print(r)
d = [abs(e[0] - p[0]) for _, e, p in res if e and p]
print("max |top conf engine - pt|", round(max(d), 3) if d else None, "frames", len(res))
