"""B3 · regime « long stillness » (audit 2026-11 §3, regime-long-stillness.md), as TODAY's behaviour.

Plan Cordée discipline: these tests state what the shipped chain does now; the Phase C commit that changes
it (C2, stillness) flips the expectation in the same commit. Harness: ``regime_harness.py``.

One dancer: 3 s of empty wall, she walks in (3 s), hangs still 12 s, walks on. YOLO drops her for 3 s
(3-6 s into the stillness) and misses the first 5 frames of the walk-off. Body contrast 30 DN.
"""
import pytest

pytest.importorskip("torch")  # the pipeline pulls in torch/ultralytics
from regime_harness import PH, Scene, make_proc, path, plate_from, run, score  # noqa: E402

H = PH
Y = 360.0
E, WALK, STILL = 60, 60, 240
S0 = E + WALK


def _solo(dim, plate):
    d = {"a": path([(E, 100, Y), (S0, 640, Y), (S0 + STILL, 640, Y), (S0 + STILL + 80, 640 + 6 * 80, Y)], H)}
    sc = Scene(w=1280, h=720, contrast=30.0)
    kw = {"jitter": 0.004, **({"conf": 0.35, "n_visible": 10} if dim else {})}
    drop = lambda i: S0 + 60 <= i < S0 + 120 or S0 + STILL <= i < S0 + STILL + 5  # noqa: E731
    gts, outs = run(d, S0 + STILL + 80, make_proc(plate=plate_from(sc) if plate else None), scene=sc,
                    det_kw={"a": kw}, detected=lambda n, i: not drop(i))
    still = score(gts[S0:S0 + STILL], outs[S0:S0 + STILL])["per_dancer"]["a"]
    after_drop = score(gts[S0 + 120:S0 + STILL], outs[S0 + 120:S0 + STILL])["per_dancer"]["a"]
    return still, after_drop


def test_dim_still_dancer_dropped_3s_no_plate_never_comes_back_while_still():
    """A dim skeleton (10 keypoints at 0.35), dropped by YOLO for 3 s: her returning detections are
    rejected for lack of motion, so no point for the rest of the stillness. Audit: « her returning
    detections are rejected for lack of motion until she moves »."""
    still, after_drop = _solo(dim=True, plate=False)
    assert after_drop["coverage"] == 0.0 and after_drop["first_point_after_s"] is None
    assert still["longest_hole_s"] >= 6.0


def test_dim_still_dancer_dropped_3s_valid_plate_closes_the_hole():
    """The same with a valid empty-wall plate: no hole at all. Audit: « a valid empty-wall plate closes
    the hole »."""
    still, _after = _solo(dim=True, plate=True)
    assert still["coverage"] == 1.0 and still["longest_hole_s"] == 0.0


def test_clear_still_dancer_dropped_3s_no_plate_short_hole():
    """A clear skeleton, no plate: a hole shorter than the drop, back under a second after YOLO returns."""
    still, after_drop = _solo(dim=False, plate=False)
    assert 1.0 <= still["longest_hole_s"] <= 2.5
    assert after_drop["first_point_after_s"] is not None and after_drop["first_point_after_s"] <= 1.0
