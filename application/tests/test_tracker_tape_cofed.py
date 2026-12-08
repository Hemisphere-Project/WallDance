"""The takeover merge's co-fed veto counts the costume's tape (#t-076 marker source; review of walldance#t-077).

A takeover merge absorbs one of two established tracks closer than 0.6 person heights that are fed one-sided (one
got a real skeleton this frame, the other not) and never co-fed: one dancer with two tracks.  A dancer the detector
never sees but whose tape the marker source finds is fed every frame by a marker detection -- a second body in the
same frame -- yet she never co-fed on skeletons: beside a dancer the detector sees she was absorbed within 4 frames
and could not come back while inside the new-track gate.  Fed = a real skeleton OR the tape this frame.
No GPU, no footage.
"""
import sys
import tempfile
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "src"))

from core.tracker import DancerTracker, MarkerConfidence  # noqa: E402

_PROFILE = [-0.45] * 5 + [-0.30, -0.30, -0.15, -0.15, 0.0, 0.0, 0.0, 0.0, 0.25, 0.25, 0.45, 0.45]


def _skeleton(x, y, h):
    dy = np.array(_PROFILE) * h
    dx = np.array([0, -3, 3, -5, 5, -12, 12, -20, 20, -25, 25, -8, 8, -8, 8, -8, 8], float) * h / 120
    k = np.stack([x + dx, y + dy], axis=1)
    xs, ys = k[:, 0], k[:, 1]
    return k, np.full(17, 0.8), np.array([xs.min(), ys.min(), xs.max() - xs.min(), ys.max() - ys.min()])


def _tape(x, y, h, seen):
    return (np.full((17, 2), (x, y)), MarkerConfidence(17, seen=seen, cluster=7, reach=375.0),
            np.array([x - 0.2 * h, y - 0.25 * h, 0.4 * h, 0.5 * h]))


def _beside(h, sep, frames=150, tape_frames=None):
    """A seen by the detector, B by her tape only, side by side ``sep`` apart (after 40 frames 3 h apart).
    ``tape_frames``: the frames B's tape is found (default all).  -> (tracker, merges)."""
    t = DancerTracker()
    t.logger.start_session(tempfile.mkdtemp())
    t.set_frame_dimensions(1600, pad_x=0)
    t.set_person_height(h)
    merges = []
    log = t.logger.log
    t.logger.log = lambda name, data=None, *a, **k: (merges.append(data) if name == "TRACK_MERGED" else None,
                                                    log(name, data, *a, **k))[1]
    for i in range(frames):
        s = 3 * h if i < 40 else max(sep, 3 * h - (3 * h - sep) * (i - 40) / 20)
        sw = 3 * np.sin(i / 5)
        dets = [_skeleton(700 - s / 2 + sw, 400.0, h)]
        if tape_frames is None or i in tape_frames:
            dets.append(_tape(700 + s / 2 - sw, 400.0, h, seen=50 + i))
        t.update(dets, frame_number=i)
    return t, merges


def _tape_track(t):
    return [x for x in t.tracks if getattr(x, "_marker_cluster", -1) == 7 and x.time_since_update == 0]


def test_a_tape_only_dancer_beside_a_seen_one_is_not_absorbed():
    for h, sep in ((150, 0.5), (150, 0.3), (200, 0.5)):
        t, merges = _beside(float(h), sep * h)
        assert not [m for m in merges if m.get("mode") == "takeover"], (h, sep, merges)
        assert len(_tape_track(t)) == 1, (h, sep)


def test_the_tape_counts_only_in_the_frames_it_is_found():
    # her tape found one frame in three: the frames without it are one-sided as before, the frames with it co-feed
    # -- the veto (3 co-fed frames) holds before 4 one-sided frames add up in a window of 8
    t, merges = _beside(150.0, 75.0, tape_frames=set(range(0, 150, 3)))
    assert not [m for m in merges if m.get("mode") == "takeover"]
