#!/bin/bash
# Pass A1 then A2 on the four long takes, every 4th frame. A1 starts when its engines exist and the CPU prep is over
# (the decoder must be the only CPU-heavy job); A2 when RT-DETR's engines exist (a .FAIL engine drops its job).
source /data/WallDance/tmp_analysis/detector-research/code/lib.sh
LOG=$D/logs/cpu_queue_r2a.log; E=$D/engines
LONG4="jeudi0809_mur__slot_5_20261008_210402 jeudi0809_mur2__slot_6_20261008_215704 jeudi0809_mur2__slot_7_20261008_220951 jeudi0809_mur2__slot_8_20261008_221927"
fails() { echo NO_FAIL_MATCH; for f in $E/*.FAIL; do [ -e "$f" ] && basename "$f" .FAIL; done; }
ready() { for f in "$@"; do [ -s $E/$f.engine ] || [ -e $E/$f.FAIL ] || return 1; done; }
until ready y11lpose_1280x1280 y11lpose_640 y11mpose_1920x1056 && grep -q "rtdetrl R2 casts" $LOG; do sleep 30; done
grep -v -F -f <(fails) $D/results/pass_A1.jobs > $D/results/pass_A1.run.jobs
$D/code/run_pass.sh A1 4 $D/results/pass_A1.run.jobs $LONG4
until ready rtdetrl_1280x1280 rtdetrl_1760x960 rtdetrx_1920x1056; do sleep 30; done
grep -v -F -f <(fails) $D/results/pass_A2.jobs > $D/results/pass_A2.run.jobs
$D/code/run_pass.sh A2 4 $D/results/pass_A2.run.jobs $LONG4
log "PASS A LAUNCHER DONE"
