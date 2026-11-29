#!/bin/bash
# Pass A3: YOLO26-l's coarse grid on the four long takes, every 4th frame, boxes kept from conf 0.005 (its confidences
# run low). Starts after the make-up of pass A1 (one decoder at a time). YOLOE-11l / YOLO26-x join if R1 keeps them.
source /data/WallDance/tmp_analysis/detector-research/code/lib.sh
LOG=$D/logs/cpu_queue_r2a.log
LONG4="jeudi0809_mur__slot_5_20261008_210402 jeudi0809_mur2__slot_6_20261008_215704 jeudi0809_mur2__slot_7_20261008_220951 jeudi0809_mur2__slot_8_20261008_221927"
until grep -q "INT8 WORLD640 DONE" $LOG; do sleep 60; done   # after pass A4 and the INT8 prep (one CPU job at a time)
fails() { echo NO_FAIL_MATCH; for f in $D/engines/*.FAIL; do [ -e "$f" ] && basename "$f" .FAIL; done; }
cat $D/results/pass_A3.jobs $D/results/pass_A3.extra.jobs 2>/dev/null | while IFS="|" read -r t s r; do e=${s#ul:}; [ -s "$e" ] && echo "$t|$s|$r"; done > $D/results/pass_A3.run.jobs
WDR_LOW=0.005 $D/code/run_pass.sh A3 4 $D/results/pass_A3.run.jobs $LONG4
log "PASS A3 LAUNCHER DONE"
