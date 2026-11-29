#!/bin/bash
# YOLO-World v2-x engines for its R2 grid (1280 square, 1760x960), prompt « person » baked in; static FP16 with its 640 map.
source /data/WallDance/tmp_analysis/detector-research/code/lib.sh
LOG=$D/logs/cpu_queue_r2a.log; O=$D/weights/onnx; E=$D/engines
until grep -q "y26le2e casts" $D/logs/gpu_queue_r1.log; do sleep 30; done      # one CPU job at a time
for s in "1280 1280" "1760 960"; do set -- $s
  [ -s $O/yolov8x-worldv2_$1x$2.onnx ] || ( disk_ok 1; source $D/env.sh; cd $D/weights && capped 8 nice -n 10 $D/venv/bin/python $D/code/export_onnx.py world:yolov8x-worldv2.pt $1 $2 >> $D/logs/export_world.log 2>&1 )
  [ -s $E/worldx_$1x$2.fp16.onnx ] || capped 8 nice -n 10 $P $D/code/build.py cast-static $O/yolov8x-worldv2_$1x$2.onnx --map $E/maps/worldx.json --out $E/worldx_$1x$2.fp16.onnx >> $D/logs/cast_worldx.log 2>&1 || touch $E/worldx_$1x$2.FAIL
done
log "worldx R2 casts $(grep -ho '"matched": [0-9]*' $D/logs/cast_worldx.log | tr '\n' ' ')"
build_engine worldx 1280x1280 ul $O/yolov8x-worldv2_1280x1280.onnx
build_engine worldx 1760x960 ul $O/yolov8x-worldv2_1760x960.onnx
log "R2 PREP WORLDX DONE"
