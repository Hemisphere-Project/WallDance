"""E2 (#t-040 ②, Plan Cordée): every alert kind stays in the alerts strip until it is cleared.

Before E2 only light_changed and plate_stale stayed (ui.adapter's STRIP_ALERTS); the other kinds were an 8 s
toast that any later toast replaced.  Now every api.Alert is pushed to the strip, and each kind has an end:

- the health monitor's kinds (fps_drop, no_detection, over_cap, height_stale, camera_down, gpu_temp) go when
  their condition ends -- the same branch that resets their sustain timer -- and a new episode rings at once;
- frame_error / tick_error go after a whole report interval (OPS_TICK_ERROR_ALERT_INTERVAL_S) with no failure
  of their kind; osc_send after a whole alert interval with no send failure;
- swipe_failed goes when nothing waits for Dismiss any more (api.SettingsSwipeHold(False)).
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from core.ops_monitor import HealthMonitor
from core.osc_output import OSCSender


def _mon(**kw):
    kw.setdefault("cooldown_s", 120.0)
    return HealthMonitor(no_detection_s=5.0, over_cap_s=5.0, height_stale_s=5.0, camera_down_s=5.0,
                         fps_sustain_s=5.0, gpu_temp_c=85.0, gpu_temp_sustain_s=5.0, gpu_poll_s=0.0,
                         min_baseline_samples=3, **kw)


def _tick(mon, now, **kw):
    args = dict(fps=20.0, n_tracked=1, in_run=True, model_ready=True, camera_open=True,
                camera_reconnecting=False, playback_active=False)
    args.update(kw)
    return mon.tick(now, **args)


def _run(mon, t0, t1, **kw):
    """Ticks once a second from t0 to t1 inclusive; the alerts fired, in order."""
    out = []
    for t in range(t0, t1 + 1):
        out += _tick(mon, float(t), **kw)
    return out


@pytest.mark.parametrize("kind, bad, good", [
    ("no_detection", dict(n_tracked=0), dict(n_tracked=1)),
    ("over_cap", dict(n_over_cap=2), dict(n_over_cap=0)),
    ("camera_down", dict(camera_open=False), dict(camera_open=True)),
    ("height_stale", dict(height_median=300.0, height_gate=(100.0, 200.0)),
     dict(height_median=150.0, height_gate=(100.0, 200.0))),
])
def test_a_health_alert_stays_until_its_condition_ends(kind, bad, good):
    mon = _mon()
    fired = _run(mon, 0, 10, **bad)
    assert [a.kind for a in fired] == [kind]
    assert mon.pop_cleared() == []                       # still the case: the entry stays
    _run(mon, 11, 11, **good)
    assert mon.pop_cleared() == [kind]                   # the condition ended: the entry goes
    _run(mon, 12, 14, **good)
    assert mon.pop_cleared() == []                       # once


@pytest.mark.parametrize("kind, bad, good", [
    ("no_detection", dict(n_tracked=0), dict(n_tracked=1)),
    ("camera_down", dict(camera_open=False), dict(camera_open=True)),
])
def test_a_new_episode_rings_at_once_after_a_clear(kind, bad, good):
    """The 120 s cooldown re-rings ONE episode; an episode that ended must not hide the next from the strip."""
    mon = _mon()
    assert [a.kind for a in _run(mon, 0, 10, **bad)] == [kind]
    _run(mon, 11, 11, **good)
    assert mon.pop_cleared() == [kind]
    assert [a.kind for a in _run(mon, 12, 22, **bad)] == [kind]       # 12 s later, well inside 120 s


def test_fps_drop_clears_when_the_fps_is_back_and_out_of_run():
    mon = _mon()
    _run(mon, 0, 5, fps=20.0)                                          # the baseline
    assert [a.kind for a in _run(mon, 6, 14, fps=5.0)] == ["fps_drop"]
    _run(mon, 15, 15, fps=20.0)
    assert mon.pop_cleared() == ["fps_drop"]
    assert [a.kind for a in _run(mon, 16, 24, fps=5.0)] == ["fps_drop"]
    _run(mon, 25, 25, fps=5.0, in_run=False)                           # STANDBY: not a live show any more
    assert mon.pop_cleared() == ["fps_drop"]


def test_gpu_temp_clears_under_its_threshold():
    temp = {"t": 90}
    mon = _mon(gpu_stats_fn=lambda: {"util": 50, "temp": temp["t"]})
    assert [a.kind for a in _run(mon, 0, 10)] == ["gpu_temp"]
    temp["t"] = 80
    _run(mon, 11, 11)
    assert mon.pop_cleared() == ["gpu_temp"]


def test_gpu_temp_with_no_reading_keeps_the_entry():
    """No GPU reading (util -1) says nothing about the temperature: the entry is not dropped on it."""
    stats = {"util": 50, "temp": 90}
    mon = _mon(gpu_stats_fn=lambda: dict(stats))
    _run(mon, 0, 10)
    stats.update(util=-1, temp=-1)
    _run(mon, 11, 15)
    assert mon.pop_cleared() == []


def test_nothing_shown_nothing_cleared():
    """Healthy ticks never clear a kind that is not on the strip (no AlertCleared noise once a second)."""
    mon = _mon()
    _run(mon, 0, 30)
    _run(mon, 31, 40, in_run=False)
    assert mon.pop_cleared() == []


# --------------------------------------------------------------------------- #
# OSC send failures: the entry goes after a whole quiet alert interval
# --------------------------------------------------------------------------- #
class _FailingClient:
    def send_message(self, address, args):
        raise PermissionError(13, "Permission denied")


class _OkClient:
    def send_message(self, address, args):
        pass


def test_osc_send_entry_clears_after_a_quiet_interval():
    osc = OSCSender("255.255.255.255", 9000)
    osc.enabled, osc.client = True, _FailingClient()
    assert osc.take_cleared() is False                   # never failed: nothing to clear
    osc._send("/x", [1])
    assert osc.take_alert()
    t = osc._last_error_t
    assert osc.take_cleared(t + osc.alert_interval_s - 0.1) is False
    assert osc.take_cleared(t + osc.alert_interval_s) is True
    assert osc.take_cleared(t + 10 * osc.alert_interval_s) is False      # once
    osc.client = _OkClient()
    osc._send("/x", [1])                                 # a good send changes nothing
    assert osc.take_cleared(t + 20 * osc.alert_interval_s) is False


# --------------------------------------------------------------------------- #
# The desktop adapter: every kind into the strip; swipe_failed out on its acknowledgement
# --------------------------------------------------------------------------- #
class _Gui:
    def __init__(self):
        self.alerts = {}
        self.toasts = []

    def show_toast(self, message, duration=3.0, color=None):
        self.toasts.append(message)

    def push_alert(self, key, message):
        self.alerts[key] = message

    def clear_alert(self, key):
        self.alerts.pop(key, None)

    def show_swipe_hold(self, held):
        self.held = held


def _adapter():
    pytest.importorskip("dearpygui")
    from runtime import api
    from ui.adapter import DpgUiAdapter
    ad = DpgUiAdapter(SimpleNamespace(submit=lambda cmd: None), SimpleNamespace(subscribe=lambda fn: None))
    ad.gui = _Gui()
    return ad, api


@pytest.mark.parametrize("kind", ["fps_drop", "no_detection", "over_cap", "height_stale", "camera_down",
                                  "gpu_temp", "light_changed", "plate_stale", "frame_error", "tick_error",
                                  "osc_send", "swipe_failed"])
def test_every_alert_kind_goes_to_the_strip_and_its_clear_removes_it(kind):
    ad, api = _adapter()
    ad._event_handlers[api.Alert](api.Alert(kind, f"{kind} - do this"))
    assert ad.gui.alerts == {kind: f"{kind} - do this"}
    assert ad.gui.toasts                                  # still said out loud once
    ad._event_handlers[api.AlertCleared](api.AlertCleared(kind))
    assert ad.gui.alerts == {}


def test_swipe_failed_goes_when_nothing_waits_for_dismiss():
    ad, api = _adapter()
    ad._event_handlers[api.Alert](api.Alert("swipe_failed", "Apply failed"))
    ad._event_handlers[api.SettingsSwipeHold](api.SettingsSwipeHold(True))      # Dismiss still waits
    assert "swipe_failed" in ad.gui.alerts
    ad._event_handlers[api.SettingsSwipeHold](api.SettingsSwipeHold(False))
    assert "swipe_failed" not in ad.gui.alerts
