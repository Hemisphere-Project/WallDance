# The Cordée estimator — design note

**Date:** 2026-12-18 · **Step:** Plan Cordée D1 ([PLAN_CORDEE_2026-11.md](PLAN_CORDEE_2026-11.md) §3 Phase D;
hub `walldance#t-038`) · **Status:** a design, nothing built. D2 builds it offline (`core/cordee.py`, after G1
and B3), D3 scores it in shadow against the shipped stream, D4 runs it live behind a key, never sent, and G3
gives it the OSC stream or not.

**Sources.** The judge's ruling and both cases in [archives/audit-2026-11/estimator-panel.md](archives/audit-2026-11/estimator-panel.md);
each regime's « What a re-founded estimator would do » in `archives/audit-2026-11/regime-*.md`; the owner's answers of
2026-11-18 ([AUDIT_2026-11.md](AUDIT_2026-11.md) §11); the decisions D4, D5 and D25 ([ROADMAP.md](ROADMAP.md) §8);
the October brainstorm's clean-plate idea ([BRAINSTORM_APPROACHES_2026-10.md](archives/BRAINSTORM_APPROACHES_2026-10.md) §3.2);
and the measurement sources the code carries on `cordee-r2` today (§4).

---

## 1. What it is for

The technician says how many dancers are on the wall. Each one keeps a point from the moment she appears until
she is seen leaving, through contact, stillness, a camera stall and a dusk fade. That is the requirement this
estimator is built for, and it is a different problem from the one `DancerTracker` solves:

| | `DancerTracker` + identity slots (shipped) | The Cordée estimator |
|---|---|---|
| How many | unbounded tracks, a report cap, then N slots on top | N targets, declared (owner 6), N ≤ 6 (owner 7) |
| Clock | frames (`dt = 1.0`, `core/tracker.py`); the slots in seconds | seconds from the capture timestamp, everywhere |
| Evidence | YOLO feeds the tracker; the slots take foreground, belt and weak points as a ladder | every measurement type in one assignment, weighted by its noise |
| Birth | any confirmed track, then a slot binds it | only at a declared entry line, or by the known-N re-acquisition rule (§6.3) |
| Death | track age in frames, slot hold in seconds | only when the exit is seen (§7) |
| Contact | merges, duplicate rules, slot merge: one of the two disappears | a group: both kept, at the group's position (§8) |
| Identity | four cost terms and the (off) swap correctors | continuity, rope and IR hints; a swap is accepted and logged (D25) |

What it keeps from today (the judge's keep-list, estimator-panel « Decision »): the YOLO front end, the size
gate, the box dedupe, the exclusion zones, the height guard, the foreground, belt, marker and rope detectors,
the stall clock, the One-Euro smoother, the OSC contract, the logger, the detect cache and the scorers.

What it does not do: discover N; carry skeletons; keep identity across a crossing as a requirement (D25:
presence first, swaps later); follow the light by itself (owner 8: Relight is manual, step C5).

## 2. Time

Every call carries `t`, the frame's capture time in seconds (B1's per-frame sidecar on a take, the camera
timestamp live). Every horizon in §10 is in seconds, every distance in body-heights. A stall is a large `dt`,
nothing else: the gates widen with it (§5), velocities are reset after it (C6's rule, `t_stall_reset`), and no
counter is used up by it (U1). A half-rate replay and a stall replay must score within 1 point of the full-rate
one (D3's gate): that is the test that no frame count survived.

## 3. State

**Per target** (k = 1 … N; the id sent on OSC is k):

| Field | Meaning |
|---|---|
| `status` | `off` · `entering` · `on` · `held` · `grouped` · `lost` (§6–§8) |
| `x, y` | the body centre in full-frame pixels; may sit outside the ROI (a dancer half over the roof line) |
| `vx, vy` | in h/s; decays to zero without a measurement (stillness is the prior, never a « static ghost ») |
| `σ` | position uncertainty in h; grows with unseen time at `v_unseen`, capped at `r_gate_max` |
| `t_seen[type]` | last time each measurement type was assigned to it |
| `offset[type]` | learned offset from that type's point to the skeleton centre (§4.2) |
| `group` | the group it belongs to, and its offset from the group's centre (§8) |
| `line_in` | the entry line it came through, and when |
| `rope` | the rope id last assigned to it, if any (§4.1) |

**Per scene:** N (the technician's selector, C3 ①; remote-settable), the body height `h` (owner 7: one global
height, measured at setup step 3, « a dancer »), the declared entry lines (§6), the plate's validity and its
exposure, gain and crop (X6's bookkeeping), and the measured body area `A` in pixels (learned from frames where
a skeleton and a single foreground group agree, starting from setup step 3).

Nothing else. No pool of dormant tracks, no warm-up score, no window credit, no « reported » flag.

## 4. Measurements

### 4.1 The types

The plan names three (skeleton, plate foreground, belt). The code gained two more in December, and they belong
in the same table rather than beside it:

| Type | Gives | Noise | Can explain | Source today | Valid when |
|---|---|---|---|---|---|
| **skeleton** | centre (confidence-weighted keypoint mean: today's OSC point), box height | `σ_skel / mean keypoint confidence` | 1 target; 2 when the box is a contact box (§8.2) | `yolo_runner.py` → height guard → dedupe → exclusion | always |
| **foreground** | presence, mass centre, area | `σ_fg` | k targets, k from the area (§8.2) | `foreground.py` (F1's clip-aware mask) against the Calibrate plate | the plate is valid (X6/F2) and < 25 % of the ROI differs |
| **IR reflector** | a point at the waist (belt) or on a limb (tape) | `σ_ir` | 1 target | `belt_detector.py` (gated), `marker_detector.py` | the costume carries it (since 12/12: tape on arms and/or legs, none on the long dresses) |
| **rope end** | where the rope stops, and the rope's stable id | `σ_rope` | 1 target | `rope_source.py` (own thread, about 10 Hz, its own sample time) | the rope is loaded, seen and not coasting |
| **motion (weak)** | a moving blob | `σ_weak` | 1 target | the MOG2 motion worker | only when the plate is not valid |

- **Foreground is the first measurement** (25/11 roadmap). It is the one that sees a still, dim or half-hidden
  dancer, and the only one that says « nobody is here ». F1 makes it work (clip-aware ratio, threshold from one
  frame's noise); F4 (done, in the rehearsal build) is its bridge in the slot layer today: a held slot sits on a
  foreground group and lets go after 1 s without one. The estimator generalises F4: foreground is not a rescue
  for a held slot, it is evidence like the others, on every target, every frame.
- **The IR reflector is one type**, the belt and the tape alike, as M2 (#t-089) merges them into one source.
- **The rope end** is the measurement that survives contact: two dancers in an embrace give one box and one
  blob, and still two rope ends. In the shipped build the ropes only move a doubled id (`rope_fusion.py`, output
  only). Here a rope end is an ordinary measurement with an identity hint: its rope id costs less on the target
  that held that rope last. It arrives at its own sample time; it is assigned at the first frame after it, with
  its gate widened by the age of the sample.
- **Motion** keeps the estimator from being worse than today when there is no valid plate (the judge: « MOG2
  stays until plate validity is proven on show takes »). It can hold a target; it never opens one.

### 4.2 One point definition

TouchDesigner gets the skeleton centre today. A foreground mass centre sat 0.10–0.13 h lower on the April
footage (brainstorm §3.2), and the tape sits below the centroid (`marker_offset.py`: steps of 0.2–0.45 h when
the source switches). So every non-skeleton type is corrected by a per-target offset learned while a skeleton
and that type are assigned to the same target on the same frame (the `marker_offset.py` rule, for all types);
the offset goes stale after `t_offset_stale` without a skeleton and falls back to the type's mean offset. The
sent point does not jump when the evidence changes type.

### 4.3 Truncated measurements

The ROI is a known window. A skeleton or a foreground group cut by the ROI border is a partial measurement:
its inner edge plus `h` places the centre, outside the ROI if need be (regime-vertical-entries; C4 ②). It is
exempt from the 8-keypoint rule.

## 5. One assignment per frame

1. **Predict** each target to `t`: position plus velocity × dt, velocity decayed by `exp(-dt / τ_v)`; `σ`
   grows by `v_unseen × dt`. After a stall longer than `t_stall_reset`, velocity is set to zero (C6).
2. **Gate.** A measurement is a candidate for a target when it lies within `r = clamp(r_gate0 + σ, r_gate0,
   r_gate_max)` of the prediction, in h. A group measurement (§8.2) is a candidate for every target within its
   own extent plus `r`.
3. **Cost.** Squared distance over (target σ² + measurement σ²), plus `c_rope` when a rope end's id is not the
   target's last rope. No other term: no shape, no trajectory, no appearance.
4. **Solve once.** One Hungarian over targets × measurements, all types together. A measurement that can
   explain k targets enters as k columns, the j-th at an extra cost `c_share × (j − 1)`, so a shared column is
   only taken when no own measurement is left. Cost is O(N × M) with N ≤ 6, vectorised; the D4 budget is 2 ms
   at p95.
5. **Fuse.** A target with several assigned measurements (skeleton + belt + foreground) takes their
   inverse-variance mean, offsets applied. There is no priority ladder: a weak type moves the point little
   because its σ is large, not because a rule skips it.
6. **Leftovers.** An unassigned measurement opens nothing by itself: §6 says when it may.

This single step replaces the nine places that ask « is this the same body? » today (the dedupe, five tracker
merges and duplicate rules, three slot rules; estimator-panel, case B « One question asked in nine places »).
The box dedupe upstream stays.

## 6. Entries

### 6.1 Declared lines

The technician declares the lines dancers come in by, at setup step 1 (« Frame »): any of the roof, the floor,
the left and the right edge of the ROI, as segments. A show that enters only from the roof declares the roof.

### 6.2 Opening a target

While fewer than N targets are not `off`, an unassigned measurement whose body (centre ± h/2, truncated
measurements included, §4.3) lies within `d_line` of a declared line opens a target `entering` at once. It turns
`on` after `t_confirm` of assigned evidence that includes a skeleton, or a foreground group of at least
`fg_body_frac` of a body. Without a valid plate the skeleton is required, for `t_confirm_noplate`. A ghost is
refused at birth, never reclassified later (regime-long-stillness): nothing that passed birth can become a
« static ghost ».

An `entering` target that loses its evidence before `t_confirm` goes back to `off` with no point sent.

### 6.3 Known-N re-acquisition

The case the 2026-12-11 close of `walldance#t-010` left to this note. A target is `lost` (§7.2): no evidence
for longer than `t_hold_unseen`, not seen leaving. A body then appears away from every line. Since nobody
entered, that body is one of the N already counted, and it takes the lost target's id:

- the candidate is a skeleton **with foreground support** on a valid plate, assigned to no target, for
  `t_reacq_support`;
- it lies at least `d_reacq_clear` from every target that is `on`, `held` or `grouped`;
- if several targets are lost, the nearest in time-scaled distance takes it (the one lost most recently on a
  tie).

Re-acquisition anywhere was tried in the slot layer and rejected (0.74 → 0.64 on-dancer; estimator-panel
« Claims checked »): it jumped onto ghost tracks. That was before the foreground veto, and on tracker tracks
that could be ghosts; here the candidate must carry foreground, and on the 30 m solo takes a body-size blob sits
more than 1.5 h from the walker on 58–90 % of the frames that carry a point (estimator-panel « Inventory »). Hence the skeleton **and**
foreground condition, and D3 scoring this rule alone on those takes before anything else.

Without a valid plate there is no re-acquisition anywhere: a lost target waits for a line or the technician.

### 6.4 At start

RUN may start with dancers already on the wall. For `t_start` after RUN, every line is open: the first
measurements that pass §6.2's confirmation anywhere, at least `d_reacq_clear` apart, open targets up to N.

### 6.5 More bodies than N

A supported measurement that no target takes for `t_alert_extra` while N targets are not `off` raises « more
than N? » for the technician (regime-n-greater-than-2). It never becomes a point. The KPI wants that alert at 0
with N set right.

## 7. Exits

### 7.1 Seen leaving

A target is released (`off`, no point) when its predicted body has fully crossed a declared line and the
foreground at the line has been empty for `t_exit_clear`. A dancer who stops at the line with foreground there
is kept (regime-vertical-entries). There is no other way out: D4 (« N is a cap, dancers enter and leave »)
holds through the lines, not through timers.

### 7.2 Not seen, not gone

- **`held`**: no skeleton, but foreground (or IR, or a rope end, or motion without a plate) under the
  prediction. Sent, with no timer while the evidence lasts: a dancer still for minutes keeps her point
  (regime-long-stillness). The plate is never updated under a `held` target (§9).
- **No evidence at all**: sent at its last position for `t_hold_unseen`, then `lost` (F4's 1 s). A `lost`
  target sends nothing (owner 5: TouchDesigner reads a point or none). It stays one of the N and keeps its id,
  so TouchDesigner gets the same id back when §6.3 or a line re-acquires her (D5: stable ids).
- **The alert**: a target `lost` for `t_alert_missing` puts « dancer k not seen » in the health strip until
  she is back (C3 ②).

## 8. The contact group

### 8.1 Forming

Two or more targets within `d_group` of each other that share their only measurement form a group. Inside it
no target is deleted, merged or re-born: proximity neither creates nor removes a target (regime-contact-and-
crossings).

### 8.2 Group measurements

- **Foreground:** a group whose area is about k bodies (area ≥ (k − 0.5) × `A`) explains up to k targets. It is
  split by a weighted k-means inside the blob when k targets share it (brainstorm §3.2); a second, separate
  blob is only taken as its own when it is heavy or skeleton-supported.
- **Skeleton:** a box wider than `w_pair` body-widths for its height explains up to 2.
- **Rope ends** stay one per dancer, even in contact: when the group has one, a member takes it as its own
  measurement and leaves the group's shared position.

### 8.3 Sent

Each member is sent at the group's centre plus its own offset, frozen at the moment the group formed, for as
long as the group's evidence lasts, up to `t_group_max` (C1 ②: 30 s). Owner 5: one shared position during
contact is acceptable, so the offset may shrink to zero; it never grows.

### 8.4 The split

When a second skeleton, blob or rope end appears within a member's gate, it goes to that member on the same
frame: no warm-up, no creation gate (the re-acquire delay is one frame). Which member takes which measurement
follows the assignment of §5: continuity, then the rope and IR hints. A swap is logged and accepted (D25).

## 9. The plate and the light

- **The plate is an input, not a state of the estimator.** X6 says whether it is valid (same exposure, gain
  and crop); F2 refuses a stale one; C5's Relight brings the gain back to the calibrated level. Without a valid
  plate the foreground type is off, motion comes on, §6.2 asks for a skeleton, §6.3 is off.
- **The plate never learns a target.** The slow plate update protects every target that is not `off` or
  `lost`, by a disc of its body around its position — not only the live ones, as `_fg_protect` does today
  (estimator-panel « Claims checked »: a still dancer held by foreground alone can be absorbed).
- **The light is logged, not followed.** Owner 8 chose a manual Relight; the dusk regime's two-plate fit is not
  in this design. Its failure mode — the plate goes stale faster than the technician relights — turns the
  estimator into its no-plate mode, which must be no worse than today's motion paths.

## 10. Parameters

Twenty-six, in seconds, body-heights or fractions of a body. A value « from » a source is taken from it; a
value marked *start* is a starting point that D2 fits on the B3 scenarios and D3 on T0, and the table is
updated with the fitted value in the same commit.

| # | Name | Unit | Default | Meaning | Default from |
|---|---|---|---|---|---|
| 1 | `t_confirm` | s | 0.3 | `entering` → `on` with a skeleton or a body of foreground | regime-vertical-entries |
| 2 | `t_confirm_noplate` | s | 0.6 | the same with no valid plate, skeleton required | *start* |
| 3 | `t_hold_unseen` | s | 1.0 | sent with no evidence at all, then `lost` | F4 (`walldance#t-056`) |
| 4 | `t_group_max` | s | 30 | the longest a group member is sent at the group's position | C1 ② |
| 5 | `t_reacq_support` | s | 0.5 | a re-acquisition candidate must be supported this long | *start* |
| 6 | `t_exit_clear` | s | 0.3 | foreground gone at the line before a release | *start* |
| 7 | `t_start` | s | 5 | after RUN, every line is open | *start* |
| 8 | `t_alert_missing` | s | 3 | « dancer k not seen » | C3 ② |
| 9 | `t_alert_extra` | s | 2 | « more than N? » | *start* |
| 10 | `t_offset_stale` | s | 5 | a type's learned offset is dropped without a skeleton | *start* |
| 11 | `t_stall_reset` | s | 0.3 | a gap longer than this resets velocities | *start* |
| 12 | `τ_v` | s | 0.5 | velocity decay without a measurement | *start* |
| 13 | `v_unseen` | h/s | 2 | how fast σ grows unseen | *start*; the swings reach 2.1 h/s at peak (estimator-panel case B probe) |
| 14 | `r_gate0` | h | 0.5 | the gate of a target just seen | *start* |
| 15 | `r_gate_max` | h | 1.5 | the widest gate | *start* |
| 16 | `σ_skel` | h | 0.05 | skeleton noise at confidence 1 | *start* |
| 17 | `σ_fg` | h | 0.15 | foreground mass-centre noise | *start*; the shadow bias is 0.10–0.13 h before the offset (§4.2) |
| 18 | `σ_ir` | h | 0.08 | belt and tape noise | *start* |
| 19 | `σ_rope` | h | 0.1 | rope-end noise | *start* |
| 20 | `σ_weak` | h | 0.3 | motion-blob noise | *start* |
| 21 | `c_rope` | — | 4 | cost of giving a rope end to a target that held another rope | *start* |
| 22 | `c_share` | — | 9 | cost of each extra target on one shared measurement | *start* |
| 23 | `d_line` | h | 0.5 | a body this close to a declared line is entering | *start* |
| 24 | `d_group` | h | 0.75 | targets this close that share a measurement form a group | the KPI's 0.75 h radius (Plan §2) |
| 25 | `d_reacq_clear` | h | 1.5 | a re-acquisition or a start candidate stays this far from every other target | estimator-panel « Inventory » (1.5 h) |
| 26 | `fg_body_frac` | body | 0.3 | the smallest foreground group that counts as a body | *start* |

Not parameters: N (the technician's), `h` and `A` (measured at setup), the entry lines (declared), `w_pair`
(derived from `h`), the detectors' own settings (they stay where
they are), and the One-Euro smoother's two dials (kept as shipped). The cap is 30; four are left for what D2
finds, and a 27th parameter is a reason to look for one that can go.

## 11. The regimes, mechanism by mechanism

| Regime (AUDIT_2026-11 §3) | What fixes it here | Where |
|---|---|---|
| Contact and crossings | the group: nobody is deleted, members sent at the group's position; rope ends separate them; a one-frame split | §8 |
| Long stillness | stillness is the prior; foreground holds with no timer; the plate never learns a target; motion is needed only at birth | §5 ①, §7.2, §9 |
| More than two dancers | N declared, up to 6; no report cap; no birth from a leftover; « more than N? » instead | §3, §6.5 |
| Dusk fade | the plate's validity is an input; Relight; the no-plate mode | §9 |
| Roof and floor entries | declared lines on all four sides; truncated measurements; release on the line | §4.3, §6, §7.1 |

Each row is a B3 scenario (`walldance#t-032`: the five regimes as 20 tests of today's behaviour). D2's
acceptance is those scenarios with their expectations flipped to « kept », in the commit that makes them pass.

## 12. For D2

- **Shape.** `core/cordee.py`, pure: no pipeline, tracker or GUI import, like `marker_model.py`. One class,
  `Cordee(params, scene)`, one call per frame: `step(t, measurements) → [(k, status, x, y, reason)]`.
  Measurements are plain records `(type, t, x, y, h, area, conf, rope_id, truncated)`.
- **Fed** from the detect cache (`replay_gpu_cached`: detections and the raw ROI gray) and the timelines'
  `fg` and `ref` rows where no cache exists. Rope ends come from a replay of the take: the rope finder
  needs the picture up to the ropes' anchors, which may lie above the ROI the cache keeps.
- **Scored** by B2's scorer as a third stream beside the shipped one (`compare_streams` takes two names today;
  the judge notes it needs a small edit).
- **Logged** per frame: each target's status and the measurement types it used, so a disagreement with the
  shipped stream can be read frame by frame (D3, D5).
- **Gates**, from D3: on-body +3 points or the held share halved; coverage not lower; no more ghost frames on
  the empty-wall and real-plate solo takes; half-rate and stall replays within 1 point. D4 adds the 2 ms p95.

## 13. Open for G1 and D2

- **Re-acquisition anywhere** (§6.3) is this design's riskiest rule. If D3 shows it costs ghost frames on the
  solo takes, the fallback is a line-only rule plus the technician's « re-acquire » press.
- **The rope end as a primary measurement.** The ropes were built output-only on purpose (Thomas 14/12: only
  where it is clearly useful). Using a rope end as a measurement of its own, as §4.1 does, is a step beyond
  that; D3 must show it on the takes the rope research (`walldance#t-087`) and the rope gate (`#t-092`)
  used before D4 runs it live.
- **One global height** (owner 7) is assumed. A dancer much smaller or larger, or the 40 m wall, would make `h`
  per target, from her own skeleton.
- **Does a show start with dancers on the wall?** §6.4 covers it; if never, `t_start` can be zero.
