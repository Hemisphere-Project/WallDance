#!/bin/bash
# R1 for YOLO26-l's own NMS-free head (export nms=False -> end2end: one-to-one head, top-300, no NMS), the head YOLO26
# deploys with; the first YOLO26-l run used the one-to-many head + NMS (nms=None export). Same two cells, R1 stacks.
source /data/WallDance/tmp_analysis/detector-research/code/lib.sh
LOG=$D/logs/gpu_queue_r1.log; O=$D/weights/onnx; E=$D/engines
source $D/env.sh
for s in "640 640" "1920 1056"; do set -- $s
  out=$O/yolo26l-e2e_$1x$2.onnx; [ -s $out ] && continue
  disk_ok 1
  ( cd $D/weights && CUDA_VISIBLE_DEVICES="" capped 8 nice -n 10 $D/venv/bin/python -c "
import os
from ultralytics import YOLO
p=YOLO('yolo26l.pt').export(format='onnx', imgsz=($1,$2), device='cpu', dynamic=False, simplify=False, half=False, batch=1, nms=False)
os.replace(p,'$out')" >> $D/logs/export_y26le2e.log 2>&1 ) || log "EXPORT FAIL y26le2e $1x$2"
done
source /data/WallDance/models/_build_night/gpuenv.sh
[ -s $E/y26le2e_640.fp16.onnx ] || capped 8 nice -n 10 $P $D/code/build.py cast $O/yolo26l-e2e_640x640.onnx --family ul --out $E/y26le2e_640.fp16.onnx --map $E/maps/y26le2e.json >> $D/logs/cast_y26le2e.log 2>&1 || touch $E/y26le2e_640.FAIL
[ -s $E/y26le2e_1920x1056.fp16.onnx ] || capped 8 nice -n 10 $P $D/code/build.py cast-static $O/yolo26l-e2e_1920x1056.onnx --map $E/maps/y26le2e.json --out $E/y26le2e_1920x1056.fp16.onnx >> $D/logs/cast_y26le2e.log 2>&1 || touch $E/y26le2e_1920x1056.FAIL
log "y26le2e casts: $(grep -ho '"matched": [0-9]*\|"fp32_nodes": [0-9]*' $D/logs/cast_y26le2e.log | tr '\n' ' ')"
JOBS=()
build_engine y26le2e 1920x1056 ul $O/yolo26l-e2e_1920x1056.onnx && JOBS+=(--job "r1_y26le2e_1920|ul:$E/y26le2e_1920x1056.engine|1920x1056|cfg|on")
build_engine y26le2e 640 ul $O/yolo26l-e2e_640x640.onnx && JOBS+=(--job "r1_y26le2e_ootb|ul:$E/y26le2e_640.engine|640|cfg|on")
for S in jeudi0809_mur__slot_5_20261008_210402 jeudi0809_mur2__slot_7_20261008_220951; do
  WDR_LOW=0.005 capped 8 nice -n 5 $P $D/code/wdr.py --stem $S --stack /dev/shm/wdr/$S.k8 --out $D/results/runs "${JOBS[@]}" >> $D/logs/run_y26le2e.log 2>&1 || log "RUN FAIL y26le2e $S"
done
for t in 1920 ootb; do
  [ -d $D/results/runs/r1_y26le2e_$t ] && nice $P $D/code/score.py $D/results/runs/r1_y26le2e_$t r1_y26le2e_$t --set r1 --show 0.15,0.25,0.50 \
    --json $D/results/runs/r1_y26le2e_$t/score.json 2>&1 | grep _pooled | sed "s/^/y26le2e $t /" | tee -a $LOG
done
log "R1 DONE y26le2e"
