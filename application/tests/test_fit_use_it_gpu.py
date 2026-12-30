"""#t-070 fitfix on the GPU: the blind review's end-to-end probe (gates/fitreview/probe_e2e_gpu.py) as a test --
the app's own code from the zone to the engine and back, on real TensorRT engines.

* The stored rehearsal copy (l, yolo_imgsz 1280, yolo_shape 1920x1056) loads its STATIC engine; the facade's zone
  (965 x 1771) proposes that same input, measured or not: « it runs now », nothing to press.
* The zone redrawn (900 x 1771) proposes 1920 x 992, only the dynamic engine runs it: « Use it » (the app's
  _cb_use_fitted_input, the main loop's drain) loads it exactly there -- TensorRT, its binding 1920 x 992 -- and the
  toast is green only then; back to 1920 x 1056 loads the static engine again.
* Like for like: the dynamic engine at 1920 x 1056 finds the people the static engine finds, boxes within 6 px.
* A dynamic engine that cannot load (a truncated copy): « Use it » leaves the static engine that ran running -- the
  same model object, on TensorRT, at 1920 x 1056 -- and says so; nothing is left for Save to retry.
* #t-070 loadfix (the second read, gates/fitrecheck GPU 2): a dynamic engine that deserializes, then fails its first
  inference in an ordinary load, is let go before the static square is built: the process's GPU memory at the static
  engine's constructor is no higher than before the failed load (it was +508 MiB: the except held the failed engine).

Needs CUDA, TensorRT, yolo11l-pose's weights, its static 1920x1056 engine and its dynamic engine built with this
TensorRT (WD_ENGINE_DIR first, then the models folder; skipped otherwise).  One hold of well under a minute on
mgr-ran; runs under the GPU lock with the GPU suite (bin/r2-suite-gpu.sh).
"""
import json
import os
import weakref
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

torch = pytest.importorskip("torch")
if not torch.cuda.is_available():
    pytest.skip("CUDA not available", allow_module_level=True)
pytest.importorskip("tensorrt")

import core.model_manager as mm_mod  # noqa: E402
from core.engine_build import dyn_engine_name, dyn_sidecar_name, read_sidecar  # noqa: E402
from runtime import api  # noqa: E402

L = "yolo11l-pose"
MODELS = Path(__file__).resolve().parents[2] / "models"
STATIC = f"{L}_1920x1056.engine"


def _dirs():
    env = os.environ.get("WD_ENGINE_DIR")
    return ([Path(env) if os.path.isabs(env) else MODELS.parent / env] if env else []) + [MODELS]


def _find(name):
    return next((d / name for d in _dirs() if (d / name).exists()), None)


@pytest.fixture
def engines(tmp_path, monkeypatch):
    """A models folder of links: the weights, the static 1920x1056 engine, the dynamic engine and its sidecar."""
    dyn = next((d for d in _dirs() if (d / dyn_engine_name(L)).exists()
                and str((read_sidecar(str(d / dyn_sidecar_name(L))) or {}).get("tensorrt"))
                == str(mm_mod._TENSORRT_VERSION)), None)
    pt, static = _find(f"{L}.pt"), _find(STATIC)
    if dyn is None or pt is None or static is None:
        pytest.skip(f"needs {L}.pt, {STATIC} and {dyn_engine_name(L)} built with this TensorRT in "
                    f"{[str(d) for d in _dirs()]}")
    monkeypatch.delenv("WD_ENGINE_DIR", raising=False)
    mm_mod._FAILED_ENGINES.clear()
    d = tmp_path / "models"
    d.mkdir()
    os.symlink(pt, d / f"{L}.pt")
    os.symlink(static, d / STATIC)
    for name in (dyn_engine_name(L), dyn_sidecar_name(L)):
        os.symlink(dyn / name, d / name)
    yield d, dyn
    mm_mod._FAILED_ENGINES.clear()


def _controller(d):
    from runtime.model_controller import ModelController
    settings = SimpleNamespace(imgsz=1280, yolo_shape=None, confidence=0.15, roi_enabled=True, use_fp16=True)
    proc = SimpleNamespace(settings=settings, model=None)
    wd = SimpleNamespace(push_busy=lambda *a: None, pop_busy=lambda *a: None)
    mc = ModelController(models_dir=str(d), ui=SimpleNamespace(available=False), camera=SimpleNamespace(),
                         processor=lambda: proc, watchdog=lambda: wd, restore_playback_dims=lambda: None,
                         update_topbar=lambda: None)
    mc.current_model_name = L
    mm = mc.model_manager
    mm.use_tensorrt = True
    mm.set_imgsz(1280)
    mm.set_shape((1920, 1056))
    assert mc._load_model_with_progress(L)                 # the stored rehearsal copy
    mc._model_loading = False
    assert mm.loaded_engine().path.endswith(STATIC) and mm.effective_shape() == (1920, 1056)
    return mc, settings, proc


def _app(mc, settings, roi):
    import app as A
    from core.fit_input import machine_timing
    a = object.__new__(A.WallDanceApp)
    a.settings = settings
    a.roi = SimpleNamespace(state=SimpleNamespace(stored_roi=lambda: roi))
    a.calibration = SimpleNamespace(calibration_state={})
    a.models = mc
    a.system_state = api.SystemState.STANDBY
    a.bus = api.EventBus()
    a.events = []
    a.bus.subscribe(a.events.append)
    a._fit_timing_table = machine_timing(None, "mgr-ran")
    return a


def _line(a):
    a._fit_tick_at, a._fit_cache = -1e9, {}
    a._fit_input_tick()
    return [e for e in a.events if isinstance(e, api.FittedInput)][-1]


def _bus(hw):
    """ultralytics' bus.jpg letterboxed to (height, width) as a CUDA tensor, as the GPU pipeline hands it."""
    import cv2
    import torch.nn.functional as F
    from ultralytics.utils import ASSETS
    img = cv2.imread(str(Path(ASSETS) / "bus.jpg"))
    t = torch.from_numpy(img).cuda().permute(2, 0, 1).unsqueeze(0).float().flip(1) / 255.0
    h, w = t.shape[2:]
    s = min(hw[1] / w, hw[0] / h)
    nw, nh = int(w * s), int(h * s)
    t = F.interpolate(t, size=(nh, nw), mode="bilinear", align_corners=False)
    px, py = (hw[1] - nw) // 2, (hw[0] - nh) // 2
    return F.pad(t, (px, hw[1] - nw - px, py, hw[0] - nh - py), value=0.5)


def _people(model, hw):
    from core.yolo_runner import PoseRunner
    res = PoseRunner(model)(_bus(hw), imgsz=hw, conf=0.25, iou=0.7, half=True)
    b = res[0].boxes
    keep = b.conf >= 0.5
    be = model.predictor.model
    backend = getattr(be, "backend", be)
    return b.xyxy[keep].float().cpu().numpy(), tuple(backend.bindings["images"].shape)[2:]


def test_the_zone_to_the_engine_and_back(engines):
    d, _dyn = engines
    mc, settings, proc = _controller(d)
    mm = mc.model_manager
    facade = _app(mc, settings, (135, 3, 965, 1771, 1296, 1776))
    for dancer in (None, 108.0, 116.0, 133.0):              # a floor, not a target: the stored input fits
        facade.calibration.calibration_state = {"dancer_step": {"height_px": dancer}} if dancer else {}
        line = _line(facade)
        assert line.state == "runs" and not line.use and line.text.startswith("Network input 1920 x 1056 fits")
    static_xyxy, binding = _people(mc.model, (1920, 1056))
    assert binding == (1920, 1056) and len(static_xyxy) >= 3

    a = _app(mc, settings, (135, 3, 900, 1771, 1296, 1776))   # the zone redrawn
    p = a._fit_proposal()
    assert p.label == "1920 x 992" and p.engine.kind == "dynamic" and _line(a).use
    a._cb_use_fitted_input()
    mc._drain_pending_model_switch()
    mc._model_loading = False
    assert mm.is_using_tensorrt() and mm.loaded_engine().kind == "dynamic" and mm.effective_shape() == (1920, 992)
    assert settings.yolo_shape == (1920, 992) and proc.model is mc.model
    assert [e.message for e in a.events if isinstance(e, api.Toast)][-1] == \
        "Network input 1920 x 992 runs now - it saves itself after 10 s of RUN with FPS out of the red (FPS red: relaunch the app without saving)"
    dyn_xyxy, binding = _people(mc.model, (1920, 992))
    assert binding == (1920, 992) and len(dyn_xyxy) >= 3
    assert mm.engine_label(L) == f"{L}_dyn.engine (dynamic, 1920x992)"

    # like for like: the dynamic engine at the stored input against the static one (fit1: identical detections)
    alone = mm_mod.ModelManager(str(d), use_tensorrt=True, imgsz=1280)
    (d / STATIC).rename(d / (STATIC + ".hidden"))
    try:
        alone.set_shape((1920, 1056))
        dyn_model = alone.load_model(L)
        assert alone.loaded_engine().kind == "dynamic"
        same_xyxy, binding = _people(dyn_model, (1920, 1056))
        assert binding == (1920, 1056) and len(same_xyxy) == len(static_xyxy)
        order = lambda x: x[np.argsort(x[:, 0])]               # noqa: E731
        assert np.abs(order(same_xyxy) - order(static_xyxy)).max() < 6.0
        del dyn_model
    finally:
        (d / (STATIC + ".hidden")).rename(d / STATIC)

    # back to the stored input: its static engine again
    assert mc.request_setting(L, 1280, (1920, 1056)) is None
    mc._drain_pending_model_switch()
    mc._model_loading = False
    assert mm.loaded_engine().path.endswith(STATIC) and mm.effective_shape() == (1920, 1056)


def test_a_dynamic_engine_that_cannot_load_leaves_the_static_one_running(engines, tmp_path):
    d, dyn = engines
    bad = tmp_path / "bad"
    bad.mkdir()
    for name in (f"{L}.pt", STATIC, dyn_sidecar_name(L)):
        os.symlink(os.path.realpath(d / name), bad / name)
    with open(os.path.realpath(d / dyn_engine_name(L)), "rb") as src, open(bad / dyn_engine_name(L), "wb") as dst:
        dst.write(src.read(1 << 20))                       # a truncated copy: its header reads, TensorRT refuses it
    mc, settings, proc = _controller(bad)
    mm, old = mc.model_manager, mc.model
    a = _app(mc, settings, (135, 3, 900, 1771, 1296, 1776))
    assert a._fit_proposal().engine.kind == "dynamic"
    a._cb_use_fitted_input()
    mc._drain_pending_model_switch()
    mc._model_loading = False
    assert mc.model is old and proc.model is old            # the static engine that ran keeps running
    assert mm.is_using_tensorrt() and mm.loaded_engine().path.endswith(STATIC)
    assert mm.effective_shape() == (1920, 1056) and settings.yolo_shape == (1920, 1056) and mm.shape == (1920, 1056)
    toasts = [e.message for e in a.events if isinstance(e, api.Toast)]
    assert not any("runs now" in t for t in toasts)
    assert toasts[-1] == "The fitted input 1920 x 992 could not load: the app keeps 1920 x 1056 - nothing to do"
    assert _line(a).text == "The fitted input 1920 x 992 could not load on this laptop: the app keeps 1920 x 1056"
    xyxy, binding = _people(mc.model, (1920, 1056))          # and it still runs
    assert binding == (1920, 1056) and len(xyxy) >= 3


def _process_mib(pynvml):
    """This process's GPU memory (NVML: the engines' own allocations and PyTorch's cache), MiB; None if unknown."""
    torch.cuda.synchronize()
    pid, used, seen = os.getpid(), 0, False
    for i in range(pynvml.nvmlDeviceGetCount()):
        for p in pynvml.nvmlDeviceGetComputeRunningProcesses(pynvml.nvmlDeviceGetHandleByIndex(i)):
            if p.pid == pid and p.usedGpuMemory is not None:
                used, seen = used + p.usedGpuMemory, True
    return used / 2**20 if seen else None


def test_a_dynamic_engine_that_fails_after_loading_is_let_go_before_the_static_square(engines, tmp_path, monkeypatch):
    """#t-070 loadfix: the dynamic engine's sidecar copy claims a wider profile (to 2560 x 2560) than the engine holds,
    so a project at 1408 x 2560 is served by it: the engine deserializes, its context is made, its first inference
    fails -- what « no room beside TouchDesigner » or a bad build looks like after the load.  The project's static
    square loads, and when its constructor runs the failed engine is gone and this process holds no more GPU memory
    than before the failed load (within 50 MiB; fitrecheck measured +508 MiB there, the failed engine still held)."""
    pynvml = pytest.importorskip("pynvml")
    d, dyn = engines
    square = next((x / f"{L}_1280.engine" for x in (dyn, MODELS) if (x / f"{L}_1280.engine").exists()), None)
    if square is None:
        pytest.skip(f"needs {L}_1280.engine beside {dyn_engine_name(L)} or in {MODELS}")
    wide = tmp_path / "wide"
    wide.mkdir()
    for name in (f"{L}.pt", dyn_engine_name(L)):
        os.symlink(os.path.realpath(d / name), wide / name)
    os.symlink(os.path.realpath(square), wide / f"{L}_1280.engine")
    with open(d / dyn_sidecar_name(L)) as f:
        side = json.load(f)
    side["profile"]["max"] = "2560x2560"
    (wide / dyn_sidecar_name(L)).write_text(json.dumps(side))
    pynvml.nvmlInit()
    torch.zeros(1, device="cuda")
    if _process_mib(pynvml) is None:
        pytest.skip("NVML gives no per-process GPU memory here")
    from runtime.model_controller import ModelController
    settings = SimpleNamespace(imgsz=1280, yolo_shape=None, confidence=0.15, roi_enabled=True, use_fp16=True)
    proc = SimpleNamespace(settings=settings, model=None)
    mc = ModelController(models_dir=str(wide), ui=SimpleNamespace(available=False), camera=SimpleNamespace(),
                         processor=lambda: proc, watchdog=lambda: SimpleNamespace(push_busy=lambda *a: None,
                                                                                 pop_busy=lambda *a: None),
                         restore_playback_dims=lambda: None, update_topbar=lambda: None)
    mc.current_model_name = L
    mm = mc.model_manager
    mm.use_tensorrt = True
    mm.set_imgsz(1280)
    mm.set_shape((1408, 2560))
    assert mm.engine_choice(L, 1280, (1408, 2560)).kind == "dynamic"
    real, seen, built = mm_mod.YOLO, [], []

    def spy(path, *a, **kw):
        seen.append((os.path.basename(str(path)), _process_mib(pynvml), [n for n, w in built if w() is not None]))
        m = real(path, *a, **kw)
        built.append((os.path.basename(str(path)), weakref.ref(m)))
        return m

    monkeypatch.setattr(mm_mod, "YOLO", spy)
    assert mc._load_model_with_progress(L)
    assert [n for n, _m, _a in seen] == [dyn_engine_name(L), f"{L}_1280.engine"]
    (_n, before, _a), (_n2, at_static, alive) = seen
    print(f"[loadfix] process GPU MiB: {before:.0f} before the dynamic load, {at_static:.0f} at the static "
          f"constructor, {_process_mib(pynvml):.0f} after")
    assert alive == []                                         # the failed dynamic engine is gone
    assert at_static <= before + 50
    assert mm.is_using_tensorrt() and mm.loaded_engine().kind == "static"
    assert mm.loaded_engine().path.endswith(f"{L}_1280.engine") and mm.failed_engine.kind == "dynamic"
    assert len(mc.model(np.zeros((1280, 1280, 3), dtype=np.uint8), verbose=False)) == 1
