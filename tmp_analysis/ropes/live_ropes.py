#!/usr/bin/env python3
"""Rope finder, live shape (walldance#t-087, step A: a cheap way to run it).

v1.1 (rope_finder.py) per frame, with its anchors and empty-wall picture learned beforehand (its
summary.json and bg.png), and the heavy part -- the line response and the per-ray prefix score -- in torch,
so it runs on the GPU or on the CPU:

  * line response: Gaussian 0.8, then a 7x7 closing (square here, an ellipse in v1.1), dilated 3x3;
  * per anchor, every ray of the span (or, with --window W, only rays within W degrees of a rope seen at the
    previous sample, plus the whole span every --full-every samples and whenever no rope is followed);
  * the noise sigma from a fixed subsample of the in-frame ray pixels (v1.1: all of them);
  * peaks, the group's dedup, the loaded check, the saturated walk and the tracks as v1.1 (imported).

  live_ropes.py <take> --from <v1.1 run dir> --out <dir> [--device cuda|cpu] [--window 0] [--step 3]
                [--frames N] [--half]

Writes ends.csv / summary.json in rope_finder's format (score_ropes.py reads them) and timing.json: per stage
milliseconds per sample (decode excluded: a live frame comes from the camera).
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from pathlib import Path

import cv2
import numpy as np
import torch
import torch.nn.functional as F

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rope_finder as RF  # noqa: E402


class TorchPolar:
    """Rays from one anchor as gather indices on the device; score() = Polar.score on a subset of rays."""

    def __init__(self, ax, ay, w, h, span, dtheta, dev, scale=1.0):
        self.ax, self.ay, self.dev, self.scale = ax, ay, dev, scale
        centre = np.degrees(np.arctan2(h / 2 - ay, w / 2 - ax))
        self.theta = np.arange(centre - span, centre + span + 1e-9, dtheta)
        wi, hi = int(round(w * scale)), int(round(h * scale))
        sax, say = ax * scale, ay * scale
        rmax = int(np.hypot(wi, hi) + np.hypot(min(sax, 0) - max(sax - wi, 0), min(say, 0) - max(say - hi, 0))) + 2
        r = np.arange(0, rmax, 1.0, dtype=np.float32)
        t = np.radians(self.theta).astype(np.float32)
        xi = np.rint(sax + np.cos(t)[:, None] * r[None, :]).astype(np.int64)
        yi = np.rint(say + np.sin(t)[:, None] * r[None, :]).astype(np.int64)
        inside = (xi >= 0) & (xi < wi) & (yi >= 0) & (yi < hi)
        # drop the columns no ray has in frame (a far anchor's long outside prefix stays: it carries n = 0)
        cols = np.flatnonzero(inside.any(axis=0))
        last = int(cols.max()) + 1 if cols.size else 1
        inside, xi, yi = inside[:, :last], xi[:, :last], yi[:, :last]
        self.flat = torch.from_numpy(np.where(inside, yi * wi + xi, 0)).to(dev)
        self.insf = torch.from_numpy(inside.astype(np.float32)).to(dev)
        self.inside = self.insf > 0
        self.n = torch.cumsum(self.insf, dim=1)
        g = torch.Generator().manual_seed(0)
        ins_idx = torch.nonzero(torch.from_numpy(inside.ravel())).squeeze(1)
        pick = ins_idx[torch.randperm(ins_idx.numel(), generator=g)[:40000]]
        self.sub = pick.to(dev)  # flat indices into the (rays x r) grid, for sigma

    def score(self, resp, bg_rays, min_len, rows=None):
        """-> (z, end_r, cover) as numpy over the rays `rows` (None = all), r in full-size px."""
        flat, insf, n, inside = self.flat, self.insf, self.n, self.inside
        if rows is not None:
            rr = torch.as_tensor(rows, device=self.dev)
            flat, insf, n, inside = flat[rr], insf[rr], n[rr], inside[rr]
        p = resp.reshape(-1)[flat] * insf
        pad = bg_rays // 2
        num = F.avg_pool2d(p[None, None], (bg_rays, 1), stride=1, padding=(pad, 0))[0, 0]
        den = F.avg_pool2d(insf[None, None], (bg_rays, 1), stride=1, padding=(pad, 0))[0, 0]
        d = (p - num / den.clamp_min(1e-3)) * insf
        if rows is None:
            vals = d.reshape(-1)[self.sub]
        else:
            vals = d[inside]
            if vals.numel() > 40000:
                vals = vals[:: vals.numel() // 40000 + 1]
        med = vals.median()
        sigma = (1.4826 * (vals - med).abs().median()).clamp_min(1e-3)  # stays on the device
        cs = torch.cumsum(d, dim=1)
        z = cs / (sigma * torch.sqrt(n.clamp_min(1.0)))
        z = torch.where(n < min_len * self.scale, torch.full_like(z, -float("inf")), z)
        best = torch.argmax(z, dim=1)
        ar = torch.arange(best.numel(), device=self.dev)
        zbest = z[ar, best]
        pos = torch.cumsum(((d > 0) & inside).float(), dim=1)
        cover = pos[ar, best] / n[ar, best].clamp_min(1.0)
        out = torch.stack([zbest, best.float() / self.scale, cover]).cpu().numpy()  # one transfer
        return out[0], out[1], out[2]

    def point(self, theta_deg, r):
        t = np.radians(theta_deg)
        return self.ax + np.cos(t) * r, self.ay + np.sin(t) * r


def response(g_t, dev):
    """Line response on the device, float 0..255 (v1.1: (closing - blurred) x 8, then a 3x3 dilation)."""
    x = g_t[None, None]
    ax = torch.arange(-2, 3, device=dev, dtype=torch.float32)
    k = torch.exp(-(ax ** 2) / (2 * 0.8 ** 2))
    k = k / k.sum()
    x = F.conv2d(F.pad(x, (2, 2, 0, 0), mode="replicate"), k.view(1, 1, 1, 5))
    x = F.conv2d(F.pad(x, (0, 0, 2, 2), mode="replicate"), k.view(1, 1, 5, 1))
    dil = F.max_pool2d(F.pad(x, (3, 3, 3, 3), mode="replicate"), 7, stride=1)
    closed = -F.max_pool2d(F.pad(-dil, (3, 3, 3, 3), mode="replicate"), 7, stride=1)
    r = ((closed - x) * 8.0).clamp(0, 255)
    r = F.max_pool2d(F.pad(r, (1, 1, 1, 1), mode="replicate"), 3, stride=1)
    return r[0, 0]


class CvPolar:
    """The CPU backend: the rays as cv2.remap maps (nearest pixel, every `rstep` px along a ray), numpy after."""

    def __init__(self, ax, ay, w, h, span, dtheta, rstep=2, scale=1.0):
        self.ax, self.ay, self.rstep, self.scale = ax, ay, rstep, scale
        centre = np.degrees(np.arctan2(h / 2 - ay, w / 2 - ax))
        self.theta = np.arange(centre - span, centre + span + 1e-9, dtheta)
        wi, hi = int(round(w * scale)), int(round(h * scale))
        sax, say = ax * scale, ay * scale
        rmax = int(np.hypot(wi, hi) + np.hypot(min(sax, 0) - max(sax - wi, 0), min(say, 0) - max(say - hi, 0))) + 2
        r = np.arange(0, rmax, rstep, dtype=np.float32)
        t = np.radians(self.theta).astype(np.float32)
        mx = sax + np.cos(t)[:, None] * r[None, :]
        my = say + np.sin(t)[:, None] * r[None, :]
        inside = (np.rint(mx) >= 0) & (np.rint(mx) < wi) & (np.rint(my) >= 0) & (np.rint(my) < hi)
        cols = np.flatnonzero(inside.any(axis=0))
        first, last = (int(cols.min()), int(cols.max()) + 1) if cols.size else (0, 1)
        # the columns before any ray enters the frame carry nothing: start there (r offset kept)
        self.c0 = first
        self.mx = np.ascontiguousarray(mx[:, first:last]).astype(np.float32)
        self.my = np.ascontiguousarray(my[:, first:last]).astype(np.float32)
        self.inside = inside[:, first:last]
        self.insf = self.inside.astype(np.float32)
        self.n = np.cumsum(self.insf, axis=1)
        self.den, self.den_k, self.inv, self.box = None, None, None, None

    def _cache(self, bg_rays, min_len):
        if self.den_k != (bg_rays, min_len):
            self.den = np.maximum(cv2.blur(self.insf, (1, bg_rays), borderType=cv2.BORDER_REFLECT), 1e-3)
            # z = cumsum * inv / sigma; inv is 0 where the in-frame prefix is shorter than min_len (v1.1: -inf;
            # a real rope has z > 0, so the argmax and the peaks are the same)
            inv = np.sqrt(self.rstep) / np.sqrt(np.maximum(self.n, 1.0))
            inv[self.n * self.rstep < min_len * self.scale] = 0.0
            self.inv = inv.astype(np.float32)
            self.den_k = (bg_rays, min_len)
            ins = np.flatnonzero(self.inside.any(axis=1))
            xs = np.where(self.inside, self.mx, np.nan)
            ys = np.where(self.inside, self.my, np.nan)
            with np.errstate(all="ignore"):
                self.box = np.stack([np.nanmin(xs, 1), np.nanmax(xs, 1), np.nanmin(ys, 1), np.nanmax(ys, 1)], 1)
            self.box[~np.isin(np.arange(len(self.theta)), ins)] = np.nan

    def roi(self, rows):
        """Bounding box (x0, x1, y0, y1) of the in-frame points of these rays, in the response's px."""
        b = self.box[rows]
        return np.nanmin(b[:, 0]), np.nanmax(b[:, 1]), np.nanmin(b[:, 2]), np.nanmax(b[:, 3])

    def score(self, resp, bg_rays, min_len, rows=None, zmin=None, sigma=None):
        """-> (z, end_r, cover) over the rays `rows` (None = all); cover only where z >= zmin (else 0).
        `sigma` given: the noise level to use (else estimated here, kept in self.last_sigma)."""
        self._cache(bg_rays, min_len)
        if rows is None:
            blocks = [(0, len(self.theta))]
        else:  # contiguous runs of the asked rays
            br = np.flatnonzero(np.diff(rows) != 1)
            starts = np.r_[rows[0], rows[br + 1]]
            ends = np.r_[rows[br], rows[-1]] + 1
            blocks = list(zip(starts, ends))
        ds, sub = [], []
        for lo, hi in blocks:
            p = cv2.remap(resp, self.mx[lo:hi], self.my[lo:hi], cv2.INTER_NEAREST, borderMode=cv2.BORDER_CONSTANT,
                          borderValue=0).astype(np.float32)
            insf = self.insf[lo:hi]
            p *= insf
            d = p - cv2.blur(p, (1, bg_rays), borderType=cv2.BORDER_REFLECT) / self.den[lo:hi]
            d *= insf
            ds.append(d)
            if sigma is None:
                sub.append(d[::3, ::5][self.inside[lo:hi][::3, ::5]])
        if sigma is None:
            vals = np.concatenate(sub)
            med = np.median(vals) if vals.size else 0.0
            sigma = max(float(1.4826 * np.median(np.abs(vals - med))), 1e-3) if vals.size else 1.0
        self.last_sigma = sigma
        zs, rs, cvs = [], [], []
        for (lo, hi), d in zip(blocks, ds):
            z = np.cumsum(d, axis=1)
            z *= self.inv[lo:hi]
            best = np.argmax(z, axis=1)
            ar = np.arange(len(best))
            zb = z[ar, best] / sigma
            cover = np.zeros(len(best), np.float32)
            cand = ar if zmin is None else np.flatnonzero(zb >= zmin)
            if len(cand):
                col = np.arange(d.shape[1])
                m = (d[cand] > 0) & self.inside[lo:hi][cand] & (col[None, :] <= best[cand, None])
                cover[cand] = m.sum(axis=1) / np.maximum(self.n[lo:hi][cand, best[cand]], 1.0)
            zs.append(zb), cvs.append(cover)
            rs.append((best + self.c0).astype(np.float32) * self.rstep / self.scale)
        return np.concatenate(zs), np.concatenate(rs), np.concatenate(cvs)

    def point(self, theta_deg, r):
        t = np.radians(theta_deg)
        return self.ax + np.cos(t) * r, self.ay + np.sin(t) * r


def cv_response(g):
    """v1.1's line response on uint8 with OpenCV: blur 0.8, 7x7 elliptic closing, x 8, 3x3 dilation."""
    b = cv2.GaussianBlur(g, (0, 0), 0.8)
    closed = cv2.morphologyEx(b, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7)))
    r = cv2.multiply(cv2.subtract(closed, b), 8)
    return cv2.dilate(r, np.ones((3, 3), np.uint8))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("video")
    ap.add_argument("--from", dest="src", required=True, help="a v1.1 run dir: its anchors and bg.png")
    ap.add_argument("--out", required=True)
    ap.add_argument("--device", default="cuda")
    ap.add_argument("--window", type=float, default=0.0, help="rays within this of a followed rope (0 = all)")
    ap.add_argument("--full-every", type=int, default=10, help="with --window: the whole span every N samples")
    ap.add_argument("--half", action="store_true", help="response and rays at half size")
    ap.add_argument("--start", type=int, default=0)
    ap.add_argument("--frames", type=int, default=None)
    ap.add_argument("--step", type=int, default=3)
    ap.add_argument("--threads", type=int, default=0, help="torch / OpenCV CPU threads (0 = their default)")
    ap.add_argument("--held-sigma", type=int, default=1, help="cv: windows use the last discovery's noise (0 = own)")
    ap.add_argument("--keep-lost", type=int, default=5, help="with --window: a missed rope's window kept, samples")
    ap.add_argument("--no-roi", action="store_true", help="cv backend: the line response on the whole frame")
    ap.add_argument("--rstep", type=int, default=2, help="cv backend: px between two samples along a ray")
    ap.add_argument("--coarse", type=float, default=0.5,
                    help="cv backend with --window: discovery scans at this ray spacing, deg (0 = fine full scans)")
    a = ap.parse_args()
    if a.threads:
        torch.set_num_threads(a.threads)
        cv2.setNumThreads(a.threads)

    src = Path(a.src)
    summ = json.loads((src / "summary.json").read_text())
    P = dict(summ["params"])
    P.setdefault("sat_walk", 0)      # runs made before the saturated walk existed had none
    P.setdefault("sat_level", 245)
    anchors = [an for an in summ["anchors"] if an.get("kept", True)]
    w, h = RF.probe_size(a.video)
    frames = a.frames or int(summ["last"]) + 1
    dev = torch.device("cpu" if a.device == "cv" else a.device)
    scale = 0.5 if a.half else 1.0
    dtheta = P["dtheta"]
    bg_rays = max(3, int(round(2 * P["bg"] / dtheta)) | 1)
    nms = max(1, int(round(P["nms"] / dtheta)))
    span = P["span"]

    bg = cv2.imread(str(src / "bg.png"), cv2.IMREAD_GRAYSCALE)
    bg16 = bg.astype(np.int16)
    yy, xx = np.mgrid[-20:21, -20:21]
    disc = (xx ** 2 + yy ** 2) <= 400
    dxs, dys = xx[disc], yy[disc]

    def fg_share(gh, ex, ey, theta):
        t = np.radians(theta)
        cx, cy = ex / 2 + 10 * np.cos(t), ey / 2 + 10 * np.sin(t)
        X = np.clip(np.rint(cx + dxs).astype(int), 0, w // 2 - 1)
        Y = np.clip(np.rint(cy + dys).astype(int), 0, h // 2 - 1)
        return float((np.abs(gh[Y, X].astype(np.int16) - bg16[Y, X]) >= P["fg_level"]).mean())

    cvb = a.device == "cv"
    if cvb:
        polars = [CvPolar(an["x"], an["y"], w, h, span, dtheta, a.rstep, scale) for an in anchors]
    else:
        polars = [TorchPolar(an["x"], an["y"], w, h, span, dtheta, dev, scale) for an in anchors]
    zthr = [max(P["zmin"], P["zrel"] * float(an.get("zref", 0.0))) for an in anchors]
    group = [int(an.get("group", k + 1)) - 1 for k, an in enumerate(anchors)]
    gids = sorted(set(group))
    group = [gids.index(gg) for gg in group]
    gcent = [np.mean([[anchors[k]["x"], anchors[k]["y"]] for k in range(len(anchors)) if group[k] == gg], axis=0)
             for gg in range(len(gids))]
    tracks = [RF.Tracks(P["gate"], P["retire"], P["merge"], P["coast"]) for _ in gids]
    is_loaded = RF.Loaded(P["fg_min"], P["loaded_window"], P["loaded_share"])
    counter = [0]

    def next_id():
        counter[0] += 1
        return counter[0]

    last_theta: list[list[float]] = [[] for _ in anchors]  # per anchor, the rope angles of the last sample
    seed_age: list[list[tuple]] = [[] for _ in anchors]    # ... with the samples since each was last seen
    force_disc = False
    sig: list = [None for _ in anchors]                       # per anchor, the noise of the last discovery scan
    win_rows = max(1, int(round(a.window / dtheta))) if a.window > 0 else 0
    seed_rows = max(1, int(round(1.5 / dtheta)))
    coarse = None
    if cvb and win_rows and a.coarse:
        coarse = [CvPolar(an["x"], an["y"], w, h, span, a.coarse, 4, scale) for an in anchors]
    bg_c = max(3, int(round(2 * P["bg"] / max(a.coarse, 1e-6))) | 1)
    nms_c = max(1, int(round(P["nms"] / max(a.coarse, 1e-6))))
    resp_canvas = None
    roi_share: list[float] = []

    def rows_for(pol, seeds):
        if not seeds:
            return None
        sel = np.unique(np.concatenate([np.arange(x - r, x + r + 1)
                                        for x, r in ((int(round((t - pol.theta[0]) / dtheta)), r) for t, r in seeds)]))
        sel = sel[(sel >= 0) & (sel < len(pol.theta))]
        return sel if len(sel) else None

    rows_out: list[dict] = []
    tm = {"upload": [], "response": [], "rays": [], "rest": [], "total": [], "rays_scored": []}
    idx = []
    sync = (lambda: torch.cuda.synchronize()) if dev.type == "cuda" else (lambda: None)
    for si, (i, g) in enumerate(RF.read_frames(a.video, a.start, frames, a.step)):
        idx.append(i)
        t0 = time.perf_counter()
        plan = None
        disc = si % a.full_every == 0 or force_disc
        force_disc = False
        if cvb:
            gg_ = cv2.resize(g, (w // 2, h // 2), interpolation=cv2.INTER_AREA) if a.half else g
            t1 = time.perf_counter()
            if win_rows and coarse is not None and not disc and resp_canvas is not None and not a.no_roi:
                # between discovery samples only the followed ropes' windows are read: the line response is
                # computed in their bounding box only (16 px of context: blur 3 + closing 6 + dilation 1), the rest of the canvas is stale
                plan, boxes = [], []
                for k, pol in enumerate(polars):
                    rws = rows_for(pol, [(t, win_rows) for t in last_theta[k]])
                    plan.append(rws)
                    if rws is not None:
                        pol._cache(bg_rays, P["min_len"])
                        boxes.append(pol.roi(rws))
                if boxes:
                    hh_, ww_ = gg_.shape
                    x0 = max(0, int(min(b[0] for b in boxes)) - 16)
                    x1 = min(ww_, int(max(b[1] for b in boxes)) + 17)
                    y0 = max(0, int(min(b[2] for b in boxes)) - 16)
                    y1 = min(hh_, int(max(b[3] for b in boxes)) + 17)
                    resp_canvas[y0:y1, x0:x1] = cv_response(gg_[y0:y1, x0:x1])
                    roi_share.append((x1 - x0) * (y1 - y0) / (hh_ * ww_))
                resp = resp_canvas
            else:
                resp = resp_canvas = cv_response(gg_)
                roi_share.append(1.0)
        else:
            gt = torch.from_numpy(g).to(dev, non_blocking=True).float()
            if a.half:
                gt = F.avg_pool2d(gt[None, None], 2)[0, 0]
            sync(); t1 = time.perf_counter()
            resp = response(gt, dev)
        sync(); t2 = time.perf_counter()
        cands: list[list[dict]] = [[] for _ in gids]
        nr = 0
        for k, pol in enumerate(polars):
            rows = None
            if plan is not None:
                rows = plan[k]
                if rows is None:
                    last_theta[k] = []
                    continue
            elif win_rows:
                seeds = [(t, win_rows) for t in last_theta[k]]
                if coarse is not None and (not last_theta[k] or disc):
                    # discovery: a coarse scan of the whole span; a peak away from the followed ropes seeds
                    # a narrow fine window
                    cp = coarse[k]
                    zc, _, cc = cp.score(resp, bg_c, P["min_len"], None, zthr[k])
                    sig[k] = cp.last_sigma
                    for j in RF.ray_peaks(zc, cc, zthr[k], P["coverage"], nms_c):
                        t = float(cp.theta[j])
                        if all(abs(t - q) > a.window for q in last_theta[k]):
                            seeds.append((t, seed_rows))
                    nr += len(cp.theta)
                elif coarse is None and disc:
                    seeds = []
                if seeds:
                    sel = np.unique(np.concatenate([
                        np.arange(x - r, x + r + 1)
                        for x, r in ((int(round((t - pol.theta[0]) / dtheta)), r) for t, r in seeds)]))
                    rows = sel[(sel >= 0) & (sel < len(pol.theta))]
                    if not len(rows):
                        last_theta[k] = []
                        continue
                elif coarse is not None:
                    last_theta[k] = []
                    continue
            if cvb:
                z, end_r, cover = pol.score(resp, bg_rays, P["min_len"], rows, zthr[k],
                                            sig[k] if (a.held_sigma and rows is not None) else None)
            else:
                z, end_r, cover = pol.score(resp, bg_rays, P["min_len"], rows)
            th_all = pol.theta if rows is None else pol.theta[rows]
            nr += len(th_all)
            found = []
            for j in RF.ray_peaks(z, cover, zthr[k], P["coverage"], nms):
                ex, ey = pol.point(float(th_all[j]), float(end_r[j]))
                gc = gcent[group[k]]
                th = float(th_all[j])
                gth = float(np.degrees(np.arctan2(ey - gc[1], ex - gc[0])))
                gth = th + ((gth - th + 180.0) % 360.0 - 180.0)
                cands[group[k]].append({"k": k, "theta": th, "z": float(z[j]), "cover": float(cover[j]),
                                        "end_r": float(end_r[j]), "ex": ex, "ey": ey, "gth": gth})
                found.append(th)
            # a rope missed at this sample keeps its window for --keep-lost samples (a dim frame, a hand on it)
            ages = dict(seed_age[k])
            nxt = [(t, 0) for t in found]
            for t in last_theta[k]:
                if ages.get(t, 0) == 0 and all(abs(t - q) > a.window / 2 for q in found):
                    force_disc = True  # a followed rope missed (a camera stall, a fast swing): look everywhere next
                age = ages.get(t, 0) + 1
                if age <= a.keep_lost and all(abs(t - q) > a.window / 2 for q in found):
                    nxt.append((t, age))
            seed_age[k] = nxt
            last_theta[k] = [t for t, _ in nxt]
        sync(); t3 = time.perf_counter()
        gh = cv2.resize(g, (w // 2, h // 2), interpolation=cv2.INTER_AREA)
        for gg, cs in enumerate(cands):
            kept = []
            for c in sorted(cs, key=lambda c: -c["z"]):
                if any(abs(c["gth"] - q["gth"]) <= P["dup_deg"]
                       and min(RF.on_rope(c, q, anchors), RF.on_rope(q, c, anchors)) <= P["dup_px"] for q in kept):
                    continue
                kept.append(c)
            kept.sort(key=lambda c: c["gth"])
            for c in kept:
                c["fg"] = fg_share(gh, c["ex"], c["ey"], c["theta"])
                c["ext"] = 0.0
                if c["fg"] < P["fg_min"] and P["sat_walk"] > 0:
                    t = np.radians(c["theta"])
                    for stp in range(4, P["sat_walk"] + 1, 4):
                        x, y = c["ex"] + np.cos(t) * stp, c["ey"] + np.sin(t) * stp
                        if not (0 <= x < w and 0 <= y < h):
                            break
                        if gh[int(y) // 2, int(x) // 2] >= P["sat_level"]:
                            continue
                        f2 = fg_share(gh, x, y, c["theta"])
                        if f2 >= P["fg_min"]:
                            c["ex"], c["ey"], c["fg"], c["ext"] = x, y, f2, float(stp)
                            c["end_r"] += stp
                        break
            ids, hidden = tracks[gg].assign([c["gth"] for c in kept], next_id)
            mine = [(c, tid, 0) for c, tid in zip(kept, ids)] + [(kept[p], tid, 1) for tid, p in hidden]
            mine.sort(key=lambda m: (m[0]["gth"], m[2]))
            for order, (c, tid, hid) in enumerate(mine):
                loaded = is_loaded(str(tid), None if hid else c["fg"])
                rows_out.append({"frame": i, "group": gg + 1, "anchor": c["k"] + 1, "rope": tid, "order": order + 1,
                                 "hidden": hid, "loaded": loaded, "fg": round(c["fg"], 3),
                                 "theta": round(c["theta"], 2), "z": round(c["z"], 1), "cover": round(c["cover"], 2),
                                 "end_r": round(c["end_r"], 1), "ext": c["ext"],
                                 "end_x": round(c["ex"], 1), "end_y": round(c["ey"], 1)})
        t4 = time.perf_counter()
        for key, v in (("upload", t1 - t0), ("response", t2 - t1), ("rays", t3 - t2), ("rest", t4 - t3),
                       ("total", t4 - t0)):
            tm[key].append(v * 1000)
        tm["rays_scored"].append(nr)

    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "ends.csv", "w", newline="") as fh:
        wr = csv.DictWriter(fh, fieldnames=list(rows_out[0]) if rows_out else ["frame"])
        wr.writeheader()
        wr.writerows(rows_out)
    s2 = dict(summ)
    s2.update({"video": a.video, "first": idx[0], "last": idx[-1], "frames_list": idx,
               "params": dict(P, step=a.step), "live": {"device": a.device, "rstep": a.rstep, "window": a.window,
                                                        "full_every": a.full_every, "half": a.half,
                                                        "coarse": a.coarse}})
    (out / "summary.json").write_text(json.dumps(s2, indent=1))
    skip = min(5, len(tm["total"]) - 1)  # the first samples warm the device up
    res = {k: {"median": round(float(np.median(v[skip:])), 2), "mean": round(float(np.mean(v[skip:])), 2),
               "p95": round(float(np.percentile(v[skip:], 95)), 2)} for k, v in tm.items()}
    res["samples"] = len(idx)
    if roi_share:
        res["response_area_share"] = round(float(np.mean(roi_share)), 3)
    res["device"] = (torch.cuda.get_device_name(0) if dev.type == "cuda"
                     else f"opencv x{cv2.getNumThreads()}" if cvb else f"torch cpu x{torch.get_num_threads()}")
    (out / "timing.json").write_text(json.dumps(res, indent=1))
    print(json.dumps(res))


if __name__ == "__main__":
    main()
