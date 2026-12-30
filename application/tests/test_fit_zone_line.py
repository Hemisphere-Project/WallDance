"""#t-070 F2 in the app: (a) the line under the zone and « Use it » (never a build; #t-083: in STANDBY and in RUN),
the GUI's line and button; and the app's wiring of (b) the band and the readiness row naming the fitted input and
(c) the operator swipe's fitted candidates and their engine.  CPU only; ``engine_for`` (the dynamic engine's unit) is
replaced by a fake (``core.fit_input._engine_for``), the model switch by a recorder.  It proposes: nothing here
changes the input but « Use it »."""
from types import SimpleNamespace

import numpy as np
import pytest

import core.fit_input as F
from core.fit_input import LAPTOP_SEED
from core.foreground import FgBlob, FgFrame
from core.swipe import Candidate
from runtime import api

L, X = "yolo11l-pose", "yolo11x-pose"
FACADE_ROI = (135, 3, 965, 1771, 1296, 1776)      # stored_roi(): x, y, w, h, source w, source h (08/10 mur2)


class _Engines:
    """engine_for's stand-in: (model, (width, height)) -> a path, unless the model or shape is listed missing."""

    def __init__(self, missing=(), failed=()):
        self.missing, self.failed, self.calls, self.dirs = set(missing), set(failed), [], []

    def __call__(self, model, shape, models_dir=None):
        self.calls.append((model, shape))
        self.dirs.append(models_dir)
        if model in self.failed or shape in self.failed:
            return SimpleNamespace(path=None, kind="failed", reason="no engine: failed to load")
        if model in self.missing or shape in self.missing or (model, shape) in self.missing:
            return SimpleNamespace(path=None, kind=None, reason="no engine")
        return SimpleNamespace(path=f"/models/{model}_dyn.engine", kind="dynamic", reason="")


@pytest.fixture
def engines(monkeypatch):
    fake = _Engines()
    monkeypatch.setattr(F, "_engine_for", fake)
    return fake


def _app_cls():
    pytest.importorskip("torch")
    import app
    return app.WallDanceApp


class _Models:
    """The model controller's part « Use it » talks to: the switch request is recorded, never run."""

    def __init__(self, model=L, use_tensorrt=True, refuse=None):
        self.current_model_name = model
        self.loaded = SimpleNamespace(trt=True, engine=None, shape=None)    # what the model manager says runs
        self.model_manager = SimpleNamespace(models_dir="/nonexistent-models", use_tensorrt=use_tensorrt,
                                             get_engine_path=lambda m, sz, sh=None: f"/static/{m}_{sz}.engine",
                                             is_using_tensorrt=lambda: self.loaded.trt,
                                             loaded_engine=lambda: self.loaded.engine,
                                             effective_shape=lambda: self.loaded.shape)
        self.requests, self.refuse = [], refuse

    def request_setting(self, model, imgsz, shape, on_done=None):
        if self.refuse:
            return self.refuse
        self.requests.append((model, imgsz, tuple(shape) if shape else None, on_done))
        return None


def _app(*, state=api.SystemState.STANDBY, roi=FACADE_ROI, roi_enabled=True, dancer=None, imgsz=1536, shape=None,
         models=None):
    """A WallDanceApp without __init__: only what the fitted input reads."""
    A = _app_cls()
    a = object.__new__(A)
    a.settings = SimpleNamespace(roi_enabled=roi_enabled, imgsz=imgsz, yolo_shape=shape, confidence=0.15)
    a.roi = SimpleNamespace(state=SimpleNamespace(stored_roi=lambda: roi))
    a.calibration = SimpleNamespace(calibration_state={"dancer_step": {"height_px": dancer}} if dancer else {})
    a.models = models or _Models()
    a.system_state = state
    a.bus = api.EventBus()
    a.events = []
    a.bus.subscribe(a.events.append)
    a._fit_timing_table = LAPTOP_SEED
    return a


def _of(a, kind):
    return [e for e in a.events if isinstance(e, kind)]


# ============================================================================================ (a) the zone line
def test_the_line_shows_under_the_zone_once_a_zone_exists(engines):
    a = _app(dancer=108.0)
    a._fit_input_tick(now=10.0)
    (line,) = _of(a, api.FittedInput)
    assert line.state == "use" and line.use
    assert line.text == ("Network input 1920 x 1056 fits your zone: dancers about 117 px, a frame about 34 ms - "
                         "press 'Use it'")                            # 32 ms + 6 %: the dynamic engine runs it here
    assert engines.calls[-1] == (L, (1056, 1920))
    assert set(engines.dirs) == {"/nonexistent-models"}             # the model manager's folder, as the load path
    a._fit_input_tick(now=10.5)                       # once a second ...
    a._fit_input_tick(now=12.0)                       # ... and only when it changed
    assert len(_of(a, api.FittedInput)) == 1
    a.system_state = api.SystemState.RUN              # #t-083: RUN, the same proposal, to press, its cost said
    a._fit_input_tick(now=13.1)
    assert _of(a, api.FittedInput)[-1].text.endswith("- 'Use it' switches now: a few s without tracking")
    assert _of(a, api.FittedInput)[-1].state == "use_run" and _of(a, api.FittedInput)[-1].use


def test_no_zone_no_line(engines):
    a = _app(roi_enabled=False)
    a._fit_input_tick(now=1.0)
    (line,) = _of(a, api.FittedInput)
    assert line.text == "" and line.state == "none" and not line.use
    a = _app(roi=(0, 0, 0, 0, 1296, 1776))
    a._fit_input_tick(now=1.0)
    assert _of(a, api.FittedInput)[-1].state == "none"


def test_a_redrawn_zone_or_a_measured_dancer_changes_the_line_never_the_input(engines):
    a = _app()
    a._fit_input_tick(now=1.0)
    assert "dancers not measured yet" in _of(a, api.FittedInput)[-1].text
    a.calibration.calibration_state = {"dancer_step": {"height_px": 116.0}}      # the dancer step kept
    a._fit_input_tick(now=2.1)                       # a floor, not a target: the facade's best stays (fitfix)
    assert _of(a, api.FittedInput)[-1].text.startswith("Network input 1920 x 1056 fits your zone: dancers about 126")
    a.roi.state.stored_roi = lambda: (0, 0, 1800, 700, 1920, 1080)               # the zone redrawn, wide
    a._fit_input_tick(now=3.2)
    assert _of(a, api.FittedInput)[-1].text.startswith("Network input 768 x 1920 fits your zone: dancers about 124")
    assert a.settings.yolo_shape is None and a.settings.imgsz == 1536 and a.models.requests == []   # nothing set


def test_the_line_without_an_engine_says_what_runs_and_no_build_in_run(monkeypatch):
    monkeypatch.setattr(F, "_engine_for", _Engines(missing={L}))
    a = _app(dancer=108.0)
    a._fit_input_tick(now=1.0)
    line = _of(a, api.FittedInput)[-1]
    assert line.state == "no_engine" and not line.use                 # nothing to press
    assert line.text.endswith("- no engine for 1920 x 1056 on this laptop - the app keeps 1536")
    assert "build" not in line.text
    a.system_state = api.SystemState.RUN
    a._fit_input_tick(now=2.1)
    line = _of(a, api.FittedInput)[-1]
    assert line.text == ("Network input 1920 x 1056 would fit your zone - no engine for 1920 x 1056 on this laptop "
                         "- the app keeps 1536") and not line.use


def test_the_line_after_the_fitted_input_failed_to_load(monkeypatch):
    monkeypatch.setattr(F, "_engine_for", _Engines(failed={(992, 1920)}))
    a = _app(roi=(135, 3, 900, 1771, 1296, 1776), shape=(1920, 1056))      # redrawn: 1920 x 992, dynamic only
    a._fit_input_tick(now=1.0)
    line = _of(a, api.FittedInput)[-1]
    assert (line.text, line.state, line.use) == ("The fitted input 1920 x 992 could not load on this laptop: the "
                                                 "app keeps 1920 x 1056", "no_engine", False)
    a._cb_use_fitted_input()                          # a remote press: nothing queued, the same words
    assert a.models.requests == []
    assert _of(a, api.Toast)[-1].message == ("Use it: the fitted input 1920 x 992 could not load on this laptop - "
                                             "the app keeps 1920 x 1056")


def test_the_line_when_the_fitted_input_runs(engines):
    a = _app(dancer=108.0, shape=(1920, 1056))
    a._fit_input_tick(now=1.0)
    line = _of(a, api.FittedInput)[-1]
    assert line.state == "runs" and not line.use and line.text.endswith("- it runs now")


def test_use_it_in_standby_reloads_at_the_fitted_input(engines):
    a = _app(dancer=108.0)
    a._cb_use_fitted_input()
    (req,) = a.models.requests
    assert req[:3] == (L, 1536, (1920, 1056))          # the project's model, its square kept, (height, width)
    assert _of(a, api.Toast)[-1].message == ("Network input 1920 x 1056: the model reloads, a few seconds "
                                             "without tracking - wait for the picture to move again")
    a.settings.yolo_shape = (1920, 1056)              # what _attach_model sets once the engine loaded
    a.models.loaded = SimpleNamespace(trt=True, shape=(1920, 1056),
                                      engine=SimpleNamespace(path=f"/models/{L}_dyn.engine", kind="dynamic"))
    req[3](True)
    assert _of(a, api.Toast)[-1].message == "Network input 1920 x 1056 runs now - it saves itself after 10 s of RUN with FPS out of the red (FPS red: relaunch the app without saving)"


def test_use_it_failed_load_says_what_runs(engines):
    a = _app(dancer=108.0)
    a._cb_use_fitted_input()
    a.models.requests[0][3](False)                    # the load failed: the old input runs
    assert _of(a, api.Toast)[-1].message == ("The fitted input 1920 x 1056 could not load: the app keeps 1536 - "
                                             "nothing to do")


@pytest.mark.parametrize("how", ["pytorch", "no engine", "square"])
def test_use_it_is_green_only_when_tensorrt_runs_the_fitted_input(engines, how):
    """#t-070 fitfix (the review's blocker): a model loaded is not enough -- PyTorch at the rectangle, or the
    square, is never a green « runs now »."""
    a = _app(dancer=108.0)
    a._cb_use_fitted_input()
    a.settings.yolo_shape = (1920, 1056) if how != "square" else None
    a.models.loaded = {
        "pytorch": SimpleNamespace(trt=False, shape=(1920, 1056), engine=None),
        "no engine": SimpleNamespace(trt=True, shape=(1920, 1056), engine=None),
        "square": SimpleNamespace(trt=True, shape=None, engine=SimpleNamespace(path="/m/l_1536.engine")),
    }[how]
    a.models.requests[0][3](True)
    toasts = [t.message for t in _of(a, api.Toast)]
    assert not any("runs now" in t for t in toasts)
    assert toasts[-1].startswith("The fitted input 1920 x 1056 could not load: the app keeps ")


def test_use_it_in_run_reloads_at_the_fitted_input(engines):
    """#t-083 (was « refused in RUN »): the operator's press in RUN reloads, the downtime accepted; held out of the
    autosave as in STANDBY (#t-080)."""
    a = _app(state=api.SystemState.RUN, dancer=108.0)
    a._cb_use_fitted_input()
    (req,) = a.models.requests
    assert req[:3] == (L, 1536, (1920, 1056))
    assert _of(a, api.Toast)[-1].message == ("Network input 1920 x 1056: the model reloads, a few seconds "
                                             "without tracking - wait for the picture to move again")
    assert a._use_it_hold == {"ran": False, "run_t": None, "ok_t": None}


def test_use_it_in_run_never_builds(monkeypatch):
    monkeypatch.setattr(F, "_engine_for", _Engines(missing={L}))
    a = _app(state=api.SystemState.RUN, dancer=108.0)
    a._cb_use_fitted_input()
    assert a.models.requests == []
    assert _of(a, api.Toast)[-1].message == "Use it: no engine for 1920 x 1056 on this laptop - the app keeps 1536"


def test_use_it_waits_for_a_seamless_switch_under_way(engines):
    for state in (api.SystemState.STANDBY, api.SystemState.RUN):
        a = _app(state=state, dancer=108.0)
        a.swipe_switch = SimpleNamespace(busy=lambda: "loading")
        a._cb_use_fitted_input()
        assert a.models.requests == []
        assert _of(a, api.Toast)[-1].message == ("Use it: a model switch is under way - nothing changed; press "
                                                 "Use it again once it ends")


def test_use_it_never_builds(monkeypatch):
    monkeypatch.setattr(F, "_engine_for", _Engines(missing={L}))
    a = _app(dancer=108.0)
    a._cb_use_fitted_input()
    assert a.models.requests == []
    assert _of(a, api.Toast)[-1].message == "Use it: no engine for 1920 x 1056 on this laptop - the app keeps 1536"


def test_use_it_other_refusals(engines):
    a = _app(roi_enabled=False)
    a._cb_use_fitted_input()
    assert _of(a, api.Toast)[-1].message == "Use it: no zone to fit - tick Enable ROI and draw the zone (1 Rig)"
    a = _app(dancer=108.0, shape=(1920, 1056))
    a._cb_use_fitted_input()
    assert _of(a, api.Toast)[-1].message == "Use it: 1920 x 1056 runs already - nothing to do"
    a = _app(dancer=108.0, models=_Models(use_tensorrt=False))
    a._cb_use_fitted_input()
    assert _of(a, api.Toast)[-1].message == ("Use it: TensorRT is off - tick TensorRT (Advanced > Model), then "
                                             "press Use it again")
    a = _app(dancer=108.0, models=_Models(refuse="a model load is already in progress"))
    a._cb_use_fitted_input()
    assert _of(a, api.Toast)[-1].message == ("Use it: a model load is already in progress - 1536 keeps running, "
                                             "nothing changed; Check readiness (2 Calibrate) says what is missing")


def test_use_it_is_a_heavy_command_wired_to_the_app():
    from services.remote_api import HEAVY, POLICY
    assert POLICY["UseFittedInput"] == HEAVY          # a remote press: STANDBY only (#t-083: the operator's, in RUN too)
    import inspect
    src = inspect.getsource(_app_cls()._register_command_handlers)
    assert "api.UseFittedInput" in src and "_cb_use_fitted_input" in src


def test_the_main_loop_ticks_the_line():
    import inspect
    from runtime.main_loop import MainLoop
    assert '"_fit_input_tick"' in inspect.getsource(MainLoop._tick)


# ------------------------------------------------------------------------------------------------- the GUI
dpg = pytest.importorskip("dearpygui.dearpygui")


class _Gui:
    def __init__(self, theme, texture, config):
        self.config = config
        self.callbacks = {}
        self.expert_mode = False
        self.video_width, self.video_height = 640, 480
        self.frame_texture_tag = texture
        self._middle_height = 600
        self._icon_font = None
        self._theme = theme

    def __getattr__(self, name):
        if name.endswith("_theme"):
            return self._theme
        if name.startswith(("_on_", "_toggle", "on_")):
            return lambda *a, **k: None
        raise AttributeError(name)


def _build(gui_obj=None):
    import gui_builder
    dpg.create_context()
    theme = dpg.add_theme()
    with dpg.texture_registry():
        tex = dpg.add_dynamic_texture(4, 4, [0.0] * 64)
    g = gui_obj or _Gui(theme, tex, {"roi_enabled": True})
    if gui_obj is not None:
        g._btn_standby_theme = theme
    gui_builder.build_ui(g)
    return g


def test_the_line_and_use_it_sit_under_the_zone_hidden_until_there_is_one():
    _build()
    try:
        assert dpg.does_item_exist("roi_fit_text") and dpg.does_item_exist("roi_fit_use_btn")
        assert dpg.get_item_configuration("roi_fit_use_btn")["label"] == "Use it"
        assert not dpg.is_item_shown("roi_fit_text") and not dpg.is_item_shown("roi_fit_use_btn")
        panel = dpg.get_item_parent("roi_fit_text")
        while panel and dpg.get_item_alias(panel) != "section_roi":
            panel = dpg.get_item_parent(panel)
        assert panel, "the line sits in the Region of Interest section (1 Rig)"
        kids = dpg.get_item_children(panel, 1)
        assert kids.index(dpg.get_alias_id("roi_rect_text")) < kids.index(dpg.get_alias_id("roi_fit_text"))
    finally:
        dpg.destroy_context()


def test_the_gui_shows_the_line_and_use_it_reaches_the_command():
    from gui import WallDanceGUI
    from ui.adapter import DpgUiAdapter
    pressed = []
    _build()
    try:
        me = SimpleNamespace(callbacks={"on_fit_use": lambda: pressed.append(True)})
        btn = lambda: dpg.get_item_configuration("roi_fit_use_btn")                                  # noqa: E731
        WallDanceGUI.show_fitted_input(me, "use", "Network input 1920 x 1056 fits your zone: ...", True)
        assert dpg.is_item_shown("roi_fit_text") and dpg.is_item_shown("roi_fit_use_btn")
        assert btn()["label"] == "Use it" and btn()["enabled"]
        assert dpg.get_value("roi_fit_text").startswith("Network input 1920 x 1056")
        WallDanceGUI._on_fit_use(me)
        assert pressed == [True]
        # #t-083: in RUN the button shows too (was hidden), its label says the cost
        WallDanceGUI.show_fitted_input(me, "use_run", "Network input 1920 x 1056 fits your zone: ...", True)
        assert dpg.is_item_shown("roi_fit_use_btn") and btn()["enabled"]
        assert btn()["label"] == "Use it - a few s without tracking"
        # no engine for it: shown, disabled, saying so -- never a build
        WallDanceGUI.show_fitted_input(me, "no_engine", "Network input ... no engine", False)
        assert dpg.is_item_shown("roi_fit_text") and dpg.is_item_shown("roi_fit_use_btn")
        assert btn()["label"] == "Use it - no engine on this laptop" and not btn()["enabled"]
        WallDanceGUI.show_fitted_input(me, "runs", "Network input ... it runs now", False)
        assert not dpg.is_item_shown("roi_fit_use_btn")
        WallDanceGUI.show_fitted_input(me, "none", "", False)
        assert not dpg.is_item_shown("roi_fit_text")
    finally:
        dpg.destroy_context()
    import inspect
    src = inspect.getsource(DpgUiAdapter)
    assert '"on_fit_use": lambda: submit(api.UseFittedInput())' in src
    assert "api.FittedInput: lambda e: self.gui.show_fitted_input(e.state, e.text, e.use)" in src


# ================================================================ (b) and (c): the app's wiring
def _fg(r, w=1296, h=1776):
    ds = 4
    m = np.zeros((h // ds, w // ds), np.uint8)
    m[int(r[1]) // ds:int(r[3]) // ds, int(r[0]) // ds:int(r[2]) // ds] = 1
    area = float((r[2] - r[0]) * (r[3] - r[1]))
    return FgFrame(m, 0.0, 0.0, ds, blobs=[FgBlob(x=(r[0] + r[2]) / 2, y=(r[1] + r[3]) / 2, area=area, mass=area,
                                                   bbox=tuple(float(v) for v in r))])


def test_the_live_band_tick_names_the_fitted_input(engines):
    a = _app(imgsz=1280)
    r = (200.0, 300.0, 240.0, 404.0)
    a.processor = SimpleNamespace(last_raw_boxes=None, last_fg=_fg(r), last_lb_scale=1280 / 1771,
                                  settings=a.settings)
    for i in range(60):
        a.processor.last_raw_boxes = [(*r, 0.4)]
        a._dancer_band_tick(now=i * 0.05)
    band = _of(a, api.DancerBand)[-1]
    assert band.state == "warn"
    assert band.text == ("dancer ~75 px at 1280: too small for this input - 1920 x 1056 fits your zone (~113 px): "
                         "'Use it' under the zone (1 Rig)")
    a.system_state = api.SystemState.RUN
    for i in range(60, 90):
        a.processor.last_raw_boxes = [(*r, 0.4)]
        a._dancer_band_tick(now=i * 0.05)
    assert _of(a, api.DancerBand)[-1].text.endswith("'Use it' under the zone (1 Rig) - a few s without tracking")


def test_the_app_names_the_fitted_input_in_the_readiness_row(engines):
    now = 1e6
    tip = "1920 x 1056 fits your zone (~113 px): 'Use it' under the zone (1 Rig)"
    a = _app(dancer=104.0, imgsz=1280)
    assert a._fit_readiness_tip((104.0, 200, now), 1280 / 1771) == tip
    assert _app(roi_enabled=False)._fit_readiness_tip((104.0, 200, now), 0.72) is None


def test_the_net_input_row_names_the_size_use_it_offers_or_none(engines):
    """#t-093, the evening of 8/12: the line under the zone said one size and the « net input » row another."""
    import inspect
    a = _app(dancer=104.0, imgsz=1280)
    a._fit_input_tick(now=0.0)
    line = _of(a, api.FittedInput)[-1]
    assert line.use and "1920 x 1056" in line.text
    assert a._fit_offer() == "1920 x 1056 fits your zone: 'Use it' under the zone (1 Rig)"
    a.system_state = api.SystemState.RUN
    assert a._fit_offer().endswith("(1 Rig) - a few s without tracking")
    assert _app(roi_enabled=False)._fit_offer() == ""                          # no zone
    assert _app(dancer=104.0, shape=(1920, 1056))._fit_offer() == ""           # it runs
    engines.missing.add(L)
    assert _app(dancer=104.0, imgsz=1280)._fit_offer() == ""                   # nothing to press
    src = inspect.getsource(_app_cls()._build_readiness_report)
    assert "offer=self._fit_offer()" in src


def test_the_app_gives_the_swipe_the_fitted_inputs_and_the_dynamic_engine(engines, monkeypatch):
    a = _app(dancer=108.0)
    a.swipe = SimpleNamespace(models=(X, L))
    assert a._swipe_fitted_shapes() == {X: (1920, 1056), L: (1920, 1056)}
    path = a._swipe_engine_path(Candidate(L, 1536, (1920, 1056)))     # no static engine: engine_for's
    assert path == f"/models/{L}_dyn.engine" and engines.calls[-1] == (L, (1056, 1920))
    monkeypatch.setattr("os.path.exists", lambda p: p.startswith("/static/"))
    assert a._swipe_engine_path(Candidate(L, 1536, (1920, 1056))) == f"/static/{L}_1536.engine"   # static first
    import inspect
    init = inspect.getsource(_app_cls().__init__)
    assert "fitted=self._swipe_fitted_shapes" in init and "engine_path=self._swipe_engine_path" in init
