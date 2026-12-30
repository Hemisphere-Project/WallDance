"""The ropes as a co-detector of the sent points (walldance#t-087 -> #t-092).  OUTPUT ONLY.

Each dancer hangs on a rope; the rope's END is where she is.  The rope finder (``core/rope_source.py``, its own
thread, ~10 Hz) gives the rope ends; this module decides, on each NEW rope sample, whether one of the app's
doubled ids should sit on a rope end instead, and applies that on every frame until the next sample.  Never the
primary detection: the app's own points are never moved, only its doubled ids (Thomas 14/12: only where it is
clearly useful -- hard tracking, who is who, anti-merge).

The decision is ``tmp_analysis/t087/fuse2.py`` ported line for line (its docstring is the spec), at the bars
settled on 14/12, plus rules 5-6 below (``sep=0, hold=0`` = the exact port: ``tests/rope_fusion_parity.py``).  At
each rope sample, on the app's sent points of that sample's own frame:

  1. The app's points are grouped by dancer: points closer than ``dup`` x H (H = the app's body height in the sent
     space: the median box height of the sent points) are one dancer (« Exactly N » copies, or two tracks on one
     body).  A copy (an id ``_fill_to_n`` filled) is never the one kept while an own point is in its group.
  2. The ropes' evidence: loaded rope ends, seen loaded (and not hidden) on ``stable`` of their last 4 samples,
     not coasting on another rope, foreground >= ``fg``; one end per dancer (``min_sep`` px, strongest line first).
  3. Acts only when it is clearly useful: the app shows fewer dancers than its points (a doubled id) and than
     « Max dancers »; every dancer it shows sits on a rope end (within ``pair`` x H: the ropes agree with it); a
     rope end is left free that is ALIVE (it moved ``alive`` px over its last ``alive_n`` samples).  Near a seen
     dancer (<= ``near`` x H): anti-merge; farther: a dancer the app lost, only with foreground >= ``far``.  The
     doubled id goes there: the id last seen on that rope, else the first doubled one.
  4. Who is who (``ids``): two ids that trade places between two ropes, both continuous (not hidden for ``clean``
     samples), are swapped back -- a permutation of the sent ids kept from then on.

Two rules added on the name changes the live gate showed (#t-092 tune, ``tests/rope_fusion_tune.py``):

  5. Two bodies, not one body on two ropes (``sep``): a free end goes only to a rope that stood at least ``sep`` x H
     sideways from the rope of the dancer it would leave (each end's distance to the other rope's line) on one of
     their last ``sep_n`` samples.  One dancer on the two strands of her rope (mur2 8), or a spare rope hanging past
     her (mur5): a second end, loaded (her body), moving (she moves), near -- placed there, the doubled id sat on her
     and took her name now and then (box off -> fuse2's rules -> with rule 5, name changes: mur2 8 5 -> 17 -> 5,
     mur5 0 -> 12 -> 0; take 6, two positions apart: 27 -> 67 -> 65 %).  Those two ropes never stand a
     torso's width (~0.25 H) apart; two dancers side by side do, now and then (8/12 take 6).  Near and far alike: a
     rope in line with hers, its end a body below, is her rope's twin, not a lost dancer.
  6. Hold (``hold``): a placement is kept through ``hold`` refused samples while its id is still doubled and its rope
     end still there, with some foreground (>= ``hold_fg``) and no seen dancer on it: the swinging duet's lost
     dancer (mur2 6) blinked on and off her rope end with every sample her end missed a bar (mur2 6 both covered
     73.8 -> 75.4 %, name changes 28 -> 26; take 6 +2 points; precision unchanged).

Tried on the same loop and left out (worse, or no better): the free end STEADY (jumps over its last 3 samples
<= 30 px: mur2 6 both covered -3 points, its swinging ends jump; mur2 8 still 9 name changes); placing only after
2-3 agreeing samples (mur2 6 -2..-3 points, take 6 -8..-13); a distinct ANCHOR (take 6's two dancers hang from one
anchor, as mur4 / mur5 / mur2 7); the seen dancer keeping her previous rope (take 6 -8 points, mur2 8 unchanged);
of a body the app tracks twice, the point nearest her rope end kept (mur2 6 +8 name changes); the names following
the ropes when the app's point slides onto the dancer a placed id stood for (mur2 6 -1, mur5 +8).

Live (the points go out every frame, the ropes come at ~10 Hz):

* The decision (which sent id sits on which rope, and the permutation) is taken once per new sample (its
  ``frame_number`` changed), on the points sent at that sample's frame (kept ``history`` frames), and applied on
  every frame until the next: the permutation always; a placement only while the id is still doubled in this
  frame's points (the app found the dancer herself: her own point wins) and the rope state is fresh.
* Stale: a state whose frame is older than ``max_age_s`` (or not ready, or from a frame ahead / ``gap_frames``
  behind) places nothing.  The permutation stays (it renames the app's own ids; dropping it would swap two names on screen).
* Afresh: the frame numbers jump (> ``gap_frames``, or back: STANDBY, a seek) -> everything is forgotten.  No new
  rope sample for ``rope_gap_s``, or the source learning again -> the rope memory (histories, which id was on which
  rope) is forgotten, the permutation kept.  Nobody sent for ``nobody_s`` (the wall empty: a new scene; nothing is
  on screen, so dropping it shows nothing) -> the permutation and which id was on which rope are dropped.

Pure Python (+ numpy for the median); time and frame numbers are passed in, so a replay or a test is exact.
"""
from __future__ import annotations

import math
from collections import defaultdict, deque
from dataclasses import dataclass, field
from typing import Deque, Dict, List, Optional, Sequence, Tuple

import numpy as np


@dataclass
class RopeFusionParams:
    # fuse2.py's settled bars (Thomas 14/12)
    dup: float = 0.3          # x H: points closer are one dancer
    fg: float = 0.05          # a rope end's foreground share, at least
    stable: int = 3           # loaded and not hidden on this many of the last 4 samples
    min_sep: float = 25.0     # px between two rope ends kept (one end per dancer)
    pair: float = 0.5         # x H: a dancer the app shows sits on a rope end within this
    near: float = 1.0         # x H: a free end this near a seen dancer = anti-merge ...
    far: float = 0.05         # ... farther: a lost dancer, only with this much foreground
    alive: float = 8.0        # px: a free end moved this much ...
    alive_n: int = 10         # ... over its last this many samples
    ids: bool = True          # who is who: swap back two ids that traded ropes
    clean: int = 10           # ... both ropes not hidden for this many samples
    # #t-092 tune (name changes, rules 5-6)
    sep: float = 0.25         # x H: a free end's rope stood this far sideways from the seen dancer's rope ...
    sep_n: int = 30           # ... on one of their last this many samples (~3 s): two bodies, not one on two ropes
    hold: int = 1             # samples a placement is kept through refused samples (id still doubled, end there) ...
    hold_fg: float = 0.02     # ... with this much foreground at the end, at least (one that jumped off her: 0-0.02)
    # live
    max_age_s: float = 0.25   # a rope state whose FRAME is older than this places nothing (see ``fresh``)
    gap_frames: int = 20      # frame numbers jumping more than this (or back): afresh (as the marker source)
    rope_gap_s: float = 1.0   # no new rope sample this long: the rope memory afresh
    nobody_s: float = 10.0    # nobody sent this long: the permutation dropped
    h_window: int = 4000      # sent box heights in the running median (~1-2 min of points)
    h_min: int = 20           # heights before the first decision
    history: int = 32         # frames of sent points kept (a rope sample arrives a few frames late)


@dataclass(frozen=True)
class SentPoint:
    """One sent point: its id, its sent position (``FrameProcessor.sent_xy``), its box height, and whether
    ``_fill_to_n`` filled it (an « Exactly N » copy)."""
    sid: int
    x: float
    y: float
    h: float = 0.0
    copy: bool = False


@dataclass
class FusionOut:
    """``ids``: the output id of each input point (the permutation applied); ``moved``: index -> (x, y, vx, vy),
    the rope end it is placed on and that end's velocity (px/frame)."""
    ids: List[int]
    moved: Dict[int, Tuple[float, float, float, float]] = field(default_factory=dict)

    def changes(self, points: Sequence[SentPoint]) -> bool:
        return bool(self.moved) or any(i != p.sid for i, p in zip(self.ids, points))


class _P:
    """A point during a decision (fuse2's per-point dict: its oid changes when a swap is undone)."""
    __slots__ = ("i", "sid", "oid", "x", "y", "copy")

    def __init__(self, i: int, sp: SentPoint, oid: int):
        self.i, self.sid, self.oid, self.x, self.y, self.copy = i, int(sp.sid), int(oid), float(sp.x), float(sp.y), bool(sp.copy)


def _d(ax: float, ay: float, bx: float, by: float) -> float:
    dx, dy = ax - bx, ay - by
    return math.sqrt(dx * dx + dy * dy)


class RopeFusion:
    """``update(points, state, frame_number, now)`` once per frame -> ``FusionOut``.  ``state`` is the rope
    source's newest ``RopeState`` (or None).  ``body_h``: a fixed H (the parity harness gives fuse2's take median);
    None = the running median of the sent box heights."""

    def __init__(self, params: Optional[RopeFusionParams] = None, body_h: Optional[float] = None, n_max: int = 1):
        self.p = params or RopeFusionParams()
        self.body_h = body_h
        self.n_max = int(n_max)                    # « Max dancers » (the pipeline sets it each frame)
        self._H: Optional[float] = None            # H taken at the last sample, used until the next
        self._heights: Deque[float] = deque(maxlen=self.p.h_window)
        self.acts: Dict[str, int] = {}
        self.reset()

    # ------------------------------------------------------------------ state
    def reset(self) -> None:
        """Everything afresh (the tick box on again, a gap in the frames, the output reset)."""
        self.perm: Dict[int, int] = {}            # app id -> output id (who is who)
        self._history: Dict[int, List[SentPoint]] = {}
        self._hist_order: Deque[int] = deque()
        self._last_frame: Optional[int] = None
        self._nobody_since: Optional[float] = None
        self._sample_key = None
        self._ready = False
        self._reset_ropes()
        self.acts = {"samples": 0, "decided": 0, "short": 0, "acted": 0, "acted_near": 0, "acted_far": 0,
                     "id_swaps_undone": 0, "refused_disagree": 0, "refused_dead": 0, "placed_frames": 0,
                     "refused_one_body": 0, "held": 0}

    def _reset_ropes(self) -> None:
        """The rope memory afresh (a new rope numbering may follow): histories, trails, which id was on which
        rope, this sample's placements."""
        self._si = -1
        self._hist: Dict[int, Deque[bool]] = defaultdict(lambda: deque(maxlen=4))
        self._trail: Dict[int, Deque[Tuple[float, float]]] = defaultdict(lambda: deque(maxlen=self.p.alive_n))
        self._last_hidden: Dict[int, int] = {}
        self.rope_of: Dict[int, int] = {}          # output id -> the rope it was last on
        self.placed: Dict[int, int] = {}           # output id -> rope id (this sample's decision)
        self._end_prev: Dict[int, Tuple[int, float, float]] = {}
        self._end_v: Dict[int, Tuple[float, float]] = {}
        self._pair_side: Dict[frozenset, Deque[Tuple[int, float]]] = defaultdict(
            lambda: deque(maxlen=max(1, self.p.sep_n)))
        self._held: Dict[int, int] = {}            # output id -> refused samples its placement was held through
        self._last_sample_t: Optional[float] = None

    def body_height(self) -> Optional[float]:
        if self.body_h is not None:
            return float(self.body_h)
        if len(self._heights) < self.p.h_min:
            return None
        return float(np.median(np.fromiter(self._heights, dtype=float, count=len(self._heights))))

    @staticmethod
    def sample_time(state) -> float:
        """When the sample's frame was taken, on the rope source's clock (``RopeState.t_frame``), else when the
        sample ended (``t``).  ``update``'s ``now`` must be on that clock."""
        tf = getattr(state, "t_frame", None)
        return float(tf) if tf else float(state.t)

    def fresh(self, state, frame_number: Optional[int], now: float) -> bool:
        """The rope state may place points now: ready, its frame at most ``max_age_s`` old, not from another
        stretch of frames.  0.25 s from the frame = the ~0.15 s after the sample's end asked in #t-092, plus the
        worker's 20-55 ms: at 10 Hz a state is 100-160 ms old just before the next lands; a tighter bar would
        blink a placed point back onto its twin for a frame whenever a sample is a little late."""
        if state is None or not getattr(state, "ready", False):
            return False
        if now - self.sample_time(state) > self.p.max_age_s:
            return False
        sf = getattr(state, "frame_number", None)
        if sf is not None and frame_number is not None and not (0 <= int(frame_number) - int(sf) <= self.p.gap_frames):
            return False
        return True

    # ------------------------------------------------------------------ per frame
    def update(self, points: Sequence[SentPoint], state, frame_number: Optional[int], now: float) -> FusionOut:
        p = self.p
        # a gap in the frames (STANDBY, a stall, a seek): afresh, as the marker source
        if frame_number is not None:
            fn = int(frame_number)
            if self._last_frame is not None and not (0 <= fn - self._last_frame <= p.gap_frames):
                self.reset()
            self._last_frame = fn
        # nobody sent for long: the wall is empty, the names of before mean nothing
        if not points:
            if self._nobody_since is None:
                self._nobody_since = now
            elif now - self._nobody_since >= p.nobody_s and (self.perm or self.rope_of):
                self.perm, self.rope_of, self.placed = {}, {}, {}
        else:
            self._nobody_since = None
        for sp in points:
            if sp.h > 0:
                self._heights.append(float(sp.h))
        if frame_number is not None:
            fn = int(frame_number)
            if fn not in self._history:
                self._hist_order.append(fn)
            self._history[fn] = list(points)
            while len(self._hist_order) > p.history:
                self._history.pop(self._hist_order.popleft(), None)

        is_fresh = self.fresh(state, frame_number, now)
        # a new rope sample: the decision (fuse2's step)
        if state is not None and getattr(state, "ready", False):
            key = state.frame_number if state.frame_number is not None else ("t", float(state.t))
            if key != self._sample_key:
                self._sample_key = key
                ts = self.sample_time(state)
                if not self._ready or (self._last_sample_t is not None and ts - self._last_sample_t > p.rope_gap_s):
                    self._reset_ropes()            # learning again, or a long silence: rope ids may differ
                self._ready = True
                self._last_sample_t = ts
                pts = None
                if state.frame_number is not None:
                    pts = self._history.get(int(state.frame_number))
                if pts is None and is_fresh:
                    pts = list(points)
                self._sample(state, pts)
        elif state is not None or self._ready:
            if self._ready:
                self.placed = {}
            self._ready = False

        ids = [self.perm.get(int(sp.sid), int(sp.sid)) for sp in points]
        out = FusionOut(ids=ids)
        if not (is_fresh and self.placed and points) or self._H is None:
            return out
        H = self._H
        doubled_now = self._doubled_indices(points, H)
        ends = {int(e.rope_id): e for e in state.ends}
        for i, oid in enumerate(ids):
            rid = self.placed.get(oid)
            if rid is None or i not in doubled_now:
                continue
            e = ends.get(rid)
            if e is None:
                continue
            vx, vy = self._end_v.get(rid, (0.0, 0.0))
            out.moved[i] = (float(e.x), float(e.y), vx, vy)
        if out.moved:
            self.acts["placed_frames"] += 1
        return out

    def _order(self, points: Sequence[SentPoint]) -> List[int]:
        """Indices in sent order, own points before copies (``_fill_to_n`` appends its copies last: the sent
        order itself, so this is fuse2's order)."""
        return sorted(range(len(points)), key=lambda i: bool(points[i].copy))

    def _doubled_indices(self, points: Sequence[SentPoint], H: float) -> set:
        clusters: List[List[int]] = []
        for i in self._order(points):
            x, y = float(points[i].x), float(points[i].y)
            for c in clusters:
                h = points[c[0]]
                if _d(x, y, float(h.x), float(h.y)) < self.p.dup * H:
                    c.append(i)
                    break
            else:
                clusters.append([i])
        return {i for c in clusters for i in c[1:]}

    @staticmethod
    def _side(a, b) -> float:
        """How far apart sideways two rope ends stand (px): each end's distance to the other rope's line (through
        its end, along its angle), the smaller.  The two strands of one rope, or a spare rope hanging past a dancer,
        stay within ~0.2 H of each other's line wherever their ends wander along her body."""
        ta, tb = math.radians(float(a.theta)), math.radians(float(b.theta))
        dx, dy = float(a.x) - float(b.x), float(a.y) - float(b.y)
        return min(abs(dx * math.sin(tb) - dy * math.cos(tb)), abs(dx * math.sin(ta) - dy * math.cos(ta)))

    # ------------------------------------------------------------------ per rope sample (fuse2)
    def _sample(self, state, pts: Optional[Sequence[SentPoint]]) -> None:
        p = self.p
        self.acts["samples"] += 1
        self._si += 1
        si = self._si
        rr = list(state.ends)
        seen = {int(e.rope_id) for e in rr}
        sf = state.frame_number
        for e in rr:
            rid = int(e.rope_id)
            self._hist[rid].append(bool(e.loaded) and not bool(e.hidden))
            if e.hidden:
                self._last_hidden[rid] = si
            else:
                self._trail[rid].append((float(e.x), float(e.y)))
            # the end's speed (px/frame) between two samples: the velocity a point placed on it is sent with
            prev = self._end_prev.get(rid)
            if sf is not None:
                if prev is not None and 0 < int(sf) - prev[0] <= p.gap_frames:
                    n = float(int(sf) - prev[0])
                    self._end_v[rid] = ((float(e.x) - prev[1]) / n, (float(e.y) - prev[2]) / n)
                else:
                    self._end_v[rid] = (0.0, 0.0)
                self._end_prev[rid] = (int(sf), float(e.x), float(e.y))
        for k in list(self._hist):
            if k not in seen:
                self._hist[k].append(False)
        # rule 5's memory: how far apart sideways every two visible ropes stood, sample by sample
        vis = [e for e in rr if not e.hidden]
        for ia in range(len(vis)):
            for ib in range(ia + 1, len(vis)):
                key = frozenset((int(vis[ia].rope_id), int(vis[ib].rope_id)))
                self._pair_side[key].append((si, self._side(vis[ia], vis[ib])))
        if si % 50 == 0:      # pairs of ropes gone (retired tracks): out of the window, out of memory
            for key in [k for k, v in self._pair_side.items() if not v or si - v[-1][0] >= p.sep_n]:
                del self._pair_side[key]
        good = [e for e in rr if e.loaded and not e.hidden and sum(self._hist[int(e.rope_id)]) >= p.stable
                and float(e.fg) >= p.fg]
        ends: list = []
        for e in sorted(good, key=lambda e: -float(e.z)):
            if all(_d(float(e.x), float(e.y), float(q.x), float(q.y)) >= p.min_sep for q in ends):
                ends.append(e)

        prev, self.placed = self.placed, {}
        H = self._H = self.body_height()
        if pts is None or H is None:
            return
        self.acts["decided"] += 1
        order = self._order(pts)
        P = [_P(i, pts[i], self.perm.get(int(pts[i].sid), int(pts[i].sid))) for i in order]
        # 1. dancers the app shows: clusters of its points
        clusters: List[List[_P]] = []
        for q in P:
            for c in clusters:
                if _d(q.x, q.y, c[0].x, c[0].y) < p.dup * H:
                    c.append(q)
                    break
            else:
                clusters.append([q])
        # each cluster on a rope end (the ropes agree with the app)
        c_end: Dict[int, object] = {}
        used = set()
        for ci, c in sorted(enumerate(clusters), key=lambda t: -len(t[1])):
            cands = [(_d(c[0].x, c[0].y, float(e.x), float(e.y)), e) for e in ends if int(e.rope_id) not in used]
            cands = [t for t in cands if t[0] <= p.pair * H]
            if cands:
                e = min(cands, key=lambda t: t[0])[1]
                c_end[ci] = e
                used.add(int(e.rope_id))

        # 4. who is who: output ids trading ropes, both ropes continuous
        if p.ids:
            on: Dict[int, int] = {}
            for ci, e in c_end.items():
                rid = int(e.rope_id)
                if len(clusters[ci]) == 1 and si - self._last_hidden.get(rid, -10 ** 9) > p.clean:
                    on[clusters[ci][0].oid] = rid
            for oa, ra in list(on.items()):
                for ob, rb in list(on.items()):
                    if oa < ob and self.rope_of.get(oa) == rb and self.rope_of.get(ob) == ra:
                        inv = {v: k for k, v in self.perm.items()}
                        aa, bb = inv.get(oa, oa), inv.get(ob, ob)
                        self.perm[aa], self.perm[bb] = ob, oa
                        for q in P:
                            if q.sid == aa:
                                q.oid = ob
                            elif q.sid == bb:
                                q.oid = oa
                        on[oa], on[ob] = rb, ra
                        self.acts["id_swaps_undone"] += 1
            for oid, rid in on.items():
                self.rope_of[oid] = rid

        # 2-3. a doubled id onto a free, alive rope end
        moved: Dict[int, object] = {}       # point index -> rope end
        doubled = [q for c in clusters for q in c[1:]]
        if doubled and len(clusters) < max(int(self.n_max), 1):
            self.acts["short"] += 1
            if len(c_end) < len(clusters):
                self.acts["refused_disagree"] += 1
            else:
                free = [e for e in ends if int(e.rope_id) not in used]
                alive = []
                for e in free:
                    tr = self._trail[int(e.rope_id)]
                    if len(tr) >= 3:
                        xs = [t[0] for t in tr]
                        ys = [t[1] for t in tr]
                        if max(max(xs) - min(xs), max(ys) - min(ys)) >= p.alive:
                            alive.append(e)
                if free and not alive:
                    self.acts["refused_dead"] += 1
                dbl = set(id(q) for q in doubled)
                for e in alive:
                    ex, ey = float(e.x), float(e.y)
                    d_seen, ci = min((_d(ex, ey, c[0].x, c[0].y), ci) for ci, c in enumerate(clusters))
                    if d_seen > p.near * H and float(e.fg) < p.far:
                        continue
                    rid = int(e.rope_id)
                    # 5. two bodies: this rope stood a torso's width aside from that dancer's rope lately
                    side = self._pair_side.get(frozenset((rid, int(c_end[ci].rope_id))), ())
                    if p.sep > 0 and max((v for s_, v in side if si - s_ < p.sep_n), default=0.0) < p.sep * H:
                        self.acts["refused_one_body"] += 1
                        continue
                    left = [q for q in P if id(q) in dbl and q.i not in moved]
                    if not left:
                        break
                    mine = [q for q in left if self.rope_of.get(q.oid) == rid]
                    q = mine[0] if mine else left[0]
                    moved[q.i] = e
                    self.rope_of[q.oid] = rid
                    self.acts["acted_near" if d_seen <= p.near * H else "acted_far"] += 1
                if moved:
                    self.acts["acted"] += 1
        # 6. hold: last sample's placement kept through ``hold`` refused samples, its id still doubled (and the app
        # still short of dancers), its rope end still there with some foreground and no seen dancer's
        held = set()
        if p.hold > 0 and prev and doubled and len(clusters) < max(int(self.n_max), 1):
            there = {int(e.rope_id): e for e in rr if not e.hidden and float(e.fg) >= p.hold_fg}
            taken = used | {int(e.rope_id) for e in moved.values()}    # a seen dancer's rope is hers
            for oid, rid in prev.items():
                q = next((q for q in doubled if q.oid == oid), None)
                if (q is None or q.i in moved or rid in taken or rid not in there
                        or self._held.get(oid, 0) >= p.hold):
                    continue
                moved[q.i] = there[rid]
                taken.add(rid)
                held.add(oid)
                self.acts["held"] += 1
        self._held = {oid: self._held.get(oid, 0) + 1 for oid in held}
        by_i = {q.i: q for q in P}
        self.placed = {by_i[i].oid: int(e.rope_id) for i, e in moved.items()}
