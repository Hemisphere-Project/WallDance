#!/bin/bash
# R1 GPU queue: per model (r1_models.txt order) the two engines (one build at a time, one lock chunk <= 15 min,
# workspace 4 GB), then both cells on mur 5 and mur2 7 every 8th frame (harness: lock chunks <= 290 s, 30 s gaps),
# then the scores. Waits for the CPU queue's FP16 ONNX; a .FAIL marker skips that cell.
source /data/WallDance/tmp_analysis/detector-research/code/lib.sh
LOG=$D/logs/gpu_queue_r1.log; E=$D/engines
gpu_free_gb() { nvidia-smi --query-gpu=memory.free --format=csv,noheader,nounits | awk '{print int($1/1024)}'; }
build() {  # tag shape fam big_onnx -> engine
  local tag=$1 shp=$2 fam=$3 src=$4 eng=$E/${1}_${2}.engine f16=$E/${1}_${2}.fp16.onnx
  [ -s $eng ] && return 0
  until [ -s $f16 ] || [ -e $E/${tag}_${shp}.FAIL ]; do sleep 20; done
  [ -e $E/${tag}_${shp}.FAIL ] && return 1
  local hdr=""; [ "$fam" = "ul" ] && hdr="--header-from $src"
  wait_mem 8; until [ $(gpu_free_gb) -ge 12 ]; do sleep 20; done
  log "build $tag $shp"
  flock -w 3600 -x /tmp/wd-gpu.lock timeout 900 systemd-run --user --scope -q -p MemoryMax=8G -p MemorySwapMax=0 -- \
     nice -n 5 $P $D/code/build.py engine $f16 $eng $hdr >> $D/logs/build_${tag}.log 2>&1
  local rc=$?; sleep 30
  if [ $rc -ne 0 ] || [ ! -s $eng ]; then log "BUILD FAIL $tag $shp rc=$rc"; rm -f $eng; touch $E/${tag}_${shp}.FAIL; return 1; fi
  log "ok build $tag $shp $(tail -1 $D/logs/build_${tag}.log | cut -c1-200)"
}
O=$D/weights/onnx
grep -v '^#' $D/results/r1_models.txt | while read -r tag fam big small sshape; do
  [ -z "$tag" ] && continue
  spec() { if [ "$fam" = "ul" ]; then echo "ul:$1"; else echo "trt:$1:$fam"; fi; }
  JOBS=()
  build $tag 1920x1056 $fam $(ls $O/$big | head -1) && JOBS+=(--job "r1_${tag}_1920|$(spec $E/${tag}_1920x1056.engine)|1920x1056|cfg|on")
  build $tag $sshape $fam $(ls $O/$small | head -1) && JOBS+=(--job "r1_${tag}_ootb|$(spec $E/${tag}_${sshape}.engine)|$sshape|cfg|on")
  [ ${#JOBS[@]} -eq 0 ] && { log "NO ENGINE $tag"; continue; }
  for S in jeudi0809_mur__slot_5_20261008_210402 jeudi0809_mur2__slot_7_20261008_220951; do
    log "run $tag $S (${#JOBS[@]} jobs)"
    capped 8 nice -n 5 $P $D/code/wdr.py --stem $S --stack /dev/shm/wdr/$S.k8 --out $D/results/runs "${JOBS[@]}" \
      >> $D/logs/run_${tag}.log 2>&1 || log "RUN FAIL $tag $S"
  done
  for t in 1920 ootb; do
    [ -d $D/results/runs/r1_${tag}_$t ] && nice $P $D/code/score.py $D/results/runs/r1_${tag}_$t r1_${tag}_$t --set r1 \
       --show 0.15,0.25,0.50 --json $D/results/runs/r1_${tag}_$t/score.json 2>&1 | grep _pooled | sed "s/^/$tag $t /" | tee -a $LOG
  done
  log "R1 DONE $tag"
done
log "GPU QUEUE R1 DONE"
