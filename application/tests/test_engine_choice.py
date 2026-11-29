"""#t-070 E2 / E3: the dynamic engine's sidecar and the engine choice (``core.model_manager.engine_for``).

engine_for(model, shape) -> EngineChoice(path, kind, reason): shape = (width, height) of the network input or an
int for a square; the exact static engine first (every stored project and pinned gate runs as before), else the
model's dynamic engine when its profile holds the input, else none and the reason says what to build.  The load
path (ModelManager._load_model) takes it; readiness names the engine that runs.

Fake engine files in a temporary models folder: no GPU, no TensorRT call (YOLO is a stand-in).
"""
import json
import os
import sys
import time
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "src"))

import core.model_manager as mm_mod  # noqa: E402
from core.engine_build import (DEFAULT_PROFILE, Profile, dyn_engine_name, dyn_sidecar_name,  # noqa: E402
                               hw_str, parse_hw, read_sidecar)
from core.model_manager import EngineChoice, ModelManager, engine_for  # noqa: E402
from core.ops_monitor import check_tensorrt  # noqa: E402

L = "yolo11l-pose"
NO_ENGINE_1792 = "no engine for yolo11l-pose @ 1792x992: build the dynamic engine (about 5 min, at set-up only)"


def _sidecar(d: Path, model=L, *, trt=None, profile=None, **extra):
    side = {"format": 1, "model": model, "engine": dyn_engine_name(model),
            "profile": (profile or DEFAULT_PROFILE).as_dict(), "precision": "fp16",
            "tensorrt": trt if trt is not None else (mm_mod._TENSORRT_VERSION or "11.3.0.99"),
            "ultralytics": "8.4.173", "onnx_sha256": "0" * 64}
    side.update(extra)
    (d / dyn_sidecar_name(model)).write_text(json.dumps(side))
    return side


def _dyn(d: Path, model=L, **kw):
    (d / dyn_engine_name(model)).write_bytes(b"engine")
    return _sidecar(d, model, **kw)


@pytest.fixture
def models(tmp_path, monkeypatch):
    monkeypatch.delenv("WD_ENGINE_DIR", raising=False)
    mm_mod._FAILED_ENGINES.clear()
    d = tmp_path / "models"
    d.mkdir()
    yield d
    mm_mod._FAILED_ENGINES.clear()


# --------------------------------------------------------------------------- #
# The profile and the sidecar
# --------------------------------------------------------------------------- #
def test_default_profile_is_the_designs():
    assert DEFAULT_PROFILE.as_dict() == {"min": "640x640", "opt": "1792x992", "max": "1920x1920"}
    assert DEFAULT_PROFILE.contains(1920, 1056) and DEFAULT_PROFILE.contains(640, 640)
    assert not DEFAULT_PROFILE.contains(1952, 1056) and not DEFAULT_PROFILE.contains(1792, 608)
    assert DEFAULT_PROFILE.describe() == "640x640 to 1920x1920"


def test_profile_and_shapes_are_checked():
    assert parse_hw("1792x992") == (1792, 992) and parse_hw(1536) == (1536, 1536) and parse_hw("1536") == (1536, 1536)
    assert hw_str((1792, 992)) == "1792x992"
    for bad in ("1790x992", "0x640", "abc", "1x2x3", (640,)):
        with pytest.raises(ValueError):
            parse_hw(bad)
    with pytest.raises(ValueError):
        Profile((640, 640), (1920, 1920), (1792, 992))      # opt over max
    assert Profile.from_dict({"min": "640x640", "opt": "1792x992", "max": "1920x1920"}) == DEFAULT_PROFILE


def test_the_sidecar_reads_back_or_not_at_all(models):
    side = _dyn(models)
    got = read_sidecar(str(models / dyn_sidecar_name(L)))
    assert got["profile"] == DEFAULT_PROFILE and got["tensorrt"] == side["tensorrt"] and got["precision"] == "fp16"
    assert read_sidecar(str(models / "missing.json")) is None
    (models / "bad.json").write_text("{not json")
    assert read_sidecar(str(models / "bad.json")) is None
    (models / "noprof.json").write_text(json.dumps({"tensorrt": "11.3"}))
    assert read_sidecar(str(models / "noprof.json")) is None
    (models / "badprof.json").write_text(json.dumps({"profile": {"min": "640x640", "opt": "1790x992",
                                                                 "max": "1920x1920"}}))
    assert read_sidecar(str(models / "badprof.json")) is None


def test_onnx_metadata_becomes_ultralytics_engine_header(tmp_path):
    onnx = pytest.importorskip("onnx")
    from onnx import TensorProto, helper
    from core.engine_build import _onnx_metadata
    g = helper.make_graph([helper.make_node("Identity", ["images"], ["output0"])], "g",
                          [helper.make_tensor_value_info("images", TensorProto.FLOAT, ["b", 3, "h", "w"])],
                          [helper.make_tensor_value_info("output0", TensorProto.FLOAT, ["b", 3, "h", "w"])])
    m = helper.make_model(g)
    for k, v in {"task": "pose", "stride": "32", "batch": "1", "imgsz": "[1792, 992]", "names": "{0: 'person'}",
                 "kpt_shape": "[17, 3]", "args": "{'batch': 1, 'dynamic': True}", "version": "8.4.173"}.items():
        p = m.metadata_props.add()
        p.key, p.value = k, v
    onnx.save(m, str(tmp_path / "m.onnx"))
    meta = _onnx_metadata(str(tmp_path / "m.onnx"))
    assert meta["task"] == "pose" and meta["stride"] == 32 and meta["imgsz"] == [1792, 992]
    assert meta["names"] == {0: "person"} and meta["kpt_shape"] == [17, 3] and meta["args"]["dynamic"] is True
    json.dumps(meta)      # the header is JSON, as ultralytics' own engine export writes it


def test_engine_build_skips_a_built_engine_without_touching_tensorrt(models, capsys):
    from core.engine_build import main
    _dyn(models)
    assert main([L, "--models-dir", str(models)]) == 0
    assert "Skipping" in capsys.readouterr().out
    # another profile asked for: not skipped -- and without weights the build fails loudly, rc 1
    assert main([L, "--models-dir", str(models), "--max", "1920x1088"]) == 1
    assert "was NOT built" in capsys.readouterr().out
    # built by another TensorRT (this machine's was updated): rebuilt, not skipped
    from core import engine_build
    _sidecar(models, trt="10.0.0")
    assert main([L, "--models-dir", str(models)]) == (1 if engine_build._version("tensorrt") else 0)


# --------------------------------------------------------------------------- #
# engine_for: the rule
# --------------------------------------------------------------------------- #
def test_the_exact_static_engine_comes_first(models):
    _dyn(models)
    (models / f"{L}_1920x1056.engine").write_bytes(b"s")
    (models / f"{L}_1536.engine").write_bytes(b"s")
    c = engine_for(L, (1056, 1920), models_dir=str(models))      # (width, height): the façade's portrait input
    assert c == EngineChoice(str(models / f"{L}_1920x1056.engine"), "static", f"static engine {L}_1920x1056.engine")
    assert engine_for(L, 1536, models_dir=str(models)).kind == "static"
    assert engine_for(L, (1536, 1536), models_dir=str(models)).path == str(models / f"{L}_1536.engine")
    assert engine_for(f"{L}.pt", 1536, models_dir=str(models)).kind == "static"


def test_the_dynamic_engine_serves_what_its_profile_holds(models):
    _dyn(models)
    c = engine_for(L, (992, 1792), models_dir=str(models))
    assert c.path == str(models / f"{L}_dyn.engine") and c.kind == "dynamic"
    assert c.reason == f"dynamic engine {L}_dyn.engine (profile 640x640 to 1920x1920)"
    assert engine_for(L, 1280, models_dir=str(models)).kind == "dynamic"
    assert engine_for(L, (1920, 1056), models_dir=str(models)).kind == "dynamic"   # landscape, inside the profile
    out = engine_for(L, (1056, 1952), models_dir=str(models))
    assert out.path is None and out.kind is None
    assert out.reason == f"no engine for {L} @ 1952x1056: outside the dynamic engine's profile (640x640 to 1920x1920)"
    assert engine_for(L, 608, models_dir=str(models)).path is None


def test_no_engine_says_what_to_build(models):
    c = engine_for(L, (992, 1792), models_dir=str(models))
    assert c == EngineChoice(None, None, NO_ENGINE_1792)
    assert engine_for("yolo11x-pose", 1536, models_dir=str(models)).reason == (
        "no engine for yolo11x-pose @ 1536: build the dynamic engine (about 5 min, at set-up only)")


def test_each_side_a_multiple_of_32(models):
    _dyn(models)
    c = engine_for(L, (1000, 1792), models_dir=str(models))
    assert c.path is None and c.reason == f"no engine for {L} @ 1792x1000: each side must be a multiple of 32"
    assert engine_for(L, "big", models_dir=str(models)).path is None
    assert engine_for(L, (0, 640), models_dir=str(models)).path is None


def test_a_dynamic_engine_without_its_sidecar_or_from_another_tensorrt_is_not_served(models, monkeypatch):
    (models / f"{L}_dyn.engine").write_bytes(b"engine")
    c = engine_for(L, (992, 1792), models_dir=str(models))
    assert c.path is None and "has no readable yolo11l-pose_dyn.json" in c.reason and "build the dynamic" in c.reason
    monkeypatch.setattr(mm_mod, "_TENSORRT_VERSION", "11.0.0.114")
    _sidecar(models, trt="11.3.0.99")
    c = engine_for(L, (992, 1792), models_dir=str(models))
    assert c.path is None
    assert c.reason == (f"no engine for {L} @ 1792x992: {L}_dyn.engine was built with TensorRT 11.3.0.99, this "
                        "machine runs 11.0.0.114 - build the dynamic engine (about 5 min, at set-up only)")
    _sidecar(models, trt="11.0.0.114")
    assert engine_for(L, (992, 1792), models_dir=str(models)).kind == "dynamic"
    monkeypatch.setattr(mm_mod, "_TENSORRT_VERSION", None)          # no TensorRT here: nothing to compare
    _sidecar(models, trt="11.3.0.99")
    assert engine_for(L, (992, 1792), models_dir=str(models)).kind == "dynamic"


def test_wd_engine_dir_is_searched_first(models, monkeypatch):
    box = models / "dev37"
    box.mkdir()
    _dyn(box)
    (models / f"{L}_1536.engine").write_bytes(b"s")
    monkeypatch.setenv("WD_ENGINE_DIR", "models/dev37")
    assert engine_for(L, (992, 1792), models_dir=str(models)).path == str(box / f"{L}_dyn.engine")
    assert engine_for(L, 1536, models_dir=str(models)).path == str(models / f"{L}_1536.engine")


def test_a_dynamic_engine_that_failed_to_load_is_skipped_until_rebuilt(models):
    _dyn(models)
    path = str(models / f"{L}_dyn.engine")
    mm_mod.note_engine_failure(path, "RuntimeError: bad engine")
    c = engine_for(L, (992, 1792), models_dir=str(models))
    assert c.path is None and c.reason == f"no engine for {L} @ 1792x992: {L}_dyn.engine failed to load " \
                                          "(RuntimeError: bad engine)"
    later = time.time() + 5
    os.utime(path, (later, later))                                   # rebuilt: a new file is tried again
    assert engine_for(L, (992, 1792), models_dir=str(models)).kind == "dynamic"


# --------------------------------------------------------------------------- #
# ModelManager: the choice, the paths, readiness's name
# --------------------------------------------------------------------------- #
def test_manager_counts_the_dynamic_engine_but_auto_paths_stay_static(models):
    mm = ModelManager(str(models), use_tensorrt=True, imgsz=1536)
    assert not mm.engine_exists(L)
    _dyn(models)
    mm.set_shape((1792, 992))
    assert mm.engine_exists(L)
    assert mm.engine_choice(L).kind == "dynamic"
    assert mm.engine_choice(L, shape=None).kind == "dynamic"            # the square 1536 too
    # explicit shapes (the swipe's candidates, its Apply) name the engine that runs them
    assert mm.get_engine_path(L, 1536, (1792, 992)) == str(models / f"{L}_dyn.engine")
    assert mm.get_engine_path(L, 1536, None) == str(models / f"{L}_dyn.engine")
    assert mm.get_engine_path(L, 1536, (1952, 1056)) == str(models / f"{L}_1952x1056.engine")   # none: the static
    # "auto" names the static file the in-app build writes and the banner's rebuild removes -- never the dynamic
    assert mm.get_engine_path(L) == str(models / f"{L}_1536.engine")
    assert mm.static_engine_path(L, shape=(1792, 992)) == str(models / f"{L}_1792x992.engine")
    assert mm.engine_label(L) == f"{L}_dyn.engine (dynamic, 1792x992)"
    mm.set_shape(None)
    assert mm.engine_label(L) == f"{L}_dyn.engine (dynamic, 1536)"
    (models / f"{L}_1536.engine").write_bytes(b"s")
    assert mm.engine_label(L) == f"{L}_1536.engine"
    assert mm.engine_choice(L).kind == "static"


def test_readiness_says_which_engine_runs(models):
    _dyn(models)
    mm = ModelManager(str(models), use_tensorrt=True, imgsz=1536)
    mm.set_shape((1792, 992))
    r = check_tensorrt(trt_requested=True, trt_active=True, engine_present=mm.engine_exists(L),
                       engine_name=mm.engine_label(L))
    assert r.status == "ok" and r.detail == f"engine {L}_dyn.engine (dynamic, 1792x992) active"


# --------------------------------------------------------------------------- #
# The load path (YOLO stand-in)
# --------------------------------------------------------------------------- #
class _FakeYOLO:
    loads = []
    calls = []
    fail_on = ()

    def __init__(self, path, *a, **kw):
        self.path = str(path)
        _FakeYOLO.loads.append(self.path)

    def __call__(self, img, **kw):
        _FakeYOLO.calls.append((self.path, tuple(img.shape), kw.get("imgsz")))
        if any(self.path.endswith(f) for f in _FakeYOLO.fail_on):
            raise RuntimeError("engine deserialization failed")
        return []

    def export(self, **kw):
        raise AssertionError("no build expected")


@pytest.fixture
def fake_load(models, monkeypatch):
    _FakeYOLO.loads, _FakeYOLO.calls, _FakeYOLO.fail_on = [], [], ()
    monkeypatch.setattr(mm_mod, "YOLO", _FakeYOLO)
    monkeypatch.setattr(mm_mod, "_TENSORRT_AVAILABLE", True)
    (models / f"{L}.pt").write_bytes(b"pt")
    return models


def test_a_rectangle_loads_on_the_dynamic_engine(fake_load):
    models = fake_load
    _dyn(models)
    (models / f"{L}_1536.engine").write_bytes(b"s")
    mm = ModelManager(str(models), use_tensorrt=True, imgsz=1536)
    mm.set_shape((1792, 992))
    mm.load_model(L)
    assert _FakeYOLO.loads == [str(models / f"{L}_dyn.engine")]
    # the test inference runs the input the engine will run, inside its profile
    assert _FakeYOLO.calls == [(str(models / f"{L}_dyn.engine"), (1792, 992, 3), (1792, 992))]
    assert mm.is_using_tensorrt() and mm.effective_shape() == (1792, 992) and mm.rect_fallback_reason is None
    assert mm.loaded_engine().kind == "dynamic"
    assert mm.engine_label(L) == f"{L}_dyn.engine (dynamic, 1792x992)"


def test_a_stored_project_keeps_its_static_engine(fake_load):
    models = fake_load
    _dyn(models)
    (models / f"{L}_1920x1056.engine").write_bytes(b"s")
    mm = ModelManager(str(models), use_tensorrt=True, imgsz=1280)
    mm.set_shape((1920, 1056))
    mm.load_model(L)
    assert _FakeYOLO.loads == [str(models / f"{L}_1920x1056.engine")]
    assert _FakeYOLO.calls[0][1] == (64, 64, 3)                    # the static engine's test as before
    assert mm.loaded_engine().kind == "static" and mm.effective_shape() == (1920, 1056)
    assert mm.engine_label(L) == f"{L}_1920x1056.engine"


def test_a_rectangle_no_engine_runs_falls_back_to_the_square_and_says_why(fake_load):
    models = fake_load
    (models / f"{L}_1536.engine").write_bytes(b"s")
    mm = ModelManager(str(models), use_tensorrt=True, imgsz=1536)
    mm.set_shape((1792, 992))
    mm.load_model(L)
    assert _FakeYOLO.loads == [str(models / f"{L}_1536.engine")]
    assert mm.effective_shape() is None
    assert mm.rect_fallback_reason == NO_ENGINE_1792
    _dyn(models, profile=Profile((640, 640), (1280, 1280), (1280, 1280)))     # a profile that stops short
    mm.load_model(L)
    assert mm.rect_fallback_reason == (f"no engine for {L} @ 1792x992: outside the dynamic engine's profile "
                                       "(640x640 to 1280x1280)")
    # readiness's input row: the square runs, and why
    from core.ops_monitor import check_input_shape
    r = check_input_shape(requested=(1792, 992), running=mm.effective_shape(), imgsz=1536,
                          fallback_reason=mm.rect_fallback_reason)
    assert r.status == "warn" and r.detail == (f"the project asks for 1792x992 but the square 1536 runs (no engine "
                                               f"for {L} @ 1792x992: outside the dynamic engine's profile "
                                               "(640x640 to 1280x1280))"
                                               " - nothing to do: the show runs on the square")


def test_a_dynamic_engine_that_fails_falls_back_loudly_then_is_skipped(fake_load):
    models = fake_load
    _dyn(models)
    _FakeYOLO.fail_on = (f"{L}_dyn.engine",)
    mm = ModelManager(str(models), use_tensorrt=True, imgsz=1536)
    mm.set_shape((1792, 992))
    mm.load_model(L)
    assert _FakeYOLO.loads == [str(models / f"{L}_dyn.engine"), str(models / f"{L}.pt")]
    assert not mm.is_using_tensorrt() and mm.loaded_engine() is None
    assert mm.get_tensorrt_fallback_reason().startswith(f"TensorRT engine {L}_dyn.engine incompatible or failed")
    # the next load (the banner's rebuild) skips it: no engine runs the square, the in-app build is asked for
    choice = mm.engine_choice(L, shape=None)
    assert choice.path is None and "failed to load" in choice.reason
    assert mm.get_engine_path(L) == str(models / f"{L}_1536.engine")   # what the rebuild removes / the build writes


# --------------------------------------------------------------------------- #
# What fit-f relies on: « Use it » / a swipe Apply onto a shape only the dynamic engine runs, the loaded
# input after it, and an engine file ultralytics' loader and the seamless switch's check accept
# --------------------------------------------------------------------------- #
def _controller(mm):
    from types import SimpleNamespace
    from runtime.model_controller import ModelController
    mc = ModelController.__new__(ModelController)
    mc.model_manager = mm
    settings = SimpleNamespace(imgsz=mm.imgsz, yolo_shape=None)
    mc.processor = lambda: SimpleNamespace(settings=settings)
    mc._model_loading, mc._model_loaded = False, True
    mc._pending_model_switch = mc._pending_trt_switch = mc._setting_request = None
    return mc


def test_use_it_and_a_swipe_apply_go_onto_the_dynamic_engine(fake_load):
    models = fake_load
    _dyn(models)
    (models / f"{L}_1536.engine").write_bytes(b"s")
    mm = ModelManager(str(models), use_tensorrt=True, imgsz=1536)
    mc = _controller(mm)
    # (height, width) as request_setting takes it: no static 1920x1056 engine here, the dynamic one runs it
    assert mc.request_setting(L, 1536, (1920, 1056)) is None
    assert mc._pending_model_switch == L and mc._pending_trt_switch is True and mm.shape == (1920, 1056)
    mm.load_model(L)                                   # what the main loop's drain runs
    assert _FakeYOLO.loads == [str(models / f"{L}_dyn.engine")]
    assert mm.effective_shape() == (1920, 1056)         # « Use it » checks the input that loaded
    assert mm.loaded_engine().kind == "dynamic"
    # outside the profile: refused, nothing queued, the old input kept
    mc2 = _controller(ModelManager(str(models), use_tensorrt=True, imgsz=1536))
    assert mc2.request_setting(L, 1536, (1952, 1056)) == f"no engine {L}_1952x1056.engine"
    assert mc2._pending_model_switch is None and mc2.model_manager.shape is None


def _fake_plan(major=11, minor=3, size=96):
    plan = bytearray(size)
    plan[:4] = b"ftrt"
    plan[16:24] = size.to_bytes(8, "little")
    plan[24], plan[25] = major, minor
    return bytes(plan)


def test_the_engine_file_carries_ultralytics_header(tmp_path, monkeypatch):
    from core.engine_build import _write_atomic, engine_file_chunks
    from runtime import seamless_switch
    meta = {"task": "pose", "stride": 32, "batch": 1, "imgsz": [1792, 992], "names": {0: "person"},
            "kpt_shape": [17, 3], "args": {"batch": 1, "dynamic": True, "simplify": True, "opset": 18}}
    p = tmp_path / f"{L}_dyn.engine"
    _write_atomic(str(p), engine_file_chunks(meta, _fake_plan()))
    monkeypatch.setattr(seamless_switch, "_tensorrt_here", lambda: (11, 3))
    assert seamless_switch.engine_file_fault(str(p)) == (None, 96)
    monkeypatch.setattr(seamless_switch, "_tensorrt_here", lambda: (11, 0))
    assert seamless_switch.engine_file_fault(str(p))[0] == "built by TensorRT 11.3, this machine runs 11.0"
    # ultralytics' reader: the 4-byte length, the JSON, then the plan
    with open(p, "rb") as fh:
        n = int.from_bytes(fh.read(4), "little")
        got = json.loads(fh.read(n))
        assert fh.read(4) == b"ftrt"
    assert got["args"]["dynamic"] is True and got["kpt_shape"] == [17, 3] and got["names"] == {"0": "person"}
    base = pytest.importorskip("ultralytics.nn.backends.base")
    if hasattr(base.BaseBackend, "engine_header"):            # ultralytics 8.4.173's own reader
        off, md = base.BaseBackend.engine_header(str(p))
        assert off == 4 + n and md["task"] == "pose" and md["imgsz"] == [1792, 992]


def test_the_built_dynamic_engine_passes_the_switchs_file_check():
    from runtime.seamless_switch import engine_file_fault
    built = HERE.parents[1] / "models" / dyn_engine_name(L)
    if not built.exists():
        pytest.skip(f"{built} not built here (extra/build_engines.sh --dynamic)")
    fault, plan = engine_file_fault(str(built))
    assert fault is None and plan > 0
    with open(built, "rb") as fh:
        n = int.from_bytes(fh.read(4), "little")
        md = json.loads(fh.read(n))
    assert md["task"] == "pose" and md["kpt_shape"] == [17, 3] and md["batch"] == 1 and md["args"]["dynamic"]
    assert md["names"] and md["imgsz"] and md["stride"] == 32


# --------------------------------------------------------------------------- #
# #t-070 fitfix: a dynamic engine that fails never ends on PyTorch while a static engine runs the project
# --------------------------------------------------------------------------- #
def test_a_failed_dynamic_engine_is_kind_failed_and_can_be_tried_again(models):
    _dyn(models)
    path = str(models / f"{L}_dyn.engine")
    mm_mod.note_engine_failure(path, "RuntimeError: no room")
    c = engine_for(L, (992, 1792), models_dir=str(models))
    assert (c.path, c.kind) == (None, mm_mod.FAILED) and "failed to load (RuntimeError: no room)" in c.reason
    assert mm_mod.forget_engine_failure(path) and not mm_mod.forget_engine_failure(path)
    assert engine_for(L, (992, 1792), models_dir=str(models)).kind == "dynamic"


def test_a_failed_dynamic_engine_falls_back_to_the_projects_static_square(fake_load):
    """A project load whose rectangle only the dynamic engine runs: the engine fails (no room beside TouchDesigner,
    a bad build) -> the square's STATIC engine runs on TensorRT, readiness says why; never PyTorch."""
    models = fake_load
    _dyn(models)
    (models / f"{L}_1280.engine").write_bytes(b"s")
    _FakeYOLO.fail_on = (f"{L}_dyn.engine",)
    mm = ModelManager(str(models), use_tensorrt=True, imgsz=1280)
    mm.set_shape((1920, 992))
    mm.load_model(L)
    assert _FakeYOLO.loads == [str(models / f"{L}_dyn.engine"), str(models / f"{L}_1280.engine")]
    assert mm.is_using_tensorrt() and mm.loaded_engine().kind == "static" and mm.effective_shape() is None
    assert mm.get_tensorrt_fallback_reason() is None                     # TensorRT runs: no red banner
    assert mm.rect_fallback_reason == (f"{L}_dyn.engine could not load (RuntimeError: engine deserialization "
                                       f"failed): the static {L}_1280.engine runs")
    assert mm.failed_engine.kind == "dynamic" and mm.shape == (1920, 992)   # the stored project keeps its intent
    assert mm.engine_label(L) == f"{L}_1280.engine"
    assert mm.engine_choice(L, shape=(1920, 992)).kind == mm_mod.FAILED      # not offered again


def test_the_exact_load_runs_tensorrt_at_the_input_or_leaves_everything_as_it_was(fake_load):
    """request_setting's load (« Use it », a swipe Apply): TensorRT at exactly that input, its first inference at
    that input -- or EngineLoadError, the loaded state untouched (the model that ran keeps running), never PyTorch,
    never the square for a rectangle, never a build."""
    models = fake_load
    _dyn(models)
    (models / f"{L}_1920x1056.engine").write_bytes(b"s")
    mm = ModelManager(str(models), use_tensorrt=True, imgsz=1280)
    mm.set_shape((1920, 1056))
    mm.load_model(L)                                                   # the stored project: its static rectangle
    before = (mm._using_tensorrt, mm._loaded_shape, mm._loaded_engine, mm.rect_fallback_reason,
              mm._tensorrt_fallback_reason)
    _FakeYOLO.loads, _FakeYOLO.calls = [], []
    mm.exact_input = True
    mm.set_shape((1920, 992))                                          # « Use it »: only the dynamic engine runs it
    m = mm.load_model(L)
    assert _FakeYOLO.loads == [str(models / f"{L}_dyn.engine")]
    assert _FakeYOLO.calls == [(str(models / f"{L}_dyn.engine"), (1920, 992, 3), (1920, 992))]
    assert m is not None and mm.loaded_engine().kind == "dynamic" and mm.effective_shape() == (1920, 992)
    # the same, failing: nothing changes, the failure is recorded, no PyTorch, no square
    mm2 = ModelManager(str(models), use_tensorrt=True, imgsz=1280)
    mm2.set_shape((1920, 1056))
    mm2.load_model(L)
    before = (mm2._using_tensorrt, mm2._loaded_shape, mm2._loaded_engine, mm2.rect_fallback_reason,
              mm2._tensorrt_fallback_reason)
    _FakeYOLO.loads, _FakeYOLO.fail_on = [], (f"{L}_dyn.engine",)
    mm2.exact_input = True
    mm2.set_shape((1920, 992))
    with pytest.raises(mm_mod.EngineLoadError, match=r"yolo11l-pose_dyn.engine could not load \(RuntimeError"):
        mm2.load_model(L)
    assert _FakeYOLO.loads == [str(models / f"{L}_dyn.engine")]       # never the .pt, never the square
    assert (mm2._using_tensorrt, mm2._loaded_shape, mm2._loaded_engine, mm2.rect_fallback_reason,
            mm2._tensorrt_fallback_reason) == before
    assert engine_for(L, (992, 1920), models_dir=str(models)).kind == mm_mod.FAILED
    # nothing runs that input now, TensorRT off, or a rectangle with no engine: refused before any load
    _FakeYOLO.loads = []
    with pytest.raises(mm_mod.EngineLoadError, match="failed to load"):
        mm2.load_model(L)
    mm2.set_shape((1920, 1120))
    with pytest.raises(mm_mod.EngineLoadError, match="no engine for"):
        mm2.load_model(L)
    mm2.use_tensorrt = False
    with pytest.raises(mm_mod.EngineLoadError, match="TensorRT is off"):
        mm2.load_model(L)
    assert _FakeYOLO.loads == []
