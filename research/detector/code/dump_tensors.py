"""Dump a few app-preprocessed input tensors and a TRT engine's raw outputs (for a PyTorch cross-check in the research venv).
usage: dump_tensors.py <stem> <stack> <shape> <engine> <outdir> [n=4] [every=256]"""
import sys
sys.path.insert(0, "/data/WallDance/tmp_analysis/detector-research/code")
import wdr, cv2, numpy as np, torch
stem, stack, shape, eng, out = sys.argv[1:6]; n = int(sys.argv[6]) if len(sys.argv) > 6 else 4
every = int(sys.argv[7]) if len(sys.argv) > 7 else 256
gpu = wdr.Gpu(chunk_s=280, gap_s=0); gpu.acquire(need_gb=3)
proc, *_ = wdr.build_proc(stem, shape)
e = wdr.TrtEngine(eng)
k = 0
for idx, fr, _ in wdr.segments(stack, wait=False):
    for f, g in zip(idx, fr):
        if f % every: continue
        frame = cv2.cvtColor(np.asarray(g), cv2.COLOR_GRAY2BGR)
        proc._sync_gpu_settings(); yt, _, gt = proc._gpu_pipeline.process(frame, preview_enabled=False)
        np.save(f"{out}/x_{f}.npy", yt.cpu().numpy())
        x = (yt - torch.tensor(wdr.IMNET_MEAN, device="cuda").view(1,3,1,1)) / torch.tensor(wdr.IMNET_STD, device="cuda").view(1,3,1,1)
        o = e(x)
        np.savez(f"{out}/trt_{f}.npz", **{kk: v.float().cpu().numpy() for kk, v in o.items()})
        k += 1
        if k >= n: break
    if k >= n: break
gpu.release(gap=False); print("dumped", k)
