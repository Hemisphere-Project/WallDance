#!/bin/bash
# R1 CPU queue, strictly one CPU-heavy job at a time: the missing export, then per model the small-input AutoCast
# (ORT reference at 640/576, capped 8G) and the static FP16 conversion of the 1920 ONNX with its map (no ORT).
source /data/WallDance/tmp_analysis/detector-research/code/lib.sh
LOG=$D/logs/cpu_queue_r1.log; O=$D/weights/onnx; E=$D/engines
if [ ! -s $O/app8473_rtdetr-l_1920x1056.onnx ]; then
  log "export rtdetr-l 1920x1056 (app ultralytics 8.4.173)"
  ( cd $D/weights/app8473 && CUDA_VISIBLE_DEVICES="" YOLO_AUTOINSTALL=0 YOLO_CONFIG_DIR=$D/cache/yolo-app capped 8 nice -n 10 $P -c "
import os
from ultralytics import RTDETR
p=RTDETR('rtdetr-l.pt').export(format='onnx', imgsz=(1920,1056), device='cpu', dynamic=False, simplify=False, half=False, batch=1)
os.replace(p,'$O/app8473_rtdetr-l_1920x1056.onnx')" >> $D/logs/export_rtdetr_1920.log 2>&1 ) && log "ok export" || log "EXPORT FAIL rtdetr-l 1920"
fi
grep -v '^#' $D/results/r1_models.txt | while read -r tag fam big small sshape; do
  [ -z "$tag" ] && continue
  cf=$fam; [ "$fam" = "rfdetr_kp" ] && cf=rfdetr
  sm=$(ls $O/$small | head -1); bg=$(ls $O/$big | head -1)
  if [ ! -s $E/${tag}_${sshape}.fp16.onnx ]; then
    log "cast $tag $sshape"
    capped 8 nice -n 10 $P $D/code/build.py cast $sm --family $cf --out $E/${tag}_${sshape}.fp16.onnx --map $E/maps/$tag.json \
      >> $D/logs/cast_${tag}.log 2>&1 && log "ok $tag $sshape $(tail -1 $D/logs/cast_${tag}.log | cut -c1-160)" || { log "CAST FAIL $tag $sshape"; touch $E/${tag}_${sshape}.FAIL; }
  fi
  if [ ! -s $E/${tag}_1920x1056.fp16.onnx ]; then
    log "cast-static $tag 1920x1056"
    capped 8 nice -n 10 $P $D/code/build.py cast-static $bg --map $E/maps/$tag.json --out $E/${tag}_1920x1056.fp16.onnx \
      >> $D/logs/cast_${tag}.log 2>&1 && log "ok $tag 1920 $(tail -1 $D/logs/cast_${tag}.log | cut -c1-200)" || { log "CAST FAIL $tag 1920"; touch $E/${tag}_1920x1056.FAIL; }
  fi
done
log "CPU QUEUE R1 DONE"
