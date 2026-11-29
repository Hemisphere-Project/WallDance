"""P6/P7 (Plan Cordee): a background suggestion is advice WITH its Apply button -- the build as it ships since 29/11
(``core.config.SWIPE_AUTO_APPLY_RELEASED`` True; the owner, his words: « i want advice + apply button ! »).

From 28/11 to 29/11 a suggestion was advice only: « ..., seen twice: note the time and this line », no button, every
door refused (that lever: ``test_swipe_auto_apply_held_back``).  Now the line keeps its words -- what it proposes,
the gain, the cost, « note the time and this line » -- and its Apply is back beside it, the technician's choice.
One test per door, on a real ``WallDanceApp`` (no main loop, CPU; the looker thread never started, the looks through
the policy's own advice as in ``test_swipe_line_not_redrawn_app``) and the swipe panel headless:

1. the line and its button: the same advice line, the Apply button « Apply l @ 1280 » and Dismiss, one toast;
2. the same input in RUN: the seamless switch through the resident (``request_switch(..., suggestion=True)``) -- the
   show runs on -- and once its first frames ran, « Running ... (the swipe's pick) - Save the project to keep it »;
3. a slower model the budget rule advises (x from l, its frame under the 15 fps floor): the line names the cost,
   and its Apply is the same seamless switch;
4. another input size: the button says « (STANDBY: a few seconds without tracking) »; in RUN it is refused with a
   line that says so, nothing switches, the suggestion stays; in STANDBY the exact load (``request_setting``);
5. that load refused at once (no engine, a load under way): nothing changes, the suggestion stays on its line;
6. that load failing: what ran keeps running, and the line says so;
7. the seamless switch failing: what ran keeps running, and the red line says so;
8. the remote ApplySettingsSwipe: STANDBY only (HEAVY), as for the operator's own verdict.
"""
import pytest

from test_seamless_switch import L1280, X1280, _live
from test_swipe_auto_apply_held_back import ADVICE_LINE, ADVICE_TOAST, _panel, _results, _suggested, _watched
from test_swipe_auto_lock import _toasts, real_app  # noqa: F401 - the fixture
from test_swipe_line_not_redrawn_app import _failed_apply, _on

STANDBY_LABEL = "Apply l @ 1280\n(STANDBY: a few seconds\nwithout tracking)"
REFUSED_IN_RUN = ("Apply: stop the show first - this Apply reloads the model (another input size), a few seconds "
                  "without tracking")


def _progress(events):
    return [(e.state, e.text) for e in events if type(e).__name__ == "SettingsSwipeProgress"]


def _other_size(app):
    """The winner's Apply is the STANDBY reload: the seamless switch says why not (as for another input size)."""
    app.swipe_switch.can_switch = lambda w: "another input size"


# ------------------------------------------------------------------------------------------------ the flag itself
def test_the_build_ships_the_suggestions_apply_released():
    """29/11: the flag is True, and it opens the suggestion's Apply only -- mode auto stays out of this build.
    Fails before: False (advice only)."""
    import core.config
    from core import swipe_auto
    assert core.config.SWIPE_AUTO_APPLY_RELEASED is True
    assert swipe_auto.apply_released() is True
    assert swipe_auto.MODE_AUTO not in swipe_auto.released_modes()


# ------------------------------------------------------------------------------------------ 1. the line, the button
def test_the_suggestion_is_advice_with_its_apply_button_and_dismiss(real_app):  # noqa: F811
    """The line keeps the advice's words, the Apply button « Apply l @ 1280 » and Dismiss beside it, one toast.
    Fails before: no Apply button (« advice_only »)."""
    from gui_constants import WARN_AMBER
    app, events = real_app
    app.swipe_switch.can_switch = lambda w: None          # its engine built: the seamless Apply
    _suggested(app)
    assert app.swipe_bg.suggestion["text"] == ADVICE_LINE
    shown = _results(events)
    assert len(shown) == 1 and "advice_only" not in shown[0]
    assert shown[0]["apply_seamless"] is True and shown[0]["apply_label"] == "Apply l @ 1280"
    assert [t for t in _toasts(events) if t.startswith("A better model")] == [ADVICE_TOAST]
    ((line, apply_shown, label, dismiss_shown, colour),) = _panel(shown)
    assert (line, apply_shown, label, dismiss_shown) == (ADVICE_LINE, True, "Apply l @ 1280", True)
    assert colour == WARN_AMBER


def test_a_look_naming_it_again_keeps_the_line_and_its_button(real_app):  # noqa: F811
    """A third look naming it: « seen 3 times: note the time and this line », redrawn silently, the button still
    there.  Fails before: no button."""
    from test_swipe_line_not_redrawn_app import _judged
    app, events = real_app
    app.swipe_switch.can_switch = lambda w: None
    live = _suggested(app)
    del events[:]
    assert _judged(app, live, 300.0) == "run"
    shown = _results(events)
    assert len(shown) == 1 and shown[0]["auto"]["text"].endswith(", seen 3 times: note the time and this line")
    assert _toasts(events) == [] and [s[1] for s in _panel(shown)] == [True]


# ------------------------------------------------------------------------------------ 2. same input: between frames
def test_same_input_in_run_its_apply_switches_between_two_frames_the_show_runs_on(real_app):  # noqa: F811
    """RUN, the winner's engine built at the live input: Apply asks the seamless switch, told it is the suggestion's
    (the resident handed over, no reload); once its first frames ran the suggestion goes and the line and a toast
    say what runs and to Save.  Fails before: « nothing switched - a suggestion is advice only in this build »."""
    from runtime.api import SystemState
    app, events = real_app
    asked = _watched(app)
    _suggested(app)
    app.system_state = SystemState.RUN
    dones = []
    real = app.swipe_bg.request_switch

    def request_switch(winner, text, on_done=None, suggestion=False):
        dones.append(on_done)
        return real(winner, text, on_done=on_done, suggestion=suggestion)
    app.swipe_bg.request_switch = request_switch
    del events[:]
    app._cb_apply_settings_swipe()
    assert asked == [("switch", L1280, True), ("worker",)] and len(dones) == 1    # the switch asked: nothing reloads
    assert app.models._pending_model_switch is None and app._swipe_pending_apply is None
    assert _progress(events) == [("applying", "switching to l @ 1280 between two frames...")]
    assert _toasts(events) == []
    del events[:]
    dones[0](True, "switched to l @ 1280")                # its first frames ran (the switch's on_done, loop thread)
    assert app.swipe_bg.suggestion is None
    assert ("applied", "running l @ 1280, the swipe's pick - Save the project to keep it") in _progress(events)
    assert "Running l @ 1280 (the swipe's pick) - Save the project to keep it" in _toasts(events)


# ------------------------------------------------------------------------------- 3. a slower model the floor allows
def test_a_slower_model_the_budget_rule_advises_names_its_cost_and_its_apply_switches_between_frames(real_app):  # noqa: F811,E501
    """l live, x clearly better on two looks, the frame with x about 52 ms under the 15 fps floor (the laptop's
    figures of 26/11): the line names that cost and ends in the advice; its Apply is the seamless switch to x, as
    any same-input suggestion's.  Fails before: no button, every door refused."""
    from core.swipe import SwipeResult, SwipeRow
    from runtime.api import SystemState
    app, events = real_app
    live = _live(L1280)
    _on(app, live)
    asked = _watched(app)
    ms = {L1280: 11.6, X1280: 21.3}
    rows = [SwipeRow(X1280, 0.97, 0.0, None, gain=0.09), SwipeRow(L1280, 0.88, 0.0, None)]
    result = SwipeResult(L1280, X1280, True, rows, "x @ 1280 covers 97 %")
    bg = app.swipe_bg
    for t in (100.0, 200.0):
        app.processor.loop_clock = lambda t=t: t
        bg._act(bg.auto.advise(t, result, newest_frame_t=t + 50.0, ms=ms, frame_ms=35.1), result, live)
    assert bg.suggestion is not None and bg.suggestion["winner_c"] == X1280
    assert bg.suggestion["text"] == ("x @ 1280 covers 97 % of the dancers, l @ 1280 88 % (a frame would take about "
                                     "52 ms against 35; the floor is 15 fps (67 ms)), seen twice: note the time "
                                     "and this line")
    shown = _results(events)
    assert shown and shown[-1].get("apply_label") == "Apply x @ 1280" and "advice_only" not in shown[-1]
    app.system_state = SystemState.RUN
    from test_swipe_guard import _frames_of
    _frames_of(app, live, 35.1)       # P7 sguard: the press re-checks the frame on real RUN frames -- still 35 ms
    del events[:]
    app._cb_apply_settings_swipe()
    assert asked == [("switch", X1280, True), ("worker",)]
    assert _progress(events) == [("applying", "switching to x @ 1280 between two frames...")]


# ------------------------------------------------------------------------------- 4. another input size: STANDBY only
def test_another_input_size_its_button_says_standby_and_in_run_it_is_refused_with_a_line(real_app):  # noqa: F811
    """The Apply is the reload: its button says « (STANDBY: a few seconds without tracking) »; pressed in RUN it is
    refused by a toast that says why and that it needs STANDBY -- nothing asked, the suggestion stays on its line.
    (Held back before: « nothing switched - a suggestion is advice only in this build ».)"""
    from runtime.api import SystemState
    app, events = real_app
    asked = _watched(app, seamless=False)
    _other_size(app)
    _suggested(app)
    shown = _results(events)
    assert shown[-1]["apply_seamless"] is False
    assert shown[-1]["apply_label"] == "Apply l @ 1280 (STANDBY: a few seconds without tracking)"
    assert [s[2] for s in _panel(shown)] == [STANDBY_LABEL]
    app.system_state = SystemState.RUN
    del events[:]
    app._cb_apply_settings_swipe()
    assert asked == [] and _toasts(events) == [REFUSED_IN_RUN]
    assert app.swipe_bg.suggestion is not None and app._swipe_shown == "background"


def test_another_input_size_in_standby_its_apply_is_the_exact_load(real_app):  # noqa: F811
    """STANDBY: the reload through ``request_setting`` (the exact load: TensorRT at exactly that input, or nothing),
    the suggestion goes (applied, not « not now »), the line says it switches, the looker waits for it."""
    from runtime.api import SystemState
    app, events = real_app
    asked = _watched(app, seamless=False)
    _other_size(app)
    _suggested(app)
    app.system_state = SystemState.STANDBY
    del events[:]
    app._cb_apply_settings_swipe()
    assert asked == [("reload", L1280.model)]
    assert app.swipe_bg.suggestion is None and app.swipe_bg.auto.snoozed(app.processor.loop_clock()) is None
    assert app._swipe_pending_apply is not None and app._swipe_bg_busy() == "an Apply is under way"
    assert ("applying", "switching to l @ 1280...") in _progress(events)


# ---------------------------------------------------------------------------------- 5. that load refused at once
def test_a_reload_refused_at_once_leaves_the_suggestion_on_its_line(real_app):  # noqa: F811
    """``request_setting`` refuses (no engine at that input, a load under way): one toast says why, nothing
    changed, and the suggestion stays where it was -- its line, its button.  Fails before: the suggestion was put
    away before the load was asked, so a refused Apply took the line with it."""
    from runtime.api import SystemState
    app, events = real_app
    _watched(app, seamless=False)
    _other_size(app)
    _suggested(app)
    app.models.request_setting = lambda *a, **k: "no engine yolo11l-pose_1280.engine"
    app.system_state = SystemState.STANDBY
    del events[:]
    app._cb_apply_settings_swipe()
    assert _toasts(events) == ["Swipe Apply: no engine yolo11l-pose_1280.engine"]
    assert app.swipe_bg.suggestion is not None and app._swipe_shown == "background"
    assert _progress(events) == [] and app._swipe_pending_apply is None


# ------------------------------------------------------------------------------------- 6. that load failing
def test_a_reload_that_fails_keeps_what_ran_and_says_so(real_app):  # noqa: F811
    """The exact load of the winner fails (its engine did not load): the model that ran still runs, its input as
    before, and the swipe line says so in red, with Dismiss -- « Apply of l @ 1280 failed: its engine did not load;
    x @ 1280 still runs, as before - press Dismiss (...) »."""
    from runtime.api import SystemState
    app, events = real_app
    asked = []
    _other_size(app)
    _suggested(app)
    app.models.request_setting = lambda *a, on_done=None, **k: asked.append(on_done) or None
    app.system_state = SystemState.STANDBY
    app._cb_apply_settings_swipe()
    assert len(asked) == 1 and app._swipe_pending_apply is not None
    del events[:]
    asked[0](False)                                       # the load ran and failed: the old model kept (rollback)
    failed = [text for state, text in _progress(events) if state == "apply_failed"]
    assert len(failed) == 1, _progress(events)
    assert failed[0].startswith("Apply of l @ 1280 failed: its engine did not load; x @ 1280 still runs, as before "
                                "- press Dismiss (")
    assert app.swipe.fault and app._swipe_pending_apply is None


# ------------------------------------------------------------------------------- 7. the seamless switch failing
def test_a_seamless_apply_that_fails_keeps_what_ran_and_says_so(real_app):  # noqa: F811
    """RUN, the switch's load finds no room on the GPU: the switch never began, the live model still runs, and the
    red line says so and what to do (keep the current setting); the background notes whose switch failed."""
    from runtime.api import SystemState
    app, events = real_app
    live = _live()
    _on(app, live)
    from test_swipe_line_not_redrawn_app import _suggestion_shown
    _suggestion_shown(app, events, live)
    app.system_state = SystemState.RUN
    text = _failed_apply(app, events)
    assert text == ("the switch to l @ 1280 failed before it began (no room on the GPU: 312 MB free): x @ 1280 "
                    "still runs - keep the current setting")
    assert app.swipe_bg._fault_why == (text, "the last Apply failed")      # whose switch: the Apply's
    assert app._swipe_live_setting().candidate == X1280


# --------------------------------------------------------------------------------------------- 8. the remote door
@pytest.mark.parametrize("state,applied", [("standby", True), ("run", False)])
def test_the_remote_apply_is_standby_only_as_for_the_operators_verdict(real_app, state, applied):  # noqa: F811
    """The remote ApplySettingsSwipe on the suggestion: HEAVY -- in STANDBY it applies it (the seamless switch
    here); in RUN the remote refuses it before the app sees it."""
    from runtime.api import SystemState
    from services.remote_api import RemoteApi
    app, events = real_app
    asked = _watched(app)
    _suggested(app)
    app.system_state = SystemState.STANDBY if state == "standby" else SystemState.RUN
    remote = RemoteApi(app.api, app.bus, token="t", roots={}, state_fn=lambda: state)
    remote.control_enabled = True
    code = remote.submit("ApplySettingsSwipe", {"label": L1280.label})[0]     # (P7 sguard: it names the setting)
    app.api.drain()
    if applied:
        assert code == 200 and asked == [("switch", L1280, True), ("worker",)]
    else:
        assert code != 200 and asked == []
        assert app.swipe_bg.suggestion is not None


# ------------------------------------------------------------------------------------------- the operator's own
def test_regression_guard_the_operators_own_verdict_is_untouched(real_app):  # noqa: F811
    """His own verdict on the line, a suggestion behind it: his Apply is his verdict's, not told it is a suggestion.
    (Passes before as well.)"""
    from runtime.api import SystemState
    from test_swipe_auto_apply_held_back import _his_verdict
    from test_swipe_keyoff import _live_model
    from test_swipe_keyoff import _on as _mode_on
    app, events = real_app
    _mode_on(app, "suggest")
    _live_model(app)
    app.swipe_bg.suggestion = {"kind": "suggest", "winner": L1280.label, "text": ADVICE_LINE, "winner_c": L1280,
                               "live_key": app._swipe_live_setting().key, "live": app._swipe_live_setting(),
                               "wall": app.swipe_bg.wall()}
    _his_verdict(app)
    asked = _watched(app)
    app.system_state = SystemState.RUN
    del events[:]
    app._cb_apply_settings_swipe()
    assert asked == [("switch", L1280, None), ("worker",)] and _toasts(events) == []
