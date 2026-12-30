"""Rope finder, offline research (walldance#t-087) -- v1.1.

Each dancer hangs on her own rope. Under the IR the rope is a thin dark line
(2-3 px, 10-18 % darker than the wall) from the roof edge to the dancer, and it
stops at her. This script asks, with no operator input:

  * where are the ropes' anchors? (a rope pivots around its anchor, so its
    lines over time all pass through one point, even off-frame or in the dark)
  * how many ropes leave each anchor, at which angle, frame by frame?
  * where does each rope end (= where its dancer is), and is anybody on it?

ANCHORS (--anchor-frames N spread over the window, or --anchors / --anchors-from another run):
  1. dark-line response: black-hat (closing - image) on a light blur;
  2. each pixel judged against its own history (minus its temporal median,
     divided by its MAD noise), kept at z >= --z: only what moves is left;
  3. Hough segments; coarse anchors one at a time as the point the remaining
     segments' lines pass through, each anchor's segments leaving the vote;
  4. v1.1 -- each coarse anchor to the pixel: the segments near it become
     sub-pixel lines, and the point most of them pass within --tol px of
     (RANSAC) is the anchor; what is left may make a second one;
  5. v1.1 -- an anchor is kept only if a rope of it swings (seen on --min-seen
     of the frames, its angle spread >= --min-swing): a line of the facade
     through a false anchor does not move. `zref` = its ropes' median z.
  A rope that never moves in the window gives no anchor: take the anchors
  from another take of the same evening (the app would keep them).

ROPES, per frame (~6 Hz with --step 3), on the RAW response, so a still rope stays:
  6. per anchor, rays every --dtheta degrees over +-SPAN around the direction
     of the frame centre (the roof edge falls outside); each ray minus the
     mean of the rays within +-BG degrees at the same distance; per ray the
     best prefix z from the anchor gives the rope and its end; peaks over
     the rays (z >= max(--zmin, --zrel x zref), dark on --coverage of the
     length, >= --min-len px in frame, --nms degrees apart) are the ropes;
  7. v1.1 -- anchors closer than --group-px make a group (two ropes tied
     ~20 px apart, 08/10 contact duet): their ropes are pooled, a rope seen
     from two of them kept once, and followed together;
  8. v1.1 -- ropes followed by predicted angle, then by ANGLE ORDER when the
     counts agree (a camera stall makes them jump 20-30 degrees in 2 s blind),
     a rope lost while another lies within --merge degrees is carried on it
     (contact: two ropes look like one) for --coast samples;
  9. v1.1 -- loaded or spare: the share of foreground (vs the empty wall, the
     median of --bg-frames frames or --bg-from) at the rope's end, over the
     rope's last --loaded-window samples; a spare rope (the dancer left, or
     nobody yet) is not a dancer. A rope that vanishes into saturated wall
     walks on (--sat-walk) to a dancer met there.

Outputs in --out: overlay.png, overlay.mp4 (half size, spare ropes thin grey),
sino_A<k>.png (rays across, frames down), bg.png, ends.csv, summary.json.
Frames are read in the recorded (raw, unrotated) orientation. Score against the
08/10 truth with score_ropes.py; --relabel re-decides `loaded` in a finished run.

Example (08/10 contact duet, whole take):
  application/.venv/bin/python tmp_analysis/ropes/rope_finder.py \\
      projects/jeudi0809_mur/recordings/slot_4_20261008_205648.avi \\
      --frames 3735 --anchor-frames 300 --out tmp_analysis/t087/mur4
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


def fit_line(resp: np.ndarray, seg: np.ndarray, half: int = 5) -> tuple | None:
    """Sub-pixel line of a dark rope near a Hough segment: across the segment every 6 px, the
    response-weighted centre of +-`half` px; a total-least-squares line through those centres.
    -> (point, unit direction, rms px) or None."""
    x1, y1, x2, y2 = (float(v) for v in seg)
    L = float(np.hypot(x2 - x1, y2 - y1))
    if L < 30:
        return None
    ux, uy = (x2 - x1) / L, (y2 - y1) / L
    nx, ny = -uy, ux
    hgt, wid = resp.shape
    s = np.arange(0.0, L, 6.0)
    o = np.arange(-half, half + 1, dtype=np.float32)
    xs = x1 + ux * s[:, None] + nx * o[None, :]
    ys = y1 + uy * s[:, None] + ny * o[None, :]
    xi, yi = np.rint(xs).astype(int), np.rint(ys).astype(int)
    ok = ((xi >= 0) & (xi < wid) & (yi >= 0) & (yi < hgt)).all(axis=1)
    if ok.sum() < 8:
        return None
    v = resp[yi[ok], xi[ok]].astype(np.float32)
    v = np.maximum(v - np.median(v, axis=1, keepdims=True), 0)
    wsum = v.sum(axis=1)
    good = wsum > 0
    if good.sum() < 8:
        return None
    off = (v[good] * o[None, :]).sum(axis=1) / wsum[good]
    pts = np.stack([x1 + ux * s[ok][good] + nx * off, y1 + uy * s[ok][good] + ny * off], axis=1)
    c = pts.mean(axis=0)
    _, sv, vt = np.linalg.svd(pts - c, full_matrices=False)
    d = vt[0]
    rms = float(sv[1] / np.sqrt(len(pts)))
    return c, d, rms


def point_of_lines(lines: list[tuple]) -> np.ndarray:
    """The point nearest (least squares) to lines (point, unit direction)."""
    A = np.zeros((2, 2))
    b = np.zeros(2)
    for c, d in lines:
        n = np.array([-d[1], d[0]])
        A += np.outer(n, n)
        b += np.outer(n, n) @ c
    return np.linalg.lstsq(A, b, rcond=None)[0]


def dist_to_lines(p: np.ndarray, lines: list[tuple]) -> np.ndarray:
    return np.array([abs((p[0] - c[0]) * -d[1] + (p[1] - c[1]) * d[0]) for c, d in lines])


def refine_anchors(coarse: list[dict], segs_all: list[np.ndarray], stack: np.ndarray, a) -> list[dict]:
    """Each coarse anchor to the pixel, and split when its lines meet at two points.

    The coarse vote has 4 px cells and takes every segment within --assign-px: two ropes tied
    10 px apart on the roof edge (08/10 contact duet) come out as one anchor, and a ray from a
    point 10 px off a rope cannot follow it. Here each segment near the anchor becomes a sub-pixel
    line (fit_line on that frame's response); sequential RANSAC over pairs of lines from different
    frames finds the point most lines pass within --tol px of; what is left may make a second one.
    """
    rng = np.random.default_rng(0)
    out: list[dict] = []
    for an in coarse:
        lines, frames = [], []
        for fi, segs in enumerate(segs_all):
            near = segs[line_dists(an["x"], an["y"], segs) <= a.assign_px * 1.6] if len(segs) else segs
            for sg in near:
                fl = fit_line(stack[fi], sg)
                if fl is not None and fl[2] <= 1.5:
                    lines.append((fl[0], fl[1]))
                    frames.append(fi)
        frames = np.array(frames)
        left = np.arange(len(lines))
        found = []
        while len(left) >= 6 and len(found) < 3:
            best, best_in = None, None
            for _ in range(400):
                i, j = rng.choice(left, 2, replace=False)
                if frames[i] == frames[j] and len(set(frames[left])) > 1:
                    continue
                c1, d1 = lines[i]
                c2, d2 = lines[j]
                den = d1[0] * d2[1] - d1[1] * d2[0]
                if abs(den) < np.sin(np.radians(2.0)):
                    continue
                t = ((c2[0] - c1[0]) * d2[1] - (c2[1] - c1[1]) * d2[0]) / den
                p = c1 + t * d1
                if np.hypot(p[0] - an["x"], p[1] - an["y"]) > 3 * a.assign_px:
                    continue
                inl = left[dist_to_lines(p, [lines[k] for k in left]) <= a.tol]
                if best_in is None or len(inl) > len(best_in):
                    best, best_in = p, inl
            if best_in is None or len(best_in) < max(6, 0.15 * len(lines)):
                break
            p = point_of_lines([lines[k] for k in best_in])
            inl = left[dist_to_lines(p, [lines[k] for k in left]) <= a.tol]
            p = point_of_lines([lines[k] for k in inl])
            found.append((p, len(inl), len(set(frames[inl]))))
            left = np.setdiff1d(left, inl)
        if not found:
            out.append({**an, "refined": False})
            continue
        for p, n_in, n_fr in found:
            if any(np.hypot(p[0] - q["x"], p[1] - q["y"]) < a.tol * 2 for q in out):
                continue
            out.append({**an, "x": round(float(p[0]), 1), "y": round(float(p[1]), 1), "refined": True,
                        "lines": int(n_in), "line_frames": int(n_fr), "coarse": [an["x"], an["y"]]})
    return out


def validate_anchors(anchors: list[dict], stack: np.ndarray, w: int, h: int, a, bg_rays: int, nms: int):
    """Keep an anchor only if a rope of it swings: seen on >= --min-seen of the sampled frames, and
    the angle of its strongest rope spread over >= --min-swing degrees (10th to 90th percentile).
    A line on the façade that happens to pass through a false anchor does not move. Each kept
    anchor gets `zref`, the median z of its ropes, for the per-anchor threshold (--zrel)."""
    dil = np.ones((3, 3), np.uint8)
    for an in anchors:
        pol = Polar(an["x"], an["y"], w, h, a.span, a.dtheta)
        best_th, zs, seen = [], [], 0
        for r in stack:
            z, _, cover = pol.score(cv2.dilate(r, dil), bg_rays, a.min_len)
            pk = ray_peaks(z, cover, a.zmin, a.coverage, nms)
            if pk:
                seen += 1
                zs += [float(z[j]) for j in pk]
                best_th.append(float(pol.theta[max(pk, key=lambda j: z[j])]))
        swing = float(np.percentile(best_th, 90) - np.percentile(best_th, 10)) if best_th else 0.0
        an.update(seen=round(seen / len(stack), 3), swing=round(swing, 1),
                  zref=round(float(np.median(zs)), 1) if zs else 0.0)
        an["kept"] = an["seen"] >= a.min_seen and swing >= a.min_swing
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

    1. Each track predicts its next angle from its last two (the swing); peaks and
       tracks are paired greedily by predicted-angle distance within `gate`.
    2. v1.1 -- what is left on both sides is paired by ANGLE ORDER when the counts
       agree: ropes of one anchor keep their order unless they cross, so a camera
       stall (2 s blind, the ropes jump 20-30 degrees) keeps every rope's name.
    3. A peak still left starts a new track; a track unseen for `retire` samples ends.
    4. Merged ropes (contact): a track unseen while a seen rope of the same anchor is
       within `merge` degrees of its last angle is said to lie on it, for at most
       `coast` samples -- two dancers in contact hang on what looks like one rope.
    """

    def __init__(self, gate: float, retire: int, merge: float, coast: int):
        self.gate, self.retire, self.merge, self.coast = gate, retire, merge, coast
        self.tr: dict[int, dict] = {}  # id -> {theta, vel, miss}

    def assign(self, thetas: list[float], next_id) -> tuple[list[int], list[tuple[int, int]]]:
        """-> (an id per peak, [(hidden track id, index of the peak it lies on)])."""
        pred = {t: d["theta"] + float(np.clip(d["vel"], -15.0, 15.0)) for t, d in self.tr.items()}
        pairs = sorted((abs(pred[t] - th), j, t) for j, th in enumerate(thetas) for t in pred)
        ids = [-1] * len(thetas)
        used: set[int] = set()
        for cost, j, t in pairs:
            if cost > self.gate or ids[j] >= 0 or t in used:
                continue
            ids[j] = t
            used.add(t)
        left_p = sorted((thetas[j], j) for j in range(len(thetas)) if ids[j] < 0)
        left_t = sorted((pred[t], t) for t in self.tr if t not in used)
        if left_p and len(left_p) == len(left_t):
            # keep the order with the ropes already matched: the pairing must not cross one of them
            trial = {j: t for (_, j), (_, t) in zip(left_p, left_t)}
            order = sorted([(thetas[j], self.tr[t]["theta"]) for j, t in enumerate(ids) if t >= 0] +
                           [(thetas[j], self.tr[t]["theta"]) for j, t in trial.items()])
            olds = [o for _, o in order]
            if olds == sorted(olds):
                for j, t in trial.items():
                    ids[j] = t
                    used.add(t)
        hidden: list[tuple[int, int]] = []
        for t in list(self.tr):
            if t in used:
                continue
            d = self.tr[t]
            d["miss"] += 1
            d["vel"] = 0.0
            if d["miss"] <= self.coast and thetas:
                j = int(np.argmin([abs(th - d["theta"]) for th in thetas]))
                if abs(thetas[j] - d["theta"]) <= self.merge:
                    hidden.append((t, j))
                    d["theta"] = thetas[j]  # it moves with the rope it lies on
                    continue
            if d["miss"] > self.retire:
                del self.tr[t]
        for j, th in enumerate(thetas):
            if ids[j] < 0:
                ids[j] = next_id()
                self.tr[ids[j]] = {"theta": th, "vel": 0.0, "miss": 0}
            else:
                d = self.tr[ids[j]]
                d["vel"], d["theta"], d["miss"] = th - d["theta"], th, 0
        return ids, hidden


def on_rope(c: dict, q: dict, anchors: list[dict]) -> float:
    """Distance of rope c's end from rope q's line, when it lies along q's far half (or up to 60 px past
    q's end); else inf. Limit: two dancers one above the other on two nearly collinear ropes of one
    group would also pass -- the upper one is then carried as hidden on the lower one's rope."""
    ax, ay = anchors[q["k"]]["x"], anchors[q["k"]]["y"]
    dx, dy = q["ex"] - ax, q["ey"] - ay
    L = float(np.hypot(dx, dy)) or 1.0
    t = ((c["ex"] - ax) * dx + (c["ey"] - ay) * dy) / L
    if t > L + 60 or t < 0.5 * L:
        return float("inf")
    return abs((c["ex"] - ax) * dy - (c["ey"] - ay) * dx) / L


class Loaded:
    """Is somebody on this rope? Per rope, over its last `window` seen samples: loaded when at least
    `share` of them had a dancer at the end (foreground share >= fg_min). One frame decides nothing:
    on a white wall a white costume barely differs from the wall (08/10 mur2 6: the 10th percentile
    of a dancer's end at 0.07), while a spare rope stays near 0 (mur 5: median 0.005)."""

    def __init__(self, fg_min: float, window: int, share: float):
        self.fg_min, self.window, self.share = fg_min, window, share
        self.hist: dict = {}

    def __call__(self, rope, fg: float | None) -> int:
        hh = self.hist.setdefault(rope, [])
        if fg is not None:  # None: the rope is hidden on another one this sample
            hh.append(fg >= self.fg_min)
            del hh[:-self.window]
        return int(bool(hh) and sum(hh) / len(hh) >= self.share)


def relabel(run: Path, fg_min: float, window: int, share: float) -> None:
    """Re-decide `loaded` in a run's ends.csv (same rule as a run) and its summary's ropes_per_frame."""
    rows = list(csv.DictReader(open(run / "ends.csv")))
    lo = Loaded(fg_min, window, share)
    per_frame: dict[int, int] = {}
    for r in rows:
        r["loaded"] = lo(r["rope"], None if r["hidden"] == "1" else float(r["fg"]))
        per_frame[int(r["frame"])] = per_frame.get(int(r["frame"]), 0) + r["loaded"]
    with open(run / "ends.csv", "w", newline="") as f:
        wr = csv.DictWriter(f, fieldnames=list(rows[0]))
        wr.writeheader()
        wr.writerows(rows)
    summ = json.loads((run / "summary.json").read_text())
    n = summ["frames_read"]
    counts = list(per_frame.values()) + [0] * (n - len(per_frame))
    summ["ropes_per_frame"] = {str(k): int(v) for k, v in enumerate(np.bincount(counts, minlength=1))}
    summ.setdefault("params", {}).update(fg_min=fg_min, loaded_window=window, loaded_share=share, relabelled=True)
    (run / "summary.json").write_text(json.dumps(summ, indent=2))


def bright_blobs(gray: np.ndarray, level: int, min_area: int) -> np.ndarray:
    n, _, stats, cents = cv2.connectedComponentsWithStats((gray >= level).astype(np.uint8), 8)
    keep = [i for i in range(1, n) if stats[i, cv2.CC_STAT_AREA] >= min_area]
    return cents[keep].astype(np.float32) if keep else np.zeros((0, 2), np.float32)


# ---------------------------------------------------------------- main
def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video", nargs="?", help="the take (not needed with --relabel)")
    ap.add_argument("--start", type=int, default=0, help="first frame index")
    ap.add_argument("--frames", type=int, default=1110, help="frames spanned (container frames)")
    ap.add_argument("--step", type=int, default=3, help="ropes: keep every Nth frame")
    ap.add_argument("--anchor-step", type=int, default=9, help="anchors: keep every Nth frame")
    ap.add_argument("--anchor-frames", type=int, default=0,
                    help="anchors: N frames spread over the window instead of --anchor-step (0 = off)")
    ap.add_argument("--tol", type=float, default=3.0, help="anchor refinement: a line within this, px")
    ap.add_argument("--min-seen", type=float, default=0.2, help="anchor kept: a rope on this share of frames")
    ap.add_argument("--min-swing", type=float, default=1.5, help="anchor kept: its rope swings this, degrees "
                    "(false anchors on 08/10: 0.2-0.5; a nearly still dancer on mur2 4: 2.6)")
    ap.add_argument("--no-refine", action="store_true", help="v1 anchors (no refinement, no validation)")
    ap.add_argument("--zrel", type=float, default=0.3, help="a rope's least z vs its anchor's zref")
    ap.add_argument("--merge", type=float, default=2.0, help="a lost rope lies on a seen one within, degrees")
    ap.add_argument("--coast", type=int, default=30, help="... for at most this many samples")
    ap.add_argument("--group-px", type=float, default=40.0, help="anchors this close make one group")
    ap.add_argument("--bg-frames", type=int, default=150, help="background: median of N frames over the window")
    ap.add_argument("--bg-from", help="bg.png of another run of the same camera (a take where nobody moves)")
    ap.add_argument("--fg-level", type=int, default=20, help="loaded: a pixel this far from the background")
    ap.add_argument("--fg-min", type=float, default=0.05, help="loaded: share of such pixels at the rope's end")
    ap.add_argument("--loaded-window", type=int, default=12, help="loaded: over a rope's last N seen samples")
    ap.add_argument("--loaded-share", type=float, default=0.3, help="loaded: ... at least this share with a dancer")
    ap.add_argument("--relabel", action="store_true", help="only re-decide `loaded` in --out's ends.csv")
    ap.add_argument("--sat-level", type=int, default=245, help="saturated wall: grey level")
    ap.add_argument("--sat-walk", type=int, default=300, help="a rope's end walks on this far through saturated "
                    "wall to a dancer, px (0 = off)")
    ap.add_argument("--dup-deg", type=float, default=1.5, help="one rope seen from two anchors: angle within")
    ap.add_argument("--dup-px", type=float, default=4.0, help="... and its end this close to the other's line, px")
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
    if a.relabel:
        relabel(out, a.fg_min, a.loaded_window, a.loaded_share)
        return
    out.mkdir(parents=True, exist_ok=True)
    w, h = probe_size(a.video)

    bg_rays = max(3, int(round(2 * a.bg / a.dtheta)) | 1)
    nms = max(1, int(round(a.nms / a.dtheta)))

    # pass 1 -- anchors
    candidates: list[dict] = []
    if a.anchors:
        anchors = [{"x": float(p.split(",")[0]), "y": float(p.split(",")[1]), "source": "given"}
                   for p in a.anchors.split(";") if p.strip()]
    elif a.anchors_from:
        prev = json.loads(Path(a.anchors_from).read_text())
        anchors = [{"x": an["x"], "y": an["y"], "zref": an.get("zref", 0.0), "source": a.anchors_from}
                   for an in prev["anchors"] if an.get("kept", True)]
    else:
        astep = max(1, a.frames // a.anchor_frames) if a.anchor_frames else a.anchor_step
        stack = np.stack([line_response(g, a.ksize)
                          for _, g in read_frames(a.video, a.start, a.frames, astep)])
        med, noise = zscore_stack(stack, a.noise_floor)
        segs_all = []
        for r in stack:
            zimg = (r.astype(np.float32) - med) / noise
            segs_all.append(segments((zimg >= a.z).astype(np.uint8) * 255, a.votes, a.hough_len, a.max_gap))
        del med, noise
        coarse = find_anchors(segs_all, w, h, a)
        for an in coarse:
            an["source"] = "moving lines"
        if a.no_refine:
            anchors = coarse
        else:
            candidates = validate_anchors(refine_anchors(coarse, segs_all, stack, a), stack, w, h, a, bg_rays, nms)
            anchors = [an for an in candidates if an["kept"]]
        del stack
    if not anchors:
        print(json.dumps(candidates, indent=1))
        raise SystemExit("no anchor found")
    if len(anchors) > 1:
        xs = [an["x"] for an in anchors]
        ys = [an["y"] for an in anchors]
        key = "y" if (max(ys) - min(ys)) >= (max(xs) - min(xs)) else "x"
        anchors.sort(key=lambda an: an[key])

    # the empty wall, to tell a loaded rope (a dancer at its end) from a spare one (nobody: it runs on
    # to the edge of the lit wall, or lies where the dancer who left pulled it): half size, the median
    # of --bg-frames frames spread over the window, or --bg-from another take of the same camera
    if a.bg_from:
        bg = cv2.imread(a.bg_from, cv2.IMREAD_GRAYSCALE)
    else:
        bstep = max(1, a.frames // max(1, a.bg_frames))
        bg = np.median(np.stack([cv2.resize(g, (w // 2, h // 2), interpolation=cv2.INTER_AREA)
                                 for _, g in read_frames(a.video, a.start, a.frames, bstep)]), axis=0).astype(np.uint8)
    cv2.imwrite(str(out / "bg.png"), bg)
    bg16 = bg.astype(np.int16)
    yy, xx = np.mgrid[-20:21, -20:21]
    disc = (xx ** 2 + yy ** 2) <= 400
    dxs, dys = xx[disc], yy[disc]

    def fg_share(gh: np.ndarray, ex: float, ey: float, theta: float) -> float:
        """Share of foreground pixels in a 40 px (full size) disc centred 20 px past the rope's end."""
        t = np.radians(theta)
        cx, cy = ex / 2 + 10 * np.cos(t), ey / 2 + 10 * np.sin(t)
        X = np.clip(np.rint(cx + dxs).astype(int), 0, w // 2 - 1)
        Y = np.clip(np.rint(cy + dys).astype(int), 0, h // 2 - 1)
        return float((np.abs(gh[Y, X].astype(np.int16) - bg16[Y, X]) >= a.fg_level).mean())

    # pass 2 -- ropes, frame by frame (streamed)
    polars = [Polar(an["x"], an["y"], w, h, a.span, a.dtheta) for an in anchors]
    zthr = [max(a.zmin, a.zrel * float(an.get("zref", 0.0))) for an in anchors]
    # anchors closer than --group-px make one group: their ropes are pooled, a rope seen from two of
    # them is kept once (the higher z), and the group's ropes are followed together by their angle
    # seen from the group's centre (08/10 contact duet: two ropes tied ~20 px apart on the roof edge)
    group = list(range(len(anchors)))
    for k in range(len(anchors)):
        for m in range(k):
            if np.hypot(anchors[k]["x"] - anchors[m]["x"], anchors[k]["y"] - anchors[m]["y"]) <= a.group_px:
                old, new = group[k], group[m]
                group = [new if gg == old else gg for gg in group]
    gids = sorted(set(group))
    group = [gids.index(gg) for gg in group]
    for k, an in enumerate(anchors):
        an["group"] = group[k] + 1
    gcent = [np.mean([[anchors[k]["x"], anchors[k]["y"]] for k in range(len(anchors)) if group[k] == gg], axis=0)
             for gg in range(len(gids))]
    tracks = [Tracks(a.gate, a.retire, a.merge, a.coast) for _ in gids]
    is_loaded = Loaded(a.fg_min, a.loaded_window, a.loaded_share)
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
        for k, tid, ex, ey, loaded in here:
            an = anchors[k]
            if not loaded:  # a spare rope: nobody at its end
                cv2.line(canvas, (int(an["x"]) + pad, int(an["y"]) + pad), (int(ex) + pad, int(ey) + pad),
                         (128, 128, 128), 1, cv2.LINE_AA)
                continue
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
        gh = cv2.resize(g, (w // 2, h // 2), interpolation=cv2.INTER_AREA)
        blobs = bright_blobs(g, a.blob_level, a.blob_area)
        here = []
        cands: list[list[dict]] = [[] for _ in gids]
        for k, pol in enumerate(polars):
            z, end_r, cover = pol.score(rd, bg_rays, a.min_len)
            sino[k].append(np.where(np.isfinite(z), z, 0.0).astype(np.float32))
            for j in ray_peaks(z, cover, zthr[k], a.coverage, nms):
                ex, ey = pol.point(float(pol.theta[j]), float(end_r[j]))
                gc = gcent[group[k]]
                th = float(pol.theta[j])
                gth = float(np.degrees(np.arctan2(ey - gc[1], ex - gc[0])))
                gth = th + ((gth - th + 180.0) % 360.0 - 180.0)  # no wrap at +-180 (roof on the right)
                cands[group[k]].append({"k": k, "theta": th, "z": float(z[j]),
                                        "cover": float(cover[j]), "end_r": float(end_r[j]), "ex": ex, "ey": ey,
                                        "gth": gth})
        for gg, cs in enumerate(cands):
            kept: list[dict] = []
            for c in sorted(cs, key=lambda c: -c["z"]):
                # the same rope seen from a second anchor of the group: its end lies on the kept rope's
                # line (within --dup-px), wherever along it (the worse anchor stops it short)
                if any(abs(c["gth"] - q["gth"]) <= a.dup_deg and min(on_rope(c, q, anchors), on_rope(q, c, anchors)) <= a.dup_px
                       for q in kept):
                    continue
                kept.append(c)
            kept.sort(key=lambda c: c["gth"])
            for c in kept:
                c["fg"] = fg_share(gh, c["ex"], c["ey"], c["theta"])
                c["ext"] = 0.0
                if c["fg"] < a.fg_min and a.sat_walk > 0:
                    # the rope ran into saturated wall (a white light pool, 08/10 mur2 8) and vanished there:
                    # walk on along the ray while the wall is saturated; a dancer met there ends the rope
                    pol = polars[c["k"]]
                    t = np.radians(c["theta"])
                    for step in range(4, a.sat_walk + 1, 4):
                        x, y = c["ex"] + np.cos(t) * step, c["ey"] + np.sin(t) * step
                        if not (0 <= x < w and 0 <= y < h):
                            break
                        if gh[int(y) // 2, int(x) // 2] >= a.sat_level:
                            continue
                        f2 = fg_share(gh, x, y, c["theta"])
                        if f2 >= a.fg_min:
                            c["ex"], c["ey"], c["fg"], c["ext"] = x, y, f2, float(step)
                            c["end_r"] += step
                        break
            ids, hidden = tracks[gg].assign([c["gth"] for c in kept], next_id)
            mine = [(c, tid, 0) for c, tid in zip(kept, ids)] + [(kept[p], tid, 1) for tid, p in hidden]
            mine.sort(key=lambda m: (m[0]["gth"], m[2]))
            for order, (c, tid, hid) in enumerate(mine):
                rope_of[tid] = c["k"]
                ex, ey = c["ex"], c["ey"]
                bd = float(np.hypot(blobs[:, 0] - ex, blobs[:, 1] - ey).min()) if len(blobs) else float("nan")
                loaded = is_loaded(str(tid), None if hid else c["fg"])
                rows.append({"frame": i, "group": gg + 1, "anchor": c["k"] + 1, "rope": tid, "order": order + 1,
                             "hidden": hid, "loaded": loaded, "fg": round(c["fg"], 3),
                             "theta": round(c["theta"], 2), "z": round(c["z"], 1),
                             "cover": round(c["cover"], 2), "end_r": round(c["end_r"], 1), "ext": c["ext"],
                             "end_x": round(ex, 1), "end_y": round(ey, 1), "blob_dist": round(bd, 1)})
                here.append((c["k"], tid, ex, ey, loaded))
        counts.append(sum(1 for hh in here if hh[4]))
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
        "anchors": anchors, "anchor_candidates": candidates,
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
