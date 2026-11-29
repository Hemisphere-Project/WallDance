#!/usr/bin/env python3
"""A desktop shortcut « WallDance (répétition) » for the laptop's DEV slot, next to the existing « WallDance »
(hub walldance#t-066, N2).

The existing shortcut (launcher/install_manager.py) opens WallDanceLauncher.exe, which updates and runs the LIVE
slot; it is never changed here.  The new one runs the DEV slot's run.bat (extra/wdslot.py: the DEV slot is the
plain tree ``<launcher dir>\\WallDance-dev`` with a DEPLOYED.json) with WD_SLOT=dev, as ``wdremote slot run --slot
dev`` does, minus its remote-control switches; its icon is extra/windows/walldance_dev.ico (the app's icon in
orange with an « R »).

    python extra\\windows\\make_dev_shortcut.py --dry-run     # what it would create (also: -WhatIf)
    python extra\\windows\\make_dev_shortcut.py               # create it
    python extra\\windows\\make_dev_shortcut.py --replace     # re-create OUR shortcut (never WallDance.lnk)

Run from either slot: from the DEV slot it points at that tree; from the LIVE checkout at ``<it>-dev``
(``--dev-root`` to name it).  The desktop is the logged-on user's (``[Environment]::GetFolderPath('Desktop')``,
OneDrive-redirected or not); ``--desktop`` names another folder (tests, a dry run elsewhere).  The .lnk is written
by PowerShell's WScript.Shell, so creating it needs Windows; everything else (the paths, the checks, the script it
would run) works anywhere.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path, PureWindowsPath
from typing import List, Optional, Sequence

REPO = Path(__file__).resolve().parents[2]
NAME = "WallDance (répétition)"
EXISTING = "WallDance.lnk"
DESCRIPTION = "WallDance - version de répétition (DEV)"
ICON = "extra/windows/walldance_dev.ico"
WINDOW_MINIMIZED = 7


@dataclass
class Plan:
    dev_root: str
    desktop: str
    lnk: str
    target: str
    arguments: str
    working_dir: str
    icon: str
    existing: Optional[str]


def dev_root_for(repo: Path) -> Path:
    """The DEV slot: this tree when it is one (DEPLOYED.json, written by wdslot), else ``<this tree>-dev``."""
    if (repo / "DEPLOYED.json").is_file():
        return repo
    return repo.with_name(repo.name + "-dev")


def _win(p) -> str:
    return str(PureWindowsPath(str(p).replace("/", "\\")))


def shortcut_arguments(dev_root: str) -> str:
    """cmd.exe's arguments: the slot's run.bat with WD_SLOT=dev, as wdslot.windows_launch_script quotes it (the
    text after /c does not start with a quote: cmd keeps every quote).  ``|| pause`` keeps the window open on a
    failure (uv or the venv missing), so the message can be read."""
    root = _win(dev_root)
    if '"' in root or "%" in root:
        raise SystemExit(f"make_dev_shortcut: cannot quote the path {root!r} for cmd.exe")
    return f'/c set "WD_SLOT=dev"&& cd /d "{root}" && call run.bat || pause'


def ps_quote(s: str) -> str:
    return "'" + s.replace("'", "''") + "'"


def ps_create(plan: Plan) -> str:
    """The PowerShell that writes the .lnk (WScript.Shell, as winshell does for the launcher's), then reads it back."""
    return ("$ErrorActionPreference='Stop';"
            "$w=New-Object -ComObject WScript.Shell;"
            f"$s=$w.CreateShortcut({ps_quote(plan.lnk)});"
            f"$s.TargetPath={ps_quote(plan.target)};"
            f"$s.Arguments={ps_quote(plan.arguments)};"
            f"$s.WorkingDirectory={ps_quote(plan.working_dir)};"
            f"$s.IconLocation={ps_quote(plan.icon + ',0')};"
            f"$s.WindowStyle={WINDOW_MINIMIZED};"
            f"$s.Description={ps_quote(DESCRIPTION)};"
            "$s.Save();"
            f"$r=$w.CreateShortcut({ps_quote(plan.lnk)});"
            "Write-Output ('saved: ' + $r.FullName);"
            "Write-Output ('target: ' + $r.TargetPath + ' ' + $r.Arguments);"
            "Write-Output ('icon: ' + $r.IconLocation)")


def run_ps(script: str, timeout: float = 60) -> subprocess.CompletedProcess:
    script = "[Console]::OutputEncoding=[System.Text.Encoding]::UTF8;" + script     # « é » read back intact
    enc = base64.b64encode(script.encode("utf-16-le")).decode()
    return subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-EncodedCommand", enc],
                          capture_output=True, timeout=timeout)


def on_windows() -> bool:
    """One place for the platform test, so a test can stand in for it without faking os.name (which breaks pathlib on Windows)."""
    return os.name == "nt"


def user_desktop() -> str:
    if not on_windows():
        raise SystemExit("make_dev_shortcut: not on Windows: give --desktop <folder>")
    r = run_ps("[Environment]::GetFolderPath('Desktop')")
    out = (r.stdout or b"").decode("utf-8", "replace").strip()
    if r.returncode != 0 or not out:
        raise SystemExit(f"make_dev_shortcut: no desktop folder ({(r.stderr or b'').decode(errors='replace')[:200]})")
    return out


def comspec() -> str:
    return os.environ.get("ComSpec") or r"C:\Windows\System32\cmd.exe"


def make_plan(dev_root: Path, desktop: str, name: str = NAME) -> Plan:
    icon = dev_root / ICON
    if not icon.is_file():
        icon = dev_root / "launcher" / "icon.ico"
    desk = Path(desktop)
    existing = desk / EXISTING
    return Plan(dev_root=_win(dev_root), desktop=_win(desk), lnk=_win(desk / f"{name}.lnk"),
                target=_win(comspec()), arguments=shortcut_arguments(str(dev_root)), working_dir=_win(dev_root),
                icon=_win(icon), existing=_win(existing) if existing.is_file() else None)


def problems(dev_root: Path, desktop: Path, lnk: Path, replace: bool, name: str) -> List[str]:
    out = []
    if not (dev_root / "run.bat").is_file():
        out.append(f"no run.bat in {dev_root}: not a WallDance tree")
    if not (dev_root / "DEPLOYED.json").is_file():
        out.append(f"no DEPLOYED.json in {dev_root}: not a DEV slot (wdremote deploy writes it)")
    if not desktop.is_dir():
        out.append(f"no desktop folder {desktop}")
    if f"{name}.lnk".lower() == EXISTING.lower():
        out.append(f"{EXISTING} is the existing shortcut: never replaced here")
    if lnk.exists() and not replace:
        out.append(f"{lnk.name} is already on the desktop (--replace re-creates it)")
    return out


def _digest(p: Optional[str]) -> Optional[str]:
    try:
        return hashlib.sha256(Path(p).read_bytes()).hexdigest() if p else None
    except OSError:
        return None


def main(argv: Optional[Sequence[str]] = None) -> int:
    argv = ["--dry-run" if a.lower() == "-whatif" else a for a in (sys.argv[1:] if argv is None else argv)]
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--dev-root", default=None, help="the DEV slot (default: this tree if it is one, else <it>-dev)")
    ap.add_argument("--desktop", default=None, help="the folder for the shortcut (default: the user's desktop)")
    ap.add_argument("--name", default=NAME)
    ap.add_argument("--replace", action="store_true", help="re-create our shortcut if it is there")
    ap.add_argument("--dry-run", action="store_true", help="say what it would do (also -WhatIf); write nothing")
    a = ap.parse_args(argv)
    dev_root = Path(a.dev_root) if a.dev_root else dev_root_for(REPO)
    desktop = a.desktop or user_desktop()
    plan = make_plan(dev_root, desktop, a.name)
    print(f"[shortcut] DEV slot: {plan.dev_root}")
    print(f"[shortcut] new:      {plan.lnk}")
    print(f"[shortcut]   runs    {plan.target} {plan.arguments}")
    print(f"[shortcut]   in      {plan.working_dir}, icon {plan.icon}, window minimised")
    print(f"[shortcut] existing: {plan.existing or EXISTING + ' not found on this desktop'} (left as it is)")
    bad = problems(dev_root, Path(desktop), Path(desktop) / f"{a.name}.lnk", a.replace, a.name)
    if a.dry_run:
        for b in bad:
            print(f"[shortcut] would refuse: {b}")
        print("[shortcut] dry run (-WhatIf): nothing written; the PowerShell it would run:")
        print(ps_create(plan))
        return 1 if bad else 0
    if bad:
        raise SystemExit("make_dev_shortcut: refused: " + "; ".join(bad))
    if not on_windows():
        raise SystemExit("make_dev_shortcut: creating a .lnk needs Windows (--dry-run works anywhere)")
    before = _digest(plan.existing)
    r = run_ps(ps_create(plan))
    print((r.stdout or b"").decode("utf-8", "replace").strip())
    if r.returncode != 0:
        raise SystemExit("make_dev_shortcut: PowerShell failed: " + (r.stderr or b"").decode("utf-8", "replace")[:400])
    if _digest(plan.existing) != before:
        raise SystemExit(f"make_dev_shortcut: {EXISTING} CHANGED -- it must not: look at it")
    print(f"[shortcut] done; {EXISTING} unchanged" if plan.existing else "[shortcut] done")
    return 0


if __name__ == "__main__":
    sys.exit(main())
