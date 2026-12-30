#!/usr/bin/env python3
"""Pre-label a take for ``score_emitted`` and draw contact sheets for the spot check (Plan Cordée rev 2, B2 ③).

Every ``--every`` frames (default: about 300 labelled frames per take), a dancer is pre-labelled where a
detection is **sure** (confidence >= 0.5) **and** stands on foreground (at least 30 % of its box differs from
the empty-wall plate). A sure box on the bare wall is a ghost and is dropped; a dancer the detector misses gets
no label. That is why it is a PRE-label: Thomas spot-checks the contact sheets, adds, moves or removes labels in
the CSV, and only then does the take score.

The label point is the box centre. Names (A, B, ...) are chained from one labelled frame to the next by the
nearest label within ``--link`` x H (default 1 H); anything else starts a new name. A label is on the wall
when it falls inside ``--wall`` (a polygon ``x,y;x,y;...``), or always when no wall is given.

Detections come from a replay timeline's ``low`` boxes (``[x0, y0, x1, y1, conf, ...]`` per frame, no GPU), or
from a YOLO model run here (``--model``, needs ultralytics). Frames, plate and boxes must share the stream's
pixel frame: ``--rotate`` turns the video and the plate into it.

  prelabel.py VIDEO --plate P.npz --h 240 --n 2 (--dets TIMELINE.jsonl | --model yolo11x-pose.pt) \
              [--every K] [--rotate 90] [--wall ...] --out DIR
      -> DIR/<stem>.labels.csv, DIR/contact_<stem>_<k>.png (+ .json: the frame under each tile)
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import score_emitted as se  # noqa: E402

CONF_MIN = 0.5
FG_MIN = 0.3        # share of a box's pixels on foreground
FG_K = 4.0          # foreground: |frame - plate| > max(FG_K x the plate's noise, FG_DN)
FG_DN = 6.0
LINK_H = 1.0
TARGET_LABELS = 300

Box = Tuple[float, float, float, float, float]       # x0, y0, x1, y1, conf


# ── foreground ───────────────────────────────────────────────────────────────

def foreground(gray: np.ndarray, plate: np.ndarray, sigma: float, ds: int) -> np.ndarray:
    """A full-size boolean mask: where the frame differs from the empty-wall plate. The frame is downscaled to
    the plate (``ds``) and brought to its level by the ratio of medians (a gain or exposure step between the
    plate and the take), then compared with the plate's noise."""
    import cv2
    h, w = gray.shape[:2]
    small = cv2.resize(gray.astype(np.float32), (plate.shape[1], plate.shape[0]), interpolation=cv2.INTER_AREA)
    pm, fm = float(np.median(plate)), float(np.median(small))
    if pm > 1.0 and fm > 1.0:
        small = small * (pm / fm)
    m = np.abs(small - plate) > max(FG_K * sigma, FG_DN)
    return cv2.resize(m.astype(np.uint8), (w, h), interpolation=cv2.INTER_NEAREST).astype(bool)


def fg_share(mask: np.ndarray, box: Sequence[float]) -> float:
    h, w = mask.shape[:2]
    x0, y0 = max(0, int(box[0])), max(0, int(box[1]))
    x1, y1 = min(w, int(math.ceil(box[2]))), min(h, int(math.ceil(box[3])))
    if x1 <= x0 or y1 <= y0:
        return 0.0
    return float(mask[y0:y1, x0:x1].mean())


def sure_points(boxes: Iterable[Box], mask: np.ndarray, conf_min=CONF_MIN, fg_min=FG_MIN) -> List[Tuple[float, float]]:
    """The box centres a pre-label keeps: sure, and on foreground."""
    out = []
    for b in boxes:
        if b[4] >= conf_min and fg_share(mask, b) >= fg_min:
            out.append(((b[0] + b[2]) / 2.0, (b[1] + b[3]) / 2.0))
    return out


# ── naming ───────────────────────────────────────────────────────────────────

def _name(i: int) -> str:
    s = ""
    i += 1
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


class Namer:
    """Chains pre-labels across labelled frames: the nearest previous label within ``link`` px keeps its name."""

    def __init__(self, link: float):
        self.link = link
        self.last: Dict[str, Tuple[float, float]] = {}
        self.count = 0

    def __call__(self, pts: Sequence[Tuple[float, float]]) -> List[str]:
        names: List[Optional[str]] = [None] * len(pts)
        pairs = sorted((math.hypot(p[0] - q[0], p[1] - q[1]), i, n)
                       for i, p in enumerate(pts) for n, q in self.last.items())
        used = set()
        for dist, i, n in pairs:
            if dist > self.link or names[i] is not None or n in used:
                continue
            names[i] = n
            used.add(n)
        for i in range(len(pts)):
            if names[i] is None:
                names[i] = _name(self.count)
                self.count += 1
        self.last = {n: p for n, p in zip(names, pts)}
        return names


def parse_wall(s: Optional[str]):
    if not s:
        return None
    return [tuple(float(v) for v in xy.split(",")) for xy in s.split(";") if xy.strip()]


def prelabel(frames: Iterable[Tuple[int, np.ndarray]], detect: Callable[[int, np.ndarray], List[Box]],
             plate: np.ndarray, sigma: float, ds: int, h: float, n: Optional[int] = None, wall=None,
             stem: str = "", link_h: float = LINK_H, keep=None) -> se.Labels:
    """``frames``: (frame index, gray image) for the frames to label. Returns the labels (``keep`` collects
    (frame, image, labels) for the contact sheets)."""
    lab = se.Labels(meta={k: v for k, v in (("take", stem), ("h", f"{h:g}"), ("n", n), ("source", "prelabel"))
                          if v not in (None, "")})
    namer = Namer(link_h * h)
    for f, gray in frames:
        pts = sure_points(detect(f, gray), foreground(gray, plate, sigma, ds))
        names = namer(pts)
        lab.frames[f] = [se.Label(nm, x, y, wall is None or in_poly(x, y, wall)) for nm, (x, y) in zip(names, pts)]
        if keep is not None:
            keep.append((f, gray, lab.frames[f]))
    return lab


def in_poly(x, y, poly) -> bool:
    inside = False
    for (x1, y1), (x2, y2) in zip(poly, poly[1:] + poly[:1]):
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            inside = not inside
    return inside


# ── contact sheets ───────────────────────────────────────────────────────────

def draw(gray: np.ndarray, labels: Sequence[se.Label], h: float, frame: int) -> np.ndarray:
    """One tile: the frame stretched to its own range, each label's 0.75 H circle and name (green on the wall,
    grey off it), the frame number."""
    import cv2
    g = cv2.normalize(gray.astype(np.float32), None, 0, 255, cv2.NORM_MINMAX).astype(np.uint8)
    img = cv2.cvtColor(g, cv2.COLOR_GRAY2BGR)
    for lb in labels:
        col = (0, 220, 0) if lb.wall else (160, 160, 160)
        c = (int(round(lb.x)), int(round(lb.y)))
        cv2.circle(img, c, max(2, int(se.ON_H * h)), col, 2)
        cv2.drawMarker(img, c, col, cv2.MARKER_CROSS, 12, 2)
        cv2.putText(img, lb.dancer, (c[0] + 8, c[1] - 8), cv2.FONT_HERSHEY_SIMPLEX, 1.0, col, 2)
    cv2.putText(img, str(frame), (8, 32), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (0, 200, 255), 2)
    return img


def sheets(tiles: Sequence[Tuple[int, np.ndarray]], cols: int = 6, rows: int = 4, tile_w: int = 300):
    """Pack tiles into sheets: [(image, [frame per tile])], ``cols`` x ``rows`` tiles a sheet."""
    import cv2
    out = []
    per = cols * rows
    for s in range(0, len(tiles), per):
        chunk = tiles[s:s + per]
        th = int(round(tile_w * chunk[0][1].shape[0] / chunk[0][1].shape[1]))
        r = (len(chunk) + cols - 1) // cols
        grid = np.zeros((r * th, cols * tile_w, 3), np.uint8)
        for k, (_, t) in enumerate(chunk):
            i, j = divmod(k, cols)
            grid[i * th:(i + 1) * th, j * tile_w:(j + 1) * tile_w] = cv2.resize(t, (tile_w, th))
        out.append((grid, [f for f, _ in chunk]))
    return out


def write_sheets(out_dir, stem: str, kept, h: float, **kw) -> List[Path]:
    import cv2
    paths = []
    tiles = [(f, draw(g, ls, h, f)) for f, g, ls in kept]
    for k, (img, frames) in enumerate(sheets(tiles, **kw)):
        p = Path(out_dir) / f"contact_{stem}_{k:02d}.png"
        cv2.imwrite(str(p), img)
        p.with_suffix(".json").write_text(json.dumps({"labels": f"{stem}.labels.csv", "frames": frames}) + "\n")
        paths.append(p)
    return paths


# ── detections ───────────────────────────────────────────────────────────────

def dets_from_timeline(path) -> Callable[[int, np.ndarray], List[Box]]:
    by_frame: Dict[int, List[Box]] = {}
    for r in _read_jsonl(path):
        by_frame[int(r["frame"])] = [tuple(float(v) for v in b[:5]) for b in r.get("low") or []]
    return lambda f, gray: by_frame.get(f, [])


def _read_jsonl(path):
    with open(path) as fh:
        for line in fh:
            if line.strip():
                try:
                    yield json.loads(line)
                except ValueError:
                    break


def dets_from_model(model_path: str, imgsz: int = 1280) -> Callable[[int, np.ndarray], List[Box]]:
    from ultralytics import YOLO  # noqa: needs the GPU host's environment
    import cv2
    model = YOLO(model_path)

    def detect(f, gray):
        res = model.predict(cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR), imgsz=imgsz, conf=CONF_MIN, verbose=False)[0]
        return [tuple(map(float, (*b.xyxy[0].tolist(), float(b.conf[0])))) for b in res.boxes]
    return detect


def video_frames(path, every: int, rotate: int = 0):
    import cv2
    rot = {90: cv2.ROTATE_90_CLOCKWISE, 180: cv2.ROTATE_180, 270: cv2.ROTATE_90_COUNTERCLOCKWISE}.get(rotate)
    cap = cv2.VideoCapture(str(path))
    f = 0
    while True:
        ok, img = cap.read()
        if not ok:
            break
        if f % every == 0:
            g = img[:, :, 0] if img.ndim == 3 else img
            yield f, (cv2.rotate(g, rot) if rot is not None else g)
        f += 1
    cap.release()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("video")
    ap.add_argument("--plate", required=True, help="the empty-wall plate (make_plate.py), same camera")
    ap.add_argument("--h", type=float, required=True, help="the dancers' body height in px")
    ap.add_argument("--n", type=int, help="dancers set for the take")
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--dets", help="a replay timeline whose rows carry 'low' boxes")
    src.add_argument("--model", help="a YOLO model to run here (ultralytics)")
    ap.add_argument("--every", type=int, help=f"label one frame in K (default: about {TARGET_LABELS} per take)")
    ap.add_argument("--rotate", type=int, default=0, choices=(0, 90, 180, 270))
    ap.add_argument("--wall", help="the wall polygon, x,y;x,y;... in the stream's px")
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    import cv2
    sys.path.insert(0, str(HERE.parent / "src"))
    from core.foreground import CleanPlate
    cp = CleanPlate.load(a.plate)
    plate = np.rot90(cp.plate, k=-(a.rotate // 90)).copy() if a.rotate else cp.plate
    every = a.every
    if not every:
        cap = cv2.VideoCapture(a.video)
        total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        cap.release()
        every = max(1, total // TARGET_LABELS)
    detect = dets_from_timeline(a.dets) if a.dets else dets_from_model(a.model)
    stem = Path(a.video).stem
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    kept: list = []
    lab = prelabel(video_frames(a.video, every, a.rotate), detect, plate, cp.sigma, cp.ds, a.h, a.n,
                   parse_wall(a.wall), stem, keep=kept)
    se.write_labels(out / f"{stem}.labels.csv", lab)
    paths = write_sheets(out, stem, kept, a.h)
    n_lab = sum(len(v) for v in lab.frames.values())
    print(f"{len(lab.frames)} frames, {n_lab} labels -> {out / (stem + '.labels.csv')}; {len(paths)} contact sheet(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
