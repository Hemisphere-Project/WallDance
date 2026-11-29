#!/bin/bash
# INT8 YOLO-World v2-x @ 640 on the R1 sample (its FP16 twin: r1_worldx_ootb), then timed beside FP16 + the anchor.
source /data/WallDance/tmp_analysis/detector-research/code/lib.sh
LOG=$D/logs/cpu_queue_r2a.log; E=$D/engines; M=/data/WallDance/models
for S in jeudi0809_mur__slot_5_20261008_210402 jeudi0809_mur2__slot_7_20261008_220951; do
  WDR_LOW=0.005 capped 8 nice -n 5 $P $D/code/wdr.py --stem $S --stack /dev/shm/wdr/$S.k8 --out $D/results/runs \
    --job "r1_wxint8_640|ul:$E/worldxint8_640.engine|640|cfg|on" --job "r1_wx640_lowfloor|ul:$E/worldx_640.engine|640|cfg|on" >> $D/logs/run_int8.log 2>&1 || log "RUN FAIL int8 $S"
done
for t in r1_wxint8_640 r1_wx640_lowfloor; do nice $P $D/code/score.py $D/results/runs/$t $t --set r1 --show 0.03,0.15 \
  --json $D/results/runs/$t/score.json 2>&1 | grep _pooled | sed "s/^/$t /" | tee -a $LOG; done
S=jeudi0809_mur2__slot_7_20261008_220951
capped 8 nice -n 0 $P $D/code/timing.py --stem $S --stack /dev/shm/wdr/$S.k8 --n 600 --warm 60 --repeat 2 \
  --lead "ref_l1920|ul:$M/yolo11l-pose_1920x1056.engine|1920x1056|off|on|0.15" \
  --lead "wx640|ul:$E/worldx_640.engine|640|off|on|0.03" \
  --lead "wxint8_640|ul:$E/worldxint8_640.engine|640|off|on|0.03" >> $D/logs/timing4.log 2>&1
log "INT8 X CHECK DONE"
