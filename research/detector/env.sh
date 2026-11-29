D=/data/WallDance/tmp_analysis/detector-research
export UV_CACHE_DIR=$D/cache/uv PIP_CACHE_DIR=$D/cache/pip HF_HOME=$D/cache/hf TORCH_HOME=$D/cache/torch XDG_CACHE_HOME=$D/cache/xdg YOLO_CONFIG_DIR=$D/cache/yolo TMPDIR=$D/cache/tmp
# (the CPU-only prep of 26/11 blanked CUDA_VISIBLE_DEVICES here; removed so the GPU session sees the 3090)
export PATH=$HOME/.local/bin:$PATH
# rfdetr hardcodes ~/.roboflow/models; run rfdetr scripts with HOME=$D/cache/home (weights are there). Other tools keep the real HOME.
export RFDETR_HOME=$D/cache/home
