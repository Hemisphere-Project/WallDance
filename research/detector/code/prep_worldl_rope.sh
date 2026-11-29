#!/bin/bash
# World l @ 1280 with the prompt « person hanging on a rope » (the cheaper twin of the prompt lead), engine only.
source /data/WallDance/tmp_analysis/detector-research/code/lib.sh
LOG=$D/logs/plan29.log; O=$D/weights/onnx; E=$D/engines
source $D/env.sh
[ -s $O/worldl-rope_1280x1280.onnx ] || ( disk_ok 1; cd $D/weights && capped 8 nice -n 10 $D/venv/bin/python $D/code/export_world_prompt.py l 1280 1280 rope "person hanging on a rope" >> $D/logs/plan29_export.log 2>&1 )
source /data/WallDance/models/_build_night/gpuenv.sh
[ -s $E/worldlrope_1280x1280.fp16.onnx ] || capped 8 nice -n 10 $P $D/code/build.py cast-static $O/worldl-rope_1280x1280.onnx --map $E/maps/worldl.json --out $E/worldlrope_1280x1280.fp16.onnx >> $D/logs/plan29_cast.log 2>&1 || touch $E/worldlrope_1280x1280.FAIL
build_engine worldlrope 1280x1280 ul $O/worldl-rope_1280x1280.onnx
log "WORLDL ROPE ENGINE DONE"
