#!/usr/bin/env python3
"""Practice exercises for the technician: copies of a project, each with ONE planted fault (hub walldance#t-066).

Every exercise is a NEW project folder ``exo-NN-<situation id>`` next to the source project: the source's
configuration set as for the show (the « normal base » of the situations catalogue), ONE fault planted in it,
the take to play in slot 1 (a lossless cut of the source take), the empty wall of the same evening in slot 2
(for Calibrate), and a short ``EXERCICE.txt`` in French.  The answers are the pages of the booklet
« Situations » (docs/SITUATIONS_FR.md#<situation id>); the running order is docs/EXERCICES_FR.md.

    python extra/exercises.py --list                       # the exercises, and the folders already built
    python extra/exercises.py --dry-run                    # what a build would write (nothing written)
    python extra/exercises.py                              # build them (the façade of 08/10 by default)
    python extra/exercises.py --clean [--dry-run]          # remove the folders this script built, nothing else

Run it with the app's Python, from the slot whose projects/ you want (on the laptop the DEV slot:
``application\\.venv\\Scripts\\python.exe extra\\exercises.py``).  It needs numpy and OpenCV (the plates, the
cut of the take) and reads the app's own config helpers.

What it never does: write into the source project or any folder it did not create; build over an existing
folder (it refuses before writing anything); write ``projects/last_project.txt`` -- except ``--clean``, which
puts back the value read at build time when the pointer names a folder it removes; run while the app runs
(``--force`` to override).  Each folder it creates carries a marker file (``_wd_exercise.json``); ``--clean``
removes only folders with that marker.

The normal base (CATALOGUE.md of the situations, N1): the take's recorded configuration (the project's latest
save with ``--config-from project``) + model yolo11l-pose @ 1920 x 1056 + the enhancement on + the zone drawn on
the camera's 1260 x 1824 picture + the evening's empty-wall picture stamped with the take's exposure and gain.
That picture is also dated the day of the build, so that only exercise 13 says « from another day »: build the
exercises on the day of the practice session.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

REPO = Path(__file__).resolve().parents[1]
MARKER = "_wd_exercise.json"     # « _ »: the app never lists it as a config (config_store)
BUILDER = "walldance-exercises/1"
PREFIX = "exo"

# The façade of 08/10 (the catalogue's takes): mur2 slot 7 at 60-100 s of the replay's 20 FPS clock, the evening's
# empty wall (mur2 slot 2), the 14/10 daylight plate, the 20:06 plate of the other crop (project jeudi0809_mur).
DEFAULT_SOURCE = "jeudi0809_mur2"
DEFAULT_TAKE = "slot_7_20261008_220951.avi"
DEFAULT_FRAMES = (1200, 2000)
DEFAULT_EMPTY_TAKE = "slot_2_20261008_213650.avi"
DEFAULT_DARK_PLATE = "plate_20261014_100200.npz"
DEFAULT_CROP_PLATE = "jeudi0809_mur/plates/plate_20261008_200617.npz"

# The normal base, on top of the source configuration (flat keys, as config_schema.flatten gives them).
NORMAL_BASE = {"model": "yolo11l-pose", "yolo_shape": "1920x1056", "enhance_enabled": True,
               "roi_source_w": 1260, "roi_source_h": 1824, "fg_enabled": True}

PLATE_FIX = ("STANDBY (prévenir l'opérateur des visuels) ; joue la case 2 (le mur vide) ; « 2 Calibrate » > "
             "« CALIBRATE » (20 à 30 s, le mur vide) ; « Save to project » ; rejoue la case 1 ; RUN.")
SLOTS_FR = ("Prises : case 1 = la façade du 08/10 (deux danseuses, {secs} s, en boucle) ; "
            "case 2 = le mur vide du même soir (pour Calibrate).")


@dataclass(frozen=True)
class Exercise:
    nn: int
    sid: str                         # the situation id (catalogue, booklet anchor)
    minutes: int
    plant: Tuple                     # (kind, value): none | set {k: v} | mask_add [[c, r], ...] | plate <which>
    title: str
    fault: str                       # for Thomas: what is planted
    look: str                        # for Nico: where the screen tells it
    fix: str                         # the booklet's fix, in short
    needs: str = ""                  # a condition of the exercise (the camera plugged in)

    @property
    def name(self) -> str:
        return f"{PREFIX}-{self.nn:02d}-{self.sid}"


# D2's cells at 60-90 s on mur2 7 (grid 10 x 16), the catalogue's mask_hides_dancer.
D2_CELLS = [[c, r] for r in (7, 8, 9, 10) for c in (2, 3, 4)]

PLAN: Tuple[Exercise, ...] = (
    Exercise(1, "normal_evening", 8, ("none", None), "Le soir normal",
             "Aucune : la façade réglée comme pour le spectacle.",
             "Retiens l'écran d'un soir normal : « Dancers: 2 », « ids: D1 live | D2 live », 2 Calibrate « empty "
             "wall: ready ». Un rouge « no point for 3-4 s » qui part seul en 1 à 2 s est normal.",
             "Rien."),
    Exercise(2, "recording_playing", 3, ("none", None), "Une prise joue à la place de la caméra",
             "Aucune dans le projet : la prise de la case 1 joue. Au spectacle, ce serait la faute.",
             "Le bandeau rouge « LECTURE - pas en direct » sur l'image et la ligne orange « a recording is "
             "playing ». Pendant toute la séance ils sont là : on s'exerce sur des prises.",
             "Barre « Recordings » : LIVE. Ici, rejoue ensuite la case 1."),
    Exercise(3, "plate_dark_other_day", 6, ("plate", "dark"), "L'image du mur vide d'un autre jour, plus sombre",
             "L'image du mur vide est celle du 14/10 (de jour, plus sombre), pas celle du soir.",
             "La bande rouge (« empty wall: ... too dark »), la ligne Alerts, « Dancers: 0 ». 2 Calibrate dit "
             "pourtant « empty wall: ready ».", PLATE_FIX),
    Exercise(4, "osc_off", 4, ("set", {"osc_enabled": False}), "OSC coupé : les visuels ne reçoivent rien",
             "OSC est coupé (Advanced > OSC > Enable OSC décoché).",
             "Au spectacle la bande n'est qu'orange (« output: OSC is off ») ; ici l'orange « a recording is "
             "playing » passe devant et OSC n'est plus qu'à la fin : « (+2: output, ...) ». La ligne des ids "
             "finit par « (nothing sent) », « Check readiness » dit « osc: disabled ».",
             "Ctrl+Shift+E ; Advanced > OSC > « Enable OSC » ; Ctrl+Shift+E ; Ctrl+S."),
    Exercise(5, "mask_hides_dancer", 5, ("mask_add", D2_CELLS), "Une danseuse dans une zone masquée",
             "12 cases du masque d'exclusion couvrent l'endroit où danse D2 (en plus des cases du soir).",
             "Rien en rouge ni en orange : seulement « Dancers: 1 » et « D2 lost » dans la ligne des ids.",
             "STANDBY ; 1 Rig > Exclusion Mask > Edit ; enlève les cases où elle danse (garde celles des "
             "objets) ; Edit ; Ctrl+S ; RUN."),
    Exercise(6, "roi_too_small", 5, ("set", {"roi_h": 900}), "La zone (Region of Interest) trop petite",
             "La zone est coupée à 900 px de haut au lieu de 1771 : le bas du mur est hors zone.",
             "Rien en rouge ni en orange : seulement « Dancers: 1 » et « D2 lost » dans la ligne des ids.",
             "STANDBY ; 1 Rig > Region of Interest : redessine-la autour de toute la zone où l'on danse, avec "
             "de la marge ; 2 Calibrate sur le mur vide (case 2) ; « Save to project » ; rejoue la case 1 ; RUN."),
    Exercise(7, "max_dancers_low", 3, ("set", {"max_dancers": 1}), "Max dancers 1 pour deux danseuses",
             "Max dancers = 1 alors que deux danseuses sont sur le mur.",
             "« Dancers: 1 » et la ligne rouge « a body on the wall has had no point ... check Max dancers ».",
             "3 Live > Max dancers : 2 ; Ctrl+S."),
    Exercise(8, "wrong_model", 5, ("set", {"model": "yolo11x-pose", "yolo_imgsz": 1280, "yolo_shape": ""}),
             "Le mauvais modèle pour la façade",
             "Le modèle x @ 1280 au lieu de l @ 1920 x 1056 (celui de la façade).",
             "Presque rien : « Check readiness », ligne « net input » : « this ROI's shape suits yolo_shape "
             "1760x960 » ; plus tard un rouge « no point for 4 s » passe.",
             "STANDBY ; Ctrl+Shift+E ; Advanced > Model : yolo11l-pose, entrée 1920 x 1056 ; Ctrl+S ; RUN."),
    Exercise(9, "enhancement_off", 3, ("set", {"enhance_enabled": False}), "L'amélioration d'image coupée",
             "L'amélioration d'image (Enhancement) est coupée.",
             "La bande rouge « enhancement: OFF, but Calibrate chose ... », alors que les points restent bons ici.",
             "Ctrl+Shift+E ; Advanced > Enhancement > « Enable » ; Ctrl+Shift+E ; Ctrl+S."),
    Exercise(10, "no_plate", 4, ("plate", "none"), "Pas d'image du mur vide",
             "Le projet n'a pas d'image du mur vide (plates/ vide).",
             "La bande orange « empty wall: none », 2 Calibrate « empty wall: none ».", PLATE_FIX),
    Exercise(11, "plate_other_crop", 3, ("plate", "crop"), "L'image du mur vide d'un autre cadrage",
             "L'image du mur vide vient d'un autre cadrage de la caméra (1296 x 1776, projet mur, 08/10 20:06).",
             "La bande rouge « empty wall: from another camera crop », 2 Calibrate « other camera crop ».",
             PLATE_FIX),
    Exercise(12, "plate_other_exposure", 3, ("set", {"ids_exposure_us": 12000.0}),
             "L'image du mur vide prise à une autre exposition",
             "La caméra est réglée à 12 ms ; l'image du mur vide a été prise à 25 ms.",
             "La bande rouge « plate exposure: plate taken at 25.0 ms, the camera is at 12.0 ms ».",
             PLATE_FIX, needs="la caméra branchée (sans caméra, l'app ne connaît pas l'exposition : rien ne "
                              "s'affiche)"),
    Exercise(13, "plate_other_day_same_light", 3, ("plate", "undated"), "L'image du mur vide d'un autre jour",
             "L'image du mur vide est la bonne, mais datée du 08/10 (un autre jour).",
             "La bande reste verte : seule la vérification (« Check readiness ») dit « from another day ».",
             PLATE_FIX),
)
BY_ID = {e.sid: e for e in PLAN}


# ---------------------------------------------------------------------------
# The app's helpers (config schema, config store, the plate)
# ---------------------------------------------------------------------------

def _app_src(repo: Path = REPO) -> None:
    src = str(repo / "application" / "src")
    if src not in sys.path:
        sys.path.insert(0, src)


def _schema():
    _app_src()
    from core import config_schema
    return config_schema


def _store():
    _app_src()
    from core import config_store
    return config_store


def _plate_cls():
    _app_src()
    from core.foreground import CleanPlate
    return CleanPlate


# ---------------------------------------------------------------------------
# Inputs
# ---------------------------------------------------------------------------

@dataclass
class Inputs:
    projects: Path
    source: Path
    take: Path
    frames: Tuple[int, int]
    empty_take: Optional[Path]
    base_plate: Optional[Path]
    dark_plate: Optional[Path]
    crop_plate: Optional[Path]
    config_from: str
    take_meta: Dict = field(default_factory=dict)


def _resolve(projects: Path, source: Path, value: Optional[str], sub: str) -> Optional[Path]:
    """A file named on the command line: an absolute path; a bare name, in the source's ``sub`` folder; a
    relative path with a folder in it, from the projects folder (« jeudi0809_mur/plates/x.npz »)."""
    if not value or value == "none":
        return None
    p = Path(value)
    if p.is_absolute():
        return p
    if len(p.parts) == 1:
        return source / sub / p
    return projects / p


def _plate_before(plates: Path, started_at: str) -> Optional[Path]:
    """The newest plates/plate_<stamp>.npz taken before the take started (the catalogue's « auto »)."""
    stamp = started_at.replace("-", "").replace(":", "").replace("T", "_")[:15]
    best = None
    for p in sorted(plates.glob("plate_*.npz")):
        if p.stem[6:] <= stamp:
            best = p
    return best


def read_inputs(a) -> Inputs:
    projects = Path(a.projects_dir).resolve()
    source = projects / a.source
    if not source.is_dir():
        raise SystemExit(f"exercises: no source project {source}")
    take = _resolve(projects, source, a.take, "recordings")
    if take is None or not take.is_file():
        raise SystemExit(f"exercises: no take {take}")
    meta_path = Path(str(take) + ".meta")
    meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.is_file() else {}
    lo, hi = (int(v) for v in a.frames.split("-"))
    total = int(meta.get("frames") or 0)
    if not 0 <= lo < hi or (total and hi > total):
        raise SystemExit(f"exercises: frames {lo}-{hi} outside the take ({total} frames)")
    empty = _resolve(projects, source, a.empty_take, "recordings")
    if empty is not None and not empty.is_file():
        raise SystemExit(f"exercises: no empty-wall take {empty}")
    base_plate = _resolve(projects, source, a.plate, "plates") if a.plate != "auto" else \
        _plate_before(source / "plates", str(meta.get("started_at") or "9999"))
    if base_plate is None or not base_plate.is_file():
        raise SystemExit(f"exercises: no empty-wall picture for the base ({base_plate})")
    dark = _resolve(projects, source, a.dark_plate, "plates")
    crop = _resolve(projects, source, a.crop_plate, "plates")
    if a.config_from == "take" and not isinstance(meta.get("config"), dict):
        raise SystemExit("exercises: the take's .meta has no config: use --config-from project")
    return Inputs(projects, source, take, (lo, hi), empty, base_plate,
                  dark if dark is not None and dark.is_file() else None,
                  crop if crop is not None and crop.is_file() else None, a.config_from, meta)


# ---------------------------------------------------------------------------
# The base and the plants
# ---------------------------------------------------------------------------

def base_config(inp: Inputs) -> Tuple[Dict, Dict, str, List[str]]:
    """(flat base config, profiles, active profile, the corrections made: « key: old -> new »)."""
    cs = _schema()
    if inp.config_from == "take":
        raw = json.loads(json.dumps(inp.take_meta["config"]))
    else:
        latest = _store().get_latest_config_in_project(str(inp.source))
        if latest is None:
            raise SystemExit(f"exercises: no readable config in {inp.source}")
        raw = json.loads(Path(latest).read_text(encoding="utf-8"))
    raw.pop("_meta", None)
    structured = cs.migrate(raw)
    flat = cs.flatten(structured)
    flat.pop("fg_plate_path", None)          # the app loads plates/latest.npz with the project
    changes = []
    for k, v in NORMAL_BASE.items():
        if flat.get(k) != v:
            changes.append(f"{k}: {flat.get(k)!r} -> {v!r}")
            flat[k] = v
    return flat, structured["profiles"], structured.get("active_profile", cs.DEFAULT_PROFILE), changes


def planted_config(ex: Exercise, flat: Dict) -> Dict:
    out = json.loads(json.dumps(flat))
    kind, value = ex.plant
    if kind == "set":
        out.update(value)
    elif kind == "mask_add":
        cells = [list(c) for c in out.get("exclusion_manual_add") or []]
        for c in value:
            if list(c) not in cells:
                cells.append(list(c))
        out["exclusion_manual_add"] = cells
        out.setdefault("exclusion_grid", [10, 16])
        out.setdefault("exclusion_cells", [])
    return out


def fixed_config(ex: Exercise, flat: Dict, base: Dict) -> Dict:
    """The exercise's config once the booklet's fix is applied (the planted keys back to the base's values):
    for the check, which compares it with the base."""
    out = json.loads(json.dumps(flat))
    kind, value = ex.plant
    keys = list(value) if kind == "set" else (["exclusion_manual_add", "exclusion_grid", "exclusion_cells"]
                                              if kind == "mask_add" else [])
    for k in keys:
        if k in base:
            out[k] = json.loads(json.dumps(base[k]))
        else:
            out.pop(k, None)
    return out


def plate_for(ex: Exercise, inp: Inputs) -> Tuple[Optional[Path], str]:
    """(the picture to install as plates/latest.npz, how): stamped+dated | as-is | none."""
    kind, value = ex.plant
    if kind != "plate":
        return inp.base_plate, "base"
    if value == "dark":
        return inp.dark_plate, "as-is"
    if value == "crop":
        return inp.crop_plate, "as-is"
    if value == "undated":
        return inp.base_plate, "stamped"
    return None, "none"


def take_camera(meta: Dict) -> Tuple[Optional[float], Optional[float]]:
    """(exposure_us, gain_db) the take was recorded at, from its .meta (as tests/replay.take_camera_state)."""
    cam = meta.get("camera") or {}
    nodes = cam.get("nodes") or {}
    exp = nodes.get("ExposureTime")
    gain = cam.get("gain_db")
    return (float(exp) if exp else None), (float(gain) if gain is not None else None)


def write_plate(src: Path, dst: Path, how: str, meta: Dict, now: datetime) -> None:
    """Install ``src`` at ``dst``: « as-is » copies the file; « stamped » adds the take's exposure and gain (as this
    build stamps a picture it takes); « base » also dates it ``now`` (the day of the practice)."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    if how == "as-is":
        shutil.copyfile(src, dst)
        return
    plate = _plate_cls().load(src)
    exp, gain = take_camera(meta)
    plate.camera = dict(plate.camera or {}, exposure_us=exp, gain_db=gain)
    plate.live, plate.live_saved = None, ""
    if how == "base":
        plate.source = f"exercise base: {src.name} taken {plate.created}"
        plate.created = now.strftime("%Y-%m-%dT%H:%M:%S")
    plate.save(dst)


# ---------------------------------------------------------------------------
# The takes
# ---------------------------------------------------------------------------

def _stamp_name(slot: int, started_at: str, offset_s: float, ext: str) -> str:
    try:
        t0 = datetime.fromisoformat(started_at)
    except (TypeError, ValueError):
        t0 = datetime(2000, 1, 1)
    t = t0 + timedelta(seconds=offset_s)
    return f"slot_{slot}_{t:%Y%m%d_%H%M%S}{ext}"


def cut_meta(meta: Dict, take: Path, frames: Tuple[int, int], name: str) -> Dict:
    lo, hi = frames
    fps = float(meta.get("actual_fps") or 20.0)
    out = json.loads(json.dumps(meta))
    out.update(file=name, frames=hi - lo, frames_queued=hi - lo, camlog=None,
               cut={"from": take.name, "frames": [lo, hi], "by": BUILDER})
    if meta.get("started_at"):
        try:
            t = datetime.fromisoformat(meta["started_at"]) + timedelta(seconds=lo / fps)
            out["started_at"] = t.isoformat(timespec="milliseconds")
        except ValueError:
            pass
    return out


def cut_take(src: Path, dst: Path, frames: Tuple[int, int]) -> int:
    """Frames [lo, hi) of ``src`` into ``dst`` (FFV1, lossless: the frames decode as in the source); the seek is
    the replay tools' own (CAP_PROP_POS_FRAMES).  Returns the frames written."""
    import cv2
    lo, hi = frames
    cap = cv2.VideoCapture(str(src))
    if not cap.isOpened():
        raise SystemExit(f"exercises: cannot open {src}")
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    cap.set(cv2.CAP_PROP_POS_FRAMES, lo)
    tmp = dst.with_name("." + dst.stem + ".part" + dst.suffix)       # « .slot_... »: not in the slot list
    writer = None
    n = 0
    try:
        for _ in range(hi - lo):
            ok, frame = cap.read()
            if not ok:
                break
            if writer is None:
                h, w = frame.shape[:2]
                writer = cv2.VideoWriter(str(tmp), cv2.VideoWriter_fourcc(*"FFV1"), fps, (w, h))
                if not writer.isOpened():
                    raise SystemExit("exercises: OpenCV cannot write FFV1 here")
            writer.write(frame)
            n += 1
    finally:
        cap.release()
        if writer is not None:
            writer.release()
    if n != hi - lo:
        tmp.unlink(missing_ok=True)
        raise SystemExit(f"exercises: the take gave {n} of {hi - lo} frames")
    os.replace(tmp, dst)
    return n


def place(src: Path, dst: Path, copy: bool) -> str:
    """``dst`` as a hard link to ``src`` (same disk: no space used), or a copy with ``--copy``."""
    if not copy:
        try:
            os.link(src, dst)
            return "link"
        except OSError as e:
            raise SystemExit(f"exercises: cannot hard-link {dst.name} ({e}); pass --copy to copy instead")
    shutil.copyfile(src, dst)
    return "copy"


# ---------------------------------------------------------------------------
# Guards
# ---------------------------------------------------------------------------

def running_apps() -> List[str]:
    """The WallDance app processes running on this machine (main.py), best effort."""
    rows: List[str] = []
    if os.name == "nt":
        q = ("Get-CimInstance Win32_Process | Where-Object { $_.ProcessId -ne $PID -and $_.CommandLine -and "
             "$_.CommandLine -like '*main.py*' } | ForEach-Object { '{0} {1}' -f $_.ProcessId, $_.CommandLine }")
        try:
            r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", q],
                               capture_output=True, text=True, timeout=60)
            rows = [ln.strip() for ln in r.stdout.splitlines() if ln.strip()]
        except (OSError, subprocess.SubprocessError):
            return []
    else:
        for d in Path("/proc").glob("[0-9]*"):
            try:
                cl = (d / "cmdline").read_bytes().replace(b"\0", b" ").decode(errors="replace")
            except OSError:
                continue
            if "src/main.py" in cl and int(d.name) != os.getpid():
                rows.append(f"{d.name} {cl.strip()}")
    return rows


def read_marker(folder: Path) -> Optional[Dict]:
    try:
        m = json.loads((folder / MARKER).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return m if isinstance(m, dict) and m.get("builder") == BUILDER else None


def built_folders(projects: Path) -> List[Tuple[Path, Dict]]:
    out = []
    if projects.is_dir():
        for d in sorted(projects.iterdir()):
            if d.is_dir() and not d.is_symlink():
                m = read_marker(d)
                if m is not None:
                    out.append((d, m))
    return out


def read_pointer(projects: Path) -> Optional[str]:
    try:
        return (projects / "last_project.txt").read_text(encoding="utf-8")
    except OSError:
        return None


# ---------------------------------------------------------------------------
# Build
# ---------------------------------------------------------------------------

def exercise_text(ex: Exercise, slot1: str, slot2: Optional[str], secs: int) -> str:
    lines = [f"Exercice {ex.nn:02d} - {ex.title}",
             f"Projet : {ex.name} (une copie de la façade du 08/10 avec UNE faute plantée)", "",
             f"Pour Thomas - la faute plantée : {ex.fault}"]
    if ex.needs:
        lines.append(f"Il faut : {ex.needs}.")
    lines += ["", "Pour Nico :",
              "1. Ouvre ce projet, puis joue la case 1 (barre « Recordings »).",
              "2. Lis l'écran : la bande du haut, « Dancers: », la ligne des ids, 2 Calibrate, « Check readiness ».",
              "3. Dis ce qui ne va pas et ce que ça coûte au spectacle, puis répare.",
              "4. Rejoue la case 1 et vérifie que l'écran est revenu à celui d'un soir normal.", "",
              f"Où l'écran le dit : {ex.look}", f"La réparation : {ex.fix}", "",
              SLOTS_FR.format(secs=secs) if slot2 else
              f"Prise : case 1 = la façade du 08/10 (deux danseuses, {secs} s, en boucle).",
              f"  case 1 : recordings/{slot1}" + (f" ; case 2 : recordings/{slot2}" if slot2 else ""),
              "Pendant l'exercice, la ligne orange « a recording is playing » et le bandeau rouge « LECTURE - pas "
              "en direct » sont normaux : on joue une prise.",
              f"La réponse : docs/SITUATIONS_FR.md, la page « {ex.sid} ». L'ordre de la séance : docs/EXERCICES_FR.md.",
              "", "Ce dossier est un exercice : il s'efface après la séance (extra/exercises.py --clean)."]
    return "\n".join(lines) + "\n"


def build(a) -> int:
    inp = read_inputs(a)
    chosen = [e for e in PLAN if not a.only or e.sid in a.only or f"{e.nn:02d}" in a.only]
    if a.only:
        unknown = [s for s in a.only if s not in BY_ID and not any(s == f"{e.nn:02d}" for e in PLAN)]
        if unknown:
            raise SystemExit(f"exercises: unknown exercise(s) {unknown} (see --list)")
    missing = []
    for e in chosen:
        kind, value = e.plant
        if kind == "plate" and value in ("dark", "crop") and plate_for(e, inp)[0] is None:
            missing.append(f"{e.name}: no {'--dark-plate' if value == 'dark' else '--crop-plate'} picture")
    if missing:
        raise SystemExit("exercises: " + "; ".join(missing) + " (give the file, or leave it out with --only)")
    names = {e.sid: (f"{PREFIX}-{e.nn:02d}" if a.blind else e.name) for e in chosen}
    targets = [inp.projects / n for n in names.values()]
    taken = [str(t) for t in targets if t.exists() or t.is_symlink()]
    if taken:
        raise SystemExit("exercises: refused, already there: " + ", ".join(taken) + " (--clean removes ours)")
    apps = [] if a.force else running_apps()
    if apps:
        raise SystemExit("exercises: refused, the app runs: " + " | ".join(apps)[:300] + " (--force to override)")

    flat, profiles, active, changes = base_config(inp)
    cs, store = _schema(), _store()
    base_warns = set(cs.validate_flat(json.loads(json.dumps(flat)))[1])     # the source's own: not ours to fix
    for e in chosen:
        _, warns = cs.validate_flat(planted_config(e, flat))
        if set(warns) - base_warns:
            raise SystemExit(f"exercises: {e.name}: the plant makes the app warn on load: "
                             f"{sorted(set(warns) - base_warns)}")
    lo, hi = inp.frames
    fps = float(inp.take_meta.get("actual_fps") or 20.0)
    slot1 = _stamp_name(1, str(inp.take_meta.get("started_at") or ""), lo / fps, inp.take.suffix)
    slot2 = re.sub(r"^slot_\d+_", "slot_2_", inp.empty_take.name) if inp.empty_take else None
    if slot2 and not slot2.startswith("slot_2_"):
        slot2 = "slot_2_" + slot2
    secs = int(round((hi - lo) / fps))
    per_frame = inp.take.stat().st_size / max(1, int(inp.take_meta.get("frames") or 1))
    need = int(per_frame * (hi - lo) * 1.1) + (inp.empty_take.stat().st_size if inp.empty_take else 0)
    if a.copy:
        need *= len(chosen)
    free = shutil.disk_usage(inp.projects).free
    pointer = read_pointer(inp.projects)
    print(f"[exercises] source {inp.source.name}, take {inp.take.name} frames {lo}-{hi} (~{secs} s) -> slot 1 "
          f"{slot1}; empty wall -> slot 2 {slot2}; base plate {inp.base_plate.name}; config from the "
          f"{inp.config_from}")
    print(f"[exercises] normal base: {'; '.join(changes) if changes else 'nothing to correct'}")
    print(f"[exercises] disk: ~{need / 1e9:.2f} GB needed ({'copies' if a.copy else 'hard links'}), "
          f"{free / 1e9:.1f} GB free; pointer last_project.txt = {pointer!r} (never written by a build)")
    for e in chosen:
        print(f"  {names[e.sid]:<34} {e.minutes:>2} min  plant {plant_text(e)}")
    if need > free:
        raise SystemExit("exercises: not enough free disk")
    if a.dry_run:
        print("[exercises] dry run: nothing written")
        return 0

    now = datetime.now()
    first_cut: Optional[Path] = None
    first_empty: Optional[Path] = None
    for e in chosen:
        target = inp.projects / names[e.sid]
        target.mkdir()
        marker = {"builder": BUILDER, "id": e.sid, "nn": e.nn, "name": names[e.sid], "complete": False,
                  "built_at": now.isoformat(timespec="seconds"), "source": inp.source.name,
                  "take": inp.take.name, "frames": [lo, hi], "empty_take": inp.empty_take.name if inp.empty_take
                  else None, "plant": plant_text(e), "pointer_before": pointer}
        store.atomic_write_json(str(target / MARKER), marker)       # first: a half-built folder is cleanable
        (target / "recordings").mkdir()
        (target / "plates").mkdir()
        cfg = planted_config(e, flat)
        payload = cs.structure(cfg, profiles, active)
        stamp = now.strftime("%Y%m%d_%H%M%S")
        fname = f"{names[e.sid]}_{stamp}.json"
        payload["_meta"] = {"project": names[e.sid], "saved_at": now.isoformat(), "filename": fname,
                            "exercise": {"id": e.sid, "builder": BUILDER}}
        store.atomic_write_json(str(target / fname), payload)
        src_plate, how = plate_for(e, inp)
        if src_plate is not None:
            write_plate(src_plate, target / "plates" / "latest.npz", how, inp.take_meta, now)
        rec = target / "recordings"
        if first_cut is None:
            n = cut_take(inp.take, rec / slot1, (lo, hi))
            first_cut, how1 = rec / slot1, f"cut {n} frames"
        else:
            how1 = place(first_cut, rec / slot1, a.copy)
        store.atomic_write_json(str(rec / (slot1 + ".meta")), cut_meta(inp.take_meta, inp.take, (lo, hi), slot1))
        how2 = "-"
        if inp.empty_take is not None:
            if first_empty is None:
                shutil.copyfile(inp.empty_take, rec / slot2)
                first_empty, how2 = rec / slot2, "copy"
            else:
                how2 = place(first_empty, rec / slot2, a.copy)
            em = Path(str(inp.empty_take) + ".meta")
            if em.is_file():
                m = json.loads(em.read_text(encoding="utf-8"))
                m.update(file=slot2, camlog=None)
                store.atomic_write_json(str(rec / (slot2 + ".meta")), m)
        (target / "EXERCICE.txt").write_text(exercise_text(e, slot1, slot2, secs), encoding="utf-8")
        marker["complete"] = True
        store.atomic_write_json(str(target / MARKER), marker)
        print(f"[exercises] built {names[e.sid]}: config {fname}, plate {how}, slot 1 {how1}, slot 2 {how2}")
    print(f"[exercises] {len(chosen)} exercise(s) built in {inp.projects}")
    return 0


def plant_text(e: Exercise) -> str:
    kind, value = e.plant
    if kind == "none":
        return "none"
    if kind == "set":
        return ", ".join(f"{k}={v!r}" for k, v in value.items())
    if kind == "mask_add":
        return f"exclusion_manual_add += {len(value)} cells " + ";".join(f"{c},{r}" for c, r in value)
    return {"dark": "plates/latest.npz = the --dark-plate picture", "crop": "plates/latest.npz = the --crop-plate "
            "picture", "none": "no plates/latest.npz", "undated": "plates/latest.npz = the base picture, its own "
            "date kept"}[value]


# ---------------------------------------------------------------------------
# List / clean
# ---------------------------------------------------------------------------

def do_list(a) -> int:
    projects = Path(a.projects_dir).resolve()
    print(f"{'exercise':<34} {'min':>3}  plant  (answer: docs/SITUATIONS_FR.md#<id>)")
    for e in PLAN:
        print(f"  {e.name:<32} {e.minutes:>3}  {plant_text(e)}" + (f"  [needs {e.needs.split(' (')[0]}]"
                                                                  if e.needs else ""))
    print(f"  total {sum(e.minutes for e in PLAN)} min")
    built = built_folders(projects)
    print(f"built in {projects}: " + (", ".join(f"{d.name}{'' if m.get('complete') else ' (incomplete)'}"
                                           for d, m in built) if built else "none"))
    return 0


def clean(a) -> int:
    projects = Path(a.projects_dir).resolve()
    built = built_folders(projects)
    if not built:
        print(f"[exercises] nothing to clean in {projects}")
        return 0
    apps = [] if a.force else running_apps()
    if apps:
        raise SystemExit("exercises: refused, the app runs: " + " | ".join(apps)[:300] + " (--force to override)")
    pointer = read_pointer(projects)
    names = {d.name for d, _ in built}
    before = next((m.get("pointer_before") for _, m in built if m.get("pointer_before") is not None), None)
    for d, _m in built:
        print(f"[exercises] {'would remove' if a.dry_run else 'remove'} {d}")
        if not a.dry_run:
            shutil.rmtree(d)
    if pointer is not None and pointer.strip() in names:
        if before is not None and before.strip() and (projects / before.strip()).is_dir():
            print(f"[exercises] last_project.txt names {pointer.strip()!r}: "
                  f"{'would put' if a.dry_run else 'put'} back {before!r} (its value at build time)")
            if not a.dry_run:
                _store().atomic_write_text(str(projects / "last_project.txt"), before)
        else:
            print(f"[exercises] last_project.txt names {pointer.strip()!r} and its value before the build is "
                  "unknown: left as it is (the app shows its project picker)")
    return 0


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--projects-dir", default=str(REPO / "projects"), help="the projects folder (default: this "
                    "slot's projects/, as the app's)")
    ap.add_argument("--source", default=DEFAULT_SOURCE, help="the project the exercises copy")
    ap.add_argument("--take", default=DEFAULT_TAKE, help="the take to play (in the source's recordings/, or a path)")
    ap.add_argument("--frames", default="%d-%d" % DEFAULT_FRAMES,
                    help="the frames of the take to cut, lo-hi (default: the catalogue's 60-100 s at its 20 FPS)")
    ap.add_argument("--empty-take", default=DEFAULT_EMPTY_TAKE, help="the empty wall of the evening, for "
                    "Calibrate (slot 2); 'none' for none")
    ap.add_argument("--plate", default="auto", help="the base's empty-wall picture (default: the source's newest "
                    "plates/plate_*.npz taken before the take)")
    ap.add_argument("--dark-plate", default=DEFAULT_DARK_PLATE, help="another day's darker picture (exercise 3)")
    ap.add_argument("--crop-plate", default=DEFAULT_CROP_PLATE, help="a picture of another crop (exercise 11)")
    ap.add_argument("--config-from", choices=("take", "project"), default="take",
                    help="the configuration recorded with the take (default), or the project's latest save")
    ap.add_argument("--only", nargs="+", default=[], help="these exercises only (ids or numbers)")
    ap.add_argument("--blind", action="store_true", help="name the folders exo-NN only (the fault not named)")
    ap.add_argument("--copy", action="store_true", help="copy the takes instead of hard links (~1 GB each)")
    ap.add_argument("--list", action="store_true", help="list the exercises and the folders already built")
    ap.add_argument("--clean", action="store_true", help="remove the folders this script built (marker file)")
    ap.add_argument("--dry-run", action="store_true", help="say what would be done, write nothing")
    ap.add_argument("--force", action="store_true", help="build or clean although the app runs")
    a = ap.parse_args(argv)
    if a.list:
        return do_list(a)
    if a.clean:
        return clean(a)
    return build(a)


if __name__ == "__main__":
    sys.exit(main())
