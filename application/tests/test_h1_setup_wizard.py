"""H1 (hub walldance#t-057): the four setup steps -- the frame, the empty wall, a dancer, the card -- on the
Calibrate All state machine (ui/wizard_state.py), headless. The gate: a new project reaches Save in four steps.
The renderer, its button and the GUI-level test come in the next slices; this is the machine they drive.
"""
from runtime import api
from ui import wizard_state as ws
from ui.wizard_state import WizardState


def _types(cmds):
    return [type(c) for c in cmds]


def test_a_new_project_reaches_save_in_four_steps():
    w = WizardState()
    seen = []

    assert w.open_setup() == []                       # a new project: no wall, no count
    seen.append(w.setup_step)
    assert w.step == ws.FRAME and not w.frame_ready
    assert w.frame_next() == []                       # nothing drawn, nothing set: stays on step 1
    assert w.step == ws.FRAME
    assert _types(w.set_dancers(2)) == [api.SetMaxDancers]
    assert w.on_roi_drawn() is True
    assert w.frame_ready
    w.frame_next()
    seen.append(w.setup_step)

    assert _types(w.start_wall()) == [api.StartCalibration]
    assert w.step == ws.WALL_RUNNING and w.setup_step == 2
    w.on_progress("plate 3/5")
    w.on_progress(None)                               # run ends; its card follows in the same drain
    assert w.on_report_card("Exposure 8 ms · plate taken") is True
    assert w.step == ws.WALL_REPORT
    w.wall_next()
    seen.append(w.setup_step)

    assert _types(w.start_dancer()) == [api.StartDancerStep]
    w.on_progress(None)
    assert w.on_dancer_card("Set: person height 104 px", "Her height: 104 px", "") is True
    assert w.step == ws.DANCER_CARD and w.setup_step == 3
    cmds = w.decide_dancer(True)
    assert _types(cmds) == [api.DancerStepDecision, api.CheckReadiness]
    assert cmds[0].keep is True and w.dancer_kept is True
    seen.append(w.setup_step)

    assert w.step == ws.CARD
    assert w.on_readiness([{"name": "camera", "status": "ok", "detail": ""}]) is True
    assert w.card_colour == "green"
    assert _types(w.save_setup()) == [api.SaveConfig]
    assert not w.active

    assert seen == [1, 2, 3, 4]


def test_a_loaded_project_opens_with_its_wall_and_count():
    w = WizardState()
    w.open_setup(dancers=3, roi_set=True)
    assert w.frame_ready and w.dancers == 3
    assert w.set_dancers(0) == [] and w.dancers == 3          # out of range: refused, nothing sent
    assert _types(w.set_frame_rect(0.1, 0.0, 0.8, 1.0)) == [api.SetRoiRect]
    assert w.set_frame_rect(0.1, 0.0, 0.0, 1.0) == []         # an empty rect is refused


def test_the_wall_can_be_run_again_and_a_cancelled_run_retries():
    w = WizardState()
    w.open_setup(dancers=1, roi_set=True)
    w.frame_next()
    w.start_wall()
    assert _types(w.cancel_wall_run()) == [api.StartCalibration]   # toggle-cancel
    assert w.step == ws.WALL_READY
    w.start_wall()
    w.on_progress(None)                               # stall: nothing follows
    assert w.step == ws.WALL_ENDED
    assert w.wall_next() == [] and w.step == ws.WALL_ENDED
    w.start_wall()
    w.on_report_card("wall not empty: lower left")
    assert _types(w.start_wall()) == [api.StartCalibration]       # « again » from the report
    assert w.step == ws.WALL_RUNNING


def test_a_dancer_step_put_back_stays_on_step_three_and_can_be_skipped():
    w = WizardState()
    w.open_setup(dancers=2, roi_set=True)
    w.frame_next()
    w.start_wall()
    w.on_report_card("ok")
    w.wall_next()
    w.start_dancer()
    w.on_dancer_card("Set: enhancement ON", check="the belt glare: look at her waist")
    assert w.dancer_check
    cmds = w.decide_dancer(False)
    assert _types(cmds) == [api.DancerStepDecision] and cmds[0].keep is False
    assert w.step == ws.DANCER_READY and w.dancer_kept is False
    assert _types(w.skip_dancer()) == [api.CheckReadiness]
    assert w.step == ws.CARD and w.setup_step == 4


def test_the_card_reads_the_worst_four_and_skip_is_never_green():
    w = WizardState()
    w.open_setup(dancers=2, roi_set=True)
    w.frame_next()
    w.start_wall()
    w.on_report_card("ok")
    w.wall_next()
    w.skip_dancer()
    rows = [{"name": f"r{i}", "status": "ok"} for i in range(5)]
    rows += [{"name": "dancer size", "status": "skip"}, {"name": "plate", "status": "warn"},
             {"name": "camera", "status": "fail"}]
    assert w.on_readiness(rows) is True
    assert len(w.card_rows) == ws.CARD_LINES
    assert [r["status"] for r in w.card_rows] == ["fail", "warn", "skip", "ok"]
    assert w.card_colour == "red"
    assert w.on_readiness(rows) is False              # only the answer the card asked for
    w2 = WizardState()
    w2.open_setup(dancers=1, roi_set=True)
    w2.frame_next(); w2.start_wall(); w2.on_report_card("ok"); w2.wall_next(); w2.skip_dancer()
    w2.on_readiness([{"name": "dancer size", "status": "skip"}, {"name": "camera", "status": "ok"}])
    assert w2.card_colour == "orange"


def test_close_cancels_what_runs_and_puts_back_an_open_dancer_card():
    w = WizardState()
    w.open_setup(dancers=1, roi_set=True)
    w.frame_next()
    w.start_wall()
    assert _types(w.close()) == [api.StartCalibration]
    w.open_setup(dancers=1, roi_set=True)
    w.frame_next(); w.start_wall(); w.on_report_card("ok"); w.wall_next(); w.start_dancer()
    assert _types(w.close()) == [api.StartDancerStep]
    w.open_setup(dancers=1, roi_set=True)
    w.frame_next(); w.start_wall(); w.on_report_card("ok"); w.wall_next(); w.start_dancer()
    w.on_dancer_card("Set: x")
    cmds = w.close()
    assert _types(cmds) == [api.DancerStepDecision] and cmds[0].keep is False


def test_back_walks_one_screen_and_calibrate_all_is_untouched():
    w = WizardState()
    w.open_setup(dancers=1, roi_set=True)
    w.frame_next()
    w.back()
    assert w.step == ws.FRAME
    w.frame_next(); w.start_wall(); w.on_report_card("ok"); w.wall_next()
    w.back()
    assert w.step == ws.WALL_REPORT
    w.wall_next(); w.skip_dancer()
    w.back()
    assert w.step == ws.DANCER_READY and not w.card_requested
    # the setup flow's actions do nothing in Calibrate All, and its report still lands on SCENE_REPORT
    c = WizardState()
    c.open()
    assert c.setup_step == 0 and c.mode == ws.MODE_CALIBRATE_ALL
    assert c.start_wall() == [] and c.set_dancers(2) == [] and c.skip_dancer() == []
    c.start_scene()
    assert c.on_report_card("ok") is True and c.step == ws.SCENE_REPORT
    assert c.on_dancer_card("x") is False and c.on_readiness([]) is False


def test_a_save_seen_on_the_card_says_so():
    w = WizardState()
    w.open_setup(dancers=1, roi_set=True)
    w.frame_next(); w.start_wall(); w.on_report_card("ok"); w.wall_next(); w.skip_dancer()
    assert w.on_project_saved() is True and w.saved
