"""#t-070 F2c: the operator swipe's planner (« Try other settings ») tries the input fitted to the zone for both
models when it has an engine (static, else the dynamic one: ``engine_exists`` goes through ``engine_for`` in the app),
and keeps its own rule for a model whose fitted input has none.  CPU only, no engine, no model."""
from types import SimpleNamespace

import numpy as np

from core.swipe import Candidate
from core.swipe_runner import plan_candidates

L, X = "yolo11l-pose", "yolo11x-pose"
L1280 = Candidate(L, 1280)
X1280 = Candidate(X, 1280)


def test_the_planner_tries_the_fitted_input_for_both_models():
    fitted = {L: (1856, 1024), X: (1600, 864)}            # the machine caps x lower
    plan = plan_candidates(X1280, 965, 1771, lambda c: True, dancer_net_px=78.0, fitted=fitted)
    assert plan.candidates == [X1280, Candidate(X, 1280, (1600, 864)), Candidate(L, 1280, (1856, 1024))]
    skipped = dict((c.label, why) for c, why in plan.skipped)
    assert skipped["x @ 1920 x 1056"] == "the input fitted to the zone (1600 x 864) is tried"
    assert skipped["l @ 1920 x 1056"] == "the input fitted to the zone (1856 x 1024) is tried"


def test_the_planner_keeps_its_rule_for_a_model_whose_fitted_input_has_no_engine():
    fitted = {L: (1856, 1024), X: (1856, 1024)}
    has = lambda c: not (c.model == X and c.shape == (1856, 1024))          # noqa: E731
    plan = plan_candidates(X1280, 965, 1771, has, dancer_net_px=78.0, fitted=fitted)
    assert plan.candidates == [X1280, Candidate(X, 1280, (1920, 1056)), Candidate(L, 1280, (1856, 1024))]
    skipped = dict((c.label, why) for c, why in plan.skipped)
    assert skipped["x @ 1856 x 1024"] == "no engine on this machine for the input fitted to the zone"
    assert "build" not in skipped["x @ 1856 x 1024"]      # the swipe runs during the show: never a build named


def test_the_planner_on_the_facade_is_unchanged_and_large_dancers_ignore_sizes():
    fitted = {L: (1920, 1056), X: (1920, 1056)}           # the facade: the fitted input IS the largest preset
    base = plan_candidates(X1280, 965, 1771, lambda c: True, dancer_net_px=78.0)
    assert plan_candidates(X1280, 965, 1771, lambda c: True, dancer_net_px=78.0, fitted=fitted).candidates == \
        base.candidates
    big = plan_candidates(X1280, 965, 1771, lambda c: True, dancer_net_px=230.0, fitted={L: (1248, 704)})
    assert big.candidates == [X1280, L1280]


def test_the_controller_hands_the_fitted_input_to_the_planner(monkeypatch):
    import runtime.swipe_controller as sc
    seen = {}

    def spy(*a, **k):
        seen.update(k)
        raise RuntimeError("planned")                    # stop there: the plan is what is tested
    monkeypatch.setattr(sc, "plan_candidates", spy)
    frames = [SimpleNamespace(image=np.zeros((1776, 1296, 3), np.uint8), obs=None, boxes=[], lost=False)]
    proc = SimpleNamespace(swipe_snapshot=lambda: (frames, 0, 1.0, True), settings=SimpleNamespace(confidence=0.2),
                           dancer_height=None, last_lb_scale=0.0, _swipe_tap=None)
    monkeypatch.setattr(sc.SwipeInput, "from_processor", staticmethod(
        lambda p: SimpleNamespace(roi=lambda fw, fh: (135, 3, 965, 1771))))
    live = sc.LiveSetting("p", X1280, 1, True)
    c = sc.SwipeController(processor=lambda: proc, live=lambda: live, engine_path=lambda c: c.engine_file,
                           plate_ready=lambda: True, engine_exists=lambda p: True, poll_s=0.01, pace=False,
                           fitted=lambda: {L: (1856, 1024), X: (1600, 864)})
    assert c.start() is None
    c.join(5)
    assert seen["fitted"] == {L: (1856, 1024), X: (1600, 864)}
    c2 = sc.SwipeController(processor=lambda: proc, live=lambda: live, engine_path=lambda c: c.engine_file,
                            plate_ready=lambda: True, engine_exists=lambda p: True, poll_s=0.01, pace=False,
                            fitted=lambda: 1 / 0)                       # a failing source: the planner's own rule
    seen.clear()
    assert c2.start() is None
    c2.join(5)
    assert seen["fitted"] is None
