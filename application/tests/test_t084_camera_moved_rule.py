"""#t-084: « the camera moved » only when the fixed structure moved.

On 08/12 the watch said « the camera moved » (19:20, 19:28) while the camera had not moved: the flood was
re-aimed and a rope hung down the facade.  The alignment started from the phase correlation's peak and stopped at
the first fit over SAME_MIN, never comparing it with no displacement.  Now both starts always run and « moved »
needs the displaced fit to beat the still one (CAMERA_MOVED_GAIN) on most tiles (CAMERA_MOVED_AGREE)."""
import os

import cv2
import numpy as np
import pytest

from core import config
from core import reference_watch as rw

PLATES = "/data/WallDance/rehearsal-2026-12-08/laptop/projects/mardi_8-12-26/plates/"
ROI = (272, 0, 687, 1821)


def _wall(h=480, w=360, seed=3):
    """A facade: a lit wall with windows in rows and a few edges (uint8)."""
    rng = np.random.default_rng(seed)
    img = np.full((h, w), 90.0, np.float32)
    for y in range(20, h - 40, 46):
        for x in range(30, w - 40, 70):
            img[y:y + 18, x + int(rng.integers(0, 12)):x + 30] = 30.0
    img[:, w // 2 - 2:w // 2 + 2] = 150.0
    img += cv2.GaussianBlur(rng.normal(0, 25, (h, w)).astype(np.float32), (0, 0), 3.0)
    return np.clip(img, 0, 255).astype(np.uint8)


def _shift(img, dx, dy, rot=0.0):
    h, w = img.shape
    M = cv2.getRotationMatrix2D((w / 2, h / 2), rot, 1.0)
    M[0, 2] += dx
    M[1, 2] += dy
    return cv2.warpAffine(img, M, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)


def test_the_constants_live_in_config():
    assert rw.MOVED_PX == config.CAMERA_MOVED_PX
    assert config.CAMERA_MOVED_GAIN > 0 and 0 < config.CAMERA_MOVED_AGREE <= 1
    assert rw.SCENE in rw.STATUSES


@pytest.mark.parametrize("dx,dy,rot", [(6, 0, 0.0), (0, 8, 0.0), (5, -4, 0.3)])
def test_a_shifted_wall_is_a_camera_move(dx, dy, rot):
    plate = _wall()
    v = rw.check_reference(plate, _shift(plate, dx, dy, rot))
    assert v.status == rw.MOVED, v
    assert v.shift_px >= rw.MOVED_PX
    assert "the camera moved" in v.instruction and "(1 Rig)" in v.instruction


def test_a_rope_and_a_reaimed_flood_are_not_a_camera_move():
    plate = _wall()
    f = plate.astype(np.float32)
    h, w = f.shape
    f *= np.linspace(0.45, 1.0, w, dtype=np.float32)[None, :]          # the left half darker: the flood re-aimed
    cv2.line(f, (40, 0), (70, h - 1), 200.0, 3)                         # a rope down the left
    v = rw.check_reference(plate, np.clip(f, 0, 255).astype(np.uint8))
    assert v.status != rw.MOVED, v
    assert "zone" not in v.instruction or v.status == rw.SCENE


def test_the_scene_wording_never_asks_for_the_zone():
    t = rw._verdict_text(rw.SCENE)
    assert t.startswith("the empty wall changed (light, rope)")
    assert "1 Rig" not in t and "CALIBRATE the empty wall when you can" in t
    v = rw.ReferenceVerdict(0.5, 0.1, rw.SCENE, t)
    assert not v.alert                                     # the swipe and the dancer step do not wait on it
    from core.ops_monitor import reference_state
    assert reference_state(v) == ("warn", t)


def _real(name):
    from core.foreground import CleanPlate
    return CleanPlate.load(PLATES + name)


def _frame(p, noise=0.0, seed=0):
    f = np.repeat(np.repeat(p.plate, p.ds, 0), p.ds, 1)
    if noise:
        f = f + np.random.default_rng(seed).normal(0, noise, f.shape)
    return np.clip(np.round(f), 0, 255).astype(np.uint8)


@pytest.mark.skipif(not os.path.exists(PLATES + "plate_20261208_193053.npz"), reason="the 08/12 plates are not here")
def test_the_0812_plates_did_not_move():
    p28, p30, p11 = (_real(n) for n in ("plate_20261208_182813.npz", "plate_20261208_193053.npz",
                                         "plate_20261208_181119.npz"))
    rng = np.random.default_rng(1)
    for plate in (p28, p11):
        for i in range(8):
            ex = None
            if i % 2:
                ex = []
                for _ in range(int(rng.integers(1, 4))):
                    x, y = rng.uniform(272, 900), rng.uniform(0, 1600)
                    ex.append((x, y, x + 60, y + 180))
            v = rw.check_reference(plate, _frame(p30, (0.0, 3.0, 6.0)[i % 3], seed=i), ROI, ex)
            assert v.status == rw.MATCHES, (plate.created, i, v)
            assert v.shift_px < 1.5
    # the same camera, displaced: a move
    for dx, dy, rot in ((5, 0, 0.0), (8, 0, 0.0), (6, -4, 0.3)):
        f = _frame(p30).astype(np.float32)
        h, w = f.shape
        M = cv2.getRotationMatrix2D((w / 2, h / 2), rot, 1.0)
        M[0, 2] += dx
        M[1, 2] += dy
        f = cv2.warpAffine(f, M, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        v = rw.check_reference(p28, np.clip(np.round(f), 0, 255).astype(np.uint8), ROI)
        assert v.status == rw.MOVED, (dx, dy, rot, v)
