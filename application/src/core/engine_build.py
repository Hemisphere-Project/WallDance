"""The dynamic TensorRT engine: one engine per model for every network input inside its profile (#t-070, E2).

A static engine runs one input: ``<model>_1536.engine`` the 1536 square, ``<model>_1920x1056.engine`` that rectangle
(height x width). An input fitted to the working zone would need one engine per zone and per model, each 5 to 10
minutes to build on the laptop. The dynamic engine ``<model>_dyn.engine`` runs any input whose height and width lie
inside its optimisation profile (by default 640 x 640 to 1920 x 1920, tuned for 1792 x 992, the façade's zone at
scale 1.0) -- measured on mgr-ran (fit1, 29/11): detections identical to the static engines' (99.7 % of the frames
the same box count), the engine about 6 % slower than a static engine without a CUDA graph (the laptop's ultralytics
8.4.63 never captures one) and 12 % slower than one with it, 420 to 510 MiB less GPU memory, 59 MB on disk.

Beside it, its sidecar ``<model>_dyn.json``: the profile (min / opt / max, each "<height>x<width>"), the precision,
the TensorRT / ultralytics / torch / ModelOpt versions that built it and the ONNX's sha256. ``core.model_manager.
engine_for`` reads the sidecar (never TensorRT) to know which inputs the engine serves; an engine is built on the
machine that runs it, and a sidecar naming another TensorRT version is not served.

How it is built (``build_dynamic_engine``; ``extra/build_engines --dynamic``):
  1. ultralytics' own ONNX export with dynamic axes (batch, height, width), FP32, simplified, at the profile's opt
     shape, from a copy of ``<model>.pt`` in a scratch folder (the export writes beside the weights);
  2. FP16. TensorRT 11 is strongly typed only -- no FP16 builder flag -- so the precision goes into the ONNX: NVIDIA
     ModelOpt AutoCast to FP16 mixed precision, inputs and outputs kept FP32, calibrated on ultralytics' bus.jpg at
     the opt shape: what ultralytics 8.4.173's own engine export does (8.4.63 calibrates on random data). On
     TensorRT 10 the FP16 builder flag instead;
  3. the TensorRT Python API: the ONNX parsed, ONE explicit optimisation profile (batch 1), serialized;
  4. the file: ultralytics' metadata header (4-byte length + JSON, the keys of the ONNX's own metadata) then the
     engine -- what ``YOLO('<model>_dyn.engine')`` reads (task, stride, names, kpt_shape...) -- written to a temporary
     name and moved in place, then the sidecar; the engine is read back and its profile checked.
No ultralytics function is patched (fit1 had to patch ``onnx2engine``'s profile lines to get these shapes).

Pure helpers at import (no torch, no TensorRT): the names, the profile, the sidecar.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
import shutil
import sys
import tempfile
import time
from dataclasses import dataclass
from datetime import datetime
from typing import Callable, Optional, Tuple

STRIDE = 32
DYN_TAG = "dyn"
SIDECAR_FORMAT = 1
# The ONNX opset of the export, fixed so that both stacks build from the same graph: 18 is what ultralytics 8.4.173
# picks for torch >= 2.4 (8.4.63 would pick 20); ONNX Runtime's CUDA kernels -- which AutoCast's calibration may use --
# cover every node at 18, and TensorRT 10 / 11 parse it.
ONNX_OPSET = 18

HW = Tuple[int, int]   # (height, width), the order of the app's yolo_shape and of the engine file names


def base_name(model: str) -> str:
    """``yolo11l-pose.pt`` / ``yolo11l-pose`` -> ``yolo11l-pose``."""
    base = os.path.basename(str(model))
    for ext in (".pt", ".engine", ".onnx", ".json"):
        if base.endswith(ext):
            base = base[: -len(ext)]
    return base


def dyn_engine_name(model: str) -> str:
    return f"{base_name(model)}_{DYN_TAG}.engine"


def dyn_sidecar_name(model: str) -> str:
    return f"{base_name(model)}_{DYN_TAG}.json"


def hw_str(hw: HW) -> str:
    """(1792, 992) -> "1792x992" (height x width)."""
    return f"{int(hw[0])}x{int(hw[1])}"


def parse_hw(value) -> HW:
    """``"1792x992"`` / ``[1792, 992]`` / ``1536`` -> (height, width), each a positive multiple of 32."""
    if isinstance(value, int):
        parts = [value, value]
    elif isinstance(value, str):
        parts = value.lower().replace("×", "x").replace(" ", "").split("x")
        if len(parts) == 1:
            parts = parts * 2
    else:
        parts = list(value)
    if len(parts) != 2:
        raise ValueError(f"{value!r}: expected '<height>x<width>'")
    try:
        h, w = int(parts[0]), int(parts[1])
    except (TypeError, ValueError):
        raise ValueError(f"{value!r}: height and width must be integers") from None
    if h <= 0 or w <= 0 or h % STRIDE or w % STRIDE:
        raise ValueError(f"{value!r}: height and width must be positive multiples of {STRIDE}")
    return (h, w)


@dataclass(frozen=True)
class Profile:
    """A TensorRT optimisation profile for the network input, each shape (height, width); batch 1, 3 channels."""
    min: HW
    opt: HW
    max: HW

    def __post_init__(self):
        for name in ("min", "opt", "max"):
            parse_hw(getattr(self, name))
        if not all(self.min[i] <= self.opt[i] <= self.max[i] for i in (0, 1)):
            raise ValueError(f"profile {self.describe()}: needs min <= opt <= max on each side")

    def contains(self, h: int, w: int) -> bool:
        return self.min[0] <= h <= self.max[0] and self.min[1] <= w <= self.max[1]

    def describe(self) -> str:
        """``640x640 to 1920x1920``."""
        return f"{hw_str(self.min)} to {hw_str(self.max)}"

    def as_dict(self) -> dict:
        return {"min": hw_str(self.min), "opt": hw_str(self.opt), "max": hw_str(self.max)}

    @classmethod
    def from_dict(cls, d: dict) -> "Profile":
        return cls(parse_hw(d["min"]), parse_hw(d["opt"]), parse_hw(d["max"]))


# min 640 x 640: the smallest square preset; max 1920 x 1920: the largest square preset (and the 1920 x 1056 of the
# façade's best); opt 1792 x 992: the façade's zone (965 x 1771 at the network) at scale 1.0, where TensorRT tunes
# its kernels. fit-f's fitted input stays inside 640..1920 on each side.
DEFAULT_PROFILE = Profile(min=(640, 640), opt=(1792, 992), max=(1920, 1920))


def read_sidecar(path: str) -> Optional[dict]:
    """The sidecar, its ``profile`` parsed into a Profile; None when missing, unreadable or invalid."""
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        data["profile"] = Profile.from_dict(data["profile"])
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return data


def _sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _onnx_metadata(onnx_path: str) -> dict:
    """ultralytics' metadata as its own engine export writes it: the ONNX's metadata props (strings) with the
    structured keys parsed back (ultralytics' AutoBackend reads either form)."""
    import onnx
    model = onnx.load(onnx_path, load_external_data=False)
    meta = {p.key: p.value for p in model.metadata_props}
    for k, v in list(meta.items()):
        if k in ("stride", "batch", "channels"):
            try:
                meta[k] = int(v)
            except ValueError:
                pass
        elif k in ("imgsz", "names", "kpt_shape", "kpt_names", "args", "end2end"):
            try:
                meta[k] = ast.literal_eval(v)
            except (ValueError, SyntaxError):
                pass
    if not meta.get("task"):
        raise RuntimeError(f"{onnx_path}: no ultralytics metadata (task) in the ONNX")
    return meta


def _calibration_image(hw: HW):
    """ultralytics' bus.jpg at (height, width), RGB CHW float32 in [0, 1], batch 1 -- as 8.4.173's FP16 AutoCast."""
    import cv2
    import numpy as np
    from ultralytics.utils import ASSETS
    img = cv2.imread(str(os.path.join(str(ASSETS), "bus.jpg")))
    if img is None:
        raise RuntimeError("ultralytics' bus.jpg not found (calibration image for the FP16 conversion)")
    im = cv2.resize(img, (hw[1], hw[0]))[..., ::-1].transpose(2, 0, 1)
    return np.ascontiguousarray(im[None].astype(np.float32) / 255.0)


def _fp16_onnx(onnx_path: str, hw: HW, out_path: str) -> str:
    """TensorRT 11: FP16 mixed precision baked into the ONNX by ModelOpt AutoCast, I/O kept FP32."""
    import onnx
    from modelopt.onnx import autocast
    name = onnx.load(onnx_path, load_external_data=False).graph.input[0].name
    model = autocast.convert_to_mixed_precision(onnx_path, low_precision_type="fp16", keep_io_types=True,
                                                calibration_data={name: _calibration_image(hw)})
    onnx.save(model, out_path)
    return out_path


def _build_serialized(onnx_path: str, profile: Profile, *, fp16_flag: bool, log: Callable[[str], None]) -> bytes:
    """Parse the ONNX and build the engine with ONE explicit optimisation profile (batch 1)."""
    import tensorrt as trt
    logger = trt.Logger(trt.Logger.WARNING)
    builder = trt.Builder(logger)
    major = int(trt.__version__.split(".", 1)[0])
    # explicit batch is the only mode from TensorRT 10 (the flag is gone in 11); 11 is strongly typed by default
    flags = 0 if major >= 10 else (1 << int(trt.NetworkDefinitionCreationFlag.EXPLICIT_BATCH))
    network = builder.create_network(flags)
    parser = trt.OnnxParser(network, logger)
    if not parser.parse_from_file(onnx_path):
        errors = "; ".join(str(parser.get_error(i)) for i in range(parser.num_errors))
        raise RuntimeError(f"TensorRT could not parse {os.path.basename(onnx_path)}: {errors}")
    if network.num_inputs != 1:
        raise RuntimeError(f"expected one network input, found {network.num_inputs}")
    inp = network.get_input(0)
    dims = tuple(inp.shape)
    if len(dims) != 4 or dims[2] != -1 or dims[3] != -1:
        raise RuntimeError(f"input {inp.name} {dims}: height and width are not dynamic (export with dynamic=True)")
    ch = dims[1] if dims[1] > 0 else 3
    config = builder.create_builder_config()
    if fp16_flag:
        config.set_flag(trt.BuilderFlag.FP16)
    prof = builder.create_optimization_profile()
    prof.set_shape(inp.name, min=(1, ch, *profile.min), opt=(1, ch, *profile.opt), max=(1, ch, *profile.max))
    config.add_optimization_profile(prof)
    log(f"TensorRT {trt.__version__}: building, input {inp.name} {dims}, profile {profile.as_dict()} "
        f"({'FP16 builder flag' if fp16_flag else 'precision from the ONNX'})")
    serialized = builder.build_serialized_network(network, config)
    if serialized is None:
        raise RuntimeError("TensorRT engine build failed (see the TensorRT messages above)")
    return bytes(serialized)


def _check_engine(path: str, profile: Profile) -> None:
    """Read the written file back as ultralytics does (header, then the engine) and check the profile."""
    import tensorrt as trt
    with open(path, "rb") as fh:
        n = int.from_bytes(fh.read(4), byteorder="little")
        json.loads(fh.read(n).decode("utf-8"))
        blob = fh.read()
    runtime = trt.Runtime(trt.Logger(trt.Logger.WARNING))
    engine = runtime.deserialize_cuda_engine(blob)
    if engine is None:
        raise RuntimeError(f"{os.path.basename(path)}: TensorRT could not read the engine back")
    name = next(engine.get_tensor_name(i) for i in range(engine.num_io_tensors)
                if engine.get_tensor_mode(engine.get_tensor_name(i)) == trt.TensorIOMode.INPUT)
    mn, opt, mx = (tuple(s) for s in engine.get_tensor_profile_shape(name, 0))
    got = Profile(tuple(mn[2:]), tuple(opt[2:]), tuple(mx[2:]))
    if got != profile:
        raise RuntimeError(f"{os.path.basename(path)}: profile {got.as_dict()} != {profile.as_dict()}")


def engine_file_chunks(meta: dict, serialized: bytes) -> list:
    """The engine file as ultralytics' exporter writes it -- a 4-byte little-endian length, the JSON metadata
    (task, stride, imgsz, batch, names, kpt_shape, args with dynamic...), then TensorRT's plan -- which its
    AutoBackend reads (8.4.63 and 8.4.173 alike) and runtime/seamless_switch.engine_file_fault checks."""
    header = json.dumps(meta).encode("utf-8")
    return [len(header).to_bytes(4, byteorder="little", signed=True), header, bytes(serialized)]


def _write_atomic(path: str, chunks) -> None:
    tmp = path + ".part"
    with open(tmp, "wb") as fh:
        for c in chunks:
            fh.write(c)
    os.replace(tmp, path)


def _version(module: str) -> Optional[str]:
    try:
        mod = __import__(module)
        return str(getattr(mod, "__version__", None))
    except Exception:  # noqa: BLE001 - a version for the record only
        return None


def build_dynamic_engine(model: str, models_dir: str, *, profile: Profile = DEFAULT_PROFILE,
                         out_dir: Optional[str] = None, log: Callable[[str], None] = print) -> dict:
    """Build ``<model>_dyn.engine`` + ``<model>_dyn.json`` in ``out_dir`` (default ``models_dir``) from
    ``models_dir/<model>.pt``. Returns the sidecar written. Needs CUDA, TensorRT, ultralytics (and ModelOpt on
    TensorRT 11). A few minutes; the scratch folder (the ONNX files) is removed afterwards."""
    base = base_name(model)
    out_dir = out_dir or models_dir
    pt = os.path.join(models_dir, base + ".pt")
    if not os.path.isfile(pt):
        raise FileNotFoundError(f"{pt}: the weights are missing")
    os.makedirs(out_dir, exist_ok=True)
    os.environ.setdefault("YOLO_AUTOINSTALL", "0")   # never let ultralytics install into the venv
    import tensorrt as trt
    import ultralytics
    from ultralytics import YOLO
    major = int(trt.__version__.split(".", 1)[0])
    if major >= 11:
        # #t-070 fitfix: TensorRT 11's FP16 route needs ModelOpt AutoCast and, at its import, onnxruntime (the laptop's
        # venv: nvidia-modelopt 0.44.0 [onnx]) -- fail here, before minutes of ONNX export, not after
        from modelopt.onnx import autocast  # noqa: F401
    engine_path = os.path.join(out_dir, dyn_engine_name(base))
    sidecar_path = os.path.join(out_dir, dyn_sidecar_name(base))
    t0 = time.time()
    work = tempfile.mkdtemp(prefix=f".{base}_{DYN_TAG}_build_", dir=out_dir)
    try:
        wpt = os.path.join(work, base + ".pt")
        shutil.copy2(pt, wpt)
        log(f"{base}: ONNX export with dynamic axes at {hw_str(profile.opt)} (ultralytics {ultralytics.__version__})")
        onnx_path = str(YOLO(wpt).export(format="onnx", imgsz=list(profile.opt), dynamic=True, simplify=True,
                                         batch=1, opset=ONNX_OPSET, device=0, verbose=False))
        onnx_sha = _sha256(onnx_path)
        meta = _onnx_metadata(onnx_path)
        build_onnx, route = onnx_path, "builder-flag"
        if major >= 11:
            log(f"{base}: FP16 mixed precision with ModelOpt AutoCast (TensorRT {trt.__version__} is strongly typed)")
            build_onnx = _fp16_onnx(onnx_path, profile.opt, os.path.join(work, base + ".fp16.onnx"))
            route = "modelopt-autocast"
        serialized = _build_serialized(build_onnx, profile, fp16_flag=major < 11, log=log)
        _write_atomic(engine_path, engine_file_chunks(meta, serialized))
        _check_engine(engine_path, profile)
        sidecar = {
            "format": SIDECAR_FORMAT,
            "model": base,
            "engine": os.path.basename(engine_path),
            "profile": profile.as_dict(),
            "shape_order": "height x width",
            "precision": "fp16",
            "fp16_route": route,
            "tensorrt": trt.__version__,
            "ultralytics": ultralytics.__version__,
            "torch": _version("torch"),
            "modelopt": _version("modelopt") if route == "modelopt-autocast" else None,
            "onnx_opset": ONNX_OPSET,
            "onnx_sha256": onnx_sha,
            "onnx_built_sha256": _sha256(build_onnx) if build_onnx != onnx_path else onnx_sha,
            "engine_bytes": os.path.getsize(engine_path),
            "built_at": datetime.now().isoformat(timespec="seconds"),
            "build_s": round(time.time() - t0),
        }
        _write_atomic(sidecar_path, [json.dumps(sidecar, indent=1).encode("utf-8")])
        log(f"{base}: {os.path.basename(engine_path)} ready ({sidecar['engine_bytes'] / 1e6:.0f} MB, "
            f"profile {profile.describe()}, {sidecar['build_s']} s)")
        return sidecar
    finally:
        shutil.rmtree(work, ignore_errors=True)


def main(argv=None) -> int:
    """``python -m core.engine_build [--models-dir D] [--out-dir D] [--min HxW] [--opt HxW] [--max HxW] MODEL...``"""
    here = os.path.dirname(os.path.abspath(__file__))
    default_models = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(here))), "models")
    ap = argparse.ArgumentParser(prog="engine_build", description="Build the dynamic TensorRT engine of a model "
                                 "(<model>_dyn.engine + <model>_dyn.json) on this machine.")
    ap.add_argument("models", nargs="+", help="model names, e.g. yolo11l-pose yolo11x-pose")
    ap.add_argument("--models-dir", default=default_models)
    ap.add_argument("--out-dir", default=None, help="where the engine goes (default: the models folder)")
    ap.add_argument("--min", default=hw_str(DEFAULT_PROFILE.min), help="height x width")
    ap.add_argument("--opt", default=hw_str(DEFAULT_PROFILE.opt), help="height x width")
    ap.add_argument("--max", default=hw_str(DEFAULT_PROFILE.max), help="height x width")
    ap.add_argument("--force", action="store_true", help="rebuild an engine that is already there")
    a = ap.parse_args(argv)
    profile = Profile(parse_hw(a.min), parse_hw(a.opt), parse_hw(a.max))
    out_dir = a.out_dir or a.models_dir
    here_trt = _version("tensorrt")
    rc = 0
    for m in a.models:
        base = base_name(m)
        target = os.path.join(out_dir, dyn_engine_name(base))
        side = read_sidecar(os.path.join(out_dir, dyn_sidecar_name(base)))
        if (os.path.exists(target) and side is not None and side["profile"] == profile and not a.force
                and (here_trt is None or str(side.get("tensorrt")) == here_trt)):
            print(f"=== Skipping {target} (already built, profile {profile.describe()}; --force rebuilds) ===",
                  flush=True)
            continue
        print(f"=== Building {target} (profile {profile.describe()}, about 5 min) ===", flush=True)
        try:
            build_dynamic_engine(base, a.models_dir, profile=profile, out_dir=out_dir,
                                 log=lambda s: print(f"[engine_build] {s}", flush=True))
        except Exception as exc:  # noqa: BLE001 - one model's failure is reported, the next one still builds
            print(f"=== ERROR: {base}: the dynamic engine was NOT built: {type(exc).__name__}: {exc} ===",
                  flush=True)
            rc = 1
    return rc


if __name__ == "__main__":
    sys.exit(main())
