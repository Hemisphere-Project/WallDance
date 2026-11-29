#!/bin/bash
# Pass A4: YOLO-World v2-x's coarse grid (+ its 640 cells) on the four long takes, every 4th frame, boxes from conf
# 0.005. After the make-up of pass A1 (one decoder at a time) and once its 1280 / 1760 engines exist.
source /data/WallDance/tmp_analysis/detector-research/code/lib.sh
LOG=$D/logs/cpu_queue_r2a.log
LONG4="jeudi0809_mur__slot_5_20261008_210402 jeudi0809_mur2__slot_6_20261008_215704 jeudi0809_mur2__slot_7_20261008_220951 jeudi0809_mur2__slot_8_20261008_221927"
until grep -q "MAKEUP A1 mur2 7 DONE" $D/logs/gpu_queue_r1.log && grep -q "R2 PREP WORLDX DONE" $LOG && grep -q "R2 PREP WORLDL DONE" $LOG; do sleep 60; done
fails() { echo NO_FAIL_MATCH; for f in $D/engines/*.FAIL; do [ -e "$f" ] && basename "$f" .FAIL; done; }
grep -v -F -f <(fails) $D/results/pass_A4.jobs > $D/results/pass_A4.run.jobs
WDR_LOW=0.005 $D/code/run_pass.sh A4 4 $D/results/pass_A4.run.jobs $LONG4
log "PASS A4 LAUNCHER DONE"
