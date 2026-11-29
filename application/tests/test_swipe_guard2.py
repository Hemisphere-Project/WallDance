"""P7 sguard2 (Plan Cordee, hub walldance#t-068): five fixes the blind review of 47d1f66 asked for around the
suggestion's guarded Apply and its way back (gates/sguardreview: its probes P2, P3, P3b, P4 and P6 are the base of
these tests, through the same rig -- a real ``WallDanceApp`` with the REAL ``SeamlessSwitch`` and ``BackgroundSwipe``
end to end, around a stand-in port and processor; CPU, no looker thread, the switch's worker driven by hand):

G1 (ping-pong) after a way back the slower setting is put aside -- no look, no suggestion of it -- until a project
   load, a model change by hand or Auto set off and on (not Dismiss); and a later press of a suggestion of it is
   re-checked on its OWN RUN frames when it ran (the watch's record: 86 ms, not the 52 ms estimate);
G2 (a silent way back) a way back the switch abandons without a fault (the live setting moved between its request
   and the swap) while the slower model still runs is asked once more, then said as THE swipe fault; Auto set off
   during the watch neither holds the way back nor frees the model it returns to;
G3 a Save made since the Apply wrote the slower model: the way back's line and toast say « Save the project again »;
   during the watch the line keeps saying not to Save yet -- after a press in STANDBY, and after Dismiss;
G4 a press in STANDBY: the swap ends the switch there (its first frames run at RUN, a failure still puts the old
   model back) -- Dismiss and an Apply are no longer refused « under way » in STANDBY; the watch counts RUN only;
G5 the « 20 frames in a row » start over after a pause (STANDBY, a gap over 1 s).

Each test failed before for the reason it names (the probes' outcomes on 47d1f66 / 270b696, 29/11)."""
import dataclasses
import threading
import time
from types import SimpleNamespace

import pytest

from core.swipe import Candidate, SwipeResult, SwipeRow
from test_seamless_switch import L1280, X1280, _live
from test_swipe_auto_lock import _toasts, real_app  # noqa: F401 - the fixture

WATCHED = ("running x @ 1280, the swipe's pick - its frames are checked for 10 s of RUN, then Save the project to keep "
           "it")
OVER_20 = "with x @ 1280 the frames ran over the 15 fps floor (20 frames in a row over 67 ms)"
BACK = f"back to l @ 1280: {OVER_20} - nothing to do"
BACK_SAVE_AGAIN = ("back to l @ 1280: with x @ 1280 the frames ran over the 15 fps floor (20 frames in a row over 67 "
                   "ms) - Save the project again (it was saved with x @ 1280)")
RAN_86 = ("Apply refused: with x @ 1280 a frame took about 86 ms when it ran, over the 15 fps floor (67 ms) - keep the "
          "current setting")
DISMISS_GOES_ON = "Dismiss does not stop a switch already started: it goes on - wait for its line"
L960 = Candidate("yolo11l-pose", 960)


# ============================================================================================ the rig (the probes')
def _model(name):
    """A loaded engine stand-in: ``runs_tensorrt`` reads format 'engine'."""
    return SimpleNamespace(name=name, predictor=SimpleNamespace(model=SimpleNamespace(format="engine")))


class _Runner:
    def __init__(self, m):
        self.m, self.calls = m, 0

    def __call__(self, tensor, **kw):
        self.calls += 1
        return []


class _Port:
    """app.models' two calls the switch makes; it tracks what is live (and the processor's model, as
    ``FrameProcessor.adopt_model`` sets it)."""

    def __init__(self, pair, cand, proc):
        self.live_pair, self.cand, self.hooks, self.calls, self.proc = pair, cand, None, [], proc

    def swap_live(self, m, runner, cand, on_fail=None, on_ok=None):
        self.calls.append(("swap", cand.label))
        old = self.live_pair
        self.back = (old, self.cand)
        self.live_pair, self.cand, self.hooks = (m, runner), cand, (on_fail, on_ok)
        self.proc.model = m
        return old

    def restore_live(self, old_cand=None):
        self.calls.append(("restore", getattr(old_cand, "label", None)))
        (self.live_pair, self.cand), self.proc.model = self.back, self.back[0][0]


class _Proc:
    def __init__(self):
        from core.pipeline import ProcessingSettings
        self.settings = ProcessingSettings(confidence=0.15, imgsz=1280, use_fp16=True, enhance_enabled=False,
                                           enhance_lite=False, enhance_force=False, person_height_px=150)
        self.frame_done = threading.Event()
        self.frame_done_t = 0.0
        self.model = None
        self._swipe_key = "k"
        self.timing = {}
        self.clock = 100.0
        self.plate_pending = False

    def _swipe_setting_key(self):
        return "k"

    def loop_clock(self):
        return self.clock

    def live_infer_args(self):
        return dict(imgsz=1280, conf=0.15, iou=0.7, half=True)

    def swipe_fresh(self, after):
        return [], self.clock


def _no_load(proc):
    raise AssertionError("an engine LOAD was asked (the way back must hand the resident over)")


def _rig(app):
    """l @ 1280 live (model Lm), x @ 1280 loaded beside it as the swipe's resident (Xm); Auto: suggest."""
    from runtime.swipe_background import Resident
    Lm, Xm = _model("l"), _model("x")
    Lr, Xr = _Runner(Lm), _Runner(Xm)
    proc = _Proc()
    proc.model = Lm
    port = _Port((Lm, Lr), L1280, proc)
    orig_proc = app.processor
    app.processor = proc
    st = {"extra": None}

    def live():
        lv = _live(port.cand, model_id=id(port.live_pair[0]))
        if st["extra"] is not None:                      # another ROI/exclusion: another key
            lv = dataclasses.replace(lv, exclusion=st["extra"])
        return lv
    bg, sw = app.swipe_bg, app.swipe_switch
    bg.start = lambda: None
    app._cb_swipe_auto("suggest")
    assert bg.mode == "suggest"
    app._swipe_live_setting = live
    bg.live = live
    sw.live = live
    sw.port = port
    sw.start = lambda: None                              # the worker driven by hand: sw.service()
    sw.engine_path = bg.engine_path = lambda c: c.engine_file
    sw.engine_exists = bg.engine_exists = lambda p: True
    sw.runner_factory = _no_load
    app._swipe_model_id = lambda: id(port.live_pair[0])
    bg.resident = Resident(X1280, Xm, Xr, bg._resident_key(live()), 0.0)
    return SimpleNamespace(port=port, proc=proc, Lm=Lm, Xm=Xm, live=live, st=st, orig_proc=orig_proc)


def _suggest_x(app, r, t0=100.0, frame_ms=35.1):
    """Two looks name x @ 1280 (the budget rule: x 21.3 ms, l 11.6 ms; frame 35.1 -> about 52 ms)."""
    bg = app.swipe_bg
    ms = {L1280: 11.6, X1280: 21.3}
    rows = [SwipeRow(X1280, 0.97, 0.0, None, gain=0.09), SwipeRow(L1280, 0.88, 0.0, None)]
    result = SwipeResult(L1280, X1280, True, rows, "x @ 1280 covers 97 %")
    for t in (t0, t0 + 100.0):
        r.proc.clock = t
        bg._act(bg.auto.advise(t, result, newest_frame_t=t + 50.0, ms=ms, frame_ms=frame_ms), result, r.live())
    return bg.suggestion


def _frames(app, r, values, dt=1.0 / 15, run=True):
    """Live frames through the loop's own tick (``_swipe_frame_tick``), a new timing dict each, ``dt`` apart."""
    from runtime.api import SystemState
    app.system_state = SystemState.RUN if run else SystemState.STANDBY
    real = time.perf_counter
    t = [real()]
    try:
        for v in values:
            r.proc.timing = {"total": float(v)}
            time.perf_counter = lambda: t[0]
            app._swipe_frame_tick()
            t[0] += dt
    finally:
        time.perf_counter = real
    if not values:
        app._swipe_frame_tick()


def _run_switch(app, r):
    """The worker's pass (load/warm), then the loop's drain (the swap), then its first frames ran (on_ok)."""
    sw = app.swipe_switch
    sw.service()
    assert sw._request is not None, sw.history[-1] if sw.history else None
    assert sw.drain() is True
    r.port.hooks[1]()


def _progress(events):
    return [(e.state, e.text) for e in events if type(e).__name__ == "SettingsSwipeProgress"]


def _apply_x(app, events, r):
    """Probe scene: suggestion x, l's RUN frames at 35 ms, the press (re-checked: about 52 ms), the real switch to x,
    its first frames: the watch is on, l kept loaded beside x."""
    sug = _suggest_x(app, r)
    assert sug is not None and sug["ms"] == (21.3, 11.6)
    _frames(app, r, [35.1] * 60)
    del events[:]
    app._cb_apply_settings_swipe("x @ 1280")
    assert app.swipe_switch.busy(), _toasts(events)
    _run_switch(app, r)
    assert r.port.live_pair[0] is r.Xm and app.swipe_bg.watch is not None
    return sug


def _way_back(app, events, r):
    """x's frames at 86 ms: 20 in a row -> the way back, run through the real switch (l handed over, no load)."""
    _frames(app, r, [86.0] * 20)
    assert app.swipe_bg.last_watch["verdict"] == "back" and app.swipe_switch.busy()
    _run_switch(app, r)
    assert r.port.live_pair[0] is r.Lm and app.swipe_switch.fault is None


# ======================================================================================== G1 no ping-pong
def test_g1_after_a_way_back_the_slower_setting_is_put_aside_and_never_suggested_again(real_app):  # noqa: F811
    """Probe P2: after the way back x is the resident again; minutes later two looks name it again.  Now it is put
    aside: no suggestion (no line, no toast, no Apply), the looker stands down for it (« aside »), /status says why;
    Dismiss does not lift it.  Fails before: bans {} snooze None -- the same suggestion, its Apply, a second switch
    onto x in RUN."""
    app, events = real_app
    r = _rig(app)
    bg, sw = app.swipe_bg, app.swipe_switch
    _apply_x(app, events, r)
    _way_back(app, events, r)
    assert bg.resident.model is r.Xm                       # kept loaded: two engines, as before the Apply
    st = bg.status()
    assert st["aside"] == ["x @ 1280"] and st["ran_ms"] == {"x @ 1280": 86.0}
    _frames(app, r, [35.1] * 60)
    del events[:]
    assert _suggest_x(app, r, t0=r.proc.clock + 400.0) is None
    assert not any(t.startswith("A better model may be available") for t in _toasts(events))
    wait, did = bg._stands_down(X1280, r.proc.clock)
    assert did == "aside" and wait.startswith("the automatic swipe leaves x @ 1280 aside: its frames ran over the "
                                              "15 fps (67 ms) floor at ")
    assert wait.endswith(" - until a project load, a model change by hand or Auto set off and on")
    app._cb_dismiss_swipe()
    assert bg._stands_down(X1280, r.proc.clock)[1] == "aside"
    app._cb_apply_settings_swipe("x @ 1280")                # a stale button: nothing switches
    assert not sw.busy() and r.port.live_pair[0] is r.Lm


def test_g1_the_looker_stands_down_and_a_model_change_by_hand_lifts_it(real_app):  # noqa: F811
    """Through the looker's own tick: x put aside -> « aside », no look; l @ 960 chosen by hand (the looker sees a
    change it did not make) -> lifted; l @ 1280 again: x is looked at again."""
    app, events = real_app
    r = _rig(app)
    bg = app.swipe_bg
    _apply_x(app, events, r)
    _way_back(app, events, r)
    bg._last_live, bg._expect = L1280, None
    bg.busy = lambda: None
    assert bg._tick() == "aside"
    assert bg.last_look["outcome"].startswith("the automatic swipe leaves x @ 1280 aside")
    bg._load_when_quiet = lambda *a: "to-load"             # (past the stand-down: no engine loads here)
    r.port.cand = L960                                     # his own change of input
    bg._tick()
    assert bg.status()["aside"] == [] and "aside" not in str((bg.last_look or {}).get("outcome"))
    r.port.cand = L1280
    assert bg._tick() == "to-load" and bg._stands_down(X1280, r.proc.clock) == (None, "")


@pytest.mark.parametrize("reset", ["auto-off-on", "project-load"])
def test_g1_reset_by_auto_off_and_on_or_a_project_load_and_the_press_reads_xs_own_frames(real_app, reset):  # noqa: F811
    """After Auto set off and on (or a project load) x may be suggested again -- but its press is re-checked on its
    OWN frames when it ran (the watch's record, 86 ms; a project load forgets them: the estimate decides).  Fails
    before: re-checked on l's 35 ms frames only -> 51.5 ms, under the floor -> x live again in RUN."""
    app, events = real_app
    r = _rig(app)
    bg, sw = app.swipe_bg, app.swipe_switch
    _apply_x(app, events, r)
    _way_back(app, events, r)
    if reset == "auto-off-on":
        app._cb_swipe_auto("off")
        app._cb_swipe_auto("suggest")
    else:
        bg.clear_bans()
    assert bg.status()["aside"] == []
    _frames(app, r, [35.1] * 60)
    sug = _suggest_x(app, r, t0=r.proc.clock + 400.0)
    assert sug is not None and sug["winner_c"] == X1280
    del events[:]
    app._cb_apply_settings_swipe("x @ 1280")
    if reset == "auto-off-on":
        assert _toasts(events) == [RAN_86] and not sw.busy() and r.port.live_pair[0] is r.Lm
        assert bg.suggestion["text"].endswith(RAN_86.replace("Apply refused: ", "", 1))
    else:
        assert sw.busy() and sw._want["winner"] == X1280      # the record went with the project: the estimate


def test_g1_the_press_takes_the_longer_of_its_own_frames_and_the_estimate(real_app):  # noqa: F811
    """Its own frames under the floor (60 ms when it ran) but the scene heavier now (l's frames 52 ms -> about
    68 ms): the estimate refuses; both under: it switches."""
    app, events = real_app
    r = _rig(app)
    bg, sw = app.swipe_bg, app.swipe_switch
    bg._ran_ms[X1280.key] = (60.0, 0.0)
    _suggest_x(app, r)
    _frames(app, r, [52.0] * 60)
    del events[:]
    app._cb_apply_settings_swipe("x @ 1280")
    assert _toasts(events) == ["Apply refused: with x @ 1280 a frame would take about 68 ms, over the 15 fps floor "
                               "(67 ms) - keep the current setting"]
    bg.clear_bans()
    bg._ran_ms[X1280.key] = (60.0, 0.0)
    _suggest_x(app, r, t0=r.proc.clock + 400.0)
    bg.run_frames.rows.clear()                             # (the stand-in clock restarts with each batch)
    _frames(app, r, [35.1] * 60)
    del events[:]
    app._cb_apply_settings_swipe("x @ 1280")
    assert sw.busy() and sw._want["winner"] == X1280, _toasts(events)


# ======================================================================================== G2 never a silent way back
def test_g2_a_way_back_abandoned_by_the_switch_is_asked_once_more_and_goes(real_app):  # noqa: F811
    """Probe P3: the way back asked; before the loop swaps it the live key moves (a cell excluded by hand): the
    switch abandons it -- now asked once more on the new key, and it goes.  Fails before: no fault, no toast, x still
    running over the floor, the line still « ... then Save the project to keep it »."""
    app, events = real_app
    r = _rig(app)
    sw = app.swipe_switch
    _apply_x(app, events, r)
    _frames(app, r, [86.0] * 20)
    assert sw.busy()
    del events[:]
    sw.service()                                           # the worker warmed l
    r.st["extra"] = ((10, 16), ((3, 4),))                  # a cell excluded by hand meanwhile
    sw.drain()                                             # abandoned: the setting changed meanwhile
    assert r.port.live_pair[0] is r.Xm and sw.fault is None
    assert sw.busy() and sw._want["winner"] == L1280 and sw._want["way_back"]     # asked once more
    _run_switch(app, r)
    assert r.port.live_pair[0] is r.Lm and sw.fault is None
    assert ("applied", BACK) in _progress(events) and BACK in _toasts(events)


def test_g2_a_way_back_abandoned_twice_is_the_swipe_fault_with_what_to_do(real_app):  # noqa: F811
    """The key moves again before the second request swaps: THE swipe fault (alert, red line, readiness) says x still
    runs over the floor and the one thing to do."""
    app, events = real_app
    r = _rig(app)
    sw = app.swipe_switch
    _apply_x(app, events, r)
    _frames(app, r, [86.0] * 20)
    del events[:]
    sw.service()
    r.st["extra"] = ((10, 16), ((3, 4),))
    sw.drain()
    sw.service()
    r.st["extra"] = ((10, 16), ((3, 4), (5, 6)))
    sw.drain()
    text = (f"{OVER_20} and going back to l @ 1280 failed before it began (the setting changed meanwhile): x @ 1280 "
            f"still runs - relaunch the app between two pieces, without Save")
    assert r.port.live_pair[0] is r.Xm and not sw.busy()
    assert sw.fault == text and ("apply_failed", text) in _progress(events)
    assert [e.message for e in events if type(e).__name__ == "Alert"] == [text]
    assert "then Save the project to keep it" not in app._swipe_line_said


def test_g2_auto_off_during_the_watch_keeps_the_model_that_ran_and_the_way_back_goes(real_app):  # noqa: F811
    """Probe P3b: Auto set to off during the watch.  The looker keeps l loaded until the watch ends (its free pass
    leaves it), the switch does not hold the way back (it returns to what ran): back to l, x freed after (off: no
    second model kept).  Fails before: the way back asked, abandoned by why_not -- no fault, x live, the line « then
    Save »."""
    app, events = real_app
    r = _rig(app)
    bg, sw = app.swipe_bg, app.swipe_switch
    _apply_x(app, events, r)
    app._cb_swipe_auto("off")
    assert not bg._resident_invalid(r.live()) and bg.resident.model is r.Lm      # kept for the way back
    assert app._swipe_switch_held({"way_back": True}) is None
    assert app._swipe_switch_held({"way_back": False}) == "the automatic swipe is off"
    del events[:]
    _way_back(app, events, r)
    assert ("applied", BACK) in _progress(events)
    assert bg.resident is None and any(p[0] is r.Xm for p in sw._drop)              # off: x is not kept
    assert bg._resident_invalid(r.live()) is False                                  # (nothing held any more)


def test_g2_auto_off_after_the_watch_frees_the_second_model_as_before(real_app):  # noqa: F811
    """Regression guard: once the watch is over (kept), Auto off lets the second model go, as any Auto off."""
    app, events = real_app
    r = _rig(app)
    bg = app.swipe_bg
    _apply_x(app, events, r)
    _frames(app, r, [50.0] * 160)
    assert bg.watch is None and bg.last_watch["verdict"] == "kept"
    app._cb_swipe_auto("off")
    assert bg._resident_invalid(r.live()) is True


# ======================================================================================== G3 a Save before the end
def test_g3_a_save_during_the_watch_makes_the_way_back_say_save_again(real_app):  # noqa: F811
    """A Save after the Apply (during the watch) wrote x: the way back's line and toast end « Save the project again
    (it was saved with x @ 1280) ».  Fails before: « - nothing to do » -- the project file kept x, loaded next time
    with no watch."""
    app, events = real_app
    r = _rig(app)
    _apply_x(app, events, r)
    app.configs.on_saved()                                 # the Save's hook (ConfigManager._cb_do_save_config)
    del events[:]
    _way_back(app, events, r)
    assert ("applied", BACK_SAVE_AGAIN) in _progress(events) and BACK_SAVE_AGAIN in _toasts(events)


def test_g3_a_save_before_the_press_changes_nothing(real_app):  # noqa: F811
    """A Save made before the Apply wrote l: the way back says « nothing to do », as before."""
    app, events = real_app
    r = _rig(app)
    app._swipe_saved()
    time.sleep(0.05)          # past one tick of Windows' monotonic clock (~15.6 ms)
    _apply_x(app, events, r)
    del events[:]
    _way_back(app, events, r)
    assert ("applied", BACK) in _progress(events)


def test_g3_the_save_hook_runs_after_a_save_of_the_project(real_app):  # noqa: F811
    """``ConfigManager._cb_do_save_config`` -> ``on_saved`` -> the app notes the time (the file write stubbed)."""
    app, events = real_app
    c = app.configs
    c.config_store.save = lambda name, cfg: "/nonexistent/p.json"
    c._get_structured_config = lambda: {}
    c._update_topbar_state = lambda: None
    assert app._swipe_save_t is None
    c._cb_do_save_config(c._current_project)
    assert app._swipe_save_t is not None


def test_g3_g4_a_press_in_standby_swaps_its_line_says_not_yet_save_dismiss_keeps_it(real_app):  # noqa: F811
    """Probe P6: the press in STANDBY (re-checked on the last RUN window kept).  The swap ends the switch there:
    its line says its frames are checked for 10 s of RUN, then Save; Dismiss works (no « goes on » refusal) and
    leaves that line; the watch counts nothing in STANDBY and starts with RUN; a Save in STANDBY, then the way back
    in RUN says « Save the project again ».  Fails before: switch busy until RUN, the line « switching to x between
    two frames... » (Save then wrote x), Dismiss and every Apply refused, the way back « nothing to do »."""
    from runtime.api import SystemState
    app, events = real_app
    r = _rig(app)
    sw, bg = app.swipe_switch, app.swipe_bg
    _suggest_x(app, r)
    _frames(app, r, [35.1] * 60)                           # the last RUN window kept
    _frames(app, r, [], run=False)                         # STANDBY
    del events[:]
    app._cb_apply_settings_swipe("x @ 1280")
    sw.service()
    sw.drain()                                             # swapped in STANDBY: the switch ends there
    assert r.port.live_pair[0] is r.Xm and not sw.busy() and sw.last_switch["parked"]
    assert bg.watch is not None and ("applied", WATCHED) in _progress(events)
    assert not app._swipe_apply_under_way()
    del events[:]
    app._cb_dismiss_swipe()
    assert DISMISS_GOES_ON not in _toasts(events) and _progress(events)[-1] == ("applied", WATCHED)
    app.configs.on_saved()                                 # Saved in STANDBY: x written
    _frames(app, r, [200.0] * 30, run=False)               # STANDBY frames: nothing watched
    assert bg.watch is not None and bg.watch.ms == []
    app.system_state = SystemState.RUN
    r.port.hooks[1]()                                      # its first RUN frames ran well (the processor's probation)
    del events[:]
    _way_back(app, events, r)
    assert ("applied", BACK_SAVE_AGAIN) in _progress(events)


# ======================================================================================== G4 STANDBY
def test_g4_a_swap_in_standby_holds_what_it_frees_until_its_first_run_frames(real_app):  # noqa: F811
    """Ended in STANDBY, the switch frees nothing before the processor's probation ran (the old model may come
    back); its first RUN frames ran -> released.  /status says it meanwhile."""
    app, events = real_app
    r = _rig(app)
    sw = app.swipe_switch
    _suggest_x(app, r)
    _frames(app, r, [35.1] * 60)
    _frames(app, r, [], run=False)
    app._cb_apply_settings_swipe("x @ 1280")
    sw.service()
    sw.drain()
    assert sw._parked is not None and sw.status()["first_frames_at_run"] == "x @ 1280"
    sw._drop.append(("old", "pair"))
    r.proc._swipe_key = "k"
    assert sw.free_pending() is False and sw._drop                 # held: x's first frames are still to come
    sw.drain()                                                     # (x still the processor's: nothing changes)
    assert sw._parked is not None
    r.port.hooks[1]()
    assert sw._parked is None and sw.last_switch["ran"]


def test_g4_a_swap_in_standby_whose_first_run_frame_fails_puts_the_old_model_back(real_app):  # noqa: F811
    """The first RUN frame raises: the old model back (the port's restore), THE swipe fault says it -- the switch
    ended in STANDBY does not hide a failure at RUN."""
    app, events = real_app
    r = _rig(app)
    sw = app.swipe_switch
    _suggest_x(app, r)
    _frames(app, r, [35.1] * 60)
    _frames(app, r, [], run=False)
    app._cb_apply_settings_swipe("x @ 1280")
    sw.service()
    sw.drain()
    del events[:]
    r.port.hooks[0](RuntimeError("boom"), (r.Xm, None))
    assert r.port.live_pair[0] is r.Lm and ("restore", "l @ 1280") in r.port.calls
    assert sw.fault is not None and str(sw.fault).startswith("the switch to x @ 1280 failed (")
    assert sw._parked is None and not sw.busy()


def test_g4_a_load_that_replaces_a_swap_ended_in_standby_ends_its_probation(real_app):  # noqa: F811
    """A model load before RUN replaces x: the next drain makes the processor forget that probation (it held the
    old model) and the switch frees again."""
    app, events = real_app
    r = _rig(app)
    sw = app.swipe_switch
    _suggest_x(app, r)
    _frames(app, r, [35.1] * 60)
    _frames(app, r, [], run=False)
    app._cb_apply_settings_swipe("x @ 1280")
    sw.service()
    sw.drain()
    forgot = []
    r.proc.end_probation = forgot.append
    r.proc.model = object()                                # a load: another model object live
    sw.drain()
    assert forgot == [r.Xm] and sw._parked is None


def test_g4_in_run_the_switch_still_waits_for_its_first_frames(real_app):  # noqa: F811
    """Regression guard: a press in RUN keeps the switch busy until its first frames ran (a double press and
    Dismiss refused meanwhile, F3/F4)."""
    app, events = real_app
    r = _rig(app)
    sw = app.swipe_switch
    _suggest_x(app, r)
    _frames(app, r, [35.1] * 60)
    app._cb_apply_settings_swipe("x @ 1280")
    sw.service()
    sw.drain()
    assert sw.busy() and sw._parked is None and app.swipe_bg.watch is None
    del events[:]
    app._cb_dismiss_swipe()
    assert DISMISS_GOES_ON in _toasts(events)
    r.port.hooks[1]()
    assert not sw.busy() and app.swipe_bg.watch is not None


# ======================================================================================== G5 a pause
def test_g5_the_frames_in_a_row_start_over_after_standby(real_app):  # noqa: F811
    """Probe P4: 19 late frames, STANDBY (the end of a piece), RUN again with one slow first frame: not « 20 in a
    row » -- the watch goes on; 20 late ones in a row after it still go back.  Fails before: back at once."""
    app, events = real_app
    r = _rig(app)
    bg = app.swipe_bg
    _apply_x(app, events, r)
    _frames(app, r, [80.0] * 19)
    _frames(app, r, [40.0] * 30, run=False)
    _frames(app, r, [300.0])
    assert bg.watch is not None and bg.watch.in_a_row == 1
    _frames(app, r, [80.0] * 19)
    assert bg.watch is None and bg.last_watch["verdict"] == "back"


def test_g5_a_gap_over_one_second_starts_the_run_over():
    """FrameWatch alone: 19 late frames, a 2 s gap (a stall, a pause), a late frame -- 1 in a row, not 20."""
    from runtime.swipe_background import FrameWatch
    w = FrameWatch(L1280, X1280, 1, 1000.0 / 15)
    t = 0.0
    for _ in range(19):
        assert w.see(t, 80.0) is None
        t += 1.0 / 15
    assert w.see(t + 2.0, 80.0) is None and w.in_a_row == 1
