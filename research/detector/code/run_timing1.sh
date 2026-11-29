#!/bin/bash
# Timing sitting 1 (28/11, after cordee-r2 and cordee-swipe left): the standing leads and yolo11l @ 1920x1056 in the
# same sitting, two interleaved rounds, the lock taken per lead (a minute or two each). Frames: mur2 7, every 8th.
source /data/WallDance/tmp_analysis/detector-research/code/lib.sh
M=/data/WallDance/models; E=$D/engines; S=jeudi0809_mur2__slot_7_20261008_220951
capped 8 nice -n 0 $P $D/code/timing.py --stem $S --stack /dev/shm/wdr/$S.k8 --n 600 --warm 60 --repeat 2 \
  --lead "ref_l1920|ul:$M/yolo11l-pose_1920x1056.engine|1920x1056|off|on" \
  --lead "ref_l1920_def|ul:$M/yolo11l-pose_1920x1056.engine|1920x1056|def|on" \
  --lead "ref_x1920|ul:$M/yolo11x-pose_1920x1056.engine|1920x1056|off|on" \
  --lead "m1920|ul:$E/y11mpose_1920x1056.engine|1920x1056|off|on" \
  --lead "l1760|ul:$M/yolo11l-pose_1760x960.engine|1760x960|off|on" \
  --lead "l1280|ul:$E/y11lpose_1280x1280.engine|1280|off|on" \
  --lead "rtl1920|ul:$E/rtdetrl_1920x1056.engine|1920x1056|off|on" \
  --lead "rtl1760|ul:$E/rtdetrl_1760x960.engine|1760x960|off|on" \
  --lead "rtl1280|ul:$E/rtdetrl_1280x1280.engine|1280|off|on" \
  --lead "y26l1920|ul:$E/y26l_1920x1056.engine|1920x1056|off|on" \
  --lead "rtx1920|ul:$E/rtdetrx_1920x1056.engine|1920x1056|off|on" > $D/logs/timing1.log 2>&1
echo "TIMING1 DONE rc=$?" >> $D/logs/timing1.log
