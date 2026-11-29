#!/bin/bash
# R3, the hangar: each lead at its façade one setting, then the cells next to it (1280 square, enhancement off / the
# app default) and the scenario's own pinned setting, on the hangar scenarios' windows (every frame, after warmup).
# Decode streams through /dev/shm (the one CPU-heavy job); detector-level score: score_hangar.py.
# usage: run_r3.sh <jobs file: tag|spec|shape|enh|roi, SZ = the scenario's own imgsz>
source /data/WallDance/tmp_analysis/detector-research/code/lib.sh
LOG=$D/logs/r3.log; SCD=$D/code/app-64d4dc7/application/tests/scenarios
for name in hangar-floor hangar-aerial texture-duo texture-wallhang texture-aerial white-duo white-walkers blur-runner bdx1005-s5-ghost bdx1005-s8-shadows; do
  grep -q "^done $name$" $D/logs/r3.done 2>/dev/null && continue
  read proj file start frames own_sz < <(python3 -c "
import json; d=json.load(open('$SCD/$name.json')); print(d['project'], d['recording_fingerprint']['file'], d['start'], d['frames'], d['config'].get('yolo_imgsz', 1280))")
  stem=${proj}__${file%.*}
  JOBS=()
  while read -r j; do [ -n "$j" ] && JOBS+=(--job "${j//SZ/$own_sz}"); done < $1
  until [ $(shm_gb) -le 3 ]; do sleep 20; done
  ST=/dev/shm/wdr/r3_$name; rm -rf $ST
  log "r3 $name: $stem frames $start+$frames, $(( ${#JOBS[@]} / 2 )) jobs"
  capped 6 nice -n 10 $P $D/code/decode.py $proj $file --every 1 --start $start --stop $(( start + frames )) --scenario $SCD/$name.json --out $ST --seg 200 --ahead 2 > $D/logs/r3_decode_$name.log 2>&1 &
  DP=$!
  capped 10 nice -n 5 $P $D/code/wdr.py --stem $stem --name $name --scenario $SCD/$name.json --stack $ST --delete --out $D/results/runs "${JOBS[@]}" \
     > $D/logs/r3_run_$name.log 2>&1 && echo "done $name" >> $D/logs/r3.done || log "RUN FAIL r3 $name"
  wait $DP; rm -rf $ST
done
log "R3 DONE"
