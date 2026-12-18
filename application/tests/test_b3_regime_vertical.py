"""B3 · regime « roof and floor entries » (audit 2026-11 §3, regime-vertical-entries.md), as TODAY's
behaviour.

Plan Cordée discipline: these tests state what the shipped chain does now; the Phase C commit that changes
it flips the expectation in the same commit. Harness: ``regime_harness.py``. The frame is the ROI (1280 x
720); a body cut by its border is detected once 30 % of its box is inside, keypoints outside at 0.05.
YOLO only (no gray frame): the audit's « motion evidence OFF » tier.
"""
import numpy as np
import pytest

pytest.importorskip("torch")  # the pipeline pulls in torch/ultralytics
from regime_harness import FPS, PH, TEMPLATE, make_proc, path, run  # noqa: E402

H = PH
FW, FH = 1280, 720
E = 60
V = 0.3 * H / FPS               # 0.3 body-heights per second


def _truncated_det(x, y, rng, vis_min=0.30):
    x0, x1, y0, y1 = x - 0.2 * H, x + 0.2 * H, y - 0.5 * H, y + 0.5 * H
    ix0, ix1, iy0, iy1 = max(x0, 0), min(x1, FW), max(y0, 0), min(y1, FH)
    if ix1 <= ix0 or iy1 <= iy0:
        return []
    if (ix1 - ix0) * (iy1 - iy0) / ((x1 - x0) * (y1 - y0)) < vis_min:
        return []
    k = TEMPLATE * H + np.array([x, y]) + rng.normal(0, 1.5, (17, 2))
    inside = (k[:, 0] >= 0) & (k[:, 0] <= FW) & (k[:, 1] >= 0) & (k[:, 1] <= FH)
    k[:, 0] = np.clip(k[:, 0], 0, FW)
    k[:, 1] = np.clip(k[:, 1], 0, FH)
    return [(k, np.where(inside, 0.85, 0.05).astype(np.float64),
             np.array([ix0, iy0, ix1 - ix0, iy1 - iy0], dtype=np.float64))]


def _entry(d, end):
    """Seconds from the first pixel to the first emitted point, its error in body heights."""
    gts, outs = run(d, end, make_proc(), detected=lambda n, i: False, w=FW, h=FH,
                    extra=lambda i, rng: _truncated_det(*d["a"](i)[:2], rng) if d["a"](i) else [])
    first = next((i for i, o in enumerate(outs) if o), None)
    if first is None:
        return None, None
    g, o = gts[first]["a"], outs[first][0]
    return (first - E) / FPS, float(np.hypot(o[1] - g[0], o[2] - g[1])) / H


def _roof(pause_visible=None):
    """Feet first from the roof border at 0.3 h/s; ``pause_visible`` stops her with that share inside."""
    if pause_visible is None:
        n = int(2.5 * H / V)
        return {"a": path([(E, 640, -0.5 * H), (E + n, 640, 2.0 * H), (E + n + 100, 640, 2.0 * H)], H)}, E + n + 100
    n = int(pause_visible * H / V)
    yp = -0.5 * H + pause_visible * H
    return {"a": path([(E, 640, -0.5 * H), (E + n, 640, yp), (E + n + 100, 640, yp)], H)}, E + n + 100


def test_roof_entry_point_comes_late_and_off_the_body():
    """Audit: a roof descent gets its point 1.7-2.4 s after appearing, about 0.25 body-heights off."""
    t, err = _entry(*_roof())
    assert 1.9 <= t <= 2.6
    assert 0.1 <= err <= 0.35


def test_side_entry_point_comes_sooner_and_on_the_body():
    """Audit: 1.1-1.25 s from the side. Today, YOLO only: ~1.45 s, on the body."""
    n = int(3.2 * H / V)
    t, err = _entry({"a": path([(E, -0.2 * H, 360), (E + n, 3 * H, 360), (E + n + 100, 3 * H, 360)], H)}, E + n + 100)
    assert 1.1 <= t <= 1.7
    assert err <= 0.1


def test_roof_pause_with_40_percent_inside_never_gets_a_point():
    """Paused with 40 % of the body inside (legs only: 6 keypoints): every detection is rejected, no point
    for the whole 5 s pause. Audit: « pause of 10 s with 40 % visible: 0 of 200 frames emitted »."""
    t, _err = _entry(*_roof(pause_visible=0.40))
    assert t is None


def test_roof_pause_with_60_percent_inside_gets_its_point():
    t, _err = _entry(*_roof(pause_visible=0.60))
    assert t is not None and t <= 2.6
