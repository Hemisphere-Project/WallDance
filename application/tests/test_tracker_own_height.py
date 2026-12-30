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
    # the reach (the match gate) is the floor's; the separation gates (« two bodies this close are one ») stay
    # her own height's: the new-track gate, the duplicate drop, and _sep_gate (merges, shadow kill, resurrection)
    assert floored.distance_threshold == ref.distance_threshold > small.distance_threshold
    assert (floored.new_track_min_distance, floored.duplicate_distance, floored._sep_gate()) == (
        small.new_track_min_distance, small.duplicate_distance, small.distance_threshold)
    assert floored._sep_height() == 54 and small._sep_gate() == small.distance_threshold
    assert floored._person_height_px == 108 and floored._body_height_px == 54   # the frozen gate's height
    above = DancerTracker()                                # at or above the floor nothing changes
    above.set_person_height(150, min_reach=108)
    plain = _tracker(150)
    assert (above._person_height_px, above._body_height_px, above.distance_threshold) == (
        150, None, plain.distance_threshold)
    assert (above.new_track_min_distance, above.duplicate_distance, above._sep_gate()) == (
        plain.new_track_min_distance, plain.duplicate_distance, plain.distance_threshold)


def test_under_the_floor_the_creation_gate_separates_beside_a_fed_track_and_reaches_beside_an_unfed_one():
    """The creation gate is both (t-077 review): beside a track another detection fed this frame, a second body is
    a new person at her own height; beside a track nothing fed, the dancer herself landing far (a stall, a swing,
    a gate the assignment refused) is forced back onto her own track, at the floor (7/12 lundi0712262 s3 at 75 px:
    at her own height a new track took her and the slots lost her for 190 frames)."""
    small, ref = _tracker(54), _tracker(108)
    floored = DancerTracker()
    floored.set_person_height(54, min_reach=108)
    edge = np.array([5.0, 400.0])                          # at the frame edge: no centre multiplier
    fed, _ = floored._get_creation_gate(edge, None, near_fed=True)
    unfed, _ = floored._get_creation_gate(edge, None, near_fed=False)
    assert fed == small.new_track_min_distance and unfed == ref.new_track_min_distance > fed
    plain = _tracker(150)                                  # without a floor (or above it) both are the same gate
    assert plain._get_creation_gate(edge, None, near_fed=False) == plain._get_creation_gate(edge, None, near_fed=True)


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
    assert proc.tracker.new_track_min_distance == int(52 * 0.55)   # the separation gates: her own height
    big = dict(space, person_height=140)                  # 200 px at 0.7: above the floor, untouched
    s.person_height_px = 200
    proc.replay_gpu_cached([], big, None, 1260, 1824, 1, {})
    assert proc.tracker._person_height_px == 140 and proc.tracker._body_height_px is None
    assert asked[-1][0] == 200 and abs(asked[-1][1] - 0.3) < 1e-9


# ------------------------------------------------------------------- two dancers under the floor (review of t-077)
# The floor is a REACH.  Floored, the separation gates (« two bodies this close are one ») merged a second dancer
# into the first: at 45-87 px, two dancers 0.5-0.9 heights apart for 8 frames lost one track, and a tape-only
# dancer beside a dancer the detector sees was absorbed by the takeover merge (synthetics, review 08/12).

def _pair(h, sep, frames=150, b_kind="yolo", min_reach=150):
    """Two dancers side by side (centres ``sep`` apart, a small sway), both seen every frame; B is a skeleton
    or the costume's tape (a marker detection).  -> (tracker, the two ids B was reported under, merges)."""
    from core.tracker import MarkerConfidence
    t = DancerTracker()
    t.logger.start_session(tempfile.mkdtemp())
    t.set_frame_dimensions(1600, pad_x=0)
    t.set_person_height(h, min_reach=min_reach)
    merges = []
    log = t.logger.log
    t.logger.log = lambda name, data=None, *a, **k: (merges.append(data) if name == "TRACK_MERGED" else None,
                                                    log(name, data, *a, **k))[1]
    for i in range(frames):
        s = 3 * h if i < 40 else max(sep, 3 * h - (3 * h - sep) * (i - 40) / 20)
        sw = 3 * np.sin(i / 5)
        ax, bx = 700 - s / 2 + sw, 700 + s / 2 - sw
        if b_kind == "tape":
            b = (np.full((17, 2), (bx, 400.0)), MarkerConfidence(17, seen=50 + i, cluster=7, reach=375.0),
                 np.array([bx - 0.2 * h, 400 - 0.25 * h, 0.4 * h, 0.5 * h]))
        else:
            b = _det(bx, h=h)
        t.update([_det(ax, h=h), b], frame_number=i)
    return t, merges


def test_two_small_dancers_in_contact_keep_two_tracks_under_the_floor():
    for h, sep in ((52, 0.7), (75, 0.5), (87, 0.5), (45, 0.9)):
        t, merges = _pair(float(h), sep * h)
        assert not merges, (h, sep, merges)
        live = [x for x in t.tracks if x.time_since_update == 0]
        assert len(live) == 2, (h, sep)


def test_a_tape_only_dancer_beside_a_seen_one_is_not_absorbed_under_the_floor():
    for h, sep in ((75, 0.8), (75, 1.0), (108, 0.8), (52, 1.0)):
        t, merges = _pair(float(h), sep * h, b_kind="tape")
        assert not merges, (h, sep, merges)
        assert any(getattr(x, "_marker_cluster", -1) == 7 and x.time_since_update == 0 for x in t.tracks), (h, sep)


def test_the_reach_floor_is_a_project_key():
    from core.config import TRACKER_REACH_BLOB_MAX_RATIO, TRACKER_REACH_MIN_PX
    from core.config_schema import validate_flat as validate
    from core.pipeline import ProcessingSettings, cold_blob_min_ratio
    assert ProcessingSettings(confidence=0.3, imgsz=640, use_fp16=False, enhance_enabled=False,
                              enhance_lite=False, enhance_force=False, person_height_px=75).reach_floor_px == TRACKER_REACH_MIN_PX
    out, _w = validate({"reach_floor_px": 99999})
    assert out["reach_floor_px"] == 1500
    out, _w = validate({"reach_floor_px": 0})
    assert out["reach_floor_px"] == 0
    # the smallest cold blob: 0.3 of her height, raised to 0.3 x the floor, capped at 0.65 of her height
    assert cold_blob_min_ratio(200, 150) == 0.3 and cold_blob_min_ratio(75, 150) == 0.6
    assert abs(cold_blob_min_ratio(70, 150) - 0.3 * 150 / 70) < 1e-9          # the 7/12 gate's heights untouched
    assert cold_blob_min_ratio(45, 150) == TRACKER_REACH_BLOB_MAX_RATIO == cold_blob_min_ratio(10, 150)
    assert cold_blob_min_ratio(45, 0) == 0.3                                    # key off: as before t-077


def test_the_pipeline_without_the_floor_is_r2_1208b(monkeypatch):
    from core.pipeline import FrameProcessor, ProcessingSettings
    s = ProcessingSettings(confidence=0.3, imgsz=640, use_fp16=False, enhance_enabled=False, enhance_lite=False,
                           enhance_force=False, person_height_px=75, use_gpu_path=False)
    s.reach_floor_px = 0                                   # the project key off
    proc = FrameProcessor(model=None, settings=s)
    asked = []
    detect = lambda m, h, **kw: asked.append((h, kw.get("min_height_ratio", 0.3))) or []
    monkeypatch.setattr(FrameProcessor, "bridge_motion_detector",
                        property(lambda self: type("M", (), {"detect": detect})()))
    space = {"person_height": 52, "scale": 0.7, "pad_x": 0.0, "pad_y": 0.0, "roi_x": 0, "roi_y": 0,
             "frame_width": 896}
    proc.replay_gpu_cached([], space, None, 1260, 1824, 0, {})
    assert proc.tracker._person_height_px == 52 and proc.tracker._body_height_px is None
    assert asked == [(75, 0.3)]


def test_under_the_floor_a_cold_blob_near_her_tape_is_dropped_one_near_a_yolo_body_is_kept():
    """The cold-blob overlap gate: a YOLO box centre is her body's, so a blob more than 0.3 of HER height away is
    another body and stays a detection; a marker box is centred on the tape on her hem, a reach away from her
    body: a blob within the floor's 0.3 is her (t-077 review: 7/12 s4, markers on, split her into two tracks)."""
    from core.motion_detector import MotionBlob
    from core.tracker import MarkerConfidence
    t = DancerTracker()
    t.set_person_height(54, min_reach=108)                 # her overlap 16 px, the floor's 32 px
    blob = MotionBlob(bbox=np.array([785.0, 349.0, 30.0, 54.0]), centroid=np.array([800.0, 376.0]), area=900.0)
    tape = (np.full((17, 2), (800.0, 400.0)), MarkerConfidence(17, seen=50, cluster=3),
            np.array([770.0, 350.0, 60.0, 100.0]))          # box centred on the tape, 24 px below the blob
    yolo_k, yolo_c, _ = _det(800.0, y=400.0, h=54.0)
    yolo = (yolo_k, yolo_c, np.array([770.0, 350.0, 60.0, 100.0]))
    for _ in range(4):                                     # the cold-blob persistence
        by_tape = t._fuse_motion_blobs([tape], [blob])
    assert len(by_tape) == 1                               # her own blob: dropped
    t2 = DancerTracker()
    t2.set_person_height(54, min_reach=108)
    for _ in range(4):
        by_yolo = t2._fuse_motion_blobs([yolo], [blob])
    assert len(by_yolo) == 2                               # 24 px > 0.3 x 54 from a body centre: another body


def test_under_the_floor_her_own_tape_beside_her_blob_fed_track_starts_no_track_another_tape_does():
    """The creation gate beside a track fed this frame separates at her height -- unless the detection carries the
    tape cluster that track carried a moment ago: her hem tape, a reach from her body's centre (t-077 review:
    7/12 lundi0712262 s3, markers on, a cold blob fed her and her own tape beside it started a track)."""
    from core.tracker import MarkerConfidence
    h, floor = 54, 108

    def run(cluster_late):
        t = DancerTracker()
        t.set_frame_dimensions(1600, pad_x=0)
        t.set_person_height(h, min_reach=floor)
        for i in range(40):                                    # her tape (cluster 3) feeds her track
            x = 600.0 + 0.5 * i
            t.update([(np.full((17, 2), (x, 400.0)), MarkerConfidence(17, seen=50 + i, cluster=3),
                       np.array([x - 30.0, 350.0, 60.0, 100.0]))], frame_number=i)
        x, ty = 620.0, 400.0 + 0.9 * h                         # her gate at her height x 1.5 (centre): 43 px
        blob_k, blob_c, blob_b = _det(x, y=400.0, h=h)
        blob = (blob_k, np.zeros(17), blob_b)                  # a cold blob on her body feeds her track
        tape = (np.full((17, 2), (x, ty)), MarkerConfidence(17, seen=90, cluster=cluster_late),
                np.array([x - 30.0, ty - 50.0, 60.0, 100.0]))  # a tape 0.9 h (49 px) below: inside the floor's 88
        before = {tr.track_id for tr in t.tracks}
        t.update([blob, tape], frame_number=40)
        return {tr.track_id for tr in t.tracks} - before

    assert run(3) == set()                                     # her own tape: no second track
    assert len(run(9)) == 1                                    # another dancer's tape: her own track


def test_under_the_floor_a_cold_blob_beside_her_tape_fed_track_starts_no_track_beside_a_body_fed_one_it_does():
    """A track her tape alone fed sits on her hem; the cold blob of her body 0.5-0.9 heights above it is her
    (t-077 review: 7/12 lundi0712262 s3, markers on: a second track, then 2 frames lost).  Beside a track a
    skeleton fed, the same blob is a second body: its own track, at her height (the two-dancer separation)."""
    from core.tracker import MarkerConfidence
    h, floor = 54, 108

    def run(by_tape):
        t = DancerTracker()
        t.set_frame_dimensions(1600, pad_x=0)
        t.set_person_height(h, min_reach=floor)
        def feed(x):
            if by_tape:
                return (np.full((17, 2), (x, 400.0)), MarkerConfidence(17, seen=50, cluster=3),
                        np.array([x - 30.0, 350.0, 60.0, 100.0]))
            return _det(x, y=400.0, h=h)
        for i in range(40):
            t.update([feed(600.0 + 0.5 * i)], frame_number=i)
        bk, _bc, bb = _det(620.0, y=400.0 - 0.9 * h, h=h)  # 49 px: past her gate (43), inside the floor's (88)
        before = {tr.track_id for tr in t.tracks}
        t.update([feed(620.0), (bk, np.zeros(17), bb)], frame_number=40)
        return {tr.track_id for tr in t.tracks} - before

    assert run(by_tape=True) == set()
    assert len(run(by_tape=False)) == 1
