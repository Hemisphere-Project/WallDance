"""F4c / F4d (#t-056): what restarts the foreground hold's cap of a reputed slot.

Default since F4d (``fg_cap_from_skeleton`` True): ``fg_max_s`` counts from the slot's last live frame with a FRESH
skeleton (fss 0) or belt frame, so a skeleton-less live frame (a synthetic motion detection, a bridged or coasting
track) no longer holds the point another full cap.  ``False`` is F4's behaviour (any live or belt frame restarts the
cap), kept as the A/B switch of the F4c gate.
"""
import math

import pytest

from core.foreground import FgBlob
from core.identity_slots import (IdentitySlots, SlotCandidate, SlotParams, STATE_BELT, STATE_FG, STATE_LIVE)

FPS = 20.0
H = 200.0


class Fg:
    """FgFrame stand-in: body-sized blobs at given points."""

    def __init__(self, pts=()):
        self.valid = True
        self.blobs = [FgBlob(x=x, y=y, area=0.25 * H * H, mass=1.0, bbox=(x - 40, y - 100, x + 40, y + 100))
                      for x, y in pts]

    def support(self, cx, cy, h, wfrac=0.45):
        return 1.0 if any(abs(b.x - cx) < 0.3 * h and abs(b.y - cy) < 0.5 * h for b in self.blobs) else 0.0


class Belt:
    """An IR belt 0.3 h below the dancer's centroid at (x, y), seen while ``on``."""

    def __init__(self):
        self.on, self.x, self.y = True, 0.0, 0.0

    def __call__(self, slot_id, x, y, gate_px):
        bx, by = self.x, self.y + 0.3 * H
        return (bx, by, 0.9) if self.on and math.hypot(x - bx, y - by) <= gate_px else None


def _cand(x, fss, src="yolo"):
    return SlotCandidate(key=1, x=x, y=300.0, w=0.4 * H, h=H, hits=50, fss=fss, src=src)


def _run(live_fss, **kw):
    """30 frames live on a fresh skeleton, walking (the slot earns its reputation); then YOLO loses her and the
    slot holds on her blob; frames 50-51 the same track is live again with ``live_fss`` frames since a
    skeleton; then the blob alone.  fg_max_s = 2 s.  Returns the slot's state per frame from frame 30."""
    p = dict(max_dancers=1, coast_s=0.5, min_streak=1, entry_min_streak=1, fg_max_s=2.0)
    p.update(kw)
    s = IdentitySlots(SlotParams(**p))
    for i in range(30):
        x = 340 + 2 * i
        s.update([_cand(x, 0)], i / FPS, fg=Fg([(x, 300)]))
    x0 = 340.0 + 2 * 29
    states = []
    for i in range(30, 130):
        cands = [_cand(x0, live_fss, "synthetic")] if i in (50, 51) else []
        o = s.update(cands, i / FPS, fg=Fg([(x0, 300)]))
        states.append(o[0].state if o else None)
    return states


def _fg_last(states, first=30):
    return first + max(i for i, st in enumerate(states) if st == STATE_FG)


def test_the_default_counts_the_cap_from_the_last_fresh_frame():
    assert SlotParams().fg_cap_from_skeleton is True
    assert _run(40) == _run(40, fg_cap_from_skeleton=True)


def test_a_skeleton_less_live_frame_restarts_the_cap_only_when_switched_off():
    # hold_min_s 0.5 s: the floor a reputed slot keeps after a live frame (next test) ends before the cap here
    f4, default = _run(40, fg_cap_from_skeleton=False, hold_min_s=0.5), _run(40, hold_min_s=0.5)
    assert f4[20:22] == [STATE_LIVE, STATE_LIVE] == default[20:22]     # frames 50-51: live, no skeleton
    assert f4[:20] == default[:20] == [STATE_FG] * 20
    # switched off (F4): 2 s since the skeleton-less live frame 51 -> fg through frame 91
    assert _fg_last(f4) == 91
    # default: 2 s since the last fresh skeleton (frame 29) -> fg through frame 69, then it coasts and drops
    assert _fg_last(default) == 69
    assert default[69 - 30 + 1] != STATE_FG and default[-1] is None


def test_a_reputed_slot_keeps_hold_min_s_after_a_live_frame_past_its_cap():
    # past its fresh cap (frame 69), the live frame 51 still gives the reputed slot hold_min_s (1.5 s, as any
    # unreputed slot gets): fg through frame 81 -- never held less than an untrusted slot (review F1)
    default = _run(40)
    assert _fg_last(default) == 81 and default[70 - 30:82 - 30] == [STATE_FG] * 12
    assert _fg_last(_run(40, fg_cap_from_skeleton=False)) == 91


def test_a_fresh_skeleton_restarts_the_cap_in_both():
    assert _run(0) == _run(0, fg_cap_from_skeleton=False)
    assert _fg_last(_run(0)) == 91


# --- the shipped default, with every SlotParams default (fg_max_s 30 s) -------------------------------------------
LIVE = 60          # frames live on a fresh skeleton, walking 2 px / frame (reputed: >= 1 s and >= 0.25 h travel)
SYNTH = 260        # frames 260-261: the same track live again with no skeleton (a synthetic motion detection)
FRAMES = 1600      # 80 s


def _default_run(belt_frames=0, **kw):
    """Every SlotParams default (``kw`` aside).  ``LIVE`` frames live on a fresh skeleton, the belt seen at her
    hips; then YOLO loses her and the belt still answers ``belt_frames`` frames (the slot is held on it); then the
    belt goes and the slot holds on her blob, the frames SYNTH, SYNTH + 1 live again with no skeleton, the blob
    alone after that.  Returns ({frame: state}, the slot's last fresh frame)."""
    s = IdentitySlots(SlotParams(**kw))
    belt = Belt()
    belt.y = 300.0
    for i in range(LIVE):
        belt.x = x = 340.0 + 2 * i
        s.update([_cand(x, 0)], i / FPS, belt=belt, fg=Fg([(x, 300)]))
    x0 = belt.x
    states, fresh = {}, LIVE - 1
    for i in range(LIVE, FRAMES):
        belt.on = i < LIVE + belt_frames
        cands = [_cand(x0, 40, "synthetic")] if i in (SYNTH, SYNTH + 1) else []
        o = s.update(cands, i / FPS, belt=belt, fg=Fg([(x0, 300)]))
        states[i] = o[0].state if o else None
        if states[i] == STATE_BELT:
            fresh = i
    return states, fresh


def _fg_end(states):
    return max(i for i, st in states.items() if st == STATE_FG)


def _within_one_frame_of_the_cap(end, since):
    """The last fg frame is the last one within fg_max_s (30 s = 600 frames) of frame ``since``."""
    cap = round(SlotParams().fg_max_s * FPS)
    return cap - 1 <= end - since <= cap


def test_default_params_end_the_hold_30_s_after_the_last_fresh_skeleton():
    p = SlotParams()
    assert p.fg_cap_from_skeleton is True and p.fg_max_s == 30.0
    states, fresh = _default_run()
    assert fresh == LIVE - 1 and states[LIVE] == STATE_FG
    assert states[SYNTH] == states[SYNTH + 1] == STATE_LIVE
    # the hold runs to 30 s after the last fresh skeleton (frame 59), not after the skeleton-less frame 261
    end = _fg_end(states)
    assert all(states[i] == STATE_FG for i in range(SYNTH + 2, end + 1))
    assert _within_one_frame_of_the_cap(end, fresh)
    assert states[FRAMES - 1] is None                                       # then it coasts and drops
    # switched off (F4's behaviour) the same take holds to 30 s after frame 261: about 10 s more
    f4, _ = _default_run(fg_cap_from_skeleton=False)
    assert _within_one_frame_of_the_cap(_fg_end(f4), SYNTH + 1)


def test_default_params_a_belt_frame_as_the_last_fresh_frame():
    states, fresh = _default_run(belt_frames=20)
    assert states[LIVE] == STATE_BELT and fresh == LIVE + 19                 # the belt held her 20 frames
    assert states[fresh + 1] == STATE_FG and states[SYNTH] == STATE_LIVE
    # the cap counts from the last belt frame (79): 30 s after it, not after the skeleton-less frame 261
    end = _fg_end(states)
    assert all(states[i] == STATE_FG for i in range(SYNTH + 2, end + 1))
    assert _within_one_frame_of_the_cap(end, fresh)
    f4, f4_fresh = _default_run(belt_frames=20, fg_cap_from_skeleton=False)
    assert f4_fresh == fresh and _within_one_frame_of_the_cap(_fg_end(f4), SYNTH + 1)


# --- review F1: a reputed dancer whose last fresh skeleton is > fg_max_s old still bridges a tracker gap -----------
def _live_params(flag):
    """The SlotParams the pipeline builds from the shipped config (coast 2 s, smart hold, static guard + yield)."""
    return SlotParams(max_dancers=1, coast_s=2.0, smart_hold=True, static_guard=True, static_yield=True,
                      fg_cap_from_skeleton=flag)


def _unseen_dancer(reputed, live_s=35.0, gap_s=2.5, after_s=10.0):
    """60 frames YOLO sees her (walking 3 px / frame when ``reputed``, standing otherwise); then no skeleton
    while she sways slowly on the wall, her track live on skeleton-less frames for ``live_s``, then missed by the
    tracker ``gap_s`` (her blob there all along), then reported again.  Returns (frames, gap start, gap end)."""
    step = 3.0 if reputed else 0.0
    fr = [([SlotCandidate(key=1, x=300.0 + step * i, y=300.0, w=0.4 * H, h=H, hits=50, fss=0)],
           (300.0 + step * i, 300.0)) for i in range(60)]
    xe, n0 = 300.0 + step * 59, len(fr)
    g0, g1 = int(live_s * FPS), int((live_s + gap_s) * FPS)
    for k in range(int((live_s + gap_s + after_s) * FPS)):
        x = xe + 20.0 * math.sin(2 * math.pi * k / 200.0)       # +-0.1 h, a slow sway (never static)
        y = 300.0 + 20.0 * math.cos(2 * math.pi * k / 260.0)
        c = [] if g0 <= k < g1 else [SlotCandidate(key=1, x=x, y=y, w=0.4 * H, h=H, hits=50, fss=k + 1,
                                                   src="synthetic")]
        fr.append((c, (x, y)))
    return fr, n0 + g0, n0 + g1


def _lost_in(frames, flag, a, b):
    s = IdentitySlots(_live_params(flag))
    lost = []
    for i, (c, blob) in enumerate(frames):
        s.update(c, i / FPS, fg=Fg([blob]))
        if a <= i < b and any(e["ev"] == "lost" for e in s.events):
            lost.append(i)
    return lost


@pytest.mark.parametrize("flag", [False, True])
def test_a_reputed_dancer_survives_a_tracker_gap_her_blob_bridges(flag):
    # 35 s without a fresh skeleton (> fg_max_s), then 2.5 s the tracker misses her: the foreground holds her
    # (hold_min_s since her last live frame), she is not dropped (TD keeps her id)
    fr, g0, g1 = _unseen_dancer(reputed=True)
    assert _lost_in(fr, flag, g0, g1 + 1) == []


@pytest.mark.parametrize("flag", [False, True])
def test_an_unreputed_dancer_survives_the_same_gap(flag):
    fr, g0, g1 = _unseen_dancer(reputed=False)
    assert _lost_in(fr, flag, g0, g1 + 1) == []
