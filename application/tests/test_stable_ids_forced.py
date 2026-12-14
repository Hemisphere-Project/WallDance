"""Stable IDs are always on (Thomas, 11/12, the eve of the first show).

On 11/12 the box was unticked for an hour and the points sent jumped between 0 and 6.
Every dancer-id change goes through WallDanceApp._cb_identity_slots (the GUI box, the
remote API's SetIdentitySlots, a project load): a request for OFF is overruled there.
"""
import types
from types import SimpleNamespace

import pytest

pytest.importorskip("torch")                      # app -> camera stack
from app import WallDanceApp                       # noqa: E402


def _fake_app():
    settings = SimpleNamespace(identity_slots_enabled=True, max_dancers=2, stability=1.0,
                               coast_s=1.4, use_ir_belt=True, static_ghost_guard=True,
                               smart_hold=True, static_release_s=0.0,
                               slot_filter_input="smoothed", osc_send_state=False)
    calls, syncs = [], []

    def configure(**kw):
        calls.append(dict(kw))
        for k, v in kw.items():
            setattr(settings, k, v)

    app = SimpleNamespace(settings=settings, processor=SimpleNamespace(configure_identity_slots=configure),
                          _SLOT_SYNC=WallDanceApp._SLOT_SYNC,
                          _sync=lambda kind, name, value: syncs.append((kind, name, value)))
    app._cb_identity_slots = types.MethodType(WallDanceApp._cb_identity_slots, app)
    return app, calls, syncs


def test_off_request_is_overruled():
    app, calls, syncs = _fake_app()
    app._cb_identity_slots(identity_slots_enabled=False)
    assert calls == [{"identity_slots_enabled": True}]
    assert app.settings.identity_slots_enabled is True
    assert ("checkbox", "identity_slots", True) in syncs     # the hidden box is put back ticked


def test_project_saved_with_stable_ids_off_loads_them_on():
    app, calls, _ = _fake_app()
    app.settings.identity_slots_enabled = False               # e.g. a config saved 11/12 18:47
    app._cb_identity_slots(identity_slots_enabled=False, max_dancers=3, stability=2.7)
    assert calls[-1]["identity_slots_enabled"] is True
    assert calls[-1]["max_dancers"] == 3 and calls[-1]["stability"] == 2.7
    assert app.settings.identity_slots_enabled is True


def test_other_knobs_leave_the_flag_alone():
    app, calls, _ = _fake_app()
    app._cb_identity_slots(max_dancers=2)
    assert calls == [{"max_dancers": 2}]
