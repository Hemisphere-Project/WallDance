#!/bin/bash
# INT8 for YOLO-World v2 x and l at 640 (the speed lead): ~512 calibration frames from mur25m-ceinture-0610 (06/10,
# another wall, never scored) through the app's preprocessing, ModelOpt Q/DQ (ORT CPU at 640, capped), TRT build.
source /data/WallDance/tmp_analysis/detector-research/code/lib.sh
LOG=$D/logs/cpu_queue_r2a.log; O=$D/weights/onnx; E=$D/engines; C=$D/cache/calib_640_off.npy
until grep -q "PASS A4 LAUNCHER DONE" $LOG; do sleep 60; done
[ -s $C ] || { disk_ok 2; capped 8 nice -n 5 $P $D/code/calib_frames.py --shape 640 --enh off --roi on --every 8 --max 512 --out $C \
     mur25m-ceinture-0610__slot_3_20261006_212855 mur25m-ceinture-0610__slot_4_20261006_213310 >> $D/logs/int8.log 2>&1 || log "CALIB FAIL"; }
for m in x l; do
  q=$E/world${m}_640.int8.onnx
  [ -s $q ] || capped 10 nice -n 10 $P $D/code/build.py int8 $O/yolov8${m}-worldv2_640x640.onnx --calib $C --out $q >> $D/logs/int8.log 2>&1 || { log "INT8 QUANT FAIL world$m"; continue; }
  eng=$E/world${m}int8_640.engine
  if [ ! -s $eng ]; then
    disk_ok 1; wait_mem 8
    flock -w 3600 -x /tmp/wd-gpu.lock timeout 900 systemd-run --user --scope -q -p MemoryMax=8G -p MemorySwapMax=0 -- \
      nice -n 5 $P $D/code/build.py engine $q $eng --header-from $O/yolov8${m}-worldv2_640x640.onnx >> $D/logs/int8.log 2>&1 || log "INT8 BUILD FAIL world$m"
    sleep 30
  fi
  [ -s $eng ] && log "ok int8 world$m 640 $(tail -1 $D/logs/int8.log | cut -c1-120)"
done
log "INT8 WORLD640 DONE"
