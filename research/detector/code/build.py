#!/usr/bin/env python3
"""FP16 / INT8 TensorRT 11 engines from any ONNX, with the app venv's TensorRT 11.3 and ultralytics 8.4.173's own
onnx2engine (the recipe of the show's engines). Two steps, so the GPU lock is held only for the GPU part:

  build.py cast  <in.onnx> --family ul|rfdetr|hfdetr [--frame stem:f]   CPU: ModelOpt AutoCast -> <in>.fp16.onnx
       calibration image = a real façade frame through the app's ROI crop and letterbox at the ONNX's input shape
       (family-normalised), instead of ultralytics' bus.jpg (AutoCast keeps a node FP32 when its range exceeds 512)
  build.py engine <in.fp16.onnx|in.int8.onnx> <out.engine> [--header-from in.onnx]   GPU (run it under flock):
       onnx2engine(quantize=None): TRT 11 is strongly typed, the precision is the ONNX's; an ultralytics ONNX's
       metadata is written as the engine header so ultralytics loads it like its own export
Run with the app venv (source models/_build_night/gpuenv.sh).
"""
import argparse, ast, json, os, sys, time
from pathlib import Path

D = Path("/data/WallDance/tmp_analysis/detector-research")
APP = Path(os.environ.get("WD_APP", D / "code/app-64d4dc7/application"))


def onnx_input(path):
    import onnx
    m = onnx.load(str(path), load_external_data=False)
    i = m.graph.input[0]
    shp = tuple(d.dim_value for d in i.type.tensor_type.shape.dim)
    meta = {}
    for p in m.metadata_props:
        try:
            meta[p.key] = ast.literal_eval(p.value)
        except (ValueError, SyntaxError):
            meta[p.key] = p.value
    return i.name, shp, meta


def calib_tensor(shape_hw, family, frame_spec):
    """The app's ROI crop + letterbox (core.gpu_pipeline, run on CPU tensors) of one frame, as the network sees it."""
    import cv2, numpy as np, torch
    sys.path.insert(0, str(APP / "src"))
    from core.gpu_pipeline import GpuPipeline, GpuPipelineSettings, GpuFrame
    from core.input_transform import InputTransform
    stem, f = frame_spec.split(":")
    project, take = stem.split("__")
    video = Path("/data/WallDance/projects") / project / "recordings" / (take + ".avi")
    meta = json.loads(Path(str(video) + ".meta").read_text())
    cfg = meta["config"]
    cap = cv2.VideoCapture(str(video))
    for _ in range(int(f) + 1):
        ok, fr = cap.read()
    fr = InputTransform.from_config(cfg).apply(fr)
    st = GpuPipelineSettings(roi_enabled=bool(cfg.get("roi_enabled")), roi_x=int(cfg.get("roi_x", 0)),
                             roi_y=int(cfg.get("roi_y", 0)), roi_w=int(cfg.get("roi_w", 0)), roi_h=int(cfg.get("roi_h", 0)))
    pipe = GpuPipeline(st)
    t = torch.from_numpy(fr).permute(2, 0, 1)[None].float().mul_(1 / 255.0).flip(1)
    h, w = fr.shape[:2]
    g = pipe._crop_to_roi(GpuFrame(t), pipe._resolve_roi(w, h))
    x, _ = pipe._prepare_yolo_input(g, shape_hw[0], tuple(shape_hw))
    if family.startswith("rfdetr"):
        m = torch.tensor((0.485, 0.456, 0.406)).view(1, 3, 1, 1); s = torch.tensor((0.229, 0.224, 0.225)).view(1, 3, 1, 1)
        x = (x - m) / s
    return x.numpy().astype(np.float32)


def cmd_cast(a):
    """AutoCast with an ONNX Runtime reference run on the CPU: ONLY at a small input (memory rule of 27/11: RF-DETR M
    at 1920 x 1056 took 15 GB). Writes the FP16 ONNX and, with --map, the node names it kept in FP32."""
    os.environ["CUDA_VISIBLE_DEVICES"] = ""
    import onnx
    from modelopt.onnx import autocast
    from modelopt.onnx.autocast import convert as AC
    name, shp, _ = onnx_input(a.onnx)
    if shp[2] * shp[3] > 800 * 800 and not a.force:
        raise SystemExit(f"refused: ORT reference run at {shp[2]}x{shp[3]} (use cast-static with a small-input map)")
    x = calib_tensor(shp[2:], a.family, a.frame)
    out = a.out or str(Path(a.onnx).with_suffix(".fp16.onnx"))
    seen = {}
    orig_run = AC.NodeClassifier.run

    def run(self, *args, **kw):
        lo, hi = orig_run(self, *args, **kw)
        seen["low"], seen["high"] = list(lo), list(hi)
        return lo, hi
    AC.NodeClassifier.run = run
    t = time.time()
    onnx.save(autocast.convert_to_mixed_precision(a.onnx, low_precision_type="fp16", keep_io_types=True,
                                                  calibration_data={name: x}), out)
    rec = {"cast": a.onnx, "out": out, "shape": shp, "s": round(time.time() - t, 1),
           "fp32_nodes": len(seen.get("high", [])), "fp16_nodes": len(seen.get("low", []))}
    if a.map:
        Path(a.map).write_text(json.dumps({"from": a.onnx, "shape": shp, "high": seen.get("high", [])}, indent=0))
    print(json.dumps(rec), flush=True)


def cmd_int8(a):
    """INT8 Q/DQ with ModelOpt (TRT 11 has no INT8 calibrator), ultralytics' own recipe (calibration 'max', head output
    convs and DFL kept in float), calibrated on CPU ONNX Runtime -- small inputs only (the memory rule of 27/11).
    The GPU stays visible: ModelOpt's INT8 path creates a TensorRT builder (it failed with CUDA hidden, 28/11)."""
    import numpy as np
    from modelopt.onnx.quantization import quantize as mq
    name, shp, _ = onnx_input(a.onnx)
    if shp[2] * shp[3] > 800 * 800:
        raise SystemExit(f"refused: INT8 calibration runs ONNX Runtime at {shp[2]}x{shp[3]} on the CPU")
    X = np.load(a.calib).astype(np.float32)
    if a.n:
        X = X[: a.n]
    t = time.time()
    mq(a.onnx, quantize_mode="int8", calibration_data={name: X}, calibration_method="max", calibration_eps=["cpu"],
       nodes_to_exclude=[r".*\.2/Conv$", r".*/dfl/"] if a.family == "ul" else None, output_path=a.out)
    print(json.dumps({"int8": a.onnx, "out": a.out, "calib": a.calib, "n": int(len(X)), "s": round(time.time() - t, 1)}), flush=True)


def cmd_cast_static(a):
    """FP16 without any ONNX Runtime run (data_max = inf): the nodes the small-input AutoCast kept in FP32 (--map,
    matched by name) stay FP32, plus AutoCast's static rules (initialisers out of FP16 range, unsupported ops)."""
    os.environ["CUDA_VISIBLE_DEVICES"] = ""
    import re
    import numpy as np
    import onnx
    from modelopt.onnx import autocast
    m = json.loads(Path(a.map).read_text()) if a.map else {"high": []}
    names = {n.name for n in onnx.load(a.onnx, load_external_data=False).graph.node}
    hi = [n for n in m["high"] if n in names]
    t = time.time()
    model = autocast.convert_to_mixed_precision(a.onnx, low_precision_type="fp16", keep_io_types=True,
                                                data_max=np.inf,
                                                nodes_to_exclude=["^" + re.escape(n) + "$" for n in hi])
    onnx.save(model, a.out)
    rec = {"cast_static": a.onnx, "out": a.out, "map": a.map, "map_nodes": len(m["high"]), "matched": len(hi),
           "s": round(time.time() - t, 1)}
    print(json.dumps(rec), flush=True)


def cmd_engine(a):
    from ultralytics.utils.export.engine import onnx2engine
    import tensorrt as trt
    src = a.header_from or a.onnx
    _, shp, meta = onnx_input(src)
    header = None
    if a.header_from and meta.get("task"):
        header = {k: v for k, v in meta.items()}
        header["imgsz"] = list(shp[2:])
    t = time.time()
    tmp = a.out + ".part"
    onnx2engine(a.onnx, tmp, workspace=a.workspace, quantize=None, shape=shp, metadata=header)
    os.replace(tmp, a.out)                  # never a half-written engine under its final name
    rec = {"engine": a.out, "from": a.onnx, "shape": shp, "trt": trt.__version__, "header": bool(header),
           "s": round(time.time() - t, 1), "mb": round(os.path.getsize(a.out) / 2**20, 1), "workspace_gb": a.workspace}
    print(json.dumps(rec), flush=True)
    with open(D / "results/engines.jsonl", "a") as fh:
        fh.write(json.dumps(rec) + "\n")


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    c = sp.add_parser("cast"); c.add_argument("onnx"); c.add_argument("--family", required=True)
    c.add_argument("--frame", default="jeudi0809_mur2__slot_6_20261008_215704:4403"); c.add_argument("--out")
    c.add_argument("--map"); c.add_argument("--force", action="store_true")
    s = sp.add_parser("cast-static"); s.add_argument("onnx"); s.add_argument("--map"); s.add_argument("--out", required=True)
    q = sp.add_parser("int8"); q.add_argument("onnx"); q.add_argument("--calib", required=True); q.add_argument("--out", required=True)
    q.add_argument("--family", default="ul"); q.add_argument("--n", type=int, default=0)
    e = sp.add_parser("engine"); e.add_argument("onnx"); e.add_argument("out"); e.add_argument("--header-from"); e.add_argument("--workspace", type=float, default=4.0)
    a = ap.parse_args()
    {"cast": cmd_cast, "cast-static": cmd_cast_static, "int8": cmd_int8, "engine": cmd_engine}[a.cmd](a)


if __name__ == "__main__":
    main()
