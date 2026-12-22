"""A5 (#t-026): config parity and the recipe check, with no GPU and no app.

② The project keys are described by three hand-written lists that drifted apart (audit 2026-11,
   dim-config-surface F2/F4): what Save writes (``WallDanceApp._get_saveable_config``), what a load
   applies (``WallDanceApp._apply_config_without_model`` plus the project switch's own reads), and what a
   replay applies (``tests/replay.py::_build_processor``).  This test reads the three from the source
   (AST, so it needs neither torch nor a camera) and compares them.  Today's gaps are written below as
   exception lists, and the comparison is EXACT both ways: a new gap fails (add the key to the list it
   belongs to, or close the gap), and a gap that closes fails too until its key leaves the list -- so the
   lists can only shrink.

① The five keys a load applied and Save dropped (``tracker_swap_correctors``, the three crossval gates,
   ``dial_b_relevant``) are saved since A5: they are absent from APPLIED_NOT_SAVED.

③ ``config_schema.recipe_deviations`` / ``ops_monitor.check_recipe``: a project at imgsz 800 shows the row.
"""
from __future__ import annotations

import ast
from pathlib import Path

import pytest

APP_DIR = Path(__file__).resolve().parents[1]
SRC = APP_DIR / "src"

# --- ② today's gaps: each list may only shrink -----------------------------------------------------------

# Saved, never read by a load: fp16 is read only by « New project » (ConfigManager), never by a project load.
# (`preview_scale` is read and ignored -- a `pass`: the render scale follows the window layout.)
SAVED_NOT_APPLIED = {"fp16"}

# Read by a load, not saved.  `tracker_distance` is a legacy no-op (the apply reads it and does nothing).
APPLIED_NOT_SAVED = {"tracker_distance"}

# Replay applies them, the app has no key for them (A/B switches of the replay harness, audit F2/F5; and the
# paths replay's main() resolves for itself).
REPLAY_ONLY = {"tracker_own_height_gates", "height_guard", "auto_height", "belt_backing",
               "entry_min_travel_h", "box_clamp_enabled", "fg_plate_path", "marker_plate_path"}

# Saved keys of stages a replay does not have: the camera and its rig, display, OSC, preview, ops, the
# swipe, calibration bookkeeping.  Not a gap: nothing in a replay could apply them.
NOT_A_REPLAY_STAGE = {
    "camera_source", "use_tensorrt", "yolo_imgsz", "model", "fp16", "rig", "input_mirror", "input_rotation",
    "ids_ratio", "ids_gain_db", "ids_exposure_us", "ids_throughput_limit_mbps", "camera_stall_hold",
    "show_skeleton", "show_keypoints", "show_bbox", "show_trails", "show_ids", "show_ball",
    "osc_enabled", "osc_ip", "osc_port", "osc_send_state", "support_line",
    "preview_enabled", "preview_fps_cap", "input_fps_cap", "preview_scale",
    "swipe_collect", "swipe_auto", "calibration_state", "blur_budget_ms",
    "sensitivity", "sensitivity_conf_seed", "sensitivity_var_anchor", "dial_b_relevant",
}

# Saved pipeline keys a replay ignores: the live/replay gap to close (audit F2: the four first; `exact_n`,
# #t-086, came after the audit).  The model, imgsz and TensorRT come from replay's CLI; `yolo_shape` is read.
REPLAY_IGNORES = {"bg_subtract_enabled", "bg_subtract_sensitivity", "roi_source_w", "roi_source_h", "exact_n"}


# --- AST readers ---------------------------------------------------------------------------------------

def _function(path: Path, name: str, cls: str | None = None) -> ast.FunctionDef:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    scopes = [tree]
    if cls is not None:
        scopes = [n for n in ast.walk(tree) if isinstance(n, ast.ClassDef) and n.name == cls]
    for scope in scopes:
        for node in ast.walk(scope):
            if isinstance(node, ast.FunctionDef) and node.name == name:
                return node
    raise AssertionError(f"{path.name}: no function {name}")


def _str(node) -> str | None:
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else None


def _read_keys(fn: ast.FunctionDef, var: str = "config") -> set:
    """The keys a function reads from the dict named ``var``: ``"k" in var``, ``var["k"]``,
    ``var.get("k", ...)``, and the ``for key, default in (("k", D), ...)`` loops that read ``var.get(key)``
    or test ``key in var``."""
    keys = set()
    for node in ast.walk(fn):
        if isinstance(node, ast.Compare) and len(node.ops) == 1 and isinstance(node.ops[0], ast.In) \
                and isinstance(node.comparators[0], ast.Name) and node.comparators[0].id == var:
            if _str(node.left):
                keys.add(_str(node.left))
        elif isinstance(node, ast.Subscript) and isinstance(node.value, ast.Name) and node.value.id == var:
            if _str(node.slice):
                keys.add(_str(node.slice))
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "get" \
                and isinstance(node.func.value, ast.Name) and node.func.value.id == var and node.args:
            if _str(node.args[0]):
                keys.add(_str(node.args[0]))
        elif isinstance(node, ast.For) and isinstance(node.iter, ast.Tuple) and isinstance(node.target, ast.Tuple) \
                and node.target.elts and isinstance(node.target.elts[0], ast.Name):
            loop_var = node.target.elts[0].id
            reads = any(
                (isinstance(n, ast.Compare) and isinstance(n.left, ast.Name) and n.left.id == loop_var
                 and isinstance(n.comparators[0], ast.Name) and n.comparators[0].id == var)
                or (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "get"
                    and isinstance(n.func.value, ast.Name) and n.func.value.id == var and n.args
                    and isinstance(n.args[0], ast.Name) and n.args[0].id == loop_var)
                for b in node.body for n in ast.walk(b))
            if reads:
                for elt in node.iter.elts:
                    if isinstance(elt, ast.Tuple) and elt.elts and _str(elt.elts[0]):
                        keys.add(_str(elt.elts[0]))
    return keys


def saved_keys() -> set:
    fn = _function(SRC / "app.py", "_get_saveable_config", cls="WallDanceApp")
    returns = [n for n in ast.walk(fn) if isinstance(n, ast.Return) and isinstance(n.value, ast.Dict)]
    assert len(returns) == 1, "_get_saveable_config: expected one `return {...}`"
    keys = {_str(k) for k in returns[0].value.keys}
    assert None not in keys, "_get_saveable_config: a key that is not a string literal"
    return keys


def applied_keys() -> set:
    """What a project load applies: the app's apply, plus what the project switch reads itself (model, TRT,
    imgsz, the input rectangle, the camera)."""
    app = _read_keys(_function(SRC / "app.py", "_apply_config_without_model", cls="WallDanceApp"))
    switch = _read_keys(_function(SRC / "runtime" / "config_manager.py", "_execute_project_switch_impl"))
    return app | switch


def replay_keys() -> set:
    return _read_keys(_function(APP_DIR / "tests" / "replay.py", "_build_processor"))


# --- ② the three lists, compared ----------------------------------------------------------------------

def _gap(actual: set, listed: set, what: str):
    new, closed = sorted(actual - listed), sorted(listed - actual)
    assert not new and not closed, (
        f"{what}: new gap {new} (close it, or list it with its reason)" if new else
        f"{what}: gap closed for {closed} -- remove them from the exception list (it only shrinks)")


def test_the_readers_see_the_lists():
    saved, applied, replay = saved_keys(), applied_keys(), replay_keys()
    # sanity: the readers find what we know is there, so an empty set can never pass for parity
    assert {"confidence", "tracking_mode", "max_dancers", "roi_x"} <= saved
    assert {"confidence", "max_dancers", "model", "yolo_imgsz", "use_tensorrt", "camera_source"} <= applied
    assert {"confidence", "max_dancers", "tracker_max_age", "tracker_swap_correctors"} <= replay
    assert len(saved) > 70 and len(applied) > 70 and len(replay) > 40


def test_saved_against_applied():
    saved, applied = saved_keys(), applied_keys()
    _gap(saved - applied, SAVED_NOT_APPLIED, "saved, never applied by a load")
    _gap(applied - saved, APPLIED_NOT_SAVED, "applied by a load, not saved")


def test_replay_against_the_app():
    saved, applied, replay = saved_keys(), applied_keys(), replay_keys()
    _gap(replay - (saved | applied), REPLAY_ONLY, "applied by a replay only")
    _gap(saved - replay - NOT_A_REPLAY_STAGE, REPLAY_IGNORES, "saved pipeline keys a replay ignores")


def test_the_lists_do_not_overlap():
    assert not (NOT_A_REPLAY_STAGE & REPLAY_IGNORES)
    assert not (SAVED_NOT_APPLIED & APPLIED_NOT_SAVED)


def test_a5_the_five_keys_are_saved_and_reset_on_a_full_load():
    five = {"tracker_swap_correctors", "crossval_skel_min_kpts", "crossval_skel_min_conf",
            "crossval_motion_min_ratio", "dial_b_relevant"}
    assert five <= saved_keys()
    assert five <= applied_keys()
    # a full project load without the key takes the code default (`... in config or full_config`), so the
    # next Save never writes the previous project's value into this one
    src = ast.unparse(_function(SRC / "app.py", "_apply_config_without_model", cls="WallDanceApp"))
    for key in five:
        assert f"'{key}' in config or full_config" in src, key


# --- ③ the recipe -----------------------------------------------------------------------------------------

def test_recipe_deviations_on_the_defaults_is_empty():
    from core import config_schema
    from core.config import DETECTION_DEFAULTS
    assert config_schema.recipe_deviations(dict(DETECTION_DEFAULTS)) == []
    assert config_schema.recipe_line([]) == "the validated recipe"
    assert config_schema.recipe_deviations({}) == []          # an absent key is not a deviation (D33 fills it)


def test_a_project_at_imgsz_800_shows_the_row():
    from core import config_schema
    from core.config import DETECTION_DEFAULTS
    from core.ops_monitor import check_recipe, readiness_verdict
    project = dict(DETECTION_DEFAULTS, yolo_imgsz=800, confidence=0.25, sensitivity_conf_seed=0.25,
                   tracker_intermittent_confirm=False, model="yolo11x-pose.pt")
    devs = config_schema.recipe_deviations(project)
    assert [k for k, _v, _w in devs] == ["model", "yolo_imgsz", "confidence", "tracker_intermittent_confirm"]
    line = config_schema.recipe_line(devs)
    assert f"yolo_imgsz 800 (validated {DETECTION_DEFAULTS['yolo_imgsz']})" in line
    row = check_recipe(deviations=devs, line=line, project="mur30m-0710")
    assert row.name == "recipe" and row.status == "warn"
    assert "mur30m-0710: 4 off the validated recipe" in row.detail and "yolo_imgsz 800" in row.detail
    assert readiness_verdict([row])[0] == "warn"               # never READY with a deviation


def test_recipe_confidence_is_the_dial_anchor():
    from core import config_schema
    from core.config import DETECTION_DEFAULTS
    seed = DETECTION_DEFAULTS["confidence"]
    # the dial moved the live confidence; the anchor is the validated one: not a deviation
    assert config_schema.recipe_deviations(dict(DETECTION_DEFAULTS, confidence=0.3,
                                                sensitivity_conf_seed=seed)) == []
    # no anchor stored (an older file): the stored confidence is read
    flat = {k: v for k, v in DETECTION_DEFAULTS.items() if k != "sensitivity_conf_seed"}
    assert [d[0] for d in config_schema.recipe_deviations(dict(flat, confidence=0.3))] == ["confidence"]


@pytest.mark.parametrize("value,off", [(True, False), ("true", False), (1, False), (False, True), ("off", True)])
def test_recipe_bool_keys_read_as_the_schema_does(value, off):
    from core import config_schema
    from core.config import DETECTION_DEFAULTS
    devs = config_schema.recipe_deviations(dict(DETECTION_DEFAULTS, tracker_intermittent_confirm=value))
    assert bool(devs) is off


def test_the_recipe_row_and_the_load_line_are_wired():
    src = ast.unparse(_function(SRC / "app.py", "_build_readiness_report", cls="WallDanceApp"))
    assert "check_recipe(" in src and "recipe_deviations(" in src
    load = ast.unparse(_function(SRC / "runtime" / "config_manager.py", "_execute_project_switch_impl"))
    assert "recipe_deviations(" in load and "[Recipe]" in load
