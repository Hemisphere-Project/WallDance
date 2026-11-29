#!/bin/bash
# INT8 for YOLO-World v2 @ 640, second try (the one fix allowed: onnxslim first; ModelOpt's MHA walk crashed on the raw
# export). 256 calibration frames (06/10 night). Engines, then the cells join pass B.
source /data/WallDance/tmp_analysis/detector-research/code/lib.sh
LOG=$D/logs/cpu_queue_r2a.log; O=$D/weights/onnx; E=$D/engines; C=$D/cache/calib_640_off.npy
for m in x l; do
  s=$O/yolov8${m}-worldv2_640x640.slim.onnx; q=$E/world${m}_640.int8.onnx; eng=$E/world${m}int8_640.engine
  [ -s $s ] || capped 8 nice -n 10 $P -c "
import onnxslim, onnx
onnx.save(onnxslim.slim('$O/yolov8${m}-worldv2_640x640.onnx'), '$s')" >> $D/logs/int8.log 2>&1
  [ -s $q ] || capped 10 nice -n 10 $P $D/code/build.py int8 $s --calib $C --out $q --n 256 >> $D/logs/int8.log 2>&1 || { log "INT8 QUANT FAIL world$m (slim)"; continue; }
  # ultralytics' TRT 11 INT8 recipe: AutoCast FP16 over the Q/DQ graph too (INT8 + FP16), at 640 (a small input)
  q16=$E/world${m}_640.int8.fp16.onnx
  [ -s $q16 ] || capped 8 nice -n 10 $P $D/code/build.py cast $q --family ul --out $q16 >> $D/logs/int8.log 2>&1 || { log "INT8 AUTOCAST FAIL world$m"; continue; }
  if [ ! -s $eng ]; then
    disk_ok 1; wait_mem 8
    flock -w 3600 -x /tmp/wd-gpu.lock timeout 900 systemd-run --user --scope -q -p MemoryMax=8G -p MemorySwapMax=0 -- \
      nice -n 5 $P $D/code/build.py engine $q16 $eng --header-from $O/yolov8${m}-worldv2_640x640.onnx >> $D/logs/int8.log 2>&1 || log "INT8 BUILD FAIL world$m"
    sleep 30
  fi
  if [ -s $eng ]; then
    log "ok int8 world$m 640 $(grep -h "world${m}int8" $D/results/engines.jsonl | tail -1 | cut -c1-160)"
    grep -q "p2_w${m}int8_640" $D/results/pass_B.jobs || echo "p2_w${m}int8_640_off_on|ul:$eng|640|off|on" >> $D/results/pass_B.jobs
  fi
done
log "INT8 SLIM DONE"
