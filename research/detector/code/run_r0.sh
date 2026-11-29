#!/bin/bash
# R0 gate: yolo11l-pose and yolo11x-pose @ 1920x1056 through the harness, full frame rate, the four long takes.
# Decoder (CPU) streams 500-frame segments to tmpfs (at most 4 pending); the consumer runs both engines on each
# segment under the GPU lock in chunks <= 290 s with 30 s gaps, and deletes the segment.
D=/data/WallDance/tmp_analysis/detector-research
source /data/WallDance/models/_build_night/gpuenv.sh
P=/data/WallDance/application/.venv/bin/python
M=/data/WallDance/models
for pt in "jeudi0809_mur slot_5_20261008_210402" "jeudi0809_mur2 slot_6_20261008_215704" "jeudi0809_mur2 slot_7_20261008_220951" "jeudi0809_mur2 slot_8_20261008_221927"; do
  set -- $pt; S=${1}__$2; ST=/dev/shm/wdr/$S.k1
  rm -rf $ST
  nice -n 10 $P $D/code/decode.py $1 $2.avi --every 1 --out $ST --seg 500 --ahead 4 > $D/logs/r0_decode_$S.log 2>&1 &
  DP=$!
  nice -n 5 $P $D/code/wdr.py --stem $S --stack $ST --delete --out $D/results/runs \
    --job "r0_l1920|ul:$M/yolo11l-pose_1920x1056.engine|1920x1056|cfg|on" \
    --job "r0_x1920|ul:$M/yolo11x-pose_1920x1056.engine|1920x1056|cfg|on" > $D/logs/r0_run_$S.log 2>&1
  echo "$(date +%T) $S rc=$?" >> $D/logs/r0.done
  wait $DP; rm -rf $ST
done
echo "$(date +%T) ALL" >> $D/logs/r0.done
