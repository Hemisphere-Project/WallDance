"""H1 (hub walldance#t-057), headless (viewport-less DearPyGui): the setup window walks a new project through
its four steps -- the frame, the empty wall, a dancer, the card -- to Save, by its own buttons, the runtime's
answers fed as the adapter feeds them. The window's entry button is the next slice.
"""
from types import SimpleNamespace

import pytest

dpg = pytest.importorskip("dearpygui.dearpygui")

from runtime import api  # noqa: E402


def _walk(item):
    for slot in (0, 1, 2, 3):
        for child in dpg.get_item_children(item, slot) or []:
            yield child
            yield from _walk(child)


def _texts():
    from ui.calibrate_all_wizard import _BODY
    return [str(dpg.get_value(i)) for i in _walk(_BODY) if dpg.get_item_type(i).endswith("mvText")]


def _press(label):
    from ui.calibrate_all_wizard import _BODY
    for i in _walk(_BODY):
        if dpg.get_item_type(i).endswith("mvButton") and dpg.get_item_configuration(i)["label"] == label:
            dpg.get_item_configuration(i)["callback"]()
            return
    raise AssertionError(f"no button {label!r} on: {_texts()}")


@pytest.fixture
def wizard():
    from ui.calibrate_all_wizard import CalibrateAllWizard
    dpg.create_context()
    sent = []
    gui = SimpleNamespace(config={}, _center_modal=lambda tag, w, h: [0, 0])
    w = CalibrateAllWizard(gui, sent.append)
    try:
        yield w, sent
    finally:
        dpg.destroy_context()


def test_a_new_project_reaches_save_in_four_steps_by_the_window_buttons(wizard):
    from ui.calibrate_all_wizard import TAG, _DANCERS_INPUT
    w, sent = wizard
    w.open_setup()
    assert dpg.does_item_exist(TAG)
    assert not dpg.get_item_configuration(TAG)["modal"]          # the picture behind stays drawable
    steps = [w.state.setup_step]
    assert "Step 1 of 4 · The frame" in _texts()
    _press("The wall is drawn")
    dpg.set_value(_DANCERS_INPUT, 2)
    _press("Next: the empty wall")
    assert [type(c) for c in sent] == [api.SetMaxDancers] and sent[0].value == 2
    steps.append(w.state.setup_step)

    _press("The wall is empty")
    assert type(sent[-1]) is api.StartCalibration
    w.on_progress("plate 2/5")
    w.on_progress(None)
    assert w.on_report_card("Exposure 8 ms; plate taken") is True
    assert any("plate taken" in t for t in _texts())
    _press("Next: a dancer")
    steps.append(w.state.setup_step)

    _press("A DANCER, 10 s")
    assert type(sent[-1]) is api.StartDancerStep
    w.on_progress(None)
    assert w.on_dancer_card("Set: person height 104 px", "Her height: 104 px", "look at her waist") is True
    assert "look at her waist" in _texts()
    _press("Keep and save")
    assert [type(c) for c in sent[-2:]] == [api.DancerStepDecision, api.CheckReadiness]
    assert sent[-2].keep is True
    steps.append(w.state.setup_step)

    assert "Checking..." in _texts()
    assert w.on_readiness([{"name": "dancer size", "status": "skip", "detail": "not measured"},
                           {"name": "camera", "status": "ok", "detail": ""}]) is True
    texts = _texts()
    assert "Ready, with something to watch." in texts
    assert "NOT CHECKED  dancer size - not measured" in texts
    _press("Save")
    assert type(sent[-1]) is api.SaveConfig
    assert not w.active and not dpg.does_item_exist(TAG)

    assert steps == [1, 2, 3, 4]


def test_a_put_back_dancer_step_can_go_on_without_it(wizard):
    w, sent = wizard
    w._gui.config.update({"max_dancers": 3, "roi_enabled": True})
    w.open_setup()
    assert "The wall is drawn." in _texts()                       # a loaded project: its wall and its count
    _press("Next: the empty wall")
    assert sent == []                                             # the count did not change: nothing sent
    _press("The wall is empty")
    w.on_report_card("ok")
    _press("Next: a dancer")
    _press("A DANCER, 10 s")
    w.on_dancer_card("Set: enhancement ON")
    _press("Cancel - put back")
    assert sent[-1] == api.DancerStepDecision(keep=False)
    assert "Put back. Run it again, or go on without it." in _texts()
    _press("Go on without")
    assert type(sent[-1]) is api.CheckReadiness and w.state.setup_step == 4


def test_the_adapter_routes_the_card_and_the_rows_to_an_open_setup_window():
    import pathlib
    src = (pathlib.Path(__file__).resolve().parent.parent / "src" / "ui" / "adapter.py").read_text(encoding="utf-8")
    assert '"on_dancer_card"' in src and '"on_readiness"' in src


def test_the_calibrate_panel_has_the_setup_button_and_it_opens_the_window():
    import gui_builder
    from gui import WallDanceGUI
    from test_gui_x4_dancer_step import _Gui
    dpg.create_context()
    try:
        theme = dpg.add_theme()
        with dpg.texture_registry():
            tex = dpg.add_dynamic_texture(4, 4, [0.0] * 64)
        opened = []
        g = _Gui(theme, tex, {})
        g._on_setup = lambda *a: WallDanceGUI._on_setup(SimpleNamespace(callbacks={"on_setup": lambda: opened.append(1)}))
        gui_builder.build_ui(g)
        assert dpg.get_item_configuration("setup_wizard_btn")["label"] == "SETUP, 4 STEPS"
        panel = dpg.get_item_parent("setup_wizard_btn")
        while panel and dpg.get_item_alias(panel) != "phase_panel_wall":
            panel = dpg.get_item_parent(panel)
        assert panel, "the button sits in the 2 Calibrate panel"
        dpg.get_item_configuration("setup_wizard_btn")["callback"]()
        assert opened == [1]
    finally:
        dpg.destroy_context()
    src = (__import__("pathlib").Path(__file__).resolve().parent.parent / "src" / "ui" / "adapter.py").read_text(
        encoding="utf-8")
    assert '"on_setup": lambda: self.wizard and self.wizard.open_setup()' in src
