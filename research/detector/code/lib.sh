# shared helpers (memory rules of 27/11): every heavy job in a capped scope, started only with cap + 4 GB available
D=/data/WallDance/tmp_analysis/detector-research
source /data/WallDance/models/_build_night/gpuenv.sh
P=/data/WallDance/application/.venv/bin/python
log() { echo "$(date '+%m-%d %T') $*" | tee -a ${LOG:-/dev/null}; }
wait_mem() {  # $1 = cap in GB
  local need=$(( $1 + 4 ))
  until [ $(free -g | awk '/^Mem:/{print $7}') -ge $need ]; do sleep 20; done
}
capped() {    # capped <GB> cmd... : MemoryMax=<GB>G, no swap
  local g=$1; shift; wait_mem $g
  systemd-run --user --scope -q -p MemoryMax=${g}G -p MemorySwapMax=0 -- "$@"
}
shm_gb() { du -sm /dev/shm/wdr 2>/dev/null | awk '{print int($1/1024)}'; }
gpu_free_gb() { nvidia-smi --query-gpu=memory.free --format=csv,noheader,nounits | awk '{print int($1/1024)}'; }
build_engine() {  # tag shape fam src_onnx : engines/<tag>_<shape>.fp16.onnx -> .engine (one lock chunk <= 15 min)
  local tag=$1 shp=$2 fam=$3 src=$4 E=$D/engines
  local eng=$E/${tag}_${shp}.engine f16=$E/${tag}_${shp}.fp16.onnx
  [ -s $eng ] && return 0
  until [ -s $f16 ] || [ -e $E/${tag}_${shp}.FAIL ]; do sleep 20; done
  [ -e $E/${tag}_${shp}.FAIL ] && return 1
  local hdr=""; [ "$fam" = "ul" ] && hdr="--header-from $src"
  disk_ok 2; wait_mem 8; until [ $(gpu_free_gb) -ge 12 ]; do sleep 20; done
  log "build $tag $shp"
  flock -w 3600 -x /tmp/wd-gpu.lock timeout 900 systemd-run --user --scope -q -p MemoryMax=8G -p MemorySwapMax=0 -- \
     nice -n 5 $P $D/code/build.py engine $f16 $eng $hdr >> $D/logs/build_${tag}.log 2>&1
  local rc=$?; sleep 30
  if [ $rc -ne 0 ] || [ ! -s $eng ]; then log "BUILD FAIL $tag $shp rc=$rc"; rm -f $eng; touch $E/${tag}_${shp}.FAIL; return 1; fi
  log "ok build $tag $shp $(tail -1 $D/logs/build_${tag}.log | cut -c1-120)"
}
disk_ok() {   # $1 = expected output GB: wait (and say so) until /data keeps 30 GB free after it (rule of 28/11)
  local need=$1 warned=0
  until [ $(( $(df -BG --output=avail /data | tail -1 | tr -dc 0-9) - need )) -ge 30 ]; do
    [ $warned = 0 ] && log "DISK WAIT: /data would fall under 30 GB free (need ${need} GB)"; warned=1; sleep 60
  done
}
