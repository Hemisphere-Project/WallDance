"""The network input fitted to the working zone (hub walldance#t-070, F1): « the input that fits this zone on this
machine ».

Thomas, 28/11: « the operator will draw a working ROI, and we should adjust working resolution to best leverage the
available pixel while not overloading the machine ».  Given the zone's size, the dancer's height in it when the
dancer step has measured it, the model and what this machine has been timed at, ``fit_input`` returns ONE input
shape and the numbers a technician can read: the dancers' height at the network, the share of the input the zone
fills, the frame time expected, and which engine would run it (``core.model_manager.engine_for``, the dynamic
engine's unit).  It only proposes: applying is the technician's press (« Use it » under the zone, STANDBY or RUN: #t-083).

The rule (design gates/fit2, measures gates/fit1 on the 08/10 facade takes, model l, zone 965 x 1771):

1. **The shape hugs the zone**: the zone's proportions, each side rounded UP to a multiple of 32 -- no padding to
   speak of.  The zone is the ROI as drawn: the input transform (core/input_transform.py) turns the camera image
   at the source, so the ROI already lives in the turned picture and the app passes ``rotation=0``; a caller with a
   zone in raw sensor pixels passes the project's ``input_rotation`` (90 / 270 swap the sides).
2. **The largest input the zone uses**: ``BEST_SCALE`` (1.08) of the zone, the scale of l @ 1920 x 1056 on the
   facade, the best recall on every take (91.7 % against 90.4 at 1792 x 992 and 1536 square, 89.6 at the 1920
   square) -- whether the dancer is measured or not.  Her height is a FLOOR, never a target (Thomas's measures,
   fit1: 1920 x 1056 stays the best where she is 133 px): when the dancer step measured her so small that 1.08
   leaves her under ``FLOOR_PX`` (117 px, take 7's median there), the scale rises to bring her to it, never over
   ``SCALE_RANGE[1]`` (1.2: more adds no detail); a tall dancer never shrinks the input.  Each side stays within
   the dynamic engine's profile ``SIDE_RANGE`` (640-1920).
3. **The machine caps it**: the frame expected (``TimingTable``, ms against megapixels, a straight line through
   the points measured on this machine, times ``dynamic_cost`` when only the dynamic engine runs the input: +6 % on
   the laptop's stack, +12 % on the bench's) stays under ``FRAME_TARGET_MS`` (55 ms) -- the scale is lowered until
   it does, never under 0.7 for that -- and never over the 15 fps floor ``FRAME_FLOOR_MS`` (66.7 ms): only that
   floor lowers it under 0.7.  The proposal then says the dancer's height it leaves.

On the facade's zone, measured or not (108, 116, 133 px): 1920 x 1056 (height x width, the app's way), scale 1.084,
the zone fills 99 %, l about 32 ms a frame on the show laptop (its 26/11 figure, seeded) on its static engine.  Pure:
no I/O but ``engine_for``'s look at the models folder (``load_timing`` reads a table file; the app calls it once).
"""
from __future__ import annotations

import json
import math
import os
from dataclasses import dataclass
from typing import Any, Dict, Mapping, Optional, Sequence, Tuple

from core.dancer_step import BAND_NOTE_PX, BAND_WARN_PX
from core.input_shape import STRIDE

FLOOR_PX = 117.0                   # the dancer's height at the network a measure keeps her at or over (fit1, take 7)
TARGET_PX = FLOOR_PX               # (fit-f's name: it was aimed at; #t-070 fitfix: a floor, never a target)
BAND_PX = (BAND_WARN_PX, BAND_NOTE_PX)   # acceptable (110-200 px): the live band's limits
BEST_SCALE = 1.08                  # the zone's scale of the facade's best input (1920 x 1056: 1.084), measured or not
UNMEASURED_SCALE = BEST_SCALE      # (fit-f's name)
SCALE_RANGE = (0.7, 1.2)           # the machine cap never goes under 0.7 for its target; a measure never over 1.2
DYNAMIC_COST = 1.06                # a dynamic engine's time against a static one's (fit1: +6 % on the laptop's stack)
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
    """What this machine has been timed at: ``points`` = (model, megapixels of the input, ms), on static engines.
    ``what`` says which ms (a frame at the 95th percentile beside TouchDesigner on the laptop; the YOLO call alone on
    the bench).  ``seeded``: figures carried from earlier measures, not measured by this table's own run.
    ``dynamic_cost``: what an input only the dynamic engine runs costs more (fit1: +6 % engine time on the laptop's
    stack, +12 % on the bench's, where the static engines run a CUDA graph) -- applied to the whole figure, the safe
    side."""
    machine: str
    points: Tuple[Tuple[str, float, float], ...]
    what: str = "frame p95"
    seeded: bool = False
    dynamic_cost: float = DYNAMIC_COST    # the points are static engines': an input only the dynamic engine runs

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
    what="frame p95", seeded=True, dynamic_cost=1.06)
# The bench (mgr-ran, RTX 3090, gates/fit1 29/11): the app's YOLO call alone, mean of the takes' p95.
MGR_RAN_BENCH = TimingTable(
    machine="the bench's 29/11 figures (the YOLO call alone)",
    points=(("yolo11l-pose", 1280 * 1280 / 1e6, 14.39), ("yolo11l-pose", 1760 * 960 / 1e6, 13.44),
            ("yolo11l-pose", 1792 * 992 / 1e6, 13.52), ("yolo11l-pose", _MPX_1920R, 14.69),
            ("yolo11l-pose", 1536 * 1536 / 1e6, 15.36), ("yolo11l-pose", 1920 * 1920 / 1e6, 22.43),
            ("yolo11x-pose", 1792 * 992 / 1e6, 20.11), ("yolo11x-pose", _MPX_1920R, 23.31)),
    what="YOLO call p95", dynamic_cost=1.12)
TIMING_FILE = "frame_timing.json"     # in the models folder: this machine's own table (written by a timing run)
BENCH_HOSTS = ("mgr-ran",)


def load_timing(path: str) -> Optional[TimingTable]:
    """A table from JSON (``{"machine": ..., "what": ..., "seeded": false, "dynamic_cost": 1.06, "points": [[model,
    mpx, ms], ...]}``, the points on static engines), or None when the file is absent or not such a table."""
    try:
        with open(path, "r", encoding="utf-8") as fh:
            raw = json.load(fh)
        pts = tuple((str(m), float(x), float(y)) for m, x, y in raw["points"])
        if not pts or any(x <= 0 or y <= 0 for _m, x, y in pts):
            return None
        cost = float(raw.get("dynamic_cost") or DYNAMIC_COST)
        return TimingTable(machine=str(raw.get("machine") or os.path.basename(path)), points=pts,
                           what=str(raw.get("what") or "frame p95"), seeded=bool(raw.get("seeded", False)),
                           dynamic_cost=max(1.0, cost))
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
def _engine_for(model: str, shape, models_dir: Optional[str] = None):
    """The dynamic engine's unit decides which engine runs a shape (``core.model_manager.engine_for``; shape =
    (width, height), or an int for a square), in ``models_dir`` -- the model manager's folder, where the load path
    looks (None: ``core.config.MODELS_DIR``).  Imported here, late: this module stays importable without
    ultralytics, and the tests replace this function."""
    from core.model_manager import engine_for
    return engine_for(model, shape, models_dir=models_dir)


def engine_choice(model: str, shape, models_dir: Optional[str] = None):
    """``engine_for``'s answer, or an answer with no path when it cannot be asked (a build without it, an error):
    the proposal then says no engine serves it, never fails."""
    try:
        return _engine_for(model, shape, models_dir) if models_dir else _engine_for(model, shape)
    except Exception as exc:  # noqa: BLE001 - a proposal never breaks the app
        return _NoEngine(None, None, f"no engine choice ({type(exc).__name__}: {exc})")


@dataclass(frozen=True)
class _NoEngine:
    path: Optional[str]
    kind: Optional[str]
    reason: str


def served(engine) -> bool:
    return engine is not None and bool(getattr(engine, "path", None))


def engine_failed(engine) -> bool:
    """The dynamic engine that would run it failed to load in this process (``engine_for``'s kind "failed")."""
    return engine is not None and not served(engine) and getattr(engine, "kind", None) == "failed"


def runs_static(engine) -> bool:
    return served(engine) and getattr(engine, "kind", None) == "static"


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
              timing: Optional[TimingTable], models_dir: Optional[str] = None) -> Proposal:
    """The input that fits this zone on this machine (the module's rule).  ``zone_w`` x ``zone_h``: the zone in the
    picture the network is fed (the ROI); ``rotation``: the quarter turn between that zone and the network (0 in
    the app); ``dancer_h_zone``: her height in zone pixels (the dancer step's ``height_px``), None when not measured;
    ``timing``: this machine's table (None: no machine cap, said so); ``models_dir``: where the engines are looked
    for (the model manager's folder; None: the app's models folder).  Raises ValueError on an empty zone."""
    zw, zh = float(zone_w), float(zone_h)
    if zw <= 0 or zh <= 0:
        raise ValueError(f"zone {zone_w} x {zone_h}: no zone")
    rot = int(rotation or 0) % 360
    if rot in (90, 270):
        zw, zh = zh, zw
    d = float(dancer_h_zone) if dancer_h_zone and float(dancer_h_zone) > 0 else None
    why = [f"zone {zw:.0f} x {zh:.0f}" + (f" (turned {rot} deg)" if rot else "")]
    limit = ""
    s = BEST_SCALE
    if d is None:
        why.append(f"dancer not measured yet: scale {BEST_SCALE:.2f} of the zone (the facade's best)")
    elif FLOOR_PX / d > s:                              # 1.08 leaves her under the floor: raised to it, up to 1.2
        need = FLOOR_PX / d
        s = min(SCALE_RANGE[1], need)
        why.append(f"dancer {d:.0f} px in the zone: raised to keep her at ~{FLOOR_PX:.0f} px or more")
        if need > s + 1e-9:
            limit = LIMIT_SCALE
            why.append(f"held at scale {s:.2f} (more adds no detail)")
    else:
        why.append(f"dancer {d:.0f} px in the zone: scale {BEST_SCALE:.2f} of the zone (the facade's best) keeps her "
                   f"over ~{FLOOR_PX:.0f} px")
    s_prof = SIDE_RANGE[1] / max(zw, zh)
    if s > s_prof:
        s, limit = s_prof, LIMIT_PROFILE
        why.append(f"the largest input the engine takes ({SIDE_RANGE[1]} a side)")

    engines: Dict[Tuple[int, int], Any] = {}

    def engine_of(shape: Tuple[int, int]):
        if shape not in engines:
            engines[shape] = engine_choice(model, (int(shape[0]), int(shape[1])), models_dir)
        return engines[shape]

    def est(shape: Tuple[int, int]) -> Optional[float]:
        """The table's ms, times its dynamic cost unless a static engine runs this input (#t-070 fitfix)."""
        if timing is None:
            return None
        ms_ = timing.ms(model, shape[0] * shape[1] / 1e6)
        if ms_ is not None and not runs_static(engine_of(shape)):
            ms_ *= float(getattr(timing, "dynamic_cost", 1.0) or 1.0)
        return ms_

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
    engine = engine_of(shape)
    if timing is None:
        why.append("frame time unknown: no timing table")
    elif ms is not None:
        cost = float(getattr(timing, "dynamic_cost", 1.0) or 1.0)
        dyn = "" if runs_static(engine) or cost <= 1.0 else f", +{100 * (cost - 1):.0f} % for the dynamic engine"
        why.append(f"a frame ~{ms:.0f} ms ({timing.what}{dyn}) from {timing.machine}"
                   + ("" if timing.timed(model) else f", {model} not timed there: the heaviest model's figures"))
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


# the zone line's states (the GUI colours it and draws « Use it » from it: #t-083, a clear button in STANDBY and in
# RUN; with no engine for the proposal it shows, disabled, and says so -- never a build)
LINE_NONE, LINE_RUNS, LINE_USE, LINE_USE_RUN, LINE_NO_ENGINE = "none", "runs", "use", "use_run", "no_engine"
# #t-083: what « Use it » costs in RUN -- the model-switch reload (ModelController.request_setting: camera closed, the
# engine loaded, never built, then the camera reopened): no tracking and no OSC meanwhile.  Another input size is never
# the seamless switch (runtime/seamless_switch.SIZE_CHANGE_SEAMLESS, gate a).
USE_IT_COST = "a few s without tracking"


def zone_line(p: Optional[Proposal], *, running_hw: Optional[Sequence[int]], in_run: bool) -> Tuple[str, str, bool]:
    """F2a: the one line under the zone -- (text, state, Use it pressable).  STANDBY: « press 'Use it' »; RUN
    (#t-083): the same proposal, « Use it » pressable too, its line saying the cost (the reload: a few seconds without
    tracking, the operator's choice).  No engine for it, or its engine could not load: what the app keeps, and the
    button shown disabled -- never a build (#t-070 fitfix: no button builds the dynamic engine, and a technician
    alone is never led to one on a show night)."""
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
        if engine_failed(p.engine):
            return (f"The fitted input {p.label} could not load on this laptop: the app keeps {running}"), \
                LINE_NO_ENGINE, False
        head = "" if in_run else f": {head_px}{frame}"
        return (f"Network input {p.label} would fit your zone{head} - no engine for {p.label} on this laptop - "
                f"the app keeps {running}"), LINE_NO_ENGINE, False
    if in_run:
        return (f"Network input {p.label} fits your zone: {head_px}{frame} - 'Use it' switches now: "
                f"{USE_IT_COST}"), LINE_USE_RUN, True
    return f"Network input {p.label} fits your zone: {head_px}{frame} - press 'Use it'", LINE_USE, True


def fitted_tip(p: Optional[Proposal], *, running_scale: float, net_px: Optional[float], in_run: bool,
               smaller: bool = False) -> str:
    """F2b: the band's and the readiness row's naming of a better input -- the fitted proposal when it shows her
    ``BETTER_BY`` larger (``smaller``: smaller) than the input that runs; "" when it does not, or when no engine
    runs it here (#t-070 fitfix: nothing to press, never a build named; the band then names the ROI).  #t-083: in
    RUN too « Use it » is pressed under the zone, its cost said."""
    if p is None or not running_scale or running_scale <= 0 or not net_px:
        return ""
    ratio = p.scale / float(running_scale)
    if (not smaller and ratio < 1.0 + BETTER_BY) or (smaller and ratio > 1.0 - BETTER_BY):
        return ""
    px = float(net_px) * ratio
    if p.served:
        return (f"{p.label} fits your zone (~{px:.0f} px): 'Use it' under the zone (1 Rig)"
                + (f" - {USE_IT_COST}" if in_run else ""))
    return ""          # no engine for it (or it could not load): nothing to press, the line under the zone says so


def fitted_offer(p: Optional[Proposal], *, running_hw: Optional[Sequence[int]], in_run: bool) -> str:
    """#t-093: the readiness « net input » row's naming of a size: the one « Use it » offers under the zone, or ""
    when that button has nothing to press (no zone, it runs already, no engine for it here)."""
    if not zone_line(p, running_hw=running_hw, in_run=in_run)[2]:
        return ""
    return f"{p.label} fits your zone: 'Use it' under the zone (1 Rig)" + (f" - {USE_IT_COST}" if in_run else "")


def fitted_shapes(proposals: Mapping[str, Optional[Proposal]]) -> Dict[str, Tuple[int, int]]:
    """F2c: model -> the fitted (height, width), for the operator swipe's planner."""
    return {m: p.hw for m, p in proposals.items() if p is not None}
