#!/bin/bash
# Make-up of the two runs stopped at 13:01 on 28/11 (they starved on the old non-blocking lock poll):
# R1 yoloe11l on mur 5 (after the R1 GPU queue), pass A1 on mur2 7 (after pass A2: one decoder at a time).
source /data/WallDance/tmp_analysis/detector-research/code/lib.sh
LOG=$D/logs/gpu_queue_r1.log; E=$D/engines
until grep -q "GPU QUEUE R1 DONE" $D/logs/gpu_queue_r1.log; do sleep 60; done
S=jeudi0809_mur__slot_5_20261008_210402
capped 8 nice -n 5 $P $D/code/wdr.py --stem $S --stack /dev/shm/wdr/$S.k8 --out $D/results/runs \
  --job "r1_yoloe11l_1920|ul:$E/yoloe11l_1920x1056.engine|1920x1056|cfg|on" --job "r1_yoloe11l_ootb|ul:$E/yoloe11l_640.engine|640|cfg|on" >> $D/logs/run_yoloe11l.log 2>&1 || log "RUN FAIL makeup yoloe11l"
for t in 1920 ootb; do nice $P $D/code/score.py $D/results/runs/r1_yoloe11l_$t r1_yoloe11l_$t --set r1 --show 0.15,0.25,0.50 \
  --json $D/results/runs/r1_yoloe11l_$t/score.json 2>&1 | grep _pooled | sed "s/^/yoloe11l (makeup) $t /" | tee -a $LOG; done
log "MAKEUP yoloe11l DONE"
until grep -q "PASS A LAUNCHER DONE" $D/logs/cpu_queue_r2a.log; do sleep 60; done
$D/code/run_pass.sh A1 4 $D/results/pass_A1.run.jobs jeudi0809_mur2__slot_7_20261008_220951
log "MAKEUP A1 mur2 7 DONE"
