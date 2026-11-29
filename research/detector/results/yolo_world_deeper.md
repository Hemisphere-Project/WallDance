# YOLO-World deeper (Thomas 29/11)

The question: is there ONE YOLO-World config that matches or beats yolo11's best config in each of our sample
situations, counting dancers found and wrong detections both? And can a crafted prompt help?

21 situations: the 11 façade takes of 08/10 that have dancers on the wall (every 4th frame), and the 10 hangar
scenarios (every frame of their windows).
- **Façade**: dancers found = « on her » (truth_score); wrong boxes = boxes on no dancer inside the wall, per frame.
- **Hangar**: found = share of the known dancers with a box; wrong boxes = boxes beyond the known count, per frame.
  The hangar truth is a count, so that may include real crew; a « duplicates merged » view gives the same verdicts.

## 1. Against yolo11's best per situation, with hindsight

For each situation, yolo11 gets its best config (l / x, the input, the enhancement, the framing, the confidence, out of
23 configs on the hangar and 15 grids × 19 confidences on the façade) — a perfect swipe plus confidence tuning. The
World config is one fixed config for all 21.

A situation is matched when World's point is not beaten from either side:
- **dancers**: no yolo11 config finds more than 1 point more dancers with no more wrong boxes;
- **wrong boxes**: no yolo11 config finds as many dancers (within 1 point) with more than 0.005 fewer wrong boxes
  per frame (0.02 on the hangar).

Code: `code/match.py`; tables: `results/match_final.json`, `results/match_facade_search.json`.

| One World config | façade (of 11) | hangar (of 10) | total |
|---|---|---|---|
| **World-l @ 1760 × 960, default enhancement, ROI, « person », conf 0.10** | **10** | **3** | **13 / 21** |
| World-l, same, conf 0.07 | 10 | 3 | 13 |
| World-x @ 1760 × 960, same, conf 0.05 | 8 | 0 | 8 |
| The best World configs for the façade alone (x @ 1920 / 1760, conf 0.01–0.02) | 10 | — | — |

**On the façade a single World config beats yolo11's per-take best on 7 takes.** The gains are up to +7.6 points
(mur 4), +3 to +5 on mur2 6, 7 and 8. It matches on 3 more. It misses only mur 2, the dusk take, by 6.6–8.8 points on
dancers found.

**On the hangar it matches only 3 scenarios**: hangar-floor, hangar-aerial and white-walkers. Per-scene yolo11 wins
on:
- the textured backgrounds: texture-duo −17 to −18, texture-wallhang −6 to −15, texture-aerial −4 to −9;
- white-duo: −5 to −7;
- wrong boxes on blur-runner and the two bdx scenarios.

The configs yolo11 wins with vary from scene to scene: 960, 1280 or 1536, enhancement off or on or the scene's own,
confidence 0.03 to 0.50.

## 2. Best single config against best single config

The comparison that bears on dropping the machinery: for a wrong-box budget, the best single config of each family,
fixed for every situation. Code: `code/fronts.py`, `results/fronts_{strict,merged}.json`.

| Budget (mean wrong boxes) | yolo11's best single config | façade: found (worst) | hangar: found (worst) |
|---|---|---|---|
| façade ≤ 0.02, hangar ≤ 0.30 | l 1920 × 1056, enhancement on, full frame, 0.20 | 91.4 (75.7) | 78.4 (10.5) |
| | **World-l 1760 × 960, enhancement on, ROI, 0.10** | **95.5 (88.9)** | **80.0 (26.8)** |
| façade ≤ 0.03, hangar ≤ 0.50 | l 1920 × 1056, enhancement on, full frame, 0.15 | 93.2 (77.8) | 81.1 (14.2) |
| | **World-l 1760 × 960, enhancement on, ROI, 0.07** | **96.4 (90.5)** | **86.5 (40.5)** |
| façade ≤ 0.015, hangar ≤ 0.15 | l 1920 × 1056, the build, 0.15 | 93.6 (82.2) | 70.3 (19.4) |
| | World-l 1760 × 960, enhancement on, ROI, 0.15 | 94.1 (86.5) | 72.6 (15.6) |

At every budget tried (12 pairs), World's best single config finds more dancers on average than yolo11's, façade and
hangar. Its worst situation is also better, except in two places:
- at four budgets (hangar ≤ 0.15, and façade ≤ 0.03 with hangar ≤ 0.30), yolo11's worst hangar scenario is 1.6–3.8
  points higher;
- at the tightest façade budget (≤ 0.01), World-x @ 640's worst take is 5 points lower.

## 3. Prompts

Eight prompts were tried on World-x @ 1280 with the default enhancement:
- single words: dancer, acrobat, climber, human;
- phrases: « person hanging on a rope », « person climbing a wall »;
- two averaged ensembles: person + dancer + acrobat + climber + human; and person + dancer + acrobat + the two
  phrases.

Each was baked in as the single class « person », exported, built and run on the hangar.

- **Every other word scores 20–100× lower than « person».** On two scenarios the median top box per frame is 0.22
  for « person », 0.13 for the rope phrase, 0.05 for « human », 0.03 for the aerial ensemble, and under 0.01 for
  « dancer ». YOLO-World's class head is calibrated on its training vocabulary, so ensembles dilute the response
  rather than sharpen it.
- **« person hanging on a rope » helps the hangar**: at ≤ 0.30 extra boxes it finds 76.1 % (worst scenario 40.5)
  against 73.6 % (22.7) for « person ». **It wrecks the façade**: 0.40 false boxes per frame at conf 0.02, the ropes
  and rigging taken for people, and 77.1 % at ≤ 0.05 false boxes against 99.0 %.
- **« human»** is close to « person » on the hangar and 4 points under it on the façade.
- **Verdict: no generic prompt beats « person ».** What the textured backgrounds need is training, not wording: a
  fine-tune on our footage (R5), which YOLO-World supports with its own class text.

## 4. What it says about the machinery

- **On the façade, one fixed World config does what the swipe and the size match are for, and better.** It beats even
  a hindsight-perfect yolo11 swipe on 7 of 11 takes and matches 3 more. Input size, enhancement and framing move it
  by ≤ 1.5 points. The one exception is the dusk take (mur 2), where it trails by 7–9 points.
- **On very different scenes (the hangar), a per-scene choice of yolo11 still beats it** on textured backgrounds and
  duo work, by 5–18 points. That is a perfect per-scene choice among 23 configs, which the real swipe (l / x ×
  1760 / 1920 at the venue) does not reach.
- **As a single config, World is ahead everywhere it was measured.**
- So World makes the machinery a safety net, not the thing that saves the show. These samples don't support dropping
  it entirely for unknown scenes.

## 5. Notes

- **World's low-confidence false boxes on the façade are static.** One spot on the mur2 wall (720, 480), about 90 px
  tall, scores 0.01 on every mur2 take; a second sits at the roof edge (560, 80), at 0.02–0.05. That is what the
  pipeline's foreground veto and static-ghost guard drop: in the real app (R4) they would likely never reach the
  tracker.
- **The licence**: YOLO-World's text encoder is OpenAI's CLIP ViT-B/32 (MIT), used once at export; the weights are AGPL
  like today's YOLO.
- **New engines** (in `engines/`):
  - yolo11l-pose 960 and 1536, yolo11x-pose 1536;
  - World x / l @ 960;
  - World x @ 1280 with the eight prompts, World l @ 1280 with the rope prompt.
- **New runs** (`results/runs/`): `r3y_*`, `r3w_*` and `r3w_xp_*` on the hangar, `p2_wxp_{rope,human}_*` on the
  façade.
- **Code** (`code/`): `match.py`, `single.py`, `fronts.py`, `export_world_prompt.py`, `run_hangar.sh`, `plan29.sh`.
