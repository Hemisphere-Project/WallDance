#!/usr/bin/env python3
"""Score the OSC-emitted stream against sparse hand labels: the Cordée KPI (Plan Cordée rev 2, B2 ① ②).

M1 (``truth_score.py``) scores against a per-frame presence truth made by background subtraction. B2 scores
what the show receives against a few hundred hand labels per take, in wall-clock time.

① The sparse label format — ``<stem>.labels.csv``::

    # take: <stem>                 optional, the take's name
    # h: 240                       the dancers' median body height in px (H): the 0.75 H "on her" radius
    # n: 2                         the number of dancers N set for the take (the "more than N" alert)
    # fps: 30                      only when the stream carries no time
    frame,dancer,x,y,wall
    120,A,512.0,800.5,1            on the wall
    120,B,700.0,1880.0,0           in view, off the wall (floor, roof): not scored, but a point on her is no ghost
    150,-,,,                       a labelled frame with nobody in view

A labelled frame lists every dancer in view; a dancer it does not list is not there. Positions are in the
stream's own pixel frame. Between two on-wall labels of a dancer at most ``--interp`` seconds apart (1.0 by
default) her position is interpolated on every stream frame, so gaps and jitter are measured on the dense
stream; labels further apart leave the frames between them unscored for her.

② ``score_emitted`` — the §2 measures per take, the KPI targets, a verdict file keyed by commit, the ratchet:

| key                | measure (target)                                                                    |
|--------------------|-------------------------------------------------------------------------------------|
| ``own_point``      | share of her on-wall frames where a point is on her, one point per dancer; two dancers within 0.75 H of each other are in contact and a point on either counts for both (>= 0.95, every dancer) |
| ``longest_gap_s``  | the longest wall-clock time a dancer on the wall has no point, stalls included (<= 1 s) |
| ``off_share``      | share of emitted points, on labelled frames, on no labelled dancer (<= 0.02)       |
| ``coast_share``    | share of emitted points in a coasting/held state, over the labelled span (<= 0.10)  |
| ``jitter_rest_pct``| RMS of the 2nd difference of a resting dancer's point, in % of H (<= 1.5)           |
| ``over_n``         | "more dancers than N" alerts (``over_cap`` onsets) plus episodes of more than N points (0) |

The laptop's frame rate (the eighth §2 row) is a hardware measure; this scorer does not see it.

Streams (``<stem>.emitted.jsonl``), one record per emitted frame, any of three shapes:
  native   ``{"frame": f, "t": seconds, "points": [{"id", "x", "y", "state"}], "alerts": ["over_cap"]}``
  replay   a replay timeline row: ``{"frame", "t"?, "emitted": {"tracks": [{"id", "centroid", "state"}]}}``
  events   a session's ``tracking_events.jsonl`` ``FRAME_SUMMARY`` with ``sent`` (M2), as ``truth_score``

Exit: 0 every take meets every target and the ratchet holds · 1 a target is missed · 3 the ratchet broke (a
take worse than the baseline verdict: its own-point share down by more than 0.5 point, or a target it met now
missed) · 2 usage.

  score_emitted.py score LABELS_DIR STREAMS_DIR [--verdicts DIR] [--commit SHA] [--baseline V.json]
  score_emitted.py take LABELS.csv STREAM.jsonl [--h PX] [--n N] [--fps F]
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

ON_H = 0.75          # a point within 0.75 H of a dancer is on her
CONTACT_H = 0.75     # two dancers within 0.75 H of each other are in contact
INTERP_S = 1.0       # interpolate a dancer between on-wall labels at most this far apart
STATIC_H = 0.15      # at rest: her position moves less than 0.15 H over +-STATIC_WIN frames (output_quality.py)
STATIC_WIN = 5
COAST_STATES = {"coasting", "coast", "held", "hold"}
OVER_N_ALERTS = {"over_cap"}
RATCHET_TOL = 0.005  # own-point share may drop by half a point before the ratchet calls the take worse

TARGETS = {          # key: (direction, bound)
    "own_point": ("min", 0.95),
    "longest_gap_s": ("max", 1.0),
    "off_share": ("max", 0.02),
    "coast_share": ("max", 0.10),
    "jitter_rest_pct": ("max", 1.5),
    "over_n": ("max", 0),
}


# ── ① the sparse labels ──────────────────────────────────────────────────────

@dataclass
class Label:
    dancer: str
    x: float
    y: float
    wall: bool


@dataclass
class Labels:
    meta: Dict[str, str] = field(default_factory=dict)
    frames: Dict[int, List[Label]] = field(default_factory=dict)

    @property
    def h(self) -> Optional[float]:
        return float(self.meta["h"]) if self.meta.get("h") else None

    @property
    def n(self) -> Optional[int]:
        return int(self.meta["n"]) if self.meta.get("n") else None

    @property
    def fps(self) -> Optional[float]:
        return float(self.meta["fps"]) if self.meta.get("fps") else None

    def dancers(self) -> List[str]:
        return sorted({lb.dancer for ls in self.frames.values() for lb in ls})


def read_labels(path) -> Labels:
    meta: Dict[str, str] = {}
    body: List[str] = []
    with open(path, newline="") as fh:
        for line in fh:
            s = line.strip()
            if not s:
                continue
            if s.startswith("#"):
                k, sep, v = s[1:].partition(":")
                if sep:
                    meta[k.strip()] = v.strip()
                continue
            body.append(line)
    out = Labels(meta=meta)
    for row in csv.DictReader(body):
        f = int(row["frame"])
        ls = out.frames.setdefault(f, [])
        d = (row.get("dancer") or "").strip()
        if d in ("", "-"):
            continue
        wall = (row.get("wall") or "").strip().lower() in ("1", "true", "yes", "on")
        ls.append(Label(d, float(row["x"]), float(row["y"]), wall))
    return out


def write_labels(path, labels: Labels) -> None:
    with open(path, "w", newline="") as fh:
        for k, v in labels.meta.items():
            fh.write(f"# {k}: {v}\n")
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["frame", "dancer", "x", "y", "wall"])
        for f in sorted(labels.frames):
            ls = labels.frames[f]
            if not ls:
                w.writerow([f, "-", "", "", ""])
            for lb in ls:
                w.writerow([f, lb.dancer, f"{lb.x:.1f}", f"{lb.y:.1f}", int(lb.wall)])


# ── the emitted stream ───────────────────────────────────────────────────────

@dataclass
class Point:
    id: int
    x: float
    y: float
    state: str = ""


@dataclass
class Emit:
    frame: int
    t: Optional[float]
    points: List[Point]
    alerts: List[str] = field(default_factory=list)


def _emit_of(r: dict) -> Optional[Emit]:
    if r.get("event") == "FRAME_SUMMARY":
        d = r.get("data") or {}
        if "sent" not in d:
            return None
        pts = [Point(int(i), float(x), float(y)) for i, x, y in d["sent"]]
        return Emit(int(r["frame"]), r.get("t"), pts, list(d.get("alerts") or []))
    if "points" in r:
        pts = [Point(int(p["id"]), float(p["x"]), float(p["y"]), str(p.get("state") or "")) for p in r["points"]]
    elif "emitted" in r:
        pts = [Point(int(p["id"]), float(p["centroid"][0]), float(p["centroid"][1]), str(p.get("state") or ""))
               for p in (r.get("emitted") or {}).get("tracks", [])]
    else:
        return None
    return Emit(int(r["frame"]), r.get("t"), pts, list(r.get("alerts") or []))


def read_stream(path) -> List[Emit]:
    out = []
    with open(path) as fh:
        for line in fh:
            if not line.strip():
                continue
            try:
                r = json.loads(line)
            except ValueError:
                break           # a torn last line: the take was cut
            e = _emit_of(r)
            if e is not None:
                out.append(e)
    out.sort(key=lambda e: e.frame)
    return out


def stream_times(stream: Sequence[Emit], fps: Optional[float]) -> List[float]:
    if stream and all(e.t is not None for e in stream):
        return [float(e.t) for e in stream]
    if not fps:
        raise ValueError("the stream carries no time: give the take's fps (labels '# fps:' or --fps)")
    return [e.frame / fps for e in stream]


# ── matching ─────────────────────────────────────────────────────────────────

def assign(points: Sequence[Tuple[float, float]], dancers: Sequence[Tuple[float, float]], H: float) -> Dict[int, int]:
    """{dancer index: point index}: one point per dancer, the nearest first, only points on her (<= ON_H x H)."""
    if not points or not dancers:
        return {}
    from scipy.optimize import linear_sum_assignment
    import numpy as np
    cost = np.full((len(dancers), len(points)), 1e6)
    for i, (dx, dy) in enumerate(dancers):
        for j, (px, py) in enumerate(points):
            dist = math.hypot(px - dx, py - dy)
            if dist <= ON_H * H:
                cost[i, j] = dist
    ri, ci = linear_sum_assignment(cost)
    return {int(i): int(j) for i, j in zip(ri, ci) if cost[i, j] < 1e5}


def _known(labels: Labels, stream: Sequence[Emit], ts: Sequence[float], interp_s: float):
    """Per stream index, the on-wall dancers whose position is known there: {k: {dancer: (x, y, labelled)}}."""
    index = {e.frame: k for k, e in enumerate(stream)}
    known: Dict[int, Dict[str, Tuple[float, float, bool]]] = {}
    for d in labels.dancers():
        samples = [(f, lb) for f in sorted(labels.frames) for lb in labels.frames[f] if lb.dancer == d]
        for f, lb in samples:
            if lb.wall and f in index:
                known.setdefault(index[f], {})[d] = (lb.x, lb.y, True)
        for (fa, a), (fb, b) in zip(samples, samples[1:]):
            if not (a.wall and b.wall) or fa not in index or fb not in index:
                continue
            ka, kb = index[fa], index[fb]
            if ts[kb] - ts[ka] > interp_s:
                continue
            for k in range(ka + 1, kb):
                u = (stream[k].frame - fa) / (fb - fa)
                known.setdefault(k, {})[d] = (a.x + u * (b.x - a.x), a.y + u * (b.y - a.y), False)
    return known


def _median_dt(ts: Sequence[float]) -> float:
    d = sorted(b - a for a, b in zip(ts, ts[1:]) if b > a)
    return d[len(d) // 2] if d else 0.0


def _longest_gap(ts: Sequence[float], hits: Sequence[bool], dt: float) -> float:
    """Wall-clock time with no point over one contiguous span of her known frames (a stall counts)."""
    best, last = 0.0, ts[0] - dt          # a virtual point just before the span
    for t, h in zip(ts, hits):
        if h:
            best = max(best, t - last - dt)
            last = t
    return max(best, ts[-1] - last)


# ── ② the measures ───────────────────────────────────────────────────────────

def score_take(labels: Labels, stream: Sequence[Emit], h: Optional[float] = None, n: Optional[int] = None,
               fps: Optional[float] = None, interp_s: float = INTERP_S) -> dict:
    H = h or labels.h
    if not H:
        raise ValueError("no body height: give '# h:' in the labels or --h")
    N = n if n is not None else labels.n
    ts = stream_times(stream, fps or labels.fps)
    dt = _median_dt(ts)
    index = {e.frame: k for k, e in enumerate(stream)}
    known = _known(labels, stream, ts, interp_s)

    # per stream index and dancer: is a point on her, and which id
    hit: Dict[str, Dict[int, Optional[int]]] = {}
    for k, ds in known.items():
        pts = stream[k].points
        names = sorted(ds)
        pos = [(ds[d][0], ds[d][1]) for d in names]
        m = assign([(p.x, p.y) for p in pts], pos, H)
        for i, d in enumerate(names):
            pid = pts[m[i]].id if i in m else None
            if pid is None:
                near = [j for j, q in enumerate(pos) if j != i and math.hypot(q[0] - pos[i][0], q[1] - pos[i][1])
                        <= CONTACT_H * H]
                if near and any(math.hypot(p.x - pos[i][0], p.y - pos[i][1]) <= ON_H * H for p in pts):
                    pid = -1        # in contact: the shared point counts for her too
            hit.setdefault(d, {})[k] = pid

    own, gaps, jit = {}, {}, []
    for d, by_k in hit.items():
        ks = sorted(by_k)
        own[d] = round(sum(by_k[k] is not None for k in ks) / len(ks), 4)
        spans, cur = [], [ks[0]]
        for a, b in zip(ks, ks[1:]):
            if b == a + 1:
                cur.append(b)
            else:
                spans.append(cur)
                cur = [b]
        spans.append(cur)
        gaps[d] = round(max(_longest_gap([ts[k] for k in sp], [by_k[k] is not None for k in sp], dt)
                            for sp in spans), 3)
        # jitter at rest: her known position stays within STATIC_H x H over +-STATIC_WIN frames
        for sp in spans:
            p = [known[k][d] for k in sp]
            for i in range(1, len(sp) - 1):
                lo, hi = max(0, i - STATIC_WIN), min(len(sp), i + STATIC_WIN + 1)
                xs, ys = [q[0] for q in p[lo:hi]], [q[1] for q in p[lo:hi]]
                if max(max(xs) - min(xs), max(ys) - min(ys)) >= STATIC_H * H:
                    continue
                ids = [by_k[sp[i - 1]], by_k[sp[i]], by_k[sp[i + 1]]]
                if ids[0] is None or ids[0] < 0 or ids.count(ids[0]) != 3:
                    continue
                e = [next(q for q in stream[sp[j]].points if q.id == ids[0]) for j in (i - 1, i, i + 1)]
                jit.append(math.hypot(e[2].x - 2 * e[1].x + e[0].x, e[2].y - 2 * e[1].y + e[0].y))

    # points on no dancer: labelled frames only (every dancer in view is listed there)
    n_pts = n_off = 0
    for f, ls in labels.frames.items():
        if f not in index:
            continue
        for p in stream[index[f]].points:
            n_pts += 1
            n_off += not any(math.hypot(p.x - lb.x, p.y - lb.y) <= ON_H * H for lb in ls)

    # stream-wide measures over the labelled span
    lf = sorted(f for f in labels.frames if f in index)
    span = range(index[lf[0]], index[lf[-1]] + 1) if lf else range(0)
    all_pts = [p for k in span for p in stream[k].points]
    coast = sum(p.state in COAST_STATES for p in all_pts)
    over_alerts = over_eps = 0
    prev_alert = prev_over = False
    for k in span:
        a = any(x in OVER_N_ALERTS for x in stream[k].alerts)
        o = N is not None and len(stream[k].points) > N
        over_alerts += a and not prev_alert
        over_eps += o and not prev_over
        prev_alert, prev_over = a, o

    m = {
        "stem": labels.meta.get("take", ""),
        "H": H, "N": N, "dt_s": round(dt, 4),
        "labelled_frames": len(lf),
        "dancer_frames": sum(len(v) for v in hit.values()),
        "own_point_by_dancer": own,
        "own_point": min(own.values()) if own else None,
        "longest_gap_by_dancer_s": gaps,
        "longest_gap_s": max(gaps.values()) if gaps else None,
        "off_share": round(n_off / n_pts, 4) if n_pts else 0.0,
        "coast_share": round(coast / len(all_pts), 4) if all_pts else 0.0,
        "jitter_rest_pct": (round(100.0 * math.sqrt(sum(j * j for j in jit) / len(jit)) / H, 3) if jit else None),
        "jitter_rest_frames": len(jit),
        "over_cap_alerts": over_alerts,
        "over_n_episodes": over_eps,
        "over_n": over_alerts + over_eps,
    }
    m["targets"] = check_targets(m)
    m["ok"] = all(v is not False for v in m["targets"].values())
    return m


def check_targets(m: dict) -> Dict[str, Optional[bool]]:
    """Each §2 target met (True), missed (False) or not measurable on this take (None)."""
    out = {}
    for key, (way, bound) in TARGETS.items():
        v = m.get(key)
        out[key] = None if v is None else (v >= bound if way == "min" else v <= bound)
    return out


# ── the verdict and the ratchet ──────────────────────────────────────────────

def worse_than(take: dict, base: dict) -> List[str]:
    """Why a take is worse than its baseline record (empty: not worse)."""
    why = []
    a, b = take.get("own_point"), base.get("own_point")
    if a is not None and b is not None and a < b - RATCHET_TOL:
        why.append(f"own_point {b} -> {a}")
    for key, met in (base.get("targets") or {}).items():
        if met is True and take.get("targets", {}).get(key) is False:
            why.append(f"{key} target met by the baseline, missed now ({take.get(key)})")
    return why


def ratchet(takes: Dict[str, dict], baseline: dict) -> Dict[str, List[str]]:
    base = baseline.get("takes") or {}
    return {stem: why for stem, rec in takes.items() if stem in base for why in [worse_than(rec, base[stem])] if why}


def repo_commit(cwd=None) -> str:
    try:
        sha = subprocess.run(["git", "rev-parse", "--short=12", "HEAD"], cwd=cwd, capture_output=True, text=True,
                             check=True).stdout.strip()
        dirty = subprocess.run(["git", "status", "--porcelain", "-uno"], cwd=cwd, capture_output=True, text=True,
                               check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"
    return sha + ("-dirty" if dirty else "")


def verdict(takes: Dict[str, dict], commit: str, baseline: Optional[dict] = None) -> dict:
    worse = ratchet(takes, baseline) if baseline else {}
    missed = sorted(s for s, r in takes.items() if not r["ok"])
    code = 3 if worse else (1 if missed else 0)
    return {"commit": commit, "takes": takes, "missed": missed,
            "ratchet": {"baseline": (baseline or {}).get("commit"), "worse": worse},
            "ok": code == 0, "exit": code}


def pairs(labels_dir, streams_dir) -> List[Tuple[str, Path, Path]]:
    out = []
    for lp in sorted(Path(labels_dir).glob("*.labels.csv")):
        stem = lp.name[: -len(".labels.csv")]
        sp = Path(streams_dir) / f"{stem}.emitted.jsonl"
        if sp.exists():
            out.append((stem, lp, sp))
        else:
            print(f"no stream for {stem}: skipped", file=sys.stderr)
    return out


def score_dirs(labels_dir, streams_dir, **kw) -> Dict[str, dict]:
    takes = {}
    for stem, lp, sp in pairs(labels_dir, streams_dir):
        lab = read_labels(lp)
        lab.meta.setdefault("take", stem)
        takes[stem] = score_take(lab, read_stream(sp), **kw)
    return takes


def _line(stem, r) -> str:
    def v(x, fmt):
        return "-" if x is None else format(x, fmt)
    flag = "ok" if r["ok"] else "MISS " + ",".join(k for k, ok in r["targets"].items() if ok is False)
    return (f"{stem[:40]:40s} own {v(r['own_point'], '.3f')}  gap {v(r['longest_gap_s'], '.2f')}s  "
            f"off {v(r['off_share'], '.3f')}  coast {v(r['coast_share'], '.3f')}  "
            f"jitter {v(r['jitter_rest_pct'], '.2f')}%  overN {r['over_n']}  {flag}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--h", type=float, help="body height in px (default: the labels' '# h:')")
    common.add_argument("--n", type=int, help="dancers set for the take (default: the labels' '# n:')")
    common.add_argument("--fps", type=float, help="the take's fps when the stream carries no time")
    common.add_argument("--interp", type=float, default=INTERP_S, help="max seconds between labels to interpolate")
    s = sub.add_parser("score", parents=[common], help="every <stem>.labels.csv with its <stem>.emitted.jsonl")
    s.add_argument("labels_dir")
    s.add_argument("streams_dir")
    s.add_argument("--verdicts", help="write the verdict to DIR/<commit>.json")
    s.add_argument("--commit", help="the commit the stream was produced by (default: this checkout's HEAD)")
    s.add_argument("--baseline", help="the last release's verdict file: the ratchet")
    t = sub.add_parser("take", parents=[common], help="one take, printed")
    t.add_argument("labels")
    t.add_argument("stream")
    a = ap.parse_args(argv)
    kw = dict(h=a.h, n=a.n, fps=a.fps, interp_s=a.interp)
    if a.cmd == "take":
        r = score_take(read_labels(a.labels), read_stream(a.stream), **kw)
        print(json.dumps(r, indent=1))
        return 0 if r["ok"] else 1
    takes = score_dirs(a.labels_dir, a.streams_dir, **kw)
    if not takes:
        print("no take to score", file=sys.stderr)
        return 2
    base = json.loads(Path(a.baseline).read_text()) if a.baseline else None
    v = verdict(takes, a.commit or repo_commit(Path(__file__).resolve().parent), base)
    for stem, r in takes.items():
        print(_line(stem, r))
    for stem, why in v["ratchet"]["worse"].items():
        print(f"RATCHET {stem}: " + "; ".join(why))
    if a.verdicts:
        out = Path(a.verdicts) / f"{v['commit']}.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(v, indent=1, sort_keys=True) + "\n")
        print(f"verdict -> {out}")
    print({0: "KPI met", 1: "KPI missed", 3: "ratchet broken"}[v["exit"]])
    return v["exit"]


if __name__ == "__main__":
    sys.exit(main())
