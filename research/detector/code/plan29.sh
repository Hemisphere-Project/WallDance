#!/bin/bash
# Thomas 29/11 — YOLO-World deeper: (1) a fair « best of yolo11 » on the hangar (l / x x 960 / 1280 / 1536 x enhancement
# off / default / the scenario's own); (2) World's hangar grid; (3) eight crafted prompts for World x @ 1280 on the
# hangar and on the 13 façade takes every 4th. CPU prep one job at a time, builds one at a time, then the passes.
source /data/WallDance/tmp_analysis/detector-research/code/lib.sh
LOG=$D/logs/plan29.log; O=$D/weights/onnx; E=$D/engines
cpu() { capped 8 nice -n 10 "$@"; }
# --- yolo11 pose exports with the app's ultralytics (as the reference engines)
appexp() {  # model.pt H W
  local out=$O/app8473_${1%.pt}_$2x$3.onnx; [ -s $out ] && return 0
  cp -n /data/WallDance/models/$1 $D/weights/app8473/; disk_ok 1
  ( cd $D/weights/app8473 && CUDA_VISIBLE_DEVICES="" YOLO_AUTOINSTALL=0 YOLO_CONFIG_DIR=$D/cache/yolo-app cpu $P -c "
import os
from ultralytics import YOLO
p=YOLO('$1').export(format='onnx', imgsz=($2,$3), device='cpu', dynamic=False, simplify=False, half=False, batch=1)
os.replace(p,'$out')" >> $D/logs/plan29_export.log 2>&1 ) && log "ok export $1 $2x$3" || log "EXPORT FAIL $1 $2x$3"
}
appexp yolo11l-pose.pt 960 960; appexp yolo11l-pose.pt 1536 1536; appexp yolo11x-pose.pt 640 640; appexp yolo11x-pose.pt 1536 1536
[ -s $E/y11xpose_640.fp16.onnx ] || cpu $P $D/code/build.py cast $O/app8473_yolo11x-pose_640x640.onnx --family ul --out $E/y11xpose_640.fp16.onnx --map $E/maps/y11xpose.json >> $D/logs/plan29_cast.log 2>&1 || log "CAST FAIL y11xpose 640"
for j in "y11lpose yolo11l-pose 960x960" "y11lpose yolo11l-pose 1536x1536" "y11xpose yolo11x-pose 1536x1536"; do set -- $j
  [ -s $E/${1}_$3.fp16.onnx ] || cpu $P $D/code/build.py cast-static $O/app8473_$2_$3.onnx --map $E/maps/$1.json --out $E/${1}_$3.fp16.onnx >> $D/logs/plan29_cast.log 2>&1 || { log "CAST FAIL $1 $3"; touch $E/${1}_$3.FAIL; }
done
# --- World x / l at 960 (« person »), and World x @ 1280 with the eight crafted prompts
source $D/env.sh
for m in x l; do
  [ -s $O/yolov8$m-worldv2_960x960.onnx ] || ( disk_ok 1; cd $D/weights && cpu $D/venv/bin/python $D/code/export_onnx.py world:yolov8$m-worldv2.pt 960 960 >> $D/logs/plan29_export.log 2>&1 )
done
pexp() { local tag=$1; shift; [ -s $O/worldx-${tag}_1280x1280.onnx ] || ( disk_ok 1; cd $D/weights && cpu $D/venv/bin/python $D/code/export_world_prompt.py x 1280 1280 $tag "$@" >> $D/logs/plan29_export.log 2>&1 ) || log "EXPORT FAIL prompt $tag"; }
pexp dancer "dancer"; pexp acrobat "acrobat"; pexp climber "climber"; pexp human "human"
pexp rope "person hanging on a rope"; pexp wall "person climbing a wall"
pexp ens5 "person" "dancer" "acrobat" "climber" "human"
pexp ensaer "person" "dancer" "acrobat" "person hanging on a rope" "person climbing a wall"
source /data/WallDance/models/_build_night/gpuenv.sh
for m in x l; do [ -s $E/world${m}_960x960.fp16.onnx ] || cpu $P $D/code/build.py cast-static $O/yolov8$m-worldv2_960x960.onnx --map $E/maps/world$m.json --out $E/world${m}_960x960.fp16.onnx >> $D/logs/plan29_cast.log 2>&1 || touch $E/world${m}_960x960.FAIL; done
for p in dancer acrobat climber human rope wall ens5 ensaer; do
  [ -s $E/worldx${p}_1280x1280.fp16.onnx ] || cpu $P $D/code/build.py cast-static $O/worldx-${p}_1280x1280.onnx --map $E/maps/worldx.json --out $E/worldx${p}_1280x1280.fp16.onnx >> $D/logs/plan29_cast.log 2>&1 || touch $E/worldx${p}_1280x1280.FAIL
done
log "plan29 CPU prep done: $(grep -ho '"matched": [0-9]*' $D/logs/plan29_cast.log | sort | uniq -c | tr '\n' ' ')"
# --- engines, one build at a time (the yolo11 ones first: pass H1 starts as soon as they exist)
build_engine y11lpose 960x960 ul $O/app8473_yolo11l-pose_960x960.onnx
build_engine y11lpose 1536x1536 ul $O/app8473_yolo11l-pose_1536x1536.onnx
build_engine y11xpose 1536x1536 ul $O/app8473_yolo11x-pose_1536x1536.onnx
log "plan29 yolo11 engines done"
( $D/code/run_hangar.sh $D/results/h1.jobs H1 ) &
H1=$!
build_engine worldx 960x960 ul $O/yolov8x-worldv2_960x960.onnx
build_engine worldl 960x960 ul $O/yolov8l-worldv2_960x960.onnx
for p in dancer acrobat climber human rope wall ens5 ensaer; do build_engine worldx$p 1280x1280 ul $O/worldx-${p}_1280x1280.onnx; done
log "plan29 World engines done"
wait $H1
keep() { while IFS='|' read -r t s r; do e=${s#ul:}; [ -s "$e" ] && echo "$t|$s|$r"; done < $1; }
keep $D/results/h2a.jobs > $D/results/h2a.run.jobs; $D/code/run_hangar.sh $D/results/h2a.run.jobs H2a
keep $D/results/h2b.jobs > $D/results/h2b.run.jobs; $D/code/run_hangar.sh $D/results/h2b.run.jobs H2b
keep $D/results/f29.jobs > $D/results/f29.run.jobs
ALL13="jeudi0809_mur__slot_1_20261008_183954 jeudi0809_mur__slot_2_20261008_200907 jeudi0809_mur__slot_3_20261008_201808 jeudi0809_mur__slot_4_20261008_205648 jeudi0809_mur__slot_5_20261008_210402 jeudi0809_mur2__slot_1_20261008_213126 jeudi0809_mur2__slot_2_20261008_213650 jeudi0809_mur2__slot_3_20261008_214816 jeudi0809_mur2__slot_4_20261008_215322 jeudi0809_mur2__slot_5_20261008_215608 jeudi0809_mur2__slot_6_20261008_215704 jeudi0809_mur2__slot_7_20261008_220951 jeudi0809_mur2__slot_8_20261008_221927"
WDR_LOW=0.005 $D/code/run_pass.sh F29 4 $D/results/f29.run.jobs $ALL13
log "PLAN29 DONE"
