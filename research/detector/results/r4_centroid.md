# R4 — the centroid through the real pipeline (29/11, Thomas « ok lets test it »)

**The question:** does YOLO-World's detector lead survive the app's own chain, and what does the point the show
receives look like? The chain is enhancement, letterbox, network, duplicate filter, foreground, tracker, identity slots
and output.

**The harness.** The app tree is frozen at 2588cfa, the head of origin/cordee-r2 on 29/11, in `code/app-2588cfa/`.
`code/r4_replay.py` feeds every frame of a take, in order, through `FrameProcessor.process`.
- The config is the take's `.meta`, the build's defaults and the plate the app would have loaded, as in cx_replay.
- The output clock runs at 20 fps.
- The run is the four long 08/10 façade takes: mur 5, mur2 6, mur2 7, mur2 8. That is 29,584 frames and 49,960
  on-wall dancer-frames.
- Four pipelines ran on the same decoded stream:

| tag | detector | centroid |
|---|---|---|
| `r4_l1920_real` | yolo11l-pose 1920 × 1056, the take's enhancement, conf 0.15 (as shipped) | the pose keypoints |
| `r4_l1920_synth` | the same | the box centre (see below) |
| `r4_wl1760_synth` | YOLO-World v2-l 1760 × 960, default enhancement, conf 0.10, « person » | the box centre |
| `r4_wx1760_synth` | YOLO-World v2-x 1760 × 960, default enhancement, conf 0.05 | the box centre |

**Box centre (« synth ») mode.** Each box becomes a canonical 17-point skeleton scaled into the box, at confidence
0.9, with its mean at the box centre.
- The tracker's keypoint-weighted centroid is then the box centre.
- Every skeleton gate sees a well-formed, fresh skeleton, so ghost protection rests on the box, the foreground and
  the static guard.
- The app's code is not edited: the job replaces `_extract_detections` on its own processor.

**Scoring.** `code/r4_score.py` compares the emitted (identity-slot, OSC) points with the 08/10 truth.
- **On her**: the truth_score rule; in contact, a point on the shared group counts for both dancers.
- **Error**: |point − truth centroid| / body height, on own-group frames.
- **Gaps**: runs of frames longer than 0.5 s without a point on her.
- **Jitter**: second difference per slot id.
- **Points on nobody**: per frame.
- **Id changes**: smoothed over 10 frames.

## Results (the four long takes, every frame)

| | on her | gaps > 0.5 s (longest) | error median / p95 (H) | jitter med / p95 (px) | points on nobody / frame | id changes / min | ms / frame (3090, whole chain) |
|---|---|---|---|---|---|---|---|
| yolo11l-pose, as shipped | 96.2 % | 36 (51.6 s) | 0.193 / 0.478 | 0.7 / 9.8 | 0.047 | 9.8 | 33–42 |
| yolo11l, box centre | 97.8 % | 36 (12.9 s) | 0.218 / 0.509 | 0.7 / 11.3 | 0.061 | 9.1 | 33–42 |
| **World-l, box centre** | **98.1 %** | 37 (12.9 s) | 0.243 / 0.495 | **0.5 / 7.9** | **0.036** | 9.4 | 34–46 |
| World-x, box centre | 97.9 % | 33 (12.9 s) | 0.248 / 0.515 | 0.5 / 8.0 | 0.037 | 9.8 | 37–51 |

On her, per take (mur 5, mur2 6, mur2 7, mur2 8):
- shipped: 92.1, 94.6, 99.1, 98.2;
- yolo11 box centre: 99.1, 94.8, 99.1, 97.2;
- World-l: 98.9, 95.7, 98.9, 98.2;
- World-x: 99.2, 94.6, 99.2, 97.4.

The 12.9 s gap on mur2 6 is common to all four: a stretch no detector covers.

### 1. The tracker absorbs most of the detector gap

At the detector, World-l found 1.5–3 points more dancers than yolo11 on these takes. Through the chain, against yolo11
with the same box centre, the lead is +0.3 point. The tracker bridges most of yolo11's misses.

**What World keeps through the chain is cleanliness:**
- points on nobody: 0.036 per frame, against 0.047 shipped and 0.061 for yolo11's boxes;
- jitter p95: 7.9 px against 9.8.

**Without the pose keypoints, yolo11's boxes let more ghosts through.** On mur2 8, points on nobody rise from 0.046 to
0.142 per frame. World's boxes stay at 0.017 with no keypoint gate at all. The static spots World scores at low
confidence (R2 notes) never reach the output.

### 2. The box centre needs a fixed shift, and is then more accurate than the keypoints

World's box centre sits 0.16 H below the truth centroid; the shipped keypoint centroid sits 0.05 H below. World's
boxes run from head to feet, and the truth centroid is the body's.

`code/r4_offset.py` fits a constant upward shift of k × box height, leave-one-take-out: k is fitted on three takes and
applied to the fourth.

| | k per take | error median per take (H) | p95 per take |
|---|---|---|---|
| shipped keypoints (no shift) | — | 0.188, 0.191, 0.186, 0.218 | 0.41, 0.43, 0.48, 0.61 |
| **World-l + shift** | 0.122–0.138 | **0.165, 0.187, 0.174, 0.187** | 0.39, 0.39, 0.49, 0.58 |
| World-x + shift | 0.132–0.146 | 0.146, 0.191, 0.165, 0.186 | 0.40, 0.44, 0.48, 0.56 |
| yolo11 box centre + shift | 0.058–0.127 | 0.172, 0.196, 0.219, 0.239 | 0.40, 0.43, 0.51, 0.79 |

- **World's offset is stable** across takes, so one constant serves: about 0.13 × box height. yolo11's varies.
- **World-l + shift beats the shipped keypoint centroid's median error on all four takes**, by 0.004–0.031 H. The p95
  is lower on three takes and 0.01 higher on mur2 7.
- **The foreground-mass centroid, the plan's third source, was not run.** The box centre with one constant already
  does better than today's keypoints.
- The shift was applied to the emitted points after the run. In the app it would go into the box-to-point step; the
  tracker sees the same shift on every box, so the result should hold.

### 3. The 51.6 s gap of the shipped run is the slot layer's static-ghost yield, not the detector

On mur 5, a dancer hangs still at about (470, 960) from frame ~4500 to 5396.
- The tracker reports her track (56) on every frame, with fresh detections.
- At frame 4524 every slot is emitting, and her slot has not moved since its entry. The static yield
  (`_static_yield_round`) gives her slot to another moving, skeleton-backed track and marks her spot as a ghost.
- When both slots are free again (4938), the entry rule refuses a track at a ghost spot. She gets a slot back only when
  she moves, at 5396.
- The box-centre runs did not hit this on this take: their track and slot sequences differ. It is a property of the
  slot layer, not of the detector.

The rule's own comment says « a still dancer keeps the slot it has »; this case breaks that.
- The t-021 wave-2 row C2 ③ (« static yield never evicts a slot with reputation », `notes/2026-11-18-t-021-close.md`
  in the hub) is not in 2588cfa.
- As reputation is defined (`_reputed`: 0.25 H of travel since entry), it would not cover a dancer who has been still
  since she entered.

**With a box-only detector this matters more.** The yield's « skeleton-backed mover » test passes for every box.

### 4. Timing

On the 3090, World-l's whole chain is +0.6 to +4 ms per frame over the shipped yolo11l-pose 1920, and World-x is
+4 to +9 ms. Four pipelines were interleaved per frame and timed separately. The laptop estimate from R2 stands:
World-l pipeline p95 about 36 ms.

## Not covered

- **The hangar through the chain.** Its truth is a count, and the slots cap the output at N, so a count cannot say
  whether a point sits on a dancer or on a ghost. A position truth for a few hangar scenarios would be needed.
- **Dusk (mur 2) and the short takes**, which the four long takes do not include.
- **A run on the laptop.**

## Files

- `code/r4_replay.py`, `code/run_r4.sh`, `code/r4_score.py`, `code/r4_bias.py`, `code/r4_offset.py`.
- `code/app-2588cfa/`: the frozen app tree.
- `results/r4/<tag>/`: per-frame rows, events and info.
- `results/r4/score_<tag>.json` and `results/r4/offset_loto.json`.
