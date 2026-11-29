# Detector research (walldance #t-064) — R0 → R3 and step ⑦

Research, not shipped code: nothing here is imported by the application. It compared other detectors with YOLO for
the dancer's box and centroid, offline, on mgr-ran's RTX 3090 with TensorRT 11, on the 08/10 façade takes and the
hangar scenarios. It ran from `/data/WallDance/tmp_analysis/detector-research/` (ignored by git) on 27–29/11/2026; this
folder is a copy of its code and its result summaries, put on a branch at Thomas's word (29/11).

- **Read first**: `HANDOVER.md` (what ran, every table, the incidents, where R4 and R5 start) and
  `results/yolo_world_deeper.md` (step ⑦). The hub carries the results note
  (`projects/walldance/notes/2026-11-28-detector-research-results.md`) and the row #t-064.
- **The leads table**: `results/leads.md` (+ `.csv`, `.json`); robustness figures and plateau maps in
  `results/robust/`; hangar summaries `results/r3_*.json`; the comparison of step ⑦ `results/match_final.json`,
  `results/fronts_*.json`; every TensorRT timing `results/timings.jsonl`; every engine build `results/engines.jsonl`.
- **The base of this branch is `64d4dc7`**: the app tree here is exactly the one the harness imported (a `git archive`
  of it sat in `code/app-64d4dc7/`); for the detector input it equals the rehearsal build `255bce9`.
- **Not in git**: the engines, ONNX and weights (several GB, rebuilt by `code/build.py` and `code/export_*.py`), the
  per-frame replay rows (`results/runs/`, ~300 MB), the decoded stacks, caches, logs and the research venv.

## The code

- `code/wdr.py` — the harness: the app's own `FrameProcessor` / `GpuPipeline` (ROI, enhancement, letterbox) feeds any
  engine; ultralytics engines go through the app's `_run_yolo`; writes the P1 replay rows. GPU lock etiquette inside.
- `code/decode.py` — FFV1 takes → grey portrait segments on tmpfs.
- `code/score.py`, `code/score_hangar.py`, `code/robust.py`, `code/r3_summary.py`, `code/match.py`, `code/fronts.py`,
  `code/single.py` — scoring (the app's `tests/truth_score.py`), robustness figures, the step-⑦ comparisons.
- `code/build.py` — TensorRT 11 engines: AutoCast at a small input, the node map carried to a static FP16 conversion
  of the large input, INT8 Q/DQ, `onnx2engine` with the ultralytics header. `code/timing.py` — engine and pipeline ms.
- The `*.sh` drivers are the runs as they happened (absolute paths into the research folder, mgr-ran's memory and
  GPU rules in `code/lib.sh`). The environments: the app venv for engines, runs and scores; a separate research venv
  (ultralytics 8.4.220, rfdetr, transformers) for the vendor exports only.
