"""extra/exercises.py — the practice session's exercise projects (hub walldance#t-066, N2).

A fake projects folder on this machine (temp dir): a source project with its take (a tiny lossless FFV1 take and
its .meta, as the recorder writes them), the evening's empty wall, the plates.  The builder makes 13 copies, each
with ONE fault; the source and every other folder stay untouched; --clean removes only what it built.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import sys
from pathlib import Path

import cv2
import numpy as np
import pytest

_REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_REPO / "application" / "src"))

from core import config_schema as CS  # noqa: E402
from core import config_store  # noqa: E402
from core.foreground import CleanPlate  # noqa: E402


def _load():
    spec = importlib.util.spec_from_file_location("exercises", _REPO / "extra" / "exercises.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["exercises"] = mod
    spec.loader.exec_module(mod)
    return mod


X = _load()
W, H, N = 64, 48, 30
SRC = "facade"


def _config():
    """A flat config as the recorder stores it in a take's .meta (v1), with the 08/10 faults the base corrects."""
    return {"camera_source": "ids", "model": "yolo11x-pose", "use_tensorrt": True, "yolo_imgsz": 1280, "fp16": True,
            "enhance_enabled": False, "max_dancers": 2, "max_persons": 6, "osc_enabled": True, "osc_ip": "127.0.0.1",
            "osc_port": 9000, "fg_enabled": True, "roi_enabled": True, "roi_x": 135, "roi_y": 3, "roi_w": 965,
            "roi_h": 1771, "roi_source_w": 1296, "roi_source_h": 1776, "input_rotation": 90, "input_mirror": False,
            "ids_exposure_us": 25000.0, "ids_gain_db": 30.0, "gamma": 1.21, "clahe_clip": 2.5, "confidence": 0.15,
            "mog2_scale": 0.7, "mog2_var_threshold": 24.0, "exclusion_grid": [10, 16], "exclusion_cells": [],
            "exclusion_manual_add": [[0, 1], [9, 9]], "exclusion_manual_remove": [], "sensitivity": 50.0,
            "sensitivity_conf_seed": 0.15}


def _frames():
    rng = np.random.default_rng(7)
    return [rng.integers(0, 255, (H, W, 3), dtype=np.uint8) for _ in range(N)]


def _write_take(path: Path, frames, started="2026-10-08T22:09:51.674", config=None):
    wr = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"FFV1"), 30.0, (W, H))
    assert wr.isOpened()
    for f in frames:
        wr.write(f)
    wr.release()
    meta = {"actual_fps": 15.0, "frames": len(frames), "file": path.name, "codec": "FFV1", "started_at": started,
            "camera": {"source": "ids", "nodes": {"ExposureTime": 24999.2}, "gain_db": 30.0},
            "camlog": path.name + ".camlog.jsonl"}
    if config is not None:
        meta["config"] = config
    (path.parent / (path.name + ".meta")).write_text(json.dumps(meta))


def _plate(path: Path, created: str, size=(1260, 1824)):
    p = CleanPlate(plate=np.full((8, 6), 40.0, np.float32), sigma=1.0, frame_size=size, ds=4, frames=10,
                   created=created, source="test")
    p.save(path)


@pytest.fixture
def projects(tmp_path, monkeypatch):
    monkeypatch.setattr(X, "running_apps", lambda: [])
    root = tmp_path / "projects"
    src = root / SRC
    (src / "recordings").mkdir(parents=True)
    (src / "plates").mkdir()
    _write_take(src / "recordings" / "slot_7_20261008_220951.avi", _frames(), config=_config())
    _write_take(src / "recordings" / "slot_2_20261008_213650.avi", _frames()[:5], started="2026-10-08T21:36:50")
    _plate(src / "plates" / "plate_20261008_213618.npz", "2026-10-08T21:36:18")
    _plate(src / "plates" / "plate_20261014_100200.npz", "2026-10-14T10:02:00")
    _plate(src / "plates" / "plate_20261108_090000.npz", "2026-11-08T09:00:00")    # after the take: not the base
    config_store.atomic_write_json(str(src / f"{SRC}_20261014_100247.json"), dict(_config(), _meta={"project": SRC}))
    other = root / "other_crop" / "plates"
    other.mkdir(parents=True)
    _plate(other / "plate_20261008_200617.npz", "2026-10-08T20:06:17", size=(1296, 1776))
    (root / "someone_else").mkdir()
    (root / "someone_else" / "keep.json").write_text("{}")
    (root / "last_project.txt").write_text("someone_else", encoding="utf-8")
    return root


def _args(root, *extra):
    return ["--projects-dir", str(root), "--source", SRC, "--frames", "10-25",
            "--crop-plate", "other_crop/plates/plate_20261008_200617.npz", *extra]


def _tree(root: Path):
    out = {}
    for p in sorted(root.rglob("*")):
        if p.is_file():
            out[str(p.relative_to(root))] = (hashlib.md5(p.read_bytes()).hexdigest(), p.stat().st_mtime_ns)
    return out


def _flat(folder: Path):
    path = config_store.get_latest_config_in_project(str(folder))
    raw = json.loads(Path(path).read_text())
    raw.pop("_meta")
    flat, warns = CS.validate_flat(CS.flatten(CS.migrate(raw)))
    assert warns == []
    return flat


def test_plan_matches_the_catalogue_ids_and_an_hour():
    ids = [e.sid for e in X.PLAN]
    assert len(ids) == len(set(ids)) == 13
    assert [e.nn for e in X.PLAN] == list(range(1, 14))
    assert 50 <= sum(e.minutes for e in X.PLAN) <= 60
    assert all(e.name == f"exo-{e.nn:02d}-{e.sid}" for e in X.PLAN)


def test_list_and_dry_run_write_nothing(projects, capsys):
    before = _tree(projects)
    assert X.main(["--list", "--projects-dir", str(projects)]) == 0
    assert X.main(_args(projects, "--dry-run")) == 0
    out = capsys.readouterr().out
    assert "exo-13-plate_other_day_same_light" in out and "dry run: nothing written" in out
    assert "model: 'yolo11x-pose' -> 'yolo11l-pose'" in out
    assert _tree(projects) == before


def test_build_makes_one_fault_per_copy_and_leaves_the_rest(projects):
    before = _tree(projects)
    assert X.main(_args(projects)) == 0
    after = _tree(projects)
    assert {k: v for k, v in after.items() if not k.startswith("exo-")} == before      # nothing else touched
    assert (projects / "last_project.txt").read_text() == "someone_else"
    base = _flat(projects / "exo-01-normal_evening")
    for k, v in X.NORMAL_BASE.items():
        assert base[k] == v
    expect = {"normal_evening": set(), "recording_playing": set(), "plate_dark_other_day": set(),
              "osc_off": {"osc_enabled"}, "mask_hides_dancer": {"exclusion_manual_add"}, "roi_too_small": {"roi_h"},
              "max_dancers_low": {"max_dancers"}, "wrong_model": {"model", "yolo_shape"},
              "enhancement_off": {"enhance_enabled"}, "no_plate": set(), "plate_other_crop": set(),
              "plate_other_exposure": {"ids_exposure_us"}, "plate_other_day_same_light": set()}
    for e in X.PLAN:
        d = projects / e.name
        m = json.loads((d / X.MARKER).read_text())
        assert m["builder"] == X.BUILDER and m["complete"] and m["pointer_before"] == "someone_else"
        configs = config_store.list_config_files(str(d))                 # the app sees one save, never the marker
        assert len(configs) == 1 and configs[0].startswith(e.name + "_")
        flat = _flat(d)
        diff = {k for k in set(flat) | set(base) if flat.get(k) != base.get(k)}
        assert diff == expect[e.sid], e.sid
        # the fix sets the planted keys back: the config becomes the base's
        assert json.dumps(X.fixed_config(e, flat, base), sort_keys=True) == json.dumps(base, sort_keys=True)
        text = (d / "EXERCICE.txt").read_text(encoding="utf-8")
        assert f"SITUATIONS_FR.md, la page « {e.sid} »" in text and e.name in text
    assert _flat(projects / "exo-05-mask_hides_dancer")["exclusion_manual_add"][:2] == [[0, 1], [9, 9]]


def test_plates_one_fault_each(projects):
    assert X.main(_args(projects)) == 0
    plate = lambda n: CleanPlate.load(projects / n / "plates" / "latest.npz")  # noqa: E731
    base = plate("exo-01-normal_evening")
    assert base.created[:10] != "2026-10-08" and base.camera["exposure_us"] == pytest.approx(24999.2)
    assert base.camera["gain_db"] == 30.0 and "plate_20261008_213618" in base.source
    assert plate("exo-03-plate_dark_other_day").created == "2026-10-14T10:02:00"
    assert plate("exo-03-plate_dark_other_day").camera == {}                       # as recorded: no stamp
    assert not (projects / "exo-10-no_plate" / "plates" / "latest.npz").exists()
    assert tuple(plate("exo-11-plate_other_crop").frame_size) == (1296, 1776)
    undated = plate("exo-13-plate_other_day_same_light")
    assert undated.created == "2026-10-08T21:36:18" and undated.camera["exposure_us"] == pytest.approx(24999.2)
    assert plate("exo-12-plate_other_exposure").created == base.created


def test_takes_are_a_lossless_cut_in_the_slot_list(projects):
    assert X.main(_args(projects)) == 0
    from core.video_recorder import VideoRecorder
    rec = VideoRecorder(projects_dir=str(projects))
    rec.set_project("exo-04-osc_off")
    s1, s2 = rec.get_slot_info(1), rec.get_slot_info(2)
    assert len(s1.recordings) == 1 and len(s2.recordings) == 1
    cut = Path(s1.recordings[0][1])
    meta = json.loads(Path(str(cut) + ".meta").read_text())
    assert meta["frames"] == 15 and meta["cut"]["frames"] == [10, 25] and meta["camlog"] is None
    assert meta["actual_fps"] == 15.0 and meta["config"]["model"] == "yolo11x-pose"      # the take's, as recorded
    cap = cv2.VideoCapture(str(cut))
    got = []
    while True:
        ok, f = cap.read()
        if not ok:
            break
        got.append(f)
    src = _frames()[10:25]
    assert len(got) == 15 and all(np.array_equal(a, b) for a, b in zip(got, src))
    if os.name != "nt":
        assert cut.stat().st_nlink == 13                                 # one cut, hard-linked into the 13 copies
    rec.close()


def test_refuses_an_existing_target_before_writing(projects):
    (projects / "exo-07-max_dancers_low").mkdir()
    (projects / "exo-07-max_dancers_low" / "mine.txt").write_text("not the builder's")
    before = _tree(projects)
    with pytest.raises(SystemExit, match="already there"):
        X.main(_args(projects))
    assert _tree(projects) == before
    assert not (projects / "exo-01-normal_evening").exists()


def test_refuses_while_the_app_runs(projects, monkeypatch):
    monkeypatch.setattr(X, "running_apps", lambda: ["1234 python src/main.py"])
    with pytest.raises(SystemExit, match="the app runs"):
        X.main(_args(projects))
    assert not (projects / "exo-01-normal_evening").exists()
    assert X.main(_args(projects, "--force", "--only", "osc_off")) == 0
    with pytest.raises(SystemExit, match="the app runs"):
        X.main(["--projects-dir", str(projects), "--clean"])
    assert (projects / "exo-04-osc_off").is_dir()


def test_clean_removes_only_its_folders_and_puts_the_pointer_back(projects):
    assert X.main(_args(projects, "--only", "osc_off", "13")) == 0
    (projects / "exo-99-handmade").mkdir()
    (projects / "exo-99-handmade" / X.MARKER).write_text(json.dumps({"builder": "someone else"}))
    (projects / "last_project.txt").write_text("exo-04-osc_off", encoding="utf-8")    # the app left it there
    before = _tree(projects)
    assert X.main(["--projects-dir", str(projects), "--clean", "--dry-run"]) == 0
    assert _tree(projects) == before
    assert X.main(["--projects-dir", str(projects), "--clean"]) == 0
    assert not (projects / "exo-04-osc_off").exists() and not (projects / "exo-13-plate_other_day_same_light").exists()
    assert (projects / "exo-99-handmade").is_dir() and (projects / SRC).is_dir()
    assert (projects / "someone_else" / "keep.json").is_file()
    assert (projects / "last_project.txt").read_text() == "someone_else"
    assert X.main(["--projects-dir", str(projects), "--clean"]) == 0                  # nothing left: a no-op


def test_blind_names_and_only(projects):
    assert X.main(_args(projects, "--blind", "--only", "02", "plate_dark_other_day")) == 0
    names = sorted(p.name for p in projects.iterdir() if p.name.startswith("exo-"))
    assert names == ["exo-02", "exo-03"]
    with pytest.raises(SystemExit, match="unknown exercise"):
        X.main(_args(projects, "--only", "nope"))


def test_a_missing_plate_names_the_exercise(projects):
    with pytest.raises(SystemExit, match="exo-11-plate_other_crop: no --crop-plate"):
        X.main(_args(projects, "--crop-plate", "none"))
    assert not any(p.name.startswith("exo-") for p in projects.iterdir())


def test_the_running_order_lists_every_exercise_and_its_answer():
    doc = (_REPO / "docs" / "EXERCICES_FR.md").read_text(encoding="utf-8")
    for e in X.PLAN:
        assert e.name in doc, e.name
        assert f"SITUATIONS_FR.md#{e.sid}" in doc, e.sid
