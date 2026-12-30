"""The streak merge's skeleton co-fed veto (antimerge 11/12, TRACKER_DUP_STREAK_COFED_VETO).

8/12 mardi s3, two 63 px dancers: hugging on one YOLO detection, the duplicate streak merge absorbed the
second dancer's long-lived track (10 times, 2-28 px apart) and TD kept an orphan point until a rebind.
A pair both seen by YOLO in the same frame for the veto's frames is two dancers: never streak-merged.
A pair that never co-fed on skeletons (one dancer tracked twice, or her own tape beside her body) still is.
"""
import sys
import tempfile
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
SRC = HERE.parent / "src"
sys.path.insert(0, str(SRC))

import core.config as config  # noqa: E402
import core.tracker as tracker_mod  # noqa: E402
from core.tracker import DancerTracker, DancerTrack  # noqa: E402


def mk_track(x, y, hits):
    kpts = np.tile([float(x), float(y)], (17, 1))
    conf = np.full(17, 0.9)
    tr = DancerTrack(kpts, conf, (x - 30.0, y - 90.0, 60.0, 180.0))
    tr.hits = hits
    return tr


def mk_tracker(*tracks):
    t = DancerTracker()
    t.logger.start_session(tempfile.mkdtemp())
    t.set_person_height(150)   # streak gate = 0.3 * 0.95 * 150 = 42 px
    t.tracks = list(tracks)
    return t


def feed(t, skel, marker=()):
    for tr in t.tracks:
        tr._frames_since_skeleton = 0 if tr in skel else 5
        tr._frames_since_marker = 0 if tr in marker else 5


def ids(t):
    return {tr.track_id for tr in t.tracks}


def run_streak(t, frames):
    for _ in range(frames):
        t._merge_duplicate_tracks()


def test_skeleton_cofed_pair_is_never_streak_merged():
    a, b = mk_track(100, 100, hits=900), mk_track(110, 100, hits=300)
    t = mk_tracker(a, b)
    for _ in range(config.TRACKER_DUP_STREAK_COFED_VETO):
        feed(t, skel={a, b})            # both skeletons the same frame: two dancers
        t._merge_takeover_duplicates()  # both fed: not a takeover candidate, counts co-fed
    feed(t, skel={a})                   # hugging: one detection
    run_streak(t, config.TRACKER_DUPLICATE_MERGE_FRAMES * 3)
    assert ids(t) == {a.track_id, b.track_id}


def test_short_cofed_history_still_merges():
    a, b = mk_track(100, 100, hits=900), mk_track(110, 100, hits=300)
    t = mk_tracker(a, b)
    for _ in range(config.TRACKER_DUP_STREAK_COFED_VETO - 1):
        feed(t, skel={a, b})
        t._merge_takeover_duplicates()
    feed(t, skel={a})
    run_streak(t, config.TRACKER_DUPLICATE_MERGE_FRAMES)
    assert ids(t) == {a.track_id}


def test_tape_beside_her_skeleton_is_not_skeleton_cofed():
    body, tape = mk_track(100, 100, hits=900), mk_track(110, 100, hits=300)
    t = mk_tracker(body, tape)
    for _ in range(config.TRACKER_DUP_STREAK_COFED_VETO * 2):
        feed(t, skel={body}, marker={tape})
        t._merge_takeover_duplicates()
    assert t._pair_cofed_skel.get(t._pair_key(body.track_id, tape.track_id), 0) == 0
    run_streak(t, config.TRACKER_DUPLICATE_MERGE_FRAMES)
    assert body.track_id in ids(t) and len(ids(t)) == 1


def test_veto_off_restores_the_streak_merge(monkeypatch):
    monkeypatch.setattr(tracker_mod, "TRACKER_DUP_STREAK_COFED_VETO", 0)
    a, b = mk_track(100, 100, hits=900), mk_track(110, 100, hits=300)
    t = mk_tracker(a, b)
    for _ in range(config.TRACKER_DUP_STREAK_COFED_VETO * 2):
        feed(t, skel={a, b})
        t._merge_takeover_duplicates()
    feed(t, skel={a})
    run_streak(t, config.TRACKER_DUPLICATE_MERGE_FRAMES)
    assert ids(t) == {a.track_id}
