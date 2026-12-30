"""Project-config schema v2: lighting profiles + validation (UX_PLAN U2).

A v2 config separates *lighting-coupled* values (different between a daytime
rehearsal and a night+IR show) from *shared* values (geometry, model, OSC):

    {
      "config_version": 2,
      "active_profile": "show",
      "profiles": {
        "show":      { ...PROFILE_KEYS... },
        "rehearsal": { ...PROFILE_KEYS... }
      },
      ...shared keys...
    }

The rest of the app keeps consuming **flat** dicts: load = ``flatten()`` (the
active profile merged over shared keys), save = ``structure()`` (current flat
values split back, carrying the inactive profile bundle along). v1 flat
configs are migrated by wrapping their profile keys as ``show`` and seeding
``rehearsal`` with a copy, so a freshly migrated project behaves exactly as
before until the second profile is calibrated.
"""
from __future__ import annotations

from typing import Dict, List, Tuple

SCHEMA_VERSION = 2
PROFILE_NAMES = ("show", "rehearsal")
DEFAULT_PROFILE = "show"

# Lighting-coupled keys (stored per profile). Everything else is shared.
PROFILE_KEYS = frozenset({
    "ids_gain_db",
    "ids_exposure_us",
    "gamma",
    "clahe_clip",
    "mog2_var_threshold",
    "mog2_scale",
    "exclusion_grid",
    "exclusion_cells",
    "exclusion_manual_add",
    "exclusion_manual_remove",
    "confidence",
    "sensitivity",
    "sensitivity_conf_seed",
    "sensitivity_var_anchor",
})

_STRUCTURE_KEYS = ("config_version", "active_profile", "profiles")

# key -> (min, max) numeric clamps, applied on load.
_RANGES = {
    "confidence": (0.05, 0.95),
    "gamma": (0.2, 4.0),
    "clahe_clip": (0.5, 10.0),
    "mog2_var_threshold": (4.0, 256.0),
    "mog2_scale": (0.25, 1.0),
    "ids_gain_db": (0.0, 48.0),
    "ids_exposure_us": (50.0, 1_000_000.0),
    "ids_ratio": (0.5, 2.0),                 # the apply path float()s it: junk is dropped here
    "ids_throughput_limit_mbps": (0.0, 1000.0),   # shared key, 0 = the camera's own; absent = 124 (config.py)
    "person_height_px": (10, 1500),
    "reach_floor_px": (0, 1500),             # t-077: the tracker's reach floor (0 = off; absent = 150, config.py)
    "person_height_min_ratio": (0.05, 1.0),
    "person_height_max_ratio": (1.0, 10.0),
    "tracker_max_age": (1, 300),
    "tracker_ghost_skeleton_age": (1, 120),
    "max_persons": (1, 32),
    "motion_sensitivity": (0.0, 1.0),
    "brightness_threshold": (0, 255),
    "osc_port": (1, 65535),
    "blur_budget_ms": (5.0, 60.0),
    "sensitivity": (0.0, 100.0),
    "sensitivity_conf_seed": (0.05, 0.95),
    "sensitivity_var_anchor": (4.0, 256.0),
    # Dancer ids (identity slots, CONT-6; shared keys)
    "max_dancers": (1, 16),
    "stability": (0.0, 3.0),
    "coast_s": (0.0, 10.0),
    "static_release_s": (0.0, 60.0),
}

# Boolean keys: real bools pass, 0/1 and "true"/"off"-style strings are coerced,
# anything else is dropped (the in-app default applies).
_BOOL_KEYS = ("identity_slots_enabled", "use_ir_belt", "osc_send_state", "camera_stall_hold",
              "swipe_collect")

_IMGSZ_PRESETS = (640, 800, 960, 1280, 1536, 1920)

# Input transform (REQ-5, shared key: the camera mount is the same for both
# lighting profiles). Clockwise quarter turns; mirror = left-right flip.
INPUT_ROTATIONS = (0, 90, 180, 270)

# S1b: the support line's project key (services/support_line.py), a shared key: off unless the file says true.
_BOOL_KEYS += ("support_line",)
# #t-076: the marker source (core/marker_detector.py), a project key: off unless the file says true.
_BOOL_KEYS += ("marker_source",)
# #t-092: the rope source (core/rope_source.py + core/rope_fusion.py), a project key: off unless the file says true.
_BOOL_KEYS += ("rope_source",)

# Rig sheet (MRK-0): the shooting setup the camera cannot report -- entered once
# per project in phase 1 Rig, copied into every recording's .meta. A shared key
# (same rig for both lighting profiles). field -> (kind, lo, hi); str = max len.
RIG_FIELDS = {
    "lens": ("str", 0, 80),                  # e.g. "Tamron M118FM06 (6 mm)"; absent = unknown
    "focal_mm": ("num", 1.0, 200.0),         # absent = unknown (never assume 8 mm)
    "f_number": ("num", 0.7, 32.0),          # iris ring position (manual lens)
    "focus_m": ("num", 0.1, 200.0),          # focus ring distance; 0/None = unknown
    "filter": ("str", 0, 80),                # e.g. "MidOpt BP850"
    "illuminator": ("str", 0, 120),          # model / count / power
    "illuminator_offset_cm": ("num", 0.0, 1000.0),   # from the lens axis (retro return!)
    "camera_distance_m": ("num", 0.1, 200.0),        # camera -> stage / wall
    "camera_height_m": ("num", -50.0, 200.0),
    "markers": ("str", 0, 120),              # e.g. "4 cuffs + harness, 3M 8910 5 cm"
    "notes": ("str", 0, 500),
}


def sanitize_rig_value(field: str, value):
    """(clean value, warning-or-None) for one rig field; raises KeyError on an
    unknown field. Empty / None clears the field (returns None)."""
    kind, lo, hi = RIG_FIELDS[field]
    if value is None or (isinstance(value, str) and not value.strip()):
        return None, None
    if kind == "str":
        text = str(value).strip()
        if len(text) > hi:
            return text[:hi], f"rig.{field}: truncated to {hi} chars"
        return text, None
    try:
        num = float(value)
    except (TypeError, ValueError):
        return None, f"rig.{field}: invalid value {value!r} dropped"
    if num == 0.0 and lo > 0:
        return None, None                    # 0 = "unknown" in the GUI
    clamped = min(max(num, lo), hi)
    return clamped, (None if clamped == num
                     else f"rig.{field}: {num} clamped to {clamped} (range {lo}-{hi})")


def sanitize_rig(raw) -> Tuple[Dict, List[str]]:
    """Keep known rig fields only, typed and bounded; unknown fields dropped."""
    out: Dict = {}
    warnings: List[str] = []
    if not isinstance(raw, dict):
        return out, ([f"rig: expected an object, got {type(raw).__name__}"] if raw else [])
    for key, value in raw.items():
        if key not in RIG_FIELDS:
            warnings.append(f"rig.{key}: unknown field dropped")
            continue
        clean, warn = sanitize_rig_value(key, value)
        if warn:
            warnings.append(warn)
        if clean is not None:
            out[key] = clean
    return out, warnings


# The rig sheet the code used to pre-fill for every new project (config.RIG_DEFAULTS
# before 2026-10-08).  A saved sheet EXACTLY equal to it was never edited: its
# lens/focal are the code's guess (the laptop runs the 6 mm M118FM06), not data.
LEGACY_RIG_PREFILL = {"lens": "Tamron M118FM08 (8 mm)", "focal_mm": 8.0,
                      "filter": "MidOpt BP850"}


def drop_legacy_rig_prefill(rig: Dict) -> Tuple[Dict, List[str]]:
    """An untouched old pre-fill loses lens + focal_mm (-> unknown); the filter
    stays.  Any operator entry in the sheet leaves it alone.  Idempotent."""
    if rig != LEGACY_RIG_PREFILL:
        return rig, []
    out = {k: v for k, v in rig.items() if k not in ("lens", "focal_mm")}
    return out, [f"rig.lens/focal_mm: {rig['lens']!r} was the old code pre-fill, never "
                 "entered -> unknown (enter the mounted lens in phase 1 Rig)"]


# A new project ("Start blank") inherits the camera RIG of the most recently used
# project: what stays mounted between scenes.  Everything else -- the SCENE: ROI,
# exclusion mask, gamma/CLAHE/MOG2 calibration, sensitivity, calibration_state, the
# empty-wall plate (a file of the project) -- starts from the code defaults.
RIG_INHERIT_KEYS = (
    "camera_source",            # which camera
    "ids_ratio",                # sensor crop (W/H): landscape 1.37 vs portrait 1.0
    "ids_exposure_us",          # IDS exposure / gain (active lighting profile)
    "ids_gain_db",
    "input_mirror",             # how the camera is mounted (REQ-5)
    "input_rotation",
)
# The on-camera part of the rig sheet.  Where the camera stands (distance, height,
# focus set for that distance), what the dancers wear (markers) and the notes are
# per scene: not inherited.
RIG_SHEET_INHERIT_FIELDS = ("lens", "focal_mm", "f_number", "filter", "illuminator",
                            "illuminator_offset_cm")
# A2 (the owner, 27/11): the VENUE's set-up -- where this machine stands, not what a project is --
# carried as the rig is, from the last used project (a new project made at the venue, at launch too).
VENUE_INHERIT_KEYS = (
    "osc_ip",                     # where the visuals listen: a new project at the venue keeps sending to that machine
    "osc_port",                   # ... on that port (the visuals' machine is the venue's, not the project's)
    "ids_throughput_limit_mbps",  # the camera link's limit (venue cable/desk: 124 for the rehearsal, the default stalled 7x/min)
)
# A2 (#t-023 follow-up, two reviews 27/11): the keys a new project ("New project" / "Start
# blank") CARRIES ON PURPOSE -- the rig and the venue above, from the last used project (the GUI:
# « default settings, last camera setup »).  EVERY other project key starts from its code default (the
# app's startup state, ConfigManager.capture_code_defaults), never from the previous project's
# session: a key added to the project later starts at its default with no change here.
NEW_PROJECT_CARRIED_KEYS = (*RIG_INHERIT_KEYS, "rig", *VENUE_INHERIT_KEYS)


def inherited_rig(flat: Dict) -> Dict:
    """The camera-rig subset of a (validated, flat) project config for a new
    project: ``RIG_INHERIT_KEYS`` and ``VENUE_INHERIT_KEYS`` present in it + the
    on-camera rig-sheet fields (as ``"rig"``, only when the project has a rig sheet)."""
    out = {k: flat[k] for k in (*RIG_INHERIT_KEYS, *VENUE_INHERIT_KEYS) if flat.get(k) is not None}
    rig = flat.get("rig")
    if isinstance(rig, dict):
        out["rig"] = {k: rig[k] for k in RIG_SHEET_INHERIT_FIELDS if k in rig}
    return out


def split_profile(flat: Dict) -> Tuple[Dict, Dict]:
    """Split a flat config into (shared, profile-bundle)."""
    shared = {k: v for k, v in flat.items()
              if k not in PROFILE_KEYS and k not in _STRUCTURE_KEYS}
    profile = {k: flat[k] for k in PROFILE_KEYS if k in flat}
    return shared, profile


def migrate(config: Dict) -> Dict:
    """Return a v2 structured config; v1 flat configs are wrapped, v2 normalized."""
    cfg = dict(config)
    if cfg.get("config_version", 1) >= SCHEMA_VERSION and isinstance(cfg.get("profiles"), dict):
        profiles = {name: dict(bundle) for name, bundle in cfg["profiles"].items()
                    if isinstance(bundle, dict)}
        seed = profiles.get(DEFAULT_PROFILE) or next(iter(profiles.values()), {})
        for name in PROFILE_NAMES:
            profiles.setdefault(name, dict(seed))
        cfg["profiles"] = profiles
        if cfg.get("active_profile") not in PROFILE_NAMES:
            cfg["active_profile"] = DEFAULT_PROFILE
        cfg["config_version"] = SCHEMA_VERSION
        return cfg

    shared, profile = split_profile(cfg)
    out = dict(shared)
    out["config_version"] = SCHEMA_VERSION
    out["active_profile"] = DEFAULT_PROFILE
    # Seed both profiles identically: a migrated project behaves exactly as
    # before until the second condition is calibrated.
    out["profiles"] = {name: dict(profile) for name in PROFILE_NAMES}
    return out


def flatten(config: Dict) -> Dict:
    """Flat view of a config (active profile merged over shared keys).

    Accepts v1 or v2 input. Does NOT validate — pair with ``validate_flat``
    so the caller can surface the warnings.
    """
    cfg = migrate(config)
    active = cfg.get("active_profile", DEFAULT_PROFILE)
    flat = {k: v for k, v in cfg.items() if k not in _STRUCTURE_KEYS}
    flat.update(cfg["profiles"].get(active, {}))
    return flat


def structure(flat: Dict, profiles: Dict[str, Dict], active: str) -> Dict:
    """Build a v2 payload: current flat values become the active profile,
    the other bundles are carried along unchanged."""
    if active not in PROFILE_NAMES:
        active = DEFAULT_PROFILE
    shared, current = split_profile(flat)
    out = dict(shared)
    out["config_version"] = SCHEMA_VERSION
    out["active_profile"] = active
    bundles = {name: dict(bundle) for name, bundle in (profiles or {}).items()
               if isinstance(bundle, dict)}
    for name in PROFILE_NAMES:
        bundles.setdefault(name, dict(current))
    bundles[active] = current
    out["profiles"] = bundles
    return out


# The dial keys follow `confidence`: a file that stores a confidence but no seed
# anchors the dial on its own confidence (app._apply_config_without_model).
_DIAL_KEYS = ("sensitivity_conf_seed", "sensitivity")
# The model and its input size are one setting (one engine, one frame time): a file that
# keeps only one of them (a size validate_flat dropped) takes both from the defaults, never
# its model at the default's size (28/11: the default is no longer x's 1280).
_PAIR_KEYS = ("model", "yolo_imgsz")


def fill_detection_defaults(flat: Dict) -> Tuple[Dict, List[str]]:
    """D33: the code defaults (``config.DETECTION_DEFAULTS``, the validated D27
    detection settings) for the detection keys a FULL flat config lacks.

    Returns (config, filled keys).  A key the file stores is never touched, so a
    saved project keeps its values; only an older file (or a value
    ``validate_flat`` dropped) gets the default instead of whatever the previous
    project left in memory.  The one exception: ``model`` and ``yolo_imgsz`` are
    filled together or not at all (``_PAIR_KEYS``).  Never apply it to a
    lighting-profile bundle (a partial apply must leave absent keys alone).
    """
    from core.config import DETECTION_DEFAULTS

    out = dict(flat)
    filled: List[str] = []
    if sum(key in out for key in _PAIR_KEYS) == 1:     # half a pair: both from the defaults
        for key in _PAIR_KEYS:
            out.pop(key, None)
    for key, value in DETECTION_DEFAULTS.items():
        if key in _DIAL_KEYS or key in out:
            continue
        out[key] = value
        filled.append(key)
    if "confidence" in filled:
        for key in _DIAL_KEYS:
            if key not in out:
                out[key] = DETECTION_DEFAULTS[key]
                filled.append(key)
    return out, filled


# A5 (#t-026 ③): the recipe keys a project is compared on, against config.DETECTION_DEFAULTS (the validated
# settings).  The dial pair is left out: the sensitivity dial moves `confidence` by design, so the stored
# confidence is the dial's output; the recipe's confidence is the dial's anchor, `sensitivity_conf_seed`.
RECIPE_KEYS = ("model", "yolo_imgsz", "use_tensorrt", "confidence", "tracking_mode",
               "tracker_intermittent_confirm")


def recipe_deviations(flat: Dict) -> List[Tuple[str, object, object]]:
    """A5 (#t-026 ③, audit 2026-11 config-surface F1): where a flat project config departs from the validated
    recipe (``config.DETECTION_DEFAULTS``), as ``(key, project value, validated value)`` in ``RECIPE_KEYS``
    order.  Read-only: nothing is changed, a key the config lacks is not a deviation (the load fills it with
    the default, D33), and ``confidence`` is read from the dial's anchor (``sensitivity_conf_seed``) when the
    config has one -- the dial moving confidence is the operator's knob, not the project's recipe.  Exact
    values: no envelope is agreed yet (audit F1 « Risk »)."""
    from core.config import DETECTION_DEFAULTS

    out: List[Tuple[str, object, object]] = []
    for key in RECIPE_KEYS:
        src = "sensitivity_conf_seed" if key == "confidence" and "sensitivity_conf_seed" in flat else key
        if src not in flat or flat[src] is None:
            continue
        have, want = flat[src], DETECTION_DEFAULTS[key]
        if key == "model":
            same = str(have).replace(".pt", "").replace(".engine", "") == str(want)
        elif isinstance(want, bool):
            same = _coerce_bool(have) is want
        elif isinstance(want, (int, float)):
            try:
                same = abs(float(have) - float(want)) < 1e-9
            except (TypeError, ValueError):
                same = False
        else:
            same = str(have) == str(want)
        if not same:
            out.append((key, have, want))
    return out


def recipe_line(deviations: List[Tuple[str, object, object]]) -> str:
    """One plain line for the log and the readiness row: « the validated recipe » or what is off and the
    validated value in brackets (« yolo_imgsz 800 (validated 1536), confidence 0.25 (validated 0.15) »)."""
    if not deviations:
        return "the validated recipe"
    return ", ".join(f"{k} {v} (validated {w})" for k, v, w in deviations)


def validate_flat(flat: Dict) -> Tuple[Dict, List[str]]:
    """Clamp out-of-range numerics; return (clamped, warnings).

    Non-numeric junk in a numeric key is dropped (falls back to the in-app
    default) rather than crashing the load.
    """
    out = dict(flat)
    warnings: List[str] = []
    for key, (lo, hi) in _RANGES.items():
        if key not in out or out[key] is None:
            continue
        try:
            val = float(out[key])
        except (TypeError, ValueError):
            warnings.append(f"{key}: invalid value {out[key]!r} dropped")
            out.pop(key)
            continue
        clamped = min(max(val, lo), hi)
        if clamped != val:
            warnings.append(f"{key}: {val} clamped to {clamped} (range {lo}-{hi})")
        if isinstance(flat[key], bool) or not isinstance(flat[key], (int, float)):
            out[key] = clamped
        elif isinstance(flat[key], int) and float(clamped).is_integer():
            out[key] = int(clamped)
        else:
            out[key] = clamped

    if "yolo_imgsz" in out and out["yolo_imgsz"] is not None:
        try:
            sz = int(out["yolo_imgsz"])
            nearest = min(_IMGSZ_PRESETS, key=lambda p: abs(p - sz))
            if nearest != sz:
                warnings.append(f"yolo_imgsz: {sz} snapped to preset {nearest}")
            out["yolo_imgsz"] = nearest
        except (TypeError, ValueError):
            warnings.append(f"yolo_imgsz: invalid value {out['yolo_imgsz']!r} dropped")
            out.pop("yolo_imgsz")

    if "yolo_shape" in out:
        # P1: "<height>x<width>" in multiples of 32, or empty for the square
        from core.input_shape import parse_shape, shape_str
        try:
            out["yolo_shape"] = shape_str(parse_shape(out["yolo_shape"]))
        except ValueError as exc:
            warnings.append(f"{exc}: dropped (the square yolo_imgsz runs)")
            out.pop("yolo_shape")

    if "rig" in out:
        out["rig"], rig_warnings = sanitize_rig(out["rig"])
        warnings.extend(rig_warnings)
        out["rig"], rig_warnings = drop_legacy_rig_prefill(out["rig"])
        warnings.extend(rig_warnings)

    if "swipe_auto" in out:
        # P6: off | suggest | auto, off kept as a choice; anything else names no mode: UNREADABLE in its place,
        # which a project's load reads as off and says so -- never dropped, or the load would take the default
        # (core.swipe_auto.default_mode) and an unreadable setting would turn a background job on
        from core.swipe_auto import MODES, UNREADABLE
        v = str(out["swipe_auto"] if out["swipe_auto"] is not None else "").strip().lower()
        if v in MODES:
            out["swipe_auto"] = v
        else:
            warnings.append(f"swipe_auto: invalid value {out['swipe_auto']!r} read as off")
            out["swipe_auto"] = UNREADABLE

    _validate_input_transform(out, warnings)
    for key in _BOOL_KEYS:
        _validate_bool(out, key, warnings)

    _validate_cross_field(out, warnings)
    return out, warnings


def _coerce_bool(raw):
    """bool for a bool-ish value, else None."""
    if isinstance(raw, bool):
        return raw
    if isinstance(raw, (int, float)) and raw in (0, 1):
        return bool(raw)
    if isinstance(raw, str) and raw.strip().lower() in (
            "true", "false", "1", "0", "yes", "no", "on", "off"):
        return raw.strip().lower() in ("true", "1", "yes", "on")
    return None


def _validate_bool(out: Dict, key: str, warnings: List[str]) -> None:
    if out.get(key) is None:
        return
    val = _coerce_bool(out[key])
    if val is None:
        warnings.append(f"{key}: invalid value {out[key]!r} dropped")
        out.pop(key)
    else:
        out[key] = val


def _validate_input_transform(out: Dict, warnings: List[str]) -> None:
    """input_rotation: enum {0, 90, 180, 270} (any multiple of 90 is folded
    back, e.g. -90 -> 270); input_mirror: bool. Junk is dropped (= off)."""
    if out.get("input_rotation") is not None:
        raw = out["input_rotation"]
        try:
            deg = float(raw)
            ok = not isinstance(raw, bool) and deg.is_integer() and int(deg) % 90 == 0
        except (TypeError, ValueError):
            ok = False
        if not ok:
            warnings.append(f"input_rotation: invalid value {raw!r} dropped "
                            f"(one of {INPUT_ROTATIONS})")
            out.pop("input_rotation")
        else:
            rot = int(deg) % 360
            if rot != raw:
                warnings.append(f"input_rotation: {raw!r} normalized to {rot}")
            out["input_rotation"] = rot
    if out.get("input_mirror") is not None:
        raw = out["input_mirror"]
        if isinstance(raw, bool):
            pass
        elif isinstance(raw, (int, float)) and raw in (0, 1):
            out["input_mirror"] = bool(raw)
        elif isinstance(raw, str) and raw.strip().lower() in (
                "true", "false", "1", "0", "yes", "no", "on", "off"):
            out["input_mirror"] = raw.strip().lower() in ("true", "1", "yes", "on")
        else:
            warnings.append(f"input_mirror: invalid value {raw!r} dropped")
            out.pop("input_mirror")


def _validate_cross_field(out: Dict, warnings: List[str]) -> None:
    """Structural checks the apply path depends on (it must never crash).

    Mutates `out` in place; appends to `warnings`.
    """
    # Height ratios: _RANGES already pins min <= 1.0 <= max, but keep the
    # ordering invariant explicit in case the ranges ever loosen.
    lo, hi = out.get("person_height_min_ratio"), out.get("person_height_max_ratio")
    if isinstance(lo, (int, float)) and isinstance(hi, (int, float)) and lo > hi:
        out["person_height_min_ratio"], out["person_height_max_ratio"] = hi, lo
        warnings.append(
            f"person_height_min_ratio {lo} > person_height_max_ratio {hi}: swapped")

    # ROI: the apply path int()-coerces these raw; drop anything that would
    # crash it or describe an impossible rectangle (apply falls back to the
    # in-app current/default ROI for missing keys).
    for key in ("roi_x", "roi_y", "roi_w", "roi_h", "roi_source_w", "roi_source_h"):
        if key not in out or out[key] is None:
            continue
        try:
            val = int(float(out[key]))
        except (TypeError, ValueError):
            warnings.append(f"{key}: invalid value {out[key]!r} dropped")
            out.pop(key)
            continue
        minimum = 0 if key in ("roi_x", "roi_y") else 1
        if val < minimum:
            warnings.append(f"{key}: {out[key]!r} dropped (must be >= {minimum})")
            out.pop(key)
        else:
            out[key] = val

    # Exclusion mask: set_cells() indexes grid[0]/grid[1] and each cell's
    # [0]/[1]; a malformed shape crashes the project load. Drop the bundle
    # whole (incl. the manual overlays) rather than half-repairing it.
    def _cell_list_ok(cells):
        if cells is None:
            return True
        if not isinstance(cells, (list, tuple)):
            return False
        for c in cells:
            if not isinstance(c, (list, tuple)) or len(c) != 2:
                return False
            try:
                int(c[0]), int(c[1])
            except (TypeError, ValueError):
                return False
        return True

    def _mask_ok():
        grid = out.get("exclusion_grid")
        if grid is not None:
            if not isinstance(grid, (list, tuple)) or len(grid) != 2:
                return False
            try:
                if int(grid[0]) < 1 or int(grid[1]) < 1:
                    return False
            except (TypeError, ValueError):
                return False
        return all(_cell_list_ok(out.get(k)) for k in (
            "exclusion_cells", "exclusion_manual_add", "exclusion_manual_remove"))

    if not _mask_ok():
        warnings.append("exclusion_grid/exclusion_cells: malformed mask dropped")
        out.pop("exclusion_grid", None)
        out.pop("exclusion_cells", None)
        out.pop("exclusion_manual_add", None)
        out.pop("exclusion_manual_remove", None)
