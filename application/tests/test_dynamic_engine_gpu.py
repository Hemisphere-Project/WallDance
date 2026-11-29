"""#t-070 E2 / E3 on the GPU: the dynamic engine loads through the app's load path and runs two inputs.

ModelManager picks ``<model>_dyn.engine`` for a rectangle no static engine runs (engine_for), its test inference at
that input passes, and the app's per-frame call (PoseRunner, a letterboxed CUDA tensor as the GPU pipeline makes it)
runs it at the façade's two rectangles 1792 x 992 and 1920 x 1056 one after the other -- the engine reshapes, no
reload.  Each input's detections match the PyTorch weights' at the same input (FP16 against FP32: the same people,
boxes within a few pixels).

Needs CUDA, TensorRT, ``<model>.pt`` and its dynamic engine built on this machine (``extra/build_engines.sh
--dynamic``) -- looked for where the app looks: ``WD_ENGINE_DIR`` first (absolute, or relative to the repo root, as
``core.model_manager``), then the models folder; skipped otherwise.  Runs under the GPU lock with the GPU suite
(bin/r2-suite-gpu.sh).
"""
import os
from pathlib import Path

import numpy as np
import pytest

torch = pytest.importorskip("torch")
if not torch.cuda.is_available():
    pytest.skip("CUDA not available", allow_module_level=True)
pytest.importorskip("tensorrt")

import core.model_manager as mm_mod  # noqa: E402
from core.engine_build import dyn_engine_name, dyn_sidecar_name, read_sidecar  # noqa: E402

MODELS = Path(__file__).resolve().parents[2] / "models"
SHAPES = ((1792, 992), (1920, 1056))     # (height, width)


def _engine_dirs():
    """Where the app looks for engines: WD_ENGINE_DIR (per-box engines), then the models folder."""
    dirs = []
    env = os.environ.get("WD_ENGINE_DIR")
    if env:
        dirs.append(Path(env) if os.path.isabs(env) else MODELS.parent / env)
    return dirs + [MODELS]


def _built(model):
    """(the folder holding the model's dynamic engine built with this TensorRT, its weights), else skip."""
    for d in _engine_dirs():
        side = read_sidecar(str(d / dyn_sidecar_name(model)))
        if (d / dyn_engine_name(model)).exists() and side is not None \
                and str(side.get("tensorrt")) == str(mm_mod._TENSORRT_VERSION):
            pt = next((p / f"{model}.pt" for p in (d, MODELS) if (p / f"{model}.pt").exists()), None)
            if pt is not None:
                return d, pt
    pytest.skip(f"no {dyn_engine_name(model)} built with this TensorRT in {[str(p) for p in _engine_dirs()]} "
                "(extra/build_engines.sh --dynamic)")


@pytest.fixture(params=("yolo11l-pose", "yolo11x-pose"))
def setup(request, tmp_path):
    model = request.param
    src, pt = _built(model)
    d = tmp_path / "models"
    d.mkdir()
    for name in (dyn_engine_name(model), dyn_sidecar_name(model)):
        os.symlink(src / name, d / name)           # the dynamic engine alone: no static engine to prefer
    os.symlink(pt, d / f"{model}.pt")
    return model, d


def _letterboxed(img_bgr, hw):
    import torch.nn.functional as F
    t = torch.from_numpy(img_bgr).cuda().permute(2, 0, 1).unsqueeze(0).float().flip(1) / 255.0
    h, w = t.shape[2:]
    s = min(hw[1] / w, hw[0] / h)
    nw, nh = int(w * s), int(h * s)
    t = F.interpolate(t, size=(nh, nw), mode="bilinear", align_corners=False)
    px, py = (hw[1] - nw) // 2, (hw[0] - nh) // 2
    return F.pad(t, (px, hw[1] - nw - px, py, hw[0] - nh - py), value=0.5)


def _people(results, conf=0.5):
    b = results[0].boxes
    keep = b.conf >= conf
    return b.xyxy[keep].float().cpu().numpy(), b.conf[keep].float().cpu().numpy()


def test_the_dynamic_engine_loads_and_runs_two_inputs(setup, monkeypatch):
    import cv2
    from ultralytics import YOLO
    from ultralytics.utils import ASSETS
    from core.yolo_runner import PoseRunner
    model, d = setup
    monkeypatch.delenv("WD_ENGINE_DIR", raising=False)
    mm = mm_mod.ModelManager(str(d), use_tensorrt=True, imgsz=1536)
    mm.set_shape(SHAPES[0])
    trt_model = mm.load_model(model)
    assert mm.is_using_tensorrt() and mm.loaded_engine().kind == "dynamic"
    assert mm.effective_shape() == SHAPES[0]
    assert mm.engine_label(model) == f"{model}_dyn.engine (dynamic, 1792x992)"

    img = cv2.imread(str(Path(ASSETS) / "bus.jpg"))
    pt = YOLO(str(d / f"{model}.pt"))
    runner = PoseRunner(trt_model)
    for hw in SHAPES + SHAPES[:1]:                 # 1792x992 -> 1920x1056 -> back: the engine reshapes each time
        x = _letterboxed(img, hw)
        kw = dict(imgsz=hw, conf=0.25, iou=0.7, half=False)
        ref_xyxy, ref_conf = _people(pt(x, verbose=False, **kw))
        assert len(ref_xyxy) >= 3, "a real detection test (bus.jpg: four people)"
        for _ in range(2):                         # the regular call at a new input, then the fast path
            got_xyxy, got_conf = _people(runner(x, **kw))
            assert len(got_xyxy) == len(ref_xyxy), (hw, got_conf, ref_conf)
            order_g, order_r = np.argsort(got_xyxy[:, 0]), np.argsort(ref_xyxy[:, 0])
            assert np.abs(got_xyxy[order_g] - ref_xyxy[order_r]).max() < 6.0, hw
            assert np.abs(got_conf[order_g] - ref_conf[order_r]).max() < 0.05, hw
        be = trt_model.predictor.model
        backend = getattr(be, "backend", be)
        assert "tensorrt" in type(backend).__name__.lower()      # ultralytics' AutoBackend took it as an engine
        assert getattr(backend, "dynamic", False) is True
        assert tuple(backend.bindings["images"].shape)[2:] == hw
    assert runner.enabled and runner.regular_calls == 3 and runner.fast_calls == 3
