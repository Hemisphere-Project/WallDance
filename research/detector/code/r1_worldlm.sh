#!/bin/bash
# R1 for YOLO-World v2's mid sizes (l, m: the speed lead; x surprised at R1). Prompt « person ». After the x grid's CPU steps.
source /data/WallDance/tmp_analysis/detector-research/code/lib.sh
LOG=$D/logs/gpu_queue_r1.log; O=$D/weights/onnx; E=$D/engines
until grep -q "worldx R2 casts" $D/logs/cpu_queue_r2a.log; do sleep 30; done
source $D/env.sh
for m in l m; do
  [ -s $D/weights/yolov8$m-worldv2.pt ] || ( cd $D/weights && $D/venv/bin/python -c "
from ultralytics.utils.downloads import attempt_download_asset
print(attempt_download_asset('yolov8$m-worldv2.pt'))" >> $D/logs/export_world.log 2>&1 )
  for s in "640 640" "1920 1056"; do set -- $s
    [ -s $O/yolov8$m-worldv2_$1x$2.onnx ] || ( disk_ok 1; cd $D/weights && capped 8 nice -n 10 $D/venv/bin/python $D/code/export_onnx.py world:yolov8$m-worldv2.pt $1 $2 >> $D/logs/export_world.log 2>&1 )
  done
done
source /data/WallDance/models/_build_night/gpuenv.sh
for m in l m; do t=world$m
  [ -s $E/${t}_640.fp16.onnx ] || capped 8 nice -n 10 $P $D/code/build.py cast $O/yolov8$m-worldv2_640x640.onnx --family ul --out $E/${t}_640.fp16.onnx --map $E/maps/$t.json >> $D/logs/cast_$t.log 2>&1 || touch $E/${t}_640.FAIL
  [ -s $E/${t}_1920x1056.fp16.onnx ] || capped 8 nice -n 10 $P $D/code/build.py cast-static $O/yolov8$m-worldv2_1920x1056.onnx --map $E/maps/$t.json --out $E/${t}_1920x1056.fp16.onnx >> $D/logs/cast_$t.log 2>&1 || touch $E/${t}_1920x1056.FAIL
done
log "world l/m casts done"
for m in l m; do t=world$m; JOBS=()
  build_engine $t 1920x1056 ul $O/yolov8$m-worldv2_1920x1056.onnx && JOBS+=(--job "r1_${t}_1920|ul:$E/${t}_1920x1056.engine|1920x1056|cfg|on")
  build_engine $t 640 ul $O/yolov8$m-worldv2_640x640.onnx && JOBS+=(--job "r1_${t}_ootb|ul:$E/${t}_640.engine|640|cfg|on")
  for S in jeudi0809_mur__slot_5_20261008_210402 jeudi0809_mur2__slot_7_20261008_220951; do
    WDR_LOW=0.005 capped 8 nice -n 5 $P $D/code/wdr.py --stem $S --stack /dev/shm/wdr/$S.k8 --out $D/results/runs "${JOBS[@]}" >> $D/logs/run_$t.log 2>&1 || log "RUN FAIL $t $S"
  done
  for c in 1920 ootb; do
    [ -d $D/results/runs/r1_${t}_$c ] && nice $P $D/code/score.py $D/results/runs/r1_${t}_$c r1_${t}_$c --set r1 --show 0.15,0.25,0.50 \
      --json $D/results/runs/r1_${t}_$c/score.json 2>&1 | grep _pooled | sed "s/^/$t $c /" | tee -a $LOG
  done
  log "R1 DONE $t"
done
