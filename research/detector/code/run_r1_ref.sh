#!/bin/bash
# R1 references: yolo11l-pose and yolo11x-pose @ 1920x1056 (the shipped engines) on the R1 stacks (every 8th frame).
source /data/WallDance/tmp_analysis/detector-research/code/lib.sh
LOG=$D/logs/gpu_queue_r1.log; M=/data/WallDance/models
for S in jeudi0809_mur__slot_5_20261008_210402 jeudi0809_mur2__slot_7_20261008_220951; do
  capped 8 nice -n 5 $P $D/code/wdr.py --stem $S --stack /dev/shm/wdr/$S.k8 --out $D/results/runs \
    --job "r1_ref_l1920|ul:$M/yolo11l-pose_1920x1056.engine|1920x1056|cfg|on" \
    --job "r1_ref_x1920|ul:$M/yolo11x-pose_1920x1056.engine|1920x1056|cfg|on" >> $D/logs/run_ref.log 2>&1 || log "RUN FAIL ref $S"
done
for t in l1920 x1920; do
  nice $P $D/code/score.py $D/results/runs/r1_ref_$t r1_ref_$t --set r1 --show 0.15,0.25,0.50 \
    --json $D/results/runs/r1_ref_$t/score.json 2>&1 | grep _pooled | sed "s/^/ref $t /" | tee -a $LOG
done
log "R1 DONE ref"
