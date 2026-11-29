"""ONNX export of one candidate at one static input (CPU, research venv), same recipe as smoke_cpu.py's export.
usage: source env.sh; cd $D/weights; HOME=$RFDETR_HOME (rfdetr only) ../venv/bin/python ../code/export_onnx.py <key> <H> <W>
keys: ul:<file.pt> | yoloe:<file.pt> | world:<file.pt> | rfdetr:<ClassName> | hf:<dir under weights/hf>
Writes weights/onnx/<stem>_<H>x<W>.onnx (rfdetr: weights/onnx/rfdetr_<Class>_<H>x<W>/*.onnx); one JSON line to stdout."""
import os, sys, time, json, glob, shutil
os.environ["CUDA_VISIBLE_DEVICES"] = ""
import torch
D = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); W = f"{D}/weights"
key, H, Wd = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
kind, name = key.split(":", 1); torch.set_num_threads(6)
stem = os.path.splitext(os.path.basename(name))[0]
rec = {"key": key, "shape": [H, Wd]}; t = time.time()
try:
    if kind in ("ul", "yoloe", "world"):
        from ultralytics import YOLO, RTDETR, YOLOE, YOLOWorld
        cls = {"ul": RTDETR if name.startswith("rtdetr") else YOLO, "yoloe": YOLOE, "world": YOLOWorld}[kind]
        m = cls(f"{W}/{name}")
        if kind == "world":
            m.set_classes(["person"])
        elif kind == "yoloe":
            m.set_classes(["person"], m.get_text_pe(["person"]))
        p = m.export(format="onnx", imgsz=(H, Wd), device="cpu", dynamic=False, simplify=False, half=False, batch=1)
        out = f"{W}/onnx/{stem}_{H}x{Wd}.onnx"; os.replace(p, out)
    elif kind == "rfdetr":
        import rfdetr
        m = getattr(rfdetr, name)(device="cpu")
        od = f"{W}/onnx/rfdetr_{name}_{H}x{Wd}"
        m.export(output_dir=od, shape=(H, Wd), fp16=False)
        out = sorted(glob.glob(f"{od}/*.onnx"))[0]
        rec["resolution"] = getattr(m.model_config, "resolution", None)
    elif kind == "hf":
        from transformers import AutoModelForObjectDetection
        mod = AutoModelForObjectDetection.from_pretrained(f"{W}/hf/{name}").eval()
        out = f"{W}/onnx/{stem}_{H}x{Wd}.onnx"

        class Wr(torch.nn.Module):
            def __init__(s, m): super().__init__(); s.m = m
            def forward(s, x): o = s.m(pixel_values=x); return o.logits, o.pred_boxes
        torch.onnx.export(Wr(mod), (torch.zeros(1, 3, H, Wd),), out, input_names=["images"],
                          output_names=["logits", "boxes"], opset_version=17, dynamo=False)
    rec["onnx"] = out
except Exception as e:  # noqa: BLE001
    rec["fail"] = (str(e).strip().splitlines() or [repr(e)])[-1][-300:]
rec["s"] = round(time.time() - t, 1)
print(json.dumps(rec), flush=True)
open(f"{D}/results/export_onnx.jsonl", "a").write(json.dumps(rec) + "\n")
