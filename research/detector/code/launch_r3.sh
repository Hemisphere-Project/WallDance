#!/bin/bash
# R3 after pass A3 (one decoder at a time): the hangar scenarios with the façade settings and their neighbours.
source /data/WallDance/tmp_analysis/detector-research/code/lib.sh
until grep -q "PASS A3 LAUNCHER DONE" $D/logs/cpu_queue_r2a.log; do sleep 60; done
$D/code/run_r3.sh $D/results/r3.jobs
