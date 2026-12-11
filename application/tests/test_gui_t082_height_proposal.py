"""#t-082: the height guard's proposal band -- the real WallDanceGUI built by the real DpgUiAdapter in a viewport-less
DearPyGui context (the support band's pattern): the HeightProposal event shows it, « Use N px » / « Ignore » send
their commands, HeightProposalCleared takes it down."""
import pytest

from runtime import api

dpg = pytest.importorskip("dearpygui.dearpygui")


@pytest.fixture
def band():
    from ui.adapter import DpgUiAdapter
    rt, bus = api.RuntimeAPI(), api.EventBus()
    adapter = DpgUiAdapter(rt, bus)
    adapter.create_gui({"camera_type": "IDS_PEAK"})
    got = []
    rt.register(api.UseHeightProposal, got.append)
    rt.register(api.IgnoreHeightProposal, got.append)
    try:
        yield rt, bus, adapter.gui, got
    finally:
        dpg.destroy_context()


def _shown():
    return bool(dpg.get_item_configuration("height_proposal_window")["show"])


def test_the_proposal_shows_and_use_sends_the_value_on_its_button(band):
    from gui_builder import HEIGHT_PROPOSAL_IGNORE_LABEL
    rt, bus, gui, got = band
    assert not _shown()
    bus.publish(api.HeightProposal(150, 736, "100 % outside the size gate", True, 1080))
    assert _shown()
    assert dpg.get_item_configuration("height_proposal_use_btn")["label"] == "Use 736 px"
    assert dpg.get_item_configuration("height_proposal_ignore_btn")["label"] == HEIGHT_PROPOSAL_IGNORE_LABEL == "Ignore"
    text = dpg.get_value("height_proposal_text")
    assert "stays 150 px" in text and "Someone near the camera?" in text
    dpg.get_item_callback("height_proposal_use_btn")()          # within the double-click guard: ignored
    rt.drain()
    assert got == [] and _shown()
    gui._height_proposal_shown_t -= 5.0
    dpg.get_item_callback("height_proposal_use_btn")()
    rt.drain()
    assert got == [api.UseHeightProposal(736)] and not _shown()


def test_ignore_and_the_cleared_event(band):
    rt, bus, gui, got = band
    bus.publish(api.HeightProposal(150, 300, "why"))
    assert "Someone near" not in dpg.get_value("height_proposal_text")
    gui._height_proposal_shown_t -= 5.0
    dpg.get_item_callback("height_proposal_ignore_btn")()
    rt.drain()
    assert got == [api.IgnoreHeightProposal()] and not _shown()
    bus.publish(api.HeightProposal(150, 300, "why"))
    assert _shown()
    bus.publish(api.HeightProposalCleared(300, "expired"))
    assert not _shown()


def test_the_main_loop_publishes_the_proposal_its_plausibility_and_its_end():
    from types import SimpleNamespace
    from core.auto_height import HeightProposal
    from runtime.main_loop import MainLoop
    events = []
    proc = SimpleNamespace(height_proposal=None, tick_height_proposal=lambda: None)
    app = SimpleNamespace(processor=proc, bus=SimpleNamespace(publish=events.append),
                          settings=SimpleNamespace(roi_enabled=True, roi_h=900),
                          camera=SimpleNamespace(state=SimpleNamespace(height=1080)))
    loop = object.__new__(MainLoop)
    loop.app = app
    loop._height_proposal_tick()
    assert events == []
    p = HeightProposal(old=150, value=736, why="w", since=0.0, seen_t=0.0)
    proc.height_proposal = p
    loop._height_proposal_tick()
    loop._height_proposal_tick()                                # unchanged: published once
    assert events == [api.HeightProposal(150, 736, "w", True, 900)]
    p.value = 740
    loop._height_proposal_tick()
    assert events[-1].value == 740
    p.outcome, proc.height_proposal = "expired", None
    loop._height_proposal_tick()
    assert events[-1] == api.HeightProposalCleared(740, "expired")
    proc.height_proposal = HeightProposal(old=150, value=200, why="w", since=0.0, seen_t=0.0)
    loop._height_proposal_tick()
    assert events[-1].implausible is False                      # 200 < 25 % of 900
