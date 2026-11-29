# Detector-research prep (no GPU) — 2026-11-26
Everything here ran CPU-only (`CUDA_VISIBLE_DEVICES=""`). Dir D = /data/WallDance/tmp_analysis/detector-research (git-ignored).

## 1. Using the env
    source D/env.sh; D/venv/bin/python <script>          # env.sh redirects every cache into D/cache
    # env.sh no longer touches CUDA_VISIBLE_DEVICES (fixed 26/11 after the prep): the GPU is visible.
    # rfdetr hardcodes ~/.roboflow/models: run it as  HOME=D/cache/home venv/bin/python ...  (weights live in D/weights/rfdetr -> cache/home/.roboflow/models)
    # ultralytics: run with cwd = D/weights (YOLOE/YOLO-World text encoders mobileclip*.ts are there; else they re-download into cwd)
Python 3.12.12; torch 2.14.1+cu130, torchvision 0.29.1+cu130, ultralytics 8.4.220 (pypi latest), rfdetr 1.12.1
(has RFDETRNano/Small/Medium/Base/Large, Seg*, RFDETRKeypointPreview), transformers 5.24.1, timm 1.0.31, onnx 1.23.2,
onnxruntime 1.32.0 (CPU), onnxslim 0.1.99, opencv-python-headless 5.1.0.95 (+ plain opencv-python pulled by ultralytics: same version),
numpy 2.5.4, pandas 3.1.1, pyarrow 26.0.1, scipy 1.18.1, supervision 0.32.3. No TensorRT here by design.
Sizes: venv 6.7G, weights 2.4G + onnx 3.0G, cache 1.9G (all on the same disk as D, /data).

## 2. Weights, CPU smoke, ONNX export at 1920(h) x 1056(w)
Smoke frame: `cache/frame_mur2s6_4403.png` = mur2 slot_6 frame 4403 (truth: 2 dancers, ~120 px tall, state "own group"), raw landscape
1824x1260 rotated 90 deg CW to portrait 1260x1824, grey 3-channel. Input long side 960, conf >= 0.25, count of `person`.
CPU time = 2nd call, box shared with other sessions (load ~12), so only relative. "2" is the true count.
| model | file | size | licence | CPU persons / s | ONNX 1920x1056 |
|---|---|---|---|---|---|
| YOLO11l | weights/yolo11l.pt | 51 MB | AGPL-3.0 | 1 / 5.4 | ok (102 MB) |
| YOLO11x | yolo11x.pt | 115 MB | AGPL-3.0 | 1 / 3.6 | ok (229) |
| YOLO26l | yolo26l.pt | 53 MB | AGPL-3.0 | 2 / 5.2 | ok (100) |
| YOLO26x | yolo26x.pt | 119 MB | AGPL-3.0 | 2 / 7.6 | ok (224) |
| RT-DETR-l (ultralytics) | rtdetr-l.pt | 67 MB | AGPL-3.0 | 3 / 6.8 | ok (129) |
| RT-DETR-x (ultralytics) | rtdetr-x.pt | 136 MB | AGPL-3.0 | 3 / 10.6 | ok (263) |
| YOLOE-11l-seg (text prompt "person") | yoloe-11l-seg.pt | 71 MB | AGPL-3.0 | 2 / 5.8 | ok (111) |
| YOLOE-26l-seg (text prompt "person") | yoloe-26l-seg.pt | 79 MB | AGPL-3.0 | 2 / 5.8 | ok (113) |
| YOLO-World v2 x | yolov8x-worldv2.pt | 146 MB | AGPL-3.0 | 1 / 9.2 | ok (292) |
| (YOLOE/World text encoders) | mobileclip2_b.ts 254 MB, mobileclip_blt.ts 600 MB | - | MobileCLIP text encoders: Apple licence, not checked | - | - |
| RF-DETR Nano | weights/rfdetr/rf-detr-nano.pth | 366 MB (ckpt incl. extras) | Apache-2.0 | 2 / 3.3 (native res) | ok (127) |
| RF-DETR Small | rf-detr-small.pth | 386 MB | Apache-2.0 | 1 / 3.8 | ok (133) |
| RF-DETR Medium | rf-detr-medium.pth | 405 MB | Apache-2.0 | 2 / 4.8 | ok (140) |
| RF-DETR Base | rf-detr-base.pth | 372 MB | Apache-2.0 | 2 / 5.0 | FAIL: shape must be divisible by 56 (patch 14 x 4 windows); try 1904x1064 or 1960x1064 |
| RF-DETR Large (-2026) | rf-detr-large-2026.pth | 136 MB | Apache-2.0 | 3 / 6.3 | ok (140) |
| RF-DETR Keypoint Preview (xlarge) | rf-detr-keypoint-preview-xlarge.pth | 164 MB | Apache-2.0 (README: RF-DETR Keypoint under Apache) | 0 / 8.1 | ok (179) |
| D-FINE large COCO | weights/hf/ustc-community__dfine-large-coco | 120 MB | Apache-2.0 (HF card) | 2 / 9.7 | ok (125) |
| D-FINE xlarge COCO | hf/ustc-community__dfine-xlarge-coco | 241 MB | Apache-2.0 | 2 / 16.1 | ok (251) |
| RT-DETRv2 r50vd (the "L") | hf/PekingU__rtdetr_v2_r50vd | 165 MB | Apache-2.0 | 3 / 7.5 | ok (172) |
| RT-DETRv2 r101vd (the "X") | hf/PekingU__rtdetr_v2_r101vd | 294 MB | Apache-2.0 | 1 / 14.1 | ok (307) |
Notes: ONNX in weights/onnx/ (ultralytics + HF: `<name>_1920x1056.onnx`; RF-DETR: `rfdetr_<Class>/rfdetr-*.onnx`), all FP32, fixed shape,
not simplified, not run through onnxruntime (only exported; the HF ones are traced as logits+pred_boxes, input `images`, opset 17).
3 vs 2 persons = a false positive, not a verdict; one frame says nothing about quality. Keypoint preview returned 0 at 0.25 (untested at lower
thresholds / its own native res). RF-DETR XL/2XL detection exist only in `rfdetr[plus]` under PML 1.0, not downloaded.
Ultralytics' AGPL-3.0 applies to YOLO11/26/RT-DETR/YOLOE/YOLO-World weights (RF-DETR README itself warns about it).
RF-DETR ONNX export may not suit the app's TRT path unmodified (its own export is FP32 here; `fp16=False` is needed or it defaults to True).

## 3. YOLO27
Not available. Latest ultralytics 8.4.220 (pypi latest today) ships no yolo27 cfg (cfg/models has 26, 11, 12, v3-v10, rt-detr);
`attempt_download_asset("yolo27{m,l,x}.pt")` fetches nothing (returns the bare name, no file); GitHub ultralytics/assets releases
(latest v8.4.0, v8.2.0, v8.1.0, v0.0.0) have no asset with "27" in its name. Same as 26/11 docs: preview only, no weights.

## 4. Inventory (read-only)
### 08/10 takes (truth = application/tests/truth0810/<stem>.npz; keys frames,size,h_take,f,d,x10,y10,st,box,...)
Recordings: /data/WallDance/projects/jeudi0809_mur{,2}/recordings/<take>.avi (all 13 PRESENT; landscape 1824x1260 on disk, app input_rotation 90 => portrait).
Truth frame size is (w,h) portrait: (1200,1920) slot1, (1296,1776) mur 2-4, (1260,1824) mur 5 + all mur2. Many `_N.avi` copies sit beside them (ignore).
| stem | frames | .avi | H (px) |
|---|---|---|---|
| mur slot_1_20261008_183954 | 895 | 1.0 GB | 110 |
| mur slot_2_20261008_200907 | 3698 | 3.8 GB | 110 |
| mur slot_3_20261008_201808 | 18946 | 18.0 GB | 104 |
| mur slot_4_20261008_205648 | 3735 | 3.5 GB | 103 |
| **mur slot_5_20261008_210402** (long) | 8417 | 6.1 GB | 113 |
| mur2 slot_1_20261008_213126 | 93 | 36 MB | 150 |
| mur2 slot_2_20261008_213650 | 220 | 0.2 GB | 150 |
| mur2 slot_3_20261008_214816 | 2328 | 2.4 GB | 105 |
| mur2 slot_4_20261008_215322 | 2688 | 2.8 GB | 101 |
| mur2 slot_5_20261008_215608 | 833 | 0.9 GB | 115 |
| **mur2 slot_6_20261008_215704** (long) | 6285 | 6.5 GB | 105 |
| **mur2 slot_7_20261008_220951** (long) | 9765 | 10.2 GB | 116 |
| **mur2 slot_8_20261008_221927** (long) | 5117 | 5.3 GB | 115 |
Half-size portrait H.264 proxies of all 13 takes (cheap decode, 0-765 MB each): tmp_analysis/counter-0810/out/<stem>.proxy.mp4.
Full table is regenerable: `venv/bin/python code/inventory.py`.
### Hangar / other corpus (application/tests/scenarios/*.json; recording = projects/<project>/recordings/<fingerprint file>; manifest has start/frames window + frozen config)
| scenario | project / slot | window | N | tags | recording |
|---|---|---|---|---|---|
| hangar-floor(-full) | 3_TANGO_HANGAR-whitebg2 / 3 | 1500+300 (full 9674) | 1 | floor, slow, low light | present |
| hangar-aerial(-full) | 3_TANGO_HANGAR-whitebg2 / 4 | 1500+300 (full 5088 of 5118) | 1 | aerial, small far, fast, drops | present |
| texture-duo(-full) | 1_TANGO_HANGAR-texturedbg / 5 | 1000+400 (full 2638) | 2 | duo, occlusion, textured bg | present |
| texture-wallhang | 1_..texturedbg / 4 | 2500+400 | 1 | aerial, static | present (clip variant -clip: only 500-frame clip file MISSING) |
| texture-aerial | 2_TANGO_HANGAR-whitebg / 7 | 200+600 | 1 | aerial, fast | present |
| white-duo(-full) | 4_TANGO_HANGAR-whitebg3 / 2 | 100+400 (full 739) | 2 | split/merge | present |
| white-walkers | 4_..whitebg3 / 3 | 0+400 | per-range | count stress, enter/leave | present |
| blur-runner | 5_TANGO_HANGAR-testflou / 6 | 900+400 | per-range | defocus, small far | present |
| bdx1005-s5-ghost / s8-shadows | 4_..whitebg3 / 5, 8 | 0+1065 / 0+1159 | 1 | ghost, shadows (reference-based) | present |
| outdoor-night / outdoor-sitter | 6_TANGO_TOGO-night / 1, 7_TANGO_TOGO-day / 9 | 0+330 / 2500+400 | 1 / 2 | outdoor, dark / static person | present |
| dark-crowd | 0-TEST-verydark / 5 | 0+400 | per-range | extreme dark | present |
| facade-ghosts | 0-TEST-phones / 1 (mp4) | 200+400 | 4 | phone source, stress | present |
Hangar framing differs from the facade (near-square ROIs, scenario's own imgsz); Plan: mur first, hangar second. Full per-scenario lines: `code/inventory.py`.
### How the 26/11 night produced the P1/P3 numbers (code tree used: /data/wd-night-91cee3f/application, working tree of cordee-r1)
(a) Decode: no frame dump; every pass decodes sequentially with cv2.VideoCapture inside cx_replay.py (rotate CW, the app's ROI/plate), and also writes the
    half-size proxy. For ROI stacks use tmp_analysis/brainstorm-2026-10/decode_cache.py `VIDEO x,y,w,h DS OUT.npy [start] [frames]`.
    Own decode for this study: `cap=cv2.VideoCapture(avi); cap.set(CAP_PROP_POS_FRAMES,k); cv2.rotate(f,cv2.ROTATE_90_CLOCKWISE)`.
(b) Replay YOLO through the real pipeline (needs the app venv + TensorRT; GPU):
    cd /data/WallDance/application; WD_CODE=<code tree>/application .venv/bin/python /data/WallDance/tmp_analysis/counter-0810/scripts/cx_replay.py \
      <project> <take.avi> <outdir> --no-oracle --no-proxy --tag x1760 --set yolo_shape=1760x960      # also --set yolo_model=..; engine dir env WD_ENGINE_DIR
    Writes <stem>.<tag>.jsonl (per frame: `low` = ALL boxes conf>=0.02 [x0,y0,x1,y1,conf,n_kp] in portrait px, `ref`, `tracks`, `emitted`), .info.json, .events.
    Scripts: night-1126/p1/run.sh (4 long takes, x1760), night-1126/p3/run_0810.sh (l/x x 1760/1920 batches), night-1126/morning/{h0810,hcorpus}.py (heights).
    Hangar corpus: night-1126/p3/run_corpus.sh = `tests/replay.py --scenario tests/scenarios/S.json --trt --score --model yolo11x-pose --out ...summary.json`.
    A new detector only needs to emit the same jsonl `low` list ([x0,y0,x1,y1,conf,n_kp], person class, conf floor 0.02) per frame to be scored.
(c) Score vs truth: cd application/tests; python truth_score.py summary --truth truth0810 --replays <outdir> --tag x1760 [--stems ...] [--json out.json]
    (single take: `truth_score.py replay truth0810/<stem>.npz <stem>.<tag>.jsonl --conf 0.15`). Rule: box centre within the group's box grown 0.35 H or 0.75 H of centroid; Hungarian.
    Existing P1 jsonl: night-1126/p1 (x1760) and p3 (l/x at 1760/1920); summaries night-1126/p1/summary_x1760.json.
### TensorRT engines (not loaded)
/data/WallDance/models/: yolo{11,26}{n,s,m,l,x}-pose_{640,800,960,1280,1536,1920}.engine (2026-06 laptop builds, 15-300 MB; the 11l/11x
1280 and 960 are 10-05 builds on dev37), plus yolo11l-pose_1760x960 (712 MB), yolo11l-pose_1920x1056 (842 MB), yolo11x-pose_1760x960 (1.06 GB),
yolo11x-pose_1920x1056 (1.25 GB) built 25/11 (recipe models/_build_night/export.py). models/dev37/: ENGINES.json (TRT 11.3.0.99, 3090 sm_86, ultralytics 8.4.173),
yolo11x-pose_1280.engine (978 MB), yolo11x-pose_960.engine (604 MB). Known: models/yolo11l-pose_1280.engine fails to load on the 3090. No detect (non-pose)
engines exist: all candidates here need new engines from the ONNX above.

## 5. Problems / GPU session should fix first
- This is a detect-vs-pose change: the app/replay expects pose models (n_kp column). Non-pose detectors emit no keypoints; check what tracker/gate use n_kp.
- RF-DETR Base needs a size divisible by 56; keypoint preview detects 0 persons on this frame at 0.25 (check its output format / threshold).
- Only 1 frame was smoked, at 960 long side, CPU; accuracy per model is untested. 960 input makes aerial dancers (~25 px) vanish: use the real 1920x1056.
- ONNX files are untested in onnxruntime/TRT (exports only). Build with the app venv's TensorRT 11.3 (fp16), watch NMS-free heads (YOLO26, RT-DETR, D-FINE, RF-DETR) for TRT op support.
- `/` was NOT 99 % full (234G, 38G free); pip/uv/HF/torch caches are in D/cache; rfdetr's ~/.roboflow download (1.8 GB) went to the home dir first, was copied into D and removed.
- opencv: both opencv-python and -headless installed (ultralytics dep). Harmless here; do not run GUI calls.
- Ultralytics creates mobileclip*.ts / settings in cwd: keep cwd = D/weights.
