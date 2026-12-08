"""#t-076: core/marker_detector.py -- the costume's retroreflective tape as one point per dancer.

Synthetic frames: a facade at ~100 DN, tape pieces rendered with core.marker_model's disc / streak renderer
(level far above 255: the retro return saturates).  One dancer, two apart, two merging and parting, a
static lamp, a dancer still for 15 s, a bright facade at dusk, the Calibrate plate, leaf flicker.  Fast; no
GPU."""
import math
import time

import numpy as np
import pytest

from core import marker_model as mm
from core.marker_detector import (MarkerDetector, MarkerParams, MarkerBlob, OnlineStaticMap, cluster_blobs,
                                  plate_static_cells)

H, W = 900, 600              # the zone (ROI crop)
OX, OY = 100, 40             # its origin in the full frame
FRAME = (800, 1000)          # full frame (W, H)
FPS = 20


def facade(level=100, noise=4, seed=0):
    rng = np.random.default_rng(seed)
    g = rng.normal(level, noise, (H, W))
    return np.clip(g, 0, 255).astype(np.uint8)


def tape(g, x, y, vx=0.0, vy=0.0, pieces=((-12, 0), (0, 4), (12, 0)), diameter=9.0):
    """A hem of tape around full-frame (x, y): a few saturated pieces (rendered into the zone crop)."""
    ms = [mm.SyntheticMarker(x=x + dx, y=y + dy, diameter=diameter, level=3000.0, vx=vx, vy=vy)
          for dx, dy in pieces]
    mm.render_markers(g, ms, offset=(OX, OY), supersample=2)
    return g


def run(det, frames):
    return [det.update(g, (OX, OY), FRAME) for g in frames]


def proven(cl):
    return [c for c in cl if c.proven]


# ---------------------------------------------------------------------------
# pieces
# ---------------------------------------------------------------------------

def test_empty_frame_is_cheap_and_empty():
    det = MarkerDetector()
    g = facade()
    det.update(g, (OX, OY), FRAME)
    t0 = time.perf_counter()
    for _ in range(20):
        assert det.update(g, (OX, OY), FRAME) == []
    assert (time.perf_counter() - t0) / 20 < 0.02        # loose: a few ms on any box


def test_clusters_are_greedy_around_the_largest_blob_no_chaining():
    def b(x, y, a):
        return MarkerBlob(x=x, y=y, area=a, n_sat=a, mean=255, bg=100, x0=x - 3, y0=y - 3, x1=x + 3, y1=y + 3)
    # a chain 0 - 80 - 160 px: single linkage would make one cluster of three
    cl = cluster_blobs([b(100, 100, 50), b(180, 100, 40), b(260, 100, 60)], 90, 120)
    assert len(cl) == 2
    big = max(cl, key=lambda c: c.area)
    assert big.n_blobs == 2 and abs(big.x - (260 * 60 + 180 * 40) / 100) < 1e-6


def test_plate_cells_keep_the_facade_free_at_dusk():
    plate = np.full((100, 80), 100.0, np.float32)
    plate[10:12, 10:12] = 255.0                         # a lamp
    cells = plate_static_cells(plate, 4, level=150, margin=50, dilate_px=8)
    assert cells[10, 10] and cells[8, 8] and not cells[40, 40]
    dusk = np.full((100, 80), 200.0, np.float32)       # the facade itself bright: not static
    dusk[10:12, 10:12] = 255.0
    cells = plate_static_cells(dusk, 4, level=150, margin=50, dilate_px=0)
    assert cells[10, 10] and cells.sum() == 4


def test_online_map_learns_hits_and_releases_them():
    m = OnlineStaticMap((100, 100), 4, alpha=0.1, on=0.3, off=0.1)
    xs, ys = np.array([10, 11]), np.array([10, 10])
    for _ in range(10):
        m.update(xs, ys)
    assert m.lit_static(xs, ys).all()
    for _ in range(30):
        m.update(np.zeros(0, np.int64), np.zeros(0, np.int64))
    assert not m.lit_static(xs, ys).any()
    m2 = OnlineStaticMap((100, 100), 4, alpha=0.1, on=0.3, off=0.1)
    for _ in range(50):
        m2.update(xs, ys, protect=[(10.0, 10.0, 8.0)])
    assert not m2.lit_static(xs, ys).any()             # protected: never learned


# ---------------------------------------------------------------------------
# scenes
# ---------------------------------------------------------------------------

def test_one_dancer_is_one_proven_marker_on_her_tape():
    det = MarkerDetector()
    out = []
    for i in range(60):
        x, y = 300 + 4 * i, 500 + 30 * math.sin(i / 6)
        cl = det.update(tape(facade(seed=i), x, y), (OX, OY), FRAME)
        out.append((x, y, cl))
    first = next(i for i, (_, _, cl) in enumerate(out) if proven(cl))
    assert first <= 8                                    # proven within a few frames of dancing
    assert proven(out[first][2])[0].seen == first + 1    # matched every frame since its first sighting
    for x, y, cl in out[first:]:
        pr = proven(cl)
        assert len(pr) == 1
        assert math.hypot(pr[0].x - x, pr[0].y - (y + 4 / 3)) < 3.0
        bx, by, bw, bh = pr[0].box(det.p.box_w, det.p.box_h)
        assert bw >= det.p.box_w and bh >= det.p.box_h and abs(bx + bw / 2 - pr[0].x) < 1e-6


def test_a_fast_streak_is_one_marker():
    det = MarkerDetector()
    for i in range(20):
        x, y = 150 + 25 * i, 400                        # 25 px a frame: a streak of the exposure
        cl = det.update(tape(facade(seed=i), x, y, vx=25.0), (OX, OY), FRAME)
    pr = proven(cl)
    assert len(pr) == 1 and abs(pr[0].x - x) < 4


def test_a_tape_jumping_200_px_in_a_frame_keeps_its_track():
    """A turn shows the other side's tape: the cluster's centroid jumps past ``link_px`` -- the proven
    track takes it (same id, still proven, its matched frames carried)."""
    det = MarkerDetector()
    for i in range(20):
        cl = det.update(tape(facade(seed=i), 200 + 4 * i, 500), (OX, OY), FRAME)
    before = proven(cl)[0]
    cl = det.update(tape(facade(seed=99), 200 + 4 * 19 + 200, 500), (OX, OY), FRAME)
    after = proven(cl)
    assert len(after) == 1 and after[0].track == before.track and after[0].seen == before.seen + 1
    assert det.p.link_px < 200 <= det.p.inherit_px


def test_two_dancers_apart_are_two_markers():
    det = MarkerDetector()
    for i in range(40):
        g = facade(seed=i)
        tape(g, 250 + 3 * i, 400 + 10 * math.sin(i / 4))
        tape(g, 550 - 3 * i, 700 + 10 * math.cos(i / 4))
        cl = det.update(g, (OX, OY), FRAME)
    pr = sorted(proven(cl), key=lambda c: c.x)
    assert len(pr) == 2
    assert abs(pr[0].x - (250 + 3 * 39)) < 4 and abs(pr[1].x - (550 - 3 * 39)) < 4
    assert pr[0].track != pr[1].track


def test_two_dancers_merging_then_parting():
    """Contact: one cluster (the slot layer's holds carry the other); parting: two proven markers at once
    (the second is born next to a proven one: it inherits)."""
    det = MarkerDetector()
    seen = []
    for i in range(90):
        sep = abs(45 - i) * 6 + 20                      # 290 px apart -> 20 px (contact) -> apart again
        g = facade(seed=i)
        tape(g, 400 - sep / 2, 500 + 5 * math.sin(i / 3))
        tape(g, 400 + sep / 2, 500 + 5 * math.cos(i / 3))
        seen.append((sep, proven(det.update(g, (OX, OY), FRAME))))
    assert all(len(pr) == 2 for sep, pr in seen[10:20])
    assert all(len(pr) == 1 for sep, pr in seen if sep < 60)
    after = [pr for sep, pr in seen[60:] if sep > 150]
    assert after and all(len(pr) == 2 for pr in after)


def test_a_static_lamp_never_becomes_a_marker_and_is_learned():
    det = MarkerDetector()
    for i in range(200):
        g = tape(facade(seed=i), 200, 300, pieces=((0, 0),), diameter=12.0)
        cl = det.update(g, (OX, OY), FRAME)
        assert not proven(cl)
    assert det.last["static_cells"] > 0
    assert cl == []                                     # learned: not even a candidate any more


def test_a_dancer_still_for_15_s_stays_a_marker():
    det = MarkerDetector()
    for i in range(30):                                 # she arrives, dancing
        det.update(tape(facade(seed=i), 200 + 5 * i, 600), (OX, OY), FRAME)
    x = 200 + 5 * 29
    for i in range(15 * FPS):                           # then holds still 15 s
        cl = det.update(tape(facade(seed=1000 + i), x, 600), (OX, OY), FRAME)
        pr = proven(cl)
        assert len(pr) == 1 and abs(pr[0].x - x) < 2, i
    assert det.last["static_cells"] == 0


def test_a_lamp_lit_on_the_plate_is_out_from_the_first_frame():
    plate_full = np.full((FRAME[1] // 4, FRAME[0] // 4), 100.0, np.float32)
    lx, ly = 400, 300                                   # full-frame px
    plate_full[ly // 4 - 2:ly // 4 + 2, lx // 4 - 2:lx // 4 + 2] = 255.0
    det = MarkerDetector()
    det.set_plate(plate_full, 4, FRAME)
    rng = np.random.default_rng(3)
    for i in range(40):                                  # a swaying, flickering light: would "move"
        g = facade(seed=i)
        tape(g, lx + rng.uniform(-6, 6), ly + rng.uniform(-6, 6), pieces=((0, 0),), diameter=10.0)
        assert det.update(g, (OX, OY), FRAME) == []
    det2 = MarkerDetector()
    det2.set_plate(plate_full, 4, (FRAME[0] + 2, FRAME[1]))   # another camera crop: not this scene
    g = tape(facade(), lx, ly, pieces=((0, 0),), diameter=10.0)
    assert len(det2.update(g, (OX, OY), FRAME)) == 1


def test_bright_facade_at_dusk_floods_nothing_and_keeps_the_tape():
    det = MarkerDetector()
    for i in range(40):
        g = facade(level=205, noise=8, seed=i)
        g[100:180, 100:200] = 240                         # a lit window, not saturated
        cl = det.update(g, (OX, OY), FRAME)
        assert cl == []
    for i in range(30):
        g = facade(level=205, noise=8, seed=100 + i)
        cl = det.update(tape(g, 300 + 4 * i, 600), (OX, OY), FRAME)
    pr = proven(cl)
    assert len(pr) == 1 and abs(pr[0].x - (300 + 4 * 29)) < 4
    assert det.last["T"] > MarkerParams().t_abs           # the threshold rose with the facade


def test_leaf_flicker_specks_are_not_tape():
    det = MarkerDetector()
    rng = np.random.default_rng(7)
    for i in range(60):
        g = facade(seed=i)
        for _ in range(25):                               # tiny saturated specks (area < min_area)
            y, x = rng.integers(10, H - 10), rng.integers(10, W - 10)
            g[y:y + 3, x:x + 3] = 255
        assert det.update(g, (OX, OY), FRAME) == []


# ---------------------------------------------------------------------------
# review 08/12: a light is never kept by a dancer's protection; a still dancer always is; floods
# ---------------------------------------------------------------------------

def test_a_dancer_still_for_30_s_stays_a_marker():
    det = MarkerDetector()
    for i in range(30):                                 # she arrives, dancing
        det.update(tape(facade(seed=i), 200 + 5 * i, 600), (OX, OY), FRAME)
    x = 200 + 5 * 29
    for i in range(30 * FPS):                           # then holds still 30 s
        cl = det.update(tape(facade(seed=2000 + i), x, 600), (OX, OY), FRAME)
        pr = proven(cl)
        assert len(pr) == 1 and abs(pr[0].x - x) < 2, i
    assert det.last["static_cells"] == 0
    assert det.p.protect_frames >= 30 * FPS + 100        # the 30 s hold sits inside the protection, with margin


def _sway(i, x0=250, y0=600):
    return x0 + 8 * math.sin(i / 5), y0 + 6 * math.cos(i / 7)


def test_a_lamp_lit_beside_a_moving_dancer_is_learned_not_followed():
    """A light switched on 150 px from a dancer is born « proven » (near a marker) -- it used to keep that for
    good, shielded from the online map by its own protection.  Now: a short grace, then it is learned."""
    det = MarkerDetector()
    lamp = (400, 600)
    lamp_proven = []
    for i in range(400):
        g = facade(seed=i)
        tape(g, *_sway(i))
        if i >= 60:
            tape(g, *lamp, pieces=((0, 0),), diameter=12.0)
        cl = det.update(g, (OX, OY), FRAME)
        on_lamp = [c for c in proven(cl) if math.hypot(c.x - lamp[0], c.y - lamp[1]) < 15]
        lamp_proven.append(bool(on_lamp))
        if i >= 20:
            assert any(math.hypot(c.x - _sway(i)[0], c.y - _sway(i)[1]) < 15 for c in proven(cl)), i
    last = max(i for i, v in enumerate(lamp_proven) if v)
    assert last - 60 <= det.p.birth_grace_frames + 60    # grace + ~36 frames to learn + the track's max_gap
    assert not any(lamp_proven[300:])
    assert det.last["static_cells"] > 0


def test_a_lamp_merged_with_a_dancer_lets_go_after_the_protection():
    """Ticked on with a lamp 60 px from her (a fresh map: nothing learned): her tape and the lamp are one
    cluster.  When she leaves, the lamp may keep the cluster's track -- it is released once the protection of
    her last move runs out (protect_frames, short here) and the map learns it."""
    det = MarkerDetector(MarkerParams(protect_frames=120))
    lamp = (310, 630)
    lamp_proven = []
    for i in range(700):
        g = facade(seed=i)
        if i < 200:
            x, y = _sway(i)
            g = tape(g, x, y, pieces=((-12, 0), (0, 4), (12, 0)), diameter=12.0)
        tape(g, *lamp, pieces=((0, 0),), diameter=8.0)
        cl = det.update(g, (OX, OY), FRAME)
        lamp_proven.append(any(math.hypot(c.x - lamp[0], c.y - lamp[1]) < 20 for c in proven(cl)))
    assert not any(lamp_proven[200 + 120 + 60:])


def test_reset_tracks_keeps_the_learned_lights():
    det = MarkerDetector()
    for i in range(80):
        det.update(tape(facade(seed=i), 200, 300, pieces=((0, 0),), diameter=12.0), (OX, OY), FRAME)
    n = det.online.n_cells
    assert n > 0
    det.reset_tracks()
    assert det.n_tracks == 0 and det.online.n_cells == n
    assert det.update(tape(facade(seed=99), 200, 300, pieces=((0, 0),), diameter=12.0), (OX, OY), FRAME) == []


def test_a_flooded_frame_gives_nothing_and_stays_cheap():
    det = MarkerDetector()
    assert det.p.max_lit_px > 0
    for i in range(30):                                 # a dancer, then the camera blinded for 1 s
        det.update(tape(facade(seed=i), 200 + 5 * i, 600), (OX, OY), FRAME)
    sat = np.full((H, W), 255, np.uint8)
    t0 = time.perf_counter()
    for i in range(20):
        assert det.update(sat, (OX, OY), FRAME) == []
    assert (time.perf_counter() - t0) / 20 < 0.03       # loose: a few ms a frame (was ~100 ms before the cap)
    assert det.last.get("flooded") == 1
    for i in range(60):                                 # the flood is over: the tape comes back
        cl = det.update(tape(facade(seed=500 + i), 400 + 5 * i, 600), (OX, OY), FRAME)
    assert len(proven(cl)) == 1


def test_a_lasting_glare_is_learned_and_the_tape_beside_it_read():
    det = MarkerDetector()
    for i in range(120):
        g = facade(seed=i)
        g[:, : W // 2] = 255                            # half the zone blown out, for good
        cl = det.update(tape(g, OX + W // 2 + 120 + i, 600), (OX, OY), FRAME)
    assert len(proven(cl)) == 1 and det.last.get("flooded") is None


def test_glitter_is_a_flooded_frame_not_a_slow_one():
    """Hundreds of tape-sized sparks (rain or glitter in the IR light): the cluster pass is O(n^2) -- the frame
    gives nothing, quickly."""
    det = MarkerDetector()
    g = facade()
    for y in range(20, H - 20, 30):
        for x in range(20, W - 20, 30):
            g[y:y + 8, x:x + 8] = 255
    t0 = time.perf_counter()
    for _ in range(10):
        assert det.update(g, (OX, OY), FRAME) == []
    assert (time.perf_counter() - t0) / 10 < 0.03
    assert det.last.get("flooded") == 1
