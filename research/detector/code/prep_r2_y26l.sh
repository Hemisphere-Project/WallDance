#!/bin/bash
# YOLO26-l engines for R2's grid (1280 square, 1760x960): research-venv export (as its R1 ONNX), static FP16 with its 640 map.
source /data/WallDance/tmp_analysis/detector-research/code/lib.sh
LOG=$D/logs/cpu_queue_r2a.log; O=$D/weights/onnx; E=$D/engines
until grep -q "rtdetrx\|y26x" $D/logs/gpu_queue_r1.log && [ -s $E/y26x_1920x1056.fp16.onnx -o -e $E/y26x_1920x1056.FAIL ]; do sleep 30; done   # after y26x's CPU steps
for s in "1280 1280" "1760 960"; do set -- $s
  [ -s $O/yolo26l_$1x$2.onnx ] || ( disk_ok 1; source $D/env.sh; cd $D/weights && capped 8 nice -n 10 $D/venv/bin/python $D/code/export_onnx.py ul:yolo26l.pt $1 $2 >> $D/logs/export_y26l.log 2>&1 )
  [ -s $E/y26l_$1x$2.fp16.onnx ] || capped 8 nice -n 10 $P $D/code/build.py cast-static $O/yolo26l_$1x$2.onnx --map $E/maps/y26l.json --out $E/y26l_$1x$2.fp16.onnx >> $D/logs/cast_y26l.log 2>&1 || touch $E/y26l_$1x$2.FAIL
done
log "y26l R2 casts $(grep -ho '"matched": [0-9]*' $D/logs/cast_y26l.log | tr '\n' ' ')"
build_engine y26l 1280x1280 ul $O/yolo26l_1280x1280.onnx
build_engine y26l 1760x960 ul $O/yolo26l_1760x960.onnx
log "R2 PREP Y26L DONE"
