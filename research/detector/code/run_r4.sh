#!/bin/bash
# R4 on the four long façade takes, every frame: one streamed decode per take, four full app pipelines on it.
source /data/WallDance/tmp_analysis/detector-research/code/lib.sh
LOG=$D/logs/r4.log
JOBS=(); while read -r j; do [ -n "$j" ] && JOBS+=(--job "$j"); done < $D/results/r4.jobs
for S in jeudi0809_mur__slot_5_20261008_210402 jeudi0809_mur2__slot_6_20261008_215704 jeudi0809_mur2__slot_7_20261008_220951 jeudi0809_mur2__slot_8_20261008_221927; do
  grep -q "^done $S$" $D/logs/r4.done 2>/dev/null && continue
  ST=/dev/shm/wdr/r4_$S; rm -rf $ST
  log "r4 $S: decode every frame + $(( ${#JOBS[@]} / 2 )) pipelines"
  capped 6 nice -n 10 $P $D/code/decode.py ${S%%__*} ${S#*__}.avi --every 1 --out $ST --seg 250 --ahead 2 > $D/logs/r4_decode_$S.log 2>&1 &
  DP=$!
  capped 12 nice -n 5 $P $D/code/r4_replay.py --stem $S --stack $ST --delete --out $D/results/r4 "${JOBS[@]}" > $D/logs/r4_run_$S.log 2>&1 \
    && echo "done $S" >> $D/logs/r4.done || log "RUN FAIL r4 $S"
  wait $DP; rm -rf $ST
  log "r4 $S: $(grep -h 'frames x' $D/logs/r4_run_$S.log | tail -1 | cut -c10-)"
done
log "R4 DONE"
