# Detector research — hand-over (walldance#t-064, R0 → R3)

Session `maigre/2f36372a`, 27/11 12:55 → 28/11, mgr-ran (RTX 3090, i7-3770K, 30 GB). This file says what ran, where
the numbers are, what is left, and where R4 and R5 start. The leads table is `results/leads.md` (+ `.csv`); every
figure in it comes from a TensorRT engine built here, scored by the app's own `tests/truth_score.py`.

## Code and trees

- **App code**: `code/app-64d4dc7/application` = `git archive 64d4dc7 application/` (tip of `origin/cordee-r2` when the
  card was handed over, 27/11 12:52). **Harness 64d4dc7 = rehearsal 255bce9 for the detector input**: from 64d4dc7 the
  final rehearsal build changes `config.py`, `pipeline.py` and the swipe files, not `gpu_pipeline.py` or
  `input_transform.py`, the two modules the harness's input path runs (no refreeze, R0 not rerun).
- **Environments**: app venv `/data/WallDance/application/.venv` (py 3.10, torch 2.14.1+cu130, TensorRT 11.3.0.99,
  ultralytics 8.4.173, modelopt) for every engine, run and score; research venv `venv/` (py 3.12, ultralytics 8.4.220,
  rfdetr 1.12.1, transformers 5.24.1) for the vendor exports only. Nothing installed into the app venv.
- **The code** (all in `code/`, ignored by git; no branch named yet — the repo has another committer, so no `wip/`):
  - `wdr.py` — the harness. The app's `FrameProcessor` (built by `tests/replay.py._build_processor` from the take's
    `.meta` config, or a scenario's pinned config) gives the network input through `GpuPipeline.process` (upload, ROI,
    enhancement, letterbox); ultralytics engines are called through the app's own `_run_yolo` (PoseRunner, conf floor
    0.02, iou 0.45), other engines through a plain TensorRT runner + a decoder per family (RF-DETR, HF D-FINE /
    RT-DETRv2). Writes the P1 replay rows (`low` boxes in portrait px). GPU work in lock chunks ≤ 290 s, 30 s gaps,
    the lock released whenever it waits for the decoder; one loaded engine per spec shared by every cell.
  - `decode.py` — FFV1 takes → grey portrait segments in `/dev/shm` (the app's `InputTransform`; mono checked).
  - `score.py` — `truth_score.score_replay` once at conf 0.02 → « on her » and false boxes per frame at every
    confidence (0.005–0.50), pooled and per take, plus the calibration-free « on her at ≤ 0.02 / ≤ 0.05 false boxes
    per frame ». Reproduces the P3 summary exactly (`results/ref_p3_l1920_score.json`).
  - `score_hangar.py` — R3 at detector level: the scenarios' known N per frame against the boxes (found / excess /
    zero-box frames).
  - `build.py` — FP16 engines for TRT 11 (strongly typed): `cast` = ModelOpt AutoCast with an ONNX Runtime reference
    run **at the small input only** (640 / 576) on a real façade frame through the app's letterbox, which also records
    the nodes it keeps in FP32; `cast-static` = the large ONNX converted with `data_max = inf` (no ORT run) and that
    node list kept FP32 (matched by name: 4/4 yolo11l, 20/20 RF-DETR M, 164/164 RT-DETR-l, 7/7 yolo11 pose);
    `engine` = ultralytics' own `onnx2engine(quantize=None)`, workspace 4 GB, ultralytics metadata header for its
    family, written to `.part` then renamed.
  - `timing.py` — engine-only and pipeline p50 / p95 at batch 1.
  - drivers: `cpu_queue_r1.sh`, `gpu_queue_r1.sh`, `r1_*.sh`, `run_pass.sh` (one streamed pass per take, every cell
    in one consumer), `launch_passA.sh`, `run_r3.sh`; shared helpers `lib.sh` (memory-capped scopes, 30 GB disk gate,
    `build_engine`).
- **Outputs**: `results/runs/<tag>/<stem>.<tag>.jsonl` (+ `.info.json` with the cell, the engine, the app sha, the
  config) and `score.json` per tag; `results/engines.jsonl` (every build: shape, TRT version, time, size);
  `results/r0_identity.json`, `results/r0_gate.json`; `results/leads.{json,md,csv}`; `results/timings.jsonl`.

## Rules kept

- **GPU (cordee-r2's terms)**: every GPU job under `flock /tmp/wd-gpu.lock`, ≤ 5 min per chunk (builds ≤ 15 min, one
  at a time), 30 s gaps, 6 GB of the card left free; no timing while cordee-r2 or cordee-swipe was listed.
- **Memory (after the OOM of 27/11 13:20)**: every heavy job in `systemd-run --user --scope -p MemoryMax=8G
  -p MemorySwapMax=0` (10G for a pass consumer), started only with cap + 4 GB available; one CPU-heavy job at a time;
  `/dev/shm` ≤ 6 GB (R1 stacks moved to `cache/stacks`); no ONNX Runtime run at full input size.
- **Disk (28/11, cordee-r2's rule)**: 30 GB kept free on `/data`; builds and exports wait on `disk_ok`; made room
  in this folder only (dropped leads' engines and ONNX first; `cache/uv` never touched).

## What ran, in order (27/11 12:55 → 28/11)

1. **R0 gate** (`run_r0.sh`, then the passes): yolo11l- and yolo11x-pose @ 1920 × 1056 through the harness. Rows
   bit-identical to the P1 / P3 night on every frame compared: mur 5 at full rate (8,116 / 8,086 frames before the
   OOM stop), the four long takes every 4th (7,399 frames each), the R1 sample every 8th (`results/r0_identity.json`).
   « On her » against P1: every 4th within 0.35 point, every 8th within 0.89 (`results/r0_gate.json`). Passed.
2. **R1** (`gpu_queue_r1.sh`, `r1_*.sh`): 17 models × 2 cells (vendor input / 1920 × 1056, the take's enhancement =
   off on the long takes, ROI) on mur 5 + mur2 7 every 8th. The plan's comparison at one confidence is unfair across
   models (their scores are calibrated very differently), so every lead is read **at equal false boxes** (≤ 0.02 and
   ≤ 0.05 per frame, each at its own best confidence) besides the shipped 0.15.
3. **R2** passes on the four long takes every 4th (`run_pass.sh`): A1 yolo11l-pose grid (3 inputs × 2 enhancements ×
   2 framings) + x @ 1920, x @ 1280 (the rehearsal's), l @ 640, m @ 1920; A2 RT-DETR-l grid; A4 YOLO-World v2 x and l
   grids + 640; A3 YOLO26-l (NMS head, NMS-free head, 640). Robustness figures: `code/robust.py` →
   `results/robust/robust_long4*.json` + plateau PNGs. Pass B: the same grids for yolo11l and YOLO-World x / l on the
   nine other 08/10 takes (`results/robust/robust_all13*.json`).
4. **R3** (`run_r3.sh`): the ten hangar scenarios (every frame of their windows, after warmup) with the façade settings
   and their neighbours; detector-level score (`score_hangar.py`, `r3_summary.py` → `results/r3_summary.json`,
   `results/r3_budget.json`).
5. **Timings**: five sittings (`timing.py`, `results/timings.jsonl`), every lead with yolo11l @ 1920 × 1056 in the
   same sitting, two interleaved rounds, the lock held per group of leads (≤ 200 s + one lead). worker.py (pid 5636,
   2.4 GB, 20–40 % of the card) shared the card throughout: every timing is « shared with worker.py ».
6. **INT8** (`build.py int8`, `int8_slim.sh`): YOLO-World v2-x @ 640, 256 calibration frames from mur25m-ceinture-0610
   slots 3–4 (06/10, another wall, never scored; `cache/calib_640_off.npy`), ModelOpt Q/DQ (max) + AutoCast FP16 =
   ultralytics' TRT 11 recipe. Needed onnxslim first (ModelOpt's MHA walk crashes on the raw YOLO-World export).

## Incidents (and what they changed)

- 27/11 13:20: the OOM kill (AutoCast of RF-DETR M at 1920 × 1056 ran ONNX Runtime at 15 GB). Since: capped scopes,
  one CPU-heavy job, `/dev/shm` ≤ 6 GB, no ORT at full size → the small-input map + static FP16 conversion.
- 28/11 morning: my harness polled the GPU lock with `LOCK_NB` every 2 s and lost every release to the blocking
  `flock(1)` waiters of the other WallDance sessions (an hour without a chunk); since 13:01 it queues with a blocking
  flock (SIGALRM timeout). Two runs were stopped and made up (`makeup_1.sh`).
- 28/11 12:30: the first timing sitting kept every engine loaded (the harness's engine cache) and reached 6.5 GB on
  the card beside a pass consumer's 7.4 GB: stopped at once; timing now holds one engine at a time.
- RT-DETR's 8.4.220 ONNX had another output format than the app's ultralytics 8.4.173 decodes: re-exported with the
  app's ultralytics. YOLO26-l's first ONNX was the one-to-many head + NMS (`nms=None` export): its NMS-free head was
  exported with `nms=False` and run as its own lead.
- The hangar takes' `.meta` predate the `config` key: their transform comes from the scenario's pinned config.

## The results (details: `results/leads.md`, `results/robust/`, `results/r3_*.json`, `results/timings.jsonl`)

Read every « on her » at **equal false boxes per frame** (≤ 0.02, ≤ 0.05; each model at its own best confidence):
the models' confidences are calibrated far apart (YOLO-World 0.01–0.10, YOLO 0.10–0.20, DETRs 0.15–0.30).

**R1** (mur 5 + mur2 7, every 8th; ≤ 0.02 / ≤ 0.05): yolo11l-pose 91.6 / 94.5 · yolo11x-pose 85.4 / 90.3 ·
**YOLO-World v2-x 96.0 / 97.5 · v2-l 95.4 / 98.6 · v2-x @ 640 94.6 / 97.9** · v2-m 91.7 / 96.5 · RT-DETR-l 85.8 / 95.1 ·
YOLO26-l 92.2 / 92.2 (NMS-free head 88.7 / 96.2) · YOLOE-11l 89.9 / 92.2 · YOLOE-26l 85.7 / 90.1 · RT-DETRv2-r50
84.2 / 89.5 · yolo11l detect 77.7 / 81.3 · D-FINE L 64.6 / 77.7 · RF-DETR M 56.3 / 83.5 · RF-DETR keypoint 31.9 / 43.3.
Large sizes lose to their mid size (yolo11x, YOLO26-x, RT-DETR-x).

**R2, the 13 façade takes, every 4th** (12 with on-wall dancers; mur2 1 has none), one setting chosen on the four
long takes and scored as it is on the other nine, at the plan's rule (good cell ≤ 0.05 false boxes per take):

| | one setting | 13 takes | false boxes | worst take | plateau | regret mean / worst | pipeline ms p50 / p95 | laptop est. |
|---|---|---|---|---|---|---|---|---|
| build: yolo11l-pose 1920×1056, enh. off, ROI, 0.15 | — | 92.2 | 0.016 | 82.2 | — | — | 14.2 / 16.3 | 30.5 |
| yolo11l-pose, its one setting | 1920×1056, enh. on, full frame, 0.10 | 93.5 | 0.029 | 80.8 | 0.18 | 2.1 / 5.8 | 16.1 / 18.6 | 34.9 |
| **YOLO-World v2-x** | 1920×1056, enh. on, ROI, 0.05 | **96.7** | 0.013 | **93.0** | **0.43** | 2.1 / 5.9 | 25.6 / 27.8 | 52.3 |
| **YOLO-World v2-x** | **1760×960, enh. on, ROI, 0.05** | **96.5** | 0.014 | **92.7** | — | — | 22.3 / 24.7 | **46.4** |
| YOLO-World v2-l | 1760×960, enh. on, ROI, 0.10 | 94.8 | 0.012 | 88.9 | 0.40 | 3.4 / 7.7 | 16.8 / 19.1 | 35.9 |

Knob by knob from the one setting (long takes): World x loses ≤ 0.5 point to input size, 0.3 to the full frame, 1.5
to no enhancement; YOLO loses 0.7–2.1 to input size and 3.5 to no enhancement; the confidence is everyone's main knob.
Plateau maps: `results/robust/plateau_*_all13.png` (input × enhancement, one per framing).

**R3, the hangar** (10 scenarios, detector level: dancers found against the known N, extra boxes per frame):
at a matched budget of ≤ 0.30 extra boxes (YOLO's own pinned settings sit there: 77.6 % found) the best cells are
World x @ 640 + enh. 82.1 %, yolo11l @ 1280 + enh. 80.5 %, World l at its façade setting 80.0 % (its own best: its
setting transfers as it is); World x's 1920 façade setting needs its confidence raised there (74.0 %). The textured
backgrounds (texture-duo, texture-wallhang) defeat every model (10–56 %). No model stands out on the hangar.

**The bar** (plan's two roads; a switch also needs R4's centroid no worse and the laptop measure beside TouchDesigner):
- **YOLO-World v2-x meets road 1 (« better ») on the 13 façade takes**: +4.3 (1760 × 960) to +4.6 (1920 × 1056) points
  over the build at fewer false boxes (0.013–0.014 vs 0.016), worst take 92.7–93.0 vs 82.2. Road 2 missed narrowly
  on the façade (regret 2.1 mean vs ≤ 2, 5.9 worst vs ≤ 5) and on the hangar at its 1920 setting.
- **YOLO-World v2-l** met road 1 on the four long takes (+4.4) but not on the 13 (+2.6); its façade setting holds on
  the hangar as it is.
- RT-DETR-l, YOLO26-l, the others: neither road (see the leads table).

**YOLO's own leads**: the app's default enhancement (CLAHE 3.0, gamma 1.2), which every long 08/10 take ran without:
+2.1 points at conf 0.15 on the long takes, +2.4 on the 13, and half the input-size sensitivity, but the false boxes
double on the 13 (0.032, one take 0.084) and the pipeline costs 2–4 ms more. Lowering yolo11l's confidence to 0.06–0.10
gains 2–4 points within 0.05 false boxes on the long takes.

**Optimisations tried**: a smaller input (World x keeps its score down to 1280, and pooled even at 640, but 640 has one
bad take of the 13); mid vs large (World l ≈ x at 1920, x more forgiving below; yolo11m −3); INT8 (World x @ 640:
−1.3 ms engine, −31 points: dropped; yolo11l INT8 at 1920 not run, see below); NMS-free (YOLO26's one-to-one head: holds
at ≤ 0.05, −8 at ≤ 0.02). FP8 / FP4 (laptop Blackwell): switch-row leads, not simulated.

## What is left

- **Not run**: NMS inside the engine (`nms=True` export / EfficientNMS) against NMS on the host (YOLO's NMS is
  1–3 ms of its pipeline); yolo11l-pose INT8 at 1920 × 1056 (TensorRT 11 has no INT8 calibrator; ModelOpt calibrates
  through ONNX Runtime on the CPU at full input size, which the memory rule forbids on mgr-ran — calibrate on a box
  with onnxruntime-gpu, or at a small input with the node map); YOLO-World's prompt variants (« person » only was run).
- **Caveats**: mur2 6's truth misplaces a dancer at times (frame 1872, `cache` render) and sets a false-box floor
  (~0.04 per frame) for every model; the hangar truth is a count, so extra boxes mix ghosts and real crew.
- **Licence before any switch**: YOLO-World weights are AGPL (Ultralytics, like today's YOLO); the « person »
  embedding is computed once at export by its text encoder (CLIP family, downloaded by ultralytics) and baked into
  the engine: that encoder's licence is to check.
- **Code branch**: `research/t-064-detector` on Hemisphere-Project/WallDance (29/11, Thomas: « go branch »), commit `cee76c8` on base `64d4dc7`: `research/detector/` holds the code, HANDOVER, the brief and the result summaries (not the engines, weights, ONNX or per-frame runs).

## Where R4 and R5 start

**R4 — the centroid through the pipeline** (the real FrameProcessor, tracker, slots, foreground; keypoint gates swapped
for box + foreground on a research copy), three detectors at one setting each:
1. **YOLO-World v2-x @ 1760 × 960, app default enhancement, ROI, conf 0.05** — `engines/worldx_1760x960.engine`
   (header: ultralytics task detect, names {0: person}); the road-1 candidate; laptop estimate 46 ms p95.
2. **YOLO-World v2-l @ 1760 × 960, same, conf 0.10** — `engines/worldl_1760x960.engine`; cheaper (36 ms), its
   setting transfers to the hangar.
3. **yolo11l-pose @ 1920 × 1056** as built (and with the default enhancement as YOLO's own lead) — the reference with
   the keypoint-weighted centroid.
The tracker, ghost gates and swipe are tuned on YOLO's confidence scale; World's operating confidence is 0.05–0.10.

**R5 — fine-tune**: the plan's pair (yolo11l detect, whose COCO person scores collapse on IR; and the best candidate,
YOLO-World v2 l/x, which can also take a visual or text prompt tuned on our footage). RF-DETR M is a fine-tune
target too: its query on a dancer often reads « kite » (COCO 38) — a class confusion a fine-tune removes.

## Session close

- Spend (`37 spend`, 7 days, API list prices): $3,239 at 09:00 on 28/11, $3,555 at 18:40, $3,566 at 20:23 (sessions $2,984).
- Disk: `/data` at 118 GB free at the end (rule: ≥ 30 GB, kept throughout); stacks deleted; engines of the standing
  leads kept in `engines/` (YOLO-World x / l at 640–1920, yolo11l-pose 640 / 1280, RT-DETR-l, YOLO26-l), the dropped
  leads' engines and ONNX deleted.
- Hub records (28/11 20:22, `37Projects@86e518f95`): `projects/walldance/notes/2026-11-28-detector-research-results.md`,
  the log entry, sub-steps ① to ④ of #t-064 ticked with their evidence here, the dossier's next step → R4, the claim
  cleared. Three knowledge wraps filed to the hub's inbox (TRT 11 FP16 for large inputs; comparing detectors at equal
  false boxes; flock fairness).
- The rules: the GPU terms, the memory rules and the 30 GB disk rule (cordee-r2's, 28/11) were kept to the end.

## 29/11 — YOLO-World deeper (Thomas: one config against yolo11's best per situation; crafted prompts)

Full write-up: `results/yolo_world_deeper.md`. In short:
- **One fixed World config against yolo11's best config per situation (chosen with hindsight)**, dancers found and
  wrong boxes both, 21 situations (11 façade takes, 10 hangar scenarios):
  - the best is World-l @ 1760 × 960, default enhancement, ROI, « person », conf 0.07–0.10: **13 / 21**;
  - **façade 10 / 11**: it beats yolo11's per-take best on 7 takes, by up to +7.6; it misses only the dusk take,
    mur 2, by 7–9 points;
  - **hangar 3 / 10**: per-scene yolo11 wins on the textured backgrounds (−4 to −18), on white-duo, and on wrong
    boxes in blur-runner and the bdx ghosts.
- **Best single config against best single config**: World ahead at every budget on average, façade and hangar; its
  worst situation is better too, except at four budgets (yolo11's worst hangar scenario 1.6–3.8 points higher) and at
  the tightest façade budget (World-x @ 640's worst take 5 points lower).
  - At façade ≤ 0.02 / hangar ≤ 0.30 wrong boxes per frame: World-l 95.5 % (worst 88.9) / 80.0 % (worst 26.8)
    against yolo11 91.4 (75.7) / 78.4 (10.5).
- **Prompts**: 8 tried (words, phrases, averaged ensembles). « person » is the best:
  - the other words score 20–100× lower (the head is calibrated on its training vocabulary);
  - « person hanging on a rope » lifts the hangar's worst scenario by 18 points but takes the façade's ropes for
    people (0.40 false boxes per frame).
  - The textured backgrounds call for a fine-tune (R5), not a prompt.
- **For the machinery**: on façades one World config replaces the swipe and the size match (it is better than a
  perfect yolo11 swipe there, dusk aside); on very different scenes a per-scene choice still helps. World makes the
  machinery a safety net; the samples do not support removing it for unknown scenes.
- **Next for R4**: World-l @ 1760 × 960 (default enhancement, ROI, conf 0.07–0.10) is now the first candidate (laptop
  estimate 36 ms p95), World-x @ 1760 × 960 the second (46 ms). World's low-confidence façade false boxes are static
  spots that the foreground veto should drop: R4 will tell.

## 29/11 evening — R4, the centroid through the real pipeline (Thomas « ok lets test it »)

Full write-up: `results/r4_centroid.md`. The app tree is 2588cfa (origin/cordee-r2 on 29/11), frozen in
`code/app-2588cfa/`. The run is the four long façade takes, every frame, with four pipelines on one decoded stream:
- shipped yolo11l-pose (keypoints);
- yolo11l, World-l @ 1760 × 960 and World-x @ 1760 × 960, each through a box-centre skeleton (`_extract_detections`
  replaced per job).

- **Through the chain**, on her: shipped 96.2 %, yolo11 box centre 97.8 %, World-l 98.1 %, World-x 97.9 %.
  - World-l keeps the cleanest output: 0.036 points on nobody per frame against 0.047 shipped, and jitter p95 7.9 px
    against 9.8.
  - Without keypoint gates, yolo11's boxes pass more ghosts (mur2 8: 0.142 per frame); World's do not (0.017).
- **Centroid**: World's box centre needs a fixed upward shift of about 0.13 × box height, stable across takes. With
  it, the median error beats the shipped keypoint centroid on all four takes (0.165–0.187 H against 0.186–0.218 H).
  The foreground-mass centroid was not run.
- **The shipped run's 51.6 s gap (mur 5, frames 4524–5396)** comes from the slot layer, not the detector. The static
  yield evicts a still dancer's slot, then the entry rule refuses her ghost-marked spot until she moves. t-021 wave-2
  C2 ③ is not in 2588cfa and would not cover a dancer still since her entry.
- **Not covered**: the hangar through the chain (count truth only), dusk, the laptop.
- GPU courtesy kept (chunks ≤ 280 s, blocking lock). Disk: /data stayed above 30 GB free (99 GB). The R4 code is in
  `code/` only; `research/t-064-detector` (made 29/11 on Thomas's word) does not carry it yet.
