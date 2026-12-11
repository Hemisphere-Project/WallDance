"""
Multi-person tracker using Kalman Filter + Hungarian Algorithm.
Optimized for wall dancers with potentially rotated orientations.
"""

import math

import numpy as np
from scipy.optimize import linear_sum_assignment
from filterpy.kalman import KalmanFilter
from collections import deque
from dataclasses import dataclass, field
from typing import Any
from core.motion_detector import MotionBlob
from core.config import (
    MAX_PERSONS,
    TRACKER_MAX_AGE, TRACKER_MIN_HITS, TRACKER_DISTANCE_THRESHOLD,
    TRACKER_TAPE_MEMORY_FRAMES,
    TRACKER_DORMANT_MAX_AGE,
    TRACKER_VELOCITY_WEIGHT, TRACKER_PROCESS_NOISE, TRACKER_MEASUREMENT_NOISE,
    MOTION_MEASUREMENT_NOISE_MULT,
    KEYPOINT_CONFIDENCE,
    TRACKER_MATCH_GATE_RATIO, TRACKER_NEW_TRACK_GATE_RATIO,
    TRACKER_DUPLICATE_GATE_RATIO, TRACKER_SEPARATION_MEMORY_FRAMES,
    TRACKER_SEPARATION_PENALTY_WEIGHT, TRACKER_VELOCITY_PREDICTION_INFLUENCE,
    TRACKER_ESTABLISHED_FRAMES, TRACKER_MERGE_SIZE_RATIO,
    TRACKER_GHOST_MIN_AGE, TRACKER_GHOST_MAX_HIT_RATE,
    TRACKER_OCCLUSION_DISTANCE_RATIO, TRACKER_OCCLUSION_AGE_FACTOR,
    TRACKER_DORMANT_VELOCITY_DECAY,
    SHADOW_TRACK_VELOCITY_CORR, SHADOW_TRACK_FRAMES,
    SHADOW_PROXIMITY_RATIO,
    TRACKER_DUPLICATE_MERGE_PROXIMITY, TRACKER_DUPLICATE_MERGE_FRAMES,
    TRACKER_DUP_TAKEOVER_PROXIMITY_RATIO, TRACKER_DUP_TAKEOVER_HITS,
    TRACKER_DUP_TAKEOVER_WINDOW, TRACKER_DUP_COFED_VETO, TRACKER_DUP_STREAK_COFED_VETO,
    TRACKER_ESTABLISHED_MAX_AGE_MULT, TRACKER_CLOSE_PROXIMITY_RATIO,
    TRACKER_CLOSE_POS_WEIGHT, TRACKER_CLOSE_KPT_WEIGHT,
    TRACKER_CLOSE_SIZE_WEIGHT, TRACKER_ESTABLISHED_SEP_BOOST,
    TRACKER_EDGE_ZONE_RATIO, TRACKER_CENTER_EXIT_RESURRECT_BOOST,
    TRACKER_EDGE_EXIT_AGE_MULT, TRACKER_CENTER_NEW_TRACK_GATE_MULT,
    CENTROID_OUTPUT_SMOOTHING,
    TRACKER_EVENT_LOG_ENABLED, TRACKER_EVENT_LOG_FILE,
    TRACKER_EVENT_LOG_MAX_ENTRIES, TRACKER_EVENT_LOG_FLUSH_INTERVAL,
    TRACKER_EVENT_LOG_SEGMENT_MB, TRACKER_EVENT_LOG_MAX_SEGMENTS,
    TRACKER_MAHALANOBIS_GATE, TRACKER_MAHALANOBIS_GATE_NOISE,
    TRACKER_CASCADED_MATCHING, TRACKER_SWAP_CORRECTORS,
    TRACKER_CASCADE_SUPPRESSION_FRAMES,
    TRACKER_POSE_HISTORY_DEPTH, TRACKER_TRAJECTORY_WEIGHT,
    TRACKER_IOU_WEIGHT, TRACKER_CLOSE_IOU_WEIGHT,
    TRACKER_MERGE_SWAP_COOLDOWN_FRAMES,
    TRACKER_TWO_OPT_MIN_GAIN,
    TRACKER_CLOSE_ACCEPT_RATIO,
    TRACKER_MAX_DISPLACEMENT_RATIO,
    TRACKER_OWN_HEIGHT_GATES, TRACKER_OWN_HEIGHT_WINDOW, TRACKER_OWN_HEIGHT_MIN_SAMPLES,
    TRACKER_TORSO_KPT_CONF, TRACKER_TORSO_TO_HEIGHT, TRACKER_OWN_HEIGHT_TRIGGER,
    MOTION_BRIDGE_ENABLED, MOTION_BRIDGE_MAX_FRAMES,
    MOTION_BRIDGE_GATE_RATIO, MOTION_BRIDGE_NOISE_STAGES,
    MOTION_BRIDGE_GATE_GROWTH_PER_MISS, MOTION_BRIDGE_GATE_ESTABLISHED_MULT,
    MOTION_BRIDGE_SENSITIVITY,
    MOTION_BRIDGE_INCLUDE_SHADOWS,
    MOTION_BRIDGE_LOCAL_MIN_FG_RATIO,
    MOTION_BRIDGE_LOCAL_EXPAND_PER_MISS,
    MOTION_BRIDGE_LOCAL_MAX_EXPANSION,
    MOTION_BRIDGE_FRAME_DIFF_THRESHOLD,
    MOTION_BRIDGE_FRAME_DIFF_MIN_RATIO,
    MOTION_BRIDGE_LOCAL_MIN_BLOB_AREA,
    MOTION_BRIDGE_VELOCITY_FRICTION,
    MOTION_BRIDGE_MAX_PRESENCE_FRAMES,
    TrackingMode, TRACKING_MODE,
    MOTION_FIRST_MIN_HITS, MOTION_FIRST_BRIDGE_MAX_FRAMES,
    MOTION_FIRST_BLOB_OVERLAP_RATIO,
    MOTION_FIRST_SYNTHETIC_MIN_FRAMES,
    MOTION_FIRST_SYNTHETIC_CELL_RATIO,
    TRACK_WARMUP_THRESHOLD, TRACK_WARMUP_DECAY,
    TRACK_WARMUP_SLOW_WINDOW, TRACK_WARMUP_SLOW_CREDITS,
    TRACK_WARMUP_SLOW_MIN_TRAVEL_RATIO,
    TRACK_WARMUP_SLOW_MIN_SEPARATION_RATIO,
    TRACK_WARMUP_INTERMITTENT_ENABLED,
    MOTION_BRIDGE_WARMUP_INCREMENT, MOTION_BRIDGE_OCCLUDED_WARMUP_GUARD,
    TRACKER_REPORT_REQUIRES_SKELETON, TRACKER_GHOST_SKELETON_AGE,
    TRACKER_GHOST_FROZEN_SPEED_RATIO,
)
from core.tracking_logger import TrackingLogger

# Set to True for detailed tracking debug output
TRACKER_DEBUG = False


# ----------------------------------------------------------------------------
# Field-log vocabulary (CONT-10): what fed a track this frame, and why it was
# (not) emitted.  Logged per track in FRAME_SUMMARY; never drives behaviour.
# ----------------------------------------------------------------------------
FEED_YOLO = "yolo"            # matched a YOLO detection (real pose)
FEED_SYNTHETIC = "synthetic"  # matched a cold motion-blob synthetic det
FEED_BRIDGE = "bridge"        # relayed by the track-local motion bridge
FEED_COAST = "coast"          # nothing fed it (predict only)
FEED_MARKER = "marker"        # matched a retroreflective-tape marker detection (#t-076)

EMIT_OK = "ok"                # reported by the tracker this frame (OSC sends the slots: the log's « sent »)
EMIT_WARMUP = "warmup"        # not confirmed: warm-up integral (or min_hits) not met
EMIT_FROZEN = "frozen"        # frozen-ghost gate: skeleton-stale AND slow
EMIT_SLOW_DUP = "slow_dup"    # intermittent-only track too close to a kept one
EMIT_CAP = "cap"              # beyond the max_persons report cap


class MarkerTag(np.ndarray):
    """A detection's keypoint confidence tagged with the costume tape it carries (#t-076, the pipeline's
    marker source, core/marker_detector.py): ``cluster`` = the marker detector's cluster-track id, ``seen`` =
    the frames that cluster was matched.  Values untouched: a YOLO detection with a proven tape in its box
    stays a YOLO detection.  What the tag changes in the tracker: a track starts / keeps its warm-up at
    ``seen`` (capped at the threshold), and a detection of the same tape cluster as the one that fed a track
    is accepted on it past the distance gate (the detector already linked the jump: a turn shows another
    piece of tape) -- up to ``reach`` tracker px from the track (the pipeline: 1.5 x the detector's jump link).
    Tracks store a plain copy."""

    def __array_finalize__(self, obj):
        self.seen = getattr(obj, "seen", 1)
        self.cluster = getattr(obj, "cluster", -1)
        self.reach = getattr(obj, "reach", math.inf)


def tag_marker(confidence, cluster: int, seen: int, reach: float = math.inf) -> "MarkerTag":
    """``confidence`` (values unchanged) tagged with the tape cluster ``cluster`` matched ``seen`` frames."""
    t = np.asarray(confidence).view(MarkerTag)
    t.cluster, t.seen, t.reach = int(cluster), max(1, int(seen)), float(reach)
    return t


class MarkerConfidence(MarkerTag):
    """The all-zero keypoint confidence of a marker detection (#t-076).  Zero: no skeleton, so everything
    skeleton-based treats it as a synthetic detection.  Its type is the feed: what it feeds reads
    ``FEED_MARKER`` and is exempt from the frozen-ghost gate (``emission_gate``'s ``frames_since_marker``)."""

    def __new__(cls, n: int = 17, seen: int = 1, cluster: int = -1, reach: float = math.inf):
        obj = np.zeros(int(n), dtype=np.float64).view(cls)
        obj.seen, obj.cluster, obj.reach = max(1, int(seen)), int(cluster), float(reach)
        return obj


def _feed_source_of(confidence) -> str:
    """Synthetic cold-blob detections carry all-zero keypoint confidence
    (``_fuse_motion_blobs``); a marker detection carries a ``MarkerConfidence``
    (#t-076); anything else came from YOLO."""
    if isinstance(confidence, MarkerConfidence):
        return FEED_MARKER
    return FEED_YOLO if np.any(np.asarray(confidence) > 0) else FEED_SYNTHETIC


def emission_gate(*, hits: int, min_hits: int, frame_count: int,
                  integral_ok: bool, slow_ok: bool,
                  frames_since_skeleton: int, speed: float,
                  person_height_px: float, ghost_skeleton_age: int,
                  requires_skeleton: bool = TRACKER_REPORT_REQUIRES_SKELETON,
                  frozen_speed_ratio: float = TRACKER_GHOST_FROZEN_SPEED_RATIO,
                  frames_since_marker: int = 1 << 30,
                  ) -> str:
    """Per-track half of the report boundary, as a pure decision with a reason
    (audit 01-continuity §5 seam 2; CONT-10).

    Returns ``EMIT_OK`` (eligible for emission), ``EMIT_WARMUP`` (not
    confirmed: below ``min_hits`` after the first frames, or neither the
    warm-up integral nor the intermittent slow path holds) or ``EMIT_FROZEN``
    (the TUNING Phase F frozen-ghost gate: no real skeleton for more than
    ``ghost_skeleton_age`` frames AND KF speed below
    ``frozen_speed_ratio`` x person height; #t-076: a track a marker fed within
    ``ghost_skeleton_age`` frames is spared -- the tape is not a ghost, and a
    still dancer must stay).  The set-level reasons
    (``EMIT_SLOW_DUP``, ``EMIT_CAP``) are decided by
    ``DancerTracker._collect_confirmed_tracks`` over the eligible tracks.
    """
    if not (hits >= min_hits or frame_count <= min_hits):
        return EMIT_WARMUP
    if not (integral_ok or slow_ok):
        return EMIT_WARMUP
    if (requires_skeleton and frames_since_skeleton > ghost_skeleton_age
            and frames_since_marker > ghost_skeleton_age
            and speed < frozen_speed_ratio * person_height_px):
        return EMIT_FROZEN
    return EMIT_OK


class DormantSnapshot:
    """Frozen snapshot of a track that has left the active pool.

    Stored in the dormant ("graveyard") pool so that if the same person
    reappears we can resurrect the original track ID instead of minting
    a new one.  Matching uses position + bbox height + keypoint shape.

    Stores velocity so that ``projected_position`` can extrapolate
    where the person *should* be after N dormant frames.
    """
    __slots__ = ('track_id', 'last_position', 'velocity', 'keypoints',
                 'confidence', 'bbox_height', 'age', 'was_occluded',
                 'exited_from_edge', 'was_ghost', 'hits', 'track_age', 'vx_history',
                 'pose_history', 'position_history', 'confidence_history',
                 'bbox_area_history', 'smoothed_centroid',
                 'last_match_frame', 'last_occluded_frame',
                 'occlusion_start_frame', 'last_reacquired_frame',
                 'last_merge_frame', 'merge_episode_start_frame',
                 'merge_episode_id', 'was_reported')

    def __init__(self, track: 'DancerTrack', exited_from_edge: bool = True,
                 was_ghost: bool = False):
        self.track_id: int = track.track_id
        self.last_position: np.ndarray = track.get_last_known_position().copy()
        self.velocity: np.ndarray = track.get_velocity().copy()
        self.keypoints: np.ndarray = track.keypoints.copy()
        self.confidence: np.ndarray = track.confidence.copy()
        self.bbox_height: float = float(track.bbox[3])
        self.age: int = 0  # frames since entering dormant pool
        self.was_occluded: bool = getattr(track, '_occluded', False)
        self.exited_from_edge: bool = exited_from_edge
        self.was_ghost: bool = was_ghost
        # Was this id ever reported by the tracker?  Only such ids get their warm-up
        # restored on resurrect (CONT-1 / BUG-1): restoring it for never-
        # emitted scenery tracks re-emits ghosts (audit: ids 25 -> 29).
        self.was_reported: bool = bool(getattr(track, '_ever_reported', False))
        self.hits: int = int(track.hits)
        self.track_age: int = int(track.age)
        self.vx_history = [float(v) for v in track._vx_history]
        self.pose_history = [
            {
                'kpts_norm': snap['kpts_norm'].copy(),
                'mask': snap['mask'].copy(),
                'aspect': float(snap['aspect']),
            }
            for snap in track._pose_history
        ]
        self.position_history = [pos.copy() for pos in track.history]
        self.confidence_history = [conf.copy() for conf in track.confidence_history]
        self.bbox_area_history = [float(area) for area in track.bbox_area_history]
        self.smoothed_centroid = track.get_smoothed_centroid().copy()
        self.last_match_frame = int(getattr(track, '_last_match_frame', -1))
        self.last_occluded_frame = int(getattr(track, '_last_occluded_frame', -1))
        self.occlusion_start_frame = getattr(track, '_occlusion_start_frame', None)
        self.last_reacquired_frame = int(getattr(track, '_last_reacquired_frame', -1))
        self.last_merge_frame = int(getattr(track, '_last_merge_frame', -1))
        self.merge_episode_start_frame = getattr(track, '_merge_episode_start_frame', None)
        self.merge_episode_id = int(getattr(track, '_merge_episode_id', 0))

    def projected_position(self) -> np.ndarray:
        """Extrapolate position using stored velocity with decay."""
        if self.age == 0 or np.linalg.norm(self.velocity) < 0.1:
            return self.last_position.copy()
        # Sum of decayed velocity over `age` frames:
        #   pos += v * sum(decay^i for i in 0..age-1)
        decay = TRACKER_DORMANT_VELOCITY_DECAY
        if abs(decay - 1.0) < 1e-6:
            displacement = self.velocity * self.age
        else:
            geo_sum = (1.0 - decay ** self.age) / (1.0 - decay)
            displacement = self.velocity * geo_sum
        return self.last_position + displacement


class DancerTrack:
    """Single dancer track with Kalman filter for position smoothing."""
    
    _id_counter = 0
    
    def __init__(self, keypoints, confidence, bbox, smoothing_depth=1):
        """
        Initialize a new track.
        
        Args:
            keypoints: (17, 2) array of (x, y) positions
            confidence: (17,) array of confidence scores
            bbox: (x, y, w, h) bounding box
            smoothing_depth: Number of frames to average for confidence smoothing
        """
        DancerTrack._id_counter += 1
        self.track_id = DancerTrack._id_counter
        self.keypoints = keypoints.copy()
        self.confidence = confidence.view(np.ndarray).copy()   # a MarkerConfidence is stored plain
        self.bbox = np.array(bbox)
        # Output-only memory of the last real-YOLO box size (w, h).  Fed to the
        # box-clamp output stage so a motion-bridged track can report a stable
        # dancer-sized rectangle WITHOUT mutating self.bbox (which drives the
        # bridge gate + MAX_VELOCITY — the case-1 trap).  Refreshed in update()
        # whenever a real skeleton arrives.
        self._last_yolo_wh = np.array([float(bbox[2]), float(bbox[3])],
                                      dtype=np.float64)
        # Torso lengths (mid-shoulders to mid-hips) of its real skeletons: the track's own body size
        # for its re-association gates (pose-invariant: lying, reaching, a spread climber).
        self._torso_hist: deque = deque(maxlen=TRACKER_OWN_HEIGHT_WINDOW)
        self._note_torso(keypoints, confidence)
        self.hits = 1
        self.age = 0
        self.time_since_update = 0
        self._occluded = False           # True when hidden behind another track
        self._shadow_streak = 0          # Consecutive frames detected as shadow
        self._duplicate_merge_streak: dict[int, int] = {}  # track_id → consecutive close frames
        self._fractional_age = 0.0       # Sub-frame occlusion aging accumulator
        self.smoothing_depth = smoothing_depth

        # Motion bridge state (Phase 3)
        self.bridge_frames: int = 0      # Consecutive motion-only frames
        self.is_bridged: bool = False    # Currently in motion-bridge mode
        self._bridge_prev_centroid: np.ndarray | None = None  # Last blob centroid for velocity
        self._bridge_blobless_streak: int = 0  # Consecutive presence-only frames (no real blob)

        # Track warmup scoring — grows with consecutive matches, decays on
        # misses; output only once the score reaches TRACK_WARMUP_THRESHOLD.
        # Its hysteresis is load-bearing (bug #14, four replay-measured
        # variants) — do not replace it with a hard window.
        self._warmup_score: float = 1.0  # First detection = 1.0
        # #t-076: the costume tape this track carries (the marker detector's cluster id, -1 = none).  The
        # detector matched that tape ``seen`` frames (it proved it: it moved): those are the consecutive
        # matches the warm-up counts -- a dancer is not held another 15 frames.  Capped at the threshold.
        self._marker_cluster: int = -1
        if isinstance(confidence, MarkerTag):
            self._marker_cluster = int(confidence.cluster)
            self._warmup_score = float(min(TRACK_WARMUP_THRESHOLD, max(1, confidence.seen)))
        # Companion per-frame YOLO-credit history (1.0 match / 0.0 bridge or
        # miss) feeding the SECOND, live initial-confirmation path for
        # intermittent moving subjects the integral can never confirm
        # (<~45% sustained detection rate; see warmup_confirmed).
        self._warmup_history: deque = deque([1.0],
                                            maxlen=TRACK_WARMUP_SLOW_WINDOW)

        # Frames since the last *real skeleton* update (≥1 keypoint over
        # KEYPOINT_CONFIDENCE).  Cold-blob synthetic detections are all
        # zero-confidence, so a track sustained only by them (or by pure
        # bridging) lets this grow.  Combined with low speed it flags an
        # abandoned "frozen ghost" at the report boundary (TUNING Phase F).
        # predict() increments it each frame; update() resets it on a real pose.
        self._frames_since_skeleton: int = (
            0 if np.any(confidence > KEYPOINT_CONFIDENCE) else 999)

        # True once this id has been emitted (passed _collect_confirmed_tracks).
        # Carried into the DormantSnapshot so a resurrect knows whether the
        # consumer has already seen this id (BUG-1).
        self._ever_reported: bool = False

        # What fed this track on the current frame (CONT-10, logging only):
        # FEED_YOLO / FEED_SYNTHETIC (a zero-confidence cold-blob det) on a
        # match or at birth, FEED_BRIDGE on a motion-bridge relay, FEED_COAST
        # (reset by predict()) when nothing did.
        self._feed_src: str = _feed_source_of(confidence)
        # Frames since a marker detection fed this track (#t-076; 999 = never): the
        # frozen-ghost gate spares a marker-fed track as it spares a skeleton-fed one.
        self._frames_since_marker: int = 0 if self._feed_src == FEED_MARKER else 999
        # The last tape cluster that fed it, kept across feeds without one, and the frames since (t-077 review:
        # only the creation gate reads it -- a tape it carried a moment ago beside it is hers, not a second body).
        self._tape_cluster: int = self._marker_cluster
        self._frames_since_tape: int = 0 if self._marker_cluster >= 0 else 999

        self._last_match_frame = -1
        self._last_occluded_frame = -1
        self._occlusion_start_frame: int | None = None
        self._last_reacquired_frame = -1
        self._last_merge_frame = -1
        self._merge_episode_start_frame: int | None = None
        self._merge_episode_id = 0

        # Velocity-direction history for merge-exit swap detection (Phase 1d)
        self._vx_history: deque[float] = deque(maxlen=20)

        # Phase 2: per-frame skeleton history for trajectory matching
        self._pose_history: deque[dict[str, Any]] = deque(
            maxlen=TRACKER_POSE_HISTORY_DEPTH)
        # Store initial frame
        centroid_init = self._compute_centroid(keypoints, confidence)
        kpts_norm_init = keypoints - centroid_init
        self._pose_history.append({
            'kpts_norm': kpts_norm_init.copy(),
            'mask': confidence > KEYPOINT_CONFIDENCE,
            'aspect': float(bbox[2]) / max(1.0, float(bbox[3])),
        })

        # Smoothed centroid for output (EMA, does not affect tracking)
        centroid = centroid_init
        self._smoothed_centroid = centroid.copy()
        
        # History for visualization
        self.history: deque[np.ndarray] = deque(maxlen=30)
        
        # Confidence history for temporal smoothing
        self.confidence_history: deque[np.ndarray] = deque(
            maxlen=max(1, smoothing_depth))
        
        # Bbox area history for anti-merge detection (Phase 4)
        self.bbox_area_history: deque[float] = deque(maxlen=30)
        self.bbox_area_history.append(float(bbox[2] * bbox[3]))
        
        # Initialize Kalman filter for centroid tracking
        # State: [x, y, vx, vy, ax, ay]
        self.kf = KalmanFilter(dim_x=6, dim_z=2)
        
        dt = 1.0
        self.kf.F = np.array([
            [1, 0, dt, 0,  0.5*dt**2, 0],
            [0, 1, 0,  dt, 0,         0.5*dt**2],
            [0, 0, 1,  0,  dt,        0],
            [0, 0, 0,  1,  0,         dt],
            [0, 0, 0,  0,  1,         0],
            [0, 0, 0,  0,  0,         1]
        ])
        
        self.kf.H = np.array([
            [1, 0, 0, 0, 0, 0],
            [0, 1, 0, 0, 0, 0]
        ])
        
        self.kf.R = np.eye(2) * TRACKER_MEASUREMENT_NOISE
        
        q = TRACKER_PROCESS_NOISE
        self.kf.Q = np.diag([q*0.1, q*0.1, q*1.0, q*1.0, q*2.0, q*2.0])
        
        # Initial covariance scales with detection size so that the
        # filter starts with proportional uncertainty regardless of
        # whether persons are 50px or 200px tall.
        h = max(10.0, float(bbox[3]))  # bbox height in pixels
        pos_var = (h * 0.67) ** 2       # ~2/3 of person height
        vel_var = pos_var * 0.1         # velocity less certain
        acc_var = pos_var * 0.01        # acceleration even less
        self.kf.P = np.diag([pos_var, pos_var,
                             vel_var, vel_var,
                             acc_var, acc_var])
        
        centroid = self._compute_centroid(keypoints, confidence)
        self.kf.x = np.zeros((6, 1))
        self.kf.x[:2] = centroid.reshape(2, 1)
        
        self.history.append(centroid)
    
    def _compute_centroid(self, keypoints, confidence, thresh=KEYPOINT_CONFIDENCE):
        """Compute weighted centroid of visible keypoints."""
        mask = confidence > thresh
        if not np.any(mask):
            # Fallback to bbox center
            return np.array([self.bbox[0] + self.bbox[2]/2, 
                           self.bbox[1] + self.bbox[3]/2])
        
        weights = confidence[mask]
        points = keypoints[mask]
        return np.average(points, axis=0, weights=weights)
    
    @property
    def warmup_confirmed(self) -> bool:
        """Old integral confirmation OR the live intermittent path (bug #14).

        The score integral (+1 match / −0.8 miss / +0.4 bridge, threshold 15)
        is the primary mechanism — its hysteresis rides through short
        detection dips and self-revokes after false-positive bursts (four
        replay-measured variants proved both behaviors are load-bearing).
        The second path confirms what the integral structurally cannot:
        an intermittently-detected MOVING subject (<~45% duty — aerial poses,
        marginal IR).  It is evaluated live, so it self-revokes when the
        credit window drains, and requires real travel because duty alone
        cannot separate a 1-in-3-frames dancer from a flickering fixed
        texture spot.
        """
        if self._warmup_score >= TRACK_WARMUP_THRESHOLD:
            return True
        return (sum(self._warmup_history) >= TRACK_WARMUP_SLOW_CREDITS
                and self._warmup_travel_ok())

    def inherit_subject_from(self, other: 'DancerTrack'):
        """Adopt another track's kinematic + pose + warmup state.

        Takeover merge (Phase 2 ②): when the absorbed duplicate is the one
        currently holding the detection stream, the surviving (older) track
        jumps onto the subject so reporting continues under the established
        id without a warmup gap — the older track's integral has usually
        decayed during its stale stretch and the younger one's state is the
        live, accurate one.
        """
        self.kf.x = other.kf.x.copy()
        self.kf.P = other.kf.P.copy()
        self.keypoints = other.keypoints.copy()
        self.confidence = other.confidence.copy()
        self.bbox = other.bbox.copy()
        self.time_since_update = other.time_since_update
        self._frames_since_skeleton = other._frames_since_skeleton
        self._frames_since_marker = other._frames_since_marker
        self._marker_cluster = other._marker_cluster
        self._tape_cluster = other._tape_cluster
        self._frames_since_tape = other._frames_since_tape
        self._occluded = other._occluded
        self.is_bridged = other.is_bridged
        self.bridge_frames = other.bridge_frames
        self._bridge_prev_centroid = (
            None if other._bridge_prev_centroid is None
            else other._bridge_prev_centroid.copy())
        self.hits = max(self.hits, other.hits)
        self._warmup_score = max(self._warmup_score, other._warmup_score)
        self._warmup_history = other._warmup_history.copy()
        self._feed_src = other._feed_src
        self._smoothed_centroid = other._smoothed_centroid.copy()
        self.history.append(other.get_centroid().copy())

    def _warmup_travel_ok(self) -> bool:
        """Has this track moved like a subject (vs a fixed flicker spot)?"""
        if len(self.history) < 2:
            return False
        pts = np.asarray(self.history)
        span = float(np.linalg.norm(pts.max(axis=0) - pts.min(axis=0)))
        own_h = max(10.0, float(self.bbox[3]))
        return span >= TRACK_WARMUP_SLOW_MIN_TRAVEL_RATIO * own_h

    def predict(self):
        """Predict next state."""
        # Frames since the last real skeleton (reset in update() on a real pose).
        # Grows on every miss / bridge / cold-blob-only frame → feeds the
        # frozen-ghost report gate.
        self._frames_since_skeleton += 1
        self._frames_since_marker += 1
        self._frames_since_tape += 1
        self._feed_src = FEED_COAST   # until a match / bridge this frame says otherwise
        # Add slight friction to missing tracks so they don't accelerate away,
        # but let them coast through occlusions so they emerge on the correct side!
        if self.time_since_update > 0:
            self.kf.x[2:4] *= 0.9  # coast through occlusion (10% dampening)
            self.kf.x[4:6] *= 0.5  # drop acceleration completely
            # Decay warmup score on miss (but don't let it drop below 0);
            # a missed frame contributes zero windowed credit
            self._warmup_score = max(0.0,
                                     self._warmup_score - TRACK_WARMUP_DECAY)
            self._warmup_history.append(0.0)
        elif self.bridge_frames > 0:
            # Bridge resets time_since_update → normal friction never fires.
            # Without explicit dampening the Kalman velocity runs away and
            # the track walks across the entire image.
            self.kf.x[2:4] *= MOTION_BRIDGE_VELOCITY_FRICTION
            self.kf.x[4:6] *= 0.3
            # Aggressively inflate position covariance so the Mahalanobis
            # gate stays wide open for YOLO re-acquisition.  After 10
            # bridge frames: 1.5^10 ≈ 57×, enough for ~400px divergence.
            self.kf.P[:2, :2] *= 1.5
            self.kf.P[2:4, 2:4] *= 1.3  # velocity uncertainty too

        self.kf.predict()
        self.age += 1
        self.time_since_update += 1
        
        # Clamp velocity to prevent runaway predictions
        # Max reasonable velocity scales with detection size: a dancer
        # can't teleport more than ~0.67× their bbox height per frame.
        own_height = max(10.0, float(self.bbox[3]))
        MAX_VELOCITY = own_height * 0.67
        vel = self.kf.x[2:4].flatten()
        speed = np.linalg.norm(vel)
        if not np.isfinite(speed) or speed > MAX_VELOCITY:
            if speed > 0 and np.isfinite(speed):
                scale = MAX_VELOCITY / speed
            else:
                scale = 0.0  # reset to zero if NaN/inf
            self.kf.x[2:4] *= scale
            self.kf.x[4:6] *= scale  # Also clamp acceleration
        
        # Final safety: kill any remaining NaN/inf in state
        if not np.all(np.isfinite(self.kf.x)):
            self.kf.x = np.nan_to_num(self.kf.x, nan=0.0, posinf=0.0, neginf=0.0)
        
        # Clamp position to within frame bounds — prevents tracks from
        # predicting off-screen and becoming un-matchable.
        pos = self.kf.x[:2].flatten()
        own_h = max(10.0, float(self.bbox[3]))
        margin = own_h * 0.5
        # Use bbox as proxy for frame size (tracks know their bbox)
        # Actual clamping happens via the content bounds set by pipeline
        if pos[0] < -margin:
            self.kf.x[0, 0] = -margin
            self.kf.x[2, 0] = 0.0  # kill velocity pointing further out
        if pos[1] < -margin:
            self.kf.x[1, 0] = -margin
            self.kf.x[3, 0] = 0.0
        
        return self.kf.x[:2].flatten()
    
    def update(self, keypoints, confidence, bbox, merge_frame=False,
               measurement_noise_mult=1.0):
        """Update track with new detection.

        Args:
            merge_frame: True when n_detections < n_tracks (detection
                merger).  Pose history is NOT recorded on merge frames
                because the matched skeleton is a blend of multiple
                dancers and would contaminate trajectory matching.
            measurement_noise_mult: Kalman R multiplier for this update
                (P3 Stage 3b).  >1 for a motion-blob measurement, which
                localises less precisely than a YOLO skeleton, so it relays
                the track without yanking it toward a coarse blob centroid.
        """
        self.keypoints = keypoints.copy()
        self.confidence = confidence.view(np.ndarray).copy()   # a MarkerConfidence is stored plain
        self._feed_src = _feed_source_of(confidence)
        if self._feed_src == FEED_MARKER:
            self._frames_since_marker = 0
        # #t-076: the tape it carries now; a detection without one (YOLO, a cold blob) ends the claim -- a stale
        # cluster id must not pull this track onto that tape later
        self._marker_cluster = int(confidence.cluster) if isinstance(confidence, MarkerTag) else -1
        if self._marker_cluster >= 0:
            self._tape_cluster, self._frames_since_tape = self._marker_cluster, 0
        if np.any(confidence > KEYPOINT_CONFIDENCE):
            self._frames_since_skeleton = 0  # real pose, not a cold-blob synthetic
            # Refresh the box-clamp output stage's size memory from this YOLO box.
            self._last_yolo_wh = np.array([float(bbox[2]), float(bbox[3])],
                                          dtype=np.float64)
            self._note_torso(keypoints, confidence)
        self.bbox = np.array(bbox)
        self.bbox_area_history.append(float(bbox[2] * bbox[3]))
        self.hits += 1
        self.time_since_update = 0
        self._fractional_age = 0.0
        self._warmup_score = min(self._warmup_score + 1.0,
                                 TRACK_WARMUP_THRESHOLD + 5.0)
        if isinstance(confidence, MarkerTag):      # #t-076: the tape's matched frames count (see __init__)
            self._warmup_score = max(self._warmup_score,
                                     float(min(TRACK_WARMUP_THRESHOLD, max(1, confidence.seen))))
        self._warmup_history.append(1.0)

        # Clear motion bridge state on YOLO match
        self.bridge_frames = 0
        self.is_bridged = False
        self._bridge_prev_centroid = None
        self._bridge_blobless_streak = 0
        
        # Store confidence for temporal smoothing
        self.confidence_history.append(confidence.copy())
        
        centroid = self._compute_centroid(keypoints, confidence)
        if measurement_noise_mult != 1.0:
            orig_R = self.kf.R.copy()
            self.kf.R = orig_R * measurement_noise_mult
            self.kf.update(centroid.reshape(2, 1))
            self.kf.R = orig_R
        else:
            self.kf.update(centroid.reshape(2, 1))
        self.history.append(centroid)

        # Record x-velocity for merge-exit direction swap
        self._vx_history.append(float(self.kf.x[2, 0]))

        # Phase 2: store skeleton snapshot for trajectory matching.
        # Skip on merge frames — the skeleton is a blend of multiple
        # dancers and would hurt trajectory matching accuracy.
        if not merge_frame:
            kpts_norm = keypoints - centroid
            self._pose_history.append({
                'kpts_norm': kpts_norm.copy(),
                'mask': confidence > KEYPOINT_CONFIDENCE,
                'aspect': float(bbox[2]) / max(1.0, float(bbox[3])),
            })

        # Update smoothed centroid (EMA for jitter-free output)
        alpha = CENTROID_OUTPUT_SMOOTHING
        self._smoothed_centroid = (alpha * centroid
                                   + (1.0 - alpha) * self._smoothed_centroid)

    def _note_merge_episode(self, frame_index: int):
        """Record participation in a merge or occlusion episode."""
        if frame_index < 0:
            return
        if self._last_merge_frame < 0 or frame_index - self._last_merge_frame > 1:
            self._merge_episode_id += 1
            self._merge_episode_start_frame = frame_index
        elif self._merge_episode_start_frame is None:
            self._merge_episode_start_frame = frame_index
        self._last_merge_frame = frame_index

    def note_match_event(self, frame_index: int, merge_frame: bool = False):
        """Record that this track matched a detection on the current frame."""
        if frame_index >= 0:
            if self._occluded:
                self._last_reacquired_frame = frame_index
            self._last_match_frame = frame_index
            if merge_frame:
                self._note_merge_episode(frame_index)
        self._occluded = False
        self._occlusion_start_frame = None

    def note_occlusion_event(self, frame_index: int, merge_related: bool = False):
        """Record that this track survived as an occluded participant."""
        if frame_index >= 0:
            if not self._occluded or self._occlusion_start_frame is None:
                self._occlusion_start_frame = frame_index
            self._last_occluded_frame = frame_index
            if merge_related:
                self._note_merge_episode(frame_index)
        self._occluded = True

    def clear_occlusion_event(self):
        """Clear live occlusion state while keeping history intact."""
        self._occluded = False
        self._occlusion_start_frame = None

    def has_recent_merge_context(self, frame_index: int, window: int) -> bool:
        """Whether this track was recently in a merge or occlusion episode."""
        recent_merge = (
            self._last_merge_frame >= 0
            and frame_index - self._last_merge_frame <= window
        )
        recent_occlusion = (
            self._last_occluded_frame >= 0
            and frame_index - self._last_occluded_frame <= window
        )
        return recent_merge or recent_occlusion

    def restore_continuity(self, snap: DormantSnapshot):
        """Restore temporal history from a dormant snapshot.

        Keeps identity continuity signals (pose/velocity/bbox history)
        while retaining the newly observed detection as the current state.
        """
        current_centroid = self._compute_centroid(self.keypoints, self.confidence)

        self.hits = max(self.hits, snap.hits, 1)
        self.age = max(self.age, snap.track_age + snap.age)
        self.time_since_update = 0
        self._occluded = snap.was_occluded
        self._shadow_streak = 0
        self._last_match_frame = snap.last_match_frame
        self._last_occluded_frame = snap.last_occluded_frame
        self._occlusion_start_frame = snap.occlusion_start_frame
        self._last_reacquired_frame = snap.last_reacquired_frame
        self._last_merge_frame = snap.last_merge_frame
        self._merge_episode_start_frame = snap.merge_episode_start_frame
        self._merge_episode_id = snap.merge_episode_id

        self._vx_history = deque(snap.vx_history, maxlen=20)
        self._pose_history = deque([
            {
                'kpts_norm': hist['kpts_norm'].copy(),
                'mask': hist['mask'].copy(),
                'aspect': float(hist['aspect']),
            }
            for hist in snap.pose_history
        ], maxlen=TRACKER_POSE_HISTORY_DEPTH)
        self.history = deque([pos.copy() for pos in snap.position_history], maxlen=30)
        self.confidence_history = deque(
            [conf.copy() for conf in snap.confidence_history],
            maxlen=max(1, self.smoothing_depth),
        )
        self.bbox_area_history = deque(snap.bbox_area_history, maxlen=30)

        self._smoothed_centroid = snap.smoothed_centroid.copy()
        alpha = CENTROID_OUTPUT_SMOOTHING
        self._smoothed_centroid = (alpha * current_centroid
                                   + (1.0 - alpha) * self._smoothed_centroid)

        self.history.append(current_centroid.copy())
        self.confidence_history.append(self.confidence.copy())
        self.bbox_area_history.append(float(self.bbox[2] * self.bbox[3]))

        kpts_norm = self.keypoints - current_centroid
        self._pose_history.append({
            'kpts_norm': kpts_norm.copy(),
            'mask': self.confidence > KEYPOINT_CONFIDENCE,
            'aspect': float(self.bbox[2]) / max(1.0, float(self.bbox[3])),
        })

        decayed_vel = snap.velocity * (TRACKER_DORMANT_VELOCITY_DECAY ** max(0, snap.age))
        self.kf.x[2:4] = decayed_vel.reshape(2, 1)
        self.kf.x[4:6] = 0.0
    
    def get_smoothed_confidence(self):
        """Get temporally smoothed confidence values."""
        if len(self.confidence_history) == 0:
            return self.confidence
        if len(self.confidence_history) == 1:
            return self.confidence_history[0]
        # Average across the history
        stacked = np.stack(list(self.confidence_history))
        return np.mean(stacked, axis=0)
    
    def set_smoothing_depth(self, depth):
        """Update smoothing depth (resizes confidence history)."""
        self.smoothing_depth = max(1, depth)
        # Create new deque with new maxlen, preserving recent values
        old_history = list(self.confidence_history)
        self.confidence_history = deque(maxlen=self.smoothing_depth)
        for conf in old_history[-self.smoothing_depth:]:
            self.confidence_history.append(conf)

    def get_centroid(self):
        """Get current estimated centroid."""
        return self.kf.x[:2].flatten()

    def get_smoothed_centroid(self):
        """Get EMA-smoothed centroid for jitter-free output."""
        return self._smoothed_centroid.copy()

    def reported_bbox(self, clamp_to_yolo_size: bool) -> np.ndarray:
        """Output-only bbox for OSC/preview — NEVER feeds tracking or gating.

        When ``clamp_to_yolo_size`` and this track is NOT being fed by a fresh
        YOLO skeleton this frame (``_frames_since_skeleton > 0`` — i.e.
        motion-bridged, cold-blob-sustained, or coasting through a miss),
        report a box of the last-known YOLO size centered on the smoothed
        centroid (position-from-motion, size-from-YOLO-memory).  This is the
        case-1 size-flicker fix.  Otherwise (fresh YOLO this frame, or clamp
        off) return the raw bbox unchanged.

        ``self.bbox`` is never mutated; it drives the bridge gate (``bbox[3]``)
        and ``MAX_VELOCITY``, so shrinking it regressed drops (the case-1 trap).
        Both inputs (``_last_yolo_wh`` and the smoothed centroid) are in tracker
        space, so the finalize unscale transform applies to the clamped box
        exactly as it does to the raw one.
        """
        if clamp_to_yolo_size and self._frames_since_skeleton > 0:
            w = float(self._last_yolo_wh[0])
            h = float(self._last_yolo_wh[1])
            cx, cy = self.get_smoothed_centroid()
            return np.array([cx - w / 2.0, cy - h / 2.0, w, h],
                            dtype=np.float64)
        return self.bbox.copy()

    def _note_torso(self, keypoints, confidence) -> None:
        sh = [i for i in (5, 6) if confidence[i] >= TRACKER_TORSO_KPT_CONF]
        hp = [i for i in (11, 12) if confidence[i] >= TRACKER_TORSO_KPT_CONF]
        if sh and hp:
            torso = float(np.linalg.norm(keypoints[sh].mean(axis=0) - keypoints[hp].mean(axis=0)))
            if torso > 1.0:
                self._torso_hist.append(torso)

    def own_height(self) -> float | None:
        """This track's own body size as a standing height: the median torso of its recent real skeletons
        x TRACKER_TORSO_TO_HEIGHT, or None before TRACKER_OWN_HEIGHT_MIN_SAMPLES confident torsos."""
        if len(self._torso_hist) < TRACKER_OWN_HEIGHT_MIN_SAMPLES:
            return None
        ts = sorted(self._torso_hist)
        return float(ts[len(ts) // 2]) * TRACKER_TORSO_TO_HEIGHT

    def get_last_known_position(self):
        """Get last measured position (not predicted)."""
        if len(self.history) > 0:
            return self.history[-1]
        return self.get_centroid()
    
    def get_velocity(self):
        """Get current velocity."""
        return self.kf.x[2:4].flatten()
    
    def get_speed(self):
        """Get speed magnitude."""
        return np.linalg.norm(self.get_velocity())

    def get_dominant_vx_direction(self, min_entries=5, min_confidence=0.6):
        """Return the dominant recent x-velocity direction.

        Uses the **older half** of ``_vx_history`` so that any corruption
        from a close-approach or merge zone is excluded.

        Returns:
            +1 (moving right), -1 (moving left), or 0 (unclear/too few data).
        """
        if len(self._vx_history) < min_entries:
            return 0
        # Use the older half of the buffer — least corrupted by merge
        n_old = max(3, len(self._vx_history) // 2)
        old_entries = list(self._vx_history)[:n_old]
        # Filter out near-zero velocities (< 1 px/frame) as noise
        signs = [int(np.sign(v)) for v in old_entries if abs(v) > 1.0]
        if len(signs) < 3:
            return 0
        n_pos = sum(1 for s in signs if s > 0)
        n_neg = sum(1 for s in signs if s < 0)
        total = n_pos + n_neg
        if total == 0:
            return 0
        if n_pos / total >= min_confidence:
            return 1
        if n_neg / total >= min_confidence:
            return -1
        return 0

    def trajectory_cost(self, det_kpts_norm, det_mask, det_aspect):
        """Compute how well a detection matches this track's pose history.

        Compares the detection's normalised skeleton against the last N
        stored skeletons with exponential recency weighting.  Also factors
        in aspect-ratio continuity.

        Returns a cost in the same scale as ``kpt_cost`` (mean per-joint
        pixel distance).  Returns ``None`` if insufficient history.
        """
        if len(self._pose_history) < 3:
            return None

        total_weight = 0.0
        weighted_cost = 0.0

        for i, snap in enumerate(self._pose_history):
            # Exponential recency: newest entry (last) gets highest weight
            age = len(self._pose_history) - 1 - i
            w = 0.7 ** age  # decay factor per frame into the past

            both = det_mask & snap['mask']
            n_both = int(np.sum(both))
            if n_both < 3:
                continue

            diffs = np.linalg.norm(
                det_kpts_norm[both] - snap['kpts_norm'][both], axis=1)
            frame_cost = float(np.mean(diffs))

            # Small aspect-ratio penalty (sudden shape change = likely wrong body)
            ar_diff = abs(det_aspect - snap['aspect'])
            frame_cost += ar_diff * 15.0  # scale to comparable magnitude

            weighted_cost += w * frame_cost
            total_weight += w

        if total_weight < 0.5:
            return None

        return weighted_cost / total_weight

    @property
    def avg_bbox_area(self):
        """Running average of bbox area for anti-merge detection."""
        if len(self.bbox_area_history) == 0:
            return float(self.bbox[2] * self.bbox[3])
        return float(np.mean(self.bbox_area_history))

    @property
    def is_established(self):
        """Whether this track has existed long enough to be reliable."""
        return self.hits >= TRACKER_ESTABLISHED_FRAMES

    @property
    def skeleton_quality(self) -> float:
        """0-1 score of skeleton reliability.

        Shadows typically have few visible keypoints with low confidence.
        Real people have many keypoints with high confidence.
        """
        n_valid = int(np.sum(self.confidence > KEYPOINT_CONFIDENCE))
        mean_conf = float(np.mean(self.confidence[self.confidence > KEYPOINT_CONFIDENCE])) if n_valid > 0 else 0.0
        # Normalize: 17 keypoints max, confidence max ~1.0
        kpt_ratio = min(1.0, n_valid / 10.0)  # 10+ keypoints = full score
        return 0.5 * kpt_ratio + 0.5 * mean_conf

    def get_normalized_skeleton(self):
        """Keypoints translated to centroid-origin for shape comparison.

        Returns (kpts_norm, mask) where kpts_norm is (17,2) with each
        valid keypoint expressed relative to the weighted centroid.
        This makes shape comparison position-independent — critical when
        two dancers overlap spatially but have different poses.
        """
        mask = self.confidence > KEYPOINT_CONFIDENCE
        centroid = self._compute_centroid(self.keypoints, self.confidence)
        kpts_norm = self.keypoints - centroid  # broadcast (17,2) - (2,)
        return kpts_norm, mask


@dataclass
class PendingTrackUpdate:
    """Deferred committed match awaiting post-policy application."""

    trk_idx: int
    det_idx: int
    kpts: np.ndarray
    conf: np.ndarray
    bbox: np.ndarray


@dataclass
class FrameUpdateContext:
    """Frame-scoped tracker state used during one update cycle."""

    merge_frame: bool = False
    pending_updates: list[PendingTrackUpdate] = field(default_factory=list)
    post_update_clamp_indices: set[int] = field(default_factory=set)
    swapped_update_indices: set[int] = field(default_factory=set)
    merge_zone_trk_indices: set[int] = field(default_factory=set)
    n_yolo_detections: int = 0
    n_total_detections: int = 0


@dataclass
class ClosestTrackResult:
    """Nearest-track lookup result for an unmatched detection."""

    min_dist: float
    track: DancerTrack | None
    idx: int | None


class DancerTracker:
    """Multi-dancer tracker with Hungarian assignment."""
    
    def __init__(self):
        self.tracks = []
        self.frame_count = 0
        self.max_age = TRACKER_MAX_AGE
        self.min_hits = TRACKER_MIN_HITS
        self.velocity_weight = TRACKER_VELOCITY_WEIGHT
        # Per-scene switch for the intermittent confirmation path (bug #14),
        # config key `tracker_intermittent_confirm`: it wins where intermittent
        # detection dominates (aerial, very dark).  Default ON since D33
        # (2026-10-08, the dark IR wall); a scene that loses with it (texture /
        # facade duplicates) stores False.
        self.intermittent_confirm = TRACK_WARMUP_INTERMITTENT_ENABLED
        # Frozen-ghost report gate: frames without a real skeleton before the
        # "frozen" speed test applies.  Per-scene config key
        # `tracker_ghost_skeleton_age` (searched by known-N, CONT-1/BUG-4);
        # the default is the shipped constant, so behaviour is unchanged.
        self.ghost_skeleton_age = TRACKER_GHOST_SKELETON_AGE
        # Report cap (bug 12c): at most this many tracks are exposed per
        # frame (top-K by hits).  <=0 disables the cap.  Per-project config
        # key `max_persons`; internal tracks are never capped.
        self.max_persons = MAX_PERSONS
        # Suppressed-track count of the most recent frame — the app's health
        # tick reads this to surface "more people than max_persons visible".
        self.last_over_cap = 0
        # Per-track emit/hide reason of the most recent frame (EMIT_*), CONT-10.
        self.last_emit_reasons: dict[int, str] = {}
        # Centroids of the tracks matched in the current frame, captured just
        # before the motion bridge (occluded-duplicate warm-up guard).
        self._bridge_matched_positions: list[np.ndarray] = []
        # Master switch for the three post-hoc swap correctors (§3a, Phase 2
        # ⑧).  Default off: corpus-measured net harm (they false-fire on
        # aerial/erratic motion and suppress the real track).  Per-scene
        # config key `tracker_swap_correctors` re-enables for shows with
        # sustained two-dancer contact.
        self.swap_correctors = TRACKER_SWAP_CORRECTORS
        self._smoothing_depth = 1  # Temporal confidence smoothing depth
        self._person_height_px = 150  # updated via set_person_height()
        self._body_height_px = None   # the height itself when the reach floor raised the gates (set_person_height)
        self._sep_distance = None     # distance_threshold at that height: the separation gates (_sep_gate)
        self._reach_new_track = None  # the creation gate at the floor: a detection near her UNFED track (_get_creation_gate)
        self.own_height_gates = TRACKER_OWN_HEIGHT_GATES   # config key tracker_own_height_gates

        # Scale-dependent thresholds — all derived from person_height_px.
        # Call set_person_height() to update; the master dial in config.py
        # is PERSON_HEIGHT_PX.  TRACKER_DISTANCE_THRESHOLD is only used as
        # the initial fallback before the app callback fires.
        self.distance_threshold = max(50, int(TRACKER_DISTANCE_THRESHOLD * 0.33))
        self.new_track_min_distance = max(20, int(TRACKER_DISTANCE_THRESHOLD * 0.33))
        self.duplicate_distance = max(10, int(TRACKER_DISTANCE_THRESHOLD * 0.17))

        # Dormant pool for re-ID after occlusion
        self._dormant: list[DormantSnapshot] = []
        self.dormant_max_age = TRACKER_DORMANT_MAX_AGE

        # Pairwise distance history for separation memory (Phase 2+4)
        self._pair_distances: dict[tuple[int, int], deque] = {}
        # Takeover-merge pair memory (ROADMAP §4.2 Phase 2 ②): lifetime
        # co-fed frame count (both tracks skeleton-fed the same frame) and
        # the rolling qualifying-frame window, per established pair.
        self._pair_cofed: dict[tuple[int, int], int] = {}
        # Frames both tracks of a pair had a real YOLO skeleton (tape and cold blobs excluded): the streak
        # merge's veto (TRACKER_DUP_STREAK_COFED_VETO).  Pairs it already spared, logged once (MERGE_VETO).
        self._pair_cofed_skel: dict[tuple[int, int], int] = {}
        self._streak_vetoed: set = set()
        self._dup_takeover_hist: dict[tuple[int, int], deque] = {}
        self._separation_penalty_weight = TRACKER_SEPARATION_PENALTY_WEIGHT
        self._velocity_prediction_influence = TRACKER_VELOCITY_PREDICTION_INFLUENCE

        # Frame dimensions for edge-exit detection (content area bounds)
        self._content_left: int = 0     # left edge of actual image content
        self._content_right: int = 0    # right edge of actual image content

        # Cascade suppression window (Phase 1c+)
        # After CASCADE_OCCLUSION_SWAP fires for an established track,
        # that track is suppressed from Pass 1 for N frames so the
        # tentative track retains priority and doesn't starve.
        self._cascade_suppressed: dict[int, int] = {}  # track_id → frames left

        # Merge direction swap cooldown (Phase 1d)
        # After MERGE_DIRECTION_SWAP fires for a pair, suppress it for
        # N frames to prevent oscillation (swap ↔ re-swap cycles).
        self._merge_swap_cooldown: dict[tuple[int, int], int] = {}  # (id_lo, id_hi) → frames left

        # Structured event logger (Phase 0)
        self.logger = TrackingLogger(
            enabled=TRACKER_EVENT_LOG_ENABLED,
            filepath=TRACKER_EVENT_LOG_FILE,
            max_entries=TRACKER_EVENT_LOG_MAX_ENTRIES,
            flush_interval=TRACKER_EVENT_LOG_FLUSH_INTERVAL,
            segment_bytes=int(TRACKER_EVENT_LOG_SEGMENT_MB * 1024 * 1024),
            max_segments=TRACKER_EVENT_LOG_MAX_SEGMENTS,
        )

        # Tracking mode — YOLO_FIRST (default) or MOTION_FIRST
        self.tracking_mode: TrackingMode = TRACKING_MODE
        # Motion-first synthetic blob persistence memory.
        self._motion_blob_cells: dict[tuple[int, int], int] = {}
        self._motion_bridge_sensitivity: float = MOTION_BRIDGE_SENSITIVITY

    # ------------------------------------------------------------------
    # Person-height master dial
    # ------------------------------------------------------------------
    def set_person_height(self, height_px: int, min_reach: int = 0):
        """Derive all scale-dependent thresholds from expected person height.

        This is the **single knob** that adjusts tracker behaviour for
        capture distance.  Ratios are configured in config.py:

        * distance_threshold      = height × TRACKER_MATCH_GATE_RATIO
        * new_track_min_distance  = height × TRACKER_NEW_TRACK_GATE_RATIO
        * duplicate_distance      = height × TRACKER_DUPLICATE_GATE_RATIO

        ``min_reach`` (tracker px; 0 = none): the association reach floor
        (the project key ``reach_floor_px`` at the network's scale).  Only the
        REACHES scale with max(height, min_reach): how far one body may land
        from its own track between two processed frames (the match gate and
        what derives from it: displacement, dynamic threshold, close accept,
        the motion bridge), the cold blobs' persistence cells (a moving body
        crosses them; each blob stays its own detection) and the creation
        gate beside a track nothing fed this frame (``_get_creation_gate``).
        The SEPARATION gates -- « two bodies this close are one » -- keep
        the height itself (``_body_height_px``): the creation gate beside a
        track fed this frame, the duplicate drop, the duplicate and takeover
        merges, the shadow kill, the resurrection gate, the cold-blob overlap
        gate around a YOLO body (around a tape it is a reach: the tape sits
        on her hem), the frozen-ghost speed (review of t-077: at 75 px a floored
        merge gate absorbed a second dancer 0.5 heights away; at her height
        the cells and the creation gate lost a lone dancer on 7/12).
        """
        self._body_height_px = None
        self._sep_distance = None
        self._reach_new_track = None
        if min_reach and height_px < min_reach:
            self._body_height_px = max(1, height_px)
            height_px = int(min_reach)
        self._person_height_px = max(1, height_px)
        # Floor clamps are proportional so they never dominate the ratios
        floor = max(5, height_px // 10)  # 10 % of person height
        self.distance_threshold = max(floor, int(height_px * TRACKER_MATCH_GATE_RATIO))
        body = self._body_height_px or self._person_height_px
        bfloor = max(5, body // 10)
        if self._body_height_px is not None:
            self._sep_distance = max(bfloor, int(body * TRACKER_MATCH_GATE_RATIO))
            self._reach_new_track = max(floor // 2, int(height_px * TRACKER_NEW_TRACK_GATE_RATIO))
        self.new_track_min_distance = max(bfloor // 2, int(body * TRACKER_NEW_TRACK_GATE_RATIO))
        self.duplicate_distance = max(bfloor // 5, int(body * TRACKER_DUPLICATE_GATE_RATIO))

    def _sep_height(self) -> float:
        """The height the separation gates scale with: the measured one (= the person height without a floor)."""
        return float(self._body_height_px or self._person_height_px)

    def _sep_gate(self) -> float:
        """``distance_threshold`` at the measured height, for the separation gates (= distance_threshold
        whenever the reach floor is not raising it)."""
        return float(self.distance_threshold if self._sep_distance is None else self._sep_distance)

    def get_person_height(self) -> int:
        """Return current person height in pixels."""
        return self._person_height_px

    def set_tracking_mode(self, mode: TrackingMode):
        """Switch between YOLO-first and Motion-first detection priority."""
        if mode == self.tracking_mode:
            return
        self.tracking_mode = mode
        if mode == TrackingMode.MOTION_FIRST:
            self.min_hits = MOTION_FIRST_MIN_HITS
            self.max_age = MOTION_FIRST_BRIDGE_MAX_FRAMES
        else:
            self.min_hits = TRACKER_MIN_HITS
            self.max_age = TRACKER_MAX_AGE
        self.logger.log("TRACKING_MODE_CHANGE", {
            "mode": mode.value,
            "min_hits": self.min_hits,
            "max_age": self.max_age,
        })

    def set_motion_bridge_sensitivity(self, sensitivity: float):
        """Set how permissive motion-only track recovery should be."""
        self._motion_bridge_sensitivity = max(0.0, min(1.0, float(sensitivity)))

    def _bridge_gate_sensitivity_mult(self) -> float:
        return 1.0 + 0.85 * self._motion_bridge_sensitivity

    def _bridge_local_min_motion_ratio(self) -> float:
        return max(0.003, MOTION_BRIDGE_LOCAL_MIN_FG_RATIO * (1.0 - 0.75 * self._motion_bridge_sensitivity))

    def _bridge_presence_min_motion_ratio(self) -> float:
        return max(0.002, MOTION_BRIDGE_LOCAL_MIN_FG_RATIO * (0.65 - 0.45 * self._motion_bridge_sensitivity))

    def _bridge_local_expand_per_miss(self) -> float:
        return MOTION_BRIDGE_LOCAL_EXPAND_PER_MISS * (1.0 + 1.4 * self._motion_bridge_sensitivity)

    def _bridge_local_max_expansion(self) -> float:
        return MOTION_BRIDGE_LOCAL_MAX_EXPANSION + 1.5 * self._motion_bridge_sensitivity

    def _bridge_local_min_hits(self) -> int:
        if self._motion_bridge_sensitivity >= 0.85:
            return 1
        if self._motion_bridge_sensitivity >= 0.40:
            return 2
        return 4

    def set_frame_dimensions(self, width: int, pad_x: int = 0):
        """Store content-area boundaries for edge-exit detection.

        Called every frame from the pipeline so that changes in input
        resolution or YOLO ``imgsz`` take effect immediately.

        Args:
            width:  Total frame width in the coordinate space the
                    tracker operates in (``imgsz`` for the GPU path,
                    ``original_w`` for the CPU path).
            pad_x:  Horizontal letterbox padding on the left side.
                    Content area spans ``[pad_x, width - pad_x]``.
                    Zero for the CPU path (no letterbox).
        """
        self._content_left = pad_x
        self._content_right = width - pad_x

    def _is_near_edge(self, x: float) -> bool:
        """Return True if x-coordinate is inside the left or right edge zone."""
        content_width = self._content_right - self._content_left
        if content_width <= 0:
            return True  # unknown frame size → assume edge (safe default)
        edge_px = content_width * TRACKER_EDGE_ZONE_RATIO
        return (x < self._content_left + edge_px
                or x > self._content_right - edge_px)
    
    @property
    def smoothing_depth(self):
        return self._smoothing_depth
    
    @smoothing_depth.setter
    def smoothing_depth(self, value):
        """Set smoothing depth and update all existing tracks."""
        self._smoothing_depth = max(1, value)
        for track in self.tracks:
            track.set_smoothing_depth(self._smoothing_depth)
    
    def reset(self):
        """Reset all tracks, dormant pool, and separation memory."""
        self.tracks = []
        self._dormant = []
        self._pair_distances = {}
        self._pair_cofed = {}
        self._pair_cofed_skel = {}
        self._streak_vetoed = set()
        self._dup_takeover_hist = {}
        self._motion_blob_cells = {}
        self._merge_swap_cooldown = {}
        self.frame_count = 0
        self.last_over_cap = 0
        self.last_emit_reasons = {}
        DancerTrack._id_counter = 0
        self.logger.reset()
    
    def _compute_centroid(self, keypoints, confidence, bbox):
        """Compute centroid from keypoints or bbox."""
        mask = confidence > KEYPOINT_CONFIDENCE
        if np.any(mask):
            weights = confidence[mask]
            points = keypoints[mask]
            return np.average(points, axis=0, weights=weights)
        return np.array([bbox[0] + bbox[2]/2, bbox[1] + bbox[3]/2])

    def _is_detection_in_crowded_zone(self, det_centroid: np.ndarray,
                                      tracks, close_dist: float) -> bool:
        """Whether a detection lies near multiple tracks."""
        n_nearby_tracks = sum(
            1 for track in tracks
            if np.linalg.norm(det_centroid - track.get_centroid()) < close_dist
        )
        return n_nearby_tracks >= 2

    def _mahalanobis_gate_allows(self, det_idx: int,
                                 det_centroid: np.ndarray,
                                 track: DancerTrack) -> bool:
        """Check whether a detection passes Mahalanobis gating for a track."""
        if TRACKER_MAHALANOBIS_GATE <= 0:
            return True

        innov = det_centroid - track.kf.x[:2].flatten()
        R_gate = np.eye(2) * TRACKER_MAHALANOBIS_GATE_NOISE
        S = track.kf.P[:2, :2] + R_gate
        try:
            S_inv = np.linalg.inv(S)
            maha_sq = float(innov @ S_inv @ innov)
        except np.linalg.LinAlgError:
            maha_sq = 0.0

        # Widen gate for bridged tracks — their Kalman state is
        # approximate and we want YOLO to recapture them easily.
        effective_gate = TRACKER_MAHALANOBIS_GATE
        if track.bridge_frames > 0:
            effective_gate *= 3.0

        if maha_sq <= effective_gate:
            return True

        self.logger.log("MAHALANOBIS_GATE", {
            "det": det_idx,
            "track_id": track.track_id,
            "chi2": round(maha_sq, 1),
            "gate": effective_gate,
            "dist_px": round(float(np.linalg.norm(innov)), 1),
        })
        return False

    def _compute_position_cost(self, det_centroid: np.ndarray,
                               track: DancerTrack) -> tuple[float, np.ndarray, np.ndarray]:
        """Compute blended position cost and return supporting state."""
        predicted_pos = track.get_centroid()
        last_known_pos = track.get_last_known_position()
        velocity = track.get_velocity()

        velocity_adjusted = predicted_pos + velocity * self.velocity_weight
        dist_pred = np.linalg.norm(det_centroid - predicted_pos)
        dist_vel = np.linalg.norm(det_centroid - velocity_adjusted)
        dist_last = np.linalg.norm(det_centroid - last_known_pos)
        vpi = self._velocity_prediction_influence
        w_pred = 0.4 + 0.2 * vpi
        w_vel = 0.2 + 0.2 * vpi
        w_last = 0.4 - 0.4 * vpi
        pos_cost = w_pred * dist_pred + w_vel * dist_vel + w_last * dist_last
        return float(pos_cost), last_known_pos, velocity

    def _compute_keypoint_cost(self, det_kpts_norm, mask_det,
                               track: DancerTrack) -> tuple[float, int]:
        """Compute normalized skeleton mismatch cost and visible-joint count."""
        kpt_cost = 0.0
        mask_trk = track.confidence > KEYPOINT_CONFIDENCE
        both = mask_det & mask_trk
        n_both = int(np.sum(both))
        if n_both >= 3:
            trk_kpts_norm, _ = track.get_normalized_skeleton()
            diffs = np.linalg.norm(
                det_kpts_norm[both] - trk_kpts_norm[both], axis=1)
            kpt_cost = float(np.mean(diffs))
        return kpt_cost, n_both

    def _compute_separation_penalty(self, det_centroid: np.ndarray,
                                    track: DancerTrack, tracks,
                                    centroid_cache: dict | None = None) -> float:
        """Penalty for assigning a detection near a historically separate track pair."""
        sep_penalty = 0.0
        for other_track in tracks:
            if other_track is track:
                continue
            pair_key = self._pair_key(track.track_id, other_track.track_id)
            if pair_key not in self._pair_distances:
                continue
            hist = self._pair_distances[pair_key]
            if len(hist) < 5:
                continue
            avg_sep = float(np.mean(hist))
            if avg_sep < self.distance_threshold * 0.5:
                continue
            if centroid_cache is not None:
                other_pos = centroid_cache[other_track.track_id]
            else:
                other_pos = other_track.get_centroid()
            dist_to_other = np.linalg.norm(det_centroid - other_pos)
            if dist_to_other < avg_sep * 0.6:
                penalty = ((avg_sep - dist_to_other)
                           * self._separation_penalty_weight)
                if track.is_established and other_track.is_established:
                    penalty *= TRACKER_ESTABLISHED_SEP_BOOST
                sep_penalty = max(sep_penalty, penalty)
        return float(sep_penalty)

    def _compute_direction_penalty(self, det_centroid: np.ndarray,
                                   last_known_pos: np.ndarray,
                                   velocity: np.ndarray,
                                   track: DancerTrack,
                                   is_crowded: bool) -> float:
        """Penalty for implausible direction reversals in crowded zones."""
        if not (is_crowded and track.is_established):
            return 0.0

        implied_vel = det_centroid - last_known_pos
        implied_speed = np.linalg.norm(implied_vel)
        curr_speed = np.linalg.norm(velocity)
        if not (curr_speed > self.distance_threshold * 0.05
                and implied_speed > self.distance_threshold * 0.05):
            return 0.0

        cos_sim = float(np.dot(velocity, implied_vel) / (curr_speed * implied_speed))
        if cos_sim < 0:
            return abs(cos_sim) * self.distance_threshold * 2.0
        if cos_sim < 0.5:
            return (0.5 - cos_sim) * self.distance_threshold * 0.5
        return 0.0

    def _compute_iou_cost(self, det_bbox, track: DancerTrack) -> float:
        """IoU cost between detection bbox and track's velocity-predicted bbox."""
        tx, ty, tw, th = track.bbox
        vx, vy = track.get_velocity()
        pred_bbox = (tx + vx, ty + vy, tw, th)

        dx, dy, dw, dh = det_bbox
        # Convert to (x1, y1, x2, y2)
        px1, py1, px2, py2 = pred_bbox[0], pred_bbox[1], pred_bbox[0] + pred_bbox[2], pred_bbox[1] + pred_bbox[3]
        dx1, dy1, dx2, dy2 = dx, dy, dx + dw, dy + dh
        ix1 = max(px1, dx1)
        iy1 = max(py1, dy1)
        ix2 = min(px2, dx2)
        iy2 = min(py2, dy2)
        if ix2 <= ix1 or iy2 <= iy1:
            return 1.0
        intersection = (ix2 - ix1) * (iy2 - iy1)
        union = tw * th + dw * dh - intersection
        iou = intersection / union if union > 0 else 0.0
        return 1.0 - iou

    def _combine_assignment_cost(self, pos_cost: float, kpt_cost: float,
                                 size_cost: float, iou_cost: float,
                                 traj_cost,
                                 is_crowded: bool, n_both: int) -> float:
        """Blend position, pose, size, IoU, and trajectory into one assignment cost."""
        iw = TRACKER_CLOSE_IOU_WEIGHT if is_crowded else TRACKER_IOU_WEIGHT

        if is_crowded:
            if n_both >= 5:
                if traj_cost is not None:
                    tw = TRACKER_TRAJECTORY_WEIGHT
                    rem = 1.0 - tw - iw
                    pw = TRACKER_CLOSE_POS_WEIGHT * rem / (1.0 - iw)
                    kw = TRACKER_CLOSE_KPT_WEIGHT * rem / (1.0 - iw)
                    sw = TRACKER_CLOSE_SIZE_WEIGHT * rem / (1.0 - iw)
                    return (pw * pos_cost
                            + kw * kpt_cost
                            + sw * size_cost
                            + iw * iou_cost
                            + tw * traj_cost)
                rem = 1.0 - iw
                return (TRACKER_CLOSE_POS_WEIGHT * rem * pos_cost
                        + TRACKER_CLOSE_KPT_WEIGHT * rem * kpt_cost
                        + TRACKER_CLOSE_SIZE_WEIGHT * rem * size_cost
                        + iw * iou_cost)
            if n_both >= 3:
                rem = 1.0 - iw
                base_cost = (0.25 * rem * pos_cost + 0.50 * rem * kpt_cost
                             + 0.25 * rem * size_cost + iw * iou_cost)
                if traj_cost is not None:
                    base_cost = 0.6 * base_cost + 0.4 * traj_cost
                return base_cost * 1.3
            return ((0.85 * pos_cost + 0.15 * size_cost) * (1.0 - iw)
                    + iw * iou_cost) * 1.5

        if n_both >= 3:
            rem = 1.0 - iw
            return (0.40 * rem * pos_cost + 0.45 * rem * kpt_cost
                    + 0.15 * rem * size_cost + iw * iou_cost)
        rem = 1.0 - iw
        return 0.85 * rem * pos_cost + 0.15 * rem * size_cost + iw * iou_cost

    def _track_height(self, track: DancerTrack) -> float:
        """The height this track's re-association gates scale with: the global person height, or the
        track's own size once it is established and the global height is clearly too big for it
        (> TRACKER_OWN_HEIGHT_TRIGGER x; TRACKER_OWN_HEIGHT_GATES)."""
        h = float(self._person_height_px)
        if self.own_height_gates and track.is_established:
            own = track.own_height()
            if own is not None and own * TRACKER_OWN_HEIGHT_TRIGGER < h:
                h = own
        return h

    def _track_match_gate(self, track: DancerTrack) -> float:
        """``distance_threshold`` for this track (see _track_height); the global one otherwise."""
        if not self.own_height_gates:
            return float(self.distance_threshold)
        h = self._track_height(track)
        if h >= self._person_height_px:
            return float(self.distance_threshold)
        floor = max(5, int(h) // 10)
        return float(max(floor, int(h * TRACKER_MATCH_GATE_RATIO)))

    def _forced_update_allowed(self, track: DancerTrack, dist: float) -> bool:
        """A forced / fallback update must not override this track's displacement gate when its gates are
        own-height scaled (own size < the global height): a large forced innovation sends the Kalman
        velocity off and the tight gates cannot bring the track back (s4 34.2 s, gamma 1.0: a false person
        0.77 heights from the dancer, rejected by the gate, then forced onto the track -- lost for 13 s)."""
        if not (self.own_height_gates and track.is_established
                and track.time_since_update <= 1 and TRACKER_MAX_DISPLACEMENT_RATIO > 0):
            return True
        if self._track_height(track) >= self._person_height_px:
            return True
        return dist <= self._track_match_gate(track) * TRACKER_MAX_DISPLACEMENT_RATIO

    def _compute_dynamic_match_threshold(self, track: DancerTrack) -> float:
        """Dynamic acceptance threshold for a candidate detection-track match."""
        gate = self._track_match_gate(track)
        track_speed = track.get_speed()
        time_bonus = min(
            track.time_since_update * gate * 0.04,
            gate * 0.3,
        )
        return float(gate + track_speed * 1.0 + time_bonus)

    def _is_suspicious_merge_candidate(self, track: DancerTrack, bbox,
                                       det_centroid: np.ndarray) -> bool:
        """Whether a matched detection should be rejected as a merged body."""
        if not (track.is_established and len(track.bbox_area_history) >= 5):
            return False
        det_area = bbox[2] * bbox[3]
        if det_area <= track.avg_bbox_area * TRACKER_MERGE_SIZE_RATIO:
            return False

        close_dist = self.distance_threshold * TRACKER_CLOSE_PROXIMITY_RATIO
        nearby = sum(
            1 for other_track in self.tracks
            if np.linalg.norm(det_centroid - other_track.get_centroid()) < close_dist
        )
        if nearby < 2:
            return False

        self.logger.log("ANTI_MERGE", {
            "track_id": track.track_id,
            "det_area": round(det_area),
            "avg_area": round(track.avg_bbox_area),
            "ratio": TRACKER_MERGE_SIZE_RATIO,
        })
        if TRACKER_DEBUG:
            print(f"[TRACKER] Anti-merge rejected: "
                  f"det_area={det_area:.0f} > "
                  f"{TRACKER_MERGE_SIZE_RATIO}x "
                  f"avg={track.avg_bbox_area:.0f}")
        return True
    
    def _compute_cost_matrix(self, detections, tracks):
        """Compute assignment cost matrix.
        
        Cost blends four signals to disambiguate when centroids alone
        are ambiguous (= ID-swap scenario):
        
        1. **Position cost** — weighted blend of distances to predicted,
           velocity-adjusted, and last-known positions.
        2. **Keypoint-shape cost** — mean distance between **centroid-
           normalised** co-visible keypoints (position-independent body
           shape comparison).
        3. **Bbox-size cost** — absolute height difference.
        4. **Separation penalty** — discourages cross-matching bodies
           that have historically been far apart (known-separate).
        
        When a detection is near multiple tracks (close-dancing), the
        cost weights shift to favour skeleton shape over position,
        because position is ambiguous but body shape differs.
        """
        if len(detections) == 0 or len(tracks) == 0:
            return np.empty((len(detections), len(tracks)))
        
        cost_matrix = np.zeros((len(detections), len(tracks)))
        close_dist = self.distance_threshold * TRACKER_CLOSE_PROXIMITY_RATIO

        # Pre-compute track centroids once to avoid redundant calls in
        # _is_detection_in_crowded_zone and _compute_separation_penalty.
        centroid_cache = {t.track_id: t.get_centroid() for t in tracks}
        centroid_arr = np.array([centroid_cache[t.track_id] for t in tracks])  # (T, 2)
        
        for d, (kpts, conf, bbox) in enumerate(detections):
            det_centroid = self._compute_centroid(kpts, conf, bbox)
            det_height = bbox[3]  # bbox (x, y, w, h)
            
            # Pre-compute detection's normalised skeleton
            mask_det = conf > KEYPOINT_CONFIDENCE
            det_centroid_kpt = det_centroid  # already weighted centroid
            det_kpts_norm = kpts - det_centroid_kpt  # (17,2) relative
            
            # Vectorised crowded-zone test (replaces per-track loop)
            dists_to_tracks = np.linalg.norm(centroid_arr - det_centroid, axis=1)
            is_crowded = int(np.sum(dists_to_tracks < close_dist)) >= 2
            
            for t, track in enumerate(tracks):
                if not self._mahalanobis_gate_allows(d, det_centroid, track):
                    cost_matrix[d, t] = 1e6
                    continue

                # Displacement gate: for recently-matched established
                # tracks, cap the per-frame displacement from last
                # measured position.  Prevents skeleton-weighted cost
                # from masking a bad centroid jump (→ ID swap).
                if (TRACKER_MAX_DISPLACEMENT_RATIO > 0
                        and track.is_established
                        and track.time_since_update <= 1):
                    max_disp = (self._track_match_gate(track)
                                * TRACKER_MAX_DISPLACEMENT_RATIO)
                    raw_disp = float(np.linalg.norm(
                        det_centroid - track.get_last_known_position()))
                    if raw_disp > max_disp:
                        cost_matrix[d, t] = 1e6
                        self.logger.log("DISPLACEMENT_GATE", {
                            "det": d,
                            "track_id": track.track_id,
                            "raw_disp": round(raw_disp, 1),
                            "gate": round(max_disp, 1),
                        })
                        continue

                pos_cost, last_known_pos, velocity = self._compute_position_cost(
                    det_centroid, track)
                kpt_cost, n_both = self._compute_keypoint_cost(
                    det_kpts_norm, mask_det, track)
                
                # --- 3. Bbox-size cost ---
                trk_height = track.bbox[3]
                size_cost = abs(det_height - trk_height)
                
                sep_penalty = self._compute_separation_penalty(
                    det_centroid, track, tracks, centroid_cache)
                dir_penalty = self._compute_direction_penalty(
                    det_centroid, last_known_pos, velocity, track, is_crowded)
                
                # --- IoU cost ---
                iou_cost = self._compute_iou_cost(bbox, track)

                # --- Combined cost with adaptive weights ---
                # Phase 2: trajectory cost (pose history match)
                traj_cost = None
                if is_crowded and len(track._pose_history) >= 3:
                    det_aspect = float(bbox[2]) / max(1.0, float(bbox[3]))
                    traj_cost = track.trajectory_cost(
                        det_kpts_norm, mask_det, det_aspect)

                base_cost = self._combine_assignment_cost(
                    pos_cost, kpt_cost, size_cost, iou_cost, traj_cost,
                    is_crowded, n_both)
                
                cost_matrix[d, t] = base_cost + sep_penalty + dir_penalty
        
        return cost_matrix

    # ------------------------------------------------------------------
    # Post-cascade occlusion swap (Phase 1c)
    # ------------------------------------------------------------------
    def _check_occlusion_cascade_swaps(self, detections, frame_ctx,
                                        matched_det, matched_trk,
                                        matched_pairs_log):
        """Swap assignments when an exiting established track steals a
        detection from a nearby tentative track during a detection merger.

        **Pattern detected** (confirmed at frame 366, slot 6):
        An established track E is exiting while a tentative track T is
        stationary nearby.  YOLO merges them into one detection.  Pass 1
        gives the det to E (established-first priority).  T gets nothing
        and slowly dies → ID swap.

        **Fix**: after both cascade passes, check if any unmatched tentative
        track T is near a detection that an established track E claimed.
        If E is moving significantly faster than T (exiting behaviour) and
        both are in close proximity, swap: give the det to T, un-assign E.
        E will age out normally (it was leaving anyway).
        """
        if len(detections) >= len(self.tracks):
            return  # No detection dropout → no merger → nothing to swap

        close_dist = self.distance_threshold * TRACKER_CLOSE_PROXIMITY_RATIO

        # Find unmatched tentative tracks
        unmatched_tent = [
            idx for idx, t in enumerate(self.tracks)
            if idx not in matched_trk and not t.is_established
        ]
        if not unmatched_tent:
            return

        # Collect established matches from pending_updates
        est_matches = [
            (upd_i, update.trk_idx, update.det_idx)
            for upd_i, update in enumerate(frame_ctx.pending_updates)
            if self.tracks[update.trk_idx].is_established
        ]
        if not est_matches:
            return

        swaps_to_apply = []  # (tent_trk_idx, upd_i, est_trk_idx, det_idx)
        claimed_pending = set()

        for tent_idx in unmatched_tent:
            tent_track = self.tracks[tent_idx]
            tent_pos = tent_track.get_centroid()
            tent_speed = tent_track.get_speed()

            best_swap = None
            best_closeness = float('inf')

            for upd_i, est_trk_idx, det_idx in est_matches:
                if upd_i in claimed_pending:
                    continue

                est_track = self.tracks[est_trk_idx]
                est_pos = est_track.get_centroid()
                est_speed = est_track.get_speed()

                # Criterion 1: est and tent are in close proximity (overlapping)
                if np.linalg.norm(est_pos - tent_pos) > close_dist:
                    continue

                # Criterion 2: est is moving significantly faster than tent
                # (passing through / exiting)
                if est_speed < tent_speed * 1.5 + 3.0:
                    continue

                # Criterion 3: tentative track is near the claimed detection
                det_centroid = self._compute_centroid(*detections[det_idx])
                tent_det_dist = float(np.linalg.norm(tent_pos - det_centroid))
                if tent_det_dist > close_dist:
                    continue

                if tent_det_dist < best_closeness:
                    best_closeness = tent_det_dist
                    best_swap = (upd_i, est_trk_idx, det_idx)

            if best_swap is not None:
                swaps_to_apply.append((tent_idx, *best_swap))
                claimed_pending.add(best_swap[0])

        # Apply swaps
        for tent_idx, upd_i, est_trk_idx, det_idx in swaps_to_apply:
            tent_track = self.tracks[tent_idx]
            est_track = self.tracks[est_trk_idx]
            kpts, conf, bbox = detections[det_idx]

            # Register the established track for cascade suppression
            self._cascade_suppressed[est_track.track_id] = TRACKER_CASCADE_SUPPRESSION_FRAMES

            self.logger.log("CASCADE_OCCLUSION_SWAP", {
                "from_est_id": est_track.track_id,
                "to_tent_id": tent_track.track_id,
                "det": det_idx,
                "est_speed": round(est_track.get_speed(), 1),
                "tent_speed": round(tent_track.get_speed(), 1),
                "suppression_frames": TRACKER_CASCADE_SUPPRESSION_FRAMES,
            })
            if TRACKER_DEBUG:
                print(f"[TRACKER] Cascade occlusion swap: det {det_idx} "
                      f"from est #{est_track.track_id} "
                      f"(speed={est_track.get_speed():.1f}) "
                      f"→ tent #{tent_track.track_id} "
                      f"(speed={tent_track.get_speed():.1f})")

            # Swap the pending update: tentative gets the detection
            frame_ctx.pending_updates[upd_i] = PendingTrackUpdate(
                trk_idx=tent_idx,
                det_idx=det_idx,
                kpts=kpts,
                conf=conf,
                bbox=bbox,
            )

            # Mark tentative for post-update velocity clamp (applied after
            # deferred .update() so the clamp isn't undone by Kalman gain).
            frame_ctx.post_update_clamp_indices.add(tent_idx)

            # Mark this pending_update slot so 2-opt won't undo the swap.
            frame_ctx.swapped_update_indices.add(upd_i)

            # Update matched sets
            matched_trk.discard(est_trk_idx)
            matched_trk.add(tent_idx)

            # Update log entries
            matched_pairs_log[:] = [
                p for p in matched_pairs_log
                if not (p["track_id"] == est_track.track_id
                        and p["det"] == det_idx)
            ]
            det_centroid = self._compute_centroid(kpts, conf, bbox)
            tent_dist = float(np.linalg.norm(
                tent_track.get_centroid() - det_centroid))
            matched_pairs_log.append({
                "det": det_idx,
                "track_id": tent_track.track_id,
                "cost": round(tent_dist * 0.4, 1),  # approx pos_cost
            })

    # ------------------------------------------------------------------
    # Post-merge direction swap (Phase 1d)
    # ------------------------------------------------------------------
    def _check_merge_direction_swaps(self, detections, frame_ctx,
                                      matched_det, matched_trk,
                                      matched_pairs_log):
        """Swap assignments when tracks emerge from a merge on the wrong side.

        **Pattern detected** (confirmed at frames 297-305, slot 6):
        Two established tracks A (going LEFT) and B (going RIGHT) converge
        and merge into a single YOLO detection.  B grabs the merged
        detection; A goes OCCLUDED.  A's Kalman prediction drifts
        rightward (constant-acceleration model).  When they separate,
        A matches the RIGHT detection (B's body) and B matches the LEFT
        detection (A's body) → silent ID swap.

        **Fix**: After cascade passes, check pairs of tracks in
        pending_updates.  If at least one was occluded (merge exit), they
        have opposite dominant velocity directions, their matched
        detections are close (just separated), and the assignment is
        direction-reversed, swap them back.
        """
        if len(frame_ctx.pending_updates) < 2:
            return

        close_dist = self.distance_threshold * TRACKER_CLOSE_PROXIMITY_RATIO

        swaps = []
        used = set()

        for i in range(len(frame_ctx.pending_updates)):
            if i in used:
                continue
            update_i = frame_ctx.pending_updates[i]
            trk_i = update_i.trk_idx
            det_i = update_i.det_idx
            kpts_i = update_i.kpts
            conf_i = update_i.conf
            bbox_i = update_i.bbox
            track_i = self.tracks[trk_i]
            dir_i = track_i.get_dominant_vx_direction()
            if dir_i == 0:
                continue
            det_pos_i = self._compute_centroid(kpts_i, conf_i, bbox_i)

            for j in range(i + 1, len(frame_ctx.pending_updates)):
                if j in used:
                    continue
                update_j = frame_ctx.pending_updates[j]
                trk_j = update_j.trk_idx
                det_j = update_j.det_idx
                kpts_j = update_j.kpts
                conf_j = update_j.conf
                bbox_j = update_j.bbox
                track_j = self.tracks[trk_j]

                # Criterion 1: shared recent merge or occlusion context
                if not self._tracks_share_recent_merge_context(track_i, track_j):
                    continue

                # Criterion 0: not on cooldown from a recent swap
                pair_key = (min(track_i.track_id, track_j.track_id),
                            max(track_i.track_id, track_j.track_id))
                if pair_key in self._merge_swap_cooldown:
                    continue

                dir_j = track_j.get_dominant_vx_direction()
                if dir_j == 0:
                    continue

                # Criterion 2: opposite dominant velocity directions
                if dir_i == dir_j:
                    continue

                det_pos_j = self._compute_centroid(kpts_j, conf_j, bbox_j)

                # Criterion 3: detections are close (just separated from merge)
                det_gap = abs(det_pos_i[0] - det_pos_j[0])
                if det_gap > close_dist:
                    continue

                # Criterion 4: assignment is direction-reversed
                # LEFT-going track should match the LEFT detection, etc.
                if det_pos_i[0] < det_pos_j[0]:
                    # det_i is LEFT, det_j is RIGHT
                    left_dir, right_dir = dir_i, dir_j
                else:
                    left_dir, right_dir = dir_j, dir_i

                # Reversed = LEFT det assigned to RIGHT-going track (+1)
                #            AND RIGHT det assigned to LEFT-going track (-1)
                if left_dir == +1 and right_dir == -1:
                    swaps.append((i, j))
                    used.add(i)
                    used.add(j)
                    break

        # Apply swaps
        for i, j in swaps:
            update_i = frame_ctx.pending_updates[i]
            update_j = frame_ctx.pending_updates[j]
            trk_i, det_i, kpts_i, conf_i, bbox_i = (
                update_i.trk_idx, update_i.det_idx, update_i.kpts,
                update_i.conf, update_i.bbox)
            trk_j, det_j, kpts_j, conf_j, bbox_j = (
                update_j.trk_idx, update_j.det_idx, update_j.kpts,
                update_j.conf, update_j.bbox)
            track_i = self.tracks[trk_i]
            track_j = self.tracks[trk_j]

            # Swap: track i gets detection j, track j gets detection i
            frame_ctx.pending_updates[i] = PendingTrackUpdate(
                trk_idx=trk_i,
                det_idx=det_j,
                kpts=kpts_j,
                conf=conf_j,
                bbox=bbox_j,
            )
            frame_ctx.pending_updates[j] = PendingTrackUpdate(
                trk_idx=trk_j,
                det_idx=det_i,
                kpts=kpts_i,
                conf=conf_i,
                bbox=bbox_i,
            )

            # Mark both for post-update velocity clamp (applied after
            # deferred .update() so the clamp isn't undone by Kalman gain).
            frame_ctx.post_update_clamp_indices.add(trk_i)
            frame_ctx.post_update_clamp_indices.add(trk_j)

            # Mark these pending_update slots so 2-opt won't undo the swap.
            frame_ctx.swapped_update_indices.add(i)
            frame_ctx.swapped_update_indices.add(j)

            self.logger.log("MERGE_DIRECTION_SWAP", {
                "track_a_id": track_i.track_id,
                "track_b_id": track_j.track_id,
                "dir_a": int(track_i.get_dominant_vx_direction()),
                "dir_b": int(track_j.get_dominant_vx_direction()),
                "merge_episode_a": track_i._merge_episode_id,
                "merge_episode_b": track_j._merge_episode_id,
            })

            # Cooldown: suppress this pair from re-swapping for N frames
            swap_pair_key = (min(track_i.track_id, track_j.track_id),
                             max(track_i.track_id, track_j.track_id))
            self._merge_swap_cooldown[swap_pair_key] = TRACKER_MERGE_SWAP_COOLDOWN_FRAMES
            if TRACKER_DEBUG:
                print(f"[TRACKER] Merge direction swap: "
                      f"#{track_i.track_id} (dir={track_i.get_dominant_vx_direction():+d}) "
                      f"↔ #{track_j.track_id} (dir={track_j.get_dominant_vx_direction():+d})")

            # Update matched_pairs_log
            matched_pairs_log[:] = [
                p for p in matched_pairs_log
                if p["track_id"] not in (track_i.track_id, track_j.track_id)
            ]
            matched_pairs_log.append({
                "det": det_j, "track_id": track_i.track_id, "cost": -1.0,
            })
            matched_pairs_log.append({
                "det": det_i, "track_id": track_j.track_id, "cost": -1.0,
            })

    # ------------------------------------------------------------------
    # Post-assignment 2-opt swap detector (Phase 2.3)
    # ------------------------------------------------------------------
    def _compute_single_pair_cost(self, detection, track) -> float:
        """Compute full assignment cost for one (detection, track) pair.

        Mirrors the logic in ``_compute_cost_matrix`` for a single cell.
        Returns 1e6 when the Mahalanobis gate blocks the pair.
        """
        kpts, conf, bbox = detection
        det_centroid = self._compute_centroid(kpts, conf, bbox)
        det_height = bbox[3]

        if not self._mahalanobis_gate_allows(-1, det_centroid, track):
            return 1e6

        # Displacement gate (mirrors _compute_cost_matrix)
        if (TRACKER_MAX_DISPLACEMENT_RATIO > 0
                and track.is_established
                and track.time_since_update <= 1):
            max_disp = (self._track_match_gate(track)
                        * TRACKER_MAX_DISPLACEMENT_RATIO)
            raw_disp = float(np.linalg.norm(
                det_centroid - track.get_last_known_position()))
            if raw_disp > max_disp:
                return 1e6

        mask_det = conf > KEYPOINT_CONFIDENCE
        det_kpts_norm = kpts - det_centroid

        close_dist = self.distance_threshold * TRACKER_CLOSE_PROXIMITY_RATIO
        is_crowded = self._is_detection_in_crowded_zone(
            det_centroid, self.tracks, close_dist)

        pos_cost, last_known_pos, velocity = self._compute_position_cost(
            det_centroid, track)
        kpt_cost, n_both = self._compute_keypoint_cost(
            det_kpts_norm, mask_det, track)
        size_cost = abs(det_height - track.bbox[3])
        sep_penalty = self._compute_separation_penalty(
            det_centroid, track, self.tracks)
        dir_penalty = self._compute_direction_penalty(
            det_centroid, last_known_pos, velocity, track, is_crowded)
        iou_cost = self._compute_iou_cost(bbox, track)

        traj_cost = None
        if is_crowded and len(track._pose_history) >= 3:
            det_aspect = float(bbox[2]) / max(1.0, float(bbox[3]))
            traj_cost = track.trajectory_cost(
                det_kpts_norm, mask_det, det_aspect)

        base_cost = self._combine_assignment_cost(
            pos_cost, kpt_cost, size_cost, iou_cost, traj_cost,
            is_crowded, n_both)
        return base_cost + sep_penalty + dir_penalty

    def _check_two_opt_swaps(self, detections, frame_ctx,
                             matched_det, matched_trk,
                             matched_pairs_log):
        """Swap nearby matched pairs when doing so reduces total cost.

        For every pair of pending updates (i, j) whose tracks are within
        ``close_dist``, compute the current and swapped total cost.  If
        the swap saves at least ``TRACKER_TWO_OPT_MIN_GAIN`` (relative),
        apply it.  This is the classic 2-opt local-search improvement
        over the Hungarian global assignment.
        """
        if len(frame_ctx.pending_updates) < 2:
            return

        close_dist = self.distance_threshold * TRACKER_CLOSE_PROXIMITY_RATIO
        swaps = []   # (i, j) indices into pending_updates
        used = set(frame_ctx.swapped_update_indices)  # skip MDS/cascade swaps

        for i in range(len(frame_ctx.pending_updates)):
            if i in used:
                continue
            upd_i = frame_ctx.pending_updates[i]
            track_i = self.tracks[upd_i.trk_idx]
            pos_i = track_i.get_centroid()

            best_swap = None
            best_gain = TRACKER_TWO_OPT_MIN_GAIN  # minimum bar

            for j in range(i + 1, len(frame_ctx.pending_updates)):
                if j in used:
                    continue
                upd_j = frame_ctx.pending_updates[j]
                track_j = self.tracks[upd_j.trk_idx]
                pos_j = track_j.get_centroid()

                # Only consider nearby pairs
                if np.linalg.norm(pos_i - pos_j) > close_dist:
                    continue

                det_i = detections[upd_i.det_idx]
                det_j = detections[upd_j.det_idx]

                # Current assignment cost
                cost_curr = (self._compute_single_pair_cost(det_i, track_i)
                             + self._compute_single_pair_cost(det_j, track_j))
                # Swapped assignment cost
                cost_swap = (self._compute_single_pair_cost(det_j, track_i)
                             + self._compute_single_pair_cost(det_i, track_j))

                if cost_curr <= 0:
                    continue
                gain = (cost_curr - cost_swap) / cost_curr
                if gain > best_gain:
                    best_gain = gain
                    best_swap = (j, cost_curr, cost_swap)

            if best_swap is not None:
                j, cost_curr, cost_swap = best_swap
                swaps.append((i, j, cost_curr, cost_swap))
                used.add(i)
                used.add(j)

        # Apply swaps
        for i, j, cost_curr, cost_swap in swaps:
            upd_i = frame_ctx.pending_updates[i]
            upd_j = frame_ctx.pending_updates[j]
            track_i = self.tracks[upd_i.trk_idx]
            track_j = self.tracks[upd_j.trk_idx]

            frame_ctx.pending_updates[i] = PendingTrackUpdate(
                trk_idx=upd_i.trk_idx,
                det_idx=upd_j.det_idx,
                kpts=upd_j.kpts,
                conf=upd_j.conf,
                bbox=upd_j.bbox,
            )
            frame_ctx.pending_updates[j] = PendingTrackUpdate(
                trk_idx=upd_j.trk_idx,
                det_idx=upd_i.det_idx,
                kpts=upd_i.kpts,
                conf=upd_i.conf,
                bbox=upd_i.bbox,
            )

            frame_ctx.post_update_clamp_indices.add(upd_i.trk_idx)
            frame_ctx.post_update_clamp_indices.add(upd_j.trk_idx)

            self.logger.log("TWO_OPT_SWAP", {
                "track_a_id": track_i.track_id,
                "track_b_id": track_j.track_id,
                "cost_before": round(cost_curr, 1),
                "cost_after": round(cost_swap, 1),
                "gain_pct": round((cost_curr - cost_swap) / cost_curr * 100, 1),
            })
            if TRACKER_DEBUG:
                print(f"[TRACKER] 2-opt swap: "
                      f"#{track_i.track_id} ↔ #{track_j.track_id}  "
                      f"cost {cost_curr:.1f} → {cost_swap:.1f}")

            # Update matched_pairs_log
            matched_pairs_log[:] = [
                p for p in matched_pairs_log
                if p["track_id"] not in (track_i.track_id, track_j.track_id)
            ]
            matched_pairs_log.append({
                "det": upd_j.det_idx, "track_id": track_i.track_id,
                "cost": round(cost_swap / 2, 1),
            })
            matched_pairs_log.append({
                "det": upd_i.det_idx, "track_id": track_j.track_id,
                "cost": round(cost_swap / 2, 1),
            })

    # ------------------------------------------------------------------
    # Assignment pass (used by cascaded matching)
    # ------------------------------------------------------------------
    def _run_assignment_pass(self, detections, det_indices, trk_indices,
                             matched_det, matched_trk, matched_pairs_log,
                             frame_ctx: FrameUpdateContext | None = None,
                             defer_updates: bool = False):
        """Run one pass of Hungarian assignment on detection/track subsets.

        Computes the cost matrix for the given subsets, runs
        ``linear_sum_assignment``, applies threshold + anti-merge checks,
        and updates the matched sets in-place.

        Args:
            detections:       Full detection list (indexed by det_indices).
            det_indices:      List of detection indices to consider.
            trk_indices:      List of self.tracks indices to consider.
            matched_det:      Set[int] — already-matched detection indices
                              (updated in-place).
            matched_trk:      Set[int] — already-matched track indices
                              (updated in-place).
            matched_pairs_log: List — (det, track_id, cost) triples for
                              the FRAME_SUMMARY event (updated in-place).
            frame_ctx:       Optional frame-scoped update context.
            defer_updates:   When True, store committed updates in the
                              frame context instead of applying them
                              immediately. This allows post-cascade swap
                              checks before Kalman state changes.
        """
        if not det_indices or not trk_indices:
            return

        subset_tracks = [self.tracks[i] for i in trk_indices]
        subset_dets = [detections[d] for d in det_indices]

        cost_matrix = self._compute_cost_matrix(subset_dets, subset_tracks)
        if cost_matrix.size == 0:
            return

        # Sanitize: NaN / inf entries crash linear_sum_assignment
        if not np.all(np.isfinite(cost_matrix)):
            cost_matrix = np.nan_to_num(
                cost_matrix, nan=1e6, posinf=1e6, neginf=1e6
            )

        row_idx, col_idx = linear_sum_assignment(cost_matrix)

        for row, col in zip(row_idx, col_idx):
            actual_det = det_indices[row]
            actual_trk = trk_indices[col]
            track = self.tracks[actual_trk]
            dynamic_thresh = self._compute_dynamic_match_threshold(track)
            close_accept_dist = self._track_height(track) * TRACKER_CLOSE_ACCEPT_RATIO
            cost_val = round(float(cost_matrix[row, col]), 1)

            # Compute raw centroid distance for close-acceptance check
            kpts, conf, bbox = detections[actual_det]
            det_centroid = self._compute_centroid(kpts, conf, bbox)
            raw_dist = float(np.linalg.norm(
                det_centroid - track.get_last_known_position()))

            # #t-076: the same costume tape the track carries (the marker detector linked it): accepted past
            # the gate -- a turn shows another piece of tape, the cluster's centroid jumps 100-200 px.
            same_tape = (isinstance(conf, MarkerTag) and conf.cluster >= 0
                         and conf.cluster == getattr(track, "_marker_cluster", -1)
                         and raw_dist <= float(getattr(conf, "reach", math.inf)))
            # Accept if cost < threshold OR track is physically very close
            if cost_val < dynamic_thresh or raw_dist < close_accept_dist or same_tape:
                if self._is_suspicious_merge_candidate(track, bbox, det_centroid):
                    matched_det.add(actual_det)
                    continue

                was_close_accept = cost_val >= dynamic_thresh
                self._commit_match(
                    trk_idx=actual_trk,
                    det_idx=actual_det,
                    kpts=kpts,
                    conf=conf,
                    bbox=bbox,
                    matched_det=matched_det,
                    matched_trk=matched_trk,
                    matched_pairs_log=matched_pairs_log,
                    frame_ctx=frame_ctx,
                    defer_update=defer_updates,
                    cost_val=cost_val,
                    log_event="CLOSE_ACCEPT" if was_close_accept else "MATCH",
                    log_data={
                        "threshold": round(dynamic_thresh, 1),
                        "is_established": track.is_established,
                        "raw_dist": round(raw_dist, 1),
                    },
                )
            else:
                self.logger.log("MATCH_REJECTED", {
                    "det": actual_det,
                    "track_id": track.track_id,
                    "cost": cost_val,
                    "threshold": round(dynamic_thresh, 1),
                    "raw_dist": round(raw_dist, 1),
                    "time_since_update": track.time_since_update,
                })
                if TRACKER_DEBUG:
                    print(f"[TRACKER] Match rejected: "
                          f"cost={cost_matrix[row, col]:.1f} > "
                          f"thresh={dynamic_thresh:.1f} "
                          f"dist={raw_dist:.1f} "
                          f"(t_miss={track.time_since_update})")

    def _commit_match(self, trk_idx, det_idx, kpts, conf, bbox,
                      matched_det, matched_trk, matched_pairs_log,
                      frame_ctx: FrameUpdateContext | None = None,
                      defer_update: bool = False, cost_val=None,
                      log_event="MATCH", log_data=None):
        """Commit a detection→track assignment through one shared path."""
        track = self.tracks[trk_idx]

        matched_det.add(det_idx)
        matched_trk.add(trk_idx)

        if defer_update:
            if frame_ctx is None:
                raise ValueError("frame_ctx is required when defer_update=True")
            frame_ctx.pending_updates.append(PendingTrackUpdate(
                trk_idx=trk_idx,
                det_idx=det_idx,
                kpts=kpts,
                conf=conf,
                bbox=bbox,
            ))
        else:
            self._apply_track_update(trk_idx, kpts, conf, bbox, frame_ctx)

        event_data = {
            "det": det_idx,
            "track_id": track.track_id,
        }
        if cost_val is not None:
            event_data["cost"] = cost_val
        if log_data:
            event_data.update(log_data)
        self.logger.log(log_event, event_data)

        matched_pairs_log.append({
            "det": det_idx,
            "track_id": track.track_id,
            "cost": cost_val if cost_val is not None else -1.0,
        })

    def _apply_track_update(self, trk_idx, kpts, conf, bbox,
                            frame_ctx: FrameUpdateContext | None):
        """Apply an accepted match and stamp per-track merge metadata.

        Only tracks whose detection centroid is close to another matched
        track's detection get merge context.  This prevents far-apart
        tracks from receiving spurious merge stamps when the frame-level
        ``merge_frame`` flag fires due to an unrelated missing detection.
        """
        track = self.tracks[trk_idx]
        in_merge_zone = (
            frame_ctx is not None
            and frame_ctx.merge_frame
            and trk_idx in frame_ctx.merge_zone_trk_indices
        )
        # Source-weighted measurement (P3 Stage 3b): a motion-blob synthetic
        # detection (all-zero keypoint confidence) localises less precisely than
        # a YOLO skeleton, so trust it less (inflated Kalman R).
        is_motion_source = not np.any(conf)
        noise_mult = MOTION_MEASUREMENT_NOISE_MULT if is_motion_source else 1.0
        track.update(kpts, conf, bbox, merge_frame=in_merge_zone,
                     measurement_noise_mult=noise_mult)
        track.note_match_event(self.frame_count, merge_frame=in_merge_zone)

    def _tracks_share_recent_merge_context(self, track_a: DancerTrack,
                                           track_b: DancerTrack) -> bool:
        """Check whether two tracks likely emerged from the same recent merge.

        Require at least one track to have an actual merge frame (not just
        occlusion) to avoid false positives from generic detection misses.
        """
        window = max(4, min(TRACKER_POSE_HISTORY_DEPTH, 6))

        merge_a = track_a._last_merge_frame
        merge_b = track_b._last_merge_frame

        # At least one track must have actual merge context (not just
        # occlusion) — a true merge means YOLO fused two bodies.
        has_merge_a = merge_a >= 0 and (self.frame_count - merge_a) <= window
        has_merge_b = merge_b >= 0 and (self.frame_count - merge_b) <= window
        if not has_merge_a and not has_merge_b:
            return False

        # The non-merge track must at least have recent occlusion context.
        if not track_a.has_recent_merge_context(self.frame_count, window):
            return False
        if not track_b.has_recent_merge_context(self.frame_count, window):
            return False

        # Both have merge frames → require temporal correlation
        # AND at least one must have been recently occluded.
        # Without occlusion, neither track was hidden during a merge;
        # they just happened to receive merge_frame stamps from an
        # unrelated detection dropout.
        if has_merge_a and has_merge_b:
            if abs(merge_a - merge_b) > window:
                return False
            occ_a = track_a._last_occluded_frame
            occ_b = track_b._last_occluded_frame
            recent_occ_a = occ_a >= 0 and (self.frame_count - occ_a) <= window
            recent_occ_b = occ_b >= 0 and (self.frame_count - occ_b) <= window
            return recent_occ_a or recent_occ_b

        # One merge + one occlusion → require occlusion is temporally close
        # to the merge (the occluded track was the one that lost detection).
        merge_frame = merge_a if has_merge_a else merge_b
        other = track_b if has_merge_a else track_a
        occ = other._last_occluded_frame
        if occ >= 0:
            return abs(merge_frame - occ) <= window

        return False

    # ------------------------------------------------------------------
    # Dormant pool re-identification
    # ------------------------------------------------------------------
    def _try_resurrect(self, keypoints, confidence, bbox, det_centroid,
                       frame_ctx: FrameUpdateContext) -> 'DancerTrack | None':
        """Check the dormant pool for a matching snapshot.

        Criteria (AND logic):
        1. Position: detection centroid within gate of the dormant
           snapshot's **velocity-projected** position.  Gate is widened
           for recently-dormant or previously-occluded tracks.
        2. Size: bbox height within 40 % of the snapshot's bbox height.
        3. Shape (when >= 3 co-visible keypoints): mean keypoint distance
           < gate * 0.5.

        A resurrected track gets ``hits`` back (at least ``min_hits``).  Its
        warm-up integral is restored to the confirmation threshold **only if
        the id had been emitted before** (``snap.was_reported``): the consumer
        already knows that id, so it reappears on the resurrect frame instead
        of re-warming for ~14 frames.  A never-emitted snapshot (typically a
        scenery ghost) restarts from the fresh-track warm-up like any new id
        (CONT-1 / BUG-1; restoring blindly re-emits ghosts, ids 25 -> 29 on
        the hangar aerial take).

        Returns:
            A resurrected ``DancerTrack`` or ``None``.
        """
        if not self._dormant:
            return None

        det_height = float(bbox[3])
        best_idx = None
        best_score = float('inf')

        for i, snap in enumerate(self._dormant):
            # Never resurrect ghost-expired tracks — they were noise.
            if snap.was_ghost:
                continue

            # Don't resurrect tracks that barely existed — they were
            # likely spurious detections, not real dancers.
            if snap.hits < 3:
                continue

            # --- Position gate (velocity-projected) ---
            projected = snap.projected_position()
            dist = np.linalg.norm(det_centroid - projected)

            # Widen gate for recently-dormant or occluded tracks:
            base_gate = self._sep_gate()       # separation: another dancer's id is not taken from afar
            multiplier = 1.0
            if snap.age < 30:
                multiplier += 0.5
            if snap.was_occluded:
                multiplier += 0.5
            if not snap.exited_from_edge:
                multiplier += (TRACKER_CENTER_EXIT_RESURRECT_BOOST - 1.0)
            
            # Cap maximum distance expansion so they don't jump across the entire stage
            gate = base_gate * min(multiplier, 2.5)

            if dist > gate:
                continue
                
            # Prevent edge entrants from instantly stealing tracks that disappeared in the center
            is_edge_det = self._is_near_edge(float(det_centroid[0]))
            if not snap.exited_from_edge and is_edge_det:
                # If they walked to the edge while occluded, allow it, but require MUCH stricter distance.
                if dist > base_gate:
                    continue

            # --- Size gate ---
            # Center-exited/occluded: wider tolerance (body may look
            # different after partial occlusion)
            if snap.bbox_height > 0:
                if not snap.exited_from_edge or snap.was_occluded:
                    size_lo, size_hi = 0.5, 1.5  # ±50 %
                else:
                    size_lo, size_hi = 0.6, 1.4  # ±40 %
                height_ratio = det_height / snap.bbox_height
                if height_ratio < size_lo or height_ratio > size_hi:
                    continue

            # --- Keypoint-shape gate ---
            # IMPORTANT: Shape check MUST use the base_gate, not the expanded projection gate!
            # The expanded gate is only to catch rapid position drift. Shape must remain heavily 
            # restricted to prevent identity theft by differently-posed dancers.
            kpt_gate_thresh = base_gate * (0.8 if not snap.exited_from_edge else 0.5)
            
            mask_det = confidence > KEYPOINT_CONFIDENCE
            mask_snap = snap.confidence > KEYPOINT_CONFIDENCE
            both = mask_det & mask_snap
            n_both = int(np.sum(both))
            if n_both >= 3:
                kpt_dist = float(np.mean(
                    np.linalg.norm(keypoints[both] - snap.keypoints[both], axis=1)
                ))
                if kpt_dist > kpt_gate_thresh:
                    continue
                score = 0.5 * dist + 0.5 * kpt_dist
            else:
                score = dist

            # Prefer center-exited dormants (they're almost certainly
            # still in frame and just occluded) — halve the score
            if not snap.exited_from_edge:
                score *= 0.5

            if score < best_score:
                best_score = score
                best_idx = i

        if best_idx is None:
            return None

        snap = self._dormant.pop(best_idx)

        # Create fresh track with the new detection data but the OLD id.
        # Temporarily set the class counter back so the constructor uses
        # the dormant ID directly, avoiding wasted ID numbers.
        saved_counter = DancerTrack._id_counter
        DancerTrack._id_counter = snap.track_id - 1
        new_track = DancerTrack(keypoints, confidence, bbox, self.smoothing_depth)
        # Restore counter — only advance past old value if needed
        DancerTrack._id_counter = max(saved_counter, new_track.track_id)
        new_track.restore_continuity(snap)
        new_track.note_match_event(self.frame_count, merge_frame=False)
        new_track.hits = max(self.min_hits, snap.hits)
        if snap.was_reported:
            # Previously emitted id: confirmed again on this frame (BUG-1).
            new_track._warmup_score = max(new_track._warmup_score,
                                          TRACK_WARMUP_THRESHOLD)
            new_track._ever_reported = True

        self.logger.log("RESURRECT", {
            "track_id": snap.track_id,
            "dormant_age": snap.age,
            "score": round(best_score, 1),
            "was_occluded": snap.was_occluded,
            "edge_exit": snap.exited_from_edge,
            "was_reported": snap.was_reported,
        })
        if TRACKER_DEBUG:
            print(f"[TRACKER] Resurrected track #{snap.track_id} from dormant "
                  f"(dormant_age={snap.age}, score={best_score:.1f}, "
                  f"occluded={snap.was_occluded}, "
                  f"edge_exit={snap.exited_from_edge})")

        return new_track

    def update(self, detections, frame_number: int | None = None,
               motion_detector=None, motion_blobs=None):
        """
        Update tracker with new detections.
        
        Args:
            detections: List of (keypoints, confidence, bbox) tuples
            frame_number: External frame number (from overlay) so that
                log entries match the frame shown on screen.  When None,
                the tracker increments its own counter (legacy path).
            motion_detector: Optional MotionDetector (already fed this
                frame).  detect() is called lazily — only when there
                are unmatched active tracks that could be bridged.
            motion_blobs: Pre-detected motion blobs (MOTION_FIRST mode).
                When provided, blobs not overlapping YOLO detections
                are promoted to synthetic detections for the matcher.
        
        Returns:
            List of DancerTrack objects for confirmed tracks
        """
        frame_ctx = self._begin_frame_update(frame_number)

        # Fuse cold-detection motion blobs as synthetic detections (P3 Stage 3b:
        # always on, no mode toggle).  Blobs are pre-gated by the pipeline
        # (frame-diff motion + exclusion), so only real moving dancers YOLO
        # missed become candidates.
        n_yolo = len(detections)
        if motion_blobs:
            detections = self._fuse_motion_blobs(detections, motion_blobs)
        frame_ctx.n_yolo_detections = n_yolo
        frame_ctx.n_total_detections = len(detections)

        self._predict_tracks_for_frame(detections, frame_ctx)

        matched_det = set()
        matched_trk = set()
        matched_pairs_log = []

        self._run_matching_phase(
            detections,
            matched_det,
            matched_trk,
            matched_pairs_log,
            frame_ctx,
        )
        self._resolve_unmatched_detections(
            detections,
            matched_det,
            matched_trk,
            matched_pairs_log,
            frame_ctx,
        )
        if (MOTION_BRIDGE_ENABLED or self.tracking_mode == TrackingMode.MOTION_FIRST) and motion_detector is not None:
            self._lazy_bridge_with_motion(motion_detector, matched_trk)
        self._apply_occlusion_aging(matched_trk, frame_ctx)
        self._finalize_track_lifecycle()

        confirmed = self._collect_confirmed_tracks()
        self._log_frame_summary(detections, matched_pairs_log, confirmed)
        return confirmed

    def _begin_frame_update(self, frame_number: int | None = None):
        """Prepare frame counters and suppression state for a new update."""
        if frame_number is not None:
            self.frame_count = frame_number
        else:
            self.frame_count += 1
        self.logger.set_frame(self.frame_count)

        # Tick down cascade suppression counters
        expired_sup = [tid for tid, ttl in self._cascade_suppressed.items()
                       if ttl <= 1]
        for tid in expired_sup:
            del self._cascade_suppressed[tid]
        for tid in list(self._cascade_suppressed):
            self._cascade_suppressed[tid] -= 1
        # Also remove stale entries for tracks no longer active
        active_ids = {t.track_id for t in self.tracks}
        stale_sup = [tid for tid in self._cascade_suppressed
                     if tid not in active_ids]
        for tid in stale_sup:
            del self._cascade_suppressed[tid]
        if self._cascade_suppressed:
            self.logger.log("CASCADE_SUPPRESSED", {
                "suppressed": {tid: ttl for tid, ttl in self._cascade_suppressed.items()},
            })

        # Tick down merge-direction-swap cooldown
        expired_msc = [k for k, ttl in self._merge_swap_cooldown.items()
                       if ttl <= 1]
        for k in expired_msc:
            del self._merge_swap_cooldown[k]
        for k in list(self._merge_swap_cooldown):
            self._merge_swap_cooldown[k] -= 1

        return FrameUpdateContext()

    def _predict_tracks_for_frame(self, detections, frame_ctx: FrameUpdateContext):
        """Run track prediction and compute frame-scoped merge state."""
        # Predict
        for track in self.tracks:
            track.predict()

        # Merge-frame detection: fewer detections than active established
        # tracks means YOLO merged bodies → skip pose history recording.
        # Only count established tracks that were matched recently — ghost
        # tracks (from wind/trees/artefacts) must not inflate the count,
        # otherwise merge_frame fires almost every frame and all tracks
        # accumulate spurious merge context.
        active_established = sum(
            1 for t in self.tracks
            if t.is_established and t.time_since_update <= 1
        )
        frame_ctx.merge_frame = len(detections) < active_established

    def _run_matching_phase(self, detections, matched_det, matched_trk,
                            matched_pairs_log, frame_ctx: FrameUpdateContext):
        """Run the primary track↔detection assignment phase."""
        all_det_indices = list(range(len(detections)))

        # Match — cascaded assignment (Phase 1)
        # Pass 1: established tracks get first pick of all detections.
        # Pass 2: tentative tracks match remaining detections.
        # This prevents a newly-spawned tentative track from stealing a
        # detection that belongs to an established dancer.
        # matched_pairs_log is emitted in FRAME_SUMMARY.

        if TRACKER_CASCADED_MATCHING:
            # Defer .update() calls so we can run the occlusion swap
            # check before committing Kalman state changes.
            # --- Pass 1: established tracks ---
            # Exclude tracks under cascade suppression — they lost a
            # swap and should not steal the detection back in Pass 1.
            est_indices = [i for i, t in enumerate(self.tracks)
                           if t.is_established
                           and t.track_id not in self._cascade_suppressed]
            self._run_assignment_pass(
                detections, all_det_indices, est_indices,
                matched_det, matched_trk, matched_pairs_log,
                frame_ctx=frame_ctx, defer_updates=True)

            # --- Pass 2: tentative tracks + suppressed established ---
            # Suppressed established tracks participate in Pass 2 alongside
            # tentative tracks so they can still match if detections remain.
            tent_indices = [i for i, t in enumerate(self.tracks)
                            if (not t.is_established
                                or t.track_id in self._cascade_suppressed)
                            and i not in matched_trk]
            remaining_dets = [d for d in all_det_indices
                              if d not in matched_det]
            self._run_assignment_pass(
                detections, remaining_dets, tent_indices,
                matched_det, matched_trk, matched_pairs_log,
                frame_ctx=frame_ctx, defer_updates=True)

            # --- Post-hoc swap correctors (off by default, §3a / ⑧) ---
            if self.swap_correctors:
                self._check_occlusion_cascade_swaps(
                    detections, frame_ctx,
                    matched_det, matched_trk, matched_pairs_log)
                self._check_merge_direction_swaps(
                    detections, frame_ctx,
                    matched_det, matched_trk, matched_pairs_log)
                self._check_two_opt_swaps(
                    detections, frame_ctx,
                    matched_det, matched_trk, matched_pairs_log)

            # Compute per-track merge zones: only tracks whose
            # detection is close to another matched detection OR to
            # a recently-occluded track should get merge context.
            # This prevents far-apart tracks from being tagged as
            # merge participants when the missing detection is
            # unrelated (ghost / artefact).
            if frame_ctx.merge_frame:
                merge_dist = self.distance_threshold * TRACKER_CLOSE_PROXIMITY_RATIO
                centroids = []
                for upd in frame_ctx.pending_updates:
                    centroids.append(
                        (upd.trk_idx,
                         self._compute_centroid(upd.kpts, upd.conf, upd.bbox))
                    )
                # Check proximity among pending updates
                for ai, (trk_a, cen_a) in enumerate(centroids):
                    for bi in range(ai + 1, len(centroids)):
                        trk_b, cen_b = centroids[bi]
                        if abs(cen_a[0] - cen_b[0]) <= merge_dist:
                            frame_ctx.merge_zone_trk_indices.add(trk_a)
                            frame_ctx.merge_zone_trk_indices.add(trk_b)
                # Also include tracks near a recently-occluded track's
                # last position — handles genuine merges where the
                # occluded partner has no pending_update.
                occ_centroids = []
                for ti, t in enumerate(self.tracks):
                    if t.time_since_update > 0 and t._occluded:
                        occ_centroids.append(t.get_centroid())
                if occ_centroids:
                    for trk_idx, cen in centroids:
                        for occ_cen in occ_centroids:
                            if abs(cen[0] - occ_cen[0]) <= merge_dist:
                                frame_ctx.merge_zone_trk_indices.add(trk_idx)
                                break

            # Apply all deferred updates
            for update in frame_ctx.pending_updates:
                self._apply_track_update(
                    update.trk_idx,
                    update.kpts,
                    update.conf,
                    update.bbox,
                    frame_ctx,
                )

            # Clamp velocity & acceleration on swapped tracks AFTER the
            # Kalman update.  If done before, the Kalman gain recomputes
            # velocity from the innovation (predicted vs measured) and
            # undoes the clamp.
            for trk_idx in frame_ctx.post_update_clamp_indices:
                self.tracks[trk_idx].kf.x[2:] = 0.0
        else:
            # Single-pass matching (legacy behaviour)
            self._run_assignment_pass(
                detections, all_det_indices,
                list(range(len(self.tracks))),
                matched_det, matched_trk, matched_pairs_log,
                frame_ctx=frame_ctx)

    def _resolve_unmatched_detections(self, detections, matched_det,
                                      matched_trk, matched_pairs_log,
                                      frame_ctx: FrameUpdateContext):
        """Handle unmatched detections via create/resurrect/late-match rules."""
        # Create new tracks — use separate, tighter gate for new-track
        # creation vs. matching so two close dancers can coexist.
        for d, (kpts, conf, bbox) in enumerate(detections):
            if d not in matched_det:
                det_centroid = self._compute_centroid(kpts, conf, bbox)

                closest = self._find_closest_track(det_centroid)

                # Gate 1: far enough from every track → new person (or resurrect)
                # Center detections need a tighter gate to avoid ghost splits
                creation_gate, is_edge_det = self._get_creation_gate(
                    det_centroid, closest.track,
                    near_fed=closest.idx in matched_trk and not self._her_own_tape(conf, closest.track)
                    and not self._her_body_by_her_tape(conf, closest.track))
                if closest.min_dist > creation_gate:
                    resurrected = self._try_resurrect(
                        kpts, conf, bbox, det_centroid, frame_ctx)
                    if resurrected is not None:
                        self.tracks.append(resurrected)
                    else:
                        self._create_new_track(
                            kpts, conf, bbox, det_centroid,
                            closest.min_dist, creation_gate, is_edge_det, frame_ctx)
                    continue

                if (closest.track is not None
                        and closest.idx is not None
                        and closest.idx not in matched_trk
                        and self._try_force_update_unmatched_detection(
                            det_idx=d,
                            kpts=kpts,
                            conf=conf,
                            bbox=bbox,
                            det_centroid=det_centroid,
                            closest=closest,
                            matched_det=matched_det,
                            matched_trk=matched_trk,
                            matched_pairs_log=matched_pairs_log,
                            frame_ctx=frame_ctx)):
                    continue

                if closest.track is not None and closest.min_dist < self.duplicate_distance:
                    # Very close to an already-matched track → duplicate, drop
                    self.logger.log("DUPLICATE_IGNORED", {
                        "near_track_id": closest.track.track_id,
                        "dist": round(closest.min_dist, 1),
                    })
                    if TRACKER_DEBUG:
                        print(f"[TRACKER] Ignoring duplicate near track "
                              f"#{closest.track.track_id}: dist={closest.min_dist:.1f}")
                    continue

                if not self._try_fallback_update_unmatched_detection(
                        det_idx=d,
                        kpts=kpts,
                        conf=conf,
                        bbox=bbox,
                        det_centroid=det_centroid,
                        closest=closest,
                        matched_det=matched_det,
                        matched_trk=matched_trk,
                        matched_pairs_log=matched_pairs_log,
                        frame_ctx=frame_ctx):
                    self.logger.log("AMBIGUOUS_IGNORED", {
                        "near_track_id": closest.track.track_id if closest.track else None,
                        "dist": round(closest.min_dist, 1),
                    })
                    if TRACKER_DEBUG:
                        print(f"[TRACKER] Ignoring ambiguous det near track "
                              f"#{closest.track.track_id if closest.track else 'None'}: dist={closest.min_dist:.1f}")

    @staticmethod
    def _her_own_tape(conf, track) -> bool:
        """A tape detection carrying the cluster ``track`` carried within TRACKER_TAPE_MEMORY_FRAMES: her own
        tape (t-077 review) -- beside her track the creation gate is a reach for it, as beside an unfed track."""
        return (track is not None and isinstance(conf, MarkerTag) and int(conf.cluster) >= 0
                and getattr(track, "_tape_cluster", -1) == int(conf.cluster)
                and getattr(track, "_frames_since_tape", 1 << 30) <= TRACKER_TAPE_MEMORY_FRAMES)

    @staticmethod
    def _her_body_by_her_tape(conf, track) -> bool:
        """A cold blob (no skeleton, no tape) beside a track her tape alone fed this frame: that track sits on the
        tape, on her hem, and the blob is her body a reach above it (t-077 review: 7/12 lundi0712262 s3, markers on,
        her body's blob 0.5 heights from her tape started a second track that later cost her 2 frames).  A second
        dancer in costume carries her own tape (another cluster: ``_her_own_tape`` is False for it)."""
        return (track is not None and getattr(track, "_feed_src", None) == FEED_MARKER
                and _feed_source_of(conf) == FEED_SYNTHETIC)

    def _find_closest_track(self, det_centroid: np.ndarray) -> ClosestTrackResult:
        """Return the active track whose last known position is nearest a detection."""
        min_dist = float('inf')
        closest_track = None
        closest_track_idx = None
        for idx, track in enumerate(self.tracks):
            last_pos = track.get_last_known_position()
            dist = float(np.linalg.norm(det_centroid - last_pos))
            if dist < min_dist:
                min_dist = dist
                closest_track = track
                closest_track_idx = idx
        return ClosestTrackResult(min_dist=min_dist,
                                  track=closest_track,
                                  idx=closest_track_idx)

    def _select_force_update_target(self, det_centroid: np.ndarray,
                                    matched_trk, closest: ClosestTrackResult):
        """Prefer an unmatched occluded track over the nearest unmatched track."""
        if closest.track is None or closest.idx is None:
            return None, None

        best_unmatched = closest.track
        best_unmatched_idx = closest.idx
        for idx, track in enumerate(self.tracks):
            if idx in matched_trk:
                continue
            dist = float(np.linalg.norm(det_centroid - track.get_last_known_position()))
            if (dist < self.distance_threshold
                    and track._occluded
                    and not best_unmatched._occluded):
                best_unmatched = track
                best_unmatched_idx = idx
        return best_unmatched, best_unmatched_idx

    def _try_force_update_unmatched_detection(self, det_idx: int, kpts, conf, bbox,
                                              det_centroid: np.ndarray,
                                              closest: ClosestTrackResult,
                                              matched_det, matched_trk,
                                              matched_pairs_log,
                                              frame_ctx: FrameUpdateContext) -> bool:
        """Try the preferred unmatched-track force-update path."""
        best_unmatched, best_unmatched_idx = self._select_force_update_target(
            det_centroid, matched_trk, closest)
        if best_unmatched is None or best_unmatched_idx is None:
            return False
        if not self._forced_update_allowed(best_unmatched, float(np.linalg.norm(
                det_centroid - best_unmatched.get_last_known_position()))):
            return False

        if TRACKER_DEBUG:
            print(f"[TRACKER] Force update track #{best_unmatched.track_id}: "
                  f"dist={closest.min_dist:.1f} occluded={best_unmatched._occluded}")
        self._commit_match(
            trk_idx=best_unmatched_idx,
            det_idx=det_idx,
            kpts=kpts,
            conf=conf,
            bbox=bbox,
            matched_det=matched_det,
            matched_trk=matched_trk,
            matched_pairs_log=matched_pairs_log,
            frame_ctx=frame_ctx,
            cost_val=round(closest.min_dist, 1),
            log_event="FORCE_UPDATE",
            log_data={
                "dist": round(closest.min_dist, 1),
                "occluded": best_unmatched._occluded,
            },
        )
        return True

    def _try_fallback_update_unmatched_detection(self, det_idx: int, kpts, conf, bbox,
                                                 det_centroid: np.ndarray,
                                                 closest: ClosestTrackResult,
                                                 matched_det, matched_trk,
                                                 matched_pairs_log,
                                                 frame_ctx: FrameUpdateContext) -> bool:
        """Try the broader unmatched-track fallback update path."""
        for idx, track in enumerate(self.tracks):
            if idx in matched_trk:
                continue
            dist = float(np.linalg.norm(det_centroid - track.get_last_known_position()))
            if dist >= self._track_match_gate(track) or not self._forced_update_allowed(track, dist):
                continue
            if TRACKER_DEBUG:
                print(f"[TRACKER] Fallback update track #{track.track_id}: dist={dist:.1f}")
            self._commit_match(
                trk_idx=idx,
                det_idx=det_idx,
                kpts=kpts,
                conf=conf,
                bbox=bbox,
                matched_det=matched_det,
                matched_trk=matched_trk,
                matched_pairs_log=matched_pairs_log,
                frame_ctx=frame_ctx,
                cost_val=round(dist, 1),
                log_event="FALLBACK_UPDATE",
                log_data={
                    "dist": round(dist, 1),
                },
            )
            return True
        return False

    def _get_creation_gate(self, det_centroid: np.ndarray,
                           near_track: DancerTrack | None = None,
                           near_fed: bool = True) -> tuple[int, bool]:
        """Return new-track creation gate and whether the detection is at an edge.

        Inside the gate an unmatched detection is not a new person: it is FORCED onto the nearest
        unmatched track (FORCE_UPDATE) whatever the cost / Mahalanobis gates said.  Around an
        established track the gate therefore scales with that track's own size (see _track_height):
        with the night project's walk-in height a false person 2 heights from a bridged dancer was
        forced onto it (s6 28.0 s: 270 px in a 322 px gate for a 124 px dancer).

        Under the reach floor the gate is both things (t-077 review): beside a track another detection fed
        this frame (``near_fed``) it SEPARATES -- a second body there is a new person, at her height --
        and beside a track nothing fed it is a REACH -- the dancer herself landing far after a stall or a
        swing is forced back onto her own track, at the floor (7/12 lundi0712262 s3: at her height a
        new track took her and the slots lost her for 190 frames).  A tape detection of the cluster that
        track carried a moment ago (``_her_own_tape``), and a cold blob beside a track her tape alone fed
        (``_her_body_by_her_tape``: the track sits on her hem), are hers: a reach too (markers on, the same
        take: her body's blob beside her tape-fed track started a second track)."""
        is_edge_det = self._is_near_edge(float(det_centroid[0]))
        creation_gate = self.new_track_min_distance
        if not near_fed and self._reach_new_track is not None:
            creation_gate = self._reach_new_track
        if near_track is not None and self.own_height_gates:
            h = self._track_height(near_track)
            if h < self._person_height_px:
                floor = max(5, int(h) // 10)
                creation_gate = min(creation_gate, max(floor // 2, int(h * TRACKER_NEW_TRACK_GATE_RATIO)))
        if not is_edge_det:
            creation_gate = int(creation_gate * TRACKER_CENTER_NEW_TRACK_GATE_MULT)
        return creation_gate, is_edge_det

    def _create_new_track(self, kpts, conf, bbox, det_centroid,
                          min_dist: float, creation_gate: int,
                          is_edge_det: bool,
                          frame_ctx: FrameUpdateContext):
        """Create and register a new active track for an unmatched detection."""
        new_id = DancerTrack._id_counter + 1
        self.logger.log("NEW_TRACK", {
            "track_id": new_id,
            "position": [round(float(det_centroid[0]), 1), round(float(det_centroid[1]), 1)],
            "min_dist": round(min_dist, 1),
            "gate": creation_gate,
            "is_edge": is_edge_det,
        })
        if TRACKER_DEBUG:
            print(f"[TRACKER] New track "
                  f"#{new_id}: "
                  f"min_dist={min_dist:.1f} > "
                  f"gate={creation_gate}")

        new_track = DancerTrack(kpts, conf, bbox, self.smoothing_depth)
        new_track.note_match_event(
            self.frame_count,
            merge_frame=frame_ctx.merge_frame,
        )
        self.tracks.append(new_track)

    # ------------------------------------------------------------------
    # Motion-first fusion — promote blobs to synthetic detections
    # ------------------------------------------------------------------
    def _update_motion_blob_persistence(self, motion_blobs) -> dict[tuple[int, int], int]:
        """Track coarse blob persistence across consecutive frames.

        Use a neighborhood carry-over so a real dancer can move across
        adjacent cells without resetting persistence to zero.
        """
        if not motion_blobs:
            self._motion_blob_cells = {}
            return {}

        cell_size = max(16, int(self._person_height_px * MOTION_FIRST_SYNTHETIC_CELL_RATIO))
        prev = self._motion_blob_cells
        current: dict[tuple[int, int], int] = {}
        for blob in motion_blobs:
            cell = (
                int(float(blob.centroid[0]) / cell_size),
                int(float(blob.centroid[1]) / cell_size),
            )
            best_prev = 0
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    best_prev = max(best_prev, prev.get((cell[0] + dx, cell[1] + dy), 0))
            current[cell] = max(current.get(cell, 0), best_prev + 1)

        self._motion_blob_cells = current
        return current

    def _fuse_motion_blobs(self, detections, motion_blobs):
        """Merge motion blobs as synthetic detections alongside YOLO.

        For each blob NOT overlapping a YOLO detection, create a
        synthetic detection tuple (zero-confidence keypoints, blob bbox).
        Returns a new list with YOLO detections first, then synthetics.
        """
        if not motion_blobs:
            return detections

        overlap_gate = self._sep_height() * MOTION_FIRST_BLOB_OVERLAP_RATIO
        # Every detection's box centre: YOLO and marker detections (#t-076) alike, so a
        # cold blob on a dancer the tape already gives is dropped.  A YOLO box centre is her
        # body's: the gate is her own height's (a second body beside her keeps its blob).  A
        # marker box is centred on the TAPE, on her hem, a reach away from her body's centre:
        # its gate keeps the reach floor's height (t-077 review: at hers, 7/12 s4 with the
        # markers on split her into a tape track and a blob track).
        tape_gate = self._person_height_px * MOTION_FIRST_BLOB_OVERLAP_RATIO
        yolo_centroids = []
        for kpts, conf, bbox in detections:
            cx = bbox[0] + bbox[2] / 2.0
            cy = bbox[1] + bbox[3] / 2.0
            yolo_centroids.append((np.array([cx, cy]),
                                   tape_gate if isinstance(conf, MarkerConfidence) else overlap_gate))

        blob_persistence = self._update_motion_blob_persistence(motion_blobs)
        cell_size = max(16, int(self._person_height_px * MOTION_FIRST_SYNTHETIC_CELL_RATIO))
        merged = list(detections)
        for blob in motion_blobs:
            cell = (
                int(float(blob.centroid[0]) / cell_size),
                int(float(blob.centroid[1]) / cell_size),
            )
            # Check if blob overlaps any YOLO detection
            overlaps_yolo = False
            for yc, gate in yolo_centroids:
                if float(np.linalg.norm(blob.centroid - yc)) < gate:
                    overlaps_yolo = True
                    break
            if overlaps_yolo:
                continue

            persistence = blob_persistence.get(cell, 0)
            if persistence < MOTION_FIRST_SYNTHETIC_MIN_FRAMES:
                continue

            # Create synthetic detection: zero-confidence keypoints, blob bbox
            synth_kpts = np.full((17, 2), blob.centroid, dtype=np.float64)
            synth_conf = np.zeros(17, dtype=np.float64)
            synth_bbox = blob.bbox.copy()
            merged.append((synth_kpts, synth_conf, synth_bbox))

            self.logger.log("MOTION_SYNTHETIC_DET", {
                "blob_centroid": [round(float(blob.centroid[0]), 1),
                                  round(float(blob.centroid[1]), 1)],
                "blob_area": round(blob.area, 0),
                "persistence": persistence,
            })

        return merged

    # ------------------------------------------------------------------
    # Phase 3: Motion bridge — MOG2 blob fallback for YOLO gaps
    # ------------------------------------------------------------------
    def _lazy_bridge_with_motion(self, motion_detector, matched_trk):
        """Relay unmatched tracks via track-local motion evidence (P3 Stage 3b-3).

        Global motion blobs YOLO missed are already promoted to synthetic
        detections (always-on gated cold detection) and matched in the main
        assignment, so the former global-blob Hungarian bridge is gone.  What
        remains is the track-local relay: a paused/occluded dancer whose blob
        wasn't promoted is still held via a local MOG2 / frame-diff measurement,
        else a faint-motion presence hold.
        """
        candidate_indices = []
        candidate_track_ids = []
        for idx, track in enumerate(self.tracks):
            if idx in matched_trk or track.time_since_update == 0:
                continue
            max_bridge = (MOTION_FIRST_BRIDGE_MAX_FRAMES
                          if self.tracking_mode == TrackingMode.MOTION_FIRST
                          else MOTION_BRIDGE_MAX_FRAMES)
            if track.bridge_frames >= max_bridge:
                continue
            candidate_indices.append(idx)
            candidate_track_ids.append(track.track_id)

        if not candidate_indices:
            return

        # Positions of the tracks matched this frame: a bridged track inside
        # their occlusion radius earns no warm-up credit (_apply_motion_bridge).
        self._bridge_matched_positions = self._collect_matched_positions(matched_trk)
        if self._bridge_with_local_motion_support(
            motion_detector, matched_trk, candidate_indices,
        ):
            return

        for idx in candidate_indices:
            self.tracks[idx].is_bridged = False

        # Diagnostic: sample one candidate track's region for debug info
        diag = {}
        if hasattr(motion_detector, 'bridge_diagnostics'):
            sample_track = self.tracks[candidate_indices[0]]
            pred = sample_track.get_centroid()
            qw = float(sample_track.bbox[2]) * 1.5
            qh = float(sample_track.bbox[3]) * 1.5
            qx = float(pred[0] - qw * 0.5)
            qy = float(pred[1] - qh * 0.5)
            diag = motion_detector.bridge_diagnostics(qx, qy, qw, qh)

        self.logger.log("MOTION_BRIDGE_SKIPPED", {
            "reason": "no_local_motion",
            "candidate_track_ids": candidate_track_ids,
            **diag,
        })

    def _bridge_with_local_motion_support(self, motion_detector, matched_trk,
                                          candidate_indices) -> bool:
        """Fallback bridge using clean-mask support inside a track-local ROI."""
        bridged_any = False
        sensitivity = self._motion_bridge_sensitivity
        base_bridge_gate = (
            self._person_height_px
            * MOTION_BRIDGE_GATE_RATIO
            * self._bridge_gate_sensitivity_mult()
        )
        local_min_motion_ratio = self._bridge_local_min_motion_ratio()
        presence_min_motion_ratio = self._bridge_presence_min_motion_ratio()
        local_expand_per_miss = self._bridge_local_expand_per_miss()
        local_max_expansion = self._bridge_local_max_expansion()
        local_min_hits = self._bridge_local_min_hits()
        presence_core_scale = max(0.6, 0.9 - 0.2 * sensitivity)

        for idx in candidate_indices:
            track = self.tracks[idx]
            if not (track.is_established or track.bridge_frames > 0 or track.hits >= local_min_hits):
                track.is_bridged = False
                continue

            pred_pos = track.get_centroid()
            query_scale = min(
                local_max_expansion,
                1.0 + track.time_since_update * local_expand_per_miss,
            )
            query_w = float(track.bbox[2]) * query_scale
            query_h = float(track.bbox[3]) * query_scale
            query_x = float(pred_pos[0] - query_w * 0.5)
            query_y = float(pred_pos[1] - query_h * 0.5)

            blob, motion_ratio = motion_detector.extract_local_motion_blob(
                query_x,
                query_y,
                query_w,
                query_h,
                target_centroid=pred_pos,
                min_motion_ratio=local_min_motion_ratio,
                include_shadows=MOTION_BRIDGE_INCLUDE_SHADOWS,
            )
            if blob is not None and blob.area < MOTION_BRIDGE_LOCAL_MIN_BLOB_AREA:
                blob = None  # noise — too small to be a dancer
            if blob is None:
                presence_ratio = motion_detector.motion_ratio_in_bbox(
                    query_x,
                    query_y,
                    query_w,
                    query_h,
                    core_scale=presence_core_scale,
                    include_shadows=MOTION_BRIDGE_INCLUDE_SHADOWS,
                    use_clean_mask=False,
                    require_coherence=False,
                )
                if presence_ratio >= presence_min_motion_ratio:
                    self._apply_motion_presence_bridge(
                        track,
                        pred_pos,
                        query_w,
                        query_h,
                        presence_ratio,
                    )
                    bridged_any = True
                    self.logger.log("MOTION_BRIDGE_PRESENCE", {
                        "track_id": track.track_id,
                        "motion_ratio": round(presence_ratio, 3),
                        "query_scale": round(query_scale, 2),
                        "track_hits": track.hits,
                    })
                    continue

                # Tier 3: frame differencing — catches motion even when the
                # MOG2 background model has fully absorbed the dancer.
                diff_blob, diff_ratio = motion_detector.frame_diff_blob_in_bbox(
                    query_x,
                    query_y,
                    query_w,
                    query_h,
                    target_centroid=pred_pos,
                    threshold=MOTION_BRIDGE_FRAME_DIFF_THRESHOLD,
                    min_ratio=MOTION_BRIDGE_FRAME_DIFF_MIN_RATIO,
                )
                if diff_blob is not None and diff_blob.area < MOTION_BRIDGE_LOCAL_MIN_BLOB_AREA:
                    diff_blob = None  # noise — too small to be a dancer
                if diff_blob is not None:
                    diff_dist = float(np.linalg.norm(pred_pos - diff_blob.centroid))
                    diff_gate = base_bridge_gate * (
                        1.0 + track.time_since_update * MOTION_BRIDGE_GATE_GROWTH_PER_MISS)
                    if track.is_established:
                        diff_gate *= MOTION_BRIDGE_GATE_ESTABLISHED_MULT
                    if diff_dist <= diff_gate:
                        self._apply_motion_bridge(track, diff_blob, diff_dist)
                        bridged_any = True
                        self.logger.log("MOTION_BRIDGE_FRAME_DIFF", {
                            "track_id": track.track_id,
                            "diff_ratio": round(diff_ratio, 3),
                            "blob_area": round(diff_blob.area, 0),
                            "query_scale": round(query_scale, 2),
                        })
                        continue

                track.is_bridged = False
                continue

            track_gate = base_bridge_gate * (
                1.0 + track.time_since_update * MOTION_BRIDGE_GATE_GROWTH_PER_MISS)
            if track.is_established:
                track_gate *= MOTION_BRIDGE_GATE_ESTABLISHED_MULT

            dist = float(np.linalg.norm(pred_pos - blob.centroid))
            if dist > track_gate:
                track.is_bridged = False
                continue

            self._apply_motion_bridge(track, blob, dist)
            bridged_any = True
            self.logger.log("MOTION_BRIDGE_LOCAL_SUPPORT", {
                "track_id": track.track_id,
                "motion_ratio": round(motion_ratio, 3),
                "query_scale": round(query_scale, 2),
                "blob_area": round(blob.area, 0),
            })

        return bridged_any

    def _apply_motion_presence_bridge(self, track, pred_pos, query_w: float,
                                      query_h: float, motion_ratio: float):
        """Keep a track alive when local motion exists but no coherent blob forms.

        Unlike blob-based bridge, this does NOT inject a fake measurement
        into the Kalman filter (that would feed the prediction back to
        itself and amplify drift).  The track stays marked as bridged but
        time_since_update is NOT reset — the track ages normally and will
        die after max_age frames.  A blobless streak cap ensures the track
        doesn't linger indefinitely on faint motion.
        """
        track._bridge_blobless_streak += 1
        if track._bridge_blobless_streak > MOTION_BRIDGE_MAX_PRESENCE_FRAMES:
            track.is_bridged = False
            return

        track.bridge_frames += 1
        track.is_bridged = True
        track._feed_src = FEED_BRIDGE
        # Do NOT reset time_since_update — let the track age naturally.
        # Presence-only is weak evidence; the track should die if no real
        # blob confirms its position.

        self.logger.log("MOTION_BRIDGE", {
            "track_id": track.track_id,
            "blob_dist": 0.0,
            "blob_area": 0,
            "bridge_frames": track.bridge_frames,
            "noise_mult": 0,
            "presence_only": True,
        })

    def _apply_motion_bridge(self, track, blob, dist: float):
        """Update track bbox+centroid from a motion blob with inflated Kalman noise.

        After the Kalman measurement update, velocity is overridden with
        actual blob displacement so trajectory follows real motion rather
        than drifting on stale Kalman dynamics.
        """
        track.bridge_frames += 1
        track.is_bridged = True
        track._feed_src = FEED_BRIDGE

        # Reposition bbox center from blob centroid, keep last YOLO w/h
        # so the bbox stays a stable dancer-sized rectangle.
        old_w, old_h = track.bbox[2], track.bbox[3]
        track.bbox = np.array([
            blob.centroid[0] - old_w / 2.0,
            blob.centroid[1] - old_h / 2.0,
            old_w,
            old_h,
        ], dtype=np.float64)

        # Kalman measurement update with moderate noise inflation
        noise_mult = MOTION_BRIDGE_NOISE_STAGES[-1][1]  # default to highest
        for threshold, mult in MOTION_BRIDGE_NOISE_STAGES:
            if track.bridge_frames <= threshold:
                noise_mult = mult
                break

        # Temporarily inflate R, do measurement update, restore R
        original_R = track.kf.R.copy()
        track.kf.R = original_R * noise_mult
        track.kf.update(blob.centroid.reshape(2, 1))
        track.kf.R = original_R

        # Real blob → reset blobless streak
        track._bridge_blobless_streak = 0

        # Override Kalman velocity with actual blob displacement.
        # This anchors trajectory to real motion instead of letting
        # the filter coast on stale dynamics.
        prev = track._bridge_prev_centroid
        if prev is not None:
            displacement = blob.centroid - prev
            track.kf.x[2:4] = displacement.reshape(2, 1)
        else:
            # First bridge frame — no displacement reference yet;
            # kill inherited YOLO velocity to avoid initial drift.
            track.kf.x[2:4] *= 0.3
        track.kf.x[4:6] = 0.0  # always kill acceleration during bridge
        track._bridge_prev_centroid = blob.centroid.copy()

        # Reset time_since_update so track stays alive
        track.time_since_update = 0
        track._fractional_age = 0.0

        # Warm up the track from blob matches so motion-first tracks
        # can eventually reach output threshold without YOLO.
        # Bridge-blob matches feed the integral (sustains confirmed tracks
        # through YOLO gaps) but earn NO windowed credit (replay-measured:
        # window credit from bridges incubates ghosts — texture flicker plus
        # bridge noise cleared the intermittent path, and bridge Kalman drift
        # even defeats its travel check).  The 0.0 still occupies the frame
        # slot so window sums stay per-frame.
        #
        # Occluded-duplicate guard: a track bridged inside the occlusion radius
        # of a track matched this frame is relayed but earns no credit -- that
        # motion is the matched dancer's, and crediting it incubated duplicates
        # (MOTION_BRIDGE_OCCLUDED_WARMUP_GUARD; replay-measured on the hangar
        # aerial take: frames with 2 ids 203 -> 127, ids 25 -> 20).
        if not (MOTION_BRIDGE_OCCLUDED_WARMUP_GUARD
                and self._is_track_near_matched_positions(
                    track, self._bridge_matched_positions)):
            track._warmup_score = min(
                track._warmup_score + MOTION_BRIDGE_WARMUP_INCREMENT,
                TRACK_WARMUP_THRESHOLD + 5.0)
        track._warmup_history.append(0.0)

        # Record match event so merge-episode bookkeeping stays coherent
        track.note_match_event(self.frame_count, merge_frame=False)

        # Update history and smoothed centroid
        track.history.append(blob.centroid.copy())
        alpha = CENTROID_OUTPUT_SMOOTHING
        track._smoothed_centroid = (
            alpha * blob.centroid + (1.0 - alpha) * track._smoothed_centroid)

        self.logger.log("MOTION_BRIDGE", {
            "track_id": track.track_id,
            "blob_dist": round(dist, 1),
            "blob_area": round(blob.area, 0),
            "bridge_frames": track.bridge_frames,
            "noise_mult": noise_mult,
        })

    def _apply_occlusion_aging(self, matched_trk,
                               frame_ctx: FrameUpdateContext):
        """Apply occlusion-aware aging to unmatched active tracks."""
        # ---- Occlusion-aware aging ----
        # For unmatched tracks whose predicted position is near a
        # *matched* track, the person is likely occluded (hidden behind
        # another dancer), not gone.  We slow their aging dramatically
        # so they survive the occlusion and can resume matching once
        # the occluder moves away.
        matched_positions = self._collect_matched_positions(matched_trk)

        for idx, track in enumerate(self.tracks):
            if idx in matched_trk:
                track.clear_occlusion_event()
                continue
            if self._is_track_near_matched_positions(track, matched_positions):
                self._mark_track_occluded(track, frame_ctx)
                continue
            track.clear_occlusion_event()

    def _collect_matched_positions(self, matched_trk) -> list[np.ndarray]:
        """Collect current centroids for matched tracks."""
        return [self.tracks[idx].get_centroid() for idx in matched_trk]

    def _occlusion_distance_for_track(self, track: DancerTrack) -> float:
        """Return the occlusion proximity radius for an unmatched track."""
        base_dist = self.distance_threshold * TRACKER_OCCLUSION_DISTANCE_RATIO
        return base_dist * (1.5 if track._occluded else 1.0)

    def _is_track_near_matched_positions(self, track: DancerTrack,
                                         matched_positions: list[np.ndarray]) -> bool:
        """Whether an unmatched track is close enough to a matched track to count as occluded."""
        pred_pos = track.get_centroid()
        current_occlusion_dist = self._occlusion_distance_for_track(track)
        for matched_pos in matched_positions:
            if np.linalg.norm(pred_pos - matched_pos) < current_occlusion_dist:
                return True
        return False

    def _apply_fractional_occlusion_aging(self, track: DancerTrack):
        """Undo full predict aging and reapply slowed occlusion aging.

        ``time_since_update`` is clamped at 0 (CONT-1 / BUG-2): a track that a
        motion bridge reset to 0 earlier in this same frame has no predict
        increment left to undo.  ``-1`` reached the lifecycle/report stage and
        the FRAME_SUMMARY ``t_miss``, and left the track at tsu 0 after the
        next predict() -- looking freshly matched, so it skipped that frame's
        bridge candidacy and aged one frame behind."""
        track._fractional_age = (
            track._fractional_age
            + TRACKER_OCCLUSION_AGE_FACTOR
        )
        track.time_since_update = max(0, track.time_since_update - 1)
        if track._fractional_age >= 1.0:
            increments = int(track._fractional_age)
            track.time_since_update += increments
            track._fractional_age -= increments

    def _mark_track_occluded(self, track: DancerTrack,
                             frame_ctx: FrameUpdateContext):
        """Apply occlusion state, slowed aging, and logging for one track."""
        track.note_occlusion_event(
            self.frame_count,
            merge_related=frame_ctx.merge_frame,
        )
        self._apply_fractional_occlusion_aging(track)

        self.logger.log("OCCLUDED", {
            "track_id": track.track_id,
            "time_since_update": track.time_since_update,
        })
        if TRACKER_DEBUG:
            print(f"[TRACKER] Track #{track.track_id} occluded "
                  f"(t_miss={track.time_since_update})")

    def _finalize_track_lifecycle(self):
        """Expire, age, and clean up auxiliary tracker state."""
        self._retire_expired_active_tracks()
        self._age_and_prune_dormant_tracks()
        
        # Update pairwise distance memory (for separation penalty)
        self._update_pair_distances()

        # ---- Shadow track detection ----
        # A "shadow track" consistently moves in sync with a nearby
        # higher-quality track.  Kill it after SHADOW_TRACK_FRAMES
        # consecutive shadow-correlated frames.
        self._detect_shadow_tracks()

        # ---- Duplicate established-track merge ----
        # Two established tracks at the same position for several
        # frames are the same dancer — absorb the younger one.
        self._merge_duplicate_tracks()

        # ---- Takeover duplicate merge (Phase 2 ②) ----
        # A track that lost its dancer to another track keeps wandering on
        # bridge/ghost feeds; absorb it via the co-fed-history discriminator.
        self._merge_takeover_duplicates()

    def _effective_max_age_for_track(self, track: DancerTrack) -> tuple[int, bool]:
        """Return effective expiry age and edge-exit classification for a track."""
        last_x = float(track.get_last_known_position()[0])
        at_edge = self._is_near_edge(last_x) and track.time_since_update > 0
        effective_max_age = self.max_age
        if at_edge:
            effective_max_age = int(self.max_age * TRACKER_EDGE_EXIT_AGE_MULT)
        elif track.is_established:
            effective_max_age = int(self.max_age * TRACKER_ESTABLISHED_MAX_AGE_MULT)
        return effective_max_age, at_edge

    def _retire_track_to_dormant(self, track: DancerTrack, at_edge: bool,
                                  was_ghost: bool = False):
        """Move an expired active track into the dormant pool with logging."""
        self._dormant.append(DormantSnapshot(track, exited_from_edge=at_edge,
                                            was_ghost=was_ghost))
        self.logger.log("DORMANT", {
            "track_id": track.track_id,
            "was_occluded": track._occluded,
            "is_established": track.is_established,
            "edge_exit": at_edge,
        })
        if TRACKER_DEBUG:
            print(f"[TRACKER] Track #{track.track_id} → dormant pool "
                  f"(was_occluded={track._occluded}, "
                  f"established={track.is_established}, "
                  f"edge_exit={at_edge})")

    def _retire_expired_active_tracks(self):
        """Apply active-track expiry policy and move expired tracks to dormant."""
        still_alive = []
        for track in self.tracks:
            effective_max_age, at_edge = self._effective_max_age_for_track(track)
            if track.time_since_update >= effective_max_age:
                self._retire_track_to_dormant(track, at_edge)
                continue

            # Ghost detection: a track that has been alive for many frames
            # but barely ever matched a YOLO detection is noise, not a
            # real dancer.  Force-expire it so it stops consuming bridge
            # resources and outputting phantom positions.
            if (track.age >= TRACKER_GHOST_MIN_AGE
                    and track.hits < track.age * TRACKER_GHOST_MAX_HIT_RATE):
                self.logger.log("GHOST_EXPIRED", {
                    "track_id": track.track_id,
                    "age": track.age,
                    "hits": track.hits,
                    "hit_rate": round(track.hits / max(1, track.age), 3),
                })
                self._retire_track_to_dormant(track, at_edge, was_ghost=True)
                continue

            still_alive.append(track)
        self.tracks = still_alive

    def _age_and_prune_dormant_tracks(self):
        """Advance dormant ages, log expirations, and prune expired snapshots."""
        for snap in self._dormant:
            snap.age += 1

        expired = [s for s in self._dormant if s.age >= self.dormant_max_age]
        if expired:
            for snap in expired:
                self.logger.log("DORMANT_EXPIRED", {"track_id": snap.track_id})
            if TRACKER_DEBUG:
                print(f"[TRACKER] Dormant expired: {[s.track_id for s in expired]}")

        self._dormant = [s for s in self._dormant if s.age < self.dormant_max_age]

    def _collect_confirmed_tracks(self):
        """Return tracks that are confirmed enough to expose externally.

        Every active track also gets its emit/hide reason in
        ``self.last_emit_reasons`` (``EMIT_*``; logged in FRAME_SUMMARY, CONT-10).
        """
        eligible = []
        reasons: dict[int, str] = {}
        for track in self.tracks:
            integral_ok = track._warmup_score >= TRACK_WARMUP_THRESHOLD
            slow_ok = (self.intermittent_confirm and not integral_ok
                       and track.warmup_confirmed)
            speed = float(np.linalg.norm(track.get_velocity()))
            # Frozen-ghost gate (TUNING Phase F) inside emission_gate: drop a
            # track that is both skeleton-stale AND effectively stationary — an
            # abandoned track kept alive by recurring cold blobs at a fixed wall
            # spot.  A real gap-bridged dancer is moving and a still dancer keeps
            # getting skeletons, so both are spared.
            reason = emission_gate(
                hits=track.hits, min_hits=self.min_hits,
                frame_count=self.frame_count,
                integral_ok=integral_ok, slow_ok=slow_ok,
                frames_since_skeleton=track._frames_since_skeleton,
                speed=speed, person_height_px=self._sep_height(),
                ghost_skeleton_age=self.ghost_skeleton_age,
                requires_skeleton=TRACKER_REPORT_REQUIRES_SKELETON,
                frozen_speed_ratio=TRACKER_GHOST_FROZEN_SPEED_RATIO,
                frames_since_marker=getattr(track, "_frames_since_marker", 1 << 30))
            reasons[track.track_id] = reason
            if reason == EMIT_FROZEN:
                self.logger.log("GHOST_FROZEN_SUPPRESSED", {
                    "track_id": track.track_id,
                    "frames_since_skeleton": track._frames_since_skeleton,
                    "speed": round(speed, 2),
                })
            elif reason == EMIT_OK:
                eligible.append(track)

        # Integral-confirmed tracks report unconditionally (the shipped
        # behavior).  A track confirmed ONLY via the intermittent slow path
        # (bug #14) must additionally be separated from every already-kept
        # track: replay-measured, the dominant slow-path false positives are
        # duplicate tracks riding a dancer (moving, 30%+ duty), not fixed
        # spots.  A real second dancer beyond the separation ratio reports.
        confirmed = [t for t in eligible
                     if t._warmup_score >= TRACK_WARMUP_THRESHOLD]
        slow_only = [t for t in eligible
                     if t._warmup_score < TRACK_WARMUP_THRESHOLD]
        for track in sorted(slow_only, key=lambda t: -t.hits):
            pos = track.get_last_known_position()
            own_h = max(10.0, float(track.bbox[3]))
            near = None
            for kept in confirmed:
                kept_h = max(10.0, float(kept.bbox[3]))
                lim = TRACK_WARMUP_SLOW_MIN_SEPARATION_RATIO * max(own_h, kept_h)
                if float(np.linalg.norm(
                        pos - kept.get_last_known_position())) < lim:
                    near = kept.track_id
                    break
            if near is None:
                confirmed.append(track)
            else:
                reasons[track.track_id] = EMIT_SLOW_DUP
                self.logger.log("WARMUP_SLOW_DUP_SUPPRESSED", {
                    "track_id": track.track_id, "near": near})

        # MAX_PERSONS report cap (bug 12c): a ghost flood must not stream
        # unbounded dancer ids to the OSC consumer.  Keep the K most
        # established tracks — by hits (cumulative real matches, stable
        # frame-to-frame), older id on ties — in their original order.
        # Internal tracks are untouched; a capped ghost can still age out
        # or be merged normally.
        self.last_over_cap = (max(0, len(confirmed) - self.max_persons)
                              if self.max_persons > 0 else 0)
        if self.last_over_cap:
            keep = {t.track_id for t in sorted(
                confirmed, key=lambda t: (-t.hits, t.track_id)
            )[:self.max_persons]}
            self.logger.log("MAX_PERSONS_CAPPED", {
                "cap": self.max_persons,
                "n_confirmed": len(confirmed),
                "suppressed": [t.track_id for t in confirmed
                               if t.track_id not in keep],
            })
            for t in confirmed:
                if t.track_id not in keep:
                    reasons[t.track_id] = EMIT_CAP
            confirmed = [t for t in confirmed if t.track_id in keep]
        for track in confirmed:
            track._ever_reported = True   # BUG-1: remembered by DormantSnapshot
        self.last_emit_reasons = reasons
        return confirmed

    def _log_frame_summary(self, detections, matched_pairs_log, emitted=None):
        """Emit the structured FRAME_SUMMARY event for the current frame.

        CONT-10 diagnostic fields, so a field log answers "why did id X
        vanish" without a recording: ``emitted`` (the track ids this tracker
        reports this frame, in report order -- not what OSC sends: that is the
        log's ``sent``, the output stage's slots) and, per track, ``src`` (what fed it this
        frame: yolo / synthetic / bridge / coast), ``wu`` (warm-up integral),
        ``fss`` (frames since a real skeleton) and ``emit`` (ok / warmup /
        frozen / slow_dup / cap -- ``emission_gate`` + the report stage)."""
        reasons = getattr(self, "last_emit_reasons", {})
        # ---- Emit per-frame summary to structured log ----
        self.logger.log_frame_summary(
            n_detections=len(detections),
            n_tracks=len(self.tracks),
            track_states=[
                {
                    "id": t.track_id,
                    "centroid": t.get_centroid().tolist(),
                    "velocity": t.get_velocity().tolist(),
                    "hits": t.hits,
                    "t_miss": t.time_since_update,
                    "established": t.is_established,
                    "occluded": getattr(t, '_occluded', False),
                    "last_match_frame": getattr(t, '_last_match_frame', -1),
                    "last_occluded_frame": getattr(t, '_last_occluded_frame', -1),
                    "last_merge_frame": getattr(t, '_last_merge_frame', -1),
                    "merge_episode_id": getattr(t, '_merge_episode_id', 0),
                    "src": getattr(t, '_feed_src', None),
                    "wu": round(float(t._warmup_score), 2),
                    "fss": int(t._frames_since_skeleton),
                    "emit": reasons.get(t.track_id),
                }
                for t in self.tracks
            ],
            n_dormant=len(self._dormant),
            matched_pairs=matched_pairs_log,
            emitted=(None if emitted is None
                     else [int(t.track_id) for t in emitted]),
        )

    # ------------------------------------------------------------------
    # Separation memory helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _pair_key(id_a: int, id_b: int) -> tuple:
        """Canonical key for a pair of track IDs (order-independent)."""
        return (min(id_a, id_b), max(id_a, id_b))

    def _update_pair_distances(self):
        """Update rolling pairwise-distance history for all active tracks.

        Called once per frame after assignment.  The history feeds the
        separation penalty in ``_compute_cost_matrix``:

        * Bodies historically far apart → penalty discourages cross-match.
        * Bodies always close (shadow artifacts) → no penalty (lenient).
        """
        n = len(self.tracks)
        if n < 2:
            return
        centroids = np.array([t.get_centroid() for t in self.tracks])  # (n, 2)
        for i in range(n):
            for j in range(i + 1, n):
                key = self._pair_key(self.tracks[i].track_id,
                                     self.tracks[j].track_id)
                dist = float(np.linalg.norm(centroids[i] - centroids[j]))
                if key not in self._pair_distances:
                    self._pair_distances[key] = deque(
                        maxlen=TRACKER_SEPARATION_MEMORY_FRAMES)
                self._pair_distances[key].append(dist)

        # Prune stale pairs (both IDs gone from active + dormant)
        active_ids = {t.track_id for t in self.tracks}
        dormant_ids = {s.track_id for s in self._dormant}
        known = active_ids | dormant_ids
        stale = [k for k in self._pair_distances
                 if k[0] not in known and k[1] not in known]
        for k in stale:
            del self._pair_distances[k]

    def _detect_shadow_tracks(self):
        """Kill tracks that behave like shadows of another track.

        A shadow track is characterised by:
        1. Close to a higher-quality track (within SHADOW_PROXIMITY_RATIO
           × person-height-derived distance_threshold).
        2. Velocity direction is highly correlated (cosine similarity
           ≥ SHADOW_TRACK_VELOCITY_CORR).
        3. Lower skeleton quality than the parent track.
        4. The shadow candidate is NOT an established track — established
           tracks are real dancers that happen to move in sync
           (choreography), not ghost duplicates.

        Tracks that satisfy all four for SHADOW_TRACK_FRAMES consecutive
        frames are removed.
        """
        shadow_proximity = self._sep_gate() * SHADOW_PROXIMITY_RATIO
        to_kill = set()
        incremented = set()  # tracks whose shadow streak was bumped this frame

        for i, track_a in enumerate(self.tracks):
            if track_a.time_since_update > 0:
                continue  # only check freshly-matched tracks
            vel_a = track_a.get_velocity()
            speed_a = np.linalg.norm(vel_a)
            qual_a = track_a.skeleton_quality

            for j, track_b in enumerate(self.tracks):
                if j == i or track_b.time_since_update > 0:
                    continue
                # Check proximity
                dist = np.linalg.norm(track_a.get_centroid()
                                      - track_b.get_centroid())
                if dist > shadow_proximity:
                    continue

                vel_b = track_b.get_velocity()
                speed_b = np.linalg.norm(vel_b)

                # Need both to be moving to check correlation
                # Min speed scales with distance_threshold (~person height)
                min_speed = self._sep_gate() * 0.01
                if speed_a < min_speed or speed_b < min_speed:
                    continue

                # Cosine similarity of velocity vectors
                cos_sim = float(np.dot(vel_a, vel_b) / (speed_a * speed_b))
                if cos_sim < SHADOW_TRACK_VELOCITY_CORR:
                    continue

                # Both are close and moving the same way.
                # The one with lower skeleton quality is the shadow.
                qual_b = track_b.skeleton_quality
                if qual_a < qual_b:
                    shadow, parent = track_a, track_b
                elif qual_b < qual_a:
                    shadow, parent = track_b, track_a
                else:
                    continue  # equal quality — can't tell, skip

                # Established tracks are real dancers moving in sync
                # (choreography), not ghost duplicates.  Only kill
                # tentative tracks that emerged recently.
                if shadow.is_established:
                    continue

                shadow._shadow_streak += 1
                incremented.add(shadow.track_id)
                if shadow._shadow_streak >= SHADOW_TRACK_FRAMES:
                    to_kill.add(shadow.track_id)
                    self.logger.log("KILL_SHADOW", {
                        "track_id": shadow.track_id,
                        "parent_id": parent.track_id,
                        "shadow_quality": round(shadow.skeleton_quality, 2),
                        "parent_quality": round(parent.skeleton_quality, 2),
                        "cos_sim": round(cos_sim, 2),
                    })
                    if TRACKER_DEBUG:
                        print(f"[TRACKER] Shadow track #{shadow.track_id} killed "
                              f"(parent=#{parent.track_id}, "
                              f"qual={shadow.skeleton_quality:.2f} vs "
                              f"{parent.skeleton_quality:.2f}, "
                              f"cos={cos_sim:.2f})")

        # Reset shadow streak for tracks NOT flagged this frame
        for track in self.tracks:
            if track.track_id not in incremented:
                track._shadow_streak = 0

        # Kill shadow tracks
        if to_kill:
            self.tracks = [t for t in self.tracks
                           if t.track_id not in to_kill]

    def _merge_duplicate_tracks(self):
        """Merge established tracks that consistently occupy the same position.

        When two established tracks have centroids within
        TRACKER_DUPLICATE_MERGE_PROXIMITY × person_height for
        TRACKER_DUPLICATE_MERGE_FRAMES consecutive frames, the younger
        (fewer hits) track is absorbed into the older one.  This solves
        the D1/D7-style problem where motion-first spawns a duplicate
        that YOLO later promotes to established.
        """
        merge_dist = self._sep_gate() * TRACKER_DUPLICATE_MERGE_PROXIMITY
        absorbed = set()
        # Track which pairs were close this frame so we can reset streaks
        close_this_frame: dict[int, set[int]] = {}

        established = [t for t in self.tracks
                       if t.is_established and t.time_since_update <= 1]

        for i, ta in enumerate(established):
            if ta.track_id in absorbed:
                continue
            ca = ta.get_centroid()
            for j in range(i + 1, len(established)):
                tb = established[j]
                if tb.track_id in absorbed:
                    continue
                cb = tb.get_centroid()
                dist = float(np.linalg.norm(ca - cb))
                if dist > merge_dist:
                    continue
                # Two bodies YOLO saw apart in the same frame for TRACKER_DUP_STREAK_COFED_VETO frames are two
                # dancers: hugging on one detection they stay two tracks (the one not fed bridges), and the streak
                # merge must not absorb the second dancer (8/12 mardi s3: 63 px dancers, 10 long-lived tracks
                # absorbed 2-28 px apart, each an orphan point in TD until a rebind).  The takeover merge keeps its
                # own veto (_pair_cofed); this one counts skeletons only, so a tape track on her own body (tape +
                # skeleton the same frame) is still absorbed.
                pkey = self._pair_key(ta.track_id, tb.track_id)
                if (TRACKER_DUP_STREAK_COFED_VETO
                        and self._pair_cofed_skel.get(pkey, 0) >= TRACKER_DUP_STREAK_COFED_VETO):
                    if pkey not in self._streak_vetoed:
                        self._streak_vetoed.add(pkey)
                        self.logger.log("MERGE_VETO", {
                            "mode": "streak", "a": ta.track_id, "b": tb.track_id,
                            "distance": round(dist, 1), "cofed_skel": self._pair_cofed_skel.get(pkey, 0)})
                    continue

                # Both established and close — bump streak on the
                # lower-quality / younger track.
                if ta.hits >= tb.hits:
                    keeper, victim = ta, tb
                else:
                    keeper, victim = tb, ta

                # Update streak
                streak = victim._duplicate_merge_streak.get(keeper.track_id, 0) + 1
                victim._duplicate_merge_streak[keeper.track_id] = streak
                close_this_frame.setdefault(victim.track_id, set()).add(keeper.track_id)

                if streak >= TRACKER_DUPLICATE_MERGE_FRAMES:
                    absorbed.add(victim.track_id)
                    self.logger.log("TRACK_MERGED", {
                        "victim_id": victim.track_id,
                        "keeper_id": keeper.track_id,
                        "victim_hits": victim.hits,
                        "keeper_hits": keeper.hits,
                        "distance": round(dist, 1),
                        "streak": streak,
                    })
                    if TRACKER_DEBUG:
                        print(f"[TRACKER] Duplicate merge: #{victim.track_id} "
                              f"(hits={victim.hits}) absorbed into "
                              f"#{keeper.track_id} (hits={keeper.hits}), "
                              f"dist={dist:.0f}, streak={streak}")

        # Reset streaks for pairs that were NOT close this frame
        for track in self.tracks:
            if track.track_id in absorbed:
                continue
            close_partners = close_this_frame.get(track.track_id, set())
            stale_keys = [k for k in track._duplicate_merge_streak
                          if k not in close_partners]
            for k in stale_keys:
                del track._duplicate_merge_streak[k]

        # Remove absorbed tracks
        if absorbed:
            self.tracks = [t for t in self.tracks
                           if t.track_id not in absorbed]

    def _merge_takeover_duplicates(self):
        """Absorb a duplicate track that lost its dancer to another track.

        The corpus-measured duplicate pressure (ROADMAP §4.2 Phase 2 ②,
        replay evidence in tmp_analysis/phase2/) is not the co-located case
        ``_merge_duplicate_tracks`` handles: duo/textured scenes carry 3–6
        long-lived established tracks per 2 dancers, scattered 1.3–5×h
        apart.  Each lost its subject at a *takeover* moment — another track
        won the detection stream — then kept wandering on bridge/ghost
        feeds.  Because it moves, the frozen-ghost report gate
        (skeleton-stale + slow, TUNING Phase F) never catches it; that
        residual is documented there.

        Discriminator (measured on the 12-scenario corpus): a real pair of
        dancers is seen *simultaneously* by YOLO early and often — both
        tracks skeleton-fed in the same frame on 22–96 % of their shared
        frames — while a zombie+real pair shares one detection stream and
        essentially never co-feeds (~0 %).  So a pair that

        * is currently within TRACKER_DUP_TAKEOVER_PROXIMITY_RATIO × h,
        * is fed one-sided this frame (exactly one got a real skeleton or its
          costume's tape -- a marker detection, #t-076), and
        * has co-fed fewer than TRACKER_DUP_COFED_VETO frames in its life

        is one dancer with two tracks.  After TRACKER_DUP_TAKEOVER_HITS such
        frames within a TRACKER_DUP_TAKEOVER_WINDOW-frame window the lower-
        hits track is removed and, when it was the side holding the
        detection stream, the keeper adopts its live kinematic/pose/warmup
        state so the subject stays reported under the established id
        (``inherit_subject_from``).  Embracing/crossing real dancers are
        protected by the co-fed veto, which accrues during normal tracking
        long before any occlusion episode.  (Replay-measured alternatives,
        texture-duo scores, lower = better, this design = 0.59: absorbing
        the *stale* side instead = 0.70 — the established id's continuity
        is what keeps the subject reported through the takeover; retiring
        victims to the dormant pool for resurrectability = 0.70 — dormant
        victims resurrect on stray detections and re-steal the stream.)
        """
        established = [t for t in self.tracks if t.is_established]
        if len(established) >= 2:
            prox = self._sep_height() * TRACKER_DUP_TAKEOVER_PROXIMITY_RATIO
            absorbed = set()
            for i, ta in enumerate(established):
                if ta.track_id in absorbed:
                    continue
                for j in range(i + 1, len(established)):
                    tb = established[j]
                    if tb.track_id in absorbed:
                        continue
                    key = self._pair_key(ta.track_id, tb.track_id)

                    # Lifetime co-fed accumulation (established pairs only).  Fed = a real skeleton OR the
                    # costume's tape this frame (#t-076 marker detection): a tape cluster outside every YOLO box is
                    # a second body seen in the same frame -- a tape-only dancer beside a dancer the detector sees
                    # never co-fed on skeletons alone, and was absorbed within 4 frames (review of t-077).
                    fed_a = ta._frames_since_skeleton == 0 or getattr(ta, "_frames_since_marker", 1) == 0
                    fed_b = tb._frames_since_skeleton == 0 or getattr(tb, "_frames_since_marker", 1) == 0
                    if fed_a and fed_b:
                        self._pair_cofed[key] = self._pair_cofed.get(key, 0) + 1
                    if ta._frames_since_skeleton == 0 and tb._frames_since_skeleton == 0:
                        self._pair_cofed_skel[key] = self._pair_cofed_skel.get(key, 0) + 1

                    dist = float(np.linalg.norm(
                        ta.get_centroid() - tb.get_centroid()))
                    qualifying = (
                        dist < prox
                        and fed_a != fed_b
                        and self._pair_cofed.get(key, 0) < TRACKER_DUP_COFED_VETO)

                    hist = self._dup_takeover_hist.get(key)
                    if hist is None:
                        hist = deque(maxlen=TRACKER_DUP_TAKEOVER_WINDOW)
                        self._dup_takeover_hist[key] = hist
                    hist.append(1 if qualifying else 0)

                    if qualifying and sum(hist) >= TRACKER_DUP_TAKEOVER_HITS:
                        # Keep the longer-lived id (identity continuity);
                        # when the absorbed track is the one currently
                        # holding the detection stream, the keeper adopts
                        # its live state so the dancer stays reported under
                        # the established id.
                        victim, keeper = ((ta, tb) if ta.hits < tb.hits
                                          else (tb, ta))
                        if victim._frames_since_skeleton == 0:
                            keeper.inherit_subject_from(victim)
                        absorbed.add(victim.track_id)
                        hist.clear()
                        self.logger.log("TRACK_MERGED", {
                            "mode": "takeover",
                            "victim_id": victim.track_id,
                            "keeper_id": keeper.track_id,
                            "victim_hits": victim.hits,
                            "keeper_hits": keeper.hits,
                            "distance": round(dist, 1),
                            "pair_cofed": self._pair_cofed.get(key, 0),
                        })
                        if TRACKER_DEBUG:
                            print(f"[TRACKER] Takeover merge: #{victim.track_id} "
                                  f"(hits={victim.hits}) absorbed by "
                                  f"#{keeper.track_id} (hits={keeper.hits}), "
                                  f"dist={dist:.0f}")

            if absorbed:
                self.tracks = [t for t in self.tracks
                               if t.track_id not in absorbed]

        # Prune pair memory once both ids are fully gone (active + dormant),
        # mirroring the _pair_distances policy.
        active_ids = {t.track_id for t in self.tracks}
        dormant_ids = {s.track_id for s in self._dormant}
        known = active_ids | dormant_ids
        for d in (self._pair_cofed, self._pair_cofed_skel, self._dup_takeover_hist):
            stale = [k for k in d if k[0] not in known and k[1] not in known]
            for k in stale:
                del d[k]
