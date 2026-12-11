"""Rope finder, offline research (walldance#t-087, step 1) -- v1.

Each dancer hangs on her own rope. Under the IR the rope is a thin dark line
(2-3 px, 10-18 % darker than the wall) from the roof edge to the dancer, and it
stops at her. This script asks, with no operator input:

  * where are the ropes' anchors? (a rope pivots around its anchor, so its
    lines over time all pass through one point, even off-frame or in the dark)
  * how many ropes leave each anchor, at which angle, frame by frame?
  * where does each rope end (= where its dancer is)?

ANCHORS (over the window, or --anchors / --anchors-from another run):
  1. dark-line response: black-hat (closing - image) on a light blur;
  2. each pixel judged against its own history (minus its temporal median,
     divided by its MAD noise), kept at z >= --z: only what moves is left;
  3. Hough segments; anchors one at a time as the point the remaining
     segments' lines pass through, each anchor's segments leaving the vote.
  A rope that never moves in the window gives no anchor: take the anchors
  from another window of the same evening (the app would keep them).

ROPES, per frame and per anchor (v1 -- on the RAW response, no temporal
median, so a rope that does not move stays):
  4. polar image: the response sampled along rays from the anchor, every
     --dtheta degrees over +-SPAN around the direction of the frame centre
     (the roof edge, at ~90 degrees from the ropes, falls outside);
  5. minus its local mean across neighbouring rays (+-BG degrees) at the same
     distance: what is wide across rays (walls, windows, edges) goes, a line
     through the anchor stays;
  6. a rope from the anchor to an unknown end: for each ray, the best prefix
     score  max_L  sum_{r<=L} D / (sigma sqrt(n));  its argmax L is the end;
  7. peaks over the rays (z >= --zmin, one per --nms degrees, at least
     --min-len px in frame, dark on --coverage of its length) = the ropes;
  8. ropes followed over time by angle, per anchor (nearest within --gate deg).
Check: each end against the nearest bright blob (the dancer's lit costume).

Outputs in --out: overlay.png, overlay.mp4 (half size), sino_A<k>.png (rays
across, frames down: the ropes over time), ends.csv, summary.json.
Frames are read in the recorded (raw, unrotated) orientation.

Example (08/10 long duet, one minute from frame 5550; ropes every 3rd frame ~ 6 Hz):
  application/.venv/bin/python tmp_analysis/ropes/rope_finder.py \\
      projects/jeudi0809_mur/recordings/slot_3_20261008_201808.avi \\
      --start 5550 --frames 1110 --out tmp_analysis/t087/mur3_5550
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
COLOURS = [(0, 0, 255), (0, 200, 0), (255, 80, 0), (0, 200, 255), (255, 0, 255), (255, 255, 0),
           (128, 128, 255), (128, 255, 128)]


# ---------------------------------------------------------------- frames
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
    """Darkness of thin dark structures narrower than `ksize`, in grey levels x8, as uint8."""
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (ksize, ksize))
    g = cv2.GaussianBlur(gray.astype(np.float32), (0, 0), 0.8)
    closed = cv2.morphologyEx(g, cv2.MORPH_CLOSE, k)
    return np.clip((closed - g) * 8.0, 0, 255).astype(np.uint8)


# ---------------------------------------------------------------- anchors (moving lines)
def zscore_stack(stack: np.ndarray, floor: float) -> tuple[np.ndarray, np.ndarray]:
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
    if len(segs) == 0:
        return np.zeros(0, np.float32)
    x1, y1, x2, y2 = segs.T
    dx, dy = x2 - x1, y2 - y1
    n = np.maximum(np.hypot(dx, dy), 1.0)
    return np.abs(dy * (ax - x1) - dx * (ay - y1)) / n


def find_anchors(segs_all: list[np.ndarray], w: int, h: int, a) -> list[dict]:
    """Anchors one at a time; each one's segments leave the vote before the next peak."""
    remaining = [np.ones(len(s), bool) for s in segs_all]
    anchors: list[dict] = []
    peak0 = 0.0
    for _ in range(a.max_anchors):
        acc = vote_lines([s[m] for s, m in zip(segs_all, remaining)], w, h, a.pad, a.acc_scale)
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
    return anchors


# ---------------------------------------------------------------- ropes (polar search)
class Polar:
    """Rays from one anchor: flat pixel indices (theta x r) and their in-frame mask."""

    def __init__(self, ax: float, ay: float, w: int, h: int, span: float, dtheta: float):
        self.ax, self.ay = ax, ay
        centre = np.degrees(np.arctan2(h / 2 - ay, w / 2 - ax))
        self.theta = np.arange(centre - span, centre + span + 1e-9, dtheta)
        rmax = int(np.hypot(w, h) + np.hypot(min(ax, 0) - max(ax - w, 0), min(ay, 0) - max(ay - h, 0))) + 2
        r = np.arange(0, rmax, 1.0, dtype=np.float32)
        t = np.radians(self.theta).astype(np.float32)
        xi = np.rint(ax + np.cos(t)[:, None] * r[None, :]).astype(np.int32)
        yi = np.rint(ay + np.sin(t)[:, None] * r[None, :]).astype(np.int32)
        self.inside = (xi >= 0) & (xi < w) & (yi >= 0) & (yi < h)
        self.flat = np.where(self.inside, yi * w + xi, 0)
        self.n = np.cumsum(self.inside, axis=1).astype(np.float32)
        self.insf = self.inside.astype(np.float32)

    def score(self, resp_dil: np.ndarray, bg_rays: int, min_len: int):
        """Per ray: best prefix z, its end distance r, and the dark coverage of that prefix."""
        p = resp_dil.ravel()[self.flat].astype(np.float32) * self.insf
        # mean of the in-frame neighbours across rays at the same distance (normalised box filter)
        num = cv2.blur(p, (1, bg_rays), borderType=cv2.BORDER_REFLECT)
        den = cv2.blur(self.insf, (1, bg_rays), borderType=cv2.BORDER_REFLECT)
        d = (p - num / np.maximum(den, 1e-3)) * self.insf
        vals = d[self.inside]
        sigma = float(1.4826 * np.median(np.abs(vals - np.median(vals)))) if vals.size else 1.0
        sigma = max(sigma, 1e-3)
        cs = np.cumsum(d, axis=1)
        z = cs / (sigma * np.sqrt(np.maximum(self.n, 1.0)))
        z[self.n < min_len] = -np.inf
        best = np.argmax(z, axis=1)
        zbest = z[np.arange(len(best)), best]
        pos = np.cumsum((d > 0) & self.inside, axis=1)
        rows = np.arange(len(best))
        cover = pos[rows, best] / np.maximum(self.n[rows, best], 1.0)
        return zbest, best.astype(np.float32), cover

    def point(self, theta_deg: float, r: float) -> tuple[float, float]:
        t = np.radians(theta_deg)
        return self.ax + np.cos(t) * r, self.ay + np.sin(t) * r


def ray_peaks(z: np.ndarray, cover: np.ndarray, zmin: float, cov_min: float, nms: int) -> list[int]:
    zz = np.where(np.isfinite(z) & (cover >= cov_min), z, -np.inf)
    padded = np.pad(zz, nms, constant_values=-np.inf)
    win = np.lib.stride_tricks.sliding_window_view(padded, 2 * nms + 1).max(axis=1)
    return [int(i) for i in np.flatnonzero((zz >= zmin) & (zz == win))]


class Tracks:
    """Ropes of one anchor followed by angle.

    Each track predicts its next angle from its last two (the swing); peaks and
    tracks are paired greedily by predicted-angle distance within `gate`; a peak
    left over starts a new track; a track unseen for `retire` samples ends.
    """

    def __init__(self, gate: float, retire: int):
        self.gate, self.retire = gate, retire
        self.tr: dict[int, dict] = {}  # id -> {theta, vel, miss}

    def assign(self, thetas: list[float], next_id) -> list[int]:
        pred = {t: d["theta"] + float(np.clip(d["vel"], -15.0, 15.0)) for t, d in self.tr.items()}
        pairs = sorted((abs(pred[t] - th), j, t) for j, th in enumerate(thetas) for t in pred)
        ids = [-1] * len(thetas)
        used: set[int] = set()
        for cost, j, t in pairs:
            if cost > self.gate or ids[j] >= 0 or t in used:
                continue
            ids[j] = t
            used.add(t)
        for t in list(self.tr):
            if t not in used:
                self.tr[t]["miss"] += 1
                self.tr[t]["vel"] = 0.0
                if self.tr[t]["miss"] > self.retire:
                    del self.tr[t]
        for j, th in enumerate(thetas):
            if ids[j] < 0:
                ids[j] = next_id()
                self.tr[ids[j]] = {"theta": th, "vel": 0.0, "miss": 0}
            else:
                d = self.tr[ids[j]]
                d["vel"], d["theta"], d["miss"] = th - d["theta"], th, 0
        return ids


def bright_blobs(gray: np.ndarray, level: int, min_area: int) -> np.ndarray:
    n, _, stats, cents = cv2.connectedComponentsWithStats((gray >= level).astype(np.uint8), 8)
    keep = [i for i in range(1, n) if stats[i, cv2.CC_STAT_AREA] >= min_area]
    return cents[keep].astype(np.float32) if keep else np.zeros((0, 2), np.float32)


# ---------------------------------------------------------------- main
def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video")
    ap.add_argument("--start", type=int, default=0, help="first frame index")
    ap.add_argument("--frames", type=int, default=1110, help="frames spanned (container frames)")
    ap.add_argument("--step", type=int, default=3, help="ropes: keep every Nth frame")
    ap.add_argument("--anchor-step", type=int, default=9, help="anchors: keep every Nth frame")
    ap.add_argument("--ksize", type=int, default=7, help="black-hat kernel, wider than a rope")
    # anchors
    ap.add_argument("--anchors", help="'x,y;x,y' -- skip the anchor search")
    ap.add_argument("--anchors-from", help="summary.json of another run of the same evening")
    ap.add_argument("--z", type=float, default=2.0, help="anchors: pixel kept at z x its own noise")
    ap.add_argument("--noise-floor", type=float, default=0.75, help="anchors: least noise, grey levels")
    ap.add_argument("--votes", type=int, default=150, help="anchors: Hough votes for a line")
    ap.add_argument("--hough-len", type=int, default=150, help="anchors: least segment length")
    ap.add_argument("--max-gap", type=int, default=25)
    ap.add_argument("--pad", type=int, default=800, help="anchors may be this far off-frame")
    ap.add_argument("--acc-scale", type=float, default=0.25)
    ap.add_argument("--max-anchors", type=int, default=6)
    ap.add_argument("--anchor-min", type=float, default=0.25, help="next anchor's votes vs the first")
    ap.add_argument("--assign-px", type=float, default=25.0, help="segment line to anchor, at most")
    # ropes
    ap.add_argument("--span", type=float, default=75.0, help="rays: +- degrees around the frame centre")
    ap.add_argument("--dtheta", type=float, default=0.1, help="rays: degrees between two")
    ap.add_argument("--bg", type=float, default=3.0, help="background: +- degrees across rays")
    ap.add_argument("--zmin", type=float, default=40.0, help="a rope's least prefix z")
    ap.add_argument("--coverage", type=float, default=0.62, help="a rope's least dark fraction")
    ap.add_argument("--min-len", type=int, default=120, help="a rope's least in-frame length, px")
    ap.add_argument("--nms", type=float, default=0.4, help="two ropes of one anchor: degrees apart")
    ap.add_argument("--gate", type=float, default=12.0, help="tracking: degrees off the predicted angle")
    ap.add_argument("--retire", type=int, default=12, help="tracking: samples unseen before a rope ends")
    ap.add_argument("--blob-level", type=int, default=200, help="bright blob check: grey level")
    ap.add_argument("--blob-area", type=int, default=15, help="bright blob check: least area, px")
    ap.add_argument("--no-video", action="store_true")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()

    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    w, h = probe_size(a.video)

    # pass 1 -- anchors
    if a.anchors:
        anchors = [{"x": float(p.split(",")[0]), "y": float(p.split(",")[1]), "source": "given"}
                   for p in a.anchors.split(";") if p.strip()]
    elif a.anchors_from:
        prev = json.loads(Path(a.anchors_from).read_text())
        anchors = [{"x": an["x"], "y": an["y"], "source": a.anchors_from} for an in prev["anchors"]]
    else:
        stack = np.stack([line_response(g, a.ksize)
                          for _, g in read_frames(a.video, a.start, a.frames, a.anchor_step)])
        med, noise = zscore_stack(stack, a.noise_floor)
        segs_all = []
        for r in stack:
            zimg = (r.astype(np.float32) - med) / noise
            segs_all.append(segments((zimg >= a.z).astype(np.uint8) * 255, a.votes, a.hough_len, a.max_gap))
        del stack, med, noise
        anchors = find_anchors(segs_all, w, h, a)
        for an in anchors:
            an["source"] = "moving lines"
    if not anchors:
        raise SystemExit("no anchor found")
    if len(anchors) > 1:
        xs = [an["x"] for an in anchors]
        ys = [an["y"] for an in anchors]
        key = "y" if (max(ys) - min(ys)) >= (max(xs) - min(xs)) else "x"
        anchors.sort(key=lambda an: an[key])

    # pass 2 -- ropes, frame by frame (streamed)
    polars = [Polar(an["x"], an["y"], w, h, a.span, a.dtheta) for an in anchors]
    bg_rays = max(3, int(round(2 * a.bg / a.dtheta)) | 1)
    nms = max(1, int(round(a.nms / a.dtheta)))
    tracks = [Tracks(a.gate, a.retire) for _ in anchors]
    counter = [0]

    def next_id() -> int:
        counter[0] += 1
        return counter[0]

    pad = 200

    def colour(tid: int) -> tuple:
        return COLOURS[(tid - 1) % len(COLOURS)]

    def draw(gray: np.ndarray, here: list[tuple], trail_rows: list[dict] | None) -> np.ndarray:
        canvas = np.zeros((h + 2 * pad, w + 2 * pad, 3), np.uint8)
        canvas[pad:pad + h, pad:pad + w] = cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)
        for r in trail_rows or []:
            cv2.circle(canvas, (int(r["end_x"]) + pad, int(r["end_y"]) + pad), 2, colour(r["rope"]), -1)
        for k, tid, ex, ey in here:
            an = anchors[k]
            cv2.line(canvas, (int(an["x"]) + pad, int(an["y"]) + pad), (int(ex) + pad, int(ey) + pad),
                     colour(tid), 2, cv2.LINE_AA)
            cv2.circle(canvas, (int(ex) + pad, int(ey) + pad), 9, colour(tid), 2)
            cv2.putText(canvas, str(tid), (int(ex) + pad + 12, int(ey) + pad + 8), cv2.FONT_HERSHEY_SIMPLEX,
                        1.0, colour(tid), 2)
        for k, an in enumerate(anchors):
            p = (int(np.clip(an["x"] + pad, 5, w + 2 * pad - 5)), int(np.clip(an["y"] + pad, 5, h + 2 * pad - 5)))
            cv2.drawMarker(canvas, p, (255, 255, 255), cv2.MARKER_CROSS, 40, 2)
            cv2.putText(canvas, f"A{k + 1}", (p[0] - 50, p[1] - 12), cv2.FONT_HERSHEY_SIMPLEX, 1.0,
                        (255, 255, 255), 2)
        return canvas

    vsize = ((w + 2 * pad) // 2, (h + 2 * pad) // 2)
    vw = None if a.no_video else cv2.VideoWriter(str(out / "overlay.mp4"), cv2.VideoWriter_fourcc(*"mp4v"),
                                                 12.0, vsize)
    expected = (a.frames + a.step - 1) // a.step
    rope_of: dict[int, int] = {}
    sino: list[list[np.ndarray]] = [[] for _ in polars]
    rows: list[dict] = []
    counts: list[int] = []
    mid_gray, mid_here = None, []
    dil = np.ones((3, 3), np.uint8)
    idx: list[int] = []
    for fi, (i, g) in enumerate(read_frames(a.video, a.start, a.frames, a.step)):
        idx.append(i)
        rd = cv2.dilate(line_response(g, a.ksize), dil)
        blobs = bright_blobs(g, a.blob_level, a.blob_area)
        here = []
        for k, pol in enumerate(polars):
            z, end_r, cover = pol.score(rd, bg_rays, a.min_len)
            sino[k].append(np.where(np.isfinite(z), z, 0.0).astype(np.float32))
            peaks = ray_peaks(z, cover, a.zmin, a.coverage, nms)
            ids = tracks[k].assign([float(pol.theta[j]) for j in peaks], next_id)
            for j, tid in zip(peaks, ids):
                rope_of[tid] = k
                ex, ey = pol.point(float(pol.theta[j]), float(end_r[j]))
                bd = float(np.hypot(blobs[:, 0] - ex, blobs[:, 1] - ey).min()) if len(blobs) else float("nan")
                rows.append({"frame": i, "anchor": k + 1, "rope": tid, "theta": round(float(pol.theta[j]), 2),
                             "z": round(float(z[j]), 1), "cover": round(float(cover[j]), 2),
                             "end_r": round(float(end_r[j]), 1), "end_x": round(ex, 1), "end_y": round(ey, 1),
                             "blob_dist": round(bd, 1)})
                here.append((k, tid, ex, ey))
        counts.append(len(here))
        last_g, last_here = g, here
        if fi == expected // 2:
            mid_gray, mid_here = g.copy(), here
        if vw is not None:
            img = draw(g, here, None)
            cv2.putText(img, f"frame {i}", (pad, pad - 40), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (255, 255, 255), 2)
            vw.write(cv2.resize(img, vsize, interpolation=cv2.INTER_AREA))
    if vw is not None:
        vw.release()
    n_frames = len(idx)
    if not idx:
        raise SystemExit("no frames read")
    if mid_gray is None:  # the take ended before the middle of the asked window
        mid_gray, mid_here = last_g.copy(), last_here

    with open(out / "ends.csv", "w", newline="") as f:
        wr = csv.DictWriter(f, fieldnames=list(rows[0]) if rows else ["frame"])
        wr.writeheader()
        wr.writerows(rows)

    ropes_per_frame = np.bincount(counts, minlength=1)
    per_rope = []
    for tid in sorted(rope_of):
        mine = [r for r in rows if r["rope"] == tid]
        bd = np.array([r["blob_dist"] for r in mine], float)
        bd = bd[~np.isnan(bd)]
        per_rope.append({"rope": tid, "anchor": rope_of[tid] + 1, "frames": len(mine),
                         "frac_frames": round(len(mine) / n_frames, 3),
                         "first_frame": mine[0]["frame"], "last_frame": mine[-1]["frame"],
                         "theta_range": [min(r["theta"] for r in mine), max(r["theta"] for r in mine)],
                         "z_median": round(float(np.median([r["z"] for r in mine])), 1),
                         "blob_dist_median": round(float(np.median(bd)), 1) if len(bd) else None,
                         "end_within_40px_of_blob": round(float((bd <= 40).mean()), 3) if len(bd) else None})
    summary = {
        "video": a.video, "size": [w, h], "frames_read": n_frames, "first": idx[0], "last": idx[-1],
        "params": {k: v for k, v in vars(a).items() if k not in ("video", "out")},
        "anchors": anchors,
        "ropes_per_frame": {str(n): int(c) for n, c in enumerate(ropes_per_frame)},
        "ropes": per_rope,
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=2))

    for k, rows_k in enumerate(sino):
        sk = np.stack(rows_k)
        img = (np.clip(sk / 40.0, 0, 1) * 255).astype(np.uint8)
        reps = max(1, 300 // max(1, sk.shape[0]))
        cv2.imwrite(str(out / f"sino_A{k + 1}.png"), np.repeat(img, reps, axis=0))
    cv2.imwrite(str(out / "overlay.png"), draw(mid_gray, mid_here, rows))
    print(json.dumps({k: summary[k] for k in ("frames_read", "anchors", "ropes_per_frame")}, indent=1))
    for r in per_rope:
        print(r)


if __name__ == "__main__":
    main()
