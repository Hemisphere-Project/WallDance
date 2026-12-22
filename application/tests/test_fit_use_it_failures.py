"""#t-070 fitfix: what the blind review of the fitted input (gates/fitreview, 29/11) found, its CPU probes made tests.

1. (blocker) « Use it » onto a dynamic engine that fails ended on PyTorch with a green « runs now », and a Save kept
   the failing input for every later launch.  Now the switch is an exact load: TensorRT at that input or the model
   that ran keeps running, its input and what Save writes as they were; the toast and the line say so plainly.
2. The red banner's « Rebuild TRT » after a dynamic failure removed the healthy static square.  Now it acts on the
   engine that failed: a dynamic engine is tried again, nothing deleted or built; never in RUN.
3. The seamless switch (a swipe Apply) left readiness naming the engine of the model before the swap.
11. A dynamic engine that fails inside the switch is recorded, and the fault names the dynamic engine, not a
   static file that does not exist.

The second read (gates/fitrecheck, 29/11; #t-070 loadfix): C5, a dynamic engine that fails is let go before the static
fallback is built; B1/B2, a load or a caller's on_done that raises never leaves the loop without inference nor Save
with an input that never ran.

The app's own code (ModelController, WallDanceApp's « Use it », SeamlessSwitch) on fake engine files; YOLO is a
stand-in (one test uses the real ultralytics loader on a broken file, CPU only, as the review's probe did).
"""
import json
import os
import weakref
from types import SimpleNamespace

import pytest

import core.model_manager as mm_mod
from core.engine_build import DEFAULT_PROFILE, dyn_engine_name, dyn_sidecar_name
from core.input_shape import shape_str
from core.model_manager import engine_for
from runtime import api

L, X = "yolo11l-pose", "yolo11x-pose"
REDRAWN_ROI = (135, 3, 900, 1771, 1296, 1776)     # the review's zone: 1920 x 992, only the dynamic engine runs it


def _sidecar(d, model=L):
    side = {"format": 1, "model": model, "engine": dyn_engine_name(model), "profile": DEFAULT_PROFILE.as_dict(),
            "precision": "fp16", "tensorrt": mm_mod._TENSORRT_VERSION or "11.3.0.99", "ultralytics": "8.4.173"}
    (d / dyn_sidecar_name(model)).write_text(json.dumps(side))


class _FakeYOLO:
    loads, calls, fail_on = [], [], ()
    failed, alive_at_ctor = None, []     # loadfix: the last engine that failed (a weak reference); alive at each ctor?

    def __init__(self, path, *a, **kw):
        self.path = str(path)
        _FakeYOLO.loads.append(self.path)
        _FakeYOLO.alive_at_ctor.append(_FakeYOLO.failed is not None and _FakeYOLO.failed() is not None)

    def __call__(self, img, **kw):
        _FakeYOLO.calls.append((os.path.basename(self.path), tuple(img.shape), kw.get("imgsz")))
        if any(self.path.endswith(f) for f in _FakeYOLO.fail_on):
            _FakeYOLO.failed = weakref.ref(self)      # this frame holds it, as a half-loaded engine's call does
            raise RuntimeError("engine deserialization failed")
        return []

    def export(self, **kw):
        raise AssertionError("no build expected")


@pytest.fixture
def models(tmp_path, monkeypatch):
    monkeypatch.delenv("WD_ENGINE_DIR", raising=False)
    mm_mod._FAILED_ENGINES.clear()
    _FakeYOLO.loads, _FakeYOLO.calls, _FakeYOLO.fail_on = [], [], ()
    _FakeYOLO.failed, _FakeYOLO.alive_at_ctor = None, []
    monkeypatch.setattr(mm_mod, "YOLO", _FakeYOLO)
    monkeypatch.setattr(mm_mod, "_TENSORRT_AVAILABLE", True)
    d = tmp_path / "models"
    d.mkdir()
    for name in (f"{L}.pt", f"{L}_1280.engine", f"{L}_1920x1056.engine", dyn_engine_name(L)):
        (d / name).write_bytes(b"e")
    _sidecar(d)
    yield d
    mm_mod._FAILED_ENGINES.clear()


def _controller(d, *, shape=(1920, 1056)):
    """The model controller with the stored rehearsal copy loaded: l, yolo_imgsz 1280, yolo_shape 1920x1056."""
    from runtime.model_controller import ModelController
    settings = SimpleNamespace(imgsz=1280, yolo_shape=None, confidence=0.15, roi_enabled=True)
    proc = SimpleNamespace(settings=settings, model=None)
    wd = SimpleNamespace(push_busy=lambda *a: None, pop_busy=lambda *a: None)
    mc = ModelController(models_dir=str(d), ui=SimpleNamespace(available=False), camera=SimpleNamespace(),
                         processor=lambda: proc, watchdog=lambda: wd, restore_playback_dims=lambda: None,
                         update_topbar=lambda: None)
    mc.current_model_name = L
    mm = mc.model_manager
    mm.use_tensorrt = True
    mm.set_imgsz(1280)
    mm.set_shape(shape)
    assert mc._load_model_with_progress(L)
    mc._model_loading = False
    return mc, settings, proc


def _app(mc, settings, roi=REDRAWN_ROI):
    pytest.importorskip("torch")
    import app as A
    from core.fit_input import LAPTOP_SEED
    a = object.__new__(A.WallDanceApp)
    a.settings = settings
    a.roi = SimpleNamespace(state=SimpleNamespace(stored_roi=lambda: roi))
    a.calibration = SimpleNamespace(calibration_state={})
    a.models = mc
    a.system_state = api.SystemState.STANDBY
    a.bus = api.EventBus()
    a.events = []
    a.bus.subscribe(a.events.append)
    a._fit_timing_table = LAPTOP_SEED
    return a


def _toasts(a):
    return [e.message for e in a.events if isinstance(e, api.Toast)]


def _line(a):
    a._fit_tick_at = -1e9
    a._fit_cache = {}
    a._fit_input_tick()
    return [e for e in a.events if isinstance(e, api.FittedInput)][-1]


# ------------------------------------------------------------------------------------------- 1. « Use it »
def test_use_it_onto_a_dynamic_engine_that_fails_keeps_what_ran(models):
    """fitreview probe_cpu2 A (the blocker): the zone redrawn to 900 x 1771 -> 1920 x 992, only the dynamic engine
    runs it; the engine fails.  Before: PyTorch at 1920 x 992 and « Network input 1920 x 992 runs now - Save the
    project to keep it ».  Now: the static 1920 x 1056 that ran keeps running, on TensorRT, nothing to save."""
    mc, settings, proc = _controller(models)
    mm, old = mc.model_manager, mc.model
    a = _app(mc, settings)
    assert a._fit_proposal().label == "1920 x 992" and a._fit_proposal().engine.kind == "dynamic"
    assert _line(a).use                                                # 'Use it' offered
    _FakeYOLO.loads, _FakeYOLO.fail_on = [], (dyn_engine_name(L),)
    a._cb_use_fitted_input()
    mc._drain_pending_model_switch()                                   # the main loop runs the switch
    assert _FakeYOLO.loads == [str(models / dyn_engine_name(L))]       # never the .pt, never the square
    assert mc.model is old and proc.model is old                       # the model that ran keeps running
    assert mm.is_using_tensorrt() and mm.loaded_engine().path.endswith(f"{L}_1920x1056.engine")
    assert mm.effective_shape() == (1920, 1056) and settings.yolo_shape == (1920, 1056)
    assert shape_str(mm.shape) == "1920x1056" and mm.imgsz == 1280     # what Save writes: as before
    toasts = _toasts(a)
    assert not any("runs now" in t for t in toasts)
    assert toasts[-1] == "The fitted input 1920 x 992 could not load: the app keeps 1920 x 1056 - nothing to do"
    line = _line(a)
    assert (line.text, line.state, line.use) == ("The fitted input 1920 x 992 could not load on this laptop: the "
                                                 "app keeps 1920 x 1056", "no_engine", False)
    mc._model_loading = False
    a._cb_use_fitted_input()                                           # pressed again (remote): nothing queued
    assert mc._pending_model_switch is None and _toasts(a)[-1].startswith("Use it: the fitted input 1920 x 992")


def test_use_it_onto_a_dynamic_engine_that_loads_is_green_only_then(models):
    mc, settings, proc = _controller(models)
    a = _app(mc, settings)
    a._cb_use_fitted_input()
    mc._drain_pending_model_switch()
    mm = mc.model_manager
    assert mm.loaded_engine().kind == "dynamic" and mm.effective_shape() == (1920, 992)
    assert settings.yolo_shape == (1920, 992) and shape_str(mm.shape) == "1920x992"
    assert _FakeYOLO.calls[-1] == (dyn_engine_name(L), (1920, 992, 3), (1920, 992))   # its input, no 640 warm-up
    assert _toasts(a)[-1] == "Network input 1920 x 992 runs now - it saves itself after 10 s of RUN with FPS out of the red (FPS red: relaunch the app without saving)"
    assert _line(a).text.endswith("- it runs now")


def test_the_reviews_own_failure_on_the_real_loader_never_ends_on_pytorch(tmp_path, monkeypatch):
    """The review's probe as it ran it: ultralytics' own loader on a broken dynamic engine (CPU: no engine loads).
    The request never loads the .pt, the old input is put back, the toast is never green."""
    pytest.importorskip("ultralytics")
    monkeypatch.delenv("WD_ENGINE_DIR", raising=False)
    monkeypatch.setattr(mm_mod, "_TENSORRT_AVAILABLE", True)
    mm_mod._FAILED_ENGINES.clear()
    d = tmp_path / "models"
    d.mkdir()
    (d / dyn_engine_name(L)).write_bytes(b"\x10\x00\x00\x00{}not an engine")
    _sidecar(d)
    from runtime.model_controller import ModelController
    settings = SimpleNamespace(imgsz=1280, yolo_shape=None, confidence=0.15, roi_enabled=True)
    proc = SimpleNamespace(settings=settings, model=None)
    mc = ModelController(models_dir=str(d), ui=SimpleNamespace(available=False), camera=SimpleNamespace(),
                         processor=lambda: proc, watchdog=lambda: SimpleNamespace(push_busy=lambda *a: None,
                                                                                 pop_busy=lambda *a: None),
                         restore_playback_dims=lambda: None, update_topbar=lambda: None)
    mc.current_model_name = L
    mc.model_manager.use_tensorrt = True
    mc.model_manager.set_imgsz(1280)
    a = _app(mc, settings)
    a._cb_use_fitted_input()
    mc._drain_pending_model_switch()
    mm = mc.model_manager
    assert not mm.is_using_tensorrt() and mc.model is None and proc.model is None    # nothing was loaded instead
    assert mm.shape is None and settings.yolo_shape is None and settings.imgsz == 1280
    assert not os.path.exists(d / f"{L}.pt")                                         # never fetched the weights
    assert not any("runs now" in t for t in _toasts(a))
    assert _toasts(a)[-1] == "The fitted input 1920 x 992 could not load: the app keeps 1280 - nothing to do"
    mm_mod._FAILED_ENGINES.clear()


# ------------------------------------------------------------------------------------------- 2. Rebuild TRT
def _ui(seen):
    return SimpleNamespace(available=True, show_toast=lambda m, duration=0, color=None: seen.append(m),
                           update_trt_banner=lambda *a, **k: None)


def test_rebuild_after_a_dynamic_failure_never_removes_a_static_engine(models):
    """fitreview probe_cpu 3: after the dynamic engine failed, « Rebuild TRT » removed yolo11l-pose_1280.engine
    (healthy) and rebuilt it for minutes.  Now: nothing removed, nothing built; the dynamic engine is tried again."""
    (models / f"{L}_1920x1056.engine").unlink()
    _FakeYOLO.fail_on = (dyn_engine_name(L),)
    mc, settings, proc = _controller(models, shape=(1920, 992))       # a stored input only the dynamic engine runs
    mm = mc.model_manager
    assert mm.loaded_engine().path.endswith(f"{L}_1280.engine") and mm.is_using_tensorrt()   # the static square
    assert mm.failed_engine.kind == "dynamic"
    seen = []
    mc.ui = _ui(seen)
    mc._cb_trt_rebuild()
    assert (models / f"{L}_1280.engine").exists() and (models / dyn_engine_name(L)).exists()
    assert mc._pending_model_switch == L and mc._pending_trt_switch is True
    assert engine_for(L, (992, 1920), models_dir=str(models)).kind == "dynamic"     # tried again
    assert seen == [f"Rebuild TRT: {dyn_engine_name(L)} is tried once more - nothing is deleted or built"]


def test_rebuild_after_a_static_failure_removes_that_file_only(models):
    (models / f"{L}_1920x1056.engine").unlink()
    _FakeYOLO.fail_on = (f"{L}_1280.engine",)
    mc, settings, proc = _controller(models, shape=None)               # the square's static engine fails
    mm = mc.model_manager
    assert not mm.is_using_tensorrt() and mm.failed_engine.path.endswith(f"{L}_1280.engine")
    mc.ui = _ui([])
    mc._cb_trt_rebuild()
    assert not (models / f"{L}_1280.engine").exists() and (models / dyn_engine_name(L)).exists()


def test_rebuild_is_refused_in_run(models):
    _FakeYOLO.fail_on = (f"{L}_1920x1056.engine",)
    mc, settings, proc = _controller(models)
    seen = []
    mc.ui = _ui(seen)
    mc._pending_model_switch = None
    mc._cb_trt_rebuild(in_run=True)
    assert (models / f"{L}_1920x1056.engine").exists() and mc._pending_model_switch is None
    assert seen == ["Rebuild TRT: not during the show - it stops the tracking for minutes; the show runs on as it is"]
    import inspect
    pytest.importorskip("dearpygui")                       # app -> the GUI
    import app as A
    src = inspect.getsource(A.WallDanceApp._register_command_handlers)
    assert "self.models._cb_trt_rebuild(" in src and "in_run=self.system_state == SystemState.RUN" in src


# ------------------------------------------------------------------------------------------- 3. the seamless switch
def test_the_seamless_switch_names_the_engine_that_runs(tmp_path, monkeypatch):
    """fitreview probe_cpu 5: after the swipe applied x @ 1920 x 992 (the dynamic engine), readiness still named
    yolo11l-pose_1920x1056.engine; now it names what runs, and the way back restores it."""
    from runtime.model_controller import ModelController
    from core.swipe import Candidate
    monkeypatch.delenv("WD_ENGINE_DIR", raising=False)
    mm_mod._FAILED_ENGINES.clear()
    d = tmp_path / "models"
    d.mkdir()
    (d / f"{L}_1920x1056.engine").write_bytes(b"e")
    (d / dyn_engine_name(X)).write_bytes(b"e")
    _sidecar(d, X)
    mc = object.__new__(ModelController)
    mm = mc.model_manager = mm_mod.ModelManager(str(d), use_tensorrt=True, imgsz=1280)
    mm.set_shape((1920, 1056))
    mm._using_tensorrt, mm._loaded_shape = True, (1920, 1056)
    mm._loaded_engine = engine_for(L, (1056, 1920), models_dir=str(d))
    mc.model, mc.current_model_name, mc.current_model = object(), L, f"{L}.engine"
    mc.ui = SimpleNamespace(available=False)
    proc = SimpleNamespace(adopt_model=lambda *a, **k: ("old", "runner"), revert_swap=lambda: None)
    mc.processor = lambda: proc
    assert mm.engine_label(L) == f"{L}_1920x1056.engine"
    mc.swap_live(object(), object(), Candidate(X, 1280, (1920, 992)))
    assert mc.current_model_name == X
    assert mm.engine_label(X) == f"{X}_dyn.engine (dynamic, 1920x992)"
    mc.restore_live()
    assert mc.current_model_name == L and mm.engine_label(L) == f"{L}_1920x1056.engine"


def test_a_dynamic_engine_that_fails_in_the_switch_is_recorded_and_named(tmp_path, monkeypatch):
    """fitreview nit 11: a swipe candidate the dynamic engine runs fails to load in the switch -- the fault names
    the dynamic engine to rebuild at set-up (not yolo11l-pose_1920x992.engine, which does not exist), and the engine
    is not offered again (engine_for: failed)."""
    from test_seamless_switch import _Loader, _Port, _live, _sw
    from core.swipe import Candidate
    monkeypatch.delenv("WD_ENGINE_DIR", raising=False)
    mm_mod._FAILED_ENGINES.clear()
    d = tmp_path / "models"
    d.mkdir()
    (d / dyn_engine_name(L)).write_bytes(b"not a TensorRT engine\n")
    _sidecar(d)
    l992 = Candidate(L, 1280, (1920, 992))

    class _NoEngine(_Loader):
        def load(self, path, cand, model=None):
            self.loads.append(path)
            raise AttributeError("'NoneType' object has no attribute 'create_execution_context'")
    sw, _, _ = _sw({"v": _live()}, loader=_NoEngine(), port=_Port())
    sw.engine_path = lambda c: (engine_for(c.model, (c.shape[1], c.shape[0]), models_dir=str(d)).path
                                or os.path.join(str(d), c.engine_file))
    done = []
    assert sw.request(l992, "Apply", on_done=lambda ok, text: done.append((ok, text))) is None
    sw.service()
    assert sw.fault == ("the switch to l @ 1920 x 992 failed before it began (the engine file could not be read): "
                        "x @ 1280 still runs - keep the current setting; the dynamic engine needs a rebuild at "
                        f"set-up: {dyn_engine_name(L)}")
    assert "1920x992.engine" not in sw.status()["fault_detail"]
    assert "rebuild the dynamic engine yolo11l-pose_dyn.engine at set-up (extra/build_engines --dynamic)" in \
        sw.status()["fault_detail"]
    assert engine_for(L, (992, 1920), models_dir=str(d)).kind == mm_mod.FAILED
    mm_mod._FAILED_ENGINES.clear()


def test_the_swipe_apply_names_the_dynamic_engine_to_rebuild(models):
    """The STANDBY Apply's fault (P5) names the dynamic engine when it ran (or failed on) the winner's input."""
    pytest.importorskip("dearpygui")                       # app -> the GUI
    import app as A
    from core.swipe import Candidate
    mc, settings, proc = _controller(models)
    l992 = Candidate(L, 1280, (1920, 992))
    assert A._swipe_rebuild_text(mc, l992) == (f"rebuild the dynamic engine {dyn_engine_name(L)} at set-up "
                                                "(extra/build_engines --dynamic)")
    mm_mod.note_engine_failure(str(models / dyn_engine_name(L)), "RuntimeError: x")
    assert A._swipe_rebuild_text(mc, l992).startswith("rebuild the dynamic engine")
    assert A._swipe_rebuild_text(mc, Candidate(L, 1280, (1920, 1056))) == \
        f"rebuild {L}_1920x1056.engine (extra/build_engines)"


class _GuiUi:
    """The GUI port as the laptop has it (a window): every call recorded."""
    available = True

    def __init__(self):
        self.calls = []

    def __getattr__(self, name):
        return lambda *a, **k: self.calls.append((name, a))


def test_the_gui_load_path_keeps_the_old_model_and_never_retries_pytorch(models):
    """The window's own load path (the laptop's): an exact load that fails returns with the old model, no PyTorch
    retry, the TensorRT box as it was; one that loads skips the 640 warm-up (its first inference ran at its input)."""
    mc, settings, proc = _controller(models)
    mm, old = mc.model_manager, mc.model
    mc.ui = ui = _GuiUi()
    mc.camera = SimpleNamespace(snapshot=lambda: (False, None))
    done = []
    _FakeYOLO.loads, _FakeYOLO.fail_on = [], (dyn_engine_name(L),)
    assert mc.request_setting(L, 1280, (1920, 992), on_done=done.append) is None
    mc._drain_pending_model_switch()
    assert done == [False] and mc.model is old and _FakeYOLO.loads == [str(models / dyn_engine_name(L))]
    assert mm.shape == (1920, 1056) and mm.loaded_engine().path.endswith(f"{L}_1920x1056.engine")
    assert ("set_trt_checkbox", (True,)) in ui.calls and ("set_trt_checkbox", (False,)) not in ui.calls
    assert not any(n == "show_toast" for n, _a in ui.calls)          # the caller (on_done) says it, once
    assert ("update_model_loading_progress", (
        "Error: yolo11l-pose_dyn.engine could not load (RuntimeError: engine deserialization failed)", 0.0,
        "The current model keeps running")) in ui.calls
    mm_mod._FAILED_ENGINES.clear()
    _FakeYOLO.fail_on, _FakeYOLO.calls = (), []
    mc._model_loading = False
    assert mc.request_setting(L, 1280, (1920, 992), on_done=done.append) is None
    mc._drain_pending_model_switch()
    assert done == [False, True] and mc.model is not old and mm.loaded_engine().kind == "dynamic"
    assert _FakeYOLO.calls == [(dyn_engine_name(L), (1920, 992, 3), (1920, 992))]     # no 640 x 640 warm-up
    assert settings.yolo_shape == (1920, 992) and not mc._model_loading


# ------------------------------------------------------------------------- the second read (fitrecheck): loadfix
def test_a_failed_dynamic_engine_is_let_go_before_the_static_fallback_loads(models):
    """fitrecheck C5: a project at 1920 x 992 (only the dynamic engine runs it), the engine fails its first
    inference: the project's static square loads -- and the failed engine is no longer alive when the static
    engine's constructor runs.  Before, the fallback was built inside the except: the traceback held the failed
    call's frames, the half-loaded engine with them (+508 MiB of GPU on mgr-ran), and beside TouchDesigner the
    static engine could then fail too: PyTorch."""
    _FakeYOLO.fail_on = (dyn_engine_name(L),)
    mc, settings, proc = _controller(models, shape=(1920, 992))
    mm = mc.model_manager
    assert [os.path.basename(p) for p in _FakeYOLO.loads] == [dyn_engine_name(L), f"{L}_1280.engine"]
    assert _FakeYOLO.alive_at_ctor == [False, False]           # the static engine's constructor: the dyn is gone
    assert _FakeYOLO.failed is not None and _FakeYOLO.failed() is None
    assert mm.is_using_tensorrt() and mm.loaded_engine().path.endswith(f"{L}_1280.engine")
    assert mm.failed_engine.kind == "dynamic" and mm.shape == (1920, 992)            # the project's input, kept
    assert mm.rect_fallback_reason == (f"{dyn_engine_name(L)} could not load (RuntimeError: engine deserialization "
                                       f"failed): the static {L}_1280.engine runs")


class _RenderRaises(_GuiUi):
    def render_frame(self, *a, **k):
        self.calls.append(("render_frame", a))
        raise RuntimeError("render_frame raised")


def test_a_load_that_raises_still_rolls_back_and_lets_the_loop_run(models):
    """fitrecheck B1: the window's render raises inside an exact load (« Use it »).  Before: the requested input
    stayed (Save would write it), _model_loading True and _model_loaded False -- the loop ran no inference again,
    and no new request was taken.  Now: the input is given back, the old model runs, the caller hears False; the
    error still reaches the loop's boundary (its log, its streak)."""
    mc, settings, proc = _controller(models)
    mm, old = mc.model_manager, mc.model
    mc.ui = _RenderRaises()
    mc.camera = SimpleNamespace(snapshot=lambda: (False, None))
    done = []
    assert mc.request_setting(L, 1280, (1920, 992), on_done=done.append) is None
    with pytest.raises(RuntimeError, match="render_frame raised"):
        mc._drain_pending_model_switch()
    assert done == [False] and mc.model is old and proc.model is old
    assert mm.shape == (1920, 1056) and mm.imgsz == 1280 and settings.imgsz == 1280     # what Save writes: as before
    assert mm.loaded_engine().path.endswith(f"{L}_1920x1056.engine") and not mm.exact_input
    assert mc._model_loaded and not mc._model_loading and mc._pending_model_switch is None
    mc.ui = _GuiUi()                                                   # the window renders again: a new request
    assert mc.request_setting(L, 1280, (1920, 992), on_done=done.append) is None
    mc._drain_pending_model_switch()
    assert done == [False, True] and mm.loaded_engine().kind == "dynamic" and settings.yolo_shape == (1920, 992)


def test_an_on_done_that_raises_is_a_log_line_and_the_loop_runs(models, capsys):
    """fitrecheck B2: the caller's on_done (« Use it »'s, a swipe Apply's) raises.  Before: the drain raised before
    _model_loaded was put back -- the old model loaded, the loop ran no inference.  Now: one line in the log, and
    the switch completes, on a failed load as on a good one."""
    mc, settings, proc = _controller(models)
    mm, old = mc.model_manager, mc.model
    seen = []

    def on_done(ok):
        seen.append(ok)
        raise RuntimeError("on_done raised")

    _FakeYOLO.fail_on = (dyn_engine_name(L),)
    assert mc.request_setting(L, 1280, (1920, 992), on_done=on_done) is None
    assert mc._drain_pending_model_switch() is True
    assert seen == [False] and mc.model is old and proc.model is old and mc._model_loaded
    assert mm.shape == (1920, 1056) and settings.imgsz == 1280 and not mm.exact_input
    assert "[Model] the switch's on_done raised: RuntimeError: on_done raised" in capsys.readouterr().out
    mm_mod._FAILED_ENGINES.clear()
    _FakeYOLO.fail_on = ()
    mc._model_loading = False
    assert mc.request_setting(L, 1280, (1920, 992), on_done=on_done) is None
    assert mc._drain_pending_model_switch() is True
    assert seen == [False, True] and mc.model is not old and proc.model is mc.model and mc._model_loaded
    assert mm.loaded_engine().kind == "dynamic" and mm.shape == (1920, 992) and settings.yolo_shape == (1920, 992)
