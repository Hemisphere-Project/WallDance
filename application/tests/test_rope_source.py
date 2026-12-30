"""core/rope_source.py (walldance#t-092): the rope finder on synthetic walls -- a dark line swinging from a
fixed anchor down to a dancer -- and the thread around it (start / stop, never blocking the frame thread,
the failure path).  No recording, no GPU; ~20 s."""
from __future__ import annotations

import math
import threading
import time

import cv2
import numpy as np
import pytest

from core.input_transform import InputTransform
from core.rope_source import (RopeEnd, RopeFinder, RopeParams, RopeSource, RopeState, _gray_of,
                              line_response)

W, H = 480, 640          # portrait, like the 08/10 takes after their transform
WALL = 140.0
ANCHOR = (240.0, -30.0)  # just above the frame: the roof edge


def wall(seed: int = 0) -> np.ndarray:
    """The empty wall: a gradient, soft texture and two static dark lines (a facade: they never move)."""
    rng = np.random.default_rng(seed)
    g = np.full((H, W), WALL, np.float32) + np.linspace(-15, 15, W, dtype=np.float32)[None, :]
    g += cv2.GaussianBlur(rng.normal(0, 6, (H, W)).astype(np.float32), (0, 0), 3)
    cv2.line(g, (40, 100), (440, 130), WALL - 30, 2)
    cv2.line(g, (60, 600), (420, 560), WALL - 30, 2)
    return g


BASE = wall()
NOISE = [np.random.default_rng(k).normal(0, 2.0, (H, W)).astype(np.float32) for k in range(7)]


def rope_end(rope, t):
    ax, ay, amp, period, phase, length = rope
    th = math.radians(90.0 + amp * math.sin(2 * math.pi * t / period + phase))
    return ax + length * math.cos(th), ay + length * math.sin(th), math.degrees(th)


def frame(t: float, ropes=((ANCHOR[0], ANCHOR[1], 12.0, 4.0, 0.0, 450.0),), dancers=(True,), k: int = 0,
          base: np.ndarray = BASE) -> np.ndarray:
    """A uint8 frame at time t: each rope a 2 px line 15 % darker than the wall, its dancer (a dark body
    hanging 10-80 px past the rope's end) when asked."""
    g = base.copy()
    mask = np.zeros((H, W), np.float32)
    for rope, dancer in zip(ropes, dancers):
        ex, ey, th = rope_end(rope, t)
        cv2.line(mask, (int(rope[0] * 16), int(rope[1] * 16)), (int(ex * 16), int(ey * 16)), 1.0, 2, cv2.LINE_AA, 4)
        if dancer:
            c = (ex + 45 * math.cos(math.radians(th)), ey + 45 * math.sin(math.radians(th)))
            cv2.ellipse(g, (int(c[0]), int(c[1])), (35, 14), th, 0, 360, WALL * 0.55, -1)
    g *= 1.0 - 0.15 * np.clip(mask, 0, 1)
    g += NOISE[k % len(NOISE)]
    return np.clip(g, 0, 255).astype(np.uint8)


def plate_of(base: np.ndarray, ds: int = 4) -> np.ndarray:
    return cv2.resize(base, (W // ds, H // ds), interpolation=cv2.INTER_AREA).astype(np.float32)


def run(finder: RopeFinder, n: int, t0: float = 0.0, hz: float = 10.0, **kw):
    out = []
    for i in range(n):
        t = t0 + i / hz
        out.append(finder.step(frame(t, k=i, **kw), int(round(t * 30)), t))
    finder.t_next = t0 + n / hz
    return out


def more(finder: RopeFinder, n: int = 1, **kw):
    """Go on from where the finder's clock stopped (the shared learned finder)."""
    return run(finder, n, finder.t_next, **kw)


@pytest.fixture(scope="module")
def learned():
    """A finder that has learned the one anchor (inline searches, released on the sample clock)."""
    f = RopeFinder(RopeParams(search_thread=False))
    f.set_plate(plate_of(BASE), 4, (W, H))
    res = run(f, 170)
    return f, res


# ------------------------------------------------------------------------------------------------ finder
def test_learns_the_anchor_then_follows_the_end(learned):
    f, res = learned
    ready_at = next(i for i, (_, _, ready) in enumerate(res) if ready)
    assert ready_at < 150, "learned within 15 s of swing"
    assert all(not r[0] for r in res[:ready_at]), "nothing published while learning"
    assert res[0][1].startswith("learning")
    assert len(f.anchors) == 1
    a = f.anchors[0]
    across = abs((a["x"] - ANCHOR[0]))          # the rope hangs along y: across = x
    assert across <= 2.0 and abs(a["y"] - ANCHOR[1]) <= 25.0, (a["x"], a["y"])
    ends, status, ready = res[-1]
    assert ready and status == "1 rope"
    (e,) = ends
    assert isinstance(e, RopeEnd) and e.loaded and not e.hidden and e.z > 40
    t = 169 / 10.0
    ex, ey, th = rope_end((ANCHOR[0], ANCHOR[1], 12.0, 4.0, 0.0, 450.0), t)
    assert math.hypot(e.x - ex, e.y - ey) < 12.0
    assert abs(e.theta - th) < 1.0


def test_rope_id_stays_while_it_swings(learned):
    f, res = learned
    ids = {e.rope_id for ends, _, ready in res if ready for e in ends}
    assert len(ids) == 1


def test_static_facade_lines_give_no_anchor():
    f = RopeFinder(RopeParams(search_thread=False))
    for i in range(110):
        g = np.clip(BASE + NOISE[i % 7], 0, 255).astype(np.uint8)
        ends, status, ready = f.step(g, i, i / 10.0)
    assert not ready and not f.anchors and status.startswith("learning")
    assert f.searches >= 1


def test_spare_rope_and_no_plate():
    """Plate only (``wall="plate"``): loaded needs a dancer at the end AND the plate; without a plate every
    end is reported, never loaded."""
    f = RopeFinder(RopeParams(search_thread=False, wall="plate"))
    res = run(f, 140, dancers=(False,))
    ends, status, ready = res[-1]
    assert ready and status == "no empty-wall picture"
    assert ends and not any(e.loaded for e in ends)
    f.set_plate(plate_of(BASE), 4, (W, H))
    res = run(f, 30, t0=14.0, dancers=(False,))
    ends, status, ready = res[-1]
    assert ends and not any(e.loaded for e in ends) and status == "1 rope (1 spare)"
    assert all(e.fg < 0.05 for e in ends)
    res = run(f, 15, t0=17.0, dancers=(True,))
    assert res[-1][0][0].loaded and res[-1][0][0].fg > 0.2


def test_plate_of_another_size_or_exposure_is_refused(learned):
    """Plate only (``wall="plate"``): a plate of another size or exposure is refused, nothing is loaded."""
    f, _ = learned
    f.p.wall = "plate"
    try:
        _plate_refused(f)
    finally:
        f.p.wall = "auto"
        f.set_plate(plate_of(BASE), 4, (W, H))
        more(f, 3)


def _plate_refused(f):
    f.set_plate(plate_of(BASE)[:-8], 4, (W, H - 32))
    ends, status, ready = more(f)[-1]
    assert status == "empty-wall picture of another size" and ends and not any(e.loaded for e in ends)
    bright = np.minimum(plate_of(BASE) * 1.75, 245.0)   # a longer exposure: the frames at gain ~0.57 ...
    bright[:40, :40] = 255.0                            # ... and a lit area the plate saw clipped
    f.set_plate(bright, 4, (W, H))
    ends, status, ready = more(f, 3)[-1]
    assert status == "empty-wall picture at another exposure" and ends and not any(e.loaded for e in ends)
    f.set_plate(plate_of(BASE), 4, (W, H))
    ends, status, _ = more(f)[-1]
    assert status == "1 rope" and ends[0].loaded


def test_reset_keeps_the_anchors_and_never_reuses_ids(learned):
    f, res = learned
    old = max(e.rope_id for ends, _, _ in res for e in ends)
    f.reset()
    ends, status, ready = more(f)[-1]
    assert ready and ends and ends[0].rope_id > old


def test_two_ropes_two_ids_in_their_order():
    ropes = ((150.0, -30.0, 8.0, 5.0, 0.0, 420.0), (330.0, -30.0, 8.0, 3.5, 2.0, 380.0))
    f = RopeFinder(RopeParams(search_thread=False))
    f.set_plate(plate_of(BASE), 4, (W, H))
    res = run(f, 220, ropes=ropes, dancers=(True, True))
    assert len(f.anchors) == 2
    tail = [r for r in res[-40:]]
    assert all(r[2] and len([e for e in r[0] if e.loaded]) == 2 for r in tail)
    left = {min(r[0], key=lambda e: e.x).rope_id for r in tail}
    right = {max(r[0], key=lambda e: e.x).rope_id for r in tail}
    assert len(left) == 1 and len(right) == 1 and left != right


@pytest.mark.parametrize("rotation,mirror", [(90, False), (270, True)])
def test_turned_frames(rotation, mirror):
    """Nothing assumes where the roof is: the same scene turned (the anchor on a side) is learned and followed
    in the turned frame's px."""
    xf = InputTransform(mirror, rotation)
    f = RopeFinder(RopeParams(search_thread=False))
    f.set_plate(xf.apply(plate_of(BASE)), 4, xf.output_size(W, H))
    rope = (ANCHOR[0], ANCHOR[1], 12.0, 4.0, 0.0, 450.0)
    res = []
    for i in range(170):
        t = i / 10.0
        res.append(f.step(xf.apply(frame(t, k=i)), i, t))
    ends, status, ready = res[-1]
    assert ready and status == "1 rope"
    ax, ay = (v - 0.5 for v in xf.map_point(ANCHOR[0] + 0.5, ANCHOR[1] + 0.5, W, H))
    a = f.anchors[0]
    assert math.hypot(a["x"] - ax, a["y"] - ay) <= 25.0
    ex, ey, _ = rope_end(rope, 16.9)
    tx, ty = (v - 0.5 for v in xf.map_point(ex + 0.5, ey + 0.5, W, H))
    assert math.hypot(ends[0].x - tx, ends[0].y - ty) < 12.0


def test_a_new_frame_size_learns_again(learned):
    f = RopeFinder(RopeParams(search_thread=False))
    run(f, 130)
    assert f.anchors
    f.step(np.zeros((H // 2, W // 2), np.uint8), 0, 100.0)
    assert not f.anchors and f.size == (W // 2, H // 2)


def test_line_response_sees_a_thin_dark_line():
    g = np.full((60, 60), 150, np.uint8)
    g[:, 30:32] = 128
    r = line_response(g)
    assert r[:, 29:33].min() > 100 and r[:, :20].max() == 0


# ------------------------------------------------------------------------------------------------ thread
class Clock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


def test_gray_bgr_and_one_channel_frames_give_the_same_gray():
    g = frame(1.0)
    bgr = cv2.cvtColor(g, cv2.COLOR_GRAY2BGR)
    for x in (g, bgr, g[:, :, None], cv2.cvtColor(g, cv2.COLOR_GRAY2BGRA)):
        out = _gray_of(x)
        assert out.shape == g.shape and np.array_equal(out, g)
        assert not np.shares_memory(out, x), "the frame thread may draw on its frame: a copy is kept"


def test_source_learns_on_its_thread_from_bgr_frames():
    clock = Clock()
    src = RopeSource(10.0, clock=clock, search_thread=False)
    try:
        src.set_plate(plate_of(BASE), 4, (W, H))
        taken = 0
        for i in range(170 * 3):                      # 30 fps offered, 10 Hz taken
            clock.t = i / 30.0
            if not src.wants_frame():
                continue
            assert src.submit(cv2.cvtColor(frame(clock.t, k=i), cv2.COLOR_GRAY2BGR), i)
            taken += 1
            assert src.wait_idle(10.0)
        st = src.latest()
        assert isinstance(st, RopeState) and st.ready and st.status == "1 rope" and st.wall == "plate"
        assert st.frame_number == (taken - 1) * 3 and st.sample == taken
        assert len(st.ends) == 1 and st.ends[0].loaded and len(st.anchors) == 1
        assert st.cost_ms > 0 and src.error is None
    finally:
        src.close()
    assert not src._thread.is_alive()


def test_the_worker_ends_when_idle_and_the_next_frame_starts_it_again():
    """No thread before the first frame; none left after idle_exit_s with no frame (a dropped pipeline, a
    test, STANDBY); the next frame starts one, and what was learned is kept."""
    clock = Clock()
    src = RopeSource(10.0, clock=clock, search_thread=False, idle_exit_s=0.2)
    try:
        assert src._thread is None and not any(t.name == "RopeSource" and t.is_alive() and t is src._thread
                                                for t in threading.enumerate())
        g = frame(0.0)
        assert src.submit(g, 0) and src.wait_idle(5.0)
        first = src._thread
        assert first is not None
        first.join(2.0)
        assert not first.is_alive(), "idle: the worker ended by itself"
        n = src.latest().sample
        clock.t = 1.0
        assert src.submit(g, 30) and src.wait_idle(5.0)
        assert src._thread is not first and src.latest().sample == n + 1
    finally:
        src.close()
    assert not src._thread.is_alive()


def test_hz_limit_takes_one_frame_in_three_at_30_fps():
    clock = Clock()
    src = RopeSource(10.0, clock=clock, search_thread=False)
    try:
        g = frame(0.0)
        took = []
        for i in range(30):
            clock.t = i / 30.0
            if src.submit(g, i):
                took.append(i)
                src.wait_idle(5.0)
        assert took == list(range(0, 30, 3))
    finally:
        src.close()


def test_submit_never_waits_for_a_busy_worker():
    clock = Clock()
    src = RopeSource(10.0, clock=clock)
    gate = threading.Event()
    real_step = src.finder.step

    def slow_step(*a, **k):
        gate.wait(5.0)
        return real_step(*a, **k)

    src.finder.step = slow_step
    try:
        g = frame(0.0)
        assert src.submit(g, 0)
        times = []
        for i in range(1, 40):
            clock.t = i / 30.0
            t = time.perf_counter()
            assert not src.submit(g, i), "the worker is busy: the frame goes by"
            times.append(time.perf_counter() - t)
            assert src.latest() is None
        assert max(times) < 0.005
        gate.set()
        assert src.wait_idle(5.0)
        assert src.latest().frame_number == 0
    finally:
        gate.set()
        src.close()


def test_a_worker_failure_is_reported_never_raised():
    src = RopeSource(10.0, clock=Clock())

    def boom(*a, **k):
        raise RuntimeError("boom")

    src.finder.step = boom
    try:
        assert src.submit(frame(0.0), 7)
        src._thread.join(5.0)
        assert not src._thread.is_alive()
        assert src.error == "RuntimeError: boom"
        st = src.latest()
        assert st.status == "failed: RuntimeError: boom" and st.ends == () and not st.ready
        assert st.frame_number is None
        assert not src.submit(frame(0.0), 8) and not src.wants_frame(100.0)
    finally:
        src.close()


def test_a_bad_frame_fails_the_source_not_the_caller():
    src = RopeSource(10.0, clock=Clock())
    try:
        assert not src.submit(None, 0)
        assert not src.submit(np.zeros((4, 4, 4, 4), np.uint8), 1)
        assert src.error.startswith("ValueError") and src.latest().status.startswith("failed: ValueError")
    finally:
        src.close()


def test_reset_and_close_from_the_frame_thread():
    clock = Clock()
    src = RopeSource(10.0, clock=clock, search_thread=False)
    src.submit(frame(0.0), 0)
    src.wait_idle(5.0)
    st = src.latest()
    assert st.status.startswith("learning") and not st.ready and st.ends == ()
    src.reset()
    assert src.latest().ends == ()
    clock.t = 1.0
    src.forget_anchors()
    assert src.submit(frame(1.0), 30)
    src.wait_idle(5.0)
    src.close()
    src.close()                                   # twice is fine
    assert not src._thread.is_alive()
    assert not src.submit(frame(2.0), 60)


def test_tracks_one_rope_two_tracks_no_turns():
    """Two tracks left on one swinging rope (a ghost): the one seen keeps it and the ghost, hidden on it,
    retires after ``coast`` samples; with no penalty (v1.1) they take the rope in turns at each swing end."""
    from core.rope_source import Tracks

    def run(penalty):
        ids_iter = iter(range(1000))
        tr = Tracks(12.0, 12, 2.0, 30, penalty)
        tr.assign([0.0, 1.0], lambda: next(ids_iter))
        owners = []
        for k in range(80):
            ids, _ = tr.assign([0.5 + 1.5 * math.sin(k / 3.0)], lambda: next(ids_iter))
            owners.append(ids[0])
        return owners, tr

    owners, tr = run(6.0)
    assert len(set(owners)) == 1
    assert len(tr.tr) == 1                      # the ghost retired
    owners0, _ = run(0.0)
    assert sum(a != b for a, b in zip(owners0, owners0[1:])) >= 2


# ------------------------------------------------------------------------------------------------ the wall
def test_without_a_plate_the_wall_comes_from_the_stream():
    """No Calibrate picture: the wall is learned from the stream (the dancer moves, the wall stays); loaded
    ends, then a spare rope once the dancer has left."""
    rope = ((ANCHOR[0], ANCHOR[1], 12.0, 3.3, 0.0, 450.0),)  # a swing that does not alias with 1 s frames
    f = RopeFinder(RopeParams(search_thread=False))
    res = run(f, 200, ropes=rope)
    ends, status, ready = res[-1]
    assert ready and f.wall_src == "stream" and status == "1 rope (wall from the stream)"
    assert ends[0].loaded and ends[0].fg > 0.2
    early = [st for _, st, rd in res if rd and f.stream.version and "learning the wall" in st]
    assert all(st.startswith("no empty-wall picture, learning the wall") for st in early)
    res = run(f, 40, t0=20.0, ropes=rope, dancers=(False,))
    ends, status, _ = res[-1]
    assert not ends[0].loaded and ends[0].fg < 0.05 and status == "1 rope (1 spare, wall from the stream)"


def test_an_unusable_plate_falls_back_to_the_stream_wall(learned):
    """auto: a plate of another exposure or size gives way to the stream's wall (loaded ends, the status says
    so); the right plate is taken again at once."""
    f, _ = learned
    bright = np.minimum(plate_of(BASE) * 1.75, 245.0)
    bright[:40, :40] = 255.0
    try:
        for plate, size in ((bright, (W, H)), (plate_of(BASE)[:-8], (W, H - 32))):
            f.set_plate(plate, 4, size)
            ends, status, ready = more(f, 3)[-1]
            assert ready and f.wall_src == "stream" and status == "1 rope (wall from the stream)"
            assert ends[0].loaded
    finally:
        f.set_plate(plate_of(BASE), 4, (W, H))
    ends, status, _ = more(f)[-1]
    assert f.wall_src == "plate" and status == "1 rope" and ends[0].loaded


def test_stream_wall_is_the_median_and_keeps_what_stays_off_it():
    """StreamWall alone: a moving blob never reaches the wall; one that keeps still is absorbed unless its
    place is kept (the end of a loaded rope); the median is computed a band of rows per sample."""
    from core.rope_source import StreamWall
    h, w = 120, 160
    rng = np.random.default_rng(1)

    def img(x, y, noise=True):
        g = np.full((h, w), 100.0) + (rng.normal(0, 2, (h, w)) if noise else 0)
        cv2.rectangle(g, (x, y), (x + 12, y + 12), 30.0, -1)
        return np.clip(g, 0, 255).astype(np.uint8)

    for keep in (False, True):
        sw = StreamWall(RopeParams())
        t, ticks = 0.0, 0
        for k in range(15):                                  # the fast frames: the blob moves
            sw.add(img(10 + 9 * k, 20 + 6 * k), t)
            t += 1.0
        while not sw.tick(t):
            ticks += 1
        assert ticks + 1 == math.ceil(h / (sw.p.wall_band * sw.p.wall_frames // 15))   # 15 frames: wider bands
        assert np.abs(sw.wall - 100.0).max() < 4.0
        x, y = 60, 60                                        # then it keeps still, 4 minutes
        for k in range(60):
            t += 4.0
            sw.add(img(x, y), t, [((x + 6 + 0.5) * 4 - 0.5, (y + 6 + 0.5) * 4 - 0.5)] if keep else [])
            for _ in range(10):
                sw.tick(t)
        inside = float(sw.wall[y + 3:y + 10, x + 3:x + 10].mean())
        assert (inside > 90.0) if keep else (inside < 40.0)
        assert sw.n == sw.p.wall_frames and sw.buf.nbytes == sw.p.wall_frames * h * w


# ------------------------------------------------------------------------------------------------ the cost
def test_serial_opencv_calls_give_the_pool_calls_results():
    """Off OpenCV's thread pool (``cv_pool`` False): area resizes and remaps in pieces are the whole calls'
    results; the blur by sepFilter2D moves a few pixels by one grey level, the rope stays where it was."""
    from core.rope_source import _area, _remap, CvPolar
    g = frame(2.0)
    big = cv2.resize(g, (W * 3, H * 3), interpolation=cv2.INTER_LINEAR)
    for ds in (2, 4):
        whole = cv2.resize(big, (big.shape[1] // ds, big.shape[0] // ds), interpolation=cv2.INTER_AREA)
        assert np.array_equal(_area(big, ds), whole)
    pol = CvPolar(ANCHOR[0] * 3, ANCHOR[1] * 3, W * 3, H * 3, 75.0, 0.1, 2)
    assert pol.map.shape[0] * pol.map.shape[1] > 4 * 65536
    whole = cv2.remap(big, pol.map, None, cv2.INTER_NEAREST, borderMode=cv2.BORDER_CONSTANT, borderValue=0)
    assert np.array_equal(_remap(big, pol.map, False), whole)
    r0, r1 = line_response(g, pool=True), line_response(g)
    d = np.abs(r0.astype(int) - r1)
    assert d.max() <= 16 and (d > 0).mean() < 0.03
    pol = CvPolar(ANCHOR[0], ANCHOR[1], W, H, 75.0, 0.1, 2)
    z0, e0, _ = pol.score(r0, 61, 120.0, None, 40.0)
    z1, e1, _ = pol.score(r1, 61, 120.0, None, 40.0)
    assert np.argmax(z0) == np.argmax(z1) and abs(e0[np.argmax(z0)] - e1[np.argmax(z1)]) <= 2


def test_window_pieces_up_to_the_reach_read_what_the_whole_frame_gives():
    """Between discovery samples a window's response is made in pieces along its rays, up to reach_px past the
    rope's last end: the rays read there what the whole frame's response gives; a rope longer than that
    reaches the limit (``last_trunc``) and is read whole."""
    from core.rope_source import CvPolar, respond_boxes
    t = 3.0
    g = frame(t)
    ex, ey, th = rope_end((ANCHOR[0], ANCHOR[1], 12.0, 4.0, 0.0, 450.0), t)
    full = line_response(g)
    pol = CvPolar(ANCHOR[0], ANCHOR[1], W, H, 75.0, 0.1, 2)
    end_r = math.hypot(ex - ANCHOR[0], ey - ANCHOR[1])
    for reach, cut in ((end_r + 150.0, False), (end_r - 120.0, True)):
        rows, lim = pol.rows_lims([(th, 80, reach)])
        canvas = np.zeros_like(full)
        share = respond_boxes(g, canvas, pol.roi_pieces(rows, lim), 7, 16)
        assert 0.0 < share < 0.5
        z, e, _ = pol.score(canvas, 61, 120.0, rows, 40.0, 1.0, lim)
        zf, ef, _ = pol.score(full, 61, 120.0, rows, 40.0, 1.0, lim)
        assert np.array_equal(z, zf) and np.array_equal(e, ef)      # what is read is the whole frame's
        j = int(np.argmax(z))
        assert bool(pol.last_trunc[j]) == cut
        if not cut:
            assert abs(e[j] - end_r) < 12.0
    respond_boxes(g, canvas, pol.roi_pieces(rows, None, lim), 7, 16)  # the rest of the rays
    z, e, _ = pol.score(canvas, 61, 120.0, rows, 40.0, 1.0)
    j = int(np.argmax(z))
    assert abs(e[j] - end_r) < 12.0 and not pol.last_trunc.any()


def test_searches_become_rare_once_settled_and_wake_for_a_new_candidate():
    """Once the anchors are confirmed, searches found nothing new settle_searches times and every anchor's ropes
    were seen within lost_s, a search comes every search_every_settled new frames and validates new candidates
    only; a candidate away from the anchors (a rope hanging there) or an anchor unseen for lost_s brings them
    back to search_every."""
    p = RopeParams(search_thread=False, search_every=5, search_every_settled=15, settle_searches=2)
    f = RopeFinder(p)
    f.set_plate(plate_of(BASE), 4, (W, H))
    run(f, 360)
    log = f.stats["search_log"]
    assert f.ready and any(s["settled"] for s in log)
    s_of = [s["frame"] / 30.0 for s in log]                 # following: a stack frame a second
    settled_at = next(i for i, s in enumerate(log) if s["settled"])
    assert min(np.diff(s_of[:settled_at + 1])) < 7.0         # every 5 frames ...
    assert len(s_of) > settled_at + 1 and min(np.diff(s_of[settled_at:])) >= 14.0   # ... then every 15
    assert log[-1]["settled"] and [c.get("known") for c in f.last_candidates] == [True]  # not validated again
    t = f.t_next
    assert f._settled(t)
    a = f.anchors[0]
    far = {"x": a["x"] + 200.0, "y": a["y"], "kept": False, "dir": a.get("dir"), "seen": 0.9, "swing": 1.0}
    assert f._adopt([far], t, 0) == (False, True)                    # a rope away from the anchors, still
    assert f._adopt([dict(far, seen=0.05)], t, 0) == (False, False)  # not a rope: seen on 5 % of the stack
    a["seen_t"] = t - p.lost_s - 1.0
    assert not f._settled(t)                                          # an anchor unseen for lost_s
