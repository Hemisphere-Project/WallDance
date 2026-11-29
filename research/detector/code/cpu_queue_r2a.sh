#!/bin/bash
# R2 prep, CPU, one heavy job at a time: pose ONNX exported by the app's ultralytics 8.4.173 (the reference engines'
# exporter), AutoCast at 640 (ORT reference at the small input) and static FP16 for the larger inputs with that map.
source /data/WallDance/tmp_analysis/detector-research/code/lib.sh
LOG=$D/logs/cpu_queue_r2a.log; O=$D/weights/onnx; E=$D/engines
mkdir -p $D/weights/app8473
exp() {  # model.pt H W
  local out=$O/app8473_${1%.pt}_$2x$3.onnx; [ -s $out ] && return 0
  cp -n /data/WallDance/models/$1 $D/weights/app8473/
  log "export $1 $2x$3"
  ( cd $D/weights/app8473 && CUDA_VISIBLE_DEVICES="" YOLO_AUTOINSTALL=0 YOLO_CONFIG_DIR=$D/cache/yolo-app capped 8 nice -n 10 $P -c "
import os
from ultralytics import YOLO
p=YOLO('$1').export(format='onnx', imgsz=($2,$3), device='cpu', dynamic=False, simplify=False, half=False, batch=1)
os.replace(p,'$out')" >> $D/logs/export_r2a.log 2>&1 ) && log "ok export $1 $2x$3" || log "EXPORT FAIL $1 $2x$3"
}
exp yolo11l-pose.pt 640 640; exp yolo11l-pose.pt 1280 1280; exp yolo11m-pose.pt 640 640; exp yolo11m-pose.pt 1920 1056
for tag in y11lpose y11mpose; do
  m=${tag/y11/yolo11}; m=${m/pose/-pose}
  if [ ! -s $E/${tag}_640.fp16.onnx ]; then
    log "cast $tag 640"; capped 8 nice -n 10 $P $D/code/build.py cast $O/app8473_${m}_640x640.onnx --family ul --out $E/${tag}_640.fp16.onnx --map $E/maps/$tag.json >> $D/logs/cast_$tag.log 2>&1 && log "ok cast $tag 640" || log "CAST FAIL $tag 640"
  fi
done
for j in "y11lpose yolo11l-pose 1280x1280" "y11mpose yolo11m-pose 1920x1056"; do set -- $j
  [ -s $E/${1}_$3.fp16.onnx ] && continue
  log "cast-static $1 $3"; capped 8 nice -n 10 $P $D/code/build.py cast-static $O/app8473_$2_$3.onnx --map $E/maps/$1.json --out $E/${1}_$3.fp16.onnx >> $D/logs/cast_$1.log 2>&1 && log "ok cast-static $1 $3 $(tail -1 $D/logs/cast_$1.log | grep -o '"matched": [0-9]*')" || log "CAST FAIL $1 $3"
done
log "CPU QUEUE R2A DONE"
