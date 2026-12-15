"""#t-092: the ropes as a co-detector of the sent points -- core/rope_fusion.py (fuse2.py's decision, live) and its
wiring in the pipeline (OUTPUT ONLY: key off = not called, the stream untouched).  No model / GPU, no rope finder:
the rope states are built here in RopeSource's shape (core/rope_source.py, another module)."""
import math
import sys
import types
from dataclasses import dataclass

import numpy as np
import pytest

from core.rope_fusion import RopeFusion, RopeFusionParams, SentPoint


@dataclass(frozen=True)
class End:
    rope_id: int
    x: float
    y: float
    theta: float = 90.0              # the ropes hang down (image axes: 90 = +y)
    loaded: bool = True
    hidden: bool = False
    fg: float = 0.2
    z: float = 100.0


@dataclass(frozen=True)
class State:
    frame_number: object
    t: float
    ends: tuple
    status: str = "2 ropes"
    ready: bool = True


H = 100.0
A = (300.0, 500.0)                       # dancer A, the one the app sees


def _fus(**kw):
    return RopeFusion(RopeFusionParams(**kw), body_h=H, n_max=2)


def _b(f):
    """Dancer B, the one the app lost: on rope 2, swinging (alive)."""
    return (600.0 + 12.0 * math.sin(f / 4.0), 500.0 + 6.0 * math.cos(f / 4.0))


def _run(fus, frames, points_of, ends_of, step=2, lag=0, age=0.0):
    """Frames ``frames`` at 20 fps; a rope sample every ``step`` frames, reaching the fusion ``lag`` frames late,
    ``age`` s older than its arrival.  -> [(frame, points, FusionOut)]."""
    out, state = [], None
    for f in frames:
        fs = f - lag
        if fs >= 0 and fs % step == 0:
            state = State(frame_number=fs, t=f / 20.0 - age, ends=tuple(ends_of(fs)))
        pts = points_of(f)
        out.append((f, pts, fus.update(pts, state, f, f / 20.0)))
    return out


def _one_seen_and_her_copy(f):
    return [SentPoint(1, *A, h=H), SentPoint(2, *A, h=H, copy=True)]


def _ropes_ab(f):
    return [End(1, A[0], A[1] + 20.0), End(2, *_b(f), fg=0.2)]


# ---------------------------------------------------------------------------
# the decision (fuse2's bars)
# ---------------------------------------------------------------------------

def test_a_copy_goes_to_a_free_moving_loaded_rope_end_and_the_seen_dancer_stays():
    res = _run(_fus(), range(60), _one_seen_and_her_copy, _ropes_ab)
    first = next(f for f, _p, r in res if r.moved)
    assert first <= 2 * 4 + 2           # stable on 3 samples, a trail of 3: the 3rd-4th sample
    for f, pts, r in res[first:]:
        assert set(r.moved) == {1}, f    # the copy, never the seen dancer's own point
        x, y, vx, vy = r.moved[1]
        fs = f - f % 2
        assert (x, y) == _b(fs)          # on rope 2's end (the newest sample)
        assert r.ids == [1, 2]


def test_refused_when_a_sent_dancer_has_no_rope_end_within_half_a_body():
    far_rope = lambda f: [End(1, A[0], A[1] + 0.6 * H), End(2, *_b(f))]
    fus = _fus()
    res = _run(fus, range(60), _one_seen_and_her_copy, far_rope)
    assert not any(r.moved for _f, _p, r in res)
    assert fus.acts["refused_disagree"] > 10 and fus.acts["acted"] == 0


def test_refused_on_a_still_rope_end():
    still = lambda f: [End(1, A[0], A[1] + 20.0), End(2, 600.0, 500.0 + (3.0 if f % 4 else 0.0))]   # < 8 px
    fus = _fus()
    res = _run(fus, range(60), _one_seen_and_her_copy, still)
    assert not any(r.moved for _f, _p, r in res)
    assert fus.acts["refused_dead"] > 10


def test_a_far_rope_end_needs_foreground_005():
    low = lambda f: [End(1, A[0], A[1] + 20.0), End(2, *_b(f), fg=0.04)]
    ok = lambda f: [End(1, A[0], A[1] + 20.0), End(2, *_b(f), fg=0.06)]
    assert not any(r.moved for _f, _p, r in _run(_fus(), range(60), _one_seen_and_her_copy, low))
    assert any(r.moved for _f, _p, r in _run(_fus(), range(60), _one_seen_and_her_copy, ok))
    # the far bar alone (the end bar lowered): far + 0.04 refused, near (< 1 H: anti-merge) + 0.04 taken
    assert not any(r.moved for _f, _p, r in _run(_fus(fg=0.0), range(60), _one_seen_and_her_copy, low))
    near = lambda f: [End(1, A[0], A[1] + 20.0), End(2, A[0] + 60.0 + 10 * math.sin(f / 4), A[1], fg=0.04)]
    assert any(r.moved for _f, _p, r in _run(_fus(fg=0.0), range(60), _one_seen_and_her_copy, near))


def test_one_body_on_two_strands_is_no_second_dancer():
    """mur2 8 / mur5 (08/10): ONE dancer, a second rope along her body (the two strands of her rope, or a spare
    rope hanging past her): its end is loaded (her body), moving (she moves), near -- but the two ropes never stand
    a body's width apart sideways.  Its end goes up and down her body, so a copy placed there would sit on her and
    steal her name now and then.  Refused; the same end a torso's width aside (two dancers side by side) is taken."""
    along = lambda f: [End(1, A[0], A[1] + 20.0), End(2, A[0] + 8.0, A[1] - 30.0 + 25.0 * math.sin(f / 3.0))]
    fus = _fus()
    assert not any(r.moved for _f, _p, r in _run(fus, range(120), _one_seen_and_her_copy, along))
    assert fus.acts["refused_one_body"] > 20
    # the bar off: placed (fuse2's rule took it)
    assert any(r.moved for _f, _p, r in _run(_fus(sep=0.0), range(120), _one_seen_and_her_copy, along))
    # side by side: the second end a torso's width (>= 0.25 H) aside
    beside = lambda f: [End(1, A[0], A[1] + 20.0), End(2, A[0] + 32.0 + 8.0 * math.sin(f / 3.0), A[1] + 5.0)]
    assert any(r.moved for _f, _p, r in _run(_fus(), range(120), _one_seen_and_her_copy, beside))
    # the far case too: a rope in line with hers, its end a body below her (her rope's twin), is no lost dancer
    below = lambda f: [End(1, A[0], A[1] + 20.0), End(2, A[0] + 6.0, A[1] + 150.0 + 12.0 * math.sin(f / 3.0))]
    assert not any(r.moved for _f, _p, r in _run(_fus(), range(120), _one_seen_and_her_copy, below))


def test_apart_lately_counts_for_sep_n_samples():
    """Two dancers side by side, then pressed together: the ropes were a torso apart within the last ``sep_n``
    samples, so the anti-merge keeps working; ``sep_n`` samples of pressed together, and it stops."""
    def ropes(f):
        dx, dy = (40.0, 0.0) if f < 40 else (12.0, -25.0)   # frame 40: pressed together, 4-20 px aside
        return [End(1, A[0], A[1] + 20.0), End(2, A[0] + dx + 8.0 * math.sin(f / 3.0), A[1] + dy)]
    res = _run(_fus(sep_n=30), range(200), _one_seen_and_her_copy, ropes)   # a sample every 2 frames
    moved = {f for f, _p, r in res if r.moved}
    assert any(f < 40 for f in moved)
    assert any(60 <= f < 90 for f in moved)            # within 30 samples (60 frames) of the last apart one
    assert not any(f >= 110 for f in moved)            # 30 samples after: refused


def test_a_placement_holds_through_one_refused_sample():
    """The flicker (mur2 8: placed, not placed, placed every few frames): a placement survives ``hold`` refused
    samples while its id is still doubled and its rope end still there with some foreground; then it goes."""
    def ropes(f):
        fg = 0.03 if f in (30, 50, 52) else 0.2        # below the 0.05 bar at sample 30, and at 50 and 52
        return [End(1, A[0], A[1] + 20.0), End(2, *_b(f), fg=fg)]
    res = {f: r for f, _p, r in _run(_fus(), range(70), _one_seen_and_her_copy, ropes)}
    assert res[29].moved and res[30].moved and res[31].moved           # sample 30 refused: held
    assert res[50].moved and not res[52].moved                         # two refused in a row: gone at the 2nd
    res0 = {f: r for f, _p, r in _run(_fus(hold=0), range(70), _one_seen_and_her_copy, ropes)}
    assert res0[29].moved and not res0[30].moved                       # no hold: fuse2's flicker
    # an end with no foreground at all (it jumped off her) is not held
    nofg = lambda f: [End(1, A[0], A[1] + 20.0), End(2, *_b(f), fg=0.0 if f == 30 else 0.2)]
    res = {f: r for f, _p, r in _run(_fus(), range(40), _one_seen_and_her_copy, nofg)}
    assert res[29].moved and not res[30].moved
    # nor one the seen dancer now sits on (her own rope end lost a bar, the placed one came to her)
    def came(f):
        if f == 30:
            return [End(1, A[0], A[1] + 20.0, fg=0.0), End(2, A[0], A[1] - 25.0)]
        return [End(1, A[0], A[1] + 20.0), End(2, *_b(f))]
    res = {f: r for f, _p, r in _run(_fus(), range(40), _one_seen_and_her_copy, came)}
    assert res[29].moved and not res[30].moved


def test_own_points_are_never_moved():
    # two dancers seen apart, N = 3, a free alive rope: nobody is doubled, nothing moves
    fus = RopeFusion(RopeFusionParams(), body_h=H, n_max=3)
    two = lambda f: [SentPoint(1, *A, h=H), SentPoint(2, 450.0, 300.0, h=H)]
    ropes = lambda f: [End(1, A[0], A[1] + 20), End(3, 450.0, 320.0), End(2, *_b(f))]
    assert not any(r.moved for _f, _p, r in _run(fus, range(60), two, ropes))
    # the copy listed FIRST: the seen dancer's own point is kept, the copy goes
    rev = lambda f: [SentPoint(2, *A, h=H, copy=True), SentPoint(1, *A, h=H)]
    res = _run(_fus(), range(60), rev, _ropes_ab)
    assert any(r.moved for _f, _p, r in res)
    assert all(set(r.moved) <= {0} for _f, _p, r in res)
    # two tracks on one body (no copy): the second one is the doubled id, the first stays
    twice = lambda f: [SentPoint(1, *A, h=H), SentPoint(2, A[0] + 10, A[1], h=H)]
    res = _run(_fus(), range(60), twice, _ropes_ab)
    assert any(r.moved for _f, _p, r in res) and all(set(r.moved) <= {1} for _f, _p, r in res)


def test_two_ids_that_traded_ropes_are_swapped_back_for_the_rest():
    B = (600.0, 500.0)
    def pts(f):
        a, b = (1, 2) if f < 40 else (2, 1)          # frame 40: the app swaps their names
        return [SentPoint(a, *A, h=H), SentPoint(b, *B, h=H)]
    ropes = lambda f: [End(1, A[0], A[1] + 20), End(2, B[0], B[1] + 20)]
    fus = _fus()
    res = _run(fus, range(120), pts, ropes)
    for f, p, r in res:
        if f < 40:
            assert r.ids == [1, 2]
        elif f >= 41:                                  # the next sample (frame 40 itself is one)
            assert r.ids == [1, 2], f                  # A is 1 again, B is 2
    assert fus.perm == {1: 2, 2: 1} and fus.acts["id_swaps_undone"] == 1


def test_a_stale_rope_state_places_nothing_and_the_names_stay():
    assert not any(r.moved for _f, _p, r in _run(_fus(), range(60), _one_seen_and_her_copy, _ropes_ab,
                                                    age=0.3))
    # late but fresh enough (its frame 0.1-0.2 s old): placed
    assert any(r.moved for _f, _p, r in _run(_fus(), range(60), _one_seen_and_her_copy, _ropes_ab, lag=2))
    # the source stops (no new sample): placed while the newest is <= 0.25 s old, then nothing
    fus = _fus()
    res = _run(fus, range(40), _one_seen_and_her_copy, _ropes_ab)
    assert res[-1][2].moved
    last = State(frame_number=38, t=38 / 20.0, ends=tuple(_ropes_ab(38)))
    assert fus.update(_one_seen_and_her_copy(42), last, 42, 42 / 20.0).moved        # 0.2 s
    assert not fus.update(_one_seen_and_her_copy(44), last, 44, 44 / 20.0).moved    # 0.3 s
    # the age is the FRAME's (t_frame, the source's clock) when the state has it, not the sample's end
    @dataclass(frozen=True)
    class Timed(State):
        t_frame: float = 0.0
    late = Timed(frame_number=38, t=43 / 20.0, ends=tuple(_ropes_ab(38)), t_frame=38 / 20.0)
    assert not fus.update(_one_seen_and_her_copy(44), late, 44, 44 / 20.0).moved
    # not ready (learning again): nothing
    nr = State(frame_number=44, t=44 / 20.0, ends=tuple(_ropes_ab(44)), status="learning 10 %", ready=False)
    assert not fus.update(_one_seen_and_her_copy(44), nr, 44, 44 / 20.0).moved
    # the ids swapped back stay while the ropes are stale
    fus.perm = {1: 2, 2: 1}
    assert fus.update(_one_seen_and_her_copy(45), None, 45, 45 / 20.0).ids == [2, 1]


def test_a_placement_holds_between_samples_and_the_app_s_own_point_wins():
    fus = _fus()
    res = _run(fus, range(30), _one_seen_and_her_copy, _ropes_ab)
    assert res[-1][2].moved
    st = State(frame_number=28, t=28 / 20.0, ends=tuple(_ropes_ab(28)))
    # frame 29 (no new sample): still on rope 2's end
    assert fus.update(_one_seen_and_her_copy(29), st, 29, 29 / 20.0).moved == {1: (*_b(28), *fus._end_v[2])}
    # frame 30: the app sees B herself (id 2 is no copy any more, far from A): her own point, untouched
    seen = [SentPoint(1, *A, h=H), SentPoint(2, 640.0, 480.0, h=H)]
    assert fus.update(seen, st, 30, 30 / 20.0).moved == {}


def test_forgetting_a_gap_and_an_empty_wall():
    fus = _fus()
    B = (600.0, 500.0)
    pts = lambda f: [SentPoint(2 if f >= 40 else 1, *A, h=H), SentPoint(1 if f >= 40 else 2, *B, h=H)]
    ropes = lambda f: [End(1, A[0], A[1] + 20), End(2, B[0], B[1] + 20)]
    _run(fus, range(80), pts, ropes)
    assert fus.perm == {1: 2, 2: 1}
    # nobody on the wall for 5 s: kept (the slots give the ids back by where they were lost)
    for f in range(80, 180):
        fus.update([], None, f, f / 20.0)
    assert fus.perm == {1: 2, 2: 1}
    # 10 s: dropped (nothing on screen, nothing jumps)
    for f in range(180, 290):
        fus.update([], None, f, f / 20.0)
    assert fus.perm == {} and fus.rope_of == {}
    # a jump in the frame numbers (STANDBY, a seek): afresh
    fus.perm = {1: 2, 2: 1}
    fus.update(pts(300), None, 300, 300 / 20.0)
    fus.update(pts(400), None, 400, 400 / 20.0)
    assert fus.perm == {}


def test_running_body_height_waits_for_samples():
    fus = RopeFusion(n_max=2)
    assert fus.body_height() is None
    for f in range(10):
        fus.update([SentPoint(1, *A, h=100.0), SentPoint(2, *A, h=120.0, copy=True)], None, f, f / 20.0)
    assert fus.body_height() == pytest.approx(110.0)


# ---------------------------------------------------------------------------
# the pipeline (OUTPUT ONLY)
# ---------------------------------------------------------------------------

def _proc(rope=False, exact_n=True):
    pytest.importorskip("torch")
    from core.pipeline import FrameProcessor, ProcessingSettings
    s = ProcessingSettings(confidence=0.3, imgsz=640, use_fp16=False, enhance_enabled=False,
                           enhance_lite=False, enhance_force=False, person_height_px=100,
                           use_gpu_path=False)
    s.marker_source = True
    s.rope_source = rope
    s.max_dancers = 2
    s.exact_n = exact_n
    p = FrameProcessor(model=None, settings=s)
    clock = {"t": 0.0}
    p.set_output_clock(lambda: clock["t"])
    p._clock = clock
    return p


class FakeSource:
    instances = []

    def __init__(self, hz=10.0, **params):
        self.calls = []
        self.state = None
        self._error = None
        self.closed = False
        FakeSource.instances.append(self)

    def set_plate(self, plate, ds, frame_size):
        self.calls.append(("plate", plate, ds, frame_size))

    def submit(self, frame, frame_number):
        self.calls.append(("submit", frame.shape, frame_number))

    def latest(self):
        return self.state

    def reset(self):
        self.calls.append(("reset",))

    def close(self):
        self.closed = True

    @property
    def error(self):
        return self._error


@pytest.fixture
def fake_rope_module(monkeypatch):
    FakeSource.instances = []
    mod = types.ModuleType("core.rope_source")
    mod.RopeSource = FakeSource
    monkeypatch.setitem(sys.modules, "core.rope_source", mod)
    return mod


def _track(tid, x, y, h=100.0):
    from core.pipeline import ScaledTrack
    kp = np.tile([x, y], (17, 1)) + np.linspace(-30, 30, 34).reshape(17, 2)
    return ScaledTrack(track_id=tid, keypoints=kp, confidence=np.full(17, 0.9),
                       bbox=np.array([x - 30.0, y - h / 2, 60.0, h]), history=[np.array([x, y])],
                       velocity=np.array([1.0, -1.0]), smoothed_centroid=np.array([x + 1.0, y - 2.0]),
                       centroid_raw=np.array([x + 2.0, y + 2.0]))


def test_key_off_the_ropes_are_never_called(monkeypatch):
    import test_marker_source as tms
    p = _proc(rope=False)
    monkeypatch.setattr(type(p), "_rope_fuse", lambda *a, **k: pytest.fail("fusion called with the key off"))
    monkeypatch.setattr(type(p), "_rope_feed", lambda *a, **k: pytest.fail("feed called with the key off"))
    for n in range(40):
        tms._frame(p, n, tape_at=tms._path(n))
        p._rope_frame(np.zeros((8, 8, 3), np.uint8), n, {})
    assert p._rope_source is None and p._rope_fusion is None and len(p.last_emitted) == 2   # one dancer + her copy


def test_key_on_without_rope_state_sends_the_same_stream():
    import test_marker_source as tms
    a, b = _proc(rope=False), _proc(rope=True)
    b._rope_source, b._rope_was_on = FakeSource(), True             # a source with nothing yet
    for n in range(60):
        tms._frame(a, n, tape_at=tms._path(n))
        tms._frame(b, n, tape_at=tms._path(n))
        assert len(a.last_emitted) == len(b.last_emitted)
        for ta, tb in zip(a.last_emitted, b.last_emitted):
            assert ta is not tb
            assert ta.track_id == tb.track_id
            for k in ("bbox", "keypoints", "smoothed_centroid", "velocity"):
                assert np.array_equal(getattr(ta, k), getattr(tb, k)), (n, k)
    assert b.rope_placed == 0 and b._rope_perm == {}


def test_the_copy_is_moved_rigidly_onto_the_rope_end_and_nothing_else_is_written():
    from core.pipeline import FrameProcessor
    p = _proc(rope=True)
    src = p._rope_source = FakeSource()
    p._rope_was_on = True
    p._filled_ids = (2,)
    seen = _track(1, 300.0, 500.0)
    copy = __import__("dataclasses").replace(seen, track_id=2)       # _fill_to_n's copy: shared arrays
    before = {k: np.array(getattr(seen, k), copy=True) for k in ("bbox", "keypoints", "smoothed_centroid",
                                                                  "centroid_raw")}
    out = None
    for f in range(30):
        p._clock["t"] = f / 20.0                                      # the output clock = the source's
        if f % 2 == 0:
            src.state = State(frame_number=f, t=f / 20.0, ends=(End(1, 300.0, 520.0), End(2, *_b(f))))
        p._filled_ids = (2,)
        timing = {}
        out = p._rope_fuse([seen, copy], f, timing, True)
        assert timing["ropes"] >= 0.0
    assert p.rope_placed == 1 and out[0] is seen
    moved = out[1]
    ex, ey = _b(28)
    assert FrameProcessor.sent_xy(moved) == pytest.approx((ex, ey))
    d = np.array([ex, ey]) - np.array(FrameProcessor.sent_xy(copy))
    assert np.allclose(moved.bbox[:2], copy.bbox[:2] + d) and np.allclose(moved.bbox[2:], copy.bbox[2:])
    assert np.allclose(moved.keypoints, copy.keypoints + d)
    assert np.allclose(moved.centroid_raw, copy.centroid_raw + d)
    assert np.allclose(moved.velocity, p._rope_fusion._end_v[2]) and moved.track_id == 2
    for k, v in before.items():                                       # the seen dancer (and the copy) untouched
        assert np.array_equal(getattr(seen, k), v), k
    assert "point on a rope" in p.rope_status


def test_slots_off_or_failed_the_stream_is_untouched():
    p = _proc(rope=True)
    p._rope_source, p._rope_was_on = FakeSource(), True
    tracks = [_track(1, 300.0, 500.0), _track(2, 300.0, 500.0)]
    assert p._rope_fuse(tracks, 1, {}, False) is tracks
    p._rope_failed = True
    assert p._rope_fuse(tracks, 2, {}, True) is tracks


def test_the_osc_states_follow_the_ids_swapped_back():
    p = _proc(rope=True)

    class Osc:
        def send_frame(self, *a):
            pass

        def send_states(self, states):
            self.states = states
    p.osc = Osc()
    p.settings.osc_enabled = True
    p.settings.osc_send_state = True
    p._slots = object()
    p.slot_states = lambda: [(1, "live", 1.0), (2, "coasting", 0.5)]
    p._rope_perm = {1: 2, 2: 1}
    p._emit([], 600, 800, 1, True, False, True)
    assert p.osc.states == [(1, "coasting", 0.5), (2, "live", 1.0)]
    p.settings.rope_source = False                                   # key off: as before
    p._emit([], 600, 800, 1, True, False, True)
    assert p.osc.states == [(1, "live", 1.0), (2, "coasting", 0.5)]


def test_the_source_lifecycle(fake_rope_module):
    from core.foreground import CleanPlate
    p = _proc(rope=True)
    frame = np.zeros((80, 60, 3), np.uint8)
    plate = CleanPlate(plate=np.zeros((20, 15), np.float32), sigma=1.0, frame_size=(60, 80), ds=4)
    p.set_marker_plate(plate)
    timing = {}
    p._rope_frame(frame, 1, timing)
    src = FakeSource.instances[-1]
    assert src.calls[0] == ("plate", plate.plate, 4, (60, 80)) and src.calls[1] == ("submit", (80, 60, 3), 1)
    assert "ropes" in timing
    p._rope_frame(frame, 2, {})
    assert [c[0] for c in src.calls] == ["plate", "submit", "submit"]              # the same plate: not again
    plate2 = CleanPlate(plate=np.ones((20, 15), np.float32), sigma=1.0, frame_size=(60, 80), ds=4)
    p.set_marker_plate(plate2)                                                      # Calibrate's new plate
    p._rope_frame(frame, 3, {})
    assert src.calls[-2][0] == "plate" and src.calls[-2][1] is plate2.plate
    # untick: nothing submitted; tick again: reset() first, the same source
    p.settings.rope_source = False
    n = len(src.calls)
    p._rope_frame(frame, 4, {})
    assert len(src.calls) == n
    p.settings.rope_source = True
    p._rope_frame(frame, 5, {})
    assert src.calls[n][0] == "reset" and src.calls[-1] == ("submit", (80, 60, 3), 5)
    assert FakeSource.instances == [src]
    # the source reports an error: off until re-ticked, closed, said
    src._error = "boom"
    p._rope_frame(frame, 6, {})
    assert p.rope_failed and "boom" in p.rope_error and p._rope_source is None
    assert p.rope_status.startswith("failed:")
    import time
    for _ in range(50):
        if src.closed:
            break
        time.sleep(0.01)
    assert src.closed
    p._rope_frame(frame, 7, {})                                                     # still ticked: stays off
    assert len(FakeSource.instances) == 1
    p.reset_rope_stats()                                                            # the tick box (app)
    p._rope_frame(frame, 8, {})
    assert len(FakeSource.instances) == 2 and not p.rope_failed
    p.close_rope_source()
    assert FakeSource.instances[-1].closed and p._rope_source is None


def test_status_words():
    p = _proc(rope=False)
    assert p.rope_status == "off"
    p.settings.rope_source = True
    assert p.rope_status == "starting"
    p._rope_source = FakeSource()
    p._rope_source.state = State(frame_number=1, t=0.0, ends=(), status="learning 40 %", ready=False)
    assert p.rope_status == "learning 40 %"
    p.settings.identity_slots_enabled = False
    assert p.rope_status == "learning 40 % - idle: needs Stable IDs"


def test_project_key_is_a_bool_on_by_default():
    from core import config, config_schema
    assert config.ROPE_SOURCE is True    # Thomas 14/12
    out, _warn = config_schema.validate_flat({"rope_source": "on"})
    assert out["rope_source"] is True
    out, _warn = config_schema.validate_flat({"rope_source": "maybe"})
    assert "rope_source" not in out


def test_the_tick_box_command_is_wired():
    from runtime import api
    from services.remote_api import POLICY
    assert api.SetRopeSource(True).enabled is True
    assert POLICY["SetRopeSource"] == "control"
