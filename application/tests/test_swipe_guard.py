"""P7 sguard (Plan Cordee, hub walldance#t-068): the suggestion's Apply protected on a show night -- the owner's choice
of 29/11 evening after the blind review of e18d680 (gates/sapplyreview: its probes are the base of these tests),
« re-check + way back »:

F1 (blocker) a slower model the budget rule advised (x from l) --
  (a) re-checked at the PRESS: the frame with it estimated again as the advice does (the 95th percentile of the last
      3 s of REAL RUN frames + 1.7 x the difference of the two inference times), refused over the 15 fps floor
      (« Apply refused: with x @ 1280 a frame would take about 86 ms, over the 15 fps floor (67 ms) - keep the
      current setting »); in STANDBY on the last RUN window kept, none: refused;
  (b) a look that falls due and stands down (late frames) or waits for an empty wall does not confirm the
      suggestion: its Apply button goes (the second such look withdraws it);
  (c) once switched, its frames are watched for 10 s of RUN: 20 frames in a row over the floor, or one in twenty
      over it at the end, and the app goes back to the model that ran -- kept loaded beside it: no load --, the
      line and a toast say so (« back to l @ 1280: with x @ 1280 the frames ran over the 15 fps floor (...) -
      nothing to do »); nothing saved;
F2 the Apply carries the setting its button was drawn for (the GUI, the remote): another one on the line -- nothing
   switches (« that suggestion changed - read the line again »);
F3 no Apply while a switch or a model load is under way;
F4 Dismiss right after Apply stops nothing and says so; the switch's success lifts only the applied setting's ban;
F5 a confidence-dial move makes the suggestion stale.

A real ``WallDanceApp`` (no main loop, CPU; the looker thread never started, the looks through the policy's own advice
as in the review's probes).  Each test failed before for the reason it names (the probes' own outcomes, 29/11)."""
import time
from types import SimpleNamespace

import pytest

from test_seamless_switch import L1280, X1280, _live
from test_swipe_auto_apply_held_back import _watched
from test_swipe_auto_lock import _toasts, real_app  # noqa: F401 - the fixture
from test_swipe_line_not_redrawn_app import _look, _on

REFUSED_86 = ("Apply refused: with x @ 1280 a frame would take about 86 ms, over the 15 fps floor (67 ms) - keep the "
              "current setting")
NO_FRAMES = ("Apply refused: no recent frames to check x @ 1280 against the 15 fps floor (67 ms) - keep the current "
             "setting")
CHANGED = "Swipe Apply: nothing switched - that suggestion changed - read the line again"
UNDER_WAY = "Swipe Apply: nothing switched - a switch or a model load is under way - wait for its line"
DISMISS_GOES_ON = "Dismiss does not stop a switch already started: it goes on - wait for its line"
WAY_BACK_TODO = "relaunch the app between two pieces, without Save"
# the line of a suggestion whose look stood down for late frames (after its figures and « - not confirmed at the last
# look (HH:MM) »), and of one whose look waits for an empty wall
LATE_UNCONFIRMED = ": the live frames run late (one in twenty takes 70 ms or more; the floor is 15 fps (67 ms))"
WALL_UNCONFIRMED = ": the automatic swipe waits for an empty wall to load x @ 1280"
WATCHED = ("running x @ 1280, the swipe's pick - its frames are checked for 10 s of RUN, then Save the project to keep "
           "it")


def _progress(events):
    return [(e.state, e.text) for e in events if type(e).__name__ == "SettingsSwipeProgress"]


def _results(events):
    return [e.result for e in events if type(e).__name__ == "SettingsSwipeResult"]


def _frames_of(app, live, ms, n=60, span_s=2.9, t_end=None):
    """``n`` RUN frames of the live model in the loop thread's record (``BackgroundSwipe.run_frames``), as the loop's
    tick keeps them: ``ms`` each (or the list), the last at ``t_end`` (now)."""
    rows = app.swipe_bg.run_frames.rows
    t1 = time.perf_counter() if t_end is None else float(t_end)
    values = list(ms) if isinstance(ms, (list, tuple)) else [float(ms)] * n
    for i, v in enumerate(values):
        rows.append((t1 - span_s + i * span_s / max(1, len(values) - 1), float(v), int(live.model_id)))


def _budget_suggestion(app, frame_ms=35.1):
    """The probes' scene: l @ 1280 live, x @ 1280 clearly better on two looks; the budget rule lets it through at
    ``frame_ms`` (x 21.3 ms against l 11.6, the laptop's figures of 26/11: a frame with x about 52 ms)."""
    from core.swipe import SwipeResult, SwipeRow
    live = _live(L1280)
    _on(app, live)
    ms = {L1280: 11.6, X1280: 21.3}
    rows = [SwipeRow(X1280, 0.97, 0.0, None, gain=0.09), SwipeRow(L1280, 0.88, 0.0, None)]
    result = SwipeResult(L1280, X1280, True, rows, "x @ 1280 covers 97 %")
    bg = app.swipe_bg
    for t in (100.0, 200.0):
        app.processor.loop_clock = lambda t=t: t
        bg._act(bg.auto.advise(t, result, newest_frame_t=t + 50.0, ms=ms, frame_ms=frame_ms), result, live)
    assert bg.suggestion is not None and bg.suggestion["winner_c"] == X1280
    assert bg.suggestion["ms"] == (21.3, 11.6)
    return live, ms


# =============================================================================================== F1 (a) the press
def test_f1a_the_press_refuses_a_slower_model_whose_frame_now_crosses_the_floor(real_app):  # noqa: F811
    """Probe P1, no look in between (the looks back off 300/600/1200 s after a suggestion): TouchDesigner got busier,
    l's own frames now 70 ms at their 95th percentile.  At the press in RUN the frame with x is estimated again on
    those REAL frames: 70 + 1.7 x (21.3 - 11.6) = 86 ms, over the floor -- refused, nothing switches; the toast and
    the suggestion's line say so and what to do, its Apply button off the line.  Fails before: switch x @ 1280 asked
    between two frames, frame_cost 86.5 > 66.7 (probes.log)."""
    from runtime.api import SystemState
    app, events = real_app
    live, ms = _budget_suggestion(app)
    asked = _watched(app)
    app.system_state = SystemState.RUN
    _frames_of(app, live, 70.0)
    del events[:]
    app._cb_apply_settings_swipe("x @ 1280")
    assert asked == [] and _progress(events) == []
    assert _toasts(events) == [REFUSED_86]
    sug = app.swipe_bg.suggestion
    assert sug is not None and sug["unconfirmed"] == 1
    assert sug["text"].startswith("x @ 1280 covered 97 % of the dancers, l @ 1280 88 % (a frame would take about 52 ms"
                                  " against 35; the floor is 15 fps (67 ms)) - Apply refused at ")
    assert sug["text"].endswith(": with x @ 1280 a frame would take about 86 ms, over the 15 fps floor (67 ms) - keep "
                                "the current setting")
    (shown,) = _results(events)
    assert shown["switch"] is False and shown["winner"] is None       # the panel draws no Apply button for it
    assert [r["kind"] for r in app.swipe_bg.history if r["kind"].startswith("apply-")] == ["apply-refused"]


def test_f1a_a_slower_model_still_under_the_floor_at_the_press_switches(real_app):  # noqa: F811
    """The same press with l's frames still at 35 ms: 51.5 ms, under the floor -- the seamless switch to x is asked
    (the show runs on).  (Regression guard: the re-check refuses only what crosses the floor.)"""
    from runtime.api import SystemState
    app, events = real_app
    live, ms = _budget_suggestion(app)
    asked = _watched(app)
    app.system_state = SystemState.RUN
    _frames_of(app, live, 35.1)
    del events[:]
    app._cb_apply_settings_swipe("x @ 1280")
    assert asked == [("switch", X1280, True), ("worker",)]
    assert _progress(events) == [("applying", "switching to x @ 1280 between two frames...")]
    checked = [r for r in app.swipe_bg.history if r["kind"] == "apply-checked"]
    assert len(checked) == 1 and checked[0]["est_ms"] == pytest.approx(51.6, abs=0.1)


@pytest.mark.parametrize("ms, refused", [(70.0, True), (35.1, False)], ids=["over", "under"])
def test_f1a_in_standby_the_last_run_window_kept_decides(real_app, ms, refused):  # noqa: F811
    """STANDBY (the warm-up, between two pieces): no frame runs the network; the last 3 s of RUN frames of the live
    model kept -- here ten minutes old -- are the estimate's frame.  Fails before: no check at all."""
    from runtime.api import SystemState
    app, events = real_app
    live, _ = _budget_suggestion(app)
    asked = _watched(app)
    app.system_state = SystemState.STANDBY
    _frames_of(app, live, ms, t_end=time.perf_counter() - 600.0)
    del events[:]
    app._cb_apply_settings_swipe("x @ 1280")
    if refused:
        assert asked == [] and _toasts(events) == [REFUSED_86]
    else:
        assert asked == [("switch", X1280, True), ("worker",)] and _toasts(events) == []


def test_f1a_no_run_frames_of_the_live_model_kept_refused_with_a_plain_line(real_app):  # noqa: F811
    """STANDBY and no RUN window of this live model (only another model's frames, or too few): refused, in plain
    words -- nothing to check it on.  Fails before: switched."""
    from runtime.api import SystemState
    app, events = real_app
    live, _ = _budget_suggestion(app)
    asked = _watched(app)
    app.system_state = SystemState.STANDBY
    _frames_of(app, _live(X1280, model_id=7), 30.0)      # another model's frames
    _frames_of(app, live, 30.0, n=10)                     # fewer than 20 of this one
    del events[:]
    app._cb_apply_settings_swipe("x @ 1280")
    assert asked == [] and _toasts(events) == [NO_FRAMES]
    assert app.swipe_bg.suggestion["text"].endswith(": " + NO_FRAMES.removeprefix("Apply refused: "))


def test_f1a_near_the_floor_the_estimate_and_the_floor_are_printed_to_a_tenth(real_app):  # noqa: F811
    """An estimate within 1 ms of the floor prints both to one decimal (as the advice's own line does): 50.7 +
    16.49 = 67.2 ms -- « about 67.2 ms, over the 15 fps floor (66.7 ms) », never « 67 over 67 »."""
    from runtime.api import SystemState
    app, events = real_app
    live, _ = _budget_suggestion(app)
    _watched(app)
    app.system_state = SystemState.RUN
    _frames_of(app, live, 50.7)
    del events[:]
    app._cb_apply_settings_swipe("x @ 1280")
    assert _toasts(events) == ["Apply refused: with x @ 1280 a frame would take about 67.2 ms, over the 15 fps floor "
                               "(66.7 ms) - keep the current setting"]


def test_f1a_a_suggestion_no_slower_than_the_live_model_is_not_rechecked(real_app):  # noqa: F811
    """l suggested from x (faster, or within the measure's noise as the « slower » rule says): no frame needed, the
    press switches as before.  (Regression guard.)"""
    from runtime.api import SystemState
    app, events = real_app
    live = _live()
    _on(app, live)
    asked = _watched(app)
    _look(app, live)
    app.swipe_bg.suggestion["ms"] = (11.6, 21.3)          # l's time against x's: faster
    app.system_state = SystemState.RUN
    app._cb_apply_settings_swipe("l @ 1280")
    assert asked == [("switch", L1280, True), ("worker",)]


def test_f1a_the_record_keeps_run_frames_once_each_never_standby():
    """``RunFrames``: one row per live frame (the processor's timing dict, a new one each frame), RUN only; the 95th
    percentile (nearest rank) over the 3 s before the last frame of that model; fewer than 20 frames: None."""
    from runtime.swipe_background import RunFrames
    rf = RunFrames()
    proc = SimpleNamespace(timing={"total": 40.0})
    assert rf.see(proc, 5) is not None and rf.see(proc, 5) is None            # the same frame: once
    proc.timing = {"total": 41.0}
    assert rf.see(proc, 5, keep=False) is None and len(rf.rows) == 1          # STANDBY: not kept
    proc.timing = {"total": 41.0}
    rf.see(proc, 5)
    t = time.perf_counter()
    rf.rows.clear()
    for i in range(40):
        rf.rows.append((t - 2.9 + i * 0.07, 80.0 if i % 10 == 0 else 30.0, 5))
    for i in range(40):
        rf.rows.append((t - 10.0 + i * 0.07, 200.0, 5))                       # older than the window: out
    rows = sorted(rf.rows)
    rf.rows.clear()
    rf.rows.extend(rows)
    assert rf.p95(5) == 80.0                                                 # 4 of 40 over: one in twenty
    assert rf.p95(6) is None
    rf.rows.clear()
    rf.rows.extend((t - i * 0.1, 30.0, 5) for i in range(19, -1, -1) if i < 19)
    assert rf.p95(5) is None                                                 # 19 frames: too few


def test_f1a_the_loop_records_the_frame_before_it_drains_the_commands(real_app):  # noqa: F811
    """The loop's tick hands the last frame to the record BEFORE the commands (an Apply pressed this tick is
    checked on the frames up to it), in RUN only, with the live model's identity."""
    import inspect
    from runtime import main_loop
    from runtime.api import SystemState
    src = inspect.getsource(main_loop.MainLoop._tick)
    assert src.index("_swipe_frame_tick") < src.index("app.api.drain()")
    app, events = real_app
    app.models.model = object()
    app.processor = SimpleNamespace(timing={"total": 33.0})
    app.system_state = SystemState.STANDBY
    app._swipe_frame_tick()
    assert len(app.swipe_bg.run_frames.rows) == 0
    app.processor.timing = {"total": 34.0}
    app.system_state = SystemState.RUN
    app._swipe_frame_tick()
    (row,) = app.swipe_bg.run_frames.rows
    assert row[1:] == (34.0, id(app.models.model))


# ====================================================================================== F1 (b) a look that stands down
def _due_look(app, live):
    """The probe's look 20 min later: dancers on the wall, a full pool, the policy says it is due."""
    bg = app.swipe_bg
    from runtime.swipe_background import Resident
    bg.resident = Resident(X1280, object(), object(), bg._resident_key(live), 700.0)
    bg.engine_exists = lambda p: True
    now = 1400.0
    app.processor.loop_clock = lambda: now
    frames = [SimpleNamespace(t=10_000.0 + i, lost=False, obs=None, image=None, boxes=None) for i in range(150)]
    app.processor.swipe_fresh = lambda after: (frames, now)
    bg.auto.due = lambda *a, **k: "run"
    bg.auto.room = lambda *a, **k: None
    bg._run_params = lambda proc: None


def test_f1b_a_look_that_stands_down_for_late_frames_takes_the_apply_button_off(real_app):  # noqa: F811
    """Probe P1: the look due 20 min after the suggestion stands down for late frames (one in twenty of l's frames
    takes 70 ms).  Now it does not confirm the suggestion: no Apply button, the line says why; a press in flight
    switches nothing (« suggestion withdrawn: the last look did not confirm it »).  Fails before: the suggestion,
    its line and its button left as they were (unconfirmed 0), and the press switched to x."""
    from runtime.api import SystemState
    app, events = real_app
    bg = app.swipe_bg
    wall = [1_000_000.0]
    bg.wall = lambda: wall[0]
    live, _ = _budget_suggestion(app)
    asked = _watched(app)
    app.system_state = SystemState.RUN
    wall[0] += 20 * 60
    _due_look(app, live)
    bg._late_before = lambda proc: 70.0
    del events[:]
    assert bg._tick() == "waiting"
    sug = bg.suggestion
    assert sug is not None and sug["unconfirmed"] == 1
    at = time.strftime("%H:%M", time.localtime(wall[0]))
    assert sug["text"].endswith(f" - not confirmed at the last look ({at})" + LATE_UNCONFIRMED)
    (shown,) = _results(events)
    assert shown["switch"] is False and shown["winner"] is None       # no Apply button
    wall[0] += 5 * 60
    del events[:]
    app._cb_apply_settings_swipe("x @ 1280")              # a press already on its way
    assert asked == [] and bg.suggestion is None
    assert _toasts(events) == ["Swipe Apply: nothing switched - suggestion withdrawn: the last look did not confirm "
                               "it"]


def test_f1b_a_look_that_waits_for_an_empty_wall_takes_the_apply_button_off(real_app):  # noqa: F811
    """A look falls due without the second engine while a dancer is tracked: no load now, it waits for an empty
    wall -- and does not confirm the suggestion: its button goes, the line says why.  Fails before: untouched."""
    from runtime.api import SystemState
    app, events = real_app
    bg = app.swipe_bg
    live, _ = _budget_suggestion(app)
    app.system_state = SystemState.RUN
    _due_look(app, live)
    bg.resident = None                                     # x not loaded beside l
    bg.wall_empty = lambda: False                          # a dancer on the wall: no load now
    bg._click = bg._mode_set = False                       # (his click's moment used long ago)
    del events[:]
    assert bg._tick() == "waiting"
    assert bg.suggestion["unconfirmed"] == 1
    assert bg.suggestion["text"].endswith(WALL_UNCONFIRMED)
    assert _results(events)[-1]["winner"] is None


# ===================================================================================== F1 (c) the watch, the way back
def _switched_to_x(app, events):
    """Probe P1's Apply that went (frames at 35 ms at the press), its switch done: x @ 1280 live (model 2), l @ 1280
    kept beside it as the second model (``_on_switched`` keeps the old live one: no load for the way back)."""
    from runtime.api import SystemState
    from runtime.swipe_background import Resident
    live, _ = _budget_suggestion(app)
    asked = _watched(app)
    app.system_state = SystemState.RUN
    _frames_of(app, live, 35.1)
    dones = []
    real = app.swipe_bg.request_switch

    def request_switch(winner, text, on_done=None, **k):
        dones.append(on_done)
        return real(winner, text, on_done=on_done, **k)
    app.swipe_bg.request_switch = request_switch
    app._cb_apply_settings_swipe("x @ 1280")
    assert len(dones) == 1
    app.swipe_switch._underway = app.swipe_switch._want = None     # the switch over (its worker never started)
    live_x = _live(X1280, model_id=2)
    for who in (app, app.swipe_bg, app.swipe_switch):
        setattr(who, "_swipe_live_setting" if who is app else "live", lambda: live_x)
    app._swipe_model_id = lambda: 2
    l_model, l_runner = object(), object()
    app.swipe_bg.resident = Resident(L1280, l_model, l_runner, app.swipe_bg._resident_key(live_x), 0.0)
    del events[:]
    dones[0](True, "switched to x @ 1280")                 # its first frames ran: on_done, the loop thread
    return asked, dones, (l_model, l_runner)


def _tick_frames(app, values, dt=1.0 / 15):
    """Live frames through the loop's own tick (``_swipe_frame_tick``): a new timing dict each, ``dt`` apart."""
    rows = []
    t = [time.perf_counter()]
    real = time.perf_counter
    for v in values:
        app.processor = SimpleNamespace(timing={"total": float(v)})
        time.perf_counter = lambda: t[0]
        try:
            app._swipe_frame_tick()
        finally:
            time.perf_counter = real
        t[0] += dt
        rows.append(v)
    return rows


def test_f1c_after_a_slower_models_apply_its_line_says_its_frames_are_checked_then_save(real_app):  # noqa: F811
    """The switch went: the line and the toast say what runs and that its frames are checked for 10 s of RUN, then
    Save -- the watch is on, the way back (l @ 1280) loaded beside it.  Fails before: « Save the project to keep it »
    at once, nothing watched (probe P1b: the probation reads no frame time)."""
    app, events = real_app
    _switched_to_x(app, events)
    assert ("applied", WATCHED) in _progress(events)
    assert ("Running x @ 1280 (the swipe's pick) - its frames are checked for 10 s of RUN, then Save the project to "
            "keep it") in _toasts(events)
    w = app.swipe_bg.watch
    assert w is not None and (w.new, w.back_to, w.model_id) == (X1280, L1280, 2)
    assert app.swipe_bg.holds(L1280) and app.swipe_bg.status()["watch"]["back_to"] == "l @ 1280"


def test_f1c_twenty_late_frames_in_a_row_go_back_at_once_without_a_load(real_app):  # noqa: F811
    """With x live TouchDesigner's frames run 86 ms: after 20 frames in a row over the floor (1.7 s) the app goes
    back to l @ 1280 -- the seamless switch with l handed over as prepared (no load), its failure's instruction the
    way back's own; once l ran its first frames the line and a toast say so, nothing to do.  Fails before: x kept,
    nothing watched."""
    app, events = real_app
    asked, dones, (l_model, l_runner) = _switched_to_x(app, events)
    del events[:]
    _tick_frames(app, [86.0] * 19)
    assert app.swipe_bg.watch is not None and len(asked) == 2      # 19 in a row: not yet
    _tick_frames(app, [86.0])
    assert app.swipe_bg.watch is None and app.swipe_bg.last_watch["verdict"] == "back"
    assert asked[2:] == [("switch", L1280, None), ("worker",)]
    want = app.swipe_switch._want
    assert want["prepared"].model is l_model and want["prepared"].runner is l_runner     # no load: the resident
    assert want["todo"] == WAY_BACK_TODO and want["winner"] == L1280
    want["on_done"](True, "switched to l @ 1280")
    back = ("back to l @ 1280: with x @ 1280 the frames ran over the 15 fps floor (20 frames in a row over 67 ms) - "
            "nothing to do")
    assert ("applied", back) in _progress(events) and back in _toasts(events)


def test_f1c_one_in_twenty_over_the_floor_at_the_end_of_10_s_goes_back(real_app):  # noqa: F811
    """No run of 20, but 10 of some 150 frames over the floor (80 ms) over 10 s of RUN: their 95th percentile is over
    it -- back to l @ 1280 at the end of the watch, the line says « one in twenty took 80 ms or more »."""
    app, events = real_app
    asked, dones, _ = _switched_to_x(app, events)
    values = [80.0 if i % 15 == 7 else 50.0 for i in range(152)]
    _tick_frames(app, values)
    end = app.swipe_bg.last_watch                          # some 150 frames 1/15 s apart: 10 s of RUN watched
    assert end["verdict"] == "back" and end["why"] == "one in twenty took 80 ms or more"
    assert 150 <= end["frames"] <= 152 and end["watched_s"] == pytest.approx(10.0, abs=0.1)
    assert asked[2:] == [("switch", L1280, None), ("worker",)]


def test_f1c_frames_that_hold_the_floor_keep_the_model_and_the_line_says_save(real_app):  # noqa: F811
    """10 s of RUN at 50 ms: kept; nothing switches; the watched line becomes the Apply's usual « ... - Save the
    project to keep it ».  (Regression guard: the watch goes back only over the floor.)"""
    app, events = real_app
    asked, dones, _ = _switched_to_x(app, events)
    _tick_frames(app, [50.0] * 160)
    assert app.swipe_bg.watch is None and app.swipe_bg.last_watch["verdict"] == "kept"
    assert len(asked) == 2
    assert _progress(events)[-1] == ("applied", "running x @ 1280, the swipe's pick - Save the project to keep it")


def test_f1c_standby_and_pauses_add_nothing_and_a_model_change_ends_the_watch(real_app):  # noqa: F811
    """STANDBY frames are not watched (nor recorded), a frame more than 1 s after the one before adds no time; a
    load (another live model) ends the watch: nothing to go back from, nothing switches."""
    from runtime.api import SystemState
    app, events = real_app
    asked, dones, _ = _switched_to_x(app, events)
    app.system_state = SystemState.STANDBY
    _tick_frames(app, [200.0] * 40)
    w = app.swipe_bg.watch
    assert w is not None and w.ms == []
    app.system_state = SystemState.RUN
    _tick_frames(app, [50.0] * 3, dt=2.0)
    assert w.watched_s == 0.0 and len(w.ms) == 3
    app._swipe_model_id = lambda: 3                         # a reload: another model object live
    _tick_frames(app, [200.0])
    assert app.swipe_bg.watch is None and app.swipe_bg.last_watch["verdict"] == "ended" and len(asked) == 2


def test_f1c_the_way_back_without_its_model_loaded_says_so_and_what_to_do(real_app):  # noqa: F811
    """l @ 1280 is no longer loaded beside x (Auto set to off during the watch freed it): no load in the middle of
    a piece -- THE swipe fault says that x runs over the floor, that going back failed, and the one thing to do."""
    app, events = real_app
    asked, dones, _ = _switched_to_x(app, events)
    app.swipe_bg.resident = None
    del events[:]
    _tick_frames(app, [90.0] * 20)
    assert len(asked) == 2
    text = ("with x @ 1280 the frames ran over the 15 fps floor (20 frames in a row over 67 ms) and going back to "
            "l @ 1280 failed before it began (l @ 1280 is no longer loaded beside it): x @ 1280 still runs - "
            "relaunch the app between two pieces, without Save")
    assert app.swipe_switch.fault == text
    assert ("apply_failed", text) in _progress(events)
    assert [e.message for e in events if type(e).__name__ == "Alert"] == [text]


@pytest.mark.parametrize("before, said", [
    (True, "the switch to l @ 1280 failed before it began (its first frame failed): x @ 1280 still runs - relaunch "
           "the app between two pieces, without Save"),
    (False, "the switch to l @ 1280 failed (its first frame failed): x @ 1280 still runs - relaunch the app between "
            "two pieces, without Save"),
], ids=["before", "first-frames"])
def test_f1c_a_way_back_that_fails_in_the_switch_says_the_way_backs_instruction(before, said):
    """The switch's own failure sentence carries the request's ``todo`` (the way back's), not the Apply's « keep the
    current setting » -- the current setting is the one running over the floor."""
    from runtime.seamless_switch import SeamlessSwitch
    faults = []
    sw = SeamlessSwitch(processor=lambda: None, live=lambda: _live(X1280), engine_path=lambda c: "e",
                        port=None, notify=lambda kind, p: faults.append(p["text"]) if kind == "fault" else None)
    req = {"winner": L1280, "auto": False, "todo": WAY_BACK_TODO, "ticket": object()}
    sw._fail(req, "its first frame failed", X1280, L1280, before=before)
    assert faults == [said]


def test_f1c_save_after_a_way_back_writes_what_runs_and_the_same_confidence(real_app):  # noqa: F811
    """Probe P5, then the way back: the swap's bookkeeping is what Save writes -- x after the Apply, l again after
    the way back; the confidence never moved (neither carries one).  Nothing written by the app itself."""
    from test_swipe_keyoff import _live_model
    app, events = real_app
    _live_model(app)
    m = app.models
    m.current_model_name = L1280.model
    before = app._get_saveable_config()
    m.swap_live(object(), lambda *a, **k: [], X1280)
    assert app._get_saveable_config()["model"] == X1280.model
    m.swap_live(object(), lambda *a, **k: [], L1280)       # the way back: the same port, the same bookkeeping
    after = app._get_saveable_config()
    assert after["model"] == L1280.model and after["confidence"] == before["confidence"]
    assert after["yolo_imgsz"] == before["yolo_imgsz"]


# ============================================================================================ F2 the button's label
@pytest.mark.parametrize("state", ["run", "standby"])
def test_f2_his_press_on_his_verdict_does_not_land_on_a_suggestion_that_took_the_line(real_app, state):  # noqa: F811
    """Probe P2: his verdict « Apply x @ 1536 (STANDBY ...) » on the line; a first suggestion (l @ 1280) takes it a
    frame before his click is drained.  The click says « x @ 1536 »: the line holds l @ 1280 -- nothing switches,
    « that suggestion changed - read the line again ».  Fails before: switch to l @ 1280 asked (probes.log)."""
    from core.swipe import Candidate
    from runtime.api import SystemState
    app, events = real_app
    live = _live(X1280)
    _on(app, live)
    x1536 = Candidate("yolo11x-pose", 1536)
    result = SimpleNamespace(switch=True, winner=x1536)
    app.swipe.outcome = SimpleNamespace(result=result, to_dict=lambda: {"switch": True, "winner": x1536.label,
                                                                        "reason": "x @ 1536 covers 95 %"})
    app.swipe.applicable = lambda live_now: (None, x1536, 0.2)
    app._swipe_on_result(app.swipe.outcome.to_dict(), "")
    asked = _watched(app)
    app.swipe_switch.can_switch = lambda w: None if w == L1280 else "another input size"
    _look(app, live)
    assert app._swipe_shown == "background"
    app.system_state = SystemState.RUN if state == "run" else SystemState.STANDBY
    del events[:]
    app._cb_apply_settings_swipe(x1536.label)
    assert asked == [] and _toasts(events) == [CHANGED]
    assert app.swipe_bg.suggestion is not None                       # the line stands: he reads it again


def test_f2_the_gui_sends_the_label_its_button_was_drawn_for(real_app):  # noqa: F811
    """The panel's Apply (``WallDanceGUI._on_swipe_apply``) carries the winner its button was drawn for
    (``show_swipe_result``) through the adapter's ``ApplySettingsSwipe(label)``: the same winner applies, another
    one on the line is refused."""
    pytest.importorskip("dearpygui")
    from gui import WallDanceGUI
    from runtime.api import SystemState
    app, events = real_app
    live = _live()
    _on(app, live)
    asked = _watched(app)
    _look(app, live)
    app.system_state = SystemState.RUN
    gui = SimpleNamespace(callbacks=app.ui._build_callbacks())
    with pytest.MonkeyPatch.context() as mp:
        import gui as gui_mod
        for name in ("configure_item", "set_value", "does_item_exist"):
            mp.setattr(gui_mod.dpg, name, (lambda *a, **k: True) if name == "does_item_exist" else
                       (lambda *a, **k: None))
        mp.setattr(gui_mod, "scaled", lambda v: v, raising=False)
        WallDanceGUI.show_swipe_result(gui, {"switch": True, "winner": "x @ 1536", "reason": ""}, "")
        assert gui._swipe_apply_for == "x @ 1536"
        WallDanceGUI._on_swipe_apply(gui)
        app.api.drain()
        assert asked == [] and _toasts(events)[-1] == CHANGED
        WallDanceGUI.show_swipe_result(gui, {"switch": True, "winner": "l @ 1280", "reason": ""}, "")
        WallDanceGUI._on_swipe_apply(gui)
        app.api.drain()
    assert asked == [("switch", L1280, True), ("worker",)]


@pytest.mark.parametrize("args, applied, toast", [
    ({"label": "l @ 1280"}, True, None),
    ({"label": "x @ 1536"}, False, CHANGED),
    ({}, False, "Swipe Apply: nothing switched - the Apply names no setting (the line holds l @ 1280)"),
], ids=["named", "another", "none"])
def test_f2_the_remote_apply_names_the_setting(real_app, args, applied, toast):  # noqa: F811
    """The remote ApplySettingsSwipe (STANDBY: heavy) names the setting it applies: the line's -- applied; another
    one, or none -- nothing switches, one toast says why.  Fails before: it applied whatever the line held."""
    from runtime.api import SystemState
    from services.remote_api import RemoteApi
    app, events = real_app
    live = _live()
    _on(app, live)
    asked = _watched(app)
    _look(app, live)
    app.system_state = SystemState.STANDBY
    remote = RemoteApi(app.api, app.bus, token="t", roots={}, state_fn=lambda: "standby")
    remote.control_enabled = True
    del events[:]
    assert remote.submit("ApplySettingsSwipe", args)[0] == 200
    app.api.drain()
    if applied:
        assert asked == [("switch", L1280, True), ("worker",)]
    else:
        assert asked == [] and _toasts(events) == [toast]


def test_f2_with_the_automatic_swipe_off_a_press_for_another_verdict_is_refused(real_app):  # noqa: F811
    """P5's Apply (the automatic swipe off): his verdict on the line now names l @ 1280, the press was for x @ 1536
    -- nothing reloads.  (The automatic swipe off has no looker to take the line, but a new verdict can.)"""
    from runtime.api import SystemState
    from test_swipe_auto_apply_held_back import _his_verdict
    from test_swipe_keyoff import _live_model
    app, events = real_app
    _live_model(app)
    _his_verdict(app)
    asked = _watched(app, seamless=False)
    app.system_state = SystemState.STANDBY
    del events[:]
    app._cb_apply_settings_swipe("x @ 1536")
    assert asked == [] and _toasts(events) == [CHANGED]
    app._cb_apply_settings_swipe("l @ 1280")
    assert asked == [("reload", L1280.model)]


# ======================================================================================== F3 nothing while under way
@pytest.mark.parametrize("his", [False, True], ids=["no-verdict", "his-verdict-behind"])
def test_f3_a_double_press_is_refused_while_the_first_switch_is_under_way(real_app, his):  # noqa: F811
    """Probe P3: STANDBY, the suggestion's Apply pressed twice.  The second press switches nothing and says why --
    his verdict behind (x @ 1536) is not reloaded over the switch in flight.  Fails before: his reload queued while
    the seamless switch was busy (probes.log: ('reload', 'yolo11x-pose'))."""
    from core.swipe import Candidate
    from runtime.api import SystemState
    app, events = real_app
    live = _live(X1280)
    _on(app, live)
    asked = _watched(app)
    app.swipe_switch.can_switch = lambda w: None if w == L1280 else "another input size"
    if his:
        x1536 = Candidate("yolo11x-pose", 1536)
        app.swipe.outcome = SimpleNamespace(result=SimpleNamespace(switch=True, winner=x1536), to_dict=lambda: {})
        app.swipe.applicable = lambda live_now: (None, x1536, 0.2)
    _look(app, live)
    app.system_state = SystemState.STANDBY
    app._cb_apply_settings_swipe("l @ 1280")
    assert app.swipe_switch.busy()
    del events[:]
    app._cb_apply_settings_swipe("l @ 1280")              # the double click
    assert asked == [("switch", L1280, True), ("worker",)] and _toasts(events) == [UNDER_WAY]


def test_f3_no_apply_during_a_model_load(real_app):  # noqa: F811
    """A model load under way (the model combo, a project's): the Apply waits -- refused, nothing asked."""
    from runtime.api import SystemState
    app, events = real_app
    live = _live()
    _on(app, live)
    asked = _watched(app)
    _look(app, live)
    app.system_state = SystemState.RUN
    app.models._model_loading = True
    del events[:]
    app._cb_apply_settings_swipe("l @ 1280")
    assert asked == [] and _toasts(events) == [UNDER_WAY] and app.swipe_bg.suggestion is not None


# ============================================================================================= F4 Dismiss after Apply
def test_f4_dismiss_right_after_apply_stops_nothing_says_so_and_the_success_lifts_only_its_ban(real_app):  # noqa: F811
    """Probe P4: Apply then Dismiss at once.  Dismiss says the switch goes on (it cannot be stopped between two
    frames' worth of work) and changes nothing -- l is not put aside « not now » while it goes live, no ban lifted;
    the switch's success lifts the ban of l @ 1280 only, a ban held for another setting stays for Dismiss.  Fails
    before: l snoozed while switched to, and every ban lifted at the end."""
    from runtime.api import SystemState
    app, events = real_app
    live = _live(X1280)
    _on(app, live)
    _watched(app)
    _look(app, live)
    app.system_state = SystemState.RUN
    dones = []
    real = app.swipe_bg.request_switch
    app.swipe_bg.request_switch = lambda w, t, on_done=None, **k: dones.append(on_done) or real(w, t, on_done=on_done,
                                                                                               **k)
    app._cb_apply_settings_swipe("l @ 1280")
    app.swipe_bg._banned.update({L1280.key: "l.engine", "other@1920x1056": "o.engine"})
    del events[:]
    app._cb_dismiss_swipe()
    assert _toasts(events) == [DISMISS_GOES_ON] and _progress(events) == []
    assert app.swipe_switch.busy() and app.swipe_bg.auto.snoozed(1e9) is None
    assert set(app.swipe_bg._banned) == {L1280.key, "other@1920x1056"}
    app.swipe_switch._underway = app.swipe_switch._want = None
    dones[0](True, "switched to l @ 1280")
    assert ("applied", "running l @ 1280, the swipe's pick - Save the project to keep it") in _progress(events)
    assert set(app.swipe_bg._banned) == {"other@1920x1056"} and app.swipe_bg.suggestion is None


def test_f4_a_reload_apply_lifts_its_ban_only_once_it_runs(real_app):  # noqa: F811
    """Another input size in STANDBY (the exact load): queued -- the suggestion goes, no ban lifted yet; the load
    ran it on TensorRT -- its ban goes, the others stay."""
    from runtime.api import SystemState
    app, events = real_app
    live = _live()
    _on(app, live)
    asked = []
    app.swipe_switch.can_switch = lambda w: "another input size"
    app.models.request_setting = lambda *a, on_done=None, **k: asked.append(on_done) or None
    _look(app, live)
    app.system_state = SystemState.STANDBY
    app.swipe_bg._banned.update({L1280.key: "l.engine", "other@1920x1056": "o.engine"})
    app._cb_apply_settings_swipe("l @ 1280")
    assert len(asked) == 1 and app.swipe_bg.suggestion is None and len(app.swipe_bg._banned) == 2
    live_l = _live(L1280, model_id=9)
    app._swipe_live_setting = lambda: live_l
    app.models.model_manager.is_using_tensorrt = lambda: True
    asked[0](True)
    assert set(app.swipe_bg._banned) == {"other@1920x1056"}


# ======================================================================================== F5 the confidence dial
def test_f5_a_dial_move_since_the_suggestion_withdraws_it_at_the_press(real_app):  # noqa: F811
    """The suggestion was judged at confidence 0.15; the dial moved to 0.22: the press switches nothing,
    « suggestion withdrawn: the confidence changed since the suggestion ».  Fails before: applied (the confidence
    is not in LiveSetting.key)."""
    import dataclasses
    from runtime.api import SystemState
    app, events = real_app
    live = dataclasses.replace(_live(), confidence=0.15)
    _on(app, live)
    asked = _watched(app)
    _look(app, live)
    assert app.swipe_bg.suggestion["conf"] == 0.15
    moved = dataclasses.replace(live, confidence=0.22)
    app._swipe_live_setting = lambda: moved
    assert moved.key == live.key                            # not a new setting: looks and switches go on
    app.system_state = SystemState.RUN
    del events[:]
    app._cb_apply_settings_swipe("l @ 1280")
    assert asked == [] and app.swipe_bg.suggestion is None
    assert _toasts(events) == ["Swipe Apply: nothing switched - suggestion withdrawn: the confidence changed since the "
                               "suggestion"]


def test_f5_the_next_look_withdraws_it_too(real_app):  # noqa: F811
    """The looker's next tick sees the dial moved: the suggestion goes (its line « suggestion withdrawn: ... »), the
    streak with it."""
    import dataclasses
    app, events = real_app
    bg = app.swipe_bg
    live = dataclasses.replace(_live(), confidence=0.15)
    _on(app, live)
    _look(app, live)
    moved = dataclasses.replace(live, confidence=0.3)
    bg.live = lambda: moved
    bg._scene = (live.project, live.roi, live.plate, live.plate_ok, live.frame, live.enhance, False)
    bg.auto.mode = bg.auto.mode
    del events[:]
    bg._tick()
    assert bg.suggestion is None
    assert ("auto_cleared", "suggestion withdrawn: the confidence changed since the suggestion") in _progress(events)
