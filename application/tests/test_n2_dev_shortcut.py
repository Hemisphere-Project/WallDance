"""extra/windows/make_dev_shortcut.py — the desktop icon « WallDance (répétition) » for the DEV slot (N2).

The .lnk itself needs Windows (WScript.Shell); here: the paths it derives, its refusals, the cmd.exe line and the
PowerShell it would run, against a fake DEV slot and a fake desktop folder.
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[2]


def _load():
    spec = importlib.util.spec_from_file_location("make_dev_shortcut",
                                                  _REPO / "extra" / "windows" / "make_dev_shortcut.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["make_dev_shortcut"] = mod
    spec.loader.exec_module(mod)
    return mod


S = _load()


@pytest.fixture
def slot(tmp_path):
    live = tmp_path / "WallDance" / "WallDance"
    dev = tmp_path / "WallDance" / "WallDance-dev"
    for root in (live, dev):
        (root / "extra" / "windows").mkdir(parents=True)
        (root / "run.bat").write_text("@echo off\n")
    (dev / "DEPLOYED.json").write_text('{"ref": "cordee-r2"}')
    (dev / "extra" / "windows" / "walldance_dev.ico").write_bytes(b"\0\0\1\0")
    desk = tmp_path / "Desktop"
    desk.mkdir()
    (desk / "WallDance.lnk").write_bytes(b"the launcher's shortcut")
    return live, dev, desk


def test_the_dev_slot_is_found_from_either_tree(slot):
    live, dev, _ = slot
    assert S.dev_root_for(dev) == dev
    assert S.dev_root_for(live) == dev


def test_the_cmd_line_is_wdslots_quoting():
    assert S.shortcut_arguments(r"C:\WallDance\WallDance-dev") == \
        r'/c set "WD_SLOT=dev"&& cd /d "C:\WallDance\WallDance-dev" && call run.bat || pause'
    assert not S.shortcut_arguments("C:/WallDance/WallDance-dev")[3:].startswith('"')     # cmd keeps the quotes
    with pytest.raises(SystemExit):
        S.shortcut_arguments('C:\\a"b')


def test_plan_names_the_new_shortcut_and_leaves_the_old(slot):
    _live, dev, desk = slot
    plan = S.make_plan(dev, str(desk))
    assert plan.lnk.endswith("WallDance (répétition).lnk")
    assert plan.icon.endswith(r"extra\windows\walldance_dev.ico")
    assert plan.working_dir == plan.dev_root and plan.target.lower().endswith("cmd.exe")
    assert plan.existing.endswith("WallDance.lnk")
    ps = S.ps_create(plan)
    assert "WindowStyle=7" in ps and "walldance_dev.ico,0" in ps and "$s.Save()" in ps
    assert "WallDance.lnk'" not in ps                                   # the existing one is never written
    assert S.problems(dev, desk, desk / "WallDance (répétition).lnk", False, S.NAME) == []


def test_dry_run_and_whatif_write_nothing(slot, capsys):
    _live, dev, desk = slot
    before = sorted((p.name, p.read_bytes()) for p in desk.iterdir())
    for flag in ("--dry-run", "-WhatIf"):
        assert S.main([flag, "--dev-root", str(dev), "--desktop", str(desk)]) == 0
    out = capsys.readouterr().out
    assert "nothing written" in out and "CreateShortcut(" in out and "(left as it is)" in out
    assert sorted((p.name, p.read_bytes()) for p in desk.iterdir()) == before


def test_refusals(slot, capsys, monkeypatch):
    live, dev, desk = slot
    (desk / "WallDance (répétition).lnk").write_bytes(b"ours, from before")
    assert S.main(["--dry-run", "--dev-root", str(dev), "--desktop", str(desk)]) == 1
    assert "already on the desktop" in capsys.readouterr().out
    with pytest.raises(SystemExit, match="refused"):
        S.main(["--dev-root", str(live), "--desktop", str(desk), "--replace"])      # LIVE is not a DEV slot
    with pytest.raises(SystemExit, match="never replaced"):
        S.main(["--dev-root", str(dev), "--desktop", str(desk), "--name", "WallDance"])
    monkeypatch.setattr(S, "on_windows", lambda: False)       # not S.os.name: on Windows a faked « posix » breaks pathlib
    with pytest.raises(SystemExit, match="needs Windows"):
        S.main(["--dev-root", str(dev), "--desktop", str(desk), "--replace"])
    assert (desk / "WallDance.lnk").read_bytes() == b"the launcher's shortcut"


def test_quotes_in_paths_are_doubled_for_powershell(slot):
    _live, dev, _desk = slot
    plan = S.make_plan(dev, r"C:\Users\l'op\Desktop")
    assert r"CreateShortcut('C:\Users\l''op\Desktop\WallDance (répétition).lnk')" in S.ps_create(plan)


def test_the_icon_is_a_real_icon():
    from PIL import Image
    im = Image.open(_REPO / "extra" / "windows" / "walldance_dev.ico")
    assert {(16, 16), (32, 32), (48, 48), (256, 256)} <= set(im.info["sizes"])
