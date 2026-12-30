"""Rope source: the dancers' ropes, found live on the IR picture (walldance#t-092).

Each dancer hangs on her own rope.  Under the IR a rope is a thin dark line (2-3 px, 10-18 % darker
than the wall) from its anchor near the roof down to the dancer, and it stops at her: the END of a
rope is where its dancer is, even when the detector sees one body for two dancers in contact.  This
module finds the ropes on the live stream, on its own thread, and hands the fusion (core/rope_fusion.py)
one ``RopeState`` per sample: each rope's end, its stable id, loaded or spare, hidden or seen.

It is the research finder of walldance#t-087 (tmp_analysis/t087/rope_finder.py v1.1 and its cheap live
shape live_ropes.py), turned into an app module:

ANCHORS, learned from the stream (the research learned them from 300 frames of the whole take):
  * every other sample, the frame's line response (a black-hat: closing minus a light blur, x 8,
    dilated 3x3) goes, at half size, into a rolling stack (150 frames, ~86 MB at 1296 x 1776);
  * at 40 frames, then every 20 new ones, a search runs on a copy of the stack, on its own thread so
    the sampling goes on: each pixel against its own history (temporal median / MAD: only what moves is
    left), Hough segments, the point their lines pass through (coarse vote, then RANSAC on sub-pixel
    lines to the pixel, research stages 2-4; a second point of one vote must lie ACROSS the ropes from
    the first: two ropes tied side by side), and an anchor is kept only if a rope of it swings: seen on
    >= 20 % of the stack, its angle spread over >= 3 degrees there or over its newest third or sixth (stage 5;
    a line of the facade through a false anchor does not move; a rope that hung still and swings now does);
  * a kept anchor is followed 20 samples unpublished ("confirming") to measure its ropes' line strength
    at full size (``zref``: a rope needs z >= max(40, 0.3 zref)); then ``ready``;
  * the first stretch of swing fixes an anchor well ACROSS its ropes but poorly ALONG them (08/10 mur 4:
    24 px off along, 1 px across, after 15 s); so it keeps improving: every other sample a sub-pixel line
    is fitted along each followed rope at full size (twice: the second time centred on the first), and
    every 50 samples the anchor moves to the point those lines pass through (least squares trimmed at
    3 px) when that is >= 1 px away and the lines spread over >= 10 degrees (below, a sub-pixel bias of
    the lines makes tens of px along the rope: 08/10 mur 5 walked 50 px off at 4-7 degrees);
  * learning goes on while following (a full-frame response into the stack once a second, a search every
    20): a dancer who first moves later adds her anchor then, and a search that saw a wider swing moves a
    known anchor (same anchor: within 12 px across its ropes and 80 px along).  Once SETTLED -- 3 searches
    in a row found nothing new, moved nothing and saw no candidate away from the anchors, and every anchor's
    ropes were seen in the last 30 s -- a search comes every 60 new frames (a minute), works half the time
    on its thread and validates new candidates only (the known anchors' lines refine them); a candidate
    away from the anchors seen on 20 % of the stack (a rope hanging there, that may start to swing) or an
    anchor unseen for 30 s brings back one every 20.  Anchors are kept across
    ``reset()``; a frame of another size, or ``forget_anchors()``, starts over.
  Nothing here knows where the roof is: anchors may lie up to 800 px off the frame on any side, the
  rays span +-75 degrees around the direction of the frame's centre, so any InputTransform works.

ROPES, per sample (research stages 6-9, live shape):
  * per anchor, rays every 0.1 degree only within 8 degrees of a rope followed at the previous sample
    (cv2.remap ray maps, a point every 2 px); a coarse discovery scan of the whole span (0.5 degree,
    every 4 px) every 10 samples AND at the next sample whenever a followed rope is missed (a camera
    stall moves a rope 18 degrees between two samples); a missed rope keeps its window 5 samples;
    between discovery samples the line response is computed only in the windows, in pieces of 256 px
    along their rays, each read up to 300 px past its rope's last end (a rope that reaches that: the rest
    of its rays at once);
  * per ray the best prefix z from the anchor gives the rope and its end; anchors closer than 40 px
    make a group whose ropes are pooled (a rope seen from two of them kept once);
  * ids (``Tracks``): by predicted angle, then by ANGLE ORDER when the counts agree; a rope lost while
    another is within 2 degrees of it is carried on that one, ``hidden``, for up to 30 samples
    (contact: two ropes look like one); a rope unseen 12 samples ends.  Ids are never reused.
  * loaded or spare (``Loaded``): the share of foreground in a disc of 40 px radius centred 20 px past
    the end, against the Calibrate plate (the empty wall, ``set_plate``) at its own 1/4 size scaled by
    the frame/plate brightness ratio (clip-aware like core/foreground.py: under the plate's clipped oval a
    cell is foreground when 22 levels under the wall there -- the frame's median over that oval, at least
    250 x the ratio; 255 when it is still clipped, the app's rule -- elsewhere when 20 levels off); loaded
    when >= 30 % of the rope's last 12 seen samples had >= 5 % foreground.  A rope that vanishes into
    saturated wall walks on (up to 300 px) to a dancer met there.  No plate, one of another frame size, or
    one taken at another exposure (the frame darker than 0.6 x a plate with a clipped
    area: the 08/10 « mur » plate at 25 ms on takes at ~12 ms; the app's X6 rule) -- then the wall comes
    from the stream itself (below; the status says "wall from the stream"); before that wall is ready,
    or with ``wall="plate"``, every end is reported with loaded False and the status says why.
  * the WALL FROM THE STREAM (``StreamWall``, v1.1's own background: the median of frames spread over time
    -- the dancers move, the wall stays): at the plate's scale (1/4), one frame a second for the first 15
    (usable after 10 s, while the anchors are still being learned), then one every 4 s, each replacing a
    fast one first, up to 60 (4 minutes of wall); around the end of a rope found loaded a frame brings the
    wall it replaces, not the dancer, so one who keeps still is not taken for the wall.  The median is
    recomputed every 5 s while the fast frames come in, then every 20 s (60 s while Calibrate's plate is
    the wall in use), a band of rows a sample on the worker (~90 ms in all for 60 frames at 444 x 324,
    ~4 ms a sample; fewer frames, wider bands); the frame at 1/4 only on the samples that add one or that
    update the brightness ratio (one in 5); 9 MB.  ``wall``: auto (Calibrate's plate when usable, else the
    stream's), plate, stream.

THREAD: ``submit()`` (frame thread) never waits: it takes a frame only when the worker is idle and a
sample is due (``hz``, default 10: one frame in 3 at 30 fps), and then copies its gray (~0.2 ms for a
mono 1296 x 1776, ~0.5 ms out of BGR; the main loop may draw its overlay into the very array it
handed the pipeline, so a reference alone is not safe).  ``latest()`` returns the last published
state.  Any exception in the worker ends it: ``error`` is set and the state says "failed: ...".
The OpenCV thread count is the app's (CV2_NUM_THREADS), never set here, and the finder does not use
OpenCV's thread pool (``cv_pool`` False): the pool's threads spin ~1 ms each after every call they serve
(a 0.8 ms GaussianBlur cost 3.2 ms of CPU on 4 threads) and while one thread holds the pool another
thread's calls run on that thread alone -- so the blur is a sepFilter2D, remaps and area resizes go in
pieces OpenCV runs on the calling thread (under 65536 output pixels).  OpenCV has no per-thread count.

Measured on mgr-ran (i7-3770K, cv2 x4): the 08/10 takes and the 8/12 take 6 replayed through RopeSource
at 10 Hz (tests/rope_source_replay.py, scored with the research's score_ropes.py / take_two.py on the
same frames as v1.1).  Once learned, every dancer on a rope end, rope_source vs v1.1: mur 4 0.935 / 0.925,
mur2 6 0.950 / 0.954, mur 5 0.808 / 0.803, mur2 7 0.795-0.807 / 0.747 (the searches' timing moves it by a
point), mur 3 0.974 / 0.976 once its second rope is found; 8/12 take 6, two ropes seen >= 30 px apart
0.846 / 0.859.  Learning is causal (v1.1 learned from the whole take, future included): ready 17-20 s into
a take whose ropes swing from the start, 38-66 s when they hang still at first; mur 3's second rope (it
hangs still, then swings) is adopted 89-108 s in, as before the 15/12 cuts (a rope seen hanging keeps a
search every 20 s; one that appears only once the anchors are settled may wait up to a minute more: mur 3
without that rule, 148 s).  Anchors end within 0.2-4 px of v1.1's.  Alone on the box, in real time,
when following: 10-11 ms median, 24-29 ms p95, 69-104 ms max per sample (mur 4, mur2 6; 15-18 / 27-32 /
93-100 before the 15/12 cuts); searches 1-3.5 s of CPU on their own thread (twice as long once settled);
submit() 0.02 ms median; the finder holds <= 155 MB.  Its CPU, following, searches included: 0.15-0.24
core-seconds per second of take (0.42-0.48 before the 15/12 cuts), ~0.15 once settled -- the windows'
responses and scans ~0.1, searches 0.03-0.1, the wall 0.01; 0.2-0.46 while learning (a search every 4 s);
the whole replay process in real time on mur2 6, 2.47 cores instead of 2.83.  With the plates the app
had loaded (refused on mur 3 / 4 / 5: another exposure, another size), the wall from the stream: mur 4,
mur 5, mur 3 as above; where the plate is usable, plate and stream within 0.2 points (mur2 6 0.950 /
0.948, mur2 7 0.807 / 0.808, take 6 equal).  The stream wall costs 0.8-1.4 ms a sample on average, in
use or spare, and 10 MB.
"""
from __future__ import annotations

import math
import threading
import time
from dataclasses import dataclass, field, fields
from typing import Callable, Dict, List, Optional, Sequence, Tuple

import cv2
import numpy as np

__all__ = ["RopeEnd", "RopeState", "RopeParams", "RopeFinder", "RopeSource", "line_response"]


# ---------------------------------------------------------------------------------------------- output
@dataclass(frozen=True)
class RopeEnd:
    rope_id: int          # stable id of the followed rope (v1.1 Tracks id)
    x: float              # end position, pixels of the frame handed to submit()
    y: float
    theta: float          # rope angle at its anchor, degrees (image axes: 0 = +x, 90 = +y)
    loaded: bool          # someone at its end (foreground), v1.1 Loaded rule
    hidden: bool          # coasting on another rope (contact), v1.1 merge coasting
    fg: float             # foreground share at the end, 0..1
    z: float              # the rope's line strength
    anchor: int = -1      # index of its anchor in RopeState.anchors
    group: int = -1       # its anchor group (anchors closer than group_px share one)


@dataclass(frozen=True)
class RopeState:
    frame_number: Optional[int]   # the frame this sample was computed on
    t: float                      # time.monotonic() when the sample finished
    ends: Tuple[RopeEnd, ...]
    status: str                   # short operator text: "learning 40 %", "2 ropes", "no empty-wall picture", ...
    ready: bool                   # anchors learned and following
    anchors: Tuple[Tuple[float, float], ...] = ()   # (x, y) of the followed anchors (RopeEnd.anchor), frame px
    cost_ms: float = 0.0          # the worker's time on this sample
    t_frame: float = 0.0          # the source clock when the frame was taken (submit)
    sample: int = 0               # samples computed since the source started
    wall: str = ""                # loaded measured against: "plate" (Calibrate's), "stream" (learned), "" (none)


@dataclass
class RopeParams:
    """Every tunable of the finder; defaults = the research's v1.1 + live_ropes settings (t-087)."""
    # line response
    ksize: int = 7                  # black-hat kernel, wider than a rope
    # rays (v1.1)
    span: float = 75.0              # +- degrees around the direction of the frame centre
    dtheta: float = 0.1             # degrees between two rays
    bg: float = 3.0                 # +- degrees across rays for the local background
    zmin: float = 40.0              # a rope's least prefix z
    zrel: float = 0.3               # ... and at least this x its anchor's zref
    coverage: float = 0.62          # a rope's least dark fraction
    min_len: int = 120              # a rope's least in-frame length, px
    nms: float = 0.4                # two ropes of one anchor: degrees apart
    # tracks (v1.1)
    gate: float = 12.0              # degrees off the predicted angle
    retire: int = 12                # samples unseen before a rope ends
    merge: float = 2.0              # a lost rope lies on a seen one within, degrees ...
    coast: int = 30                 # ... for at most this many samples
    hidden_penalty: float = 6.0     # a track unseen at the last sample pays this (degrees) when it competes
                                    # for a peak with one seen there (0: v1.1)
    group_px: float = 40.0          # anchors this close make one group
    dup_deg: float = 1.5            # one rope seen from two anchors: angle within ...
    dup_px: float = 4.0             # ... and its end this close to the other's line, px
    # loaded (v1.1, against the Calibrate plate)
    fg_level: float = 20.0          # a plate cell this far from the (gain-scaled) plate is foreground
    fg_min: float = 0.05            # share of such cells at the rope's end
    loaded_window: int = 12         # over a rope's last N seen samples ...
    loaded_share: float = 0.3       # ... at least this share with a dancer
    fg_radius: float = 40.0         # the disc at the end: radius, px ...
    fg_ahead: float = 20.0          # ... centred this far past the end, px
    sat_level: float = 245.0        # saturated wall: grey level
    sat_walk: int = 300             # a rope's end walks on this far through saturated wall, px (0 = off)
    clip_dn: float = 250.0          # plate cells this bright are clipped (the lit oval) ...
    below_white: float = 22.0       # ... where a cell this far under white is foreground
    gain_range: Tuple[float, float] = (0.25, 4.0)  # frame / plate brightness; at a bound the plate is refused
    min_clip_gain: float = 0.6      # a plate with a clipped area is refused on a frame darker than this x it
    # the wall learned from the stream (v1.1's background: a median of frames; the dancers move, the wall stays)
    wall: str = "auto"              # auto: Calibrate's plate when usable, else the stream's; plate; stream
    wall_ds: int = 4                # at 1/N of the frame (the plate's scale)
    wall_frames: int = 60           # the median of at most N frames ...
    wall_fast: int = 15             # ... the first N one every wall_fast_s ...
    wall_fast_s: float = 1.0
    wall_slow_s: float = 4.0        # ... then one every N s (replacing the fast ones first): minutes of wall
    wall_min: int = 10              # usable from N frames
    wall_refresh_s: float = 5.0     # the median recomputed every N s while the fast frames come in ...
    wall_slow_refresh_s: float = 20.0   # ... every N s after (a frame every wall_slow_s) ...
    wall_spare_refresh_s: float = 60.0  # ... and every N s while Calibrate's plate is the one in use
    wall_gain_every: int = 5        # the frame / wall brightness ratio from one sample in N (the shares read
                                    # the frame around each end only)
    wall_band: int = 20             # ... N rows of it per sample at wall_frames frames (more rows with fewer:
                                    # the same bounded cost on the worker)
    wall_mask_px: float = 90.0      # around a loaded rope's end a frame brings the wall it replaces, not the
                                    # dancer (one who keeps still is not taken for the wall); 0 = off
    # live following (live_ropes)
    window: float = 8.0             # rays within this of a rope followed at the previous sample, degrees
    full_every: int = 10            # a discovery scan every N samples
    keep_lost: int = 5              # a missed rope's window kept, samples
    rstep: int = 2                  # px between two points along a ray
    coarse: float = 0.5             # discovery scan ray spacing, degrees ...
    coarse_rstep: int = 4           # ... and px along a ray
    seed: float = 1.5               # a discovery peak seeds a fine window of +- this, degrees
    roi_margin: int = 16            # line response context around the windows' box, px
    reach_px: float = 300.0         # between discovery samples a window's rays are read up to this far past
                                    # its rope's last end (a rope that reaches it: read whole at once); 0 = whole
    # anchors, learned live
    learn_ds: int = 2               # the stack is at 1/learn_ds size
    learn_every: int = 2            # learning: one sample in N into the stack
    follow_learn_s: float = 1.0     # following: a full-frame response into the stack every N s at most
    learn_frames: int = 150         # the stack's length (rolling)
    learn_min: int = 40             # frames before the first search
    search_every: int = 20          # new frames between two searches ...
    search_every_settled: int = 60  # ... once settled: settle_searches searches in a row found nothing new, no
    settle_searches: int = 3        # anchor moved settle_move_px, no candidate away from the anchors seen on
                                    # min_seen of the stack (a rope hanging there that may start to swing: back
                                    # to search_every), every anchor's ropes seen within lost_s
    settle_move_px: float = 2.0
    lost_s: float = 30.0
    search_duty: float = 0.5        # once settled, a search (on its thread) works at most this share of the time
    median_frames: int = 64         # the temporal median / MAD from this many frames of the stack
    z: float = 3.0                  # a pixel kept at z x its own noise (v1.1: 2 at full size)
    hough_theta: float = 0.5        # Hough angle step, degrees (v1.1: 0.25)
    noise_floor: float = 0.75       # least noise, grey levels
    votes: int = 150                # Hough votes for a line (full-size px)
    hough_len: int = 150            # least segment length (full-size px)
    max_gap: int = 25
    pad: int = 800                  # anchors may be this far off-frame, px
    acc_cell: float = 4.0           # the vote's cell, px
    max_anchors: int = 6
    anchor_min: float = 0.25        # next anchor's votes vs the first
    assign_px: float = 25.0         # segment line to anchor, at most
    tol: float = 3.0                # refinement: a line within this, px
    min_seen: float = 0.2           # anchor kept: a rope on this share of the stack ...
    min_swing: float = 3.0          # ... its angle spread over this, degrees (10th to 90th percentile, over the
                                    # whole stack or its newest third or sixth)
    val_dtheta: float = 0.25        # validation rays, degrees
    split_px: float = 8.0           # a second anchor from one vote lies at least this far across the ropes
    same_px: float = 12.0           # a found anchor this close across a known one's ropes ...
    same_along_px: float = 80.0     # ... and this close along them is that one (moved when better seen)
    better_spread: float = 2.0      # ... moved there when its lines spread this many degrees more
    confirm_samples: int = 20       # a new anchor followed unpublished this many samples (zref)
    line_every: int = 2             # following: a sub-pixel line along each seen rope every N samples ...
    line_skip: float = 60.0         # ... from this far past the anchor to 30 px short of the end ...
    line_buffer: int = 1500         # ... the last N lines of an anchor kept ...
    refine_every: int = 50          # ... and every N samples the point they pass through (trimmed at tol)
    refine_min_px: float = 1.0      # moves the anchor when this far ...
    refine_spread: float = 10.0     # ... and those lines spread over this many degrees (along-rope error ~
                                    # lateral bias / sin(spread): 08/10 mur 5 at 4-7 degrees walked 50 px off)
    search_thread: bool = True      # searches on their own thread (False: inline, released on the clock ...
    inline_search_s: float = 0.0    # ... this long after they started; 0: their measured duration)
    cv_pool: bool = False           # False: no OpenCV call of the finder uses OpenCV's thread pool (blur by
                                    # sepFilter2D, remaps and resizes in pieces it runs on the calling thread):
                                    # its threads spin ~2-3 ms of CPU after each call they serve, and while the
                                    # finder holds the pool the frame thread's own calls run on one thread.
                                    # True: GaussianBlur and whole remaps (faster per sample on an idle box).
                                    # OpenCV has no per-thread thread count (setNumThreads is process-wide).


# ---------------------------------------------------------------------------------------------- response
_DIL3 = np.ones((3, 3), np.uint8)


_GAUSS = cv2.getGaussianKernel(7, 0.8, cv2.CV_64F)        # GaussianBlur's own for sigma 0.8 on 8 bits
_X8 = np.minimum(255, np.arange(256) * 8).astype(np.uint8)
_CV_SERIAL_PX = 65535       # OpenCV runs a remap / resize of fewer output pixels than this on the calling thread


def line_response(gray: np.ndarray, ksize: int = 7, pool: bool = False) -> np.ndarray:
    """Darkness of thin dark lines, uint8: blur 0.8, ksize elliptic closing minus the blur, x 8, dilated
    3x3 (v1.1's response, as live_ropes.cv_response).  ``pool`` False: the blur by sepFilter2D, which does
    not use OpenCV's thread pool (GaussianBlur does: +-1 grey level on 0.7 % of the pixels)."""
    if pool:
        b = cv2.GaussianBlur(gray, (0, 0), 0.8)
    else:
        b = cv2.sepFilter2D(gray, -1, _GAUSS, _GAUSS, borderType=cv2.BORDER_REFLECT_101)
    closed = cv2.morphologyEx(b, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (ksize, ksize)))
    return cv2.dilate(cv2.LUT(cv2.subtract(closed, b), _X8), _DIL3)   # x 8 saturated, as cv2.multiply


def _remap(src: np.ndarray, mp: np.ndarray, pool: bool) -> np.ndarray:
    """Nearest-pixel remap (0 outside); without ``pool`` in pieces OpenCV runs on this thread."""
    rows = max(1, _CV_SERIAL_PX // max(1, mp.shape[1]))
    if pool or mp.shape[0] <= rows:
        return cv2.remap(src, mp, None, cv2.INTER_NEAREST, borderMode=cv2.BORDER_CONSTANT, borderValue=0)
    return np.concatenate([cv2.remap(src, mp[r:r + rows], None, cv2.INTER_NEAREST, borderMode=cv2.BORDER_CONSTANT,
                                     borderValue=0) for r in range(0, mp.shape[0], rows)])


def _area(img: np.ndarray, ds: int, pool: bool = False) -> np.ndarray:
    """``img`` (cropped to a multiple of ds) at 1/ds, INTER_AREA (block means); without ``pool`` in row bands
    OpenCV runs on this thread (exact: whole blocks)."""
    h, w = img.shape[0] // ds, img.shape[1] // ds
    img = img[:h * ds, :w * ds]
    rows = max(1, _CV_SERIAL_PX // max(1, w))
    if pool or h <= rows:
        return cv2.resize(img, (w, h), interpolation=cv2.INTER_AREA)
    return np.concatenate([cv2.resize(img[r * ds:(r + rows) * ds], (w, min(rows, h - r)),
                                      interpolation=cv2.INTER_AREA) for r in range(0, h, rows)])


def _merge_boxes(boxes: List[List[int]], m: int) -> List[List[int]]:
    """Integer boxes [x0, x1, y0, y1) merged while one box (with its margin m) costs no more than two."""
    def cost(b):
        return (b[1] - b[0] + 2 * m) * (b[3] - b[2] + 2 * m)
    out = [list(b) for b in boxes]
    merged = True
    while merged and len(out) > 1:
        merged = False
        for i in range(len(out)):
            for j in range(i + 1, len(out)):
                a, b = out[i], out[j]
                u = [min(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), max(a[3], b[3])]
                if cost(u) <= cost(a) + cost(b):
                    out[i] = u
                    del out[j]
                    merged = True
                    break
            if merged:
                break
    return out


def respond_boxes(gray: np.ndarray, canvas: np.ndarray, boxes, ksize: int, m: int, pool: bool = False) -> float:
    """The line response written into ``canvas`` inside each box (float x0, x1, y0, y1: every pixel a
    nearest-pixel ray point may read), each made from the box plus m px of context (exact: the response
    reaches 10 px); -> the share of the frame computed."""
    H, W = gray.shape[:2]
    ib = []
    for x0, x1, y0, y1 in boxes:
        bx0, bx1 = max(0, int(math.floor(x0)) - 1), min(W, int(math.ceil(x1)) + 2)
        by0, by1 = max(0, int(math.floor(y0)) - 1), min(H, int(math.ceil(y1)) + 2)
        if bx1 > bx0 and by1 > by0:
            ib.append([bx0, bx1, by0, by1])
    area = 0
    for bx0, bx1, by0, by1 in _merge_boxes(ib, m):
        cx0, cx1, cy0, cy1 = max(0, bx0 - m), min(W, bx1 + m), max(0, by0 - m), min(H, by1 + m)
        r = line_response(gray[cy0:cy1, cx0:cx1], ksize, pool)
        canvas[by0:by1, bx0:bx1] = r[by0 - cy0:by1 - cy0, bx0 - cx0:bx1 - cx0]
        area += (cx1 - cx0) * (cy1 - cy0)
    return area / float(W * H)


def _gray_of(frame: np.ndarray) -> np.ndarray:
    """A gray copy the caller owns.  A mono camera expanded to BGR has R == G == B: channel 0 is the gray
    (the pipeline's P-1 rule), no conversion."""
    if frame.ndim == 2:
        g = frame.copy()
    elif frame.ndim == 3 and frame.shape[2] == 1:
        g = frame[:, :, 0].copy()
    elif frame.ndim == 3:
        g = cv2.extractChannel(frame, 0)
    else:
        raise ValueError(f"frame of shape {frame.shape}")
    if g.dtype != np.uint8:
        g = cv2.convertScaleAbs(g, alpha=255.0 / 65535.0) if g.dtype == np.uint16 else g.astype(np.uint8)
    return g


# ---------------------------------------------------------------------------------------------- rays
class CvPolar:
    """Rays from one anchor as cv2.remap maps (nearest pixel, every ``rstep`` px), numpy after (live_ropes).

    The rays span +-span degrees around the direction from the anchor to the frame's centre: no
    orientation is assumed."""

    CHUNK_PX = 256

    def __init__(self, ax: float, ay: float, w: int, h: int, span: float, dtheta: float, rstep: int = 2,
                 pool: bool = False):
        self.ax, self.ay, self.rstep = float(ax), float(ay), int(rstep)
        self.pool = pool
        centre = math.degrees(math.atan2(h / 2 - ay, w / 2 - ax))
        self.theta = np.arange(centre - span, centre + span + 1e-9, dtheta)
        self.dtheta = float(dtheta)
        rmax = int(math.hypot(w, h) + math.hypot(min(ax, 0) - max(ax - w, 0), min(ay, 0) - max(ay - h, 0))) + 2
        r = np.arange(0, rmax, self.rstep, dtype=np.float32)
        t = np.radians(self.theta).astype(np.float32)
        mx = self.ax + np.cos(t)[:, None] * r[None, :]
        my = self.ay + np.sin(t)[:, None] * r[None, :]
        rx, ry = np.rint(mx), np.rint(my)
        inside = (rx >= 0) & (rx < w) & (ry >= 0) & (ry < h)
        cols = np.flatnonzero(inside.any(axis=0))
        first, last = (int(cols.min()), int(cols.max()) + 1) if cols.size else (0, 1)
        self.c0 = first          # the columns before any ray enters the frame carry nothing
        mx, my, inside = mx[:, first:last], my[:, first:last], inside[:, first:last]
        # nearest-pixel remap maps in fixed point (bit-identical to the float maps, half the memory)
        self.map = cv2.convertMaps(np.ascontiguousarray(mx, np.float32), np.ascontiguousarray(my, np.float32),
                                   cv2.CV_16SC2, nninterpolation=True)[0]
        self.insf = inside.astype(np.float32)
        self.n = np.cumsum(inside, axis=1, dtype=np.uint16)
        xs = np.where(inside, mx, np.nan)
        ys = np.where(inside, my, np.nan)
        with np.errstate(all="ignore"):
            self.box = np.stack([_lo(xs, 1), _hi(xs, 1), _lo(ys, 1), _hi(ys, 1)], 1)
            # the same per piece of CHUNK_PX along the rays: a window's line response is made in these boxes,
            # not in the bounding box of the whole wedge (about half its area)
            cols = self.chunk_cols = max(1, int(round(self.CHUNK_PX / self.rstep)))
            self.cbox = np.stack([np.stack([_lo(xs[:, j:j + cols], 1), _hi(xs[:, j:j + cols], 1),
                                            _lo(ys[:, j:j + cols], 1), _hi(ys[:, j:j + cols], 1)], 1)
                                  for j in range(0, xs.shape[1], cols)], 1).astype(np.float32)
        self.den = self.inv = None
        self.den_k = None
        self.last_sigma = 1.0
        self.last_trunc = np.zeros(0, bool)     # score(lim=...): rays whose best point is at their limit

    @property
    def nbytes(self) -> int:
        return sum(a.nbytes for a in (self.map, self.insf, self.n, self.den, self.inv, self.box, self.cbox)
                   if a is not None)

    def _cache(self, bg_rays: int, min_len: float) -> None:
        if self.den_k == (bg_rays, min_len):
            return
        self.den = np.maximum(cv2.blur(self.insf, (1, bg_rays), borderType=cv2.BORDER_REFLECT), 1e-3)
        # z = cumsum * inv / sigma; inv is 0 where the in-frame prefix is shorter than min_len (v1.1: -inf;
        # a real rope has z > 0, so the argmax and the peaks are the same)
        n = self.n.astype(np.float32)
        inv = np.sqrt(self.rstep) / np.sqrt(np.maximum(n, 1.0))
        inv[n * self.rstep < min_len] = 0.0
        self.inv = inv.astype(np.float32)
        self.den_k = (bg_rays, min_len)

    def roi(self, rows: np.ndarray) -> Optional[Tuple[float, float, float, float]]:
        """Bounding box (x0, x1, y0, y1) of the in-frame points of these rays (None: none in frame)."""
        b = self.box[rows]
        b = b[np.isfinite(b[:, 0])]
        if not len(b):
            return None
        return float(b[:, 0].min()), float(b[:, 1].max()), float(b[:, 2].min()), float(b[:, 3].max())

    @staticmethod
    def _runs(rows: np.ndarray):
        """Contiguous runs of ``rows``: [(first ray, end ray, first position in rows, end position)]."""
        br = np.flatnonzero(np.diff(rows) != 1)
        p0, p1 = np.r_[0, br + 1], np.r_[br + 1, len(rows)]
        return [(int(rows[a]), int(rows[b - 1]) + 1, int(a), int(b)) for a, b in zip(p0, p1)]

    def col_of(self, r: float) -> int:
        """The number of ray columns (from the first) that reach radius r px."""
        return int(min(self.map.shape[1], max(1, math.ceil(r / self.rstep) - self.c0 + 1)))

    def rows_lims(self, seeds: Sequence[Tuple[float, int, Optional[float]]]):
        """rows_near for seeds (theta, r, reach px or None = the whole ray) -> (rows, per row the columns to
        read) or (None, None)."""
        if not seeds:
            return None, None
        n, full = len(self.theta), self.map.shape[1]
        lim = np.zeros(n, np.int32)
        th0 = float(self.theta[0])
        for t, r, reach in seeds:
            x = int(round((t - th0) / self.dtheta))
            lo, hi = max(0, x - r), min(n, x + r + 1)
            if hi > lo:
                lim[lo:hi] = np.maximum(lim[lo:hi], full if reach is None else self.col_of(reach))
        rows = np.flatnonzero(lim)
        return (rows, lim[rows]) if len(rows) else (None, None)

    def roi_pieces(self, rows: np.ndarray, lim: Optional[np.ndarray] = None,
                   lim_from: Optional[np.ndarray] = None) -> List[Tuple[float, float, float, float]]:
        """Boxes (x0, x1, y0, y1) holding the in-frame points of these rays: per contiguous run of rays, one
        per CHUNK_PX along them; with ``lim`` (columns per row) only the pieces a run reads (its largest
        limit), with ``lim_from`` only those beyond it."""
        out = []
        cols = self.chunk_cols
        for lo, hi, a, b in self._runs(rows):
            j1 = self.cbox.shape[1] if lim is None else -(-int(lim[a:b].max()) // cols)
            j0 = 0 if lim_from is None else -(-int(lim_from[a:b].max()) // cols)
            if j1 <= j0:
                continue
            bx = self.cbox[lo:hi, j0:j1]
            with np.errstate(all="ignore"):
                x0, x1 = _lo(bx[:, :, 0], 0), _hi(bx[:, :, 1], 0)
                y0, y1 = _lo(bx[:, :, 2], 0), _hi(bx[:, :, 3], 0)
            for j in np.flatnonzero(np.isfinite(x0)):
                out.append((float(x0[j]), float(x1[j]), float(y0[j]), float(y1[j])))
        return out

    def score(self, resp: np.ndarray, bg_rays: int, min_len: float, rows: Optional[np.ndarray] = None,
              zmin: Optional[float] = None, sigma: Optional[float] = None, lim: Optional[np.ndarray] = None):
        """-> (z, end_r, cover) over the rays ``rows`` (None = all); cover only where z >= zmin (else 0).
        ``sigma`` given: the noise level to use (else estimated here, kept in ``last_sigma``).  ``lim``
        (columns per row): a run of rays is read up to its largest limit only; ``last_trunc`` then says
        which rays' best point is at that limit (the rope may go on)."""
        self._cache(bg_rays, min_len)
        full = self.map.shape[1]
        if rows is None:
            blocks = [(0, len(self.theta), full)]
        else:  # contiguous runs of the asked rays
            blocks = [(lo, hi, full if lim is None else int(lim[a:b].max())) for lo, hi, a, b in self._runs(rows)]
        ds, sub = [], []
        for lo, hi, c1 in blocks:
            p = _remap(resp, self.map[lo:hi, :c1], self.pool).astype(np.float32)
            insf = self.insf[lo:hi, :c1]
            p *= insf
            d = p - cv2.blur(p, (1, bg_rays), borderType=cv2.BORDER_REFLECT) / self.den[lo:hi, :c1]
            d *= insf
            ds.append(d)
            if sigma is None:
                sub.append(d[::3, ::5][insf[::3, ::5] > 0])
        trunc = []
        if sigma is None:
            vals = np.concatenate(sub) if sub else np.zeros(0, np.float32)
            if vals.size:
                med = float(np.median(vals))
                sigma = max(float(1.4826 * np.median(np.abs(vals - med))), 1e-3)
            else:
                sigma = 1.0
        self.last_sigma = sigma
        zs, rs, cvs = [], [], []
        for (lo, hi, c1), d in zip(blocks, ds):
            z = np.cumsum(d, axis=1)
            z *= self.inv[lo:hi, :c1]
            best = np.argmax(z, axis=1)
            ar = np.arange(len(best))
            zb = z[ar, best] / sigma
            cover = np.zeros(len(best), np.float32)
            cand = ar if zmin is None else np.flatnonzero(zb >= zmin)
            if len(cand):
                col = np.arange(d.shape[1])
                m = (d[cand] > 0) & (self.insf[lo:hi, :c1][cand] > 0) & (col[None, :] <= best[cand, None])
                cover[cand] = m.sum(axis=1) / np.maximum(self.n[lo:hi][cand, best[cand]].astype(np.float32), 1.0)
            zs.append(zb)
            cvs.append(cover)
            rs.append((best + self.c0).astype(np.float32) * self.rstep)
            trunc.append(np.full(len(best), c1 < full) & (best >= c1 - 3))
        self.last_trunc = np.concatenate(trunc)
        return np.concatenate(zs), np.concatenate(rs), np.concatenate(cvs)

    def point(self, theta_deg: float, r: float) -> Tuple[float, float]:
        t = math.radians(theta_deg)
        return self.ax + math.cos(t) * r, self.ay + math.sin(t) * r

    def rows_near(self, seeds: Sequence[Tuple[float, int]]) -> Optional[np.ndarray]:
        """The rays within ``r`` rays of each seed angle (seeds: (theta, r))."""
        if not seeds:
            return None
        th0 = float(self.theta[0])
        sel = np.unique(np.concatenate([np.arange(x - r, x + r + 1)
                                        for x, r in ((int(round((t - th0) / self.dtheta)), r) for t, r in seeds)]))
        sel = sel[(sel >= 0) & (sel < len(self.theta))]
        return sel if len(sel) else None


def _lo(a: np.ndarray, axis: int) -> np.ndarray:
    """``np.nanmin`` without its « All-NaN slice » warning (NaN there: rays with no in-frame point).  Not
    ``warnings.catch_warnings``: it rewrites the process-wide filter list, and this runs on the rope thread and
    its search thread at once."""
    return np.fmin.reduce(a, axis=axis)


def _hi(a: np.ndarray, axis: int) -> np.ndarray:
    """``np.nanmax``, likewise."""
    return np.fmax.reduce(a, axis=axis)


def ray_peaks(z: np.ndarray, cover: np.ndarray, zmin: float, cov_min: float, nms: int) -> List[int]:
    """Rays that are a rope: z >= zmin, dark on cov_min of the length, the best within +-nms rays."""
    zz = np.where(np.isfinite(z) & (cover >= cov_min), z, -np.inf)
    padded = np.pad(zz, nms, constant_values=-np.inf)
    win = np.lib.stride_tricks.sliding_window_view(padded, 2 * nms + 1).max(axis=1)
    return [int(i) for i in np.flatnonzero((zz >= zmin) & (zz == win))]


# ---------------------------------------------------------------------------------------------- anchors
def _zscore_thresholds(stack: np.ndarray, z: float, floor: float, max_frames: int,
                       pace: Callable[[], None] = lambda: None):
    """Per pixel, the response level a frame must reach to stand out of its history: median + z x MAD
    noise (>= floor x 8), as uint8 thresholds and a mask of pixels that never can (threshold > 255).
    The median / MAD come from at most ``max_frames`` frames spread over the stack, in row blocks."""
    k = len(stack)
    sub_idx = np.unique(np.linspace(0, k - 1, min(k, max_frames)).round().astype(int))
    h, w = stack.shape[1:]
    thr = np.empty((h, w), np.float32)
    for y0 in range(0, h, 96):
        blk = stack[sub_idx, y0:y0 + 96]
        med = np.median(blk, axis=0).astype(np.float32)
        mad = np.median(np.abs(blk.astype(np.int16) - med.astype(np.int16)), axis=0).astype(np.float32)
        thr[y0:y0 + 96] = med + z * np.maximum(1.4826 * mad, floor * 8.0)
        pace()
    thr = np.ceil(thr)
    never = (thr > 255).astype(np.uint8) * 255
    return np.minimum(thr, 255).astype(np.uint8), cv2.bitwise_not(never)


def _segments(binary: np.ndarray, votes: int, min_len: int, max_gap: int, theta_deg: float = 0.25) -> np.ndarray:
    segs = cv2.HoughLinesP(binary, rho=1, theta=math.radians(theta_deg), threshold=max(1, int(votes)),
                           minLineLength=max(1, int(min_len)), maxLineGap=max(1, int(max_gap)))
    return np.zeros((0, 4), np.float32) if segs is None else segs[:, 0, :].astype(np.float32)


def _vote_lines(segs_all: Sequence[np.ndarray], w: int, h: int, pad: float, scale: float) -> np.ndarray:
    """Each segment draws its whole infinite line on a padded canvas, weight = its length; drawn, not
    added, inside one frame (a rope cut into pieces votes once per frame)."""
    cw, ch = int((w + 2 * pad) * scale), int((h + 2 * pad) * scale)
    acc = np.zeros((ch, cw), np.float32)
    layer = np.zeros_like(acc)
    diag = float(math.hypot(cw, ch))
    for segs in segs_all:
        if not len(segs):
            continue
        layer[:] = 0
        for x1, y1, x2, y2 in segs:
            dx, dy = x2 - x1, y2 - y1
            n = float(math.hypot(dx, dy))
            if n < 1:
                continue
            ux, uy = dx / n, dy / n
            cx, cy = ((x1 + x2) / 2 + pad) * scale, ((y1 + y2) / 2 + pad) * scale
            cv2.line(layer, (int(cx - ux * diag), int(cy - uy * diag)), (int(cx + ux * diag), int(cy + uy * diag)),
                     float(n), 1, cv2.LINE_8)
        acc += layer
    return acc


def _line_dists(ax: float, ay: float, segs: np.ndarray) -> np.ndarray:
    if len(segs) == 0:
        return np.zeros(0, np.float32)
    x1, y1, x2, y2 = segs.T
    dx, dy = x2 - x1, y2 - y1
    n = np.maximum(np.hypot(dx, dy), 1.0)
    return np.abs(dy * (ax - x1) - dx * (ay - y1)) / n


def _coarse_anchors(segs_all, w, h, pad, scale, assign_px, max_anchors, anchor_min) -> List[dict]:
    """Anchors one at a time; each one's segments leave the vote before the next peak (stage 3)."""
    remaining = [np.ones(len(s), bool) for s in segs_all]
    anchors: List[dict] = []
    peak0 = 0.0
    for _ in range(max_anchors):
        acc = _vote_lines([s[m] for s, m in zip(segs_all, remaining)], w, h, pad, scale)
        sm = cv2.GaussianBlur(acc, (0, 0), 2.0)
        _, val, _, (px, py) = cv2.minMaxLoc(sm)
        if val <= 0 or (anchors and val < anchor_min * peak0):
            break
        if not anchors:
            peak0 = float(val)
        ax, ay = px / scale - pad, py / scale - pad
        for s, m in zip(segs_all, remaining):
            m &= ~(_line_dists(ax, ay, s) <= assign_px)
        anchors.append({"x": float(ax), "y": float(ay), "votes": float(val), "rel": float(val / peak0)})
    return anchors


def _fit_line(resp: np.ndarray, seg: np.ndarray, half: int, step: float, min_len: float, rms_max: float = 0.0):
    """Sub-pixel line of a dark rope near a Hough segment: across the segment every ``step`` px, the
    response-weighted centre of +-``half`` px; a total-least-squares line through the centres.
    -> (centre, unit direction, rms px) or None."""
    x1, y1, x2, y2 = (float(v) for v in seg)
    L = float(math.hypot(x2 - x1, y2 - y1))
    if L < min_len:
        return None
    ux, uy = (x2 - x1) / L, (y2 - y1) / L
    nx, ny = -uy, ux
    hgt, wid = resp.shape
    s = np.arange(0.0, L, step)
    o = np.arange(-half, half + 1, dtype=np.float32)
    xi = np.rint(x1 + ux * s[:, None] + nx * o[None, :]).astype(np.int32)
    yi = np.rint(y1 + uy * s[:, None] + ny * o[None, :]).astype(np.int32)
    ok = ((xi >= 0) & (xi < wid) & (yi >= 0) & (yi < hgt)).all(axis=1)
    if ok.sum() < 8:
        return None
    v = resp[yi[ok], xi[ok]].astype(np.float32)
    v = np.maximum(v - np.median(v, axis=1, keepdims=True), 0)
    wsum = v.sum(axis=1)
    good = wsum > 0
    if good.sum() < 8:
        return None
    off = (v[good] * o[None, :]).sum(axis=1) / wsum[good]
    pts = np.stack([x1 + ux * s[ok][good] + nx * off, y1 + uy * s[ok][good] + ny * off], axis=1)
    c = pts.mean(axis=0)
    _, sv, vt = np.linalg.svd(pts - c, full_matrices=False)
    return c, vt[0], float(sv[1] / math.sqrt(len(pts)))


def _point_of_lines(C: np.ndarray, D: np.ndarray) -> np.ndarray:
    """The point nearest (least squares) to the lines (centres C, unit directions D)."""
    N = np.stack([-D[:, 1], D[:, 0]], axis=1)
    A = np.einsum("ni,nj->ij", N, N)
    b = np.einsum("ni,nj,nj->i", N, N, C)
    return np.linalg.lstsq(A, b, rcond=None)[0]


def _dists(p: np.ndarray, C: np.ndarray, D: np.ndarray) -> np.ndarray:
    return np.abs((p[0] - C[:, 0]) * -D[:, 1] + (p[1] - C[:, 1]) * D[:, 0])


def _direction(D: np.ndarray) -> Tuple[np.ndarray, float]:
    """Mean direction of unoriented lines (unit vector) and their angle spread (10th to 90th percentile)."""
    _, vec = np.linalg.eigh(np.einsum("ni,nj->ij", D, D))
    u = vec[:, -1]
    rel = np.degrees(np.arctan2(D[:, 0] * u[1] - D[:, 1] * u[0], D @ u))
    rel = (rel + 90.0) % 180.0 - 90.0
    return u, float(np.percentile(rel, 90) - np.percentile(rel, 10))


def _offsets(dx: float, dy: float, u) -> Tuple[float, float]:
    """(across, along) of the vector (dx, dy) against the unit direction u, absolute values."""
    return abs(dx * u[1] - dy * u[0]), abs(dx * u[0] + dy * u[1])


def _refine_anchor(an: dict, segs_all, stack, assign_px: float, tol: float, fit: dict, rng,
                   split_px: float) -> List[dict]:
    """A coarse anchor to the pixel, split when its lines meet at two points (stage 4, v1.1's sequential
    RANSAC over pairs of sub-pixel lines from different frames, vectorised).  A second point must lie
    ACROSS the ropes from the first (two ropes tied side by side on the roof edge), >= ``split_px``: one
    along them is the same anchor seen with too little swing (the along-rope position is the weak one)."""
    C, D, F = [], [], []
    for fi, segs in enumerate(segs_all):
        if not len(segs):
            continue
        near = segs[_line_dists(an["x"], an["y"], segs) <= assign_px * 1.6]
        for sg in near:
            fl = _fit_line(stack[fi], sg, **fit)
            if fl is not None and fl[2] <= fit["rms_max"]:
                C.append(fl[0])
                D.append(fl[1])
                F.append(fi)
    if len(C) < 6:
        return [dict(an, refined=False, lines=len(C))]
    C, D, F = np.array(C), np.array(D), np.array(F)
    n = len(C)
    left = np.arange(n)
    found = []
    smin = math.sin(math.radians(2.0))
    while len(left) >= 6 and len(found) < 3:
        Cl, Dl, Fl = C[left], D[left], F[left]
        i = rng.integers(0, len(left), 400)
        j = rng.integers(0, len(left), 400)
        ok = i != j
        if len(np.unique(Fl)) > 1:
            ok &= Fl[i] != Fl[j]
        d1, d2, c1, c2 = Dl[i], Dl[j], Cl[i], Cl[j]
        den = d1[:, 0] * d2[:, 1] - d1[:, 1] * d2[:, 0]
        ok &= np.abs(den) >= smin
        t = ((c2[:, 0] - c1[:, 0]) * d2[:, 1] - (c2[:, 1] - c1[:, 1]) * d2[:, 0]) / np.where(ok, den, 1.0)
        P = c1 + t[:, None] * d1
        ok &= np.hypot(P[:, 0] - an["x"], P[:, 1] - an["y"]) <= 3 * assign_px
        P = P[ok]
        if not len(P):
            break
        dist = np.abs((P[:, None, 0] - Cl[None, :, 0]) * -Dl[None, :, 1] +
                      (P[:, None, 1] - Cl[None, :, 1]) * Dl[None, :, 0])
        cnt = (dist <= tol).sum(axis=1)
        b = int(np.argmax(cnt))
        if cnt[b] < max(6, 0.15 * n):
            break
        inl = dist[b] <= tol
        p = _point_of_lines(Cl[inl], Dl[inl])
        inl = _dists(p, Cl, Dl) <= tol
        if inl.sum() < 2:
            break
        p = _point_of_lines(Cl[inl], Dl[inl])
        u, spread = _direction(Dl[inl])
        found.append((p, int(inl.sum()), len(np.unique(Fl[inl])), u, spread))
        left = left[~inl]
    if not found:
        return [dict(an, refined=False, lines=n)]
    out = []
    for p, k, f, u, spread in found:
        if out and _offsets(p[0] - out[0]["x"], p[1] - out[0]["y"], out[0]["dir"])[0] < split_px:
            continue
        out.append(dict(an, x=float(p[0]), y=float(p[1]), refined=True, lines=k, line_frames=f,
                        coarse=[an["x"], an["y"]], dir=[float(u[0]), float(u[1])], spread=spread))
    return out


def search_anchors(stack: np.ndarray, frame_size: Tuple[int, int], p: RopeParams,
                   seed: int = 0, pace: Optional[Callable[[], None]] = None,
                   known: Sequence[dict] = ()) -> List[dict]:
    """Anchors from a stack of line responses at 1/p.learn_ds size (time order), in full-frame px.
    ``pace``: called between pieces of work (a search thread may sleep there).  ``known``: anchors (x, y, dir,
    full-frame px) whose candidates are not validated (``known`` True, not kept: a settled search looks for
    new ones only).

    -> every candidate: {x, y, seen, swing, kept, lines, ...}; ``kept`` = a rope of it swings."""
    pace = pace or (lambda: None)
    s = 1.0 / p.learn_ds
    K, h, w = stack.shape
    W, H = frame_size
    thr, can = _zscore_thresholds(stack, p.z, p.noise_floor, p.median_frames, pace)
    segs_all = []
    for r in stack:
        binary = cv2.bitwise_and(cv2.compare(r, thr, cv2.CMP_GE), can)
        segs_all.append(_segments(binary, p.votes * s, p.hough_len * s, p.max_gap * s, p.hough_theta))
        pace()
    pad_s, assign_s = p.pad * s, p.assign_px * s
    coarse = _coarse_anchors(segs_all, w, h, pad_s, 1.0 / (p.acc_cell * s), assign_s, p.max_anchors, p.anchor_min)
    rng = np.random.default_rng(seed)
    fit = {"half": max(2, int(math.ceil(5 * s))), "step": 6.0 * s, "min_len": 30.0 * s, "rms_max": 1.5 * s}
    refined: List[dict] = []
    for an in coarse:
        for q in _refine_anchor(an, segs_all, stack, assign_s, p.tol * s, fit, rng, p.split_px * s):
            if any(math.hypot(q["x"] - o["x"], q["y"] - o["y"]) < p.tol * s * 2 for o in refined):
                continue
            refined.append(q)
    # stage 5: a rope of it swings
    bg_rays = max(3, int(round(2 * p.bg / p.val_dtheta)) | 1)
    nms = max(1, int(round(p.nms / p.val_dtheta)))
    vstep = max(1, K // 75)
    for an in refined:
        fx, fy = (an["x"] + 0.5) / s - 0.5, (an["y"] + 0.5) / s - 0.5
        if any(o[0] <= p.same_px and o[1] <= p.same_along_px
               for o in (_offsets(fx - a["x"], fy - a["y"], a.get("dir") or an.get("dir") or [0.0, 1.0])
                         for a in known)):
            an.update(known=True, kept=False, seen=1.0, swing=0.0)
            continue
        pol = CvPolar(an["x"], an["y"], w, h, p.span, p.val_dtheta, 1, p.cv_pool)
        best_th, best_i, zs, seen, n = [], [], [], 0, 0
        for r in stack[::vstep]:
            pace()
            n += 1
            z, _, cover = pol.score(r, bg_rays, p.min_len * s, None, p.zmin)
            pk = ray_peaks(z, cover, p.zmin, p.coverage, nms)
            if pk:
                seen += 1
                zs += [float(z[j]) for j in pk]
                best_th.append(float(pol.theta[max(pk, key=lambda j: z[j])]))
                best_i.append(n)
        swing = float(np.percentile(best_th, 90) - np.percentile(best_th, 10)) if best_th else 0.0
        # ... or over the newest third: a rope that hung still most of the stack and swings now (08/10 mur 3:
        # the second dancer still for 130 s, then 20-50 degrees; the whole stack said 2.4)
        for part in (3, 6):
            recent = [th for th, i in zip(best_th, best_i) if i > n - n / part]
            if len(recent) >= 10:
                swing = max(swing, float(np.percentile(recent, 90) - np.percentile(recent, 10)))
        an.update(seen=seen / max(n, 1), swing=swing, zref_small=float(np.median(zs)) if zs else 0.0)
        an["kept"] = an["seen"] >= p.min_seen and swing >= p.min_swing
    out = []
    for an in refined:
        q = dict(an, x=(an["x"] + 0.5) / s - 0.5, y=(an["y"] + 0.5) / s - 0.5)   # pixel centres, full size
        if "coarse" in q:
            q["coarse"] = [(v + 0.5) / s - 0.5 for v in q["coarse"]]
        out.append(q)
    return out


class _Search:
    """One anchor search on a copy of the stack: on its own thread (live) or inline, released on the
    sample clock once its measured duration has gone by (replay: as the app would see it)."""

    def __init__(self, stack: np.ndarray, size: Tuple[int, int], p: RopeParams, t0: float, threaded: bool,
                 seed: int, duty: float = 1.0, known: Sequence[dict] = ()):
        self.t0 = t0
        self.result: Optional[List[dict]] = None
        self.error: Optional[BaseException] = None
        self.duration = 0.0
        self.cpu_s = 0.0
        self.release_s = p.inline_search_s
        self._done = threading.Event()
        self._args = (stack, size, p, seed)
        self._known = [dict(x=a["x"], y=a["y"], dir=a.get("dir")) for a in known]
        self._duty = duty if threaded else 1.0
        self._last = 0.0
        self._th = None
        if threaded:
            self._th = threading.Thread(target=self._run, name="RopeSearch", daemon=True)
            self._th.start()
        else:
            self._run()

    def _run(self) -> None:
        t = time.perf_counter()
        # its CPU: the process's when inline (replays: nothing else runs), else this thread's (OpenCV's pool
        # not counted: a lower bound)
        cpu = time.thread_time if self._th is not None else time.process_time
        c = cpu()
        self._last = time.perf_counter()
        try:
            self.result = search_anchors(*self._args, pace=self._pace if self._duty < 1.0 else None,
                                         known=self._known)
        except BaseException as exc:  # noqa: BLE001 - handed to the worker, which fails with it
            self.error = exc
        self.duration = time.perf_counter() - t
        self.cpu_s = cpu() - c
        self._args = None
        self._done.set()

    def _pace(self) -> None:
        """Sleep so that the search works at most ``duty`` of the time (the CPU it leaves to the frames)."""
        now = time.perf_counter()
        time.sleep(min(0.1, (now - self._last) * (1.0 / max(self._duty, 0.05) - 1.0)))
        self._last = time.perf_counter()

    def ready(self, now: float) -> bool:
        if self._th is not None:
            return self._done.is_set()
        return now >= self.t0 + (self.release_s or self.duration)

    def join(self, timeout: Optional[float] = None) -> None:
        if self._th is not None:
            self._th.join(timeout)


# ---------------------------------------------------------------------------------------------- tracks
class Tracks:
    """Ropes of one anchor group followed by angle (v1.1).

    1. Each track predicts its next angle from its last two (the swing); peaks and tracks are paired
       greedily by predicted-angle distance within ``gate``.
    2. What is left on both sides is paired by ANGLE ORDER when the counts agree: ropes of one anchor
       keep their order unless they cross, so a camera stall (2 s blind, the ropes jump 20-30 degrees)
       keeps every rope's name.
    3. A peak still left starts a new track; a track unseen for ``retire`` samples ends.
    4. Merged ropes (contact): a track unseen while a seen rope of the same group is within ``merge``
       degrees of its last angle is said to lie on it, for at most ``coast`` samples.
    Not v1.1: in step 1 a track unseen at the last sample pays ``penalty`` degrees against one that was
    seen, so two tracks on one rope do not take it in turns (``penalty`` 0: v1.1)."""

    def __init__(self, gate: float, retire: int, merge: float, coast: int, penalty: float = 0.0):
        self.gate, self.retire, self.merge, self.coast, self.penalty = gate, retire, merge, coast, penalty
        self.tr: Dict[int, dict] = {}  # id -> {theta, vel, miss}

    def assign(self, thetas: List[float], next_id: Callable[[], int]) -> Tuple[List[int], List[Tuple[int, int]]]:
        """-> (an id per peak, [(hidden track id, index of the peak it lies on)])."""
        pred = {t: d["theta"] + float(np.clip(d["vel"], -15.0, 15.0)) for t, d in self.tr.items()}
        # a track that was not seen at the last sample (hidden on another rope, or lost) pays ``penalty``: two
        # tracks on one rope would otherwise take it in turns (whichever predicts closer), the ghost's miss
        # count never grows, and it lives on as a third rope carried on the other (08/10 mur2 7, mur 4)
        pairs = sorted((abs(pred[t] - th) + (self.penalty if self.tr[t]["miss"] > 0 else 0.0), abs(pred[t] - th), j, t)
                       for j, th in enumerate(thetas) for t in pred)
        ids = [-1] * len(thetas)
        used: set = set()
        for _, cost, j, t in pairs:
            if cost > self.gate or ids[j] >= 0 or t in used:
                continue
            ids[j] = t
            used.add(t)
        left_p = sorted((thetas[j], j) for j in range(len(thetas)) if ids[j] < 0)
        left_t = sorted((pred[t], t) for t in self.tr if t not in used)
        if left_p and len(left_p) == len(left_t):
            # keep the order with the ropes already matched: the pairing must not cross one of them
            trial = {j: t for (_, j), (_, t) in zip(left_p, left_t)}
            order = sorted([(thetas[j], self.tr[t]["theta"]) for j, t in enumerate(ids) if t >= 0] +
                           [(thetas[j], self.tr[t]["theta"]) for j, t in trial.items()])
            olds = [o for _, o in order]
            if olds == sorted(olds):
                for j, t in trial.items():
                    ids[j] = t
                    used.add(t)
        hidden: List[Tuple[int, int]] = []
        for t in list(self.tr):
            if t in used:
                continue
            d = self.tr[t]
            d["miss"] += 1
            d["vel"] = 0.0
            if d["miss"] <= self.coast and thetas:
                j = int(np.argmin([abs(th - d["theta"]) for th in thetas]))
                if abs(thetas[j] - d["theta"]) <= self.merge:
                    hidden.append((t, j))
                    d["theta"] = thetas[j]  # it moves with the rope it lies on
                    continue
            if d["miss"] > self.retire:
                del self.tr[t]
        for j, th in enumerate(thetas):
            if ids[j] < 0:
                ids[j] = next_id()
                self.tr[ids[j]] = {"theta": th, "vel": 0.0, "miss": 0}
            else:
                d = self.tr[ids[j]]
                d["vel"], d["theta"], d["miss"] = th - d["theta"], th, 0
        return ids, hidden


def on_rope(c: dict, q: dict, anchors: Sequence[dict]) -> float:
    """Distance of rope c's end from rope q's line, when it lies along q's far half (or up to 60 px past
    q's end); else inf (v1.1)."""
    ax, ay = anchors[q["k"]]["x"], anchors[q["k"]]["y"]
    dx, dy = q["ex"] - ax, q["ey"] - ay
    L = float(math.hypot(dx, dy)) or 1.0
    t = ((c["ex"] - ax) * dx + (c["ey"] - ay) * dy) / L
    if t > L + 60 or t < 0.5 * L:
        return float("inf")
    return abs((c["ex"] - ax) * dy - (c["ey"] - ay) * dx) / L


class Loaded:
    """Is somebody on this rope? Over its last ``window`` seen samples: loaded when at least ``share`` of
    them had a dancer at the end (foreground share >= fg_min).  One sample decides nothing: on a white
    wall a white costume barely differs from the wall, while a spare rope stays near 0 (v1.1)."""

    def __init__(self, fg_min: float, window: int, share: float):
        self.fg_min, self.window, self.share = fg_min, window, share
        self.hist: Dict[int, List[bool]] = {}

    def __call__(self, rope: int, fg: Optional[float]) -> bool:
        hh = self.hist.setdefault(rope, [])
        if fg is not None:  # None: the rope is hidden on another one this sample
            hh.append(fg >= self.fg_min)
            del hh[:-self.window]
        return bool(hh) and sum(hh) / len(hh) >= self.share

    def forget(self, alive: set) -> None:
        for k in [k for k in self.hist if k not in alive]:
            del self.hist[k]


# ---------------------------------------------------------------------------------------------- plate
class PlateForeground:
    """The foreground share at a rope's end, against the Calibrate plate (core.foreground.CleanPlate's
    ``plate``: float area means at 1/ds of the frame it was taken at, ``frame_size`` (W, H))."""

    def __init__(self, p: RopeParams):
        self.p = p
        self.plate: Optional[np.ndarray] = None
        self.ds = 4
        self.frame_size: Optional[Tuple[int, int]] = None
        self.cur: Optional[np.ndarray] = None      # this sample's frame (full size; read at 1/ds around each end)
        self.gain = 1.0
        self.white = 255.0
        self.fits = False
        self._disc: Tuple[np.ndarray, np.ndarray] = (np.zeros(0, int), np.zeros(0, int))

    def set_plate(self, plate: Optional[np.ndarray], ds: int, frame_size: Optional[Tuple[int, int]],
                  keep_history: bool = False) -> None:
        self.plate = None if plate is None else np.asarray(plate, np.float32)
        self.clipped = 0.0 if self.plate is None else float((self.plate >= self.p.clip_dn).mean())
        if not keep_history:
            self.gains: List[float] = []
        self.ds = max(1, int(ds or 4))
        self.frame_size = None if frame_size is None else (int(frame_size[0]), int(frame_size[1]))
        rr = self.p.fg_radius / self.ds
        k = int(math.ceil(rr))
        yy, xx = np.mgrid[-k:k + 1, -k:k + 1]
        m = xx ** 2 + yy ** 2 <= rr * rr
        self._disc = (xx[m].astype(np.float32), yy[m].astype(np.float32))
        self.cur = None

    def status(self, size: Tuple[int, int]) -> Optional[str]:
        """None when the plate can be used on frames of ``size`` (W, H), else why not."""
        if self.plate is None:
            return "no empty-wall picture"
        if self.frame_size is not None and tuple(self.frame_size) != tuple(size):
            return "empty-wall picture of another size"
        ds = self.ds
        if self.plate.shape[0] < size[1] // ds or self.plate.shape[1] < size[0] // ds:
            return "empty-wall picture of another size"
        if self.gains:
            g = float(np.median(self.gains))
            lo, hi = self.p.gain_range
            # the frame far darker than a plate with a clipped (lit) area: the wall under it is unknown now
            # (08/10: the 20:06 plate at 25 ms on takes at ~12 ms, gain 0.28) -- the app's X6 rule refuses it too
            if g <= lo or g >= hi or (g < self.p.min_clip_gain and self.clipped > 0.01):
                return "empty-wall picture at another exposure"
        return None

    def prepare(self, gray: np.ndarray, small: Optional[np.ndarray] = None, gain: bool = True) -> bool:
        """This sample's frame (kept: the shares read it at 1/ds around each end only) and, with ``gain``,
        its brightness ratio to the plate from the whole frame at 1/ds (``small``, made here if not given; the
        median of the last 10 ratios decides whether the plate still describes this camera); without, the
        last ratio stands.  False: no usable plate."""
        H, W = gray.shape[:2]
        self.gains = self.gains[-10:]
        st = self.status((W, H))
        if st is not None and st != "empty-wall picture at another exposure":
            self.cur = None
            self.fits = False
            return False
        if not gain and self.gains:
            self.cur = gray if self.fits else None
            return self.fits
        ds, p = self.ds, self.p
        h, w = H // ds, W // ds
        if small is None or small.shape != (h, w):
            small = _area(gray, ds, p.cv_pool)
        self.cur = gray
        B = self.plate[:h, :w]
        c, b = small[::3, ::3].astype(np.float32), B[::3, ::3]
        ok = (b >= 3.0) & (b < p.clip_dn) & (c < p.clip_dn)
        gain = 1.0
        if ok.mean() >= 0.05:
            gain = float(np.median(c[ok] / b[ok]))
            gain = min(p.gain_range[1], max(p.gain_range[0], gain))
        self.gain = gain
        self.gains.append(gain)
        # under a cell the plate saw clipped the wall is at least clip_dn there, so at least clip_dn x gain now,
        # and as bright as this frame mostly is there (still clipped on the 08/10 takes: the app's 255 rule)
        white = 255.0 if gain >= 1.0 else p.clip_dn * gain
        cl = b >= p.clip_dn
        if white < 255.0 and cl.any():
            white = max(white, float(np.median(c[cl])))
        self.white = min(255.0, white)
        self.fits = self.status((W, H)) is None
        if not self.fits:
            self.cur = None
        return self.fits

    def _cells(self, X: np.ndarray, Y: np.ndarray) -> np.ndarray:
        """The frame at 1/ds (INTER_AREA: the block means, as the whole frame's resize) at cells (X, Y),
        from their bounding box only."""
        ds = self.ds
        x0, x1, y0, y1 = int(X.min()), int(X.max()) + 1, int(Y.min()), int(Y.max()) + 1
        crop = self.cur[y0 * ds:y1 * ds, x0 * ds:x1 * ds]
        small = cv2.resize(crop, (x1 - x0, y1 - y0), interpolation=cv2.INTER_AREA) if ds > 1 else crop
        return small[Y - y0, X - x0].astype(np.float32)

    def share(self, ex: float, ey: float, theta: float) -> float:
        """Share of foreground cells in the disc (radius fg_radius) centred fg_ahead px past (ex, ey)."""
        if self.cur is None:
            return 0.0
        ds, p = self.ds, self.p
        t = math.radians(theta)
        cx = (ex + p.fg_ahead * math.cos(t) + 0.5) / ds - 0.5
        cy = (ey + p.fg_ahead * math.sin(t) + 0.5) / ds - 0.5
        H, W = self.cur.shape[:2]
        h, w = H // ds, W // ds
        X = np.clip(np.rint(cx + self._disc[0]).astype(np.int32), 0, w - 1)
        Y = np.clip(np.rint(cy + self._disc[1]).astype(np.int32), 0, h - 1)
        c = self._cells(X, Y)
        b = self.plate[Y, X]
        fg = np.where(b >= p.clip_dn, c <= self.white - p.below_white, np.abs(c - self.gain * b) >= p.fg_level)
        return float(fg.mean())

    def saturated(self, x: float, y: float) -> bool:
        if self.cur is None:
            return False
        ds = self.ds
        H, W = self.cur.shape[:2]
        i, j = int(y) // ds, int(x) // ds
        if not (0 <= i < H // ds and 0 <= j < W // ds):
            return False
        return float(self._cells(np.array([j]), np.array([i]))[0]) >= self.p.sat_level


class StreamWall:
    """The empty wall learned from the stream itself, at 1/wall_ds of the frame: the median of frames spread
    over time (v1.1's background: the dancers move, the wall stays).  One frame a second for the first
    ``wall_fast`` (a wall after ``wall_min`` s), then one every ``wall_slow_s`` that replaces a fast one first,
    up to ``wall_frames``: the median spans minutes.  Around the end of a rope found loaded a frame brings the
    wall it replaces, not what is there (a dancer who keeps still is not taken for the wall).  The median is
    refreshed every ``wall_refresh_s``, ``wall_band`` rows per sample (60 frames at 444 x 324: ~90 ms in
    all, ~4-7 ms a sample)."""

    def __init__(self, p: RopeParams):
        self.p = p
        self.reset()

    def reset(self) -> None:
        self.buf: Optional[np.ndarray] = None       # (wall_frames, h, w) uint8
        self.ts = np.zeros(0)
        self.fast = np.zeros(0, bool)
        self.n = 0
        self.added_fast = 0
        self.last_add = -1e18
        self.last_refresh = -1e18
        self.wall: Optional[np.ndarray] = None      # float32 (h, w), the latest median
        self.wall_u8: Optional[np.ndarray] = None
        self.version = 0
        self._job: Optional[dict] = None

    @property
    def ready(self) -> bool:
        return self.wall is not None

    @property
    def progress(self) -> float:
        return 1.0 if self.ready else min(1.0, self.n / max(1, self.p.wall_min))

    def nbytes(self) -> int:
        return (0 if self.buf is None else self.buf.nbytes) + (0 if self.wall is None else 2 * self.wall.nbytes)

    def due(self, t: float) -> bool:
        """A frame is to be added at ``t``."""
        p = self.p
        return t - self.last_add >= (p.wall_fast_s if self.added_fast < p.wall_fast else p.wall_slow_s)

    def add(self, small: np.ndarray, t: float, keep: Sequence[Tuple[float, float]] = ()) -> None:
        """Offer this sample's frame at 1/wall_ds (uint8); ``keep``: points (full px) around which the wall
        stays as it is."""
        p = self.p
        fast = self.added_fast < p.wall_fast
        if not self.due(t):
            return
        if self.buf is None or self.buf.shape[1:] != small.shape:
            self.reset()
            self.buf = np.zeros((p.wall_frames,) + small.shape, np.uint8)
            self.ts = np.full(p.wall_frames, -1e18)
            self.fast = np.zeros(p.wall_frames, bool)
        frame = small
        if keep and self.wall_u8 is not None and p.wall_mask_px > 0:
            m = np.zeros(small.shape, np.uint8)
            r = max(1, int(round(p.wall_mask_px / p.wall_ds)))
            for x, y in keep:
                cv2.circle(m, (int(round((x + 0.5) / p.wall_ds - 0.5)), int(round((y + 0.5) / p.wall_ds - 0.5))),
                           r, 1, -1)
            if m.any():
                frame = small.copy()
                np.copyto(frame, self.wall_u8, where=m.astype(bool))
        if fast or (self.n < p.wall_frames and not self.fast[:self.n].any()):
            i = self.n if self.n < p.wall_frames else int(np.argmin(self.ts))
        elif self.fast[:self.n].any():
            i = int(np.flatnonzero(self.fast[:self.n])[np.argmin(self.ts[:self.n][self.fast[:self.n]])])
        else:
            i = int(np.argmin(self.ts))
        self.buf[i] = frame
        self.ts[i], self.fast[i] = t, fast
        self.n = max(self.n, i + 1)
        self.added_fast += int(fast)
        self.last_add = t

    def tick(self, t: float, period: Optional[float] = None) -> bool:
        """Advance the median by one band; True when a new wall was published.  A new median every
        ``period`` s (default wall_refresh_s) while the fast frames come in, every wall_slow_refresh_s after
        (a new frame every wall_slow_s), and only when frames came in since the last."""
        p = self.p
        if self._job is None:
            per = p.wall_refresh_s if period is None else period
            if self.added_fast >= p.wall_fast:
                per = max(per, p.wall_slow_refresh_s)
            if self.n >= p.wall_min and (self.wall is None or (t - self.last_refresh >= per and
                                                               self.last_add > self.last_refresh)):
                h = self.buf.shape[1]
                self._job = {"r": 0, "out": np.empty(self.buf.shape[1:], np.float32), "n": self.n, "h": h}
                self.last_refresh = t
            else:
                return False
        j = self._job
        rows = max(1, p.wall_band * p.wall_frames // max(1, j["n"]))   # the cost of a band ~ rows x frames
        r0, r1 = j["r"], min(j["h"], j["r"] + rows)
        j["out"][r0:r1] = np.median(self.buf[:j["n"], r0:r1], axis=0)
        j["r"] = r1
        if r1 < j["h"]:
            return False
        self.wall = j["out"]
        self.wall_u8 = np.clip(np.rint(self.wall), 0, 255).astype(np.uint8)
        self.version += 1
        self._job = None
        return True


# ---------------------------------------------------------------------------------------------- finder
class RopeFinder:
    """The synchronous finder: ``step(gray, frame_number, now)`` once per sample (RopeSource's worker
    calls it; tests and replays may call it directly).  -> (ends, status, ready)."""

    def __init__(self, params: Optional[RopeParams] = None):
        self.p = params or RopeParams()
        p = self.p
        self.fg = PlateForeground(p)
        self.fg.set_plate(None, 4, None)
        self.stream = StreamWall(p)                         # the wall learned from the stream ...
        self.fg_stream = PlateForeground(p)                 # ... and the foreground against it
        self.fg_stream.set_plate(None, p.wall_ds, None)
        self.wall_src: Optional[str] = None                 # this sample's: "plate", "stream" or None
        self._keep: List[Tuple[float, float]] = []          # loaded ends of the last sample (the wall stays there)
        self.size: Optional[Tuple[int, int]] = None        # (W, H) of the frames the anchors belong to
        self.anchors: List[dict] = []                       # {x, y, zref, group, confirm, zs, ...}
        self.samples = 0                                    # since the anchors were last forgotten
        self.stats: Dict[str, object] = {}                  # learning milestones (sample, time, frame)
        self._next_id = 0
        self._anchor_key = 0
        self.inline_search_s = 0.0          # time this step spent in an inline search (not the sample's cost)
        # process CPU seconds by stage (meaningful when the finder runs alone: replays): since the start, and
        # this step's; the searches' own CPU is counted when they are adopted
        self.cpu: Dict[str, float] = {}
        self.cpu_sample: Dict[str, float] = {}
        self.bg_rays = max(3, int(round(2 * p.bg / p.dtheta)) | 1)
        self.nms = max(1, int(round(p.nms / p.dtheta)))
        self.bg_c = max(3, int(round(2 * p.bg / p.coarse)) | 1)
        self.nms_c = max(1, int(round(p.nms / p.coarse)))
        self.win_rows = max(1, int(round(p.window / p.dtheta)))
        self.seed_rows = max(1, int(round(p.seed / p.dtheta)))
        self._forget_anchors()

    # -- state ------------------------------------------------------------------------------------
    def _forget_anchors(self) -> None:
        if hasattr(self, "stream"):
            self.stream.reset()                             # the camera moved: the wall too
            self.fg_stream.set_plate(None, self.p.wall_ds, None)
        self.anchors = []
        self.size = None
        self.samples = 0
        self.stack: Optional[np.ndarray] = None
        self.stack_n = 0
        self.stack_head = 0
        self.stack_new = 0
        self.search: Optional[_Search] = None
        self.searches = 0
        self.quiet_searches = 0
        self.last_candidates: List[dict] = []
        self.last_suspects: List[tuple] = []
        self.progress = 0.0
        self.last_stack_t = -1e9
        self.stats = {}
        self._reset_follow()

    def forget_anchors(self) -> None:
        """Learn the anchors again (the camera moved, the transform changed)."""
        if self.search is not None:
            self.search.join(0.0)
        self._forget_anchors()

    def _reset_follow(self) -> None:
        """Forget the followed ropes, keep the anchors."""
        self.polars: List[CvPolar] = []
        self.coarse_pol: List[CvPolar] = []
        self.last_theta: List[List[float]] = []
        self.seed_age: List[List[Tuple[float, int, Optional[float]]]] = []   # (theta, samples missed, end r)
        self.sig: List[Optional[float]] = []
        self.group: List[int] = []
        self.gcent: List[np.ndarray] = []
        self.tracks: List[Tracks] = []
        self._tracks_by_key: Dict[int, Tracks] = {}
        self.loaded = Loaded(self.p.fg_min, self.p.loaded_window, self.p.loaded_share)
        self.force_disc = True
        self.si = 0
        self.rescores = 0
        self.canvas: Optional[np.ndarray] = None
        self.roi_share: List[float] = []
        if self.anchors:
            self._build_anchors()

    def reset(self) -> None:
        """Forget the followed ropes (a gap in the frames, a re-tick); the anchors stay."""
        self._reset_follow()

    def set_plate(self, plate, ds: int, frame_size) -> None:
        self.fg.set_plate(plate, ds, frame_size)

    @property
    def ready(self) -> bool:
        return any(a["confirm"] <= 0 for a in self.anchors)

    def memory_bytes(self) -> int:
        """The finder's big arrays: the stack, the ray maps, the response canvas."""
        n = 0 if self.stack is None else self.stack.nbytes
        n += sum(pp.nbytes for pp in self.polars) + sum(pp.nbytes for pp in self.coarse_pol)
        n += 0 if self.canvas is None else self.canvas.nbytes
        n += self.stream.nbytes()
        return int(n)

    # -- anchors ----------------------------------------------------------------------------------
    def _build_anchors(self) -> None:
        """Ray maps, groups and per-anchor follow state for self.anchors (tracks of groups kept by key)."""
        p, (W, H) = self.p, self.size
        A = self.anchors
        self.polars = [a.get("_pol") or CvPolar(a["x"], a["y"], W, H, p.span, p.dtheta, p.rstep, p.cv_pool)
                       for a in A]
        self.coarse_pol = [a.get("_cpol") or CvPolar(a["x"], a["y"], W, H, p.span, p.coarse, p.coarse_rstep,
                                                     p.cv_pool) for a in A]
        for a, pol, cp in zip(A, self.polars, self.coarse_pol):
            a["_pol"], a["_cpol"] = pol, cp
        n = len(A)
        while len(self.last_theta) < n:
            self.last_theta.append([])
            self.seed_age.append([])
            self.sig.append(None)
        group = list(range(n))
        for k in range(n):
            for m in range(k):
                if math.hypot(A[k]["x"] - A[m]["x"], A[k]["y"] - A[m]["y"]) <= p.group_px:
                    old, new = group[k], group[m]
                    group = [new if g == old else g for g in group]
        gids = sorted(set(group))
        self.group = [gids.index(g) for g in group]
        self.gcent = [np.mean([[A[k]["x"], A[k]["y"]] for k in range(n) if self.group[k] == g], axis=0)
                      for g in range(len(gids))]
        # a group's tracks follow it by its first anchor's key (a group joined by a new anchor keeps them)
        old = self._tracks_by_key
        self.tracks, self._tracks_by_key = [], {}
        for g in range(len(gids)):
            key = min(A[k]["key"] for k in range(n) if self.group[k] == g)
            tr = old.get(key) or Tracks(p.gate, p.retire, p.merge, p.coast, p.hidden_penalty)
            self.tracks.append(tr)
            self._tracks_by_key[key] = tr
        for a, g in zip(A, self.group):
            a["group"] = g

    def _adopt(self, cands: List[dict], t: float, frame_number) -> Tuple[bool, bool]:
        """Kept candidates of a search: a known anchor found again (within same_px across its ropes and
        same_along_px along them) moves there when the new lines spread wider (more swing seen: the along-rope
        position gets better); else a new anchor, followed unpublished for confirm_samples.
        -> (changed: a new anchor or one moved >= settle_move_px; suspect: a candidate away from the anchors,
        seen on min_seen of the stack, not kept)."""
        p = self.p
        changed = rebuild = False
        log = self.stats.setdefault("anchor_log", [])
        # a candidate away from every anchor, not kept (yet): a rope that starts to swing?
        suspect = False
        self.last_suspects = []
        for c in cands:
            if c.get("kept"):
                continue
            u = c.get("dir") or [0.0, 1.0]
            offs = [_offsets(c["x"] - a["x"], c["y"] - a["y"], a.get("dir") or u) for a in self.anchors]
            if c.get("seen", 0.0) >= p.min_seen and not any(o[0] <= p.same_px and o[1] <= p.same_along_px
                                                            for o in offs):
                suspect = True
                self.last_suspects.append((round(float(c["x"])), round(float(c["y"])),
                                           round(float(c.get("seen", 0)), 2), round(float(c.get("swing", 0)), 1),
                                           c.get("lines")))
        for c in sorted((c for c in cands if c.get("kept")), key=lambda c: -c.get("lines", 0)):
            u = c.get("dir") or [0.0, 1.0]
            match, best = None, None
            for a in self.anchors:
                across, along = _offsets(c["x"] - a["x"], c["y"] - a["y"], a.get("dir") or u)
                if across <= p.same_px and along <= p.same_along_px and (best is None or across + along < best):
                    match, best = a, across + along
            entry = {"x": round(float(c["x"]), 1), "y": round(float(c["y"]), 1), "t": t, "frame": frame_number,
                     "sample": self.samples, "seen": round(float(c.get("seen", 0)), 3),
                     "swing": round(float(c.get("swing", 0)), 1), "spread": round(float(c.get("spread", 0)), 1)}
            if match is not None:
                if c.get("spread", 0.0) >= match.get("spread", 0.0) + p.better_spread:
                    by = math.hypot(c["x"] - match["x"], c["y"] - match["y"])
                    log.append(dict(entry, event="moved", key=match["key"], by=round(by, 1)))
                    changed |= by >= p.settle_move_px
                    match.update(x=float(c["x"]), y=float(c["y"]), dir=u, spread=float(c.get("spread", 0.0)),
                                 lines=c.get("lines"), swing=c.get("swing"))
                    match.pop("_pol", None)
                    match.pop("_cpol", None)
                    rebuild = True
                continue
            if len(self.anchors) >= p.max_anchors:
                continue
            self._anchor_key += 1
            self.anchors.append({"x": float(c["x"]), "y": float(c["y"]), "zref": 0.0, "zs": [],
                                 "confirm": p.confirm_samples, "key": self._anchor_key, "dir": u,
                                 "spread": float(c.get("spread", 0.0)), "seen": c.get("seen"),
                                 "swing": c.get("swing"), "lines": c.get("lines"), "found_t": t,
                                 "found_frame": frame_number, "found_sample": self.samples})
            log.append(dict(entry, event="new", key=self._anchor_key))
            changed = rebuild = True
        if rebuild:
            self._build_anchors()
        return changed, suspect

    def _stack_add(self, resp: np.ndarray, t: float) -> None:
        p = self.p
        H, W = resp.shape
        ds = p.learn_ds
        small = _area(resp, ds, p.cv_pool)
        if self.stack is None or self.stack.shape[1:] != small.shape:
            self.stack = np.zeros((p.learn_frames,) + small.shape, np.uint8)
            self.stack_n = self.stack_head = self.stack_new = 0
        self.stack[self.stack_head] = small
        self.stack_head = (self.stack_head + 1) % p.learn_frames
        self.stack_n = min(self.stack_n + 1, p.learn_frames)
        self.stack_new += 1
        self.last_stack_t = t

    def _stack_ordered(self) -> np.ndarray:
        """A copy of the stack in time order (the search's own)."""
        k, h = self.stack_n, self.stack_head
        if k < len(self.stack):
            return self.stack[:k].copy()
        return np.concatenate([self.stack[h:], self.stack[:h]])

    def _learning_tick(self, t: float, frame_number) -> None:
        """Start a search when due; adopt a finished one."""
        p = self.p
        s = self.search
        if s is not None and s.ready(t):
            self.search = None
            if s.error is not None:
                raise s.error
            self.searches += 1
            self.cpu["search"] = self.cpu.get("search", 0.0) + s.cpu_s
            self.cpu_sample["search"] = self.cpu_sample.get("search", 0.0) + s.cpu_s
            self.last_candidates = s.result or []
            self.stats["search_s"] = self.stats.get("search_s", []) + [round(s.duration, 3)]
            changed, suspect = self._adopt(self.last_candidates, t, frame_number)
            self.quiet_searches = 0 if changed or suspect else self.quiet_searches + 1
            self.stats.setdefault("search_log", []).append(
                {"t": round(t, 1), "frame": frame_number, "s": round(s.duration, 2), "cands": len(self.last_candidates),
                 "kept": sum(1 for c in self.last_candidates if c.get("kept")), "changed": changed,
                 "suspect": suspect, "settled": self._settled(t), "suspects": self.last_suspects})
        every = p.search_every_settled if self._settled(t) else p.search_every
        if self.search is None and self.stack_n >= p.learn_min and \
                (self.stack_new >= every or (self.searches == 0 and self.stack_new >= p.learn_min)):
            self.stack_new = 0
            c = time.process_time()
            st = self._stack_ordered()
            self._acc("search_copy", c)
            settled = self._settled(t)
            # settled: the known anchors' candidates are not validated (no move then: the lines refine them)
            self.search = _Search(st, self.size, p, t, p.search_thread, seed=self.searches,
                                  duty=p.search_duty if settled else 1.0, known=self.anchors if settled else ())
            if not p.search_thread:
                self.inline_search_s += self.search.duration     # live it runs beside the sampling

    def _settled(self, t: float) -> bool:
        """Searches may be rare: anchors confirmed, the last searches quiet, every anchor's ropes seen lately."""
        p = self.p
        return bool(self.anchors) and self.quiet_searches >= p.settle_searches and \
            all(a["confirm"] <= 0 and t - a.get("seen_t", a.get("found_t", t)) <= p.lost_s for a in self.anchors)

    def _learn_progress(self) -> float:
        """0..1 for the status: the stack filling, then the best candidate's seen / swing."""
        p = self.p
        fill = min(1.0, self.stack_n / max(1, p.learn_min))
        best = 0.0
        for c in self.last_candidates:
            best = max(best, min(1.0, c.get("seen", 0) / p.min_seen) * min(1.0, c.get("swing", 0) / p.min_swing))
        conf = [1.0 - a["confirm"] / max(1, p.confirm_samples) for a in self.anchors]
        if conf:
            return 0.8 + 0.2 * max(conf)
        return 0.4 * fill + 0.4 * best

    # -- a sample -----------------------------------------------------------------------------------
    def step(self, gray: np.ndarray, frame_number: Optional[int] = None, now: Optional[float] = None):
        """One sample on a gray frame (H x W uint8).  -> (ends, status, ready)."""
        p = self.p
        t = time.monotonic() if now is None else float(now)
        H, W = gray.shape[:2]
        self.inline_search_s = 0.0
        if self.size != (W, H):
            if self.size is not None:
                self.forget_anchors()
            self.size = (W, H)
        self.samples += 1
        self.cpu_sample = {}
        following = bool(self.anchors)
        c = time.process_time()
        fgx, wall_note = self._wall(gray, t, W, H)
        c = self._acc("wall", c)
        if not following:
            # learning: one sample in learn_every into the stack
            if (self.samples - 1) % max(1, p.learn_every) == 0:
                r = line_response(gray, p.ksize, p.cv_pool)
                c = self._acc("learn_resp", c)
                self._stack_add(r, t)
                c = self._acc("stack", c)
            self._learning_tick(t, frame_number)
            ends: List[RopeEnd] = []
        else:
            ends = self._follow(gray, t, frame_number, fgx)
            self._learning_tick(t, frame_number)
        self._keep = [(e.x + p.fg_ahead * math.cos(math.radians(e.theta)),
                       e.y + p.fg_ahead * math.sin(math.radians(e.theta))) for e in ends if e.loaded and not e.hidden]
        ready = self.ready
        if ready and "ready_t" not in self.stats:
            self.stats.update(ready_t=t, ready_frame=frame_number, ready_sample=self.samples)
        if not ready:
            pct = int(min(99, 100 * self._learn_progress()))
            status = f"learning {pct} %"
            if wall_note:
                status += f", {wall_note}"
            return [], status, False
        if fgx is None:
            return ends, wall_note, True
        n = sum(1 for e in ends if not e.hidden)
        spare = sum(1 for e in ends if not e.hidden and not e.loaded)
        status = f"{n} rope" + ("s" if n != 1 else "")
        notes = ([f"{spare} spare"] if spare else []) + ([wall_note] if wall_note else [])
        if notes:
            status += f" ({', '.join(notes)})"
        return ends, status, True

    def _wall(self, gray: np.ndarray, t: float, W: int, H: int):
        """This sample's wall: Calibrate's plate when usable (``wall`` auto / plate), else the one learned from
        the stream (auto / stream).  -> (its PlateForeground or None, status note or None)."""
        p = self.p
        # the whole frame at 1/wall_ds only for a brightness ratio (one sample in wall_gain_every) or a frame
        # into the stream's wall; the shares read the frame around each end only
        gain = (self.samples - 1) % max(1, p.wall_gain_every) == 0
        use_stream = p.wall != "plate"
        small = None
        if (gain and (self.fg.plate is not None or use_stream)) or (use_stream and self.stream.due(t)):
            small = _area(gray, p.wall_ds, p.cv_pool)
        if self.fg.plate is not None:
            self.fg.prepare(gray, small if self.fg.ds == p.wall_ds else None, gain)
        plate_why = self.fg.status((W, H))
        stream_why = None
        if use_stream:
            if small is not None:
                self.stream.add(small, t, self._keep)
            in_use = p.wall == "stream" or plate_why is not None
            if self.stream.tick(t, p.wall_refresh_s if in_use else p.wall_spare_refresh_s):
                self.fg_stream.set_plate(self.stream.wall, p.wall_ds, (W, H), keep_history=True)
            if self.stream.ready:
                self.fg_stream.prepare(gray, small, gain)
                stream_why = self.fg_stream.status((W, H))
        if p.wall != "stream" and plate_why is None:
            self.wall_src = "plate"
            return self.fg, None
        if p.wall != "plate" and self.stream.ready and stream_why is None:
            self.wall_src = "stream"
            return self.fg_stream, "wall from the stream"
        self.wall_src = None
        if p.wall == "plate":
            return None, plate_why
        if not self.stream.ready:
            note = f"learning the wall {int(100 * self.stream.progress)} %"
        else:
            note = stream_why.replace("empty-wall picture", "wall from the stream")
        return None, (note if p.wall == "stream" else f"{plate_why}, {note}")

    def _next(self) -> int:
        self._next_id += 1
        return self._next_id

    def _acc(self, key: str, c0: float) -> float:
        """Count the process CPU since ``c0`` to ``key``; -> now."""
        c1 = time.process_time()
        d = c1 - c0
        self.cpu[key] = self.cpu.get(key, 0.0) + d
        self.cpu_sample[key] = self.cpu_sample.get(key, 0.0) + d
        return c1

    def _follow(self, gray: np.ndarray, t: float, frame_number, fgx: Optional[PlateForeground]) -> List[RopeEnd]:
        """Research stages 6-9 on the followed anchors (live_ropes' cv path); loaded against ``fgx`` (None: no
        usable wall, never loaded)."""
        p = self.p
        plate_ok = fgx is not None
        A = self.anchors
        W, H = self.size
        c_t = time.process_time()
        disc = self.si % p.full_every == 0 or self.force_disc
        self.force_disc = False
        self.si += 1
        plan = None
        if not disc and self.canvas is not None:
            # between discovery samples only the followed ropes' windows are read, each up to reach_px past
            # its rope's last end: the line response in pieces of them only (16 px of context: blur 3 +
            # closing 6 + dilation 1); the rest is stale
            plan, boxes = [], []
            for k, pol in enumerate(self.polars):
                rws, lim = pol.rows_lims([(th, self.win_rows, None if e is None or p.reach_px <= 0 else e + p.reach_px)
                                          for th, _, e in self.seed_age[k]])
                plan.append((rws, lim))
                if rws is not None:
                    pol._cache(self.bg_rays, p.min_len)
                    boxes += pol.roi_pieces(rws, lim)
            if boxes:
                self.roi_share.append(respond_boxes(gray, self.canvas, boxes, p.ksize, p.roi_margin, p.cv_pool))
            resp = self.canvas
            c_t = self._acc("resp_roi", c_t)
        else:
            resp = self.canvas = line_response(gray, p.ksize, p.cv_pool)
            self.roi_share.append(1.0)
            c_t = self._acc("resp_full", c_t)
            if t - self.last_stack_t >= p.follow_learn_s and len(A) < p.max_anchors:
                self._stack_add(resp, t)     # learning goes on: a dancer who first moves later
                c_t = self._acc("stack", c_t)
        ngroups = len(self.gcent)
        cands: List[List[dict]] = [[] for _ in range(ngroups)]
        for k, pol in enumerate(self.polars):
            a = A[k]
            zthr = max(p.zmin, p.zrel * a["zref"])
            rows = lim = None
            if plan is not None:
                rows, lim = plan[k]
                if rows is None:
                    self.last_theta[k] = []
                    continue
            else:
                seeds = [(th, self.win_rows) for th in self.last_theta[k]]
                if not self.last_theta[k] or disc:
                    # discovery: a coarse scan of the whole span; a peak away from the followed ropes seeds a
                    # narrow fine window
                    cp = self.coarse_pol[k]
                    zc, _, cc = cp.score(resp, self.bg_c, p.min_len, None, zthr)
                    self.sig[k] = cp.last_sigma
                    for j in ray_peaks(zc, cc, zthr, p.coverage, self.nms_c):
                        th = float(cp.theta[j])
                        if all(abs(th - q) > p.window for q in self.last_theta[k]):
                            seeds.append((th, self.seed_rows))
                rows = pol.rows_near(seeds)
                if rows is None:
                    self.last_theta[k] = []
                    continue
            z, end_r, cover = pol.score(resp, self.bg_rays, p.min_len, rows, zthr,
                                        self.sig[k] if rows is not None else None, lim)
            peaks = ray_peaks(z, cover, zthr, p.coverage, self.nms)
            if lim is not None and any(pol.last_trunc[j] for j in peaks):
                # a rope reaches its window's end: the rest of these rays now, and read them whole
                self.rescores += 1
                c_t = self._acc("scan", c_t)
                share = respond_boxes(gray, self.canvas, pol.roi_pieces(rows, None, lim), p.ksize, p.roi_margin,
                                      p.cv_pool)
                if self.roi_share:
                    self.roi_share[-1] += share
                c_t = self._acc("resp_roi", c_t)
                z, end_r, cover = pol.score(resp, self.bg_rays, p.min_len, rows, zthr, self.sig[k])
                peaks = ray_peaks(z, cover, zthr, p.coverage, self.nms)
            th_all = pol.theta[rows]
            found = []
            gc = self.gcent[self.group[k]]
            for j in peaks:
                th = float(th_all[j])
                ex, ey = pol.point(th, float(end_r[j]))
                gth = math.degrees(math.atan2(ey - gc[1], ex - gc[0]))
                gth = th + ((gth - th + 180.0) % 360.0 - 180.0)  # no wrap at +-180
                cands[self.group[k]].append({"k": k, "theta": th, "z": float(z[j]), "cover": float(cover[j]),
                                             "end_r": float(end_r[j]), "ex": ex, "ey": ey, "gth": gth})
                found.append((th, float(end_r[j])))
                a["seen_t"] = t
                if a["confirm"] > 0:
                    a["zs"].append(float(z[j]))
            # a rope missed at this sample keeps its window for keep_lost samples (a dim frame, a hand on it)
            ages = {th: (age, e) for th, age, e in self.seed_age[k]}
            nxt = [(th, 0, e) for th, e in found]
            for th in self.last_theta[k]:
                gone = all(abs(th - q) > p.window / 2 for q, _ in found)
                age, e = ages.get(th, (0, None))
                if age == 0 and gone:
                    self.force_disc = True  # a followed rope missed (a camera stall, a fast swing): look everywhere
                if age + 1 <= p.keep_lost and gone:
                    nxt.append((th, age + 1, e))
            self.seed_age[k] = nxt
            self.last_theta[k] = [th for th, _, _ in nxt]
        c_t = self._acc("scan", c_t)
        # anchors in confirmation: zref from their own ropes at full size
        for a in A:
            if a["confirm"] > 0:
                a["confirm"] -= 1
                if a["confirm"] <= 0:
                    a["zref"] = float(np.median(a["zs"])) if a["zs"] else 0.0
                    a["zs"] = []
        out: List[RopeEnd] = []
        alive: set = set()
        fit_now = p.line_every > 0 and self.si % p.line_every == 0
        for g, cs in enumerate(cands):
            kept: List[dict] = []
            # confirmed anchors first (an anchor still confirming must not take a published rope), then by z
            for c in sorted(cs, key=lambda c: (A[c["k"]]["confirm"] > 0, -c["z"])):
                # the same rope seen from a second anchor of the group: its end lies on the kept rope's line
                if any(abs(c["gth"] - q["gth"]) <= p.dup_deg and
                       min(on_rope(c, q, A), on_rope(q, c, A)) <= p.dup_px for q in kept):
                    continue
                kept.append(c)
            kept.sort(key=lambda c: c["gth"])
            for c in kept:
                c["fg"] = fgx.share(c["ex"], c["ey"], c["theta"]) if plate_ok else 0.0
                if plate_ok and c["fg"] < p.fg_min and p.sat_walk > 0:
                    # the rope ran into saturated wall (a white light pool) and vanished there: walk on along
                    # the ray while the wall is saturated; a dancer met there ends the rope
                    tt = math.radians(c["theta"])
                    for stp in range(4, p.sat_walk + 1, 4):
                        x, y = c["ex"] + math.cos(tt) * stp, c["ey"] + math.sin(tt) * stp
                        if not (0 <= x < W and 0 <= y < H):
                            break
                        if fgx.saturated(x, y):
                            continue
                        f2 = fgx.share(x, y, c["theta"])
                        if f2 >= p.fg_min:
                            c["ex"], c["ey"], c["fg"] = x, y, f2
                            c["end_r"] += stp
                        break
            ids, hidden = self.tracks[g].assign([c["gth"] for c in kept], self._next)
            mine = [(c, tid, False) for c, tid in zip(kept, ids)] + [(kept[j], tid, True) for tid, j in hidden]
            mine.sort(key=lambda m: (m[0]["gth"], m[2]))
            alive.update(self.tracks[g].tr)
            if fit_now:
                c_t = self._acc("ends", c_t)
                for c in kept:
                    self._fit_rope(resp, c)
                c_t = self._acc("lines", c_t)
            for c, tid, hid in mine:
                # no usable wall: no word on this sample (the wall's first samples then decide at once)
                loaded = self.loaded(tid, None if hid or not plate_ok else c["fg"]) and plate_ok
                if A[c["k"]]["confirm"] > 0:
                    continue          # its anchor is not confirmed yet: followed, not published
                out.append(RopeEnd(rope_id=int(tid), x=float(c["ex"]), y=float(c["ey"]), theta=float(c["theta"]),
                                   loaded=bool(loaded), hidden=bool(hid), fg=float(c["fg"]), z=float(c["z"]),
                                   anchor=int(c["k"]), group=int(g)))
        self.loaded.forget(alive)
        c_t = self._acc("ends", c_t)
        if p.refine_every > 0 and self.si % p.refine_every == 0:
            self._refine_from_lines(t, frame_number)
            self._acc("lines", c_t)
        return out

    def _fit_rope(self, resp: np.ndarray, c: dict) -> None:
        """A sub-pixel line along a seen rope (full size), kept for its anchor's refinement."""
        p = self.p
        a = self.anchors[c["k"]]
        r1 = c["end_r"] - 30.0
        if r1 - p.line_skip < 60.0:
            return
        t = math.radians(c["theta"])
        seg = np.array([a["x"] + p.line_skip * math.cos(t), a["y"] + p.line_skip * math.sin(t),
                        a["x"] + r1 * math.cos(t), a["y"] + r1 * math.sin(t)])
        fl = _fit_line(resp, seg, 5, 6.0, 60.0)
        if fl is None or fl[2] > 1.5:
            return
        # again, centred on that line: the +-5 px window around the ray of a misplaced anchor clips the rope's
        # band on one side and pulls the centres toward the ray (the anchor then crept 1-2 px per refinement)
        c0, u = fl[0], fl[1]
        e0, e1 = seg[:2] - c0, seg[2:] - c0
        seg = np.r_[c0 + u * float(e0 @ u), c0 + u * float(e1 @ u)]
        fl = _fit_line(resp, seg, 5, 6.0, 60.0)
        if fl is None or fl[2] > 1.5:
            return
        buf = a.get("fits")
        if buf is None:
            buf = a["fits"] = []
        buf.append(np.r_[fl[0], fl[1]])
        del buf[:-p.line_buffer]

    def _refine_from_lines(self, t: float, frame_number) -> None:
        """Each anchor to the point its ropes' full-size lines pass through (least squares, trimmed at tol,
        three rounds), when their angles spread over refine_spread; moved when >= refine_min_px away."""
        p = self.p
        moved = False
        for a in self.anchors:
            buf = a.get("fits")
            if not buf or len(buf) < 100:
                continue
            L = np.array(buf)
            C, D = L[:, :2], L[:, 2:]
            q = np.array([a["x"], a["y"]])
            keep = _dists(q, C, D) <= 4 * p.tol
            if keep.sum() < 50:
                continue
            for _ in range(3):
                q = _point_of_lines(C[keep], D[keep])
                keep = _dists(q, C, D) <= p.tol
                if keep.sum() < 50:
                    break
            if keep.sum() < 50:
                continue
            u, spread = _direction(D[keep])
            if spread < p.refine_spread or math.hypot(q[0] - a["x"], q[1] - a["y"]) < p.refine_min_px:
                continue
            self.stats.setdefault("anchor_log", []).append(
                {"event": "refined", "key": a["key"], "x": round(float(q[0]), 1), "y": round(float(q[1]), 1),
                 "t": t, "frame": frame_number, "sample": self.samples, "seen": 1.0, "swing": round(spread, 1),
                 "spread": round(spread, 1), "by": round(math.hypot(q[0] - a["x"], q[1] - a["y"]), 1),
                 "lines": int(keep.sum())})
            a.update(x=float(q[0]), y=float(q[1]), dir=[float(u[0]), float(u[1])],
                     spread=max(float(a.get("spread", 0.0)), spread))
            a.pop("_pol", None)
            a.pop("_cpol", None)
            moved = True
        if moved:
            self._build_anchors()


# ---------------------------------------------------------------------------------------------- thread
class RopeSource:
    """The finder on its own thread.  ``submit`` / ``latest`` from the frame thread never wait (see the
    module docstring); ``set_plate`` / ``reset`` / ``forget_anchors`` are applied by the worker before its
    next sample.  ``clock``: the time source for the ``hz`` limit (default time.monotonic; a replay passes
    the recording's clock).  The worker thread starts with the first frame and ends by itself after
    ``idle_exit_s`` seconds (wall clock) with no frame -- the box unticked, STANDBY, a pipeline dropped without
    ``close()`` (a test, a rebuilt processor) -- and the next frame starts it again; anchors, ids and the wall
    are the object's, kept across."""

    def __init__(self, hz: float = 10.0, *, clock: Optional[Callable[[], float]] = None,
                 idle_exit_s: float = 3.0, **params) -> None:
        self.hz = float(hz)
        self.p = RopeParams(**params)
        self._clock = clock or time.monotonic
        self._finder = RopeFinder(self.p)
        self._lock = threading.Condition()
        self._pending: Optional[Tuple[np.ndarray, Optional[int], float]] = None
        self._busy = False
        self._taking = False
        self._last_take = -1e18
        self._state: Optional[RopeState] = None
        self._error: Optional[str] = None
        self._stop = False
        self._plate_cmd: Optional[tuple] = None
        self._reset_cmd = False
        self._forget_cmd = False
        self._samples = 0
        self._status = "waiting for frames"
        self.idle_exit_s = float(idle_exit_s)
        self._running = False          # a worker thread is (or is about to be) in _run
        self._thread: Optional[threading.Thread] = None

    # -- frame thread -------------------------------------------------------------------------------
    def wants_frame(self, now: Optional[float] = None) -> bool:
        """True when a frame submitted now would be taken (the worker idle and a sample due)."""
        now = self._clock() if now is None else now
        return (not self._stop and self._error is None and not self._busy and self._pending is None
                and not self._taking and now - self._last_take >= 0.9 / self.hz)

    def submit(self, frame: np.ndarray, frame_number: Optional[int]) -> bool:
        """Offer a frame (frame thread, never waits).  Taken (its gray copied, ~0.2-0.5 ms) only when the
        worker is idle and a sample is due; returns whether it was taken."""
        try:
            if frame is None:
                return False
            now = self._clock()
            with self._lock:
                if not self.wants_frame(now):
                    return False
                self._taking = True
                self._last_take = now
            try:
                gray = _gray_of(frame)
            except BaseException:
                with self._lock:
                    self._taking = False
                raise
            start = False
            with self._lock:
                self._pending = (gray, frame_number, now)
                self._taking = False
                if not self._running and not self._stop:
                    self._running = start = True
                self._lock.notify_all()
            if start:   # the first frame, or the first after an idle exit (~0.1 ms, never on a busy stream)
                self._thread = threading.Thread(target=self._run, name="RopeSource", daemon=True)
                self._thread.start()
            return True
        except Exception as exc:  # noqa: BLE001 - never raise into the frame thread
            self._fail(exc)
            return False

    def latest(self) -> Optional[RopeState]:
        return self._state

    def set_plate(self, plate: Optional[np.ndarray], ds: int, frame_size: Optional[Tuple[int, int]]) -> None:
        with self._lock:
            self._plate_cmd = (plate, ds, frame_size)
            self._lock.notify_all()

    def reset(self) -> None:
        """Forget the followed ropes (keep the anchors), e.g. after a gap or a re-tick."""
        with self._lock:
            self._reset_cmd = True
            st = self._state
            if st is not None and self._error is None:
                self._state = RopeState(st.frame_number, time.monotonic(), (), st.status, st.ready, st.anchors,
                                        0.0, st.t_frame, st.sample, st.wall)
            self._lock.notify_all()

    def forget_anchors(self) -> None:
        """Learn the anchors again (camera moved, transform changed); a new frame size does it by itself."""
        with self._lock:
            self._forget_cmd = True
            self._lock.notify_all()

    def close(self) -> None:
        with self._lock:
            self._stop = True
            self._lock.notify_all()
        th = self._thread
        if th is not None and th.is_alive() and threading.current_thread() is not th:
            th.join(timeout=5.0)
        s = self._finder.search
        if s is not None:
            s.join(timeout=5.0)

    @property
    def error(self) -> Optional[str]:
        return self._error

    @property
    def busy(self) -> bool:
        return self._busy or self._pending is not None or self._taking

    def wait_idle(self, timeout: Optional[float] = None) -> bool:
        """Block until the worker has no frame in hand (replays and tests; never the frame thread)."""
        end = None if timeout is None else time.monotonic() + timeout
        with self._lock:
            while (self._busy or self._pending is not None) and not self._stop and self._error is None:
                left = None if end is None else end - time.monotonic()
                if left is not None and left <= 0:
                    return False
                self._lock.wait(left if left is not None else 0.5)
        return True

    @property
    def finder(self) -> RopeFinder:
        """The worker's finder (read its stats only while the worker is idle)."""
        return self._finder

    # -- worker ---------------------------------------------------------------------------------------
    def _fail(self, exc: BaseException) -> None:
        msg = f"{type(exc).__name__}: {exc}"
        with self._lock:
            if self._error is None:
                self._error = msg
            st = self._state
            self._state = RopeState(None if st is None else st.frame_number, time.monotonic(), (),
                                    f"failed: {self._error}", False)
            self._stop = True
            self._busy = False
            self._pending = None
            self._lock.notify_all()

    def _run(self) -> None:
        try:
            while True:
                with self._lock:
                    idle_since = time.monotonic()
                    while self._pending is None and not self._stop:
                        left = self.idle_exit_s - (time.monotonic() - idle_since)
                        if left <= 0:          # no frame for a while: end; the next submit starts a worker
                            self._running = False
                            return
                        self._lock.wait(left)
                    if self._stop:
                        self._running = False
                        return
                    gray, fn, t_take = self._pending
                    self._pending = None
                    self._busy = True
                    plate, self._plate_cmd = self._plate_cmd, None
                    reset, self._reset_cmd = self._reset_cmd, False
                    forget, self._forget_cmd = self._forget_cmd, False
                f = self._finder
                if plate is not None:
                    f.set_plate(*plate)
                if forget:
                    f.forget_anchors()
                elif reset:
                    f.reset()
                t0 = time.perf_counter()
                ends, status, ready = f.step(gray, fn, t_take)
                cost = (time.perf_counter() - t0 - f.inline_search_s) * 1000.0
                self._samples += 1
                anchors = tuple((round(a["x"], 1), round(a["y"], 1)) for a in f.anchors)
                st = RopeState(fn, time.monotonic(), tuple(ends), status, ready, anchors, cost, t_take, self._samples,
                               f.wall_src or "")
                with self._lock:
                    if not self._stop:
                        self._state = st
                    self._busy = False
                    self._lock.notify_all()
        except BaseException as exc:  # noqa: BLE001 - the worker dies, the frame thread never sees it
            self._fail(exc)
