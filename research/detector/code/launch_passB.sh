#!/bin/bash
# Pass B: the nine other 08/10 takes (18:39 → 21:56: the dusk drift), every 4th frame, for the robustness figures of
# the leads still level with YOLO (YOLO-World v2 x and l, their grids and 640 cells) and of yolo11l-pose's grid.
# After pass A3 (one decoder at a time). Boxes from conf 0.005.
source /data/WallDance/tmp_analysis/detector-research/code/lib.sh
LOG=$D/logs/cpu_queue_r2a.log
OTHER9="jeudi0809_mur__slot_1_20261008_183954 jeudi0809_mur__slot_2_20261008_200907 jeudi0809_mur__slot_3_20261008_201808 jeudi0809_mur__slot_4_20261008_205648 jeudi0809_mur2__slot_1_20261008_213126 jeudi0809_mur2__slot_2_20261008_213650 jeudi0809_mur2__slot_3_20261008_214816 jeudi0809_mur2__slot_4_20261008_215322 jeudi0809_mur2__slot_5_20261008_215608"
until grep -q "R3 DONE" $D/logs/r3.log 2>/dev/null; do sleep 60; done   # after R3 (one decoder at a time)
WDR_LOW=0.005 $D/code/run_pass.sh B 4 $D/results/pass_B.jobs $OTHER9
log "PASS B LAUNCHER DONE"
