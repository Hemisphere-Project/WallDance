"""RF-DETR engine vs RF-DETR's own PyTorch forward on the same app tensors (research venv, GPU, FP32).
usage: HOME=$RFDETR_HOME venv/bin/python code/check_rfdetr_pt.py <Class> <dir of x_*.npy + trt_*.npz>
Prints per frame: the top person scores (sigmoid of logit 1) from PyTorch and from the engine, and the box gap."""
import sys, glob, os
import numpy as np, torch
import rfdetr
cls, d = sys.argv[1], sys.argv[2]
m = getattr(rfdetr, cls)(device="cuda")
net = m.model.model.to("cuda").eval()
mean = torch.tensor((0.485, 0.456, 0.406), device="cuda").view(1, 3, 1, 1)
std = torch.tensor((0.229, 0.224, 0.225), device="cuda").view(1, 3, 1, 1)
worst = 0.0
for xp in sorted(glob.glob(f"{d}/x_*.npy")):
    f = xp.split("_")[-1][:-4]
    x = torch.from_numpy(np.load(xp)).cuda()
    with torch.no_grad():
        o = net((x - mean) / std)
    if isinstance(o, tuple):
        boxes, logits = o[0], o[1]
    else:
        boxes, logits = o["pred_boxes"], o["pred_logits"]
    sp = logits[0, :, 1].sigmoid().cpu().numpy(); bp = boxes[0].cpu().numpy()
    t = np.load(f"{d}/trt_{f}.npz")
    st = 1 / (1 + np.exp(-t["labels"][0, :, 1])); bt = t["dets"][0]
    ip, it = np.argsort(-sp)[:4], np.argsort(-st)[:4]
    gap = float(np.abs(sp[ip[0]] - st[it[0]]))
    worst = max(worst, gap)
    print(f, "pt", np.round(sp[ip], 3).tolist(), "trt", np.round(st[it], 3).tolist(),
          "box0 gap px", np.round(np.abs(bp[ip[0]] - bt[it[0]]) * [1056, 1920, 1056, 1920], 1).tolist(),
          "argmax class pt", int(logits[0, ip[0]].argmax()))
print("worst top-score gap", round(worst, 4))
