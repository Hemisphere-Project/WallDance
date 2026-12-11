"""Rope finder, offline research (walldance#t-087, step 1).

Each dancer hangs on her own rope. Under the IR the rope is a thin dark line
(2-3 px, 10-18 % darker than the wall) from the roof edge to the dancer, and it
stops at her. This script asks, with no operator input:

  * can the ropes be found as lines on the raw frame?
  * can each rope's anchor be found from the swing? (a rope pivots around its
    anchor, so its lines over time all pass through one point, even when that
    point is off-frame or in the dark part of the wall)
  * where does each rope end (= where its dancer is)?

Per sampled frame:
  1. dark-line response: black-hat (closing - image) with a small kernel;
  2. each pixel judged against its own history over the window: minus its
     temporal median (window frames, joints, stains do not move; a swinging
     rope does), divided by its own noise (MAD), kept at z >= --z. A rope pixel
     alone is weak (dip 2-3 x the noise); the line search adds up its length;
  3. line segments by probabilistic Hough.
Over the window:
  4. anchors, one at a time: every remaining segment votes along its whole
     infinite line on a canvas padded past the frame (anchors may be
     off-frame); the peak is an anchor; the segments whose line passes within
     --assign-px of it are its rope and leave the vote; repeat while the next
     peak keeps --anchor-min of the first one;
  5. the rope's end in a frame is its segment point farthest from the anchor.
Check: each end against the nearest bright blob of that frame (the dancer's
lit costume or tape); `blob_dist` in ends.csv, its median per rope in the
summary. A rope that the static-median step took out (nobody moved for the
whole window) is not seen by this version.

Outputs in --out: overlay.png (a mid-window frame, the ropes, anchors, the ends
over time), overlay.mp4 (every sampled frame, half size), accum.png, ends.csv,
summary.json. Frames are read in the recorded (raw, unrotated) orientation.

Example (08/10 long duet, one minute from frame 5550, every 9th frame ~ 2 Hz):
  application/.venv/bin/python tmp_analysis/ropes/rope_finder.py \
      projects/jeudi0809_mur/recordings/slot_3_20261008_201808.avi \
      --start 5550 --frames 1110 --step 9 --out tmp_analysis/t087/mur3_5550
"""
from __future__ import annotations

import argparse
import csv
import json
import subprocess
from pathlib import Path

import cv2
import numpy as np

CONTAINER_FPS = 30.0  # the recorder writes 30 in the container whatever the real rate
COLOURS = [(0, 0, 255), (0, 200, 0), (255, 80, 0), (0, 200, 255), (255, 0, 255), (255, 255, 0)]


def probe_size(path: str) -> tuple[int, int]:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0",
         "-show_entries", "stream=width,height", "-of", "csv=p=0", path],
        check=True, capture_output=True, text=True).stdout.strip()
    w, h = (int(v) for v in out.split(",")[:2])
    return w, h


def read_frames(path: str, start: int, frames: int, step: int):
    """Yield (frame_index, gray uint8) for every `step`-th frame of [start, start+frames)."""
    w, h = probe_size(path)
    cmd = ["ffmpeg", "-v", "error", "-ss", f"{start / CONTAINER_FPS:.4f}", "-i", path,
           "-frames:v", str((frames + step - 1) // step),
           "-vf", f"select='not(mod(n\\,{step}))',format=gray",
           "-fps_mode", "passthrough", "-f", "rawvideo", "-pix_fmt", "gray", "-"]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE)
    size = w * h
    k = 0
    try:
        while True:
            buf = proc.stdout.read(size)
            if len(buf) < size:
                break
            yield start + k * step, np.frombuffer(buf, np.uint8).reshape(h, w)
            k += 1
    finally:
        proc.stdout.close()
        proc.wait()


def line_response(gray: np.ndarray, ksize: int) -> np.ndarray:
    """Darkness of thin dark structures narrower than `ksize`, in grey levels x8, as uint8.

    A light blur first: it lowers the noise more than it lowers a 2-3 px rope.
    """
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (ksize, ksize))
    g = cv2.GaussianBlur(gray.astype(np.float32), (0, 0), 0.8)
    closed = cv2.morphologyEx(g, cv2.MORPH_CLOSE, k)
    return np.clip((closed - g) * 8.0, 0, 255).astype(np.uint8)


def zscore_stack(stack: np.ndarray, floor: float) -> tuple[np.ndarray, np.ndarray]:
    """Per-pixel temporal median and robust noise (MAD) of the response, both in x8 units.

    The median takes out what does not move (window frames, joints, stains); the
    noise lets one threshold hold in the lit pool and in the dim part alike.
    """
    med = np.median(stack, axis=0).astype(np.float32)
    mad = np.median(np.abs(stack.astype(np.int16) - med.astype(np.int16)), axis=0).astype(np.float32)
    return med, np.maximum(1.4826 * mad, floor * 8.0)


def segments(binary: np.ndarray, votes: int, min_len: int, max_gap: int) -> np.ndarray:
    segs = cv2.HoughLinesP(binary, rho=1, theta=np.pi / 720, threshold=votes,
                           minLineLength=min_len, maxLineGap=max_gap)
    return np.zeros((0, 4), np.float32) if segs is None else segs[:, 0, :].astype(np.float32)


def vote_lines(segs_all: list[np.ndarray], w: int, h: int, pad: int, scale: float) -> np.ndarray:
    """Each segment draws its whole infinite line on a padded canvas, weight = its length."""
    cw, ch = int((w + 2 * pad) * scale), int((h + 2 * pad) * scale)
    acc = np.zeros((ch, cw), np.float32)
    diag = float(np.hypot(cw, ch))
    for segs in segs_all:
        layer = np.zeros_like(acc)
        for x1, y1, x2, y2 in segs:
            dx, dy = x2 - x1, y2 - y1
            n = float(np.hypot(dx, dy))
            if n < 1:
                continue
            ux, uy = dx / n, dy / n
            cx, cy = ((x1 + x2) / 2 + pad) * scale, ((y1 + y2) / 2 + pad) * scale
            p1 = (int(cx - ux * diag), int(cy - uy * diag))
            p2 = (int(cx + ux * diag), int(cy + uy * diag))
            # drawn, not added, inside one frame: a rope cut into pieces votes once per frame
            cv2.line(layer, p1, p2, float(n), 1, cv2.LINE_8)
        acc += layer
    return acc


def line_dists(ax: float, ay: float, segs: np.ndarray) -> np.ndarray:
    """Distance from (ax, ay) to each segment's infinite line."""
    if len(segs) == 0:
        return np.zeros(0, np.float32)
    x1, y1, x2, y2 = segs.T
    dx, dy = x2 - x1, y2 - y1
    n = np.maximum(np.hypot(dx, dy), 1.0)
    return np.abs(dy * (ax - x1) - dx * (ay - y1)) / n


def find_anchors(segs_all: list[np.ndarray], w: int, h: int, a) -> tuple[list[dict], np.ndarray]:
    """Anchors one at a time; each one's segments leave the vote before the next peak."""
    remaining = [np.ones(len(s), bool) for s in segs_all]
    anchors: list[dict] = []
    first_acc = None
    peak0 = 0.0
    for _ in range(a.max_anchors):
        acc = vote_lines([s[m] for s, m in zip(segs_all, remaining)], w, h, a.pad, a.acc_scale)
        if first_acc is None:
            first_acc = acc
        sm = cv2.GaussianBlur(acc, (0, 0), 2.0)
        _, val, _, (px, py) = cv2.minMaxLoc(sm)
        if val <= 0 or (anchors and val < a.anchor_min * peak0):
            break
        if not anchors:
            peak0 = float(val)
        ax, ay = px / a.acc_scale - a.pad, py / a.acc_scale - a.pad
        taken = 0
        for s, m in zip(segs_all, remaining):
            near = (line_dists(ax, ay, s) <= a.assign_px) & m
            taken += int(near.any())
            m &= ~near
        anchors.append({"x": round(float(ax), 1), "y": round(float(ay), 1), "votes": round(float(val)),
                        "rel": round(float(val / peak0), 3), "frames_voting": taken})
    return anchors, (first_acc if first_acc is not None else np.zeros((1, 1), np.float32))


def bright_blobs(gray: np.ndarray, level: int, min_area: int) -> np.ndarray:
    n, _, stats, cents = cv2.connectedComponentsWithStats((gray >= level).astype(np.uint8), 8)
    keep = [i for i in range(1, n) if stats[i, cv2.CC_STAT_AREA] >= min_area]
    return cents[keep].astype(np.float32) if keep else np.zeros((0, 2), np.float32)


def rope_ends(segs: np.ndarray, anchors: list[dict], assign_px: float) -> dict[int, tuple]:
    """Per rope k: (end_x, end_y, distance from anchor, n segments), segment to its nearest anchor."""
    out: dict[int, tuple] = {}
    if not anchors or len(segs) == 0:
        return out
    d = np.stack([line_dists(an["x"], an["y"], segs) for an in anchors])  # anchors x segs
    best = d.argmin(axis=0)
    for j, s in enumerate(segs):
        k = int(best[j])
        if d[k, j] > assign_px:
            continue
        ax, ay = anchors[k]["x"], anchors[k]["y"]
        for ex, ey in ((s[0], s[1]), (s[2], s[3])):
            dist = float(np.hypot(ex - ax, ey - ay))
            prev = out.get(k)
            if prev is None or dist > prev[2]:
                out[k] = (float(ex), float(ey), dist, prev[3] if prev else 0)
        ex, ey, dist, n = out[k]
        out[k] = (ex, ey, dist, n + 1)
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video")
    ap.add_argument("--start", type=int, default=0, help="first frame index")
    ap.add_argument("--frames", type=int, default=1110, help="frames spanned (container frames)")
    ap.add_argument("--step", type=int, default=9, help="keep every Nth frame")
    ap.add_argument("--ksize", type=int, default=7, help="black-hat kernel, wider than a rope")
    ap.add_argument("--z", type=float, default=2.0, help="pixel kept when its darkening is z x its own noise")
    ap.add_argument("--noise-floor", type=float, default=0.75, help="grey levels, the least noise assumed")
    ap.add_argument("--votes", type=int, default=150, help="Hough votes for a line (pixels on it)")
    ap.add_argument("--min-len", type=int, default=150)
    ap.add_argument("--max-gap", type=int, default=25)
    ap.add_argument("--pad", type=int, default=800, help="canvas padding for off-frame anchors")
    ap.add_argument("--acc-scale", type=float, default=0.25)
    ap.add_argument("--max-anchors", type=int, default=6)
    ap.add_argument("--anchor-min", type=float, default=0.25, help="next anchor's votes vs the first one")
    ap.add_argument("--assign-px", type=float, default=25.0, help="segment line to anchor, at most")
    ap.add_argument("--blob-level", type=int, default=200, help="bright blob check: grey level")
    ap.add_argument("--blob-area", type=int, default=15, help="bright blob check: least area, px")
    ap.add_argument("--no-video", action="store_true")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()

    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    w, h = probe_size(a.video)

    idx, grays, resp = [], [], []
    for i, g in read_frames(a.video, a.start, a.frames, a.step):
        idx.append(i)
        grays.append(g)
        resp.append(line_response(g, a.ksize))
    if not resp:
        raise SystemExit("no frames read")
    stack = np.stack(resp)
    med, noise = zscore_stack(stack, a.noise_floor)

    segs_all = []
    for r in stack:
        z = (r.astype(np.float32) - med) / noise
        binary = (z >= a.z).astype(np.uint8) * 255
        segs_all.append(segments(binary, a.votes, a.min_len, a.max_gap))

    anchors, acc = find_anchors(segs_all, w, h, a)
    # ropes numbered along the roof edge: by the anchor coordinate with the wider spread
    if len(anchors) > 1:
        xs = [an["x"] for an in anchors]
        ys = [an["y"] for an in anchors]
        key = "y" if (max(ys) - min(ys)) >= (max(xs) - min(xs)) else "x"
        anchors.sort(key=lambda an: an[key])

    rows = []
    per_frame: list[dict[int, tuple]] = []
    for i, g, segs in zip(idx, grays, segs_all):
        ends = rope_ends(segs, anchors, a.assign_px)
        per_frame.append(ends)
        blobs = bright_blobs(g, a.blob_level, a.blob_area)
        for k, (ex, ey, dist, n) in sorted(ends.items()):
            bd = float(np.hypot(blobs[:, 0] - ex, blobs[:, 1] - ey).min()) if len(blobs) else float("nan")
            ang = float(np.degrees(np.arctan2(ey - anchors[k]["y"], ex - anchors[k]["x"])))
            rows.append({"frame": i, "rope": k + 1, "end_x": round(ex, 1), "end_y": round(ey, 1),
                         "length": round(dist, 1), "angle_deg": round(ang, 2), "segments": n,
                         "blob_dist": round(bd, 1)})

    with open(out / "ends.csv", "w", newline="") as f:
        wr = csv.DictWriter(f, fieldnames=list(rows[0]) if rows else ["frame"])
        wr.writeheader()
        wr.writerows(rows)

    n_frames = len(idx)
    seg_counts = [len(s) for s in segs_all]
    per_rope = []
    for k, an in enumerate(anchors):
        mine = [r for r in rows if r["rope"] == k + 1]
        bd = np.array([r["blob_dist"] for r in mine], float)
        bd = bd[~np.isnan(bd)]
        per_rope.append(dict(an, rope=k + 1, frames_with_end=len(mine),
                             frac_frames=round(len(mine) / n_frames, 3),
                             blob_dist_median=round(float(np.median(bd)), 1) if len(bd) else None,
                             end_within_40px_of_blob=round(float((bd <= 40).mean()), 3) if len(bd) else None))
    summary = {
        "video": a.video, "size": [w, h], "frames_read": n_frames, "first": idx[0], "last": idx[-1],
        "params": {k: v for k, v in vars(a).items() if k not in ("video", "out")},
        "segments_per_frame": {"mean": round(float(np.mean(seg_counts)), 2), "max": int(np.max(seg_counts)),
                               "zero_frames": int(sum(c == 0 for c in seg_counts))},
        "ropes": per_rope,
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=2))

    accv = acc / (acc.max() or 1.0)
    cv2.imwrite(str(out / "accum.png"), (np.sqrt(accv) * 255).astype(np.uint8))

    pad = 200

    def draw(gray: np.ndarray, ends: dict[int, tuple], trail: bool) -> np.ndarray:
        canvas = np.zeros((h + 2 * pad, w + 2 * pad, 3), np.uint8)
        canvas[pad:pad + h, pad:pad + w] = cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)
        if trail:
            for r in rows:
                c = COLOURS[(r["rope"] - 1) % 6]
                cv2.circle(canvas, (int(r["end_x"]) + pad, int(r["end_y"]) + pad), 3, c, -1)
        for k, (ex, ey, _, _) in ends.items():
            an = anchors[k]
            cv2.line(canvas, (int(an["x"]) + pad, int(an["y"]) + pad), (int(ex) + pad, int(ey) + pad),
                     COLOURS[k % 6], 2, cv2.LINE_AA)
            cv2.circle(canvas, (int(ex) + pad, int(ey) + pad), 9, COLOURS[k % 6], 2)
        for k, an in enumerate(anchors):
            p = (int(np.clip(an["x"] + pad, 5, w + 2 * pad - 5)), int(np.clip(an["y"] + pad, 5, h + 2 * pad - 5)))
            cv2.drawMarker(canvas, p, COLOURS[k % 6], cv2.MARKER_CROSS, 40, 3)
            cv2.putText(canvas, f"rope {k + 1}", (p[0] + 12, p[1] - 12), cv2.FONT_HERSHEY_SIMPLEX, 1.0,
                        COLOURS[k % 6], 2)
        return canvas

    mid = n_frames // 2
    cv2.imwrite(str(out / "overlay.png"), draw(grays[mid], per_frame[mid], trail=True))
    if not a.no_video:
        size = ((w + 2 * pad) // 2, (h + 2 * pad) // 2)
        vw = cv2.VideoWriter(str(out / "overlay.mp4"), cv2.VideoWriter_fourcc(*"mp4v"), 8.0, size)
        for i, g, ends in zip(idx, grays, per_frame):
            img = draw(g, ends, trail=False)
            cv2.putText(img, f"frame {i}", (pad, pad - 40), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (255, 255, 255), 2)
            vw.write(cv2.resize(img, size, interpolation=cv2.INTER_AREA))
        vw.release()
    print(json.dumps({k: summary[k] for k in ("frames_read", "segments_per_frame", "ropes")}, indent=1))


if __name__ == "__main__":
    main()
