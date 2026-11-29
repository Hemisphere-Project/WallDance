#!/bin/bash
# RT-DETR-l engines for R2's coarse grid (1280 square, 1760x960): app-ultralytics export, static FP16 with the 640 map.
source /data/WallDance/tmp_analysis/detector-research/code/lib.sh
LOG=$D/logs/cpu_queue_r2a.log; O=$D/weights/onnx; E=$D/engines
until [ -s $E/rtdetrx_1920x1056.fp16.onnx ] || [ -e $E/rtdetrx_1920x1056.FAIL ]; do sleep 20; done   # one CPU job at a time
for s in "1280 1280" "1760 960"; do set -- $s
  out=$O/app8473_rtdetr-l_$1x$2.onnx
  [ -s $out ] || ( cd $D/weights/app8473 && CUDA_VISIBLE_DEVICES="" YOLO_AUTOINSTALL=0 YOLO_CONFIG_DIR=$D/cache/yolo-app capped 8 nice -n 10 $P -c "
import os
from ultralytics import RTDETR
p=RTDETR('rtdetr-l.pt').export(format='onnx', imgsz=($1,$2), device='cpu', dynamic=False, simplify=False, half=False, batch=1)
os.replace(p,'$out')" >> $D/logs/export_r2a.log 2>&1 ) || log "EXPORT FAIL rtdetr-l $1x$2"
  [ -s $E/rtdetrl_$1x$2.fp16.onnx ] || capped 8 nice -n 10 $P $D/code/build.py cast-static $out --map $E/maps/rtdetrl.json --out $E/rtdetrl_$1x$2.fp16.onnx >> $D/logs/cast_rtdetrl.log 2>&1 || touch $E/rtdetrl_$1x$2.FAIL
done
log "rtdetrl R2 casts $(grep -ho '"matched": [0-9]*' $D/logs/cast_rtdetrl.log | tr '\n' ' ')"
build_engine rtdetrl 1280x1280 ul $O/app8473_rtdetr-l_1280x1280.onnx
build_engine rtdetrl 1760x960 ul $O/app8473_rtdetr-l_1760x960.onnx
log "R2 PREP RTDETRL DONE"
