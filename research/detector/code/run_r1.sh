#!/bin/bash
# R1 screening: each candidate at two cells (out of the box = vendor input, take's enhancement, ROI; and 1920x1056,
# take's enhancement, ROI) on mur 5 and mur2 7, every 8th frame, read from its own TensorRT FP16 engine.
# Per candidate: AutoCast (CPU, no lock) -> engine build (GPU lock, <= 15 min) -> harness (GPU lock in <= 290 s chunks).
# usage: run_r1.sh <tag> <family> <onnx_1920> <onnx_ootb> <ootb_shape>     (family: ul | rfdetr | hfdetr | rfdetr_kp)
D=/data/WallDance/tmp_analysis/detector-research
source /data/WallDance/models/_build_night/gpuenv.sh
P=/data/WallDance/application/.venv/bin/python
TAG=$1; FAM=$2; O1920=$3; OOTB=$4; OSH=$5
CF=$FAM; [ "$FAM" = "rfdetr_kp" ] && CF=rfdetr
L=$D/logs/r1_$TAG.log
log() { echo "$(date +%T) $*" | tee -a $L; }
mk() {  # onnx shape -> engine path (built if missing)
  local onnx=$1 shp=$2 eng=$D/engines/${TAG}_$2.engine
  if [ ! -s $eng ]; then
    local f16=$D/engines/${TAG}_$2.fp16.onnx
    if [ ! -s $f16 ]; then
      log "cast $onnx"
      nice -n 10 $P $D/code/build.py cast $onnx --family $CF --out $f16 >> $L 2>&1 || { log "CAST FAIL $shp"; return 1; }
    fi
    local hdr=""; [ "$FAM" = "ul" ] && hdr="--header-from $onnx"
    log "build $eng (waiting for the GPU lock)"
    flock -w 3600 -x /tmp/wd-gpu.lock timeout 900 nice -n 5 $P $D/code/build.py engine $f16 $eng $hdr >> $L 2>&1 \
      || { log "BUILD FAIL $shp"; rm -f $eng; return 1; }
    sleep 30
  fi
  echo $eng
}
SPEC() { if [ "$FAM" = "ul" ]; then echo "ul:$1"; else echo "trt:$1:$FAM"; fi; }
JOBS=()
E1=$(mk $O1920 1920x1056 | tail -1); [ -s "$E1" ] && JOBS+=(--job "r1_${TAG}_1920|$(SPEC $E1)|1920x1056|cfg|on")
E2=$(mk $OOTB $OSH | tail -1);       [ -s "$E2" ] && JOBS+=(--job "r1_${TAG}_ootb|$(SPEC $E2)|$OSH|cfg|on")
[ ${#JOBS[@]} -eq 0 ] && { log "NO ENGINE"; exit 1; }
for S in jeudi0809_mur__slot_5_20261008_210402 jeudi0809_mur2__slot_7_20261008_220951; do
  log "run $S ${#JOBS[@]} jobs"
  nice -n 5 $P $D/code/wdr.py --stem $S --stack /dev/shm/wdr/$S.k8 --out $D/results/runs "${JOBS[@]}" >> $L 2>&1 || log "RUN FAIL $S"
done
for t in 1920 ootb; do
  [ -d $D/results/runs/r1_${TAG}_$t ] && nice $P $D/code/score.py $D/results/runs/r1_${TAG}_$t r1_${TAG}_$t --set r1 \
     --show 0.10,0.15,0.25,0.35,0.50 --json $D/results/runs/r1_${TAG}_$t/score.json | tee -a $L
done
log "R1 DONE $TAG"
