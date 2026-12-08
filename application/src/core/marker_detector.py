"""Retroreflective-tape marker source (walldance #t-076).

Under the IR projector the costume's retroreflective tape reads saturated (255) on a facade of ~100 DN:
blobs of 30-100 px in the 1260x1824 portrait frame, where YOLO-pose almost never sees a dancer 60-90 px tall.
This module turns the tape into one point per dancer for the pipeline's tracker.  Pure numpy + cv2: no
pipeline import, so it is tested on its own (tests/test_marker_detector.py).

Each frame, on the raw (un-enhanced) gray of the zone (the ROI crop the motion model gets):

1. **Threshold at half scale** (every ``step``-th pixel; the whole pass is ~1.5 ms a frame on a desktop CPU
   for the 965 x 1771 zone of 7/12).
   A tape pixel is >= ``t_abs`` AND >= the zone's bright level (p90 of a sparse sample) + ``level_margin``:
   a facade lit at dusk does not flood it.
2. **Static lights out**, before any blob is read:
   * the Calibrate plate (``set_plate``: the empty-wall picture, ``core.foreground.CleanPlate``): its cells
     brighter than the facade by a margin (lamps, the IR-lit tree tips of 7/12) are static, dilated;
   * an online map (``OnlineStaticMap``): a per-cell EMA of hits learns what stays lit, with hysteresis (a
     lamp switched off is released).  Discs around every PROVEN cluster (below) are never learned: a dancer
     holding still for minutes is never absorbed.
3. **Blobs**: sparse labelling (pieces a few px apart join), kept when big enough, holding saturated pixels,
   well above their local background.
4. **Clusters**: the blobs within one body (``cluster_dx`` across, ``cluster_dy`` down) of the largest one,
   greedily -- as the ground truth groups them.  A FIXED pixel radius from the tape, not the project's person
   height (150 px on 7/12 against a dancer of ~70).
5. **Cluster tracks**: frame-to-frame nearest association.  A cluster is PROVEN once it has moved
   ``prove_travel_px`` from where it was first seen (a lamp never does), or when it is born where a proven one
   is or just was (the same tape back from a turn, two dancers parting).  Only proven clusters are markers.
   A proven track left unmatched takes an unmatched cluster up to ``inherit_px`` away the next frame: the
   same tape, jumping (a turn shows another piece).  ``seen`` counts a track's matched frames (inherited at
   birth): the tracker starts its warm-up there.

``update()`` returns the clusters of the frame (``MarkerCluster``, full-frame px); the pipeline turns each
proven one into a zero-confidence detection with a body-sized box.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

import cv2
import numpy as np


@dataclass
class MarkerParams:
    step: int = 2                   # detect on every step-th pixel (half scale)
    t_abs: int = 200                # a tape pixel is at least this bright (raw 8-bit DN) ...
    level_margin: int = 70          # ... and this far above the zone's bright level (p90): dusk
    t_max: int = 250                # the threshold never goes above this (the tape is at 255)
    level_every: int = 10           # frames between two reads of the zone's level / local background
    sat_level: int = 250            # "saturated"
    min_sat_px: int = 8             # full-res px >= sat_level a blob must hold
    min_area_px: int = 32           # full-res px >= threshold (tape 30-100 px; leaf flicker 4-20)
    max_blob_px: int = 6000         # a flooded patch is not tape
    contrast: int = 40              # blob mean over its local background (DN)
    join_cell: int = 2              # half-res px: pieces up to ~2 x this apart join into one blob
    cluster_dx: float = 90.0        # one body: blobs within +-dx across ...
    cluster_dy: float = 120.0       # ... and +-dy down of the cluster's largest blob (full-res px)
    max_cluster_px: int = 12000     # a cluster brighter than this is not a costume
    box_w: float = 60.0             # the detection's body-sized box, at least (full-res px)
    box_h: float = 100.0
    # cluster tracks
    link_px: float = 120.0          # frame-to-frame association radius
    prove_travel_px: float = 8.0    # travel from the first sighting that makes a cluster a marker (7/12:
                                    # a dancer hanging still moves 10-16 px in 10 frames; a lamp, the
                                    # tree tips' clusters 1-4 px over the whole take)
    max_gap: int = 10               # frames a cluster track survives unseen
    inherit_px: float = 250.0       # (also the one-frame jump link) born this close to a proven cluster (alive, or lost less than
    inherit_frames: int = 60        # inherit_frames ago): proven at birth
    # static lights
    plate_level: int = 150          # plate cells (area mean) this bright are static ...
    plate_margin: int = 50          # ... and this far above the plate's facade level (p90 of the zone)
    plate_dilate_px: int = 16       # sway / bloom around a static light
    online: bool = True
    online_cell: int = 8            # full-res px
    online_alpha: float = 0.01      # EMA per frame: ~5 s of memory at 20 fps
    online_on: float = 0.30         # a cell lit this often turns static ...
    online_off: float = 0.10        # ... and is released below this
    protect_px: float = 90.0        # disc around a proven cluster that is never learned ...
    protect_frames: int = 800       # ... while it moved itself (prove_travel_px) within this many frames: 40 s at
                                    # 20 fps -- a dancer holds still 10-30 s in the show, and the online map learns
                                    # an unprotected light in ~36 frames (online_alpha 0.01 -> online_on 0.30).  A
                                    # light proven by a merge with a dancer is learned this long after her last move.
    birth_grace_frames: int = 40    # proven at birth near a live marker (another dancer, or a light lit beside her):
                                    # protected this long only, unless it moves itself (2 s at 20 fps)
    max_blobs: int = 400            # more tape-sized blobs than this (before the contrast test) is a flooded frame
                                    # too (rain or glitter in the IR light): the cluster pass is O(n^2)
    max_lit_px: int = 50000         # more lit points than this (detection scale, off the learned lights) is a
                                    # flooded frame (glare, a flash, the camera blown out): no cluster, the online
                                    # map only.  The nine 7/12 takes' worst: ~4200, on the WHOLE frame, lamps and
                                    # trees included (the tape: a few blobs of 30-100 full px, ~10-25 points each):
                                    # > 10x margin; the zone of 7/12 holds ~427 000 points: 50 000 = 12 %


@dataclass
class MarkerBlob:
    x: float                        # intensity-weighted centroid, full-frame px
    y: float
    area: int                       # full-res px (half-scale count x step^2)
    n_sat: int                      # full-res px >= sat_level
    mean: float
    bg: float                       # local background (DN)
    x0: float
    y0: float
    x1: float
    y1: float


@dataclass
class MarkerCluster:
    x: float                        # area-weighted centroid, full-frame px
    y: float
    x0: float                       # union extent of its blobs
    y0: float
    x1: float
    y1: float
    area: int
    n_blobs: int
    track: int = -1                 # cluster-track id
    proven: bool = False            # a marker: it moved since first seen (a lamp never does)
    seen: int = 1                   # frames its cluster track has been matched, this one included

    def box(self, min_w: float, min_h: float, pad: float = 20.0) -> Tuple[float, float, float, float]:
        """(x, y, w, h) body-sized box centred on the centroid (full-frame px)."""
        w = max(float(min_w), (self.x1 - self.x0) + pad)
        h = max(float(min_h), (self.y1 - self.y0) + pad)
        return self.x - w / 2.0, self.y - h / 2.0, w, h


# ---------------------------------------------------------------------------
# Blobs (promoted from tmp_analysis/marker_evallib.detect_blobs, sparse form)
# ---------------------------------------------------------------------------

def label_points(xs: np.ndarray, ys: np.ndarray, vals: np.ndarray, *, cell: int, shape: Tuple[int, int],
                 sat_level: int = 250) -> Dict[str, np.ndarray]:
    """Group bright points through a ``cell``-px grid (8-connected CC on the small cell image: pieces up to
    ~2 x cell - 1 px apart join) and return per-label arrays: ``area``, ``sw`` (sum of intensities), ``cx``,
    ``cy`` (intensity-weighted), ``n_sat``, ``x0``, ``y0``, ``x1``, ``y1``.  Label 0 (background) is dropped."""
    cxs, cys = xs // cell, ys // cell
    cimg = np.zeros((shape[0] // cell + 1, shape[1] // cell + 1), np.uint8)
    cimg[cys, cxs] = 1
    nl, lab = cv2.connectedComponents(cimg, connectivity=8)
    lbl = lab[cys, cxs]
    n = int(nl)
    v = vals.astype(np.float64)
    area = np.bincount(lbl, minlength=n)
    sw = np.bincount(lbl, v, n)
    sx = np.bincount(lbl, v * xs, n)
    sy = np.bincount(lbl, v * ys, n)
    nsat = np.bincount(lbl, (vals >= sat_level).astype(np.float64), n)
    x0 = np.full(n, np.iinfo(np.int64).max)
    y0 = x0.copy()
    x1 = np.full(n, -1, np.int64)
    y1 = x1.copy()
    np.minimum.at(x0, lbl, xs)
    np.minimum.at(y0, lbl, ys)
    np.maximum.at(x1, lbl, xs)
    np.maximum.at(y1, lbl, ys)
    keep = np.nonzero(area[1:] > 0)[0] + 1
    w = np.maximum(sw[keep], 1e-9)
    return {"area": area[keep], "sw": sw[keep], "cx": sx[keep] / w, "cy": sy[keep] / w,
            "n_sat": nsat[keep].astype(np.int64), "x0": x0[keep], "y0": y0[keep], "x1": x1[keep], "y1": y1[keep]}


def cluster_blobs(blobs: Sequence[MarkerBlob], dx: float, dy: float) -> List[MarkerCluster]:
    """Greedy body clusters: the largest unassigned blob seeds a cluster that takes every unassigned blob
    within +-dx across and +-dy down of it (no chaining: two dancers side by side stay two)."""
    order = sorted(range(len(blobs)), key=lambda i: -blobs[i].area)
    used = [False] * len(blobs)
    out: List[MarkerCluster] = []
    for i in order:
        if used[i]:
            continue
        seed = blobs[i]
        members = []
        for j in order:
            if not used[j] and abs(blobs[j].x - seed.x) <= dx and abs(blobs[j].y - seed.y) <= dy:
                used[j] = True
                members.append(blobs[j])
        a = float(sum(b.area for b in members))
        out.append(MarkerCluster(
            x=sum(b.area * b.x for b in members) / a, y=sum(b.area * b.y for b in members) / a,
            x0=min(b.x0 for b in members), y0=min(b.y0 for b in members),
            x1=max(b.x1 for b in members), y1=max(b.y1 for b in members),
            area=int(a), n_blobs=len(members)))
    return out


# ---------------------------------------------------------------------------
# Static lights
# ---------------------------------------------------------------------------

def plate_static_cells(plate: np.ndarray, ds: int, *, level: int, margin: int, dilate_px: int,
                       zone: Optional[Tuple[int, int, int, int]] = None) -> np.ndarray:
    """Static cells of an empty-wall plate (``plate``: float (H/ds, W/ds) area means): brighter than
    ``level`` AND than the facade (p90 of the plate inside ``zone`` = (x, y, w, h) full px, else the whole
    plate) + ``margin``, dilated by ``dilate_px``.  A plate taken at dusk does not turn the facade static."""
    p = np.asarray(plate, np.float32)
    sub = p
    if zone is not None:
        x, y, w, h = zone
        sub = p[max(0, y // ds):max(0, (y + h) // ds) + 1, max(0, x // ds):max(0, (x + w) // ds) + 1]
    facade = float(np.percentile(sub, 90)) if sub.size else 0.0
    thr = max(float(level), min(240.0, facade + float(margin)))
    cells = (p >= thr).astype(np.uint8)
    r = int(math.ceil(dilate_px / max(1, ds)))
    if r > 0 and cells.any():
        cells = cv2.dilate(cells, np.ones((2 * r + 1, 2 * r + 1), np.uint8))
    return cells > 0


class OnlineStaticMap:
    """Per-cell EMA of "lit this frame" over the zone's cell grid (cells of ``cell`` px at detection
    scale), with hysteresis: a cell turns static at ``on`` and is released below ``off``.  Protected cells
    (discs around proven clusters) are neither learned nor decayed."""

    def __init__(self, shape: Tuple[int, int], cell: int, alpha: float, on: float, off: float):
        self.cell = max(1, int(cell))
        self.gh = shape[0] // self.cell + 1
        self.gw = shape[1] // self.cell + 1
        self.ema = np.zeros((self.gh, self.gw), np.float32)
        self.static = np.zeros((self.gh, self.gw), bool)
        self.alpha, self.on, self.off = float(alpha), float(on), float(off)
        self.frames = 0

    def update(self, xs: np.ndarray, ys: np.ndarray, protect: Sequence[Tuple[float, float, float]] = ()) -> None:
        """``xs``/``ys``: the lit points this frame (detection-scale px); ``protect``: (x, y, r) discs in the
        same px."""
        hit = np.zeros((self.gh, self.gw), np.float32)
        if len(xs):
            hit[ys // self.cell, xs // self.cell] = 1.0
        self.update_hits(hit, protect)

    def update_hits(self, hit: np.ndarray, protect: Sequence[Tuple[float, float, float]] = ()) -> None:
        """``hit``: float (gh, gw), 1 = the cell is lit this frame."""
        a = self.alpha
        if protect:
            keep = np.ones((self.gh, self.gw), bool)
            c = self.cell
            for (x, y, r) in protect:
                r = max(float(r), float(c))
                keep[max(0, int((y - r) // c)):max(0, int((y + r) // c) + 1),
                     max(0, int((x - r) // c)):max(0, int((x + r) // c) + 1)] = False
            self.ema[keep] = (1.0 - a) * self.ema[keep] + a * hit[keep]
        else:
            self.ema *= (1.0 - a)
            self.ema += a * hit
        self.static = (self.ema >= self.on) | (self.static & (self.ema > self.off))
        self.frames += 1

    def lit_static(self, xs: np.ndarray, ys: np.ndarray) -> np.ndarray:
        """Boolean per point: on a static cell."""
        return self.static[ys // self.cell, xs // self.cell]

    @property
    def n_cells(self) -> int:
        return int(self.static.sum())


# ---------------------------------------------------------------------------
# Cluster tracks
# ---------------------------------------------------------------------------

@dataclass
class _CTrack:
    tid: int
    x: float
    y: float
    bx: float                       # first sighting
    by: float
    last: int                       # frame index last seen
    travel: float = 0.0
    proven: bool = False
    seen: int = 1                   # frames matched
    moved_f: int = -(1 << 30)       # last frame it moved prove_travel_px from (ax, ay) by itself (re-anchored there)
    ax: float = 0.0
    ay: float = 0.0


# ---------------------------------------------------------------------------
# The detector
# ---------------------------------------------------------------------------

class MarkerDetector:
    """See the module docstring.  ``update(gray, offset, frame_wh)`` once per frame; ``gray`` is the zone
    crop (2-D uint8, raw), ``offset`` its origin in the full frame, ``frame_wh`` the full frame's size
    (W, H) -- the plate is used only when it was taken at that size."""

    def __init__(self, params: Optional[MarkerParams] = None):
        self.p = params or MarkerParams()
        self._frame = 0
        self._T = self.p.t_abs
        self._coarse: Optional[np.ndarray] = None
        self._geom: Optional[tuple] = None          # (ox, oy, w, h) of the zone the maps were built for
        self._plate = None                          # (plate array, ds, frame_size)
        self._plate_free: Optional[np.ndarray] = None
        self._plate_key: Optional[tuple] = None
        self.online: Optional[OnlineStaticMap] = None
        self._tracks: List[_CTrack] = []
        self._lost: List[Tuple[int, float, float, int, int]] = []   # (frame lost, x, y, seen, moved_f): proven
        self._next_id = 1
        self.last: Dict[str, float] = {}            # per-call counters (diagnostics, readiness)

    # -- static lights ---------------------------------------------------------
    def set_plate(self, plate: Optional[np.ndarray], ds: int = 4,
                  frame_size: Optional[Tuple[int, int]] = None) -> None:
        """The Calibrate plate (empty wall): float (H/ds, W/ds) area means of the full frame, taken at
        ``frame_size`` (W, H).  None drops it."""
        self._plate = None if plate is None else (np.asarray(plate, np.float32), int(ds),
                                                  None if frame_size is None else tuple(int(v) for v in frame_size))
        self._plate_free = None
        self._plate_key = None

    def _plate_mask(self, ox: int, oy: int, shape: Tuple[int, int], frame_wh) -> Optional[np.ndarray]:
        """uint8 mask at detection scale (255 = free, 0 = a static light of the plate), cached per zone."""
        if self._plate is None:
            return None
        plate, ds, fsz = self._plate
        if fsz is not None and frame_wh is not None and tuple(int(v) for v in frame_wh) != fsz:
            return None                                # another camera crop: not this scene
        key = (ox, oy, shape, None if frame_wh is None else tuple(frame_wh))
        if key != self._plate_key:
            s = self.p.step
            zone = (ox, oy, shape[1] * s, shape[0] * s)
            cells = plate_static_cells(plate, ds, level=self.p.plate_level, margin=self.p.plate_margin,
                                       dilate_px=self.p.plate_dilate_px, zone=zone)
            ys = np.clip((oy + np.arange(shape[0]) * s) // ds, 0, cells.shape[0] - 1)
            xs = np.clip((ox + np.arange(shape[1]) * s) // ds, 0, cells.shape[1] - 1)
            self._plate_free = np.where(cells[np.ix_(ys, xs)], 0, 255).astype(np.uint8)
            self._plate_key = key
        return self._plate_free

    def _protect(self, ox: int, oy: int) -> List[Tuple[float, float, float]]:
        """Discs (detection-scale px, zone-local) around proven clusters, alive or just lost."""
        s = float(self.p.step)
        r = self.p.protect_px / s
        f, keep = self._frame, self.p.protect_frames
        out = [((t.x - ox) / s, (t.y - oy) / s, r) for t in self._tracks if t.proven and f - t.moved_f <= keep]
        out += [((x - ox) / s, (y - oy) / s, r) for fl, x, y, _n, mf in self._lost
                if f - fl <= self.p.inherit_frames and f - mf <= keep]
        return out

    # -- per frame -------------------------------------------------------------
    def reset(self) -> None:
        """Forget the cluster tracks and the online map (a new scene: ROI changed, project loaded)."""
        self.reset_tracks()
        self.online = None
        self._geom = None
        self._coarse = None

    def reset_tracks(self) -> None:
        """Forget the cluster tracks only, the learned lights kept (a gap in the frames: STANDBY, a stall)."""
        self._tracks, self._lost = [], []

    def update(self, gray: np.ndarray, offset: Sequence[float] = (0, 0),
               frame_wh: Optional[Tuple[int, int]] = None) -> List[MarkerCluster]:
        p = self.p
        if gray.ndim == 3:
            gray = gray[:, :, 0]
        ox, oy = int(offset[0]), int(offset[1])
        s = max(1, int(p.step))
        if s > 1:      # every s-th pixel (nearest, exact factor: = gray[::s, ::s], faster)
            h = cv2.resize(gray, (gray.shape[1] // s, gray.shape[0] // s), interpolation=cv2.INTER_NEAREST)
        else:
            h = gray
        geom = (ox, oy, h.shape[0], h.shape[1])
        if geom != self._geom:
            self.reset()
            self._geom = geom
            if p.online:
                self.online = OnlineStaticMap(h.shape, max(1, p.online_cell // s), p.online_alpha,
                                              p.online_on, p.online_off)
        self._frame += 1
        if self._coarse is None or self._frame % max(1, p.level_every) == 0:
            # a sparse sample (every 8th detection pixel): the zone's bright level and the local background
            self._coarse = np.ascontiguousarray(h[4::8, 4::8])
            level = float(np.percentile(self._coarse, 90)) if self._coarse.size else 0.0
            self._T = int(max(p.t_abs, min(p.t_max, level + p.level_margin)))
        _, m = cv2.threshold(h, self._T - 1, 255, cv2.THRESH_BINARY)
        free = self._plate_mask(ox, oy, h.shape, frame_wh)
        if free is not None:
            cv2.bitwise_and(m, free, dst=m)
        n_px = int(cv2.countNonZero(m))
        self.last = {"T": self._T, "n_px": n_px, "plate": free is not None,
                     "static_cells": 0 if self.online is None else self.online.n_cells}
        if n_px == 0:
            if self.online is not None:
                self.online.update(np.zeros(0, np.int64), np.zeros(0, np.int64), self._protect(ox, oy))
            self._step_tracks([])
            return []
        learned = False
        if p.max_lit_px > 0 and n_px > p.max_lit_px:
            m = self._flood_check(m, ox, oy)
            if m is None:                                 # flooded: no cluster this frame
                self.last["flooded"] = 1
                self._step_tracks([])
                return []
            learned = True                                # the online map took this frame from its cells
        pts = cv2.findNonZero(m)
        if pts is None:
            self._step_tracks([])
            return []
        pts = pts.reshape(-1, 2)
        xs = pts[:, 0].astype(np.int64)
        ys = pts[:, 1].astype(np.int64)
        if self.online is not None and not learned:
            self.online.update(xs, ys, self._protect(ox, oy))
            live = ~self.online.lit_static(xs, ys)
            xs, ys = xs[live], ys[live]
            self.last["static_cells"] = self.online.n_cells
        blobs = self._blobs(h, xs, ys, ox, oy) if len(xs) else []
        if blobs is None:
            self.last["flooded"] = 1
            self._step_tracks([])
            return []
        self.last["blobs"] = len(blobs)
        clusters = [c for c in cluster_blobs(blobs, p.cluster_dx, p.cluster_dy) if c.area <= p.max_cluster_px]
        self._step_tracks(clusters)
        self.last["clusters"] = len(clusters)
        self.last["proven"] = sum(1 for c in clusters if c.proven)
        return clusters

    def _flood_check(self, m: np.ndarray, ox: int, oy: int) -> Optional[np.ndarray]:
        """A frame with more than ``max_lit_px`` lit points: the online map learns it from its cell grid (no
        per-point work, the same cells a point-wise update hits).  Still more than ``max_lit_px`` off the learned
        lights: flooded (glare, a flash, the camera blown out) -> None, no cluster this frame.  Else ``m`` without
        the learned lights (a lasting flood, learned in ~36 frames: the frame is read again, cheaply)."""
        om = self.online
        if om is None:
            return None
        c = om.cell
        hh, ww = m.shape
        pad = np.zeros((om.gh * c, om.gw * c), np.uint8)
        pad[:hh, :ww] = m
        blocks = pad.reshape(om.gh, c, om.gw, c).transpose(0, 2, 1, 3)       # (gh, gw, c, c), a view of pad
        om.update_hits((blocks.max(axis=(2, 3)) > 0).astype(np.float32), self._protect(ox, oy))
        self.last["static_cells"] = om.n_cells
        blocks[om.static] = 0                                                # the learned lights out
        if int(np.count_nonzero(pad)) > self.p.max_lit_px:
            return None
        return np.ascontiguousarray(pad[:hh, :ww])

    def _blobs(self, h: np.ndarray, xs: np.ndarray, ys: np.ndarray, ox: int, oy: int) -> List[MarkerBlob]:
        p = self.p
        s = max(1, int(p.step))
        a2 = s * s
        st = label_points(xs, ys, h[ys, xs], cell=max(1, p.join_cell), shape=h.shape, sat_level=p.sat_level)
        out: List[MarkerBlob] = []
        co = self._coarse
        areas, nsats = st["area"] * a2, st["n_sat"] * a2
        cand = np.nonzero((areas >= p.min_area_px) & (areas <= p.max_blob_px) & (nsats >= p.min_sat_px))[0]
        if p.max_blobs > 0 and len(cand) > p.max_blobs:
            return None                                   # glitter, not a costume: the frame is flooded
        for i in cand:
            area = int(areas[i])
            nsat = int(nsats[i])
            cx, cy = float(st["cx"][i]), float(st["cy"][i])
            mean = float(st["sw"][i]) / max(1, int(st["area"][i]))
            bg = 0.0
            if co is not None and co.size:
                gx = int(cx * co.shape[1] / h.shape[1])
                gy = int(cy * co.shape[0] / h.shape[0])
                win = co[max(0, gy - 3):gy + 4, max(0, gx - 3):gx + 4]
                bg = float(np.median(win)) if win.size else 0.0
            if mean - bg < p.contrast:
                continue
            out.append(MarkerBlob(
                x=ox + cx * s, y=oy + cy * s, area=area, n_sat=nsat, mean=mean, bg=bg,
                x0=ox + float(st["x0"][i]) * s, y0=oy + float(st["y0"][i]) * s,
                x1=ox + float(st["x1"][i]) * s + s - 1, y1=oy + float(st["y1"][i]) * s + s - 1))
        return out

    def _step_tracks(self, clusters: List[MarkerCluster]) -> None:
        """Associate this frame's clusters with the cluster tracks (greedy nearest within ``link_px``),
        prove the ones that moved, birth / inherit / retire."""
        p, f = self.p, self._frame
        pairs = []
        for ti, t in enumerate(self._tracks):
            for ci, c in enumerate(clusters):
                d = math.hypot(c.x - t.x, c.y - t.y)
                if d <= p.link_px:
                    pairs.append((d, ti, ci))
        pairs.sort()
        t_used, c_used = set(), set()
        for d, ti, ci in pairs:
            if ti in t_used or ci in c_used:
                continue
            t_used.add(ti)
            c_used.add(ci)
            t, c = self._tracks[ti], clusters[ci]
            t.x, t.y, t.last = c.x, c.y, f
            t.seen += 1
            t.travel = max(t.travel, math.hypot(c.x - t.bx, c.y - t.by))
            t.proven = t.proven or t.travel >= p.prove_travel_px
            if math.hypot(c.x - t.ax, c.y - t.ay) >= p.prove_travel_px:
                t.moved_f, t.ax, t.ay = f, c.x, c.y       # it moved by itself: protected from the online map
            c.track, c.proven, c.seen = t.tid, t.proven, t.seen
        # the same tape jumped: a proven track seen last frame and left unmatched, a cluster left unmatched
        # within ``inherit_px`` (a turn shows another piece of tape: the centroid moves 100-200 px at once)
        pairs = []
        for ti, t in enumerate(self._tracks):
            if ti in t_used or not t.proven or t.last != f - 1:
                continue
            for ci, c in enumerate(clusters):
                if ci not in c_used:
                    d = math.hypot(c.x - t.x, c.y - t.y)
                    if d <= p.inherit_px:
                        pairs.append((d, ti, ci))
        for d, ti, ci in sorted(pairs):
            if ti in t_used or ci in c_used:
                continue
            t_used.add(ti)
            c_used.add(ci)
            t, c = self._tracks[ti], clusters[ci]
            t.x, t.y, t.last = c.x, c.y, f
            t.ax, t.ay = c.x, c.y                         # the jump is not a move of its own: moved_f kept
            t.seen += 1
            c.track, c.proven, c.seen = t.tid, True, t.seen
        # proven anchors for inheritance: proven tracks (alive) + proven tracks lost recently
        self._lost = [a for a in self._lost if f - a[0] <= p.inherit_frames]
        # (x, y, seen, moved_f, its tape unseen this frame: lost, or alive and left unmatched)
        anchors = ([(t.x, t.y, t.seen, t.moved_f, t.last < f) for t in self._tracks if t.proven]
                   + [(x, y, n, mf, True) for _, x, y, n, mf in self._lost])
        for ci, c in enumerate(clusters):
            if ci in c_used:
                continue
            near = [(math.hypot(c.x - a[0], c.y - a[1]), a) for a in anchors]
            near = [(d, a) for d, a in near if d <= p.inherit_px]
            proven = bool(near)
            moved_f = -(1 << 30)
            if near:
                _d, a = min(near, key=lambda z: z[0])
                # born near a tape that is not seen this frame: that tape back (a turn, an occlusion) -- its own
                # history.  Beside a tape seen this frame (another dancer, or a light lit beside her): a short
                # grace, then it must move by itself to stay out of the online map
                moved_f = a[3] if a[4] else f - p.protect_frames + p.birth_grace_frames
            t = _CTrack(tid=self._next_id, x=c.x, y=c.y, bx=c.x, by=c.y, last=f, proven=proven,
                        seen=max(a[2] for _d, a in near) if near else 1, moved_f=moved_f, ax=c.x, ay=c.y)
            self._next_id += 1
            self._tracks.append(t)
            c.track, c.proven, c.seen = t.tid, proven, t.seen
        keep = []
        for t in self._tracks:
            if f - t.last > p.max_gap:
                if t.proven:
                    self._lost.append((t.last, t.x, t.y, t.seen, t.moved_f))
            else:
                keep.append(t)
        self._tracks = keep

    # -- read-outs -------------------------------------------------------------
    @property
    def n_tracks(self) -> int:
        return len(self._tracks)
