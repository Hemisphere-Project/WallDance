"""core/marker_offset.py: a marker-only detection goes where YOLO puts the dancer (tape + learned offset),
so a YOLO <-> marker switch is no step in the point TD gets (rehearsal 8/12, 19:53 live session: the two
sources alternated every ~2 frames and the tracker centroid stepped 13-29 px at each switch)."""
import math

import numpy as np
import pytest

from core import marker_offset as mo
from core.marker_offset import MarkerOffsetParams, MarkerOffsets, body_centroid


def _kpts(cx, cy, conf=0.9):
    rng = np.random.default_rng(0)
    k = np.c_[cx + rng.normal(0, 8, 17), cy + rng.normal(0, 25, 17)]
    k -= k.mean(axis=0) - (cx, cy)                 # exact centroid at (cx, cy) with equal confidences
    return k, np.full(17, conf)


def test_body_centroid_is_the_tracker_centroid_and_none_without_keypoints():
    k, c = _kpts(100.0, 200.0)
    assert np.allclose(body_centroid(k, c, [80, 150, 40, 100]), (100.0, 200.0))
    assert body_centroid(k, np.zeros(17), [80, 150, 40, 100]) is None      # a marker / cold-blob detection


def test_no_move_before_min_learn_then_tape_plus_offset():
    m = MarkerOffsets(MarkerOffsetParams(min_learn=5))
    for i in range(4):
        m.step()
        assert m.learn(7, (100.0, 230.0), (100.0, 200.0), 100.0)
        assert m.apply(7, (100.0, 230.0)) == (100.0, 230.0)
    m.step()
    m.learn(7, (100.0, 230.0), (100.0, 200.0), 100.0)
    x, y = m.apply(7, (110.0, 240.0))               # the tape moved: the offset rides along
    assert math.isclose(x, 110.0, abs_tol=1e-9) and math.isclose(y, 210.0, abs_tol=1e-9)
    assert m.apply(8, (110.0, 240.0)) == (110.0, 240.0)   # another tape: untouched


def test_offset_goes_stale_without_yolo_and_reset_forgets_it():
    m = MarkerOffsets(MarkerOffsetParams(min_learn=1, max_age_frames=10))
    m.step()
    m.learn(3, (0.0, 30.0), (0.0, 0.0), 100.0)
    for _ in range(10):
        m.step()
    assert m.apply(3, (0.0, 30.0)) == (0.0, 0.0)
    m.step()
    assert m.apply(3, (0.0, 30.0)) == (0.0, 30.0)   # 11 frames without a sighting: the raw tape again
    m.learn(3, (0.0, 30.0), (0.0, 0.0), 100.0)
    m.reset()
    assert m.apply(3, (0.0, 30.0)) == (0.0, 30.0)


def test_a_far_sighting_is_not_learned():
    m = MarkerOffsets(MarkerOffsetParams(min_learn=1, max_offset_h=0.8))
    m.step()
    assert not m.learn(2, (0.0, 0.0), (0.0, 90.0), 100.0)       # 0.9 h: another dancer's box
    assert not m.learn(-1, (0.0, 0.0), (0.0, 10.0), 100.0)      # no cluster id
    assert not m.learn(2, (0.0, 0.0), None, 100.0)              # no keypoint above the threshold
    assert m.apply(2, (0.0, 0.0)) == (0.0, 0.0)


def test_the_switch_key_restores_the_raw_tape(monkeypatch):
    m = MarkerOffsets(MarkerOffsetParams(min_learn=1))
    m.step()
    m.learn(1, (0.0, 30.0), (0.0, 0.0), 100.0)
    monkeypatch.setattr(mo, "MARKER_BODY_OFFSET", False)
    assert m.apply(1, (0.0, 30.0)) == (0.0, 30.0)


def test_alternating_sources_on_a_still_dancer_make_no_step():
    """The 8/12 pattern: YOLO every other frame, tape 30 px below the keypoint centroid, pose noise
    5 px on the offset: the measurement the tracker gets steps ~30 px per switch without the offset,
    < 1/3 of that with it."""
    rng = np.random.default_rng(1)
    m = MarkerOffsets()
    body = np.array([300.0, 400.0]); tape = body + (0.0, 30.0)
    raw, fixed = [], []
    for n in range(400):
        m.step()
        noise = rng.normal(0, 5, 2)
        if n % 3 != 2:                                 # YOLO sees her two frames in three
            yolo = body + noise
            m.learn(4, tape, yolo, 100.0)
            raw.append(yolo); fixed.append(yolo)
        else:
            raw.append(tape.copy()); fixed.append(np.array(m.apply(4, tape)))
    raw, fixed = np.array(raw[50:]), np.array(fixed[50:])
    step = lambda p: np.sqrt(np.mean(np.sum(np.diff(p, axis=0) ** 2, axis=1)))
    assert step(raw) > 15.0
    assert step(fixed) < step(raw) / 3


# ---------------------------------------------------------------------------
# pipeline: a still dancer YOLO sees two frames in three, the tape 30 px below her keypoints
# ---------------------------------------------------------------------------

def _yolo_det(cx, cy):
    k, c = _kpts(cx, cy)
    return (k, c, np.array([cx - 20.0, cy - 50.0, 40.0, 100.0]))


@pytest.mark.parametrize("on", [True, False])
def test_pipeline_point_is_steady_when_yolo_and_tape_alternate(monkeypatch, on):
    from test_marker_source import RX, RY, SPACE, FW, FH, _path, _proc, _wall
    from core import marker_model as mm
    monkeypatch.setattr(mo, "MARKER_BODY_OFFSET", on)
    p = _proc(True)
    p.settings.exact_n = False                         # one dancer: #t-086's fill is tested apart
    p.configure_identity_slots(stability=0.5)          # the 8/12 night's value (the default is 1.25 since #t-081)
    pts, srcs = [], []
    for n in range(40 + 220):
        tx, ty = _path(n)                              # the tape travels 40 frames (proven), then still
        body = (tx, ty - 30.0)                         # her keypoint centroid, 30 px above the tape
        g = _wall(n)
        ms = [mm.SyntheticMarker(x=tx + dx, y=ty, diameter=9.0, level=3000.0) for dx in (-10, 0, 10)]
        mm.render_markers(g, ms, offset=(RX, RY), supersample=2)
        dets = [_yolo_det(body[0] - RX, body[1] - RY)] if n % 3 != 2 else []      # ROI-local = tracker space
        p._clock["t"] = n / 20.0
        p.replay_gpu_cached(dets, SPACE, g, FW, FH, n, {})
        out = [(t.smoothed_centroid[0], t.smoothed_centroid[1], t.feed_src) for t in p.last_emitted]
        pts.append(out[0][:2] if len(out) == 1 else (np.nan, np.nan))
        srcs.append(out[0][2] if len(out) == 1 else None)
    still = np.array(pts[120:], dtype=np.float64)
    assert np.isfinite(still).all()
    assert "marker" in srcs[120:] and "yolo" in srcs[120:], set(srcs[120:])   # both sources fed her
    d2 = np.linalg.norm(still[2:] - 2 * still[1:-1] + still[:-2], axis=1)
    rms = float(np.sqrt(np.mean(d2 ** 2)))
    print(f"\nMARKER_BODY_OFFSET={on}: still-dancer 2nd-diff rms {rms:.2f} px, median off body {math.hypot(*(np.median(still, axis=0) - (tx, ty - 30.0))):.1f} px")
    if on:
        assert rms < 1.0, rms
        assert math.hypot(*(np.median(still, axis=0) - (tx, ty - 30.0))) < 6.0
    else:
        assert rms > 2.0, rms                          # the shake the 8/12 night sent, reproduced
