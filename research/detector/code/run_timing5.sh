#!/bin/bash
# Timing sitting 5 (28/11 evening): each standing lead at its one setting (enhancement included), YOLO's one setting
# and the build as the same-sitting anchor. Two interleaved rounds, lock per group of leads.
source /data/WallDance/tmp_analysis/detector-research/code/lib.sh
M=/data/WallDance/models; E=$D/engines; S=jeudi0809_mur2__slot_7_20261008_220951
uptime >> $D/logs/timing5.log
capped 8 nice -n 0 $P $D/code/timing.py --stem $S --stack /dev/shm/wdr/$S.k8 --n 600 --warm 60 --repeat 2 \
  --lead "ref_l1920|ul:$M/yolo11l-pose_1920x1056.engine|1920x1056|off|on|0.15" \
  --lead "one_l1920_def_full|ul:$M/yolo11l-pose_1920x1056.engine|1920x1056|def|off|0.10" \
  --lead "one_wx1920_def|ul:$E/worldx_1920x1056.engine|1920x1056|def|on|0.05" \
  --lead "one_wl1760_def|ul:$E/worldl_1760x960.engine|1760x960|def|on|0.10" \
  --lead "wx640_def|ul:$E/worldx_640.engine|640|def|on|0.05" >> $D/logs/timing5.log 2>&1
echo "TIMING5 DONE rc=$?" >> $D/logs/timing5.log; uptime >> $D/logs/timing5.log
