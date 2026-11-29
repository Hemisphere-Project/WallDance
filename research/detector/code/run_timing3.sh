#!/bin/bash
# Timing sitting 3 (28/11 ~16:10): the leads found after sitting 2, with yolo11l @ 1920x1056 again as the anchor
# of the same sitting. Two interleaved rounds, lock held per group of leads (<= 200 s + one lead).
source /data/WallDance/tmp_analysis/detector-research/code/lib.sh
M=/data/WallDance/models; E=$D/engines; S=jeudi0809_mur2__slot_7_20261008_220951
uptime >> $D/logs/timing3.log
capped 8 nice -n 0 $P $D/code/timing.py --stem $S --stack /dev/shm/wdr/$S.k8 --n 600 --warm 60 --repeat 2 \
  --lead "ref_l1920|ul:$M/yolo11l-pose_1920x1056.engine|1920x1056|off|on|0.15" \
  --lead "wx1920|ul:$E/worldx_1920x1056.engine|1920x1056|off|on|0.03" \
  --lead "wl1920|ul:$E/worldl_1920x1056.engine|1920x1056|off|on|0.03" \
  --lead "wm1920|ul:$E/worldm_1920x1056.engine|1920x1056|off|on|0.03" \
  --lead "wx640|ul:$E/worldx_640.engine|640|off|on|0.03" \
  --lead "wl640|ul:$E/worldl_640.engine|640|off|on|0.03" \
  --lead "wl1280|ul:$E/worldl_1280x1280.engine|1280|off|on|0.03" \
  --lead "y26le2e1920|ul:$E/y26le2e_1920x1056.engine|1920x1056|off|on|0.01" >> $D/logs/timing3.log 2>&1
echo "TIMING3 DONE rc=$?" >> $D/logs/timing3.log; uptime >> $D/logs/timing3.log
