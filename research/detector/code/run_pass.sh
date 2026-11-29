#!/bin/bash
# One streamed pass: per take, decode.py (THE one CPU-heavy job) streams every Nth frame to /dev/shm in 250-frame
# segments (at most 2 pending: <= ~1.7 GB with the one being read), and one wdr.py consumer runs every job of the
# pass on each segment (engines shared between cells), deleting segments as it goes.
# usage: run_pass.sh <pass> <every> <jobs file: tag|spec|shape|enh|roi per line> <stem>...
source /data/WallDance/tmp_analysis/detector-research/code/lib.sh
PASS=$1; EV=$2; JF=$3; shift 3
LOG=$D/logs/pass_$PASS.log
JOBS=(); while read -r j; do [ -n "$j" ] && [ "${j:0:1}" != "#" ] && JOBS+=(--job "$j"); done < $JF
for S in "$@"; do
  if grep -q "^done $S$" $D/logs/pass_$PASS.done 2>/dev/null; then continue; fi
  until [ $(( $(shm_gb) )) -le 3 ]; do sleep 20; done        # the 6 GB cap: room for this pass's segments
  ST=/dev/shm/wdr/$S.$PASS; rm -rf $ST
  proj=${S%%__*}; take=${S#*__}
  log "pass $PASS $S: decode every $EV + $(( ${#JOBS[@]} / 2 )) jobs"
  capped 6 nice -n 10 $P $D/code/decode.py $proj $take.avi --every $EV --out $ST --seg 250 --ahead 2 > $D/logs/pass_${PASS}_decode_$S.log 2>&1 &
  DP=$!
  capped 10 nice -n 5 $P $D/code/wdr.py --stem $S --stack $ST --delete --every $EV --out $D/results/runs "${JOBS[@]}" \
     > $D/logs/pass_${PASS}_run_$S.log 2>&1 && echo "done $S" >> $D/logs/pass_$PASS.done || log "RUN FAIL $PASS $S"
  wait $DP; rm -rf $ST
  log "pass $PASS $S: $(grep -h 'frames x' $D/logs/pass_${PASS}_run_$S.log | tail -1 | cut -c10-)"
done
log "PASS $PASS DONE"
