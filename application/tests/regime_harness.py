"""The audit's CPU harness (B3): the shipped post-YOLO chain driven by synthetic detections.

Ported from the 2026-11 audit's throwaway scripts (``tmp_analysis/audit-2026-11/n_dancers/harness.py``
and its siblings under ``contact/``, ``stillness/``, ``vertical/``, ``dusk/``) so the five production
regimes are scenarios of the suite (Plan Cordée B3, ``test_b3_regime_*.py``).

Per synthetic 20 fps frame it drives the real ``FrameProcessor`` built with ``model=None``:
``_guard_person_height`` -> ``_filter_duplicate_detections`` (size gate, small splice, shadow
suppression, dedupe) -> ``replay_gpu_cached`` (motion feed, motion cross-validation, exclusion, cold
blobs, ``DancerTracker.update``, finalize, ``IdentitySlots.update`` with the clean-plate foreground)
and reads ``FrameProcessor.last_emitted``: what OSC carries.

Shipped defaults unless a scenario says otherwise (``config.DETECTION_DEFAULTS`` /
``ProcessingSettings`` defaults). Tracker space == original space unless ``pad_y`` is given.

What it proves: what the logic does with these inputs, and its time constants. What it does not:
how often the detector produces those inputs on real images (that is B4's labelled footage).
"""
from __future__ import annotations

import os

os.environ.setdefault("CUDA_VISIBLE_DEVICES", "")

import cv2  # noqa: E402
import numpy as np  # noqa: E402

from core import config  # noqa: E402
from core.foreground import CleanPlate  # noqa: E402
from core.pipeline import FrameProcessor, ProcessingSettings  # noqa: E402
from core.tracker import DancerTrack  # noqa: E402

FPS = 20.0
PH = 125   # person height, px (the dancer at the 25 m wall is ~123-128 px at 1280)

# COCO-17 standing skeleton in body heights, zero-mean (centroid == body centre)
_T = np.array([
    (0.00, -0.42), (0.02, -0.44), (-0.02, -0.44), (0.04, -0.43), (-0.04, -0.43),
    (0.10, -0.30), (-0.10, -0.30), (0.14, -0.14), (-0.14, -0.14), (0.15, 0.00), (-0.15, 0.00),
    (0.07, 0.02), (-0.07, 0.02), (0.07, 0.24), (-0.07, 0.24), (0.07, 0.46), (-0.07, 0.46)], float)
TEMPLATE = _T - _T.mean(axis=0)
# the order in which keypoints vanish on a dark or cut body: legs and arms first
_HIDE_ORDER = [16, 15, 14, 13, 10, 9, 8, 7, 4, 3, 2, 1]


def make_det(x, y, h, rng, conf=0.8, n_visible=17, jitter=0.01, pad_y=0.0):
    """One YOLO-like pose detection ``(keypoints, confidence, bbox xywh)``, centred on (x, y) in
    original space; ``pad_y`` moves it into a letterboxed tracker space."""
    k = TEMPLATE * h + np.array([x, y + pad_y]) + rng.normal(0, jitter * h, (17, 2))
    c = np.clip(rng.normal(conf, 0.04, 17), 0.05, 0.99)
    if n_visible < 17:
        c[_HIDE_ORDER[: 17 - n_visible]] = 0.05
    bbox = np.array([x - 0.2 * h, y + pad_y - 0.5 * h, 0.4 * h, h], dtype=np.float64)
    return k, c, bbox


def union_det(xa, xb, y, h, rng):
    """One YOLO box over two bodies in contact: the union box and a mixed (mean) skeleton."""
    ka, _ca, ba = make_det(xa, y, h, rng)
    kb, _cb, bb = make_det(xb, y, h, rng)
    x0, x1 = min(ba[0], bb[0]), max(ba[0] + ba[2], bb[0] + bb[2])
    return 0.5 * (ka + kb), np.full(17, 0.6), np.array([x0, y - 0.5 * h, x1 - x0, h], dtype=np.float64)


class Scene:
    """Synthetic mono frames: a dark noisy wall (``wall`` DN) and bright body ellipses (``wall + contrast``).
    ``light`` scales the whole frame (a dusk fade, a cloud)."""

    def __init__(self, w=1280, h=1280, seed=0, wall=25.0, contrast=70.0, noise=2.0, static_figures=()):
        rng = np.random.default_rng(seed)
        self.w, self.h = w, h
        self.contrast = contrast
        base = np.full((h, w), wall, np.float32)
        for (x, y, ph) in static_figures:    # a wall stain shaped like a person
            cv2.ellipse(base, (int(x), int(y)), (int(0.2 * ph), int(0.5 * ph)), 0, 0, 360, wall + 35.0, -1)
        self.base = base
        self.noise = [rng.normal(0, noise, (h, w)).astype(np.float32) for _ in range(8)]
        self.i = 0

    def render(self, bodies, light=1.0, contrast=None):
        c = self.contrast if contrast is None else contrast
        img = self.base.copy()
        for (x, y, ph) in bodies:
            cv2.ellipse(img, (int(x), int(y)), (int(0.2 * ph), int(0.5 * ph)), 0, 0, 360,
                        float(self.base[min(self.h - 1, max(0, int(y))), min(self.w - 1, max(0, int(x)))]) + c, -1)
        img = img * light + self.noise[self.i % len(self.noise)]
        self.i += 1
        return np.clip(img, 0, 255).astype(np.uint8)


def make_proc(max_dancers=None, person_height=PH, plate=None, **settings_kw):
    """The shipped ``FrameProcessor`` with ``model=None``, its tracker logger off (nothing written),
    OSC off, an output clock driven by ``step``."""
    DancerTrack._id_counter = 0
    s = ProcessingSettings(confidence=config.DETECTION_DEFAULTS["confidence"],
                           imgsz=config.DETECTION_DEFAULTS["yolo_imgsz"], use_fp16=False,
                           enhance_enabled=False, enhance_lite=False, enhance_force=False,
                           person_height_px=person_height, use_gpu_path=False)
    for k, v in settings_kw.items():
        setattr(s, k, v)
    p = FrameProcessor(model=None, settings=s)
    if max_dancers is not None:
        p.configure_identity_slots(max_dancers=max_dancers)
    p.tracker.logger.enabled = False
    p._t = 0.0
    p.set_output_clock(lambda: p._t)
    if plate is not None:
        p.set_clean_plate(plate)
    return p


def plate_from(scene, n=40, light=1.0):
    """An empty-wall clean plate captured from ``scene`` at ``light`` (what Calibrate records)."""
    return CleanPlate.from_frames([scene.render([], light=light) for _ in range(n)], source="synthetic")


def step(proc, dets, gray, frame_no, w, h, box_conf=0.6, pad_y=0.0):
    """One frame through the shipped chain; returns the emitted slot tracks."""
    proc._t = frame_no / FPS
    proc._last_box_confs = {proc._bbox_conf_key(d[2]): box_conf for d in dets}
    proc.last_raw_det_heights = [float(d[2][3]) for d in dets]
    ph = int(proc.settings.person_height_px)
    proc._guard_person_height(dets, 1.0)
    dets = proc._filter_duplicate_detections(dets, effective_person_height=ph)
    space = dict(person_height=ph, scale=1.0, pad_x=0.0, pad_y=float(pad_y), roi_x=0, roi_y=0, frame_width=w)
    proc.replay_gpu_cached(dets, space, gray, w, h, frame_no, {})
    return [(int(t.track_id), float(t.smoothed_centroid[0]), float(t.smoothed_centroid[1]), t.slot_state)
            for t in proc.last_emitted]


def run(dancers, n_frames, proc, scene=None, detected=None, det_kw=None, extra=None, order=None,
        light=None, seed=0, start=0, w=None, h=None):
    """Drive ``n_frames`` frames. ``dancers``: {name: f(i) -> (x, y, h) or None}. ``detected(name, i)``
    -> bool (YOLO sees her this frame; default always). ``scene=None`` -> no gray (no motion model, no
    foreground: the pure association logic). Returns (truth per frame, emitted per frame)."""
    rng = np.random.default_rng(seed)
    det_kw = det_kw or {}
    w = w or (scene.w if scene is not None else 1280)
    h = h or (scene.h if scene is not None else 1280)
    gts, outs = [], []
    for i in range(start, start + n_frames):
        g = {n: f(i) for n, f in dancers.items() if f(i) is not None}
        names = list(g) if order is None else order(i, list(g))
        dets = [make_det(*g[n], rng, **det_kw.get(n, {})) for n in names
                if detected is None or detected(n, i)]
        if extra is not None:
            dets += extra(i, rng)
        gray = None if scene is None else scene.render(list(g.values()),
                                                       light=1.0 if light is None else light(i))
        outs.append(step(proc, dets, gray, i, w, h))
        gts.append(g)
    return gts, outs


def score(frames_gt, frames_out, on_h=0.5):
    """Per dancer: coverage, longest hole (s), seconds to the first point, slot ids worn (changes only).
    A point is ON a dancer when within ``on_h`` x her height of her centre (nearest dancer wins)."""
    names = sorted({n for g in frames_gt for n in g})
    present = {n: 0 for n in names}
    covered = {n: 0 for n in names}
    cur_hole = {n: 0 for n in names}
    max_hole = {n: 0 for n in names}
    ids_seen = {n: [] for n in names}
    first_point = {n: None for n in names}
    first_present = {n: None for n in names}
    ghost_points = 0
    for i, (g, o) in enumerate(zip(frames_gt, frames_out)):
        hit = {}
        for sid, x, y, _st in o:
            best, bd = None, 1e9
            for n, (gx, gy, gh) in g.items():
                d = float(np.hypot(x - gx, y - gy)) / gh
                if d < bd:
                    best, bd = n, d
            if best is not None and bd <= on_h:
                hit.setdefault(best, []).append(sid)
            else:
                ghost_points += 1
        for n in g:
            present[n] += 1
            if first_present[n] is None:
                first_present[n] = i
            if n in hit:
                covered[n] += 1
                cur_hole[n] = 0
                if first_point[n] is None:
                    first_point[n] = i
                sid = hit[n][0]
                if not ids_seen[n] or ids_seen[n][-1] != sid:
                    ids_seen[n].append(sid)
            else:
                cur_hole[n] += 1
                max_hole[n] = max(max_hole[n], cur_hole[n])
        for n in names:
            if n not in g:
                cur_hole[n] = 0
    out = {"ghost_points": ghost_points, "per_dancer": {}}
    for n in names:
        out["per_dancer"][n] = {
            "coverage": covered[n] / max(1, present[n]),
            "longest_hole_s": max_hole[n] / FPS,
            "first_point_after_s": (None if first_point[n] is None
                                    else (first_point[n] - first_present[n]) / FPS),
            "slot_ids": ids_seen[n]}
    return out


# ---- motion paths: f(i) -> (x, y, h) or None (absent) ----

def sway(x0, y0, h, ax=0.4, ay=0.15, period_s=5.0, phase=0.0, start=0, end=None):
    def f(i):
        if i < start or (end is not None and i >= end):
            return None
        a = 2 * np.pi * (i / FPS) / period_s + phase
        return (x0 + ax * h * np.sin(a), y0 + ay * h * np.sin(2 * a), h)
    return f


def still(x0, y0, h, start=0, end=None):
    def f(i):
        if i < start or (end is not None and i >= end):
            return None
        return (x0, y0, h)
    return f


def path(points, h):
    """points: [(frame, x, y)] piecewise linear; absent outside the first and last frame."""
    fr = [p[0] for p in points]
    xs = [p[1] for p in points]
    ys = [p[2] for p in points]

    def f(i):
        if i < fr[0] or i > fr[-1]:
            return None
        return (float(np.interp(i, fr, xs)), float(np.interp(i, fr, ys)), h)
    return f


def chain(*fs):
    def f(i):
        for g in fs:
            r = g(i)
            if r is not None:
                return r
        return None
    return f
