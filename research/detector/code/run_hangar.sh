#!/bin/bash
# R3, the hangar: each lead at its façade one setting, then the cells next to it (1280 square, enhancement off / the
# app default) and the scenario's own pinned setting, on the hangar scenarios' windows (every frame, after warmup).
# Decode streams through /dev/shm (the one CPU-heavy job); detector-level score: score_hangar.py.
# usage: run_hangar.sh <jobs file> <pass name>; jobs file: tag|spec|shape|enh|roi, SZ = the scenario's own imgsz>
source /data/WallDance/tmp_analysis/detector-research/code/lib.sh
PASS=$2; LOG=$D/logs/hangar_$PASS.log; SCD=$D/code/app-64d4dc7/application/tests/scenarios
for name in hangar-floor hangar-aerial texture-duo texture-wallhang texture-aerial white-duo white-walkers blur-runner bdx1005-s5-ghost bdx1005-s8-shadows; do
  grep -q "^done $name$" $D/logs/hangar_$PASS.done 2>/dev/null && continue
  read proj file start frames own_sz < <(python3 -c "
import json; d=json.load(open('$SCD/$name.json')); print(d['project'], d['recording_fingerprint']['file'], d['start'], d['frames'], d['config'].get('yolo_imgsz', 1280))")
  stem=${proj}__${file%.*}
  JOBS=()
  while read -r j; do [ -n "$j" ] && JOBS+=(--job "${j//SZ/$own_sz}"); done < $1
  until [ $(shm_gb) -le 3 ]; do sleep 20; done
  ST=/dev/shm/wdr/h${PASS}_$name; rm -rf $ST
  log "hangar $PASS $name: $stem frames $start+$frames, $(( ${#JOBS[@]} / 2 )) jobs"
  capped 6 nice -n 10 $P $D/code/decode.py $proj $file --every 1 --start $start --stop $(( start + frames )) --scenario $SCD/$name.json --out $ST --seg 200 --ahead 2 > $D/logs/hangar_${PASS}_decode_$name.log 2>&1 &
  DP=$!
  WDR_LOW=${WDR_LOW:-0.005} capped 10 nice -n 5 $P $D/code/wdr.py --stem $stem --name $name --scenario $SCD/$name.json --stack $ST --delete --out $D/results/runs "${JOBS[@]}" \
     > $D/logs/hangar_${PASS}_run_$name.log 2>&1 && echo "done $name" >> $D/logs/hangar_$PASS.done || log "RUN FAIL hangar $PASS $name"
  wait $DP; rm -rf $ST
done
log "HANGAR $PASS DONE"
