"""#t-076: the marker source wired in -- tracker tagging (``marker`` feed, the frozen-ghost gate spares it,
a cold blob on it is dropped), the slot layer's evidence, the pipeline plug-in (key off = untouched), the
readiness row, the project key.  No model / GPU: the post-YOLO chain is driven by ``replay_gpu_cached``."""
import math

import numpy as np
import pytest

from core import marker_model as mm
from core.identity_slots import candidate_from_track
from core.motion_detector import MotionBlob
from core.ops_monitor import check_markers
from core.tracker import (DancerTrack, DancerTracker, EMIT_FROZEN, EMIT_OK, FEED_MARKER, FEED_SYNTHETIC,
                          MarkerConfidence, _feed_source_of, emission_gate)

PH = 100.0


def _det(x, y, marker=True, h=PH):
    conf = MarkerConfidence(17) if marker else np.zeros(17)
    return (np.full((17, 2), (x, y), np.float64), conf, np.array([x - 0.3 * h, y - h / 2, 0.6 * h, h]))


# ---------------------------------------------------------------------------
# tracker
# ---------------------------------------------------------------------------

def test_marker_confidence_tags_the_feed_and_is_stored_plain():
    c = MarkerConfidence(17)
    assert c.shape == (17,) and not np.any(c)
    assert _feed_source_of(c) == FEED_MARKER
    assert _feed_source_of(np.zeros(17)) == FEED_SYNTHETIC
    t = DancerTrack(*_det(100, 100))
    assert t._feed_src == FEED_MARKER and t._frames_since_marker == 0
    assert type(t.confidence) is np.ndarray
    t.predict()
    assert t._feed_src != FEED_MARKER and t._frames_since_marker == 1
    t.update(*_det(102, 100))
    assert t._feed_src == FEED_MARKER and t._frames_since_marker == 0 and type(t.confidence) is np.ndarray
    assert t._frames_since_skeleton > 3                 # no skeleton: skeleton-based logic is unchanged


def test_a_marker_born_track_starts_its_warm_up_at_the_frames_the_detector_matched():
    from core.config import TRACK_WARMUP_THRESHOLD
    k, _c, b = _det(100, 100)
    assert DancerTrack(k, MarkerConfidence(17), b)._warmup_score == 1.0
    assert DancerTrack(k, MarkerConfidence(17, seen=9), b)._warmup_score == 9.0
    assert DancerTrack(k, MarkerConfidence(17, seen=80), b)._warmup_score == TRACK_WARMUP_THRESHOLD
    assert DancerTrack(k, np.zeros(17), b)._warmup_score == 1.0          # a cold blob: unchanged
    assert MarkerConfidence(17, seen=9)[:5].seen == 9                     # survives a view


def test_a_yolo_detection_tagged_with_a_tape_stays_yolo_and_lends_its_frames():
    from core.tracker import FEED_YOLO, MarkerTag, tag_marker
    from core.config import TRACK_WARMUP_THRESHOLD
    k, _c, b = _det(100, 100)
    yc = np.full(17, 0.9)
    t = tag_marker(yc, cluster=4, seen=30)
    assert isinstance(t, MarkerTag) and np.array_equal(t, yc) and _feed_source_of(t) == FEED_YOLO
    tr = DancerTrack(k, t, b)
    assert tr._marker_cluster == 4 and tr._warmup_score == TRACK_WARMUP_THRESHOLD
    assert type(tr.confidence) is np.ndarray and tr._frames_since_skeleton == 0
    tr2 = DancerTrack(k, yc, b)
    tr2.update(k, tag_marker(yc, cluster=7, seen=12), b)
    assert tr2._marker_cluster == 7 and tr2._warmup_score == 12.0


def test_the_same_tape_is_accepted_past_the_distance_gate():
    """A turn shows another piece of tape: the cluster's centroid jumps ~200 px in a frame.  The detector
    linked it (same cluster id): the track takes it.  Another tape that far: a new track, as before."""
    def run(cluster_after):
        trk = DancerTracker()
        trk.set_person_height(int(PH))
        for f in range(30):
            k, _c, b = _det(300 + 2 * f, 300)
            trk.update([(k, MarkerConfidence(17, seen=20 + f, cluster=5), b)], frame_number=f)
        tid = trk.tracks[0].track_id
        k, _c, b = _det(300 + 60 + 200, 300)
        trk.update([(k, MarkerConfidence(17, seen=50, cluster=cluster_after), b)], frame_number=30)
        return tid, trk
    tid, trk = run(5)
    same = [t for t in trk.tracks if t.track_id == tid][0]
    assert same.time_since_update == 0 and same._feed_src == FEED_MARKER and len(trk.tracks) == 1
    tid, trk = run(9)
    old = [t for t in trk.tracks if t.track_id == tid][0]
    assert old.time_since_update == 1 and len(trk.tracks) == 2


def test_emission_gate_spares_a_marker_fed_track():
    kw = dict(hits=50, min_hits=3, frame_count=100, integral_ok=True, slow_ok=False,
              frames_since_skeleton=999, speed=0.0, person_height_px=PH, ghost_skeleton_age=3)
    assert emission_gate(**kw) == EMIT_FROZEN                       # unchanged without a marker
    assert emission_gate(**kw, frames_since_marker=0) == EMIT_OK
    assert emission_gate(**kw, frames_since_marker=3) == EMIT_OK
    assert emission_gate(**kw, frames_since_marker=4) == EMIT_FROZEN


def _still_run(marker: bool, n=80):
    trk = DancerTracker()
    trk.set_person_height(int(PH))
    out = []
    for f in range(n):
        x = 300 + (4 * f if f < 20 else 80)                         # moves, then holds still
        out.append(trk.update([_det(x, 300, marker=marker)], frame_number=f))
    return trk, out


def test_a_still_marker_fed_track_stays_reported_a_cold_blob_one_freezes():
    trk, out = _still_run(marker=True)
    assert all(len(o) == 1 for o in out[30:])
    assert out[-1][0]._feed_src == FEED_MARKER
    _trk, out2 = _still_run(marker=False)
    assert any(len(o) == 0 for o in out2[40:])                     # frozen-ghost gate, as shipped


def test_a_cold_blob_near_a_marker_detection_is_dropped():
    trk = DancerTracker()
    trk.set_person_height(int(PH))
    dets = [_det(300, 300)]
    near = MotionBlob(bbox=np.array([290.0, 280.0, 30.0, 60.0]), centroid=np.array([305.0, 310.0]), area=900.0)
    far = MotionBlob(bbox=np.array([590.0, 280.0, 30.0, 60.0]), centroid=np.array([605.0, 310.0]), area=900.0)
    for _ in range(4):                                  # the cold-blob persistence (3 frames)
        merged = trk._fuse_motion_blobs(dets, [near, far])
    cents = [m[2][0] + m[2][2] / 2 for m in merged[1:]]
    assert len(merged) == 2 and abs(cents[0] - 605.0) < 1e-6


def test_slot_candidate_counts_a_marker_frame_as_fresh_evidence():
    from core.pipeline import ScaledTrack
    def st(src):
        return ScaledTrack(track_id=1, keypoints=np.zeros((17, 2)), confidence=np.zeros(17),
                           bbox=np.array([0.0, 0.0, 60.0, 100.0]), history=[], velocity=np.zeros(2),
                           smoothed_centroid=np.array([30.0, 50.0]), frames_since_skeleton=999,
                           hits=20, age=20, time_since_update=0, feed_src=src)
    assert candidate_from_track(st("marker")).fss == 0
    assert candidate_from_track(st("synthetic")).fss == 999
    assert candidate_from_track(st("marker")).hip is None          # no keypoint: no belt anchor


# ---------------------------------------------------------------------------
# pipeline (post-YOLO chain, no model)
# ---------------------------------------------------------------------------

GW, GH = 400, 700                     # the ROI gray
RX, RY = 50, 30                       # its origin
FW, FH = 600, 800                     # full frame
SPACE = {"person_height": 100, "scale": 1.0, "pad_x": 0.0, "pad_y": 0.0, "roi_x": RX, "roi_y": RY,
         "frame_width": GW}


def _proc(marker: bool):
    pytest.importorskip("torch")
    from core.pipeline import FrameProcessor, ProcessingSettings
    s = ProcessingSettings(confidence=0.3, imgsz=640, use_fp16=False, enhance_enabled=False,
                           enhance_lite=False, enhance_force=False, person_height_px=100,
                           use_gpu_path=False)
    s.marker_source = marker
    s.max_dancers = 2
    s.exact_n = False                  # one dancer here: #t-086's fill to Max dancers is tested apart
    p = FrameProcessor(model=None, settings=s)
    clock = {"t": 0.0}
    p.set_output_clock(lambda: clock["t"])
    p._clock = clock
    return p


def _wall(seed):
    rng = np.random.default_rng(seed)
    return np.clip(rng.normal(100, 3, (GH, GW)), 0, 255).astype(np.uint8)


def _frame(p, n, tape_at=None, lamp=None):
    g = _wall(n)
    for xy in ([tape_at] if tape_at else []) + ([lamp] if lamp else []):
        ms = [mm.SyntheticMarker(x=xy[0] + dx, y=xy[1], diameter=9.0, level=3000.0) for dx in (-10, 0, 10)]
        mm.render_markers(g, ms, offset=(RX, RY), supersample=2)
    p._clock["t"] = n / 20.0
    p.replay_gpu_cached([], SPACE, g, FW, FH, n, {})
    return [(t.smoothed_centroid[0] + 0.0, t.smoothed_centroid[1] + 0.0, t.feed_src) for t in p.last_emitted]


def _path(n):
    if n < 40:
        return 150 + 4 * n, 300 + 20 * math.sin(n / 5)
    return 150 + 4 * 40, 300 + 20 * math.sin(40 / 5)              # then still (15 s)


def test_key_off_never_calls_the_marker_source(monkeypatch):
    p = _proc(False)
    monkeypatch.setattr(type(p), "_marker_detections", lambda *a, **k: pytest.fail("called with the key off"))
    for n in range(30):
        _frame(p, n, tape_at=_path(n))
    assert p._marker_detector is None and p.marker_seen_frames == 0


def test_key_on_the_tape_carries_the_point_and_a_still_dancer_stays():
    p = _proc(True)
    got = [_frame(p, n, tape_at=_path(n)) for n in range(40 + 15 * 20)]
    first = next(i for i, o in enumerate(got) if o)
    assert first <= 18                    # proven after ~2 frames of travel; the warm-up (15) + the slot layer
    for n in range(first + 5, len(got)):
        x, y = _path(n)
        x, y = x + RX - RX, y                                     # full-frame px (the path is full-frame)
        assert len(got[n]) == 1, n
        ex, ey, src = got[n][0]
        assert math.hypot(ex - x, ey - y) < 25, (n, ex, ey, x, y)
    assert got[-1][0][2] == "marker"
    assert p.marker_seen_frames > 300 and p.marker_points_frames > 300
    assert p._marker_detector.last["static_cells"] == 0             # never learned as static


def test_a_lamp_on_the_plate_sends_nothing():
    from core.foreground import CleanPlate
    p = _proc(True)
    lamp = (420, 600)
    plate = np.full((FH // 4, FW // 4), 100.0, np.float32)
    plate[lamp[1] // 4 - 3:lamp[1] // 4 + 3, lamp[0] // 4 - 5:lamp[0] // 4 + 5] = 255.0
    p.set_marker_plate(CleanPlate(plate=plate, sigma=1.0, frame_size=(FW, FH), ds=4))
    rng = np.random.default_rng(1)
    for n in range(120):
        sway = (lamp[0] + rng.uniform(-8, 8), lamp[1] + rng.uniform(-8, 8))
        assert _frame(p, n, lamp=sway) == []
    assert p.marker_seen_frames == 0


def test_a_marker_failure_turns_the_source_off_not_the_show(monkeypatch, capsys):
    from core import marker_detector
    p = _proc(True)
    monkeypatch.setattr(marker_detector.MarkerDetector, "update",
                        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom")))
    for n in range(5):
        _frame(p, n, tape_at=_path(n))
    assert p._marker_failed and "off until the tick box" in capsys.readouterr().out


def test_a_stopped_source_says_so_and_the_tick_box_restarts_it(monkeypatch):
    """Review #4: the readiness row is a fail while it is stopped (not the « tape seen » of before), and the tick
    box (off -> on: reset_marker_stats) tries again with a fresh detector."""
    from core import marker_detector
    p = _proc(True)
    for n in range(30):
        _frame(p, n, tape_at=_path(n))
    assert p.marker_seen_frames > 0 and not p.marker_failed
    real = marker_detector.MarkerDetector.update
    monkeypatch.setattr(marker_detector.MarkerDetector, "update",
                        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom")))
    _frame(p, 30, tape_at=_path(30))
    assert p.marker_failed and "boom" in p.marker_error and p._marker_detector is None
    r = check_markers(seen_frames=p.marker_seen_frames, points_frames=p.marker_points_frames,
                      failed=p.marker_error)
    assert r.status == "fail" and "boom" in r.detail
    monkeypatch.setattr(marker_detector.MarkerDetector, "update", real)
    for n in range(31, 40):                                       # still ticked: stays off, no retry per frame
        _frame(p, n, tape_at=_path(n))
    assert p.marker_failed and p._marker_detector is None
    p.settings.marker_source = False                              # untick ...
    _frame(p, 40, tape_at=_path(40))
    p.settings.marker_source = True                               # ... tick (the app's _cb_marker_source)
    p.reset_marker_stats()
    assert not p.marker_failed and p.marker_error == ""
    for n in range(41, 80):                                       # she dances again (a fresh detector proves
        _frame(p, n, tape_at=_path(n - 41))                       # a tape that moves)
    assert p._marker_detector is not None and p.marker_seen_frames > 0


def test_a_gap_in_the_frames_forgets_the_tapes_not_the_lights():
    """Review #1: STANDBY (frames go by unprocessed) -- the cluster tracks of before are stale (they would
    prove whatever is born near them), the learned lights are not."""
    p = _proc(True)
    for n in range(60):
        _frame(p, n, tape_at=_path(n), lamp=(420, 600))
    det = p._marker_detector
    assert det.last["proven"] == 1 and det.last["static_cells"] > 0
    static = det.last["static_cells"]
    _frame(p, 60 + 400, tape_at=_path(59))                         # RUN again 20 s later
    assert det.last["proven"] == 0 and det.last["static_cells"] >= static - 2
    _frame(p, 60 + 401, tape_at=_path(59))                         # consecutive again: no reset
    assert det.n_tracks == 1
    tid = det._tracks[0].tid
    _frame(p, 60 + 401, tape_at=_path(59))                         # the same number (a paused playback): none
    assert det.n_tracks == 1 and det._tracks[0].tid == tid


def test_reset_output_forgets_the_tape():
    p = _proc(True)
    for n in range(30):
        _frame(p, n, tape_at=_path(n))
    assert p._marker_detector.n_tracks >= 1
    p.reset_output()
    assert p._marker_detector.n_tracks == 0


# ---------------------------------------------------------------------------
# readiness + project key
# ---------------------------------------------------------------------------

def test_readiness_row():
    assert check_markers(seen_frames=12, points_frames=500).status == "ok"
    assert check_markers(seen_frames=12, points_frames=500, failed="RuntimeError: boom").status == "fail"
    assert check_markers(seen_frames=0, points_frames=0).status == "skip"
    assert check_markers(seen_frames=0, points_frames=99).status == "skip"
    r = check_markers(seen_frames=0, points_frames=100)
    assert r.status == "warn" and r.name == "markers"


def test_project_key_is_a_bool_on_by_default():
    from core import config, config_schema
    assert config.MARKER_SOURCE is True
    out, _warn = config_schema.validate_flat({"marker_source": "on"})
    assert out["marker_source"] is True
    out, _warn = config_schema.validate_flat({"marker_source": "maybe"})
    assert "marker_source" not in out


# ---------------------------------------------------------------------------
# two dancers (tonight: « probably 2 »), the live tick box, tonight's plate
# ---------------------------------------------------------------------------

def _frame2(p, n, tapes):
    g = _wall(n)
    for xy in tapes:
        ms = [mm.SyntheticMarker(x=xy[0] + dx, y=xy[1], diameter=9.0, level=3000.0) for dx in (-10, 0, 10)]
        mm.render_markers(g, ms, offset=(RX, RY), supersample=2)
    p._clock["t"] = n / 20.0
    p.replay_gpu_cached([], SPACE, g, FW, FH, n, {})
    return [(t.smoothed_centroid[0] + 0.0, t.smoothed_centroid[1] + 0.0, t.feed_src) for t in p.last_emitted]


def _near(points, xy, r=40.0):
    return [q for q in points if math.hypot(q[0] - xy[0], q[1] - xy[1]) < r]


def test_two_dancers_apart_give_two_points():
    p = _proc(True)
    a = lambda n: (120 + 2 * n, 250 + 15 * math.sin(n / 6))
    b = lambda n: (380 - 2 * n, 560 + 15 * math.cos(n / 6))
    got = [_frame2(p, n, [a(n), b(n)]) for n in range(80)]
    for n in range(30, 80):
        assert len(got[n]) == 2, n
        assert _near(got[n], a(n)) and _near(got[n], b(n)), n


def test_two_dancers_crossing_do_not_crash_or_stick():
    """They cross (tapes merge into one cluster for a few frames), then part: two points again, each on a
    tape, and nothing left behind where they met."""
    p = _proc(True)
    def xy(n):
        sep = abs(60 - n) * 5 + 4                 # 300 px apart -> contact at n = 60 -> 300 px apart
        return (250 - sep / 2, 420 + 3 * math.sin(n / 4)), (250 + sep / 2, 420 + 3 * math.cos(n / 4))
    got = []
    for n in range(140):
        a, b = xy(n)
        got.append(_frame2(p, n, [a, b]))
    for n in range(25, 45):                        # apart, before
        assert len(got[n]) == 2, n
    assert all(1 <= len(o) <= 2 for o in got[45:80])   # merged: one or two, never more
    for n in range(110, 140):                      # apart again, after: two, each on its tape
        a, b = xy(n)
        assert len(got[n]) == 2, (n, got[n])
        assert _near(got[n], a, 60) and _near(got[n], b, 60), (n, got[n])


def test_the_tick_box_toggles_live_and_starts_afresh():
    """Off and on again mid-take (RUN): off = nothing from the tape, on = the tape again within the warm-up,
    the detector's old tracks forgotten (its frame clock stalled while off)."""
    p = _proc(True)
    for n in range(40):
        _frame(p, n, tape_at=_path(n))
    assert p.last_emitted
    p.settings.marker_source = False
    for n in range(40, 100):
        out = _frame(p, n, tape_at=(320, 500))
    assert out == [] and p._marker_was_on is False
    old_ids = {t.tid for t in p._marker_detector._tracks}
    p.settings.marker_source = True
    got = []
    for n in range(100, 140):
        x = 320 - 4 * (n - 100)
        got.append(_frame(p, n, tape_at=(x, 500)))
    assert not old_ids & {t.tid for t in p._marker_detector._tracks}
    assert got[-1] and _near(got[-1], (320 - 4 * 39, 500))


def test_the_static_map_follows_tonight_s_plate():
    """Calibrate installs a new plate: the marker source takes it at the next frame (a lamp that moved with
    the camera is masked where tonight's plate has it, not where last night's did)."""
    from core.foreground import CleanPlate
    p = _proc(True)
    def plate_at(lx, ly):
        pl = np.full((FH // 4, FW // 4), 100.0, np.float32)
        pl[ly // 4 - 3:ly // 4 + 3, lx // 4 - 5:lx // 4 + 5] = 255.0
        return CleanPlate(plate=pl, sigma=1.0, frame_size=(FW, FH), ds=4)
    p.set_clean_plate(plate_at(200, 300))                       # last night
    _frame(p, 0)
    assert p._marker_plate_seen is p._fg_detector.plate
    p.set_clean_plate(plate_at(420, 600))                       # tonight's Calibrate
    rng = np.random.default_rng(2)
    for n in range(1, 120):
        sway = (420 + rng.uniform(-8, 8), 600 + rng.uniform(-8, 8))
        assert _frame(p, n, lamp=sway) == []
    assert p._marker_plate_seen is p._fg_detector.plate


# ---------------------------------------------------------------------------
# review #5: the same tape, bounded
# ---------------------------------------------------------------------------

def _tape_track(reach):
    trk = DancerTracker()
    trk.set_person_height(int(PH))
    for f in range(30):
        k, _c, b = _det(300 + 2 * f, 300)
        trk.update([(k, MarkerConfidence(17, seen=20 + f, cluster=5, reach=reach), b)], frame_number=f)
    return trk, trk.tracks[0].track_id


def _jump(trk, tid, dx, reach, frame=30, cluster=5):
    k, _c, b = _det(300 + 58 + dx, 300)
    trk.update([(k, MarkerConfidence(17, seen=50, cluster=cluster, reach=reach), b)], frame_number=frame)
    return [t for t in trk.tracks if t.track_id == tid][0]


def test_the_same_tape_jumping_250_px_in_a_turn_is_still_taken():
    reach = 1.5 * 250.0                                         # the pipeline's bound at scale 1
    trk, tid = _tape_track(reach)
    same = _jump(trk, tid, 250, reach)
    assert same.time_since_update == 0 and len(trk.tracks) == 1


def test_the_same_tape_far_beyond_a_turn_is_not_taken():
    reach = 1.5 * 250.0
    trk, tid = _tape_track(reach)
    old = _jump(trk, tid, 600, reach)
    assert old.time_since_update == 1 and len(trk.tracks) == 2


def test_an_untagged_update_ends_the_tape_claim():
    """A track fed by something else (YOLO without the tape, a cold blob) no longer carries the tape: the same
    cluster id later is judged by the distance gate like any detection."""
    from core.tracker import tag_marker
    k, _c, b = _det(100, 100)
    tr = DancerTrack(k, MarkerConfidence(17, cluster=5), b)
    assert tr._marker_cluster == 5
    tr.update(k, np.zeros(17), b)                               # a cold blob
    assert tr._marker_cluster == -1
    tr.update(k, tag_marker(np.full(17, 0.9), cluster=8, seen=3), b)
    assert tr._marker_cluster == 8
    tr.update(k, np.full(17, 0.9), b)                           # YOLO, no tape in its box
    assert tr._marker_cluster == -1
    reach = 1.5 * 250.0
    trk, tid = _tape_track(reach)
    k, _c, b = _det(300 + 58, 300)
    trk.update([(k, np.zeros(17), b)], frame_number=30)        # a cold blob feeds it once
    old = _jump(trk, tid, 200, reach, frame=31)
    assert old._marker_cluster == -1 and old.time_since_update == 1 and len(trk.tracks) == 2
