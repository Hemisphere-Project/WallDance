"""RF-DETR ONNX export check at 1920x1056 (CPU). usage: HOME=$D/cache/home venv/bin/python code/rfdetr_export.py RFDETRMedium ..."""
import os, sys, json, time, traceback
os.environ["CUDA_VISIBLE_DEVICES"] = ""
import rfdetr
D = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for n in sys.argv[1:]:
    rec = {"key": "rfdetr:" + n}; t = time.time()
    try:
        m = getattr(rfdetr, n)(device="cpu")
        p = m.export(output_dir=f"{D}/weights/onnx/rfdetr_{n}", shape=(1920, 1056), fp16=False)
        rec["onnx"] = "ok"; rec["path"] = str(p)
    except Exception as e:
        rec["onnx"] = "FAIL: " + (str(e).strip().splitlines() or [repr(e)])[-1][-250:]
    rec["export_s"] = round(time.time() - t, 1); print(json.dumps(rec), flush=True)
    open(f"{D}/results/rfdetr_export.jsonl", "a").write(json.dumps(rec) + "\n")
