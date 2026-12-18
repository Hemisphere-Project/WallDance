"""B3 · regime « contact and crossings » (audit 2026-11 §3, regime-contact-and-crossings.md), as TODAY's
behaviour.

Plan Cordée discipline: these tests state what the shipped chain does now; the Phase C commit that changes
it (C1, contact) flips the expectation in the same commit. Harness: ``regime_harness.py``. « logic » =
no gray frame (association only); « images » = synthetic gray (motion model, frame-diff bridge, cold blobs).
"""
import pytest

pytest.importorskip("torch")  # the pipeline pulls in torch/ultralytics
from regime_harness import FPS, PH, Scene, make_proc, path, run, score, union_det  # noqa: E402

H = PH
Y = 360.0
C0 = 100                                   # contact starts (after 4 s apart + 1 s approach)


def _embrace(sep_h, contact_s=5.0):
    """a and b apart, walk together to ``sep_h`` body-heights, hold ``contact_s``, part on their sides."""
    ac, bc = 640.0 - sep_h * H / 2, 640.0 + sep_h * H / 2
    c1 = C0 + int(contact_s * FPS)
    s1, end = c1 + 40, c1 + 100
    a = path([(0, 380, Y), (80, 480, Y), (C0, ac, Y), (c1, ac, Y), (s1, 440, Y), (end, 440, Y)], H)
    b = path([(0, 900, Y), (80, 800, Y), (C0, bc, Y), (c1, bc, Y), (s1, 840, Y), (end, 840, Y)], H)
    return {"a": a, "b": b}, c1, s1, end


def _contact(mode, sep_h, images):
    d, c1, s1, end = _embrace(sep_h)
    inside = lambda i: C0 <= i < c1  # noqa: E731
    if mode == "one_front":        # YOLO returns only the front dancer's box
        detected, extra = (lambda n, i: not (n == "b" and inside(i))), None
    elif mode == "union":          # YOLO returns one box over both bodies
        detected = lambda n, i: not inside(i)  # noqa: E731
        extra = lambda i, rng: [union_det(d["a"](i)[0], d["b"](i)[0], Y, H, rng)] if inside(i) else []  # noqa: E731
    else:                          # both boxes
        detected, extra = None, None
    gts, outs = run(d, end, make_proc(), scene=Scene(w=1280, h=720) if images else None,
                    detected=detected, extra=extra, w=1280, h=720)
    during = score(gts[C0:s1], outs[C0:s1])["per_dancer"]
    after = score(gts[s1:], outs[s1:])["per_dancer"]
    return during, after


def test_one_box_embrace_5s_logic_partner_loses_her_point():
    """5 s embrace 0.30 h apart, YOLO sees only the front dancer: the partner's point is gone ~3 s.
    Audit: 3.8-4.9 s (its bodies had two distinct shapes)."""
    during, after = _contact("one_front", 0.30, images=False)
    assert 2.5 <= during["b"]["longest_hole_s"] <= 3.6
    assert during["a"]["longest_hole_s"] == 0.0
    assert after["a"]["slot_ids"] == [1] and after["b"]["slot_ids"] == [2]


def test_one_box_embrace_5s_images_hole_and_id_swap():
    """The same embrace with motion evidence: the partner's hole is longer (~4.75 s) and, today, the two
    ids come out SWAPPED after the dancers part on their own sides."""
    during, after = _contact("one_front", 0.30, images=True)
    assert 4.0 <= during["b"]["longest_hole_s"] <= 5.0
    assert after["a"]["slot_ids"] == [2] and after["b"]["slot_ids"] == [1]


def test_union_box_embrace_swaps_ids():
    """One union box over both bodies (a mixed skeleton) for 5 s: the ids come out swapped."""
    _during, after = _contact("union", 0.30, images=False)
    assert after["a"]["slot_ids"] == [2] and after["b"]["slot_ids"] == [1]


@pytest.mark.parametrize("sep_h", [0.30, 0.15])
def test_two_boxes_keep_both_points(sep_h):
    """YOLO keeps both boxes: both points stay, ids kept, even 0.15 h apart (audit: >= 0.29 h)."""
    during, after = _contact("two", sep_h, images=False)
    assert during["a"]["longest_hole_s"] == 0.0 and during["b"]["longest_hole_s"] == 0.0
    assert after["a"]["slot_ids"] == [1] and after["b"]["slot_ids"] == [2]


def test_crossing_1s_single_detection_costs_almost_nothing():
    """a and b cross, a in front; for 1 s (|xa - xb| < 0.38 h) only a is detected; they go on to the
    swapped sides. Today, no plate: at most a 0.1 s hole and no lasting swap (audit: 1.4 s without a plate)."""
    E = 60
    v = 0.38 * H / FPS
    n = int((900 - 380 + 3.0 * H) / (2 * v))
    d = {"a": path([(E, 380, Y), (E + 40, 380, Y), (E + 40 + n, 380 + v * n, Y), (E + 100 + n, 380 + v * n, Y)], H),
         "b": path([(E, 900, Y), (E + 40, 900, Y), (E + 40 + n, 900 - v * n, Y), (E + 100 + n, 900 - v * n, Y)], H)}
    end = E + 100 + n
    occl = lambda i: d["a"](i) is not None and abs(d["a"](i)[0] - d["b"](i)[0]) < 0.38 * H  # noqa: E731
    gts, outs = run(d, end, make_proc(), scene=Scene(w=1280, h=720), detected=lambda n_, i: not (n_ == "b" and occl(i)))
    assert sum(occl(i) for i in range(end)) == 20                       # 1 s single detection
    oe = max(i for i in range(end) if occl(i))
    around = score(gts[oe - 30:], outs[oe - 30:])["per_dancer"]
    assert around["a"]["longest_hole_s"] <= 0.25 and around["b"]["longest_hole_s"] <= 0.25
    tail = score(gts[oe + 40:], outs[oe + 40:])["per_dancer"]
    assert tail["a"]["slot_ids"] == [1] and tail["b"]["slot_ids"] == [2]
