"""YOLO-World v2 ONNX with a crafted prompt (CPU, research venv), Thomas 29/11.
One class named « person »; its text embedding is either one prompt's or the mean of several prompts' normalised CLIP
ViT-B/32 embeddings (prompt ensembling), re-normalised. The app path is unchanged (one class, class id 0).
usage: source env.sh; cd $D/weights; ../venv/bin/python ../code/export_world_prompt.py <size x|l> <H> <W> <tag> "<prompt>" ["<prompt>" ...]
Writes weights/onnx/world<size>-<tag>_<H>x<W>.onnx and one JSON line (with the prompts) to results/export_onnx.jsonl."""
import os, sys, json, time
os.environ["CUDA_VISIBLE_DEVICES"] = ""
import torch
D = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); W = f"{D}/weights"
size, H, Wd, tag, prompts = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4], sys.argv[5:]
torch.set_num_threads(6)
from ultralytics import YOLOWorld
t = time.time()
m = YOLOWorld(f"{W}/yolov8{size}-worldv2.pt")
m.set_classes(["person"])                                   # one class, named « person », nc = 1
pes = torch.cat([m.model.get_text_pe([p]) for p in prompts], 1)   # (1, n, 512), each L2-normalised by the encoder
pe = pes.mean(1, keepdim=True)
pe = pe / pe.norm(dim=-1, keepdim=True)
m.model.txt_feats = pe
cos = (pes[0] @ pe[0, 0]).tolist()
p = m.export(format="onnx", imgsz=(H, Wd), device="cpu", dynamic=False, simplify=False, half=False, batch=1)
out = f"{W}/onnx/world{size}-{tag}_{H}x{Wd}.onnx"
os.replace(p, out)
rec = {"key": f"world{size}:{tag}", "prompts": prompts, "cos_to_mean": [round(c, 3) for c in cos], "onnx": out,
       "shape": [H, Wd], "s": round(time.time() - t, 1)}
print(json.dumps(rec), flush=True)
open(f"{D}/results/export_onnx.jsonl", "a").write(json.dumps(rec) + "\n")
