"""Tape -> body-centre offset per marker cluster (#t-076 follow-up: the point shakes, rehearsal 8/12).

A marker detection puts the dancer AT the tape (keypoints all on it, zero confidence: the tracker's
centroid falls back to the box centre, the tape).  A YOLO detection puts her at the confidence-weighted
keypoint centroid.  On the 8/12 costumes the tape sits below that centroid, and when YOLO sees a dancer
only every other frame the two sources alternate (median run 2 frames, ~2.5 switches/s per dancer in
the 19:53 live session): the tracker's centroid steps 13-29 px (median, 0.2-0.45 h) at each switch, and
the point TouchDesigner gets wobbles about its mean even when the dancer hangs still (1 s wobble
5-6 px rms with >= 4 switches around, ~1 px without).  The slot One-Euro cannot fix that: the steps
look like motion to it.

Fix at the source: while YOLO feeds the dancer and the tape is inside her box, learn the offset
(YOLO centroid - tape) per tape cluster; a marker-only detection of that cluster is then placed at
tape + offset, where YOLO would have put her.  The offset goes stale (raw tape again) after
``max_age_frames`` without a YOLO sighting, and is reset with the tape tracks.  Pure: no GPU, no I/O.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Optional, Tuple

import numpy as np

from core.config import KEYPOINT_CONFIDENCE

MARKER_BODY_OFFSET = True     # False = the tape itself feeds the track (behaviour before this module)


@dataclass
class MarkerOffsetParams:
    alpha: float = 0.2            # EMA weight of a new sighting (the offset changes with the pose)
    min_learn: int = 5            # sightings before a marker-only detection is moved
    max_age_frames: int = 200     # ~10 s at 20 fps without a YOLO sighting -> stale, the raw tape again
    max_offset_h: float = 0.8     # a sighting farther than this x box height is not this dancer's tape


@dataclass
class _Entry:
    off: np.ndarray
    n: int
    frame: int


def body_centroid(keypoints, confidence, bbox) -> Optional[np.ndarray]:
    """The centroid the tracker gives a detection (``DancerTracker._compute_centroid``): the
    confidence-weighted mean of the keypoints above ``KEYPOINT_CONFIDENCE``; None when there is no
    such keypoint (the tracker would use the box centre: nothing to learn from)."""
    conf = np.asarray(confidence, dtype=np.float64)
    mask = conf > KEYPOINT_CONFIDENCE
    if not np.any(mask):
        return None
    pts = np.asarray(keypoints, dtype=np.float64)[mask]
    return np.average(pts, axis=0, weights=conf[mask])


class MarkerOffsets:
    """Per tape cluster: the learned (body centroid - tape) offset, tracker px."""

    def __init__(self, params: Optional[MarkerOffsetParams] = None):
        self.p = params or MarkerOffsetParams()
        self._off: Dict[int, _Entry] = {}
        self._frame = 0

    def reset(self) -> None:
        self._off.clear()

    def step(self) -> None:
        """One frame went by (call once per frame, before learn / apply)."""
        self._frame += 1

    def learn(self, cluster: int, tape_xy, body_xy, box_h: float) -> bool:
        """A YOLO sighting of the dancer wearing tape ``cluster``; returns True when it was used."""
        if cluster is None or int(cluster) < 0 or body_xy is None:
            return False
        d = np.asarray(body_xy, dtype=np.float64) - np.asarray(tape_xy, dtype=np.float64)
        if not np.all(np.isfinite(d)) or float(np.hypot(d[0], d[1])) > self.p.max_offset_h * max(1.0, float(box_h)):
            return False
        e = self._off.get(int(cluster))
        if e is None or self._frame - e.frame > self.p.max_age_frames:
            self._off[int(cluster)] = _Entry(off=d, n=1, frame=self._frame)
        else:
            a = self.p.alpha
            e.off = (1.0 - a) * e.off + a * d
            e.n += 1
            e.frame = self._frame
        return True

    def offset(self, cluster: int) -> Optional[np.ndarray]:
        e = self._off.get(int(cluster)) if cluster is not None else None
        if e is None or e.n < self.p.min_learn or self._frame - e.frame > self.p.max_age_frames:
            return None
        return e.off.copy()

    def apply(self, cluster: int, tape_xy) -> Tuple[float, float]:
        """Where a marker-only detection of ``cluster`` goes: tape + learned offset, else the tape."""
        x, y = float(tape_xy[0]), float(tape_xy[1])
        if not MARKER_BODY_OFFSET:
            return x, y
        o = self.offset(cluster)
        if o is None:
            return x, y
        return x + float(o[0]), y + float(o[1])
