# Detector research — session brief (walldance#t-064, steps R0 → R3)

You were opened by `wait-and-launch.sh` once mgr-ran's RTX 3090 was free of the cordee work. Your job: **the detector
comparison as a chase of leads**, steps R0 to R3 of the plan (TensorRT figures, no full matrix). R4 (the centroid through the pipeline) and R5 (the fine-tune) are later
sessions that start from your hand-over.

**Read first, by absolute path (never `cd` into the hub):**
- the plan: `/home/mgr/Bakery/37Projects/projects/walldance/notes/2026-11-26-detector-research.md`: candidates,
  the settings grid, the seven figures per model, the steps, the two roads to a switch, the rules of the run;
- `PREP.md` in this folder: the research venv, the weights and their licences, CPU smoke and ONNX results, the
  inventory of takes, truth and engines, and the decode / replay / score commands of the P1 night.

## Start

1. `37 ctx task walldance#t-064 --level 2`. Re-stamp the dossier claim (`claimed_by` from
   `scripts/brain-verify session`, `claimed_at` now), push it. If the live hub checkout is dirty from another
   session, commit from a detached worktree in your scratchpad and push `HEAD:main`.
2. `37 spend`: note the figure; repeat it in each status line you leave.
3. GPU check: `nvidia-smi`. `worker.py` (pid 5636, not WallDance, 20–40 % use since 22/11) may still be there:
   accuracy runs are fine beside it; timings are taken when it is gone, or carry « shared with worker.py ».
4. Fix whatever `PREP.md` lists as « the GPU session must fix first ».
5. Freeze the app code the harness imports: the clone's checkout is cordee-swipe's branch and moves under you.
   `git -C /data/WallDance archive <sha> application/ | tar -x -C code/app-<sha>/` with `<sha>` = `64d4dc7`, the tip of
   `origin/cordee-r2` when cordee-r2 handed over the card (27/11 12:52). cordee-r2 will name the final rehearsal
   sha later (a tests-only commit, the documents and the automatic swipe's merge land on top): when it does, refreeze
   only if `git diff 64d4dc7 <final> -- application/src/core/` touches the enhancement, the letterbox or the
   detector's pre/post-processing, and rerun R0's gate if you do.
   **Settled 27/11 14:20:** the rehearsal build is final at `255bce9`. From `64d4dc7` it changes `config.py`,
   `pipeline.py` and the swipe files, but not `gpu_pipeline.py` or `input_transform.py`, the two modules the harness
   imports. So no refreeze: name both shas, « harness 64d4dc7 = rehearsal 255bce9 for the detector input ».
   Still pending on its owner's word: one tracker parameter in `identity_slots.py`, the cap of a held point. It
   matters for R4, not R0–R3. `git archive` only reads
   objects, so it leaves the checkout alone. Name the sha in every results file.

## Memory on mgr-ran (after the crash of 27/11 13:20)

mgr-ran has 30 GB of RAM and 7 GB of swap, the swap full on 27/11, and a 4-core i7-3770K. It is shared with
cordee-r2, cordee-swipe and the desktop.

**What happened at 13:20.** The kernel's out-of-memory killer killed one of your Python processes at 15 GB: modelopt
AutoCast on RF-DETR Medium at 1920 × 1056, running ONNX Runtime on the CPU for its reference outputs. Beside it,
ONNX exports were running and 5.8 GB of decoded stacks sat in `/dev/shm/wdr`. systemd then stopped the whole tmux
pane, and you with it. If you are reading this after a resume, that is why your background jobs are gone. Their
logs are in `logs/`, and the stacks of 13:08–13:18 are still in `/dev/shm/wdr`.

Rules from now on:
- **Every heavy job runs in its own capped scope**: `systemd-run --user --scope -q -p MemoryMax=8G -p
  MemorySwapMax=0 -- <cmd>`, up to 10G for one job that needs it. That covers an export, AutoCast, a decode, an
  engine build, CPU inference and a replay. An over-run then kills that job alone: never you, never a cordee
  process.
- **One CPU-heavy job at a time.** The GPU jobs can overlap with one CPU job, within the GPU terms below.
- **`/dev/shm` holds at most 6 GB of stacks at once**, the leftovers above included. Delete a stack once it is
  scored.
- **No ONNX Runtime reference run on the CPU at full input size.**
  - Build FP16 with TensorRT's own builder.
  - If a DETR needs some layers in FP32, set them in the builder.
  - Otherwise run AutoCast at a small input, or on a few samples, inside the cap.
- **Before each heavy job**, check `free -g`: the « available » figure must cover the job's cap plus 4 GB, or wait.

## The GPU is shared (cordee-r2's terms, 27/11)

You may have been opened while cordee-r2 and cordee-swipe are still alive, sharing the card with you.
- cordee-r2 runs short jobs until its wrap: CUDA tests of 20 s at about 3 GB, maybe one gate of about 8 min.
- cordee-swipe runs its last tests and maybe a **timed bench run**, which suffers from sharing.

Their terms, and how you keep them, for as long as either session is listed by `ListAgents`:
- **Never hold `/tmp/wd-gpu.lock` for a long job.** Their short jobs take it and would queue behind you.
  - Your GPU work runs in **chunks of at most 5 minutes**, each under `flock -w 3600 -x /tmp/wd-gpu.lock`, with
    30 s between chunks so a waiting job gets the lock first.
  - An engine build is one chunk of at most 15 minutes, one build at a time. A longer build, an INT8 calibration
    for instance, waits until both sessions are gone.
  - Holding the lock per chunk is what keeps a timed run of theirs from ever sharing the card with you.
- **Leave 6 GB of GPU memory free at all times.** Your processes stay under 14 GB together. Before each chunk,
  check `nvidia-smi`: at least 6 GB free beyond what you are about to take, or wait.
- **cordee-swipe answered (27/11, about 12:30):** no timed bench is due on this GPU today; its timed measures
  are on the show laptop only. Every GPU run of its own takes the lock: one flock per run, at nice 15.
  - It may still launch one or two confirmation runs of `tests/switch_replay.py` (6–9 min each, under the lock).
  - It reports no timing from this card, and needs no window to itself.
  - Your chunk pattern suits it as it is. No need to ask it again unless that changes.
- **No timing while either session is alive**, except under the lock with no other WallDance process in
  `nvidia-smi`. Otherwise queue the timings for when both sessions are gone; accuracy does not wait.
- **A job that needs the whole card**: tell cordee-r2 first, and it batches its jobs around yours.

When neither session is listed any more, the card is yours under the plain courtesy rule below.

## Facts you stand on

- **Truth**: `application/tests/truth0810/*.npz` (13 takes of 08/10; `truth_build.py`); scorer
  `application/tests/truth_score.py`: replay JSONL, per frame `low` boxes `[x0, y0, x1, y1, conf, n_kp]` in
  portrait px down to conf 0.02 (`n_kp` 0 for a detect-only model); `summary --check` reproduces the
  counter-analysis exactly.
- **Reference numbers**: `docs/PLAN_CORDEE_2026-11.md` §5, the P1 / P2 / P3 tables (read it with
  `git -C /data/WallDance show cordee-r2:docs/PLAN_CORDEE_2026-11.md` if the checkout has moved). On the four long
  takes (mur 5, mur2 6–8), detector on her: x @ 1280 50.9 %, x @ 1760 × 960 73.7 %, x @ 1920 × 1056 83.3 %,
  l @ 1760 × 960 87.2 %, l @ 1920 × 1056 91.0 %.
- **Engines**: input shapes are height × width, portrait: 1920 × 1056 means a `(1, 3, 1920, 1056)` tensor.
  3090 builds that load: `models/dev37/yolo11x-pose_1280.engine`, `models/yolo11{l,x}-pose_1920x1056.engine`.
  `models/yolo11l-pose_1280.engine` does not load here (a laptop build). Build what you lack.
- **3090 engine timings, 26/11** (TRT FP16, batch 1, p50, shared with worker.py): x @ 1280 13.8 ms,
  l @ 1920 × 1056 10.0 ms, x @ 1920 × 1056 19.2 ms. Laptop (P2): 22.3, 18.8, 29.1 ms. Laptop estimate of any model
  = its 3090 time × the yolo11l ratio at the same input (1.88 at 1920 × 1056).
- **App GPU env**: `source /data/WallDance/models/_build_night/gpuenv.sh`, then `application/.venv/bin/python`
  (py 3.10, torch 2.14.1+cu130, TensorRT 11.3, ultralytics 8.4.173). Build new models' engines from ONNX with this
  TensorRT. Never install anything into `application/.venv`.
- **Disk**: `source env.sh` (this folder) before any research-venv command: it keeps every cache under `/data`.
  **Keep 30 GB free on `/data` at all times** (the rehearsal build's rule; cordee-r2 asked on 28/11, when `/data`
  had 34 GB free and this folder 26 GB: engines 6.8, weights 8.2, cache 11).
  - Before an engine build, an export or a decode: `df /data` must leave 30 GB after the expected output, or make
    room first.
  - Make room in your own folder only. Delete in this order: the engines and ONNX files of dropped leads, decoded
    stacks once scored (`cache/stacks`), duplicate exports.
  - Never delete `cache/uv`: the venv links into it. RF-DETR scripts also need `HOME=$RFDETR_HOME` (its weights
  path is hard-coded under `~`). Decoded stacks go to tmpfs; delete them after each batch.
- **The scorer and detect-only models**: `truth_score.py` counts « on her » from the box centre and its confidence
  only; `n_kp` is carried as a column, never a filter, so `n_kp` 0 scores fairly.
- **Prep's open points** (`PREP.md` §5): RF-DETR inputs must be divisible by 56 (use 1904 × 1064 or the nearest);
  the RF-DETR Keypoint preview found 0 persons at 0.25 on the smoke frame (check its threshold and output format);
  the ONNX files are untested in TensorRT; the 08/10 frames differ in size per take (1200 × 1920, 1296 × 1776,
  1260 × 1824); YOLO27 has no weights yet (re-check at start).

## Method: chase leads, not a matrix

Thomas, 27/11: « use TensorRT and similar optimisation for those tests to get real performance comparison. Be
clever on the cases: if a lead seems bad, don't try all variants. I don't need a full matrix performance result, I
need to chase simplification and optimisation leads. » The plan's grid is **the space you search, not a list of
runs** (the note's « How the leads are chased »). Judgment over completeness: every run should either kill a lead
or move one forward.

- **R0, the harness.** An adapter writes any model's boxes in the scorer's replay format. It is fed with **the
  app's own** enhancement and letterbox: import them from `application/src/core/`, do not re-implement them. That
  way every model sees the input YOLO sees.
  - Gate: yolo11l-pose and yolo11x-pose through the adapter reproduce P1's « detector on her » per take: within
    0.5 point on every frame, 1 point on every 4th frame, 1.5 points on every 8th (R1's sample).
  - Run the YOLO references through the app's path, as P1 did, so one harness gives every number.
- **Batching**: accuracy runs batch frames (8–16); check once that a batch gives batch 1's boxes within rounding.
  Timings are at batch 1, as the app runs.
- **Every millisecond comes from TensorRT.**
  - Engines: static shape, built on this 3090 with the app's TensorRT 11.3. FP16 for every lead; INT8 for those
    worth it, calibrated on about 500 frames from recordings outside the scored takes.
  - Two times, p50 / p95 over at least 500 frames after a warmup:
    - engine only;
    - pipeline: the app's enhancement and letterbox, the engine, decode, and NMS where the model needs it.
  - A lead's accuracy is read **from the engine you time**, not from PyTorch.
  - Time the leads and yolo11l @ 1920 × 1056 in the same sitting, under the same load.
  - Laptop estimate: × 1.88 (the FP16 l @ 1920 × 1056 ratio); mark INT8 estimates as less sure.
  - FP8 and FP4 are Blackwell-only (the laptop): list them as switch-row leads, do not simulate them.
- **Screen cheap, engine what survives.** R1 may read accuracy from PyTorch FP16, or from the TensorRT engine if
  it builds at first try. A model that screens badly gets no export work.
  - A failed export gets one fix: opset, onnxsim, static shape, or the vendor's TensorRT path.
  - After that, its figures are marked « PyTorch ». It gets a second try only if its accuracy makes it a real
    lead.
- **R1, screening.** Every candidate at two cells, on two of the four long takes (mur 5 and mur2 7), every 8th
  frame:
  - out of the box;
  - 1920 × 1056 with the app's enhancement in the ROI.

  Run a family's mid size first; its large size only if the mid is within 5 points of yolo11l @ 1920 × 1056. A
  candidate is dropped, keeping one line in the leads table, on any of:
  - more than 10 points under yolo11l @ 1920 × 1056 at both cells;
  - more than 0.05 false boxes per frame at its best confidence;
  - a laptop estimate past 55 ms p95 at the size it needs.

  YOLOE / YOLO-World and the RF-DETR Keypoint preview get the two cells and no more unless they surprise.
- **R2, the chase on the façades.** Start from a survivor's best cell, on TensorRT FP16.
  - Change one knob at a time, its two extremes first. Fill in the values between only where the score moves by
    more than 2 points.
  - Stop a branch when it is 5 points under the lead's best at equal or higher ms.
  - Takes: the four long ones first; the other nine only for what stands after them.
  - Simplification leads, each kept if it costs under 1 point:
    - no enhancement;
    - full frame without the ROI;
    - one input size and one confidence for every take;
    - detect-only instead of pose;
    - NMS-free.
  - Optimisation leads:
    - INT8;
    - a smaller input at the same score;
    - the mid size against the large;
    - NMS inside the engine (Ultralytics `nms=True` export, or EfficientNMS) against NMS on the host.
  - The robustness figures (one setting for all, ceiling, regret, plateau, plateau map) only for the one or two
    leads still level with YOLO, and for yolo11l.
    - Grid: coarse first, 3 inputs × 2 enhancements × 2 framings on the 13 takes, every 4th frame; refine only
      around its edges.
    - Pick the « one setting for all » on the four long takes, then score it without retuning on the other nine.
- **R3, the hangar.** Only the leads still standing. Each starts at its façade setting, then tries the cells next
  to it if it falls more than 3 points under its own best there.
- **YOLO's own leads count too.** If yolo11l detect, INT8, no enhancement or no NMS beats today's setup at no cost,
  that is a finding as good as a new model: chase it the same way.
- **GPU courtesy** (after the shared period above): run each cell's GPU job under `flock -x /tmp/wd-gpu.lock`
  (the lock the cordee scripts use), a few minutes per cell, never for a whole night. If another WallDance GPU process appears, finish the cell and
  wait. Timings: only with no other compute process, worker.py aside (noted).
- **Outputs**: `results/` in this folder; code in `code/`.
  - **The leads table** `results/leads.md` (and `.csv`), updated as you go. Columns:
    - lead, and what it simplifies or speeds up;
    - on her (4 long takes, then 13) and false boxes per frame;
    - engine ms and pipeline ms, both p50 / p95;
    - laptop estimate;
    - status: standing, or dropped at R1 / R2 and why.
  - The CSVs behind it.
  - Plateau maps as small PNGs, for the standing leads only.

## Rules

- The clone's checkout belongs to the cordee work: no branch switch, no stash, no worktree (the guard refuses
  worktrees). The repo has another committer, so no `wip/` branch: your code stays in `code/` (ignored by git)
  until Thomas names a branch; say so in the wrap.
- Nothing on `cordee-*`, `remote-ops` or `release`, and nothing to the laptop. Nothing reaches the rehearsal or
  show build before 12/12.
- Agents, if you use any: one job per agent, a precise brief, Sonnet for reading, Opus for risky code, context
  under about 300k (hand-over file, then a fresh agent), summaries not dumps, one blocking wait instead of polls.
  Parallel agents are worth it only for CPU-side work (adapters per family); the GPU is one queue.
- Ask Thomas only for decisions: a candidate needing a licence he must accept, a result that would change the show
  plan, or a branch for the code. Everything else, decide and note it.

## End of session

1. `HANDOVER.md` here: what ran (commands, trees, versions), the tables, what is left, and where R4 and R5 start
   (which two or three models, at which one setting).
2. Hub (the hub's own CLAUDE.md governs these writes): a results note
   `projects/walldance/notes/<date>-detector-research-results.md` with the leads table, the simplifications and
   optimisations that held, and the bar's verdict per standing lead (better / as good and more forgiving /
   neither); a log entry; sub-steps ① to ④ of #t-064 ticked with
   their evidence (`results/…`); the dossier's `next_step` pointing at R4; the claim cleared. A candidate meeting
   either road is a **proposal for Thomas**, never a switch made by the session.
3. Reusable knowledge (for example an RF-DETR or D-FINE TensorRT export recipe, a batch-size effect) through
   `37 wrap` (quoted heredoc), not straight into the hub's knowledge folder.
4. `37 spend` in the wrap, and the wrap names the folder holding the code.
