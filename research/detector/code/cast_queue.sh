#!/bin/bash
# Sequential AutoCast (CPU) of R1's ONNX, priority order; each line: tag family onnx shape. Skips what exists; waits
# up to 1 h for an ONNX still being exported (its export_onnx.jsonl line or the file).
D=/data/WallDance/tmp_analysis/detector-research
source /data/WallDance/models/_build_night/gpuenv.sh
P=/data/WallDance/application/.venv/bin/python
while read -r tag fam onnx shp; do
  [ -z "$tag" ] && continue
  out=$D/engines/${tag}_${shp}.fp16.onnx; [ -s $out ] && continue
  cf=$fam; [ "$fam" = "rfdetr_kp" ] && cf=rfdetr
  for i in $(seq 360); do f=$(ls $onnx 2>/dev/null | head -1); [ -s "$f" ] && [ $(( $(date +%s) - $(stat -c %Y "$f") )) -gt 60 ] && break; sleep 10; done
  onnx=$(ls $onnx | head -1)
  echo "$(date +%T) cast $tag $shp $onnx"
  nice -n 10 $P $D/code/build.py cast $onnx --family $cf --out $out > $D/logs/cast_${tag}_${shp}.log 2>&1 && echo "$(date +%T) ok $tag $shp" || echo "$(date +%T) CAST FAIL $tag $shp"
done < $1
echo "$(date +%T) QUEUE DONE"
