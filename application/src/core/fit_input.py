"""The network input fitted to the working zone (hub walldance#t-070, F1): « the input that fits this zone on this
machine ».

Thomas, 28/11: « the operator will draw a working ROI, and we should adjust working resolution to best leverage the
available pixel while not overloading the machine ».  Given the zone's size, the dancer's height in it when the
dancer step has measured it, the model and what this machine has been timed at, ``fit_input`` returns ONE input
shape and the numbers a technician can read: the dancers' height at the network, the share of the input the zone
fills, the frame time expected, and which engine would run it (``core.model_manager.engine_for``, the dynamic
engine's unit).  It only proposes: applying is the technician's press in STANDBY (« Use it » under the zone).

The rule (design gates/fit2, measures gates/fit1 on the 08/10 facade takes, model l, zone 965 x 1771):

1. **The shape hugs the zone**: the zone's proportions, each side rounded UP to a multiple of 32 -- no padding to
   speak of.  The zone is the ROI as drawn: the input transform (core/input_transform.py) turns the camera image
   at the source, so the ROI already lives in the turned picture and the app passes ``rotation=0``; a caller with a
   zone in raw sensor pixels passes the project's ``input_rotation`` (90 / 270 swap the sides).
2. **The scale aims at the dancer's height**: about ``TARGET_PX`` (117 px) at the network, l @ 1920 x 1056's median
   on the facade, the best recall on every take (91.7 % against 90.4 at 1792 x 992 and 1536 square, 89.6 at the
   1920 square); 110-200 px is acceptable (the band's own limits).  Not measured yet: ``UNMEASURED_SCALE`` (1.08)
   of the zone, the scale of that best.  The scale stays within ``SCALE_RANGE`` (0.7-1.2: a wrong measure must not
   shrink or blow her up beyond it) and each side within the dynamic engine's profile ``SIDE_RANGE`` (640-1920).
3. **The machine caps it**: the frame expected (``TimingTable``, ms against megapixels, a straight line through
   the points measured on this machine) stays under ``FRAME_TARGET_MS`` (55 ms) -- the scale is lowered until it
   does, never under 0.7 for that -- and never over the 15 fps floor ``FRAME_FLOOR_MS`` (66.7 ms): only that floor
   lowers it under 0.7.  The proposal then says the dancer's height it leaves.

On the facade's zone, not measured: 1920 x 1056 (height x width, the app's way), scale 1.084, the zone fills 99 %,
l about 32 ms a frame on the show laptop (its 26/11 figure, seeded).  Pure: no I/O but ``engine_for``'s look at the
models folder (``load_timing`` reads a table file; the app calls it once).
"""
from __future__ import annotations

import json
import math
import os
from dataclasses import dataclass
from typing import Any, Dict, Mapping, Optional, Sequence, Tuple

from core.dancer_step import BAND_NOTE_PX, BAND_WARN_PX
from core.input_shape import STRIDE

TARGET_PX = 117.0                  # the dancer's median height at the network aimed at (fit1: l @ 1920 x 1056)
BAND_PX = (BAND_WARN_PX, BAND_NOTE_PX)   # acceptable (110-200 px): the live band's limits
UNMEASURED_SCALE = 1.08            # the zone's scale while her height is not measured (the facade's best, 1.084)
SCALE_RANGE = (0.7, 1.2)           # never under / over this scale of the zone on the dancer's measure
SIDE_RANGE = (640, 1920)           # each side of the input: the dynamic engine's profile (min 640, max 1920)
FRAME_TARGET_MS = 55.0             # the frame expected stays under this (the plan's rule) ...
FRAME_FLOOR_MS = 1000.0 / 15.0     # ... and never over the 15 fps floor (the owner's, 28/11)
BETTER_BY = 0.05                   # the band / readiness name the fitted input when it differs by this share
BUILD_TIME = "about 5 minutes"     # a dynamic engine's build on the laptop, at set-up only
_SCALE_STEP = 0.0025               # the machine cap lowers the scale by this much at a time

# the ``limit`` of a proposal: what held the scale where it is
LIMIT_SCALE = "scale"              # SCALE_RANGE (the dancer's measure asked for more, or less)
LIMIT_PROFILE = "profile"          # SIDE_RANGE (the zone too long for 1920 a side, or too small for 640)
LIMIT_MACHINE = "machine"          # lowered to FRAME_TARGET_MS
LIMIT_FLOOR = "floor"              # over the target even at 0.7: lowered to the 15 fps floor (or could not reach it)


# ---------------------------------------------------------------------------------------------------- timing
@dataclass(frozen=True)
class TimingTable:
    """What this machine has been timed at: ``points`` = (model, megapixels of the input, ms).  ``what`` says which
    ms (a frame at the 95th percentile beside TouchDesigner on the laptop; the YOLO call alone on the bench).
    ``seeded``: figures carried from earlier measures, not measured by this table's own run."""
    machine: str
    points: Tuple[Tuple[str, float, float], ...]
    what: str = "frame p95"
    seeded: bool = False

    def models(self) -> Tuple[str, ...]:
        return tuple(dict.fromkeys(m for m, _x, _y in self.points))

    def line(self, model: str) -> Optional[Tuple[float, float]]:
        """(ms at 0 Mpx, ms per Mpx) for ``model``: least squares through its points; one point (or a fit that
        would give a negative time at 0, or no growth): proportional to the pixels, through that point -- the safe
        side above it, where the cap matters.  A model not timed here: the heaviest one's line.  None: no point."""
        pts = [(x, y) for m, x, y in self.points if m == model and x > 0 and y > 0]
        if not pts:
            others = [m for m in self.models() if m != model]
            if not others:
                return None
            lines = [ln for ln in (self.line(m) for m in others) if ln is not None]
            return max(lines, key=lambda ln: ln[0] + 2.0 * ln[1]) if lines else None
        n = len(pts)
        mx = sum(x for x, _y in pts) / n
        my = sum(y for _x, y in pts) / n
        var = sum((x - mx) ** 2 for x, _y in pts)
        if n >= 2 and var > 1e-9:
            slope = sum((x - mx) * (y - my) for x, y in pts) / var
            icpt = my - slope * mx
            if slope > 0 and icpt >= 0:
                return icpt, slope
        return 0.0, sum(x * y for x, y in pts) / sum(x * x for x, _y in pts)

    def ms(self, model: str, mpx: float) -> Optional[float]:
        ln = self.line(model)
        return None if ln is None else ln[0] + ln[1] * float(mpx)

    def timed(self, model: str) -> bool:
        return any(m == model for m, _x, _y in self.points)


_MPX_1920R = 1920 * 1056 / 1e6
# The show laptop beside TouchDesigner, 26/11 (the swipe's dossier, the holds of 26/11): l @ 1920 x 1056 a frame of
# 31.9 ms at the 95th percentile, x 51.5 ms.  One point each: proportional to the pixels until measure 2 (the laptop,
# three or four inputs per model) replaces it -- a models-folder ``frame_timing.json`` (``load_timing``).
LAPTOP_SEED = TimingTable(
    machine="the show laptop's 26/11 figures (seeded)",
    points=(("yolo11l-pose", _MPX_1920R, 31.9), ("yolo11x-pose", _MPX_1920R, 51.5)),
    what="frame p95", seeded=True)
# The bench (mgr-ran, RTX 3090, gates/fit1 29/11): the app's YOLO call alone, mean of the takes' p95.
MGR_RAN_BENCH = TimingTable(
    machine="the bench's 29/11 figures (the YOLO call alone)",
    points=(("yolo11l-pose", 1280 * 1280 / 1e6, 14.39), ("yolo11l-pose", 1760 * 960 / 1e6, 13.44),
            ("yolo11l-pose", 1792 * 992 / 1e6, 13.52), ("yolo11l-pose", _MPX_1920R, 14.69),
            ("yolo11l-pose", 1536 * 1536 / 1e6, 15.36), ("yolo11l-pose", 1920 * 1920 / 1e6, 22.43),
            ("yolo11x-pose", 1792 * 992 / 1e6, 20.11), ("yolo11x-pose", _MPX_1920R, 23.31)),
    what="YOLO call p95")
TIMING_FILE = "frame_timing.json"     # in the models folder: this machine's own table (written by a timing run)
BENCH_HOSTS = ("mgr-ran",)


def load_timing(path: str) -> Optional[TimingTable]:
    """A table from JSON (``{"machine": ..., "what": ..., "seeded": false, "points": [[model, mpx, ms], ...]}``),
    or None when the file is absent or not such a table."""
    try:
        with open(path, "r", encoding="utf-8") as fh:
            raw = json.load(fh)
        pts = tuple((str(m), float(x), float(y)) for m, x, y in raw["points"])
        if not pts or any(x <= 0 or y <= 0 for _m, x, y in pts):
            return None
        return TimingTable(machine=str(raw.get("machine") or os.path.basename(path)), points=pts,
                           what=str(raw.get("what") or "frame p95"), seeded=bool(raw.get("seeded", False)))
    except (OSError, ValueError, KeyError, TypeError):
        return None


def machine_timing(models_dir: Optional[str] = None, host: str = "") -> TimingTable:
    """This machine's table: its own ``frame_timing.json`` in the models folder when there is one, else the bench's
    figures on the bench, else the show laptop's (seeded) -- the laptop is where the show runs, and its figures are
    the slower ones."""
    if models_dir:
        own = load_timing(os.path.join(models_dir, TIMING_FILE))
        if own is not None:
            return own
    if str(host).split(".")[0].lower() in BENCH_HOSTS:
        return MGR_RAN_BENCH
    return LAPTOP_SEED


# ---------------------------------------------------------------------------------------------------- engine
def _engine_for(model: str, shape):
    """The dynamic engine's unit decides which engine runs a shape (``core.model_manager.engine_for``; shape =
    (width, height), or an int for a square).  Imported here, late: this module stays importable without
    ultralytics, and the tests replace this function."""
    from core.model_manager import engine_for
    return engine_for(model, shape)


def engine_choice(model: str, shape):
    """``engine_for``'s answer, or an answer with no path when it cannot be asked (a build without it, an error):
    the proposal then says no engine serves it, never fails."""
    try:
        return _engine_for(model, shape)
    except Exception as exc:  # noqa: BLE001 - a proposal never breaks the app
        return _NoEngine(None, None, f"no engine choice ({type(exc).__name__}: {exc})")


@dataclass(frozen=True)
class _NoEngine:
    path: Optional[str]
    kind: Optional[str]
    reason: str


def served(engine) -> bool:
    return engine is not None and bool(getattr(engine, "path", None))


# ---------------------------------------------------------------------------------------------------- proposal
@dataclass(frozen=True)
class Proposal:
    """One input for a zone.  ``shape`` = (width, height) of the network input, multiples of 32; ``scale`` the
    letterbox scale it gives the zone; ``dancer_px`` her median height at the network (None: not measured);
    ``fill`` the share of the input that is zone; ``est_frame_ms`` the table's ms for it (None: not timed);
    ``engine`` ``engine_for``'s answer (``path`` None: nothing here runs it); ``why`` how it was chosen, in words.
    ``limit``: what held the scale (``LIMIT_*``, "" when it is the aim's); ``timing``: the table it was timed on."""
    shape: Tuple[int, int]
    scale: float
    dancer_px: Optional[float]
    fill: float
    est_frame_ms: Optional[float]
    engine: Any
    why: str
    model: str = ""
    limit: str = ""
    timing: Optional[TimingTable] = None

    @property
    def hw(self) -> Tuple[int, int]:
        """(height, width): the project key ``yolo_shape``'s order."""
        return (int(self.shape[1]), int(self.shape[0]))

    @property
    def label(self) -> str:
        """What the app shows: height x width, « 1920 x 1056 » (as ``Candidate.label``)."""
        return f"{int(self.shape[1])} x {int(self.shape[0])}"

    @property
    def mpx(self) -> float:
        return int(self.shape[0]) * int(self.shape[1]) / 1e6

    @property
    def served(self) -> bool:
        return served(self.engine)


def _ceil32(v: float) -> int:
    return int(math.ceil(float(v) / STRIDE - 1e-9)) * STRIDE


def _shape_at(zw: float, zh: float, s: float) -> Tuple[int, int]:
    lo, hi = SIDE_RANGE
    return (min(hi, max(lo, _ceil32(zw * s))), min(hi, max(lo, _ceil32(zh * s))))


def _scale_of(zw: float, zh: float, shape: Tuple[int, int]) -> float:
    """The app's letterbox scale (core/gpu_pipeline.py: min of the two ratios, no upper limit)."""
    return min(shape[0] / float(zw), shape[1] / float(zh))


def fit_input(zone_w: float, zone_h: float, *, rotation, dancer_h_zone: Optional[float] = None, model: str,
              timing: Optional[TimingTable]) -> Proposal:
    """The input that fits this zone on this machine (the module's rule).  ``zone_w`` x ``zone_h``: the zone in the
    picture the network is fed (the ROI); ``rotation``: the quarter turn between that zone and the network (0 in
    the app); ``dancer_h_zone``: her height in zone pixels (the dancer step's ``height_px``), None when not measured;
    ``timing``: this machine's table (None: no machine cap, said so).  Raises ValueError on an empty zone."""
    zw, zh = float(zone_w), float(zone_h)
    if zw <= 0 or zh <= 0:
        raise ValueError(f"zone {zone_w} x {zone_h}: no zone")
    rot = int(rotation or 0) % 360
    if rot in (90, 270):
        zw, zh = zh, zw
    d = float(dancer_h_zone) if dancer_h_zone and float(dancer_h_zone) > 0 else None
    why = [f"zone {zw:.0f} x {zh:.0f}" + (f" (turned {rot} deg)" if rot else "")]
    limit = ""
    if d is not None:
        aim = TARGET_PX / d
        why.append(f"dancer {d:.0f} px in the zone, aimed at ~{TARGET_PX:.0f} px")
    else:
        aim = UNMEASURED_SCALE
        why.append(f"dancer not measured yet: scale {UNMEASURED_SCALE:.2f} of the zone (the facade's best)")
    s = min(SCALE_RANGE[1], max(SCALE_RANGE[0], aim))
    if abs(s - aim) > 1e-9:
        limit = LIMIT_SCALE
        why.append(f"held at scale {s:.2f} ({'more adds no detail' if aim > s else 'never smaller on a measure'})")
    s_prof = SIDE_RANGE[1] / max(zw, zh)
    if s > s_prof:
        s, limit = s_prof, LIMIT_PROFILE
        why.append(f"the largest input the engine takes ({SIDE_RANGE[1]} a side)")

    def est(shape: Tuple[int, int]) -> Optional[float]:
        return None if timing is None else timing.ms(model, shape[0] * shape[1] / 1e6)

    shape = _shape_at(zw, zh, s)
    ms = est(shape)
    if ms is not None and ms > FRAME_TARGET_MS:
        floor_s = min(s, SCALE_RANGE[0])
        while s - _SCALE_STEP >= floor_s - 1e-9 and ms > FRAME_TARGET_MS:
            s -= _SCALE_STEP
            shape = _shape_at(zw, zh, s)
            ms = est(shape)
        limit = LIMIT_MACHINE
        if ms > FRAME_TARGET_MS:                        # still over at 0.7: only the 15 fps floor goes lower
            lowered = ms > FRAME_FLOOR_MS
            while ms > FRAME_FLOOR_MS and shape != (SIDE_RANGE[0], SIDE_RANGE[0]) and s > _SCALE_STEP:
                s -= _SCALE_STEP
                shape = _shape_at(zw, zh, s)
                ms = est(shape)
            limit = LIMIT_FLOOR
            why.append(f"over the {FRAME_TARGET_MS:.0f} ms target even at scale {SCALE_RANGE[0]:.1f}"
                       + ((": lowered to keep 15 fps" if lowered else ", under the 15 fps floor")
                          if ms <= FRAME_FLOOR_MS else ": this machine cannot keep 15 fps with this model here"))
        else:
            why.append(f"lowered to fit this machine (under {FRAME_TARGET_MS:.0f} ms a frame)")
    raised = _scale_of(zw, zh, shape) > _scale_of(zw, zh, (_ceil32(zw * s), _ceil32(zh * s))) + 1e-6
    if raised:                                          # a side raised to the profile's minimum enlarges the zone
        limit = limit if limit in (LIMIT_MACHINE, LIMIT_FLOOR) else LIMIT_PROFILE
        why.append(f"the smallest input the engine takes ({SIDE_RANGE[0]} a side) shows the zone at scale "
                   f"{_scale_of(zw, zh, shape):.2f}")
    a = _scale_of(zw, zh, shape)
    px = d * a if d is not None else None
    if px is not None:
        if px < BAND_PX[0]:
            why.append(f"the dancer stays small (~{px:.0f} px)")
        elif px > BAND_PX[1]:
            why.append(f"the dancer stays large (~{px:.0f} px)")
    fill = (int(zw * a) * int(zh * a)) / float(shape[0] * shape[1])
    if timing is None:
        why.append("frame time unknown: no timing table")
    elif ms is not None:
        why.append(f"a frame ~{ms:.0f} ms ({timing.what}) from {timing.machine}"
                   + ("" if timing.timed(model) else f", {model} not timed there: the heaviest model's figures"))
    engine = engine_choice(model, (int(shape[0]), int(shape[1])))
    return Proposal(shape=(int(shape[0]), int(shape[1])), scale=float(a), dancer_px=px, fill=float(fill),
                    est_frame_ms=ms, engine=engine, why="; ".join(why), model=str(model), limit=limit,
                    timing=timing)


# ---------------------------------------------------------------------------------------------------- the words
def size_label(hw: Optional[Sequence[int]], imgsz: int = 0) -> str:
    """The running input as the app shows it: « 1920 x 1056 », or « 1536 » for the square."""
    if hw and int(hw[0]) != int(hw[1]):
        return f"{int(hw[0])} x {int(hw[1])}"
    return str(int(hw[0])) if hw else str(int(imgsz))


def runs_now(p: Proposal, running_hw: Optional[Sequence[int]]) -> bool:
    return bool(running_hw) and (int(running_hw[0]), int(running_hw[1])) == p.hw


# the zone line's states (the GUI colours it; « use » and « use_later » show the Use it button)
LINE_NONE, LINE_RUNS, LINE_USE, LINE_USE_LATER, LINE_NO_ENGINE = "none", "runs", "use", "use_later", "no_engine"


def zone_line(p: Optional[Proposal], *, running_hw: Optional[Sequence[int]], in_run: bool) -> Tuple[str, str, bool]:
    """F2a: the one line under the zone -- (text, state, Use it shown).  STANDBY: « press 'Use it' »; RUN: the same
    proposal to read, Use it after the show; no engine: what runs instead, and a build at set-up, never during a
    show (in RUN, not even named)."""
    if p is None:
        return "", LINE_NONE, False
    head_px = (f"dancers about {p.dancer_px:.0f} px" if p.dancer_px is not None
               else "dancers not measured yet (A DANCER, 10 s on 2 Calibrate)")
    if p.dancer_px is not None and p.limit in (LIMIT_MACHINE, LIMIT_FLOOR):
        head_px += " (the most this machine carries)"
    frame = f", a frame about {p.est_frame_ms:.0f} ms" if p.est_frame_ms is not None else ""
    running = size_label(running_hw)
    if runs_now(p, running_hw):
        return f"Network input {p.label} fits your zone: {head_px}{frame} - it runs now", LINE_RUNS, False
    if not p.served:
        if in_run:
            return (f"Network input {p.label} would fit your zone, but this machine has no engine for it: "
                    f"{running} keeps running - nothing to do during the show"), LINE_NO_ENGINE, False
        return (f"Network input {p.label} would fit your zone: {head_px}{frame} - no engine for it on this "
                f"machine, {running} keeps running; build it at set-up ({BUILD_TIME}), never during a show"), \
            LINE_NO_ENGINE, False
    if in_run:
        return (f"Network input {p.label} fits your zone: {head_px}{frame} - 'Use it' after the show, "
                "in STANDBY"), LINE_USE_LATER, True
    return f"Network input {p.label} fits your zone: {head_px}{frame} - press 'Use it' (STANDBY)", LINE_USE, True


def fitted_tip(p: Optional[Proposal], *, running_scale: float, net_px: Optional[float], in_run: bool,
               smaller: bool = False) -> str:
    """F2b: the band's and the readiness row's naming of a better input -- the fitted proposal when it shows her
    ``BETTER_BY`` larger (``smaller``: smaller) than the input that runs; "" when it does not, or when its engine
    is missing during the show (no build is ever named then)."""
    if p is None or not running_scale or running_scale <= 0 or not net_px:
        return ""
    ratio = p.scale / float(running_scale)
    if (not smaller and ratio < 1.0 + BETTER_BY) or (smaller and ratio > 1.0 - BETTER_BY):
        return ""
    px = float(net_px) * ratio
    if p.served:
        return (f"{p.label} fits your zone (~{px:.0f} px): " + ("after the show, " if in_run else "")
                + "'Use it' under the zone (1 Rig, STANDBY)")
    if in_run:
        return ""
    return (f"{p.label} fits your zone (~{px:.0f} px) but has no engine here: build it at set-up ({BUILD_TIME}), "
            "never during a show")


def fitted_shapes(proposals: Mapping[str, Optional[Proposal]]) -> Dict[str, Tuple[int, int]]:
    """F2c: model -> the fitted (height, width), for the operator swipe's planner."""
    return {m: p.hw for m, p in proposals.items() if p is not None}
