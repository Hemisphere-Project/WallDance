#!/bin/bash
# INT8 Q/DQ for YOLO-World v2 x and l @ 640 (retry with the GPU visible), engines, then their cells join pass B.
source /data/WallDance/tmp_analysis/detector-research/code/lib.sh
LOG=$D/logs/cpu_queue_r2a.log; O=$D/weights/onnx; E=$D/engines; C=$D/cache/calib_640_off.npy
for m in x l; do
  q=$E/world${m}_640.int8.onnx
  [ -s $q ] || capped 10 nice -n 10 $P $D/code/build.py int8 $O/yolov8${m}-worldv2_640x640.onnx --calib $C --out $q >> $D/logs/int8.log 2>&1 || { log "INT8 QUANT FAIL world$m (retry)"; continue; }
  eng=$E/world${m}int8_640.engine
  if [ ! -s $eng ]; then
    disk_ok 1; wait_mem 8
    flock -w 3600 -x /tmp/wd-gpu.lock timeout 900 systemd-run --user --scope -q -p MemoryMax=8G -p MemorySwapMax=0 -- \
      nice -n 5 $P $D/code/build.py engine $q $eng --header-from $O/yolov8${m}-worldv2_640x640.onnx >> $D/logs/int8.log 2>&1 || log "INT8 BUILD FAIL world$m"
    sleep 30
  fi
  if [ -s $eng ]; then
    log "ok int8 world$m 640"
    grep -q "p2_w${m}int8_640" $D/results/pass_B.jobs || echo "p2_w${m}int8_640_off_on|ul:$eng|640|off|on" >> $D/results/pass_B.jobs
  fi
done
log "INT8 RETRY DONE"
