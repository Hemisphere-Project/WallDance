#!/bin/bash
source /data/WallDance/tmp_analysis/detector-research/code/lib.sh
LOG=$D/logs/cpu_queue_r2a.log; O=$D/weights/onnx
build_engine y11lpose 1280x1280 ul $O/app8473_yolo11l-pose_1280x1280.onnx
build_engine y11lpose 640 ul $O/app8473_yolo11l-pose_640x640.onnx
build_engine y11mpose 1920x1056 ul $O/app8473_yolo11m-pose_1920x1056.onnx
log "GPU BUILD R2A DONE"
