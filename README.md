# WallDance

Live tracking of dancers on a wall, under 850 nm infrared, for shows: an IDS mono camera feeds YOLO11-pose
(TensorRT) and a motion stage, a tracker keeps one identity per dancer, and each dancer's point goes over OSC
(`/walldance/*`) to the show's TouchDesigner. A Python + DearPyGui operator app, run on a Windows laptop with an
RTX 5080.

## Where to read

| You are… | Read |
|---|---|
| The technician running a show | The sheet [docs/FICHE_TECHNICIEN_FR.md](docs/FICHE_TECHNICIEN_FR.md) and the guide [docs/GUIDE_OPERATEUR_FR.md](docs/GUIDE_OPERATEUR_FR.md), in French — also at <https://walldance.hmsphr.com/> |
| Writing the TouchDesigner patch | [docs/OSC_CONTRACT.md](docs/OSC_CONTRACT.md) — the `/walldance/*` addresses, ids, hold and coasting |
| Working on the code | [docs/README.md](docs/README.md), the docs index; [docs/archives/audit-2026-11/maps/](docs/archives/audit-2026-11/maps/) — one page per subsystem, written from the code (`application/src/`: `core/`, `runtime/`, `ui/`, `camera/`, `services/`) |
| Looking for what comes next | [docs/PLAN_CORDEE_2026-11.md](docs/PLAN_CORDEE_2026-11.md) — the plan; its §4 is the status board |
| Working on the show laptop remotely | [docs/REMOTE_OPS.md](docs/REMOTE_OPS.md) — `wdremote`, the DEV slot, delivery, release and rollback (§9) |
| Asking why something is the way it is | [docs/DECISIONS.md](docs/DECISIONS.md) — every numbered decision and where it was taken |

Until 2026-12 this README also described the June 2026 app (its six-phase rail, its GUI, its file map); those
sections were wrong and are gone — git history keeps them.

## Quick Start

### Linux

```bash
chmod +x install.sh run.sh
./install.sh         # installs dependencies via uv and verifies torch + cv2
./run.sh             # launches GUI + camera processing
```

### Windows 11

```bat
install.bat          REM installs dependencies via uv and verifies torch + cv2
run.bat              REM launches GUI + camera processing
```

If `run.sh` or `run.bat` reports that `cv2` or `torch` is missing, the install did not complete successfully. Re-run the installer and fix the reported dependency error before launching the app.

### Windows GPU compatibility note (PyTorch/CUDA)

On some recent NVIDIA GPUs (for example RTX 50-series), the pinned PyTorch/CUDA build may not support your GPU architecture yet. If that happens, WallDance will show **CPU fallback** in the top bar and FPS will be much lower.

`install.bat` checks this and now attempts an automatic fix when detected.

Important: this is usually a **PyTorch wheel compatibility** issue, not a missing standalone CUDA Toolkit issue.

- Installing NVIDIA CUDA Toolkit by itself (for example CUDA 13.1.1 from NVIDIA downloads) is **not usually enough** to fix `sm_120` mismatch.
- The proper fix is to install a PyTorch build that explicitly supports your GPU architecture.

Simple fix steps:

1. Update NVIDIA driver (latest Studio/Game Ready).
2. Run `install.bat` again. It installs `torch` and `torchvision` from the selected PyTorch wheel index and will auto-try fallback CUDA indexes in this order if needed: `cu130`, `cu129`, `cu128`, `cu126`, `cu124`.
3. If auto-fix still fails, reinstall PyTorch using the selector command from https://pytorch.org/get-started/locally/ (latest stable/nightly CUDA option).
4. Re-run:

```bat
install.bat
run.bat
```

Optional example (check the PyTorch site first for the latest recommended command):

```bat
cd application
uv pip install --upgrade torch torchvision --index-url https://download.pytorch.org/whl/cu130
```

If stable wheels still do not include your architecture, use a newer/nightly PyTorch CUDA wheel from the PyTorch selector page and then re-run `install.bat`.

To skip the automatic install attempts (for offline/manual control), run:

```bat
set WALLDANCE_SKIP_TORCH_AUTOFIX=1
install.bat
```

Requirements: Python 3.10+, `uv` installed (`pip install uv` if missing), a webcam or capture card, and a **CUDA GPU** (required — the CPU processing path was removed in the GPU-only migration). Model weights live in `models/` (some are included in the repo; others may be downloaded by Ultralytics depending on configuration).

## Extra Scripts

### Build TensorRT engines

- Linux: `./extra/build_engines.sh`
- Windows: `extra\build_engines.bat`

Builds the app's **default engine first** (what a new project runs, D33 in [docs/DECISIONS.md](docs/DECISIONS.md)), then the m/l/x grid. `--default-only` builds just the default (a few minutes); the script's header lists the other modes (the rectangular engines of Plan Cordée rev 2, the dynamic engines).

### GPU power limiter (NVIDIA)

- Linux (root): `sudo ./extra/gpu_limiter.sh 280`
- Windows (Administrator terminal): `extra\gpu_limiter.bat 280`

Applies a temporary GPU power limit in watts (resets after reboot).

## License

WallDance is free software licensed under the **GNU General Public License v3.0 (GPLv3)**. See [LICENSE](LICENSE).

## YOLO models, downloads, and third-party terms

WallDance uses **Ultralytics YOLO** for pose estimation and relies on pretrained YOLO model files (e.g. `*.pt`, `*.onnx`) and optionally TensorRT engines (`*.engine`).

- Some model files may be present in this repository (for convenience), and the Ultralytics stack may also **download model weights automatically** if a requested model file is missing.
- **Model weights/engines and the Ultralytics package are third-party components** and are **not** covered by WallDance's GPLv3 license.
- Your use of YOLO software and/or model weights may be subject to separate **licenses, terms, and conditions** (including restrictions that may vary by model and by commercial vs non-commercial use).

Please review and comply with the applicable terms for:

- Ultralytics YOLO (code/package): https://github.com/ultralytics/ultralytics
- Ultralytics documentation / licensing pages: https://docs.ultralytics.com/

This note is informational and not legal advice.

## Hardware

IDS U3-34E0XCP-M-GL camera (4 MP Starvis 2, mono), a 6 mm lens (M118FM06 — the one mounted; the rig sheet's
note in `application/src/core/config.py`), a MidOpt BP850 filter, 850 nm IR illuminators, and the show laptop
(Windows, RTX 5080). Working distances and dancer sizes per lens: [docs/OPTICS.md](docs/OPTICS.md). The June
hardware guide, archived: [docs/archives/HARDWARE_GUIDE.md](docs/archives/HARDWARE_GUIDE.md).
