"""Own-height gates (2026-10-07): an established track's re-association gates scale with
min(global person height, the track's own YOLO box height).

The night project's height guard held the walk-in height (427-605 px) while the dancer at the back wall
was ~128 px: a false person 2 body heights from a dancer track bridged for 9 frames sat inside the global
new-track gate, so the unmatched detection was FORCED onto the dancer's track (s6 28.0 s, gamma 1.0).
No GPU, no footage.
"""
import sys
import tempfile
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "src"))

from core.tracker import DancerTrack, DancerTracker  # noqa: E402


# keypoint rows (COCO order) as a fraction of the height above (-) / below (+) the box centre
_PROFILE = [-0.45] * 5 + [-0.30, -0.30, -0.15, -0.15, 0.0, 0.0, 0.0, 0.0, 0.25, 0.25, 0.45, 0.45]


def _det(x, y=400.0, h=120.0, lying=False, reach=False):
    """A detection with a standing skeleton (torso = 0.30 h), or lying (rotated flat), or reaching up
    (wrists far above the head: a taller box, the same torso)."""
    dy = np.array(_PROFILE) * h
    dx = np.array([0, -3, 3, -5, 5, -12, 12, -20, 20, -25, 25, -8, 8, -8, 8, -8, 8], float) * h / 120
    kpts = np.stack([x + (dy if lying else dx), y + (dx if lying else dy)], axis=1)
    if reach:
        kpts[9:11, 1] = y - 0.9 * h
    conf = np.full(17, 0.8)
    xs, ys = kpts[:, 0], kpts[:, 1]
    bbox = np.array([xs.min(), ys.min(), max(xs.max() - xs.min(), 1.0), max(ys.max() - ys.min(), 1.0)])
    return kpts, conf, bbox


def _tracker(person_h, own_gates=True):
    t = DancerTracker()
    t.logger.start_session(tempfile.mkdtemp())
    t.set_person_height(person_h)
    t.own_height_gates = own_gates
    return t


def _establish(t, x=800.0, frames=40, h=120.0):
    for i in range(frames):
        t.update([_det(x, h=h)], frame_number=i)
    assert len(t.tracks) == 1 and t.tracks[0].is_established
    return t.tracks[0]


def test_own_size_comes_from_the_torso_whatever_the_pose():
    k, c, b = _det(300.0)
    trk = DancerTrack(k, c, b)
    for _ in range(18):
        trk.update(k, c, b)
    assert trk.own_height() is None                      # 19 torsos < 20
    trk.update(k, c, b)
    assert abs(trk.own_height() - 0.30 * 120 * 3.4) < 1  # ~ the standing height
    for _ in range(150):                                  # reaching up: a taller box, the same torso
        kk, cc, bb = _det(300.0, reach=True)
        trk.update(kk, cc, bb)
    assert abs(trk.own_height() - 122.4) < 1
    lying = DancerTrack(k, c, b)
    for _ in range(40):                                   # lying on the floor: a flat box, the same torso
        kk, cc, bb = _det(300.0, lying=True)
        lying.update(kk, cc, bb)
    assert abs(lying.own_height() - 122.4) < 1
    blind = DancerTrack(k, np.full(17, 0.2), b)           # no confident shoulders / hips: no own size
    for _ in range(40):
        blind.update(k, np.full(17, 0.2), b)
    assert blind.own_height() is None


def _ghost_next_to_a_tracked_dancer(own_gates):
    """A dancer tracked up to the previous frame (YOLO or the motion bridge), then a false person 2.25 of its
    heights away (s6 28.0 s): the displacement gate (0.5 x the match gate) rejects the pair, and the
    unmatched detection must not be forced onto the dancer's track for being 'too close to be new'."""
    t = _tracker(600, own_gates=own_gates)               # the walk-in height, far too big
    trk = _establish(t)
    t.update([_det(530.0)], frame_number=40)
    return t, trk


def test_a_ghost_next_to_a_dancer_is_not_forced_onto_its_track():
    t, trk = _ghost_next_to_a_tracked_dancer(own_gates=True)
    assert abs(trk.get_last_known_position()[0] - 800.0) < 30   # the dancer's track did not jump
    assert any(abs(x.get_last_known_position()[0] - 530.0) < 30 for x in t.tracks if x is not trk)


def test_without_own_height_gates_the_global_gate_takes_it():
    t, trk = _ghost_next_to_a_tracked_dancer(own_gates=False)
    assert abs(trk.get_last_known_position()[0] - 530.0) < 30   # the old behaviour: the track jumps


def test_a_detection_at_the_dancer_still_matches():
    t = _tracker(600)
    trk = _establish(t)
    t.update([_det(830.0)], frame_number=40)              # 0.25 heights: the dancer moving
    assert abs(trk.get_last_known_position()[0] - 830.0) < 10 and len(t.tracks) == 1


def test_the_gates_never_widen_beyond_the_global_height():
    t = _tracker(100)
    trk = _establish(t, h=200.0)                          # a dancer bigger than the configured height
    assert t._track_match_gate(trk) == t.distance_threshold
    assert t._track_height(trk) == 100.0
    t2 = _tracker(600)
    trk2 = _establish(t2)
    assert abs(t2._track_height(trk2) - 122.4) < 1          # torso 36 px x 3.4
    assert t2._track_match_gate(trk2) < t2.distance_threshold


def test_a_near_ghost_is_not_forced_past_the_displacement_gate():
    """s4 34.2 s: a false person 0.78 heights from a dancer matched the frame before -- inside the
    'too close to be new' radius, but past the track's displacement gate: dropped, not forced."""
    t = _tracker(600)
    trk = _establish(t)
    t.update([_det(800.0 - 94.0)], frame_number=40)
    assert abs(trk.get_last_known_position()[0] - 800.0) < 30
    t_old = _tracker(600, own_gates=False)
    trk_old = _establish(t_old)
    t_old.update([_det(800.0 - 94.0)], frame_number=40)
    assert abs(trk_old.get_last_known_position()[0] - 706.0) < 30     # the global gate let it through


def test_a_well_configured_height_keeps_the_tuned_gates():
    """The own size only takes over when the global height is clearly too big (> 1.5 x): a scene whose
    configured height is about right keeps its tuned gates (the duos moved when it always applied)."""
    t = _tracker(150)                                     # 150 vs an own size of ~122: 1.23 x
    trk = _establish(t)
    assert t._track_height(trk) == 150.0 and t._track_match_gate(trk) == t.distance_threshold


# --------------------------------------------------------------------------------------- the reach floor (t-077)
# walldance#t-077 (7/12 facade): the dancer's measured height (~75-120 px) shrank every distance gate with it; a
# 1.7 s camera stall teleports a swinging dancer 100-190 px in one frame, her track was cut at each stall and the
# identity slots never re-bind a track born from motion blobs.  The distance gates are a reach with a floor
# (config.TRACKER_REACH_MIN_PX at the network's scale); the frozen-ghost speed keeps the measured height.

def _blob(x, y=400.0, h=54.0):
    """A cold-blob synthetic detection (all-zero keypoint confidence, the blob's box)."""
    return np.full((17, 2), (x, y)), np.zeros(17), np.array([x - 0.2 * h, y - h / 2, 0.4 * h, h])


def test_the_reach_floor_keeps_the_gates_of_the_floor_height():
    small, ref = _tracker(54), _tracker(108)
    floored = DancerTracker()
    floored.set_person_height(54, min_reach=108)
    assert (floored.distance_threshold, floored.new_track_min_distance, floored.duplicate_distance) == (
        ref.distance_threshold, ref.new_track_min_distance, ref.duplicate_distance)
    assert floored.distance_threshold > small.distance_threshold
    assert floored._person_height_px == 108 and floored._body_height_px == 54   # the frozen gate's height
    above = DancerTracker()                                # at or above the floor nothing changes
    above.set_person_height(150, min_reach=108)
    plain = _tracker(150)
    assert (above._person_height_px, above._body_height_px, above.distance_threshold) == (
        150, None, plain.distance_threshold)


def _teleport(min_reach):
    """A dancer YOLO never sees (blob-fed track, 54 px), then a stall: she lands 40 px away in one frame."""
    t = DancerTracker()
    t.logger.start_session(tempfile.mkdtemp())
    t.set_person_height(54, min_reach=min_reach)
    for i in range(40):
        t.update([_blob(800.0 + 0.5 * i)], frame_number=i)
    trk = max(t.tracks, key=lambda x: x.hits)
    t.update([_blob(860.0)], frame_number=40)
    return t, trk


def test_a_stall_jump_keeps_her_track_with_the_reach_floor():
    t, trk = _teleport(min_reach=108)
    assert t.tracks == [trk] and abs(trk.get_last_known_position()[0] - 860.0) < 5
    t0, trk0 = _teleport(min_reach=0)                      # the gates at her own 54 px: a new track takes her
    assert abs(trk0.get_last_known_position()[0] - 820.0) < 5 and trk0.time_since_update == 1
    assert any(abs(x.get_last_known_position()[0] - 860.0) < 5 for x in t0.tracks if x is not trk0)


def test_a_dancer_the_detector_sees_keeps_her_own_tight_gates_under_the_floor():
    """The floor is a reach for dancers whose size the tracker cannot see: a track with its own confident torso
    (~55 px here) still narrows its gates to its own size (own height x 2 < the floored 150)."""
    t = DancerTracker()
    t.logger.start_session(tempfile.mkdtemp())
    t.set_person_height(54, min_reach=150)
    trk = _establish(t, h=54.0)
    assert t._track_height(trk) < 60 and t._track_match_gate(trk) < t.distance_threshold


def test_the_pipeline_floors_the_reach_at_the_network_scale(monkeypatch):
    from core.config import TRACKER_REACH_MIN_PX
    from core.pipeline import FrameProcessor, ProcessingSettings
    s = ProcessingSettings(confidence=0.3, imgsz=640, use_fp16=False, enhance_enabled=False, enhance_lite=False,
                           enhance_force=False, person_height_px=75, use_gpu_path=False)
    proc = FrameProcessor(model=None, settings=s)
    asked = []                                             # cold motion blobs: (height, smallest blob ratio)
    detect = lambda m, h, **kw: asked.append((h, kw.get("min_height_ratio", 0.3))) or []
    monkeypatch.setattr(FrameProcessor, "bridge_motion_detector",
                        property(lambda self: type("M", (), {"detect": detect})()))
    space = {"person_height": 52, "scale": 0.7, "pad_x": 0.0, "pad_y": 0.0, "roi_x": 0, "roi_y": 0,
             "frame_width": 896}
    proc.replay_gpu_cached([], space, None, 1260, 1824, 0, {})
    assert proc.tracker._person_height_px == int(TRACKER_REACH_MIN_PX * 0.7)
    assert proc.tracker._body_height_px == 52
    (h, r), = asked                                        # blobs at her size, specks below the floor's share out
    assert h == 75 and abs(h * r - 0.3 * TRACKER_REACH_MIN_PX) < 1e-6
    big = dict(space, person_height=140)                  # 200 px at 0.7: above the floor, untouched
    s.person_height_px = 200
    proc.replay_gpu_cached([], big, None, 1260, 1824, 1, {})
    assert proc.tracker._person_height_px == 140 and proc.tracker._body_height_px is None
    assert asked[-1][0] == 200 and abs(asked[-1][1] - 0.3) < 1e-9
