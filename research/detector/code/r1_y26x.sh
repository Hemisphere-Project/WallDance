#!/bin/bash
# R1 for YOLO26-x (the large size of YOLO26, whose l was within 5 points at equal false boxes). CPU steps after pass A1.
source /data/WallDance/tmp_analysis/detector-research/code/lib.sh
LOG=$D/logs/gpu_queue_r1.log; O=$D/weights/onnx; E=$D/engines
until grep -q "PASS A1 DONE" $D/logs/pass_A1.log 2>/dev/null; do sleep 30; done
source $D/env.sh
[ -s $O/yolo26x_640x640.onnx ] || ( disk_ok 1; cd $D/weights && capped 8 nice -n 10 $D/venv/bin/python $D/code/export_onnx.py ul:yolo26x.pt 640 640 >> $D/logs/export_y26x.log 2>&1 )
source /data/WallDance/models/_build_night/gpuenv.sh
[ -s $E/y26x_640.fp16.onnx ] || capped 8 nice -n 10 $P $D/code/build.py cast $O/yolo26x_640x640.onnx --family ul --out $E/y26x_640.fp16.onnx --map $E/maps/y26x.json >> $D/logs/cast_y26x.log 2>&1 || touch $E/y26x_640.FAIL
[ -s $E/y26x_1920x1056.fp16.onnx ] || capped 8 nice -n 10 $P $D/code/build.py cast-static $O/yolo26x_1920x1056.onnx --map $E/maps/y26x.json --out $E/y26x_1920x1056.fp16.onnx >> $D/logs/cast_y26x.log 2>&1 || touch $E/y26x_1920x1056.FAIL
JOBS=()
build_engine y26x 1920x1056 ul $O/yolo26x_1920x1056.onnx && JOBS+=(--job "r1_y26x_1920|ul:$E/y26x_1920x1056.engine|1920x1056|cfg|on")
build_engine y26x 640 ul $O/yolo26x_640x640.onnx && JOBS+=(--job "r1_y26x_ootb|ul:$E/y26x_640.engine|640|cfg|on")
for S in jeudi0809_mur__slot_5_20261008_210402 jeudi0809_mur2__slot_7_20261008_220951; do
  capped 8 nice -n 5 $P $D/code/wdr.py --stem $S --stack /dev/shm/wdr/$S.k8 --out $D/results/runs "${JOBS[@]}" >> $D/logs/run_y26x.log 2>&1 || log "RUN FAIL y26x $S"
done
for t in 1920 ootb; do
  [ -d $D/results/runs/r1_y26x_$t ] && nice $P $D/code/score.py $D/results/runs/r1_y26x_$t r1_y26x_$t --set r1 --show 0.15,0.25,0.50 \
    --json $D/results/runs/r1_y26x_$t/score.json 2>&1 | grep _pooled | sed "s/^/y26x $t /" | tee -a $LOG
done
log "R1 DONE y26x"
