"""CPU-only smoke + ONNX 1920x1056 export check, one model per process.
usage: source env.sh; HOME=$D/cache/home (only needed for rfdetr, see env.sh) venv/bin/python code/smoke_cpu.py <key> <image> [imgsz=960]
keys: ul:<file.pt> | yoloe:<file.pt> | world:<file.pt> | rfdetr:<ClassName> | hf:<dir under weights/hf>
Appends one JSON line to results/smoke.jsonl. Rotates a landscape 1824x1260 take frame to portrait (CW) first."""
import os, sys, time, json, traceback
os.environ["CUDA_VISIBLE_DEVICES"] = ""
import cv2, numpy as np, torch
D = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); W = f"{D}/weights"
key, imgpath = sys.argv[1], sys.argv[2]; imgsz = int(sys.argv[3]) if len(sys.argv) > 3 else 960
H_EXP, W_EXP = 1920, 1056
img = cv2.imread(imgpath)
if img.shape[1] > img.shape[0]: img = cv2.rotate(img, cv2.ROTATE_90_CLOCKWISE)
if img.ndim == 2: img = cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
g = cv2.cvtColor(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), cv2.COLOR_GRAY2BGR)  # mono IR as 3-channel grey
rec = {"key": key, "imgsz": imgsz, "frame": os.path.basename(imgpath)}
kind, name = key.split(":", 1); torch.set_num_threads(8)
def stem(n): return os.path.splitext(os.path.basename(n))[0]
onnx_path = f"{W}/onnx/{stem(name)}_{H_EXP}x{W_EXP}.onnx"
try:
    if kind in ("ul", "yoloe", "world"):
        from ultralytics import YOLO, RTDETR, YOLOE, YOLOWorld
        cls = {"ul": RTDETR if name.startswith("rtdetr") else YOLO, "yoloe": YOLOE, "world": YOLOWorld}[kind]
        m = cls(f"{W}/{name}")
        if kind != "ul": m.set_classes(["person"]) if kind == "world" else m.set_classes(["person"], m.get_text_pe(["person"]))
        t = time.time(); r = m.predict(g, imgsz=imgsz, conf=0.25, device="cpu", verbose=False)[0]; rec["cpu_s"] = round(time.time() - t, 2)
        t = time.time(); r = m.predict(g, imgsz=imgsz, conf=0.25, device="cpu", verbose=False)[0]; rec["cpu_s"] = round(time.time() - t, 2)
        cls_ids = r.boxes.cls.int().tolist(); names = r.names
        rec["persons"] = sum(1 for c in cls_ids if names[c] == "person"); rec["boxes_all"] = len(cls_ids)
        def export():
            m2 = cls(f"{W}/{name}")
            if kind != "ul": m2.set_classes(["person"]) if kind == "world" else m2.set_classes(["person"], m2.get_text_pe(["person"]))
            p = m2.export(format="onnx", imgsz=(H_EXP, W_EXP), device="cpu", dynamic=False, simplify=False, half=False, batch=1)
            os.replace(p, onnx_path)
    elif kind == "rfdetr":
        import rfdetr
        m = getattr(rfdetr, name)(device="cpu")
        from PIL import Image
        pil = Image.fromarray(cv2.cvtColor(g, cv2.COLOR_BGR2RGB))
        m.predict(pil, threshold=0.25)
        t = time.time(); d = m.predict(pil, threshold=0.25); rec["cpu_s"] = round(time.time() - t, 2)
        cn = getattr(d, "class_id", np.array([]))
        rec["persons"] = int((cn == 1).sum()); rec["boxes_all"] = len(cn); rec["note"] = "native res %s; class_id 1=person (COCO ids)" % getattr(m.model_config, "resolution", "?")
        def export():
            m.export(output_dir=f"{W}/onnx/rfdetr_{name}", shape=(H_EXP, W_EXP), fp16=False)
    elif kind == "hf":
        from transformers import AutoImageProcessor, AutoModelForObjectDetection
        p = f"{W}/hf/{name}"; proc = AutoImageProcessor.from_pretrained(p); mod = AutoModelForObjectDetection.from_pretrained(p).eval()
        rgb = cv2.cvtColor(g, cv2.COLOR_BGR2RGB)
        inp = proc(images=rgb, return_tensors="pt", size={"height": imgsz, "width": int(imgsz * 1056 / 1920 / 32 + .5) * 32}, do_pad=False)
        with torch.no_grad(): mod(**inp)
        t = time.time()
        with torch.no_grad(): out = mod(**inp)
        rec["cpu_s"] = round(time.time() - t, 2)
        res = proc.post_process_object_detection(out, threshold=0.25, target_sizes=[rgb.shape[:2]])[0]
        pid = [i for i, n in mod.config.id2label.items() if n == "person"][0]
        rec["persons"] = int((res["labels"] == pid).sum()); rec["boxes_all"] = len(res["labels"])
        def export():
            x = torch.zeros(1, 3, H_EXP, W_EXP)
            class Wr(torch.nn.Module):
                def __init__(s, m): super().__init__(); s.m = m
                def forward(s, x): o = s.m(pixel_values=x); return o.logits, o.pred_boxes
            torch.onnx.export(Wr(mod), (x,), onnx_path, input_names=["images"], output_names=["logits", "boxes"], opset_version=17, dynamo=False)
except Exception as e:
    rec["smoke_err"] = repr(e)[-200:]; traceback.print_exc(file=sys.stderr)
if "smoke_err" not in rec and os.environ.get("NO_EXPORT") != "1":
    t = time.time()
    try:
        export(); rec["onnx"] = "ok"
        fs = [os.path.join(dp, f) for dp, _, fn in os.walk(f"{W}/onnx") for f in fn if f.endswith(".onnx") and stem(name) in dp + f or ("rfdetr_" + name) in dp]
        rec["onnx_files"] = fs[:2]
    except Exception as e:
        rec["onnx"] = "FAIL: " + (str(e).strip().splitlines() or [repr(e)])[-1][-220:]
    rec["export_s"] = round(time.time() - t, 1)
print(json.dumps(rec))
os.makedirs(f"{D}/results", exist_ok=True); open(f"{D}/results/smoke.jsonl", "a").write(json.dumps(rec) + "\n")
