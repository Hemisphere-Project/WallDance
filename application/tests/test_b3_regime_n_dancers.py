"""B3 · regime « more than two dancers » (audit 2026-11 §3, regime-n-greater-than-2.md), as TODAY's behaviour.

Plan Cordée discipline: these tests state what the shipped chain does now; the Phase C commit that changes
it (C3, N declared) flips the expectation in the same commit. Harness: ``regime_harness.py``.
"""
import pytest

pytest.importorskip("torch")  # the pipeline pulls in torch/ultralytics
from regime_harness import PH, Scene, chain, make_proc, path, run, score, still, sway  # noqa: E402

H = PH


def _dancer(s, name):
    return s["per_dancer"][name]


def test_cap_two_third_dancer_never_sent():
    """Three dancers on the wall, shipped cap 2: the third is tracked but never emitted, and nothing
    says so (the over-cap count stays 0 on the tracker). Audit: « a third dancer is tracked and drawn but
    never sent, with no alert »."""
    d = {"a": sway(300, 360, H), "b": sway(640, 360, H, phase=1.0), "c": sway(980, 360, H, phase=2.0)}
    p = make_proc()
    s = score(*run(d, 200, p, w=1280, h=720))
    assert _dancer(s, "a")["coverage"] > 0.9 and _dancer(s, "b")["coverage"] > 0.9
    assert _dancer(s, "c")["coverage"] == 0.0
    assert p.tracker.last_over_cap == 0


def test_cap_four_four_dancers_apart_like_the_duo():
    """Four well-separated dancers with the cap at 4: each holds one id from the warm-up on."""
    d = {"a": sway(200, 250, H), "b": sway(500, 300, H, phase=1.0), "c": sway(800, 250, H, phase=2.0),
         "d": sway(1100, 500, H, phase=0.5)}
    s = score(*run(d, 200, make_proc(max_dancers=4), w=1280, h=720))
    for n in "abcd":
        assert _dancer(s, n)["coverage"] > 0.9
        assert len(_dancer(s, n)["slot_ids"]) == 1
        assert _dancer(s, n)["first_point_after_s"] <= 1.0


def test_static_yield_still_dancer_hands_her_id_to_a_newcomer():
    """Cap 2: a moves, b hangs still, a third body c walks in at 5 s. Today b's slot goes to c and b is
    left without a point for most of the take. Audit: « with more bodies than slots, a dancer still for
    5 s hands her id to another body »."""
    d = {"a": sway(300, 300, H), "b": still(640, 300, H),
         "c": chain(path([(100, 1270, 500), (160, 1000, 500)], H), sway(1000, 500, H, start=161))}
    s = score(*run(d, 500, make_proc(), scene=Scene(w=1280, h=720), det_kw={"b": {"jitter": 0.004}}))
    b, c = _dancer(s, "b"), _dancer(s, "c")
    assert b["slot_ids"] == [2] and c["slot_ids"] == [2]      # the same id, b's first, then c's
    assert b["coverage"] < 0.4 and b["longest_hole_s"] > 15.0
    assert c["coverage"] > 0.9
    assert _dancer(s, "a")["slot_ids"] == [1]
