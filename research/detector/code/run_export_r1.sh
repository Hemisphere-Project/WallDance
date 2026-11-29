#!/bin/bash
# R1 out-of-the-box ONNX (vendor default input) + RT-DETR re-exported by the app's ultralytics 8.4.173. CPU only.
D=/data/WallDance/tmp_analysis/detector-research
source $D/env.sh; cd $D/weights
for k in "ul:yolo11l.pt 640 640" "ul:yolo26l.pt 640 640" "yoloe:yoloe-11l-seg.pt 640 640" "yoloe:yoloe-26l-seg.pt 640 640" \
         "world:yolov8x-worldv2.pt 640 640" "hf:ustc-community__dfine-large-coco 640 640" "hf:PekingU__rtdetr_v2_r50vd 640 640"; do
  set -- $k; nice -n 10 $D/venv/bin/python $D/code/export_onnx.py $1 $2 $3 2>>$D/logs/export_r1.err
done
for k in "rfdetr:RFDETRMedium 576 576" "rfdetr:RFDETRKeypointPreview 576 576"; do
  set -- $k; HOME=$RFDETR_HOME nice -n 10 $D/venv/bin/python $D/code/export_onnx.py $1 $2 $3 2>>$D/logs/export_r1.err
done
# RT-DETR-l with the app venv's ultralytics (its RTDETRPredictor decodes the (1, 300, 84) head; 8.4.220 exports another format)
mkdir -p $D/weights/app8473; cp -n $D/weights/rtdetr-l.pt $D/weights/rtdetr-x.pt $D/weights/app8473/
cd $D/weights/app8473
for s in "640 640" "1920 1056"; do set -- $s
  CUDA_VISIBLE_DEVICES="" YOLO_AUTOINSTALL=0 YOLO_CONFIG_DIR=$D/cache/yolo-app nice -n 10 /data/WallDance/application/.venv/bin/python -c "
import os, json, time
from ultralytics import RTDETR
t=time.time(); p=RTDETR('rtdetr-l.pt').export(format='onnx', imgsz=($1,$2), device='cpu', dynamic=False, simplify=False, half=False, batch=1)
out='$D/weights/onnx/app8473_rtdetr-l_$1x$2.onnx'; os.replace(p,out); print(json.dumps({'key':'app8473:rtdetr-l','onnx':out,'s':round(time.time()-t,1)}))
" 2>>$D/logs/export_r1.err | tee -a $D/results/export_onnx.jsonl
done
echo ALL
