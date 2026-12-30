"""#t-080 (Thomas, 8/12): « autosave on any changes and auto "save to project" on successful calibration ».

On site, two Calibrates were left unsaved (one until a remote save 4 min later): a relaunch would have lost them.
Now (runtime/autosave.py):

- every setting change (a command, a ROI drag, a mask paint) is saved by itself a few seconds after the LAST one,
  as Ctrl+S writes it (same file naming: the Config version list is the way back), only when the config differs
  from the last save or load, written off the main loop;
- the autosaves of one stretch of work replace each other within 10 min of the stretch's first; explicit saves
  and Calibrate's own always add a version and close the stretch;
- a successful Calibrate saves at once (config, then its empty-wall plate); a stopped or cancelled one saves
  nothing; on a played recording too;
- held out of the automatic saves: the height guard's own height (the last height someone set is written) and an
  unconfirmed « Use it » (saved once FPS stayed out of the red for 10 s of RUN);
- nothing is written before a project is loaded, by a load, or while something is busy; a failed write logs one
  line and is tried again at the next change.

Headless: the real AutoSaver, ConfigStore (on tmp_path), ConfigManager, CalibrationFlows (X2b's rig),
FrameProcessor's height guard and the app's own autosave methods on a duck-typed app.
"""
from __future__ import annotations

import json
import os
import threading
import types
from types import SimpleNamespace

import pytest

from core.config_store import ConfigStore
from runtime import api
try:                                   # the real « Use it » rig (model controller + fake YOLO), as a fixture here
    import test_fit_use_it_failures as F
    from test_fit_use_it_failures import models  # noqa: F401 - the fixture
except Exception:  # noqa: BLE001 - no torch: those two tests skip
    F = None
from runtime.autosave import (AUTOSAVE_COALESCE_S, AUTOSAVE_DEBOUNCE_S, FPS_RED_AT, NOT_A_SETTING,
                              USE_IT_HOLD_S, AutoSaver, saved_label)


# ------------------------------------------------------------------------------------------- the rig
class _Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def _saver(tmp_path, live, *, threaded=False, busy=None, write=None, clock=None):
    """An AutoSaver on a real ConfigStore; ``live`` is the session's config (the payload)."""
    store = ConfigStore(config_dir=str(tmp_path / "projects"))
    clock = clock or _Clock()
    status = []
    s = AutoSaver(snapshot=lambda: ("proj", dict(live), dict(live)),
                  write=write or (lambda project, payload: store.save(project, payload,
                                                                      meta={"saved_by": "autosave"})),
                  busy=busy or (lambda: None), on_status=lambda text, state: status.append((text, state)),
                  clock=clock, threaded=threaded)
    s.loaded("proj", dict(live), dict(live))
    return SimpleNamespace(s=s, store=store, clock=clock, status=status, live=live)


def _versions(store, project="proj"):
    return [p for _d, p in store.project_history(project).configs]


def _read(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


# ------------------------------------------------------------------------------------------- 1. debounce
def test_a_slider_drag_is_one_save_a_few_seconds_after_its_last_step(tmp_path):
    r = _saver(tmp_path, {"gamma": 1.0})
    for i in range(10):                                  # a drag: one step every 0.2 s
        r.live["gamma"] = 1.0 + i / 10
        r.s.touch()
        r.s.tick()
        assert _versions(r.store) == []                  # never during the drag
        r.clock.t += 0.2
    r.clock.t += AUTOSAVE_DEBOUNCE_S - 0.3
    r.s.tick()
    assert _versions(r.store) == []                      # not yet: 2.9 s after the last step
    r.clock.t += 0.2
    r.s.tick()
    (v,) = _versions(r.store)
    data = _read(v)
    assert data["gamma"] == pytest.approx(1.9) and data["_meta"]["saved_by"] == "autosave"
    assert data["_meta"]["filename"] == os.path.basename(v) and v.endswith(".json")
    assert r.status[-1][1] == "saved" and r.status[-1][0].startswith("saved ")


def test_nothing_is_written_when_the_config_did_not_change(tmp_path):
    r = _saver(tmp_path, {"gamma": 1.0})
    r.s.touch()                                          # a command that changed nothing (same value)
    r.clock.t += 10
    r.s.tick()
    r.live["gamma"] = 2.0
    r.s.touch()
    r.live["gamma"] = 1.0                                # changed back before the save
    r.clock.t += 10
    r.s.tick()
    assert _versions(r.store) == [] and r.s.saves == 0


# ------------------------------------------------------------------------------------------- 2. coalescing
def test_autosaves_within_ten_minutes_replace_each_other_and_an_explicit_save_closes_the_stretch(tmp_path):
    r = _saver(tmp_path, {"gamma": 1.0})

    def change(v, wait=5.0):
        r.live["gamma"] = v
        r.s.touch()
        r.clock.t += wait
        r.s.tick()

    change(1.1)
    (first,) = _versions(r.store)
    r.clock.t += 60
    change(1.2)
    (second,) = _versions(r.store)                        # replaced: one autosave of this stretch
    assert second != first and not os.path.exists(first) and _read(second)["gamma"] == 1.2
    r.clock.t += AUTOSAVE_COALESCE_S                      # past 10 min after the stretch's FIRST autosave
    change(1.3)
    assert len(_versions(r.store)) == 2                   # a new stretch: the last state of the old one stays
    third = _versions(r.store)[0]
    # an explicit save (Ctrl+S) adds a version and closes the stretch: the next autosave never replaces it
    r.live["gamma"] = 1.4
    explicit = r.store.save("proj", dict(r.live))
    r.s.saved("proj", dict(r.live), dict(r.live))
    change(1.5)
    vs = _versions(r.store)
    assert len(vs) == 4 and explicit in vs and third in vs
    assert _read(vs[0])["gamma"] == 1.5


def test_the_first_autosave_after_a_load_never_replaces_a_file_of_another_session(tmp_path):
    r = _saver(tmp_path, {"gamma": 1.0})
    old = r.store.save("proj", {"gamma": 1.0})          # what the session loaded
    r.s.loaded("proj", {"gamma": 1.0}, {"gamma": 1.0})
    r.live["gamma"] = 1.1
    r.s.touch()
    r.clock.t += 5
    r.s.tick()
    assert len(_versions(r.store)) == 2 and os.path.exists(old)


# ------------------------------------------------------------------------------------------- 3. off the loop, failures, busy
def test_the_write_runs_off_the_main_loop_and_lands_at_the_next_tick(tmp_path):
    gate, threads = threading.Event(), []
    store = ConfigStore(config_dir=str(tmp_path / "projects"))

    def slow_write(project, payload):
        threads.append(threading.get_ident())
        gate.wait(5)
        return store.save(project, payload)

    r = _saver(tmp_path, {"gamma": 1.0}, threaded=True, write=slow_write)
    r.live["gamma"] = 2.0
    r.s.touch()
    r.clock.t += 5
    assert r.s.tick() is True                             # started: the loop goes on at once
    assert r.status[-1] == ("saving...", "saving") and r.s.pending
    r.s.tick()                                            # still writing: nothing blocks
    assert threads and threads[0] != threading.get_ident()
    gate.set()
    r.s.wait_idle()
    assert r.s.saves == 1 and r.status[-1][1] == "saved" and not r.s.pending


def test_a_failed_write_logs_one_line_and_the_next_change_tries_again(tmp_path, capsys):
    fails = [OSError("disk full")]
    store = ConfigStore(config_dir=str(tmp_path / "projects"))

    def write(project, payload):
        if fails:
            raise fails.pop()
        return store.save(project, payload)

    r = _saver(tmp_path, {"gamma": 1.0}, write=write)
    r.live["gamma"] = 2.0
    r.s.touch()
    r.clock.t += 5
    r.s.tick()
    out = capsys.readouterr().out
    assert out.count("[Autosave] NOT saved") == 1 and "disk full" in out
    assert r.status[-1] == ("NOT saved", "failed") and r.s.last_error
    r.clock.t += 60
    r.s.tick()                                            # no retry loop: it waits for the next change
    assert _versions(store) == []
    r.live["gamma"] = 2.5
    r.s.touch()
    r.clock.t += 5
    r.s.tick()
    (v,) = _versions(store)
    assert _read(v)["gamma"] == 2.5 and r.status[-1][1] == "saved"


def test_a_raising_snapshot_never_reaches_the_main_loop(tmp_path):
    r = _saver(tmp_path, {"gamma": 1.0})
    r.s.snapshot = lambda: 1 / 0
    r.s.touch()
    r.clock.t += 5
    assert r.s.tick() is False and r.status[-1][1] == "failed"


def test_nothing_goes_while_something_is_busy_then_it_goes(tmp_path):
    why = ["a Calibrate"]
    r = _saver(tmp_path, {"gamma": 1.0}, busy=lambda: why[0])
    r.live["gamma"] = 2.0
    r.s.touch()
    r.clock.t += 30
    r.s.tick()
    assert _versions(r.store) == []
    why[0] = None
    r.s.tick()
    assert len(_versions(r.store)) == 1


def test_nothing_is_written_without_a_project(tmp_path):
    r = _saver(tmp_path, {"gamma": 1.0})
    r.s.unloaded()                                        # Start blank / the picker
    r.live["gamma"] = 2.0
    r.s.touch()
    r.clock.t += 30
    r.s.tick()
    r.s.flush()
    assert _versions(r.store) == [] and r.s.status == ""


def test_a_quit_right_after_a_change_keeps_it(tmp_path):
    r = _saver(tmp_path, {"gamma": 1.0}, threaded=True)
    r.live["gamma"] = 2.0
    r.s.touch()
    r.clock.t += 0.5                                      # before its few seconds
    r.s.flush()
    (v,) = _versions(r.store)
    assert _read(v)["gamma"] == 2.0


def test_the_label_says_the_day_when_it_is_not_today():
    from datetime import datetime
    assert saved_label(datetime(2026, 12, 8, 21, 4, 12), datetime(2026, 12, 8, 23, 0)) == "saved 21:04:12"
    assert saved_label(datetime(2026, 12, 7, 21, 4, 12), datetime(2026, 12, 8, 23, 0)) == "saved 07/12 21:04"


# ------------------------------------------------------------------------------------------- 4. the commands
def test_setting_commands_arm_it_and_the_others_do_not():
    pytest.importorskip("torch")
    import app as A
    a = object.__new__(A.WallDanceApp)
    touched = []
    a.configs = SimpleNamespace(autosave=SimpleNamespace(touch=lambda now=None: touched.append(1)))
    rt = api.RuntimeAPI()
    rt.on_executed = a._autosave_command
    rt.register(api.SetConfidence, lambda c: None)
    rt.register(api.StartCalibration, lambda c: None)
    rt.register(api.SaveConfig, lambda c: None)
    rt.register(api.PlaybackControl, lambda c: 1 / 0)       # a failing handler: still observed, never raised
    rt.submit(api.StartCalibration())
    rt.submit(api.SaveConfig())
    assert rt.drain() == 2 and touched == []
    rt.submit(api.SetConfidence(0.2))
    rt.drain()
    assert touched == [1]
    # every name in NOT_A_SETTING is a real command (a renamed command would arm the autosave silently)
    commands = {c.__name__ for c in vars(api).values() if isinstance(c, type) and issubclass(c, api.Command)}
    assert NOT_A_SETTING <= commands, NOT_A_SETTING - commands


# ------------------------------------------------------------------------------------------- 5. the manager: load, explicit, Calibrate
def _manager(tmp_path, live, masked=None):
    pytest.importorskip("torch")
    from runtime.config_manager import ConfigManager

    class _Models:
        current_model_name = "yolo11l-pose"
        _model_loading = False
        _trt_requested = False
        _pending_model_switch = _pending_trt_switch = _pending_trt_build = None
        _pending_model_for_trt_build = None

        def __init__(self):
            self.model_manager = SimpleNamespace(set_imgsz=lambda v: None, set_shape=lambda s: None,
                                                 is_using_tensorrt=lambda: False, effective_shape=lambda: None,
                                                 shape=None, rect_fallback_reason="")

        def _load_model_with_progress(self, name, force_pt=False):
            return True

    mgr = ConfigManager(
        models=_Models(),
        cameras=SimpleNamespace(_set_camera_frame_callback=lambda cb: None, _open_camera=lambda s: None,
                                _attempt_camera_connect=lambda s: False),
        recording=SimpleNamespace(_update_recording_ui=lambda: None),
        recorder=SimpleNamespace(stop_recording=lambda: None, stop_playback=lambda: None,
                                 set_project=lambda p: None),
        camera=SimpleNamespace(state=SimpleNamespace(is_open=False, source="0")), unified_camera=None,
        use_unified=False, settings=SimpleNamespace(imgsz=1280, confidence=0.15, yolo_shape=None),
        ui=SimpleNamespace(available=False),
        watchdog=lambda: SimpleNamespace(push_busy=lambda n: None, pop_busy=lambda: None),
        apply_config=lambda cfg: live.update({k: v for k, v in cfg.items() if k in live}),
        saveable_config=lambda: dict(live), request_reprocess=lambda: None,
        auto_saveable_config=masked)
    mgr.config_store = ConfigStore(config_dir=str(tmp_path / "projects"))
    mgr.autosave.threaded = False
    mgr.autosave.clock = _Clock()
    return mgr


LIVE = {"camera_source": "0", "model": "yolo11l-pose", "yolo_imgsz": 1280, "use_tensorrt": False,
        "confidence": 0.15, "gamma": 1.0, "person_height_px": 500}


def test_a_project_load_writes_nothing_even_with_values_the_app_set_by_itself(tmp_path):
    live = dict(LIVE)
    mgr = _manager(tmp_path, live)
    path = mgr.config_store.save("showA", {**LIVE, "gamma": 9.9})     # gamma out of range: clamped at load
    assert not mgr.project_loaded
    mgr.autosave.touch()                                  # nothing loaded: ignored
    assert mgr._execute_project_switch(path)
    assert mgr.project_loaded and mgr._current_project == "showA"
    live["preview_scale"] = 0.7                           # what the app sets by itself after the load
    clock = mgr.autosave.clock
    clock.t += 60
    mgr.autosave.tick()                                   # no operator change: nothing armed
    assert len(_versions(mgr.config_store, "showA")) == 1
    mgr.autosave.touch()                                  # a command that changed nothing it saves...
    live.pop("preview_scale")
    clock.t += 60
    mgr.autosave.tick()
    assert len(_versions(mgr.config_store, "showA")) == 1  # ... equal to what the load left: nothing written
    live["gamma"] = 1.3                                    # the operator's change
    mgr.autosave.touch()
    clock.t += 5
    mgr.autosave.tick()
    vs = _versions(mgr.config_store, "showA")
    assert len(vs) == 2 and _read(vs[0])["profiles"]["show"]["gamma"] == 1.3
    assert mgr.current_config_path == vs[0]


def test_start_blank_stops_it_and_new_projects_first_save_starts_it(tmp_path):
    live = dict(LIVE)
    mgr = _manager(tmp_path, live)
    path = mgr.config_store.save("showA", dict(LIVE))
    assert mgr._execute_project_switch(path)
    mgr.models._load_default_model_startup = lambda: True
    mgr._inherit_camera_rig = lambda: None
    mgr._start_from_code_defaults = lambda: {}
    assert mgr._cb_project_blank()
    assert not mgr.project_loaded                          # showA is never written with the blank session's values
    live["gamma"] = 2.0
    mgr.autosave.touch()
    mgr.autosave.clock.t += 30
    mgr.autosave.tick()
    assert len(_versions(mgr.config_store, "showA")) == 1
    assert mgr._cb_do_save_config("newone")                # New project: saved at once under its name
    assert mgr.project_loaded and mgr.autosave.project == "newone"


def test_a_calibrate_save_adds_a_version_after_an_autosave_and_never_without_a_project(tmp_path):
    live = dict(LIVE)
    mgr = _manager(tmp_path, live)
    assert mgr.save_calibration() is False                 # no project loaded
    path = mgr.config_store.save("showA", dict(LIVE))
    assert mgr._execute_project_switch(path)
    live["gamma"] = 1.2
    mgr.autosave.touch()
    mgr.autosave.clock.t += 5
    mgr.autosave.tick()                                    # an autosave
    live["gamma"] = 1.4                                    # Calibrate's gamma
    assert mgr.save_calibration() is True
    vs = _versions(mgr.config_store, "showA")
    assert len(vs) == 3 and _read(vs[0])["_meta"]["saved_by"] == "calibrate"
    live["gamma"] = 1.5                                    # the next autosave adds (Calibrate's is never replaced)
    mgr.autosave.touch()
    mgr.autosave.clock.t += 5
    mgr.autosave.tick()
    vs2 = _versions(mgr.config_store, "showA")
    assert len(vs2) == 4 and vs[0] in vs2


# ------------------------------------------------------------------------------------------- 6. a successful Calibrate saves itself
def _x2b():
    pytest.importorskip("torch")
    import test_x2b_card_wall_light as x2b
    return x2b


def _plates(tmp_path):
    d = tmp_path / "proj" / "plates"
    return sorted(p.name for p in d.iterdir()) if d.exists() else []


@pytest.mark.parametrize("playing", [False, True])
def test_a_calibrate_that_ends_with_its_card_saves_the_project_and_its_plate(tmp_path, playing):
    x2b = _x2b()
    r = x2b._rig(tmp_path, playing=playing, kind="flat", wall_check=False)
    saves = []

    def save():
        saves.append(len([e for e in r.events if isinstance(e, r.api.CalibReportCard)]))
        import app as app_mod
        app_mod._ConfigUiAdapter(r.app).show_save_indicator("Saved!")    # what a successful save says
        return True

    r.flows.save_on_success = save
    x2b._calibrate(r)
    assert saves == [1]                                   # once, right after its card
    x2b._frames(r, 60)                                    # the empty-wall picture ends: written to the project
    assert "latest.npz" in _plates(tmp_path)
    cards = [e for e in r.events if isinstance(e, r.api.CalibReportCard)]
    assert cards[-1].saved is True                        # the card that comes again says « Saved to project. »
    assert any(isinstance(e, r.api.ConfigSaved) and e.message == "Saved!" for e in r.events)


def test_a_calibrate_stopped_or_cancelled_saves_nothing(tmp_path):
    x2b = _x2b()
    r = x2b._rig(tmp_path, playing=True, kind="flat", wall_check=False)
    saves = []
    r.flows.save_on_success = lambda: saves.append(1) or True
    r.flows._cb_calibrate()
    x2b._frames(r, 3)
    r.flows._cb_calibrate()                               # pressed again: cancelled
    x2b._frames(r, 60)
    r.flows._cb_calibrate()
    x2b._frames(r, 3)
    r.flows._stop_for_person(None, None)                  # someone in view: stopped
    x2b._frames(r, 60)
    assert saves == [] and _plates(tmp_path) == []
    assert not [e for e in r.events if isinstance(e, r.api.CalibReportCard)]


def test_a_calibrate_whose_save_fails_keeps_save_to_project_and_its_plate_pending(tmp_path):
    x2b = _x2b()
    r = x2b._rig(tmp_path, playing=True, kind="flat", wall_check=False)
    r.flows.save_on_success = lambda: False                # the write failed (or no project)
    x2b._calibrate(r)
    x2b._frames(r, 60)
    assert _plates(tmp_path) == [] and r.flows._pending_plate is not None
    assert [e.saved for e in r.events if isinstance(e, r.api.CalibReportCard)] == [False, False]


# ------------------------------------------------------------------------------------------- 7. the guard, « Use it »
def _duck_app(live, saver=None):
    pytest.importorskip("torch")
    import app as A
    a = object.__new__(A.WallDanceApp)
    a._get_saveable_config = lambda: dict(live)
    a.processor = SimpleNamespace(_height_owned_px=None, height_before_guard_px=None)
    a.settings = SimpleNamespace(person_height_px=live["person_height_px"])
    a.tracker = SimpleNamespace(set_person_height=lambda v: None)
    a._request_reprocess = lambda: None
    a.configs = SimpleNamespace(autosave=saver or SimpleNamespace(baseline_flat=dict(live), touch=lambda n=None: None))
    a.models = SimpleNamespace(_model_loading=False, _model_loaded=True, model=object())
    a.system_state = api.SystemState.STANDBY
    a.fps = 0.0
    return a


def test_the_guards_proposal_is_never_autosaved_until_used_then_it_is(tmp_path):
    pytest.importorskip("torch")
    from core.pipeline import FrameProcessor, ProcessingSettings
    proc = FrameProcessor(model=None, settings=ProcessingSettings(
        confidence=0.15, imgsz=640, use_fp16=False, enhance_enabled=False, enhance_lite=False,
        enhance_force=False, person_height_px=500, use_gpu_path=False))
    live = dict(LIVE)

    def saveable():
        return {**live, "person_height_px": proc.settings.person_height_px}

    holder = {}
    mgr = _manager(tmp_path, live, masked=lambda: holder["a"]._autosave_flat())
    a = _duck_app(live, saver=mgr.autosave)
    a.processor, a.settings = proc, proc.settings
    a._get_saveable_config = saveable
    holder["a"] = a
    mgr.saveable_config = saveable
    path = mgr.config_store.save("showA", dict(LIVE))
    assert mgr._execute_project_switch(path)

    # #t-082: the guard proposes 736, it never applies it -- nothing to hold back, nothing saved of it
    proc._height_follow = SimpleNamespace(_samples=[(proc._hold_now(), 736.0)])   # fresh evidence of that size
    proc._propose_person_height(500, 736.0, "someone near the lens")   # tonight's 736 px
    assert proc.height_proposal.value == 736 and proc.settings.person_height_px == 500
    live["gamma"] = 1.3                                                # the operator's change
    mgr.autosave.touch()
    mgr.autosave.clock.t += 5
    mgr.autosave.tick()
    saved = _read(_versions(mgr.config_store, "showA")[0])
    assert saved["person_height_px"] == 500 and saved["profiles"]["show"]["gamma"] == 1.3
    # « Use 736 px »: the operator's change, saved by the autosave
    a._sync = lambda *args: None
    a.bus = SimpleNamespace(publish=lambda e: None)
    a._cb_height_proposal(True, 736)
    assert proc.settings.person_height_px == 736 and proc.height_proposal is None
    mgr.autosave.touch()
    mgr.autosave.clock.t += 5
    mgr.autosave.tick()
    assert _read(_versions(mgr.config_store, "showA")[0])["person_height_px"] == 736
    # the operator sets the height: his, saved
    a._cb_person_height_change(620)
    mgr.autosave.touch()
    mgr.autosave.clock.t += 5
    mgr.autosave.tick()
    assert _read(_versions(mgr.config_store, "showA")[0])["person_height_px"] == 620


def test_use_it_is_saved_only_after_ten_seconds_of_run_out_of_the_red():
    live = dict(LIVE, yolo_shape="1920x1056")
    touched = []
    saver = SimpleNamespace(baseline_flat=dict(live), touch=lambda now=None: touched.append(now))
    a = _duck_app(live, saver)
    a._use_it_hold = {"ran": False, "run_t": None, "ok_t": None}      # pressed, the reload under way
    live["yolo_shape"] = "1920x992"                                     # « Use it » ran
    assert a._autosave_flat()["yolo_shape"] == "1920x1056"              # held back
    a._use_it_hold["ran"] = True                                        # _fit_use_done: it runs
    t = 0.0
    a.fps = 25.0
    for _ in range(60):                                                 # STANDBY: its FPS says nothing
        a._use_it_hold_tick(t)
        t += 0.5
    assert a._use_it_hold is not None and touched == []
    a.system_state = api.SystemState.RUN
    for _ in range(10):                                                 # 5 s of RUN out of the red...
        a._use_it_hold_tick(t)
        t += 0.5
    a.fps = FPS_RED_AT                                                  # ... then a red second: the count restarts
    a._use_it_hold_tick(t)
    t += 0.5
    a.fps = 18.0
    for _ in range(int(USE_IT_HOLD_S / 0.5)):
        a._use_it_hold_tick(t)
        t += 0.5
    assert a._use_it_hold is not None and touched == []                # 9.5 s: not yet
    a._use_it_hold_tick(t + 0.5)
    assert a._use_it_hold is None and touched == [t + 0.5]             # saved now (the autosave's few seconds)
    assert a._autosave_flat()["yolo_shape"] == "1920x992"


def test_use_it_red_then_relaunch_without_saving_never_saved_it():
    live = dict(LIVE, yolo_shape="1920x1056")
    saver = SimpleNamespace(baseline_flat=dict(live), touch=lambda now=None: None)
    a = _duck_app(live, saver)
    a._use_it_hold = {"ran": True, "run_t": None, "ok_t": None}
    live["yolo_shape"] = "1920x992"
    live["gamma"] = 1.5                                                 # another change, saved meanwhile
    a.system_state = api.SystemState.RUN
    a.fps = 7.0
    for i in range(100):
        a._use_it_hold_tick(i * 0.5)
    flat = a._autosave_flat()
    assert a._use_it_hold is not None and flat["yolo_shape"] == "1920x1056" and flat["gamma"] == 1.5
    # an explicit Save keeps it, as always, and nothing is held any more
    a._autosave_forget_holds()
    assert a._autosave_flat()["yolo_shape"] == "1920x992"


def test_use_it_holds_from_the_press_and_runs_into_the_hold(models):
    """The real « Use it » (test_fit_use_it_failures' rig): held from the press, its hold counts once it runs."""
    mc, settings, proc = F._controller(models)
    a = F._app(mc, settings)
    a._cb_use_fitted_input()
    assert a._use_it_hold == {"ran": False, "run_t": None, "ok_t": None}
    mc._drain_pending_model_switch()                      # the main loop runs the switch
    assert a._use_it_hold is not None and a._use_it_hold["ran"] is True


def test_use_it_that_did_not_load_holds_nothing(models):
    mc, settings, proc = F._controller(models)
    a = F._app(mc, settings)
    F._FakeYOLO.loads, F._FakeYOLO.fail_on = [], (F.dyn_engine_name(F.L),)
    a._cb_use_fitted_input()
    mc._drain_pending_model_switch()
    assert a._use_it_hold is None                         # the input that ran before runs: nothing held back


# ------------------------------------------------------------------------------------------- 8. what the technician sees
def test_the_top_bar_says_saved_saving_or_not_saved():
    dpg = pytest.importorskip("dearpygui.dearpygui")
    from gui import WallDanceGUI
    from gui_constants import ALERT_RED
    me = SimpleNamespace()
    dpg.create_context()
    try:
        with dpg.window():
            dpg.add_text("", tag="autosave_status")
        WallDanceGUI.show_autosave_status(me, "saving...", "saving")
        assert dpg.get_value("autosave_status") == "saving..."
        WallDanceGUI.show_autosave_status(me, "saved 21:04:12", "saved")
        assert dpg.get_value("autosave_status") == "saved 21:04:12"
        WallDanceGUI.show_autosave_status(me, "NOT saved", "failed")
        color = dpg.get_item_configuration("autosave_status")["color"]
        assert [round(c * 255) for c in color[:3]] == list(ALERT_RED[:3])
        WallDanceGUI.show_autosave_status(me, "", "")     # no project: nothing shown
        assert dpg.get_value("autosave_status") == ""
    finally:
        dpg.destroy_context()


def test_the_calibrate_all_wizard_report_says_saved_and_drops_keep_session_only():
    from ui import wizard_state as ws
    w = ws.WizardState()
    w.open()
    w.start_scene()
    w.on_progress(None)
    assert w.on_report_card("gamma 1.4") and w.step == ws.SCENE_REPORT and not w.saved
    assert w.on_project_saved() and w.saved                 # the Calibrate saved itself
    assert not w.on_project_saved()                         # once
    w.continue_to_dancers()
    w.start_dancers()
    w.on_progress(None)
    w.on_pool_changed([{"path": "p", "label": "run"}], "h 120")
    w.apply_pool(["p"])
    assert w.on_report_card("applied h 120") and w.step == ws.APPLIED and not w.saved   # its Apply: not yet
    assert w.on_project_saved() and w.saved                 # the autosave after the Apply


def test_an_autosave_shows_in_the_version_list_and_the_top_bar(tmp_path):
    live = dict(LIVE)
    mgr = _manager(tmp_path, live)
    path = mgr.config_store.save("showA", dict(LIVE))
    assert mgr._execute_project_switch(path)
    seen = []
    mgr.ui = SimpleNamespace(available=True,
                             update_config_list=lambda configs, display: seen.append(("list", configs, display)),
                             set_current_config=lambda display: seen.append(("current", display)),
                             show_save_indicator=lambda m: seen.append(("indicator", m)),
                             show_autosave_status=lambda text, state: seen.append(("status", text, state)))
    plates = []
    mgr.on_auto_saved = lambda: plates.append(1)
    live["gamma"] = 1.7
    mgr.autosave.touch()
    mgr.autosave.clock.t += 5
    mgr.autosave.tick()
    (_, configs, display), = [e for e in seen if e[0] == "list"]
    assert configs[0][1] == mgr.current_config_path and display == configs[0][0] and len(configs) == 2
    assert ("current", display) in seen and ("indicator", "Saved!") in seen and plates == [1]
    assert [e[2] for e in seen if e[0] == "status"] == ["saving", "saved"]


# ------------------------------------------------------------------------------------------- 9. the real app, end to end
def test_the_real_app_saves_a_command_a_few_seconds_later_holds_the_guard_and_waits_for_a_calibrate(
        tmp_path, monkeypatch):
    """A real WallDanceApp (test_new_project_defaults' headless rig, its store on tmp_path): a project loaded through
    the real switch, then commands drained as the main loop drains them and its autosave tick."""
    pytest.importorskip("torch")
    import core.config_schema as config_schema
    import test_new_project_defaults as N
    s = N._app(tmp_path, monkeypatch)
    app, mgr, store = s.app, s.mgr, s.store
    path = store.save("showA", config_schema.structure(app._get_saveable_config(), {}, "show"))
    assert mgr._execute_project_switch(path)
    assert mgr.project_loaded and mgr.autosave.status.startswith("saved ")
    mgr.autosave.threaded = False
    clock = mgr.autosave.clock = _Clock()

    def versions():
        return _versions(store, "showA")

    def latest():
        return config_schema.flatten(_read(versions()[0]))

    app._autosave_tick()
    assert len(versions()) == 1                              # the load: nothing
    app.api.submit(api.SetState("standby"))                  # not a setting
    app.api.drain()
    clock.t += 10
    app._autosave_tick()
    assert len(versions()) == 1
    h0 = int(app.settings.person_height_px)
    app.api.submit(api.SetConfidence(0.33))                  # a GUI slider / a remote command
    app.api.drain()
    app._autosave_tick()
    assert len(versions()) == 1                              # not yet
    clock.t += AUTOSAVE_DEBOUNCE_S
    app._autosave_tick()
    assert len(versions()) == 2 and latest()["confidence"] == pytest.approx(0.33)
    assert _read(versions()[0])["_meta"]["saved_by"] == "autosave"
    # #t-082: the height guard only proposes a height; then an operator change: the saved height is the one set
    from types import SimpleNamespace as _NS
    app.processor._height_follow = _NS(_samples=[(app.processor._hold_now(), h0 * 3.0)])
    app.processor._propose_person_height(h0, h0 * 3.0, "someone near the lens")
    assert app.processor.height_proposal is not None and app.settings.person_height_px == h0
    app.calibration._calibrating = True                      # ... while a Calibrate runs: nothing goes
    app.api.submit(api.SetConfidence(0.4))
    app.api.drain()
    clock.t += 30
    app._autosave_tick()
    assert len(versions()) == 2
    app.calibration._calibrating = False
    app._autosave_tick()
    assert len(versions()) == 2                              # replaced: the same stretch of work
    assert latest()["confidence"] == pytest.approx(0.4) and latest()["person_height_px"] == h0
    assert app.settings.person_height_px == h0                         # never applied by the guard
    app.api.submit(api.UseHeightProposal(int(round(h0 * 3.0))))      # « Use N px »: the operator's, saved
    app.api.drain()
    assert app.settings.person_height_px == int(round(h0 * 3.0))
    clock.t += AUTOSAVE_DEBOUNCE_S
    app._autosave_tick()
    assert latest()["person_height_px"] == int(round(h0 * 3.0))


def test_the_wizard_renders_its_saved_reports_headless():
    dpg = pytest.importorskip("dearpygui.dearpygui")
    from ui.calibrate_all_wizard import CalibrateAllWizard, _BODY

    def texts_and_buttons():
        out = []

        def walk(item):
            for slot in (0, 1, 2, 3):
                for c in dpg.get_item_children(item, slot) or []:
                    kind = dpg.get_item_type(c)
                    if kind.endswith("Button"):
                        out.append(("button", dpg.get_item_label(c)))
                    elif kind.endswith("Text"):
                        out.append(("text", dpg.get_value(c)))
                    walk(c)
        walk(_BODY)
        return out

    dpg.create_context()
    try:
        submitted = []
        w = CalibrateAllWizard(SimpleNamespace(_center_modal=lambda tag, w, h: [0, 0]), submitted.append)
        w.open()
        w._act(w.state.start_scene)
        w.on_progress(None)
        assert w.on_report_card("Gamma: 1.40")
        assert ("button", "Save & finish now") in texts_and_buttons()      # not saved (no project): as before
        assert ("button", "Keep session only") not in texts_and_buttons()
        w.on_project_saved()                                                # the Calibrate saved itself
        shown = texts_and_buttons()
        assert ("text", "Saved to project.") in shown and ("button", "Finish") in shown
        assert ("button", "Save & finish now") not in shown
    finally:
        dpg.destroy_context()


def test_changes_that_never_pause_are_still_saved_within_half_a_minute(tmp_path):
    from runtime.autosave import AUTOSAVE_MAX_WAIT_S
    r = _saver(tmp_path, {"gamma": 1.0})
    for i in range(int(AUTOSAVE_MAX_WAIT_S) + 2):         # a remote script: a change every second, for good
        r.live["gamma"] = 1.0 + i / 100
        r.s.touch()
        r.s.tick()
        r.clock.t += 1.0
    assert len(_versions(r.store)) == 1                   # once, at 30 s, mid-stream
