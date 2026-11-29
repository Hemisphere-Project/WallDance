#!/bin/bash
# RF-DETR keypoint preview, the other reading of its 2-slot logits (slot 0 = person): its R1 with slot 1 found ~4-18 %.
source /data/WallDance/tmp_analysis/detector-research/code/lib.sh
LOG=$D/logs/gpu_queue_r1.log; E=$D/engines
for S in jeudi0809_mur__slot_5_20261008_210402 jeudi0809_mur2__slot_7_20261008_220951; do
  WDR_KP_SLOT=0 capped 8 nice -n 5 $P $D/code/wdr.py --stem $S --stack /dev/shm/wdr/$S.k8 --out $D/results/runs \
    --job "r1_rfdetrkp0_1920|trt:$E/rfdetrkp_1920x1056.engine:rfdetr_kp|1920x1056|cfg|on" --job "r1_rfdetrkp0_ootb|trt:$E/rfdetrkp_576.engine:rfdetr_kp|576|cfg|on" >> $D/logs/run_rfdetrkp0.log 2>&1 || log "RUN FAIL rfdetrkp0 $S"
done
for t in 1920 ootb; do nice $P $D/code/score.py $D/results/runs/r1_rfdetrkp0_$t r1_rfdetrkp0_$t --set r1 --show 0.15,0.25,0.50 \
  --json $D/results/runs/r1_rfdetrkp0_$t/score.json 2>&1 | grep _pooled | sed "s/^/rfdetrkp slot0 $t /" | tee -a $LOG; done
log "R1 DONE rfdetrkp0"
