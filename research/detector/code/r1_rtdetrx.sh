#!/bin/bash
# R1 for RT-DETR-x (the large size of the one family within 5 points of yolo11l): export with the app's ultralytics,
# 640 AutoCast map -> static 1920, two engines, both cells on the R1 stacks. CPU steps wait for the other CPU queues.
source /data/WallDance/tmp_analysis/detector-research/code/lib.sh
LOG=$D/logs/gpu_queue_r1.log; O=$D/weights/onnx; E=$D/engines
for s in "640 640" "1920 1056"; do set -- $s
  out=$O/app8473_rtdetr-x_$1x$2.onnx; [ -s $out ] && continue
  log "export rtdetr-x $1x$2"
  ( cd $D/weights/app8473 && CUDA_VISIBLE_DEVICES="" YOLO_AUTOINSTALL=0 YOLO_CONFIG_DIR=$D/cache/yolo-app capped 8 nice -n 10 $P -c "
import os
from ultralytics import RTDETR
p=RTDETR('rtdetr-x.pt').export(format='onnx', imgsz=($1,$2), device='cpu', dynamic=False, simplify=False, half=False, batch=1)
os.replace(p,'$out')" >> $D/logs/export_rtdetrx.log 2>&1 ) || log "EXPORT FAIL rtdetr-x $1x$2"
done
[ -s $E/rtdetrx_640.fp16.onnx ] || capped 8 nice -n 10 $P $D/code/build.py cast $O/app8473_rtdetr-x_640x640.onnx --family ul --out $E/rtdetrx_640.fp16.onnx --map $E/maps/rtdetrx.json >> $D/logs/cast_rtdetrx.log 2>&1 || touch $E/rtdetrx_640.FAIL
[ -s $E/rtdetrx_1920x1056.fp16.onnx ] || capped 8 nice -n 10 $P $D/code/build.py cast-static $O/app8473_rtdetr-x_1920x1056.onnx --map $E/maps/rtdetrx.json --out $E/rtdetrx_1920x1056.fp16.onnx >> $D/logs/cast_rtdetrx.log 2>&1 || touch $E/rtdetrx_1920x1056.FAIL
log "rtdetrx casts: $(grep -ho '"matched": [0-9]*\|"fp32_nodes": [0-9]*' $D/logs/cast_rtdetrx.log | tr '\n' ' ')"
JOBS=()
build_engine rtdetrx 1920x1056 ul $O/app8473_rtdetr-x_1920x1056.onnx && JOBS+=(--job "r1_rtdetrx_1920|ul:$E/rtdetrx_1920x1056.engine|1920x1056|cfg|on")
build_engine rtdetrx 640 ul $O/app8473_rtdetr-x_640x640.onnx && JOBS+=(--job "r1_rtdetrx_ootb|ul:$E/rtdetrx_640.engine|640|cfg|on")
for S in jeudi0809_mur__slot_5_20261008_210402 jeudi0809_mur2__slot_7_20261008_220951; do
  capped 8 nice -n 5 $P $D/code/wdr.py --stem $S --stack /dev/shm/wdr/$S.k8 --out $D/results/runs "${JOBS[@]}" >> $D/logs/run_rtdetrx.log 2>&1 || log "RUN FAIL rtdetrx $S"
done
for t in 1920 ootb; do
  [ -d $D/results/runs/r1_rtdetrx_$t ] && nice $P $D/code/score.py $D/results/runs/r1_rtdetrx_$t r1_rtdetrx_$t --set r1 --show 0.15,0.25,0.50 \
    --json $D/results/runs/r1_rtdetrx_$t/score.json 2>&1 | grep _pooled | sed "s/^/rtdetrx $t /" | tee -a $LOG
done
log "R1 DONE rtdetrx"
