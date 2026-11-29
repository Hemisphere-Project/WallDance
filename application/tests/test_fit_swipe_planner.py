"""#t-070 F2c: the operator swipe's planner (« Try other settings ») tries the input fitted to the zone for both
models when it has an engine (static, else the dynamic one: ``engine_exists`` goes through ``engine_for`` in the app).
#t-070 fitfix: like with like -- ONE size per plan, the live model's fitted input, for every model (the live model
too when it runs another input); a model this machine is too slow for there is named and left out, never tried at
another size; without an engine for the live model there, the planner's own rule.  CPU only, no engine, no model."""
from types import SimpleNamespace

import numpy as np

from core.swipe import Candidate
from core.swipe_runner import plan_candidates

L, X = "yolo11l-pose", "yolo11x-pose"
L1280 = Candidate(L, 1280)
X1280 = Candidate(X, 1280)


def _sizes(plan):
    return {(c.imgsz, c.shape) for c in plan.candidates[1:]}


def test_the_planner_tries_both_models_at_the_live_models_fitted_input():
    fitted = {L: (1856, 1024), X: (1600, 864)}            # the machine caps x lower; x runs live
    plan = plan_candidates(X1280, 965, 1771, lambda c: True, dancer_net_px=78.0, fitted=fitted)
    assert plan.candidates == [X1280, Candidate(X, 1280, (1600, 864)), Candidate(L, 1280, (1600, 864))]
    assert len(_sizes(plan)) == 1                         # like with like: never l at one input, x at another
    skipped = dict((c.label, why) for c, why in plan.skipped)
    assert skipped["x @ 1920 x 1056"] == "the input fitted to the zone (1600 x 864) is tried for every model"


def test_a_model_too_slow_at_the_fitted_input_is_named_not_tried_elsewhere():
    fitted = {L: (1856, 1024), X: (1600, 864)}            # l runs live; x cannot carry l's fitted input here
    l_live = Candidate(L, 1280, (1920, 1056))
    plan = plan_candidates(l_live, 965, 1771, lambda c: True, dancer_net_px=78.0, fitted=fitted)
    assert plan.candidates == [l_live, Candidate(L, 1280, (1856, 1024))]
    skipped = dict((c.label, why) for c, why in plan.skipped)
    assert skipped["x @ 1856 x 1024"] == ("too slow for this machine at 1856 x 1024 (its fitted input is 1600 x 864): "
                                          "the models are compared at one input")
    assert not any(c.model == X for c in plan.candidates)


def test_without_an_engine_for_the_live_model_at_the_fitted_input_the_rule_holds():
    fitted = {L: (1856, 1024), X: (1856, 1024)}
    has = lambda c: not (c.model == X and c.shape == (1856, 1024))          # noqa: E731
    plan = plan_candidates(X1280, 965, 1771, has, dancer_net_px=78.0, fitted=fitted)
    assert plan.candidates == [X1280, Candidate(X, 1280, (1920, 1056)), Candidate(L, 1280, (1920, 1056))]
    assert len(_sizes(plan)) == 1
    skipped = dict((c.label, why) for c, why in plan.skipped)
    assert skipped["x @ 1856 x 1024"].startswith("no engine on this machine for the input fitted to the zone")
    assert "build" not in skipped["x @ 1856 x 1024"]      # the swipe runs during the show: never a build named
    # the other model without an engine at the fitted input: named, not tried at another size
    has_l = lambda c: not (c.model == L and c.shape == (1856, 1024))        # noqa: E731
    plan = plan_candidates(Candidate(X, 1280, (1856, 1024)), 965, 1771, has_l, dancer_net_px=78.0, fitted=fitted)
    assert plan.candidates == [Candidate(X, 1280, (1856, 1024))]
    assert dict((c.label, w) for c, w in plan.skipped)["l @ 1856 x 1024"] == \
        "no engine on this machine for the input fitted to the zone"


def test_the_reviews_redrawn_zones_compare_like_with_like():
    """fitreview probe_cpu 4: the rehearsal copy (l @ 1920 x 1056) and the zone redrawn -- before the fix the plan
    ran l at two sizes and x at a third; now one size, both models, or x named as too slow (laptop seed)."""
    import core.fit_input as F
    from types import SimpleNamespace
    cur = Candidate(L, 1280, (1920, 1056))
    F_engine = F._engine_for
    F._engine_for = lambda m, s, models_dir=None: SimpleNamespace(path="x", kind="dynamic", reason="")
    try:
        for zone in ((965, 1771), (900, 1771), (1300, 1771)):
            fitted = {m: F.fit_input(zone[0], zone[1], rotation=0, model=m, timing=F.LAPTOP_SEED).hw for m in (L, X)}
            for dn in (120.0, None):
                plan = plan_candidates(cur, zone[0], zone[1], lambda c: True, dancer_net_px=dn, fitted=fitted)
                others = plan.candidates[1:]
                assert len({(c.imgsz, c.shape) for c in others}) <= 1, (zone, [c.label for c in plan.candidates])
                assert all(c.shape == fitted[L] for c in others)
                if fitted[X] == fitted[L]:
                    assert {c.model for c in plan.candidates} == {L, X}
                else:
                    assert any("too slow for this machine" in w for _c, w in plan.skipped)
    finally:
        F._engine_for = F_engine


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
