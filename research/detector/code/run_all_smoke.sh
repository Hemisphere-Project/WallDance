#!/bin/bash
# usage: source env.sh; bash code/run_all_smoke.sh   (CPU only; each model in its own process)
source /data/WallDance/tmp_analysis/detector-research/env.sh
cd /data/WallDance/tmp_analysis/detector-research; F=cache/frame_mur2s6_4403.png
for k in ul:yolo11l.pt ul:yolo11x.pt ul:yolo26l.pt ul:yolo26x.pt ul:rtdetr-l.pt ul:rtdetr-x.pt yoloe:yoloe-11l-seg.pt yoloe:yoloe-26l-seg.pt world:yolov8x-worldv2.pt hf:ustc-community__dfine-large-coco hf:ustc-community__dfine-xlarge-coco hf:PekingU__rtdetr_v2_r50vd hf:PekingU__rtdetr_v2_r101vd; do
  echo "== $k"; venv/bin/python code/smoke_cpu.py $k $F 2>&1 | tail -2 | cut -c1-400
done
for k in RFDETRNano RFDETRSmall RFDETRMedium RFDETRBase RFDETRLarge RFDETRKeypointPreview; do
  echo "== rfdetr:$k"; HOME=/data/WallDance/tmp_analysis/detector-research/cache/home venv/bin/python code/smoke_cpu.py rfdetr:$k $F 2>&1 | tail -2 | cut -c1-400
done
echo ALLDONE
