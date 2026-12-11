"""#t-086 (Thomas, 11/12): « Max dancers » = N points always sent while at least one dancer is seen."""
from types import SimpleNamespace

import numpy as np

from core.pipeline import FrameProcessor, ScaledTrack


def _t(tid, x, y):
    c = np.array([x, y], float)
    return ScaledTrack(track_id=tid, keypoints=np.zeros((17, 2)), confidence=np.ones(17),
                       bbox=np.array([x - 10, y - 30, x + 10, y + 30], float), history=[],
                       velocity=np.zeros(2), smoothed_centroid=c)


def _proc(n=2, on=True):
    p = SimpleNamespace(settings=SimpleNamespace(max_dancers=n, exact_n=on))
    p._fill_pos = FrameProcessor._fill_pos
    p.fill = lambda tr: FrameProcessor._fill_to_n(p, tr)
    return p


def test_a_missing_dancer_rides_on_the_seen_one():
    p = _proc()
    out = p.fill([_t(1, 100, 100)])
    assert sorted(t.track_id for t in out) == [1, 2]
    assert np.allclose(out[1].smoothed_centroid, [100, 100]) and p._filled_ids == (2,)


def test_the_missing_id_goes_to_the_dancer_nearest_where_it_was_last_sent():
    p = _proc(3)
    p.fill([_t(1, 0, 0), _t(2, 500, 0), _t(3, 480, 10)])
    out = p.fill([_t(1, 0, 0), _t(2, 500, 0)])
    d3 = [t for t in out if t.track_id == 3][0]
    assert np.allclose(d3.smoothed_centroid, [500, 0])


def test_nobody_seen_nothing_sent_and_n_seen_untouched_and_off_as_before():
    p = _proc()
    assert p.fill([]) == [] and p._filled_ids == ()
    two = [_t(1, 0, 0), _t(2, 50, 0)]
    assert p.fill(two) == two
    off = _proc(on=False)
    one = [_t(1, 0, 0)]
    assert off.fill(one) == one and off._filled_ids == ()


def test_the_entering_dancer_takes_her_id_back():
    p = _proc()
    p.fill([_t(1, 0, 0)])
    out = p.fill([_t(1, 0, 0), _t(2, 300, 0)])          # the slots gave the newcomer the free id
    assert [t.track_id for t in out] == [1, 2] and p._filled_ids == ()
    assert np.allclose(out[1].smoothed_centroid, [300, 0])
