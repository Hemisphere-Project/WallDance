"""
High-level application orchestration for WallDance.
This module keeps the runtime glue small by delegating to:
- CameraManager (camera lifecycle)
- FrameProcessor (enhance → YOLO → tracking → OSC)
- ConfigStore (save/load presets)
- DpgUiAdapter (the DearPyGui client behind the command/event seam)
- ModelManager (model loading, TensorRT export)

DECOMPOSITION_PLAN Phase 3: app.py is the composition root. It never touches
dpg directly -- GUI pushes go out as events on the EventBus, GUI input comes
back as commands drained once per main-loop tick (runtime/api.py); the only
dpg-speaking module is ui/adapter.py.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
import threading
import time
from dataclasses import dataclass
from datetime import datetime
from typing import Dict, List, Optional

import cv2
import numpy as np

# Force unbuffered output so we see logs before crashes
sys.stdout.reconfigure(line_buffering=True)
sys.stderr.reconfigure(line_buffering=True)

from camera.camera_manager import CameraManager
from core.config import (
    IDENTITY_SLOTS_EXACT_N,
    BRIGHTNESS_THRESHOLD,
    CAMERA_FPS,
    CAMERA_HEIGHT,
    CAMERA_INDEX,
    CAMERA_WIDTH,
    CLAHE_CLIP_LIMIT,
    DENOISE_STRENGTH,
    ENHANCE_ENABLED,
    GAMMA_CORRECTION,
    MODELS_DIR,
    OSC_ENABLED,
    OSC_IP,
    OSC_PORT,
    PERSON_HEIGHT_MAX_RATIO,
    PERSON_HEIGHT_MIN_RATIO,
    PERSON_HEIGHT_PX,
    AUTOCAL_EXCL_GRID,
    MOTION_BRIDGE_SENSITIVITY,
    PREVIEW_ENABLED,
    PREVIEW_RENDER_SCALE,
    PREVIEW_MAX_FPS,
    PREVIEW_CAPPED_FPS,
    SHOW_BBOX,
    SHOW_ID,
    SHOW_KEYPOINTS,
    SHOW_SKELETON,
    FOREGROUND_CLIP_AWARE, FOREGROUND_ENABLED, MARKER_SOURCE, ROPE_SOURCE, TRACKER_REACH_MIN_PX,
    TRACKER_SWAP_CORRECTORS, MOTION_CROSSVAL_CONFIDENT_MIN_KPTS, MOTION_CROSSVAL_CONFIDENT_MIN_CONF,
    MOTION_CROSSVAL_FRAMEDIFF_MIN_RATIO,
    PLATE_CAPTURE_FRAMES,
    SHOW_BALL,
    SHOW_TRAILS,
    TRACKER_MAX_AGE,
    IDS_RATIO,
    USE_TENSORRT,
    YOLO_CONFIDENCE,
    YOLO_IMGSZ,
    IDENTITY_SLOTS_ENABLED,
    IDENTITY_SLOTS_MAX_DANCERS,
    IDENTITY_SLOTS_STABILITY,
    IDENTITY_SLOTS_COAST_S, IDENTITY_SLOTS_STATIC_GUARD,
    IDENTITY_SLOTS_STATIC_RELEASE_S, IDENTITY_SLOTS_FILTER_INPUT, IDENTITY_SLOTS_SMART_HOLD,
    IDENTITY_SLOTS_USE_IR_BELT,
    OSC_SEND_STATE,
    CAMERA_STALL_HOLD,
    YOLO_MODEL,
    TrackingMode,
    OPS_READINESS_ENABLED,
    OPS_OSC_PROBE_TIMEOUT_S,
    OPS_MIN_SHOW_FPS,
    OPS_CALIB_AGE_WARN_H,
    OPS_DISK_WARN_FREE_GB,
    OPS_DISK_FAIL_FREE_GB,
    RIG_DEFAULTS,
    SWIPE_COLLECT,
)
from core.osc_output import OSCSender
from core.pipeline import FrameProcessor, ProcessingSettings, ScaledTrack
from gui import get_display_scale, get_gpu_stats
from core.ops_monitor import (
    HealthMonitor,
    LoopWatchdog,
    ReadinessReport,
    check_calibration,
    check_camera,
    check_dancer_size,
    check_disk,
    check_empty_wall,
    check_gpu_temp,
    check_input_shape,
    check_osc,
    check_tensorrt,
)
from core.enhancer import ImageEnhancer
from core.input_shape import shape_str
from core.swipe import Candidate
from core.swipe_auto import NOTE_THE_LINE, apply_released as swipe_auto_apply_released   # read at each call
from core.swipe_auto import LABELS as SWIPE_AUTO_LABELS, mode_word as swipe_auto_word
from core.swipe_auto import parse_mode as parse_swipe_mode, is_mode as swipe_auto_is_mode
from core.swipe_auto import released_modes as swipe_auto_released   # core.config.SWIPE_AUTO_RELEASED, at each call
from core.swipe_auto import default_mode as swipe_auto_default       # core.config.SWIPE_AUTO if released, else off
from core.tracker import DancerTracker
from core.tracking_logger import _json_default
from core.video_recorder import VideoRecorder
from core.version import app_version
from core.input_transform import IDENTITY, InputTransform, remap_exclusion_bundle
import core.config_schema as config_schema
from runtime import api
from runtime.api import SystemState
from runtime.main_loop import MainLoop
from runtime.recording_controller import RecordingController
from runtime.model_controller import ModelController
from runtime.camera_controller import CameraController
from runtime.config_manager import ConfigManager
from runtime.autosave import (FPS_RED_AT, NOT_A_SETTING, SWIPE_WATCH_KEYS, USE_IT_HOLD_S, USE_IT_KEYS,
                              USE_IT_RUN_WARMUP_S)
from runtime.calibration_flows import CalibrationFlows
from runtime.roi_state import RoiState
from runtime.swipe_controller import LiveSetting, SwipeController, say
from runtime.seamless_switch import SeamlessSwitch
from runtime.swipe_background import APPLY_HELD_BACK, WAY_BACK_TODO, BackgroundSwipe
from ui.adapter import DpgUiAdapter
from ui.roi_mask_editor import RoiMaskEditor
from services import app_log
from services.web_monitor import WebMonitor
from services.support_line import SupportLine
from core.sensitivity_macro import macro_to_settings, bridge_macro_to_settings

# Phase-⑤ dry-run: bound the offline replay to a quick glance, not a full pass.
_DRYRUN_FRAMES = 600
# #t-070: the input fitted to the zone is recomputed at least this often (an engine built meanwhile shows)
FIT_RECHECK_S = 5.0


# IDS Camera support (optional, falls back to OpenCV)
try:
    from camera.ids_camera import (
        UnifiedCamera,
        IDS_EXPOSURE_MIN_FPS,
        IDS_EXPOSURE_WARNING_FPS,
        IDS_PEAK_AVAILABLE,
        CameraSource,
        clamp_exposure_for_min_fps,
        max_exposure_for_fps,
    )
    UNIFIED_CAMERA_AVAILABLE = True
except ImportError:
    UNIFIED_CAMERA_AVAILABLE = False
    IDS_PEAK_AVAILABLE = False
    UnifiedCamera = None
    CameraSource = None
    IDS_EXPOSURE_MIN_FPS = 15.0
    IDS_EXPOSURE_WARNING_FPS = 20.0

    def max_exposure_for_fps(min_fps: float) -> float:
        min_fps = float(min_fps)
        if min_fps <= 0:
            return 0.0
        return 1_000_000.0 / min_fps

    def clamp_exposure_for_min_fps(exposure_us: float, min_fps: float = IDS_EXPOSURE_MIN_FPS) -> float:
        exposure_us = float(exposure_us)
        if exposure_us <= 0:
            return 0.0
        return min(exposure_us, max_exposure_for_fps(min_fps))


@dataclass
class PreviewGeometry:
    render_scale: float = PREVIEW_RENDER_SCALE
    width: int = int(CAMERA_WIDTH * PREVIEW_RENDER_SCALE)
    height: int = int(CAMERA_HEIGHT * PREVIEW_RENDER_SCALE)


@dataclass
class ReviewStartupOptions:
    config_path: Optional[str] = None
    project: Optional[str] = None
    slot: Optional[int] = None
    recording_index: int = 0
    playback_speed: float = 1.0
    paused: bool = False
    play_at_frame: Optional[int] = None
    pause_at_frame: Optional[int] = None



class _CalibrationUiAdapter:
    """CalibrationUiPort publishing seam events; available mirrors GUI existence."""

    # X2 follow-up (#t-054, 27/11): the card's « Wall light » line when there is no verdict to give (yet)
    WALL_LIGHT_MEASURING = "Wall light: being measured - it will show here in a few seconds"
    WALL_LIGHT_NO_PLATE = ("Wall light: no verdict - this Calibrate took no empty-wall picture"
                           " - Calibrate on the empty wall")
    WALL_LIGHT_FAILED = "Wall light: no verdict - the empty-wall picture failed - Calibrate on the empty wall"

    def __init__(self, app: "WallDanceApp"):
        self._app = app
        self._card_waiting = None        # X2 follow-up: the card's text while its plate is still being taken
        self._card_saved = False         # W1e: the project was saved since that card's Calibrate ended

    @property
    def available(self) -> bool:
        return self._app.bus.ui_ready

    def set_calibrate_status(self, text):
        if text:                         # X2 follow-up: a new Calibrate runs, the card that waited is gone
            self._card_waiting = None
            self._card_saved = False     # W1e: ... and a save before it is not this run's
        self._app.bus.publish(api.CalibProgress(text))

    def set_calibrate_note(self, text):
        """X4h: the status line says a refusal or a stop (no flow runs): the Calibrate button stays CALIBRATE."""
        self._app.bus.publish(api.CalibProgress(text, note=True))

    def show_toast(self, message: str, duration: float, color):
        self._app.bus.publish(api.Toast(message, duration, color))

    def sync_slider(self, name: str, value):
        self._app.bus.publish(api.ControlSync("slider", name, value))

    def sync_combo(self, name: str, value: str):
        self._app.bus.publish(api.ControlSync("combo", name, value))

    def show_calibration_result_dialog(self, summary: str, on_save):
        # on_save is always configs._cb_save_config (both flows); the adapter
        # wires the dialog's "Save to project" to a SaveConfig command, so the
        # event stays pure data (tablet-transportable, §4).
        line = self._wall_light_line()
        # X2 follow-up: a card built while this Calibrate's empty wall is still being taken is published
        # again, the verdict in its last line, when the picture ends (calibrate_plate_ended)
        self._card_waiting = summary if line == "\n" + self.WALL_LIGHT_MEASURING else None
        self._card_saved = False         # W1e: a Calibrate just ended, nothing of it is saved yet
        self._app.bus.publish(api.CalibReportCard(summary + line))
        ended = getattr(self._app, "_readiness_calibrate_ended", None)   # H3: readiness once nothing is busy
        if ended is not None:
            ended()

    def calibrate_plate_ended(self, recorded: bool) -> None:
        """X2 follow-up: Calibrate's empty-wall picture ended (``recorded``: a plate, else it failed); the card
        that said « being measured » comes again with the verdict, or with why there is none."""
        summary, self._card_waiting = self._card_waiting, None
        if summary is None:
            return
        line = self._wall_light_line(just_taken=True) if recorded else "\n" + self.WALL_LIGHT_FAILED
        if not recorded:
            print(f"[Calibrate] {self.WALL_LIGHT_FAILED}")
        # W1e: saved while it said « being measured »: the card comes again saved, with no « Save to project »
        saved, self._card_saved = self._card_saved, False
        self._app.bus.publish(api.CalibReportCard(summary + line, saved=saved))

    def project_saved(self) -> None:
        """W1e: the project was saved (the « Saved! » of a project save): the card waiting for its empty-wall
        picture is saved; a new Calibrate (``set_calibrate_status``) or a new card forgets it."""
        self._card_saved = True

    def _wall_light_line(self, fresh_s: float = 600.0, just_taken: bool = False) -> str:
        """X2 (#t-054): the card's last line, always one (X2 follow-up, 27/11): the light verdict of the empty
        wall this Calibrate took, in the readiness row's words (core/ops_monitor.check_wall_light); « being
        measured » while that picture is still being taken; « no verdict » and what to do when there is none.
        ``just_taken``: the plate was installed this frame, before any frame judged it (it is « ready »)."""
        try:
            proc, s = self._app.processor, self._app.settings
            flows = getattr(self._app, "calibration", None)
            hold = getattr(flows, "_plate_hold", None)
            if not just_taken and proc.plate_status == "capturing":
                mine = hold is not None and getattr(proc, "_plate_capture_done", None) is hold
                line = self.WALL_LIGHT_MEASURING if mine else self.WALL_LIGHT_NO_PLATE
                print(f"[Calibrate] {line}")
                return "\n" + line
            det = getattr(proc, "_fg_detector", None)
            plate = det.plate if det is not None else None
            pending = getattr(flows, "_pending_plate", None)
            mine = plate is not None and pending is not None and pending[0] is plate   # A6 ②: held until Save
            if plate is not None and not mine:
                age = (datetime.now() - datetime.fromisoformat(plate.created)).total_seconds()
                mine = str(plate.source).startswith("calibrate") and 0 <= age <= fresh_s
            if not mine:
                print(f"[Calibrate] {self.WALL_LIGHT_NO_PLATE}")
                return "\n" + self.WALL_LIGHT_NO_PLATE
            from core.light_verdict import LightVerdict
            from core.ops_monitor import check_wall_light
            roi = ((s.roi_x, s.roi_y, s.roi_w, s.roi_h)
                   if s.roi_enabled and s.roi_w > 0 and s.roi_h > 0 else None)
            row = check_wall_light(plate=plate, roi=roi,
                                   plate_status="ready" if just_taken else str(proc.plate_status))
            line = LightVerdict(row.status, row.detail).line()
        except Exception as exc:  # noqa: BLE001 - the card must show whatever happens here
            line = (f"Wall light: no verdict - not judged here ({type(exc).__name__})"
                    " - read the wall light row of the readiness check")
        print(f"[Calibrate] {line}")
        return "\n" + line

    def sync_checkbox(self, name: str, value):
        self._app.bus.publish(api.ControlSync("checkbox", name, value))

    def show_dancer_card(self, line: str, details: str = "", check: str = ""):
        """X4: the dancer step's card (Keep / Cancel answer with a DancerStepDecision); ``check``: what to check
        before Keep (orange), "" when nothing."""
        self._app.bus.publish(api.DancerStepCard(line, details, check))

    def show_calib2_dialog(self, rows, proposal: str):
        self._app.bus.publish(api.Calib2PoolChanged(rows, proposal))

    def update_calib2_proposal(self, summary: str):
        self._app.bus.publish(api.Calib2ProposalUpdated(summary))

    def update_aim_calib_state(self, text: str):
        self._app.bus.publish(api.AimCalibStateChanged(text))


class _ConfigUiAdapter:
    """ConfigUiPort publishing seam events; available mirrors GUI existence."""

    def __init__(self, app: "WallDanceApp"):
        self._app = app

    @property
    def available(self) -> bool:
        return self._app.bus.ui_ready

    def update_project_list(self, projects, current):
        self._app.bus.publish(api.ProjectList(projects, current))

    def update_config_list(self, configs, current_display):
        self._app.bus.publish(api.ConfigList(configs, current_display))

    def set_current_config(self, display: str):
        self._app.bus.publish(api.CurrentConfig(display))

    def show_save_config_dialog(self, project: str):
        self._app.bus.publish(api.SaveConfigDialog(project))

    def show_load_config_dialog(self, config_dir: str, project: str):
        self._app.bus.publish(api.LoadConfigDialog(config_dir, project))

    def show_autosave_status(self, text: str, state: str):
        self._app.bus.publish(api.AutosaveStatus(text, state))     # #t-080: beside the project, top bar

    def show_save_indicator(self, message: str):
        self._app.bus.publish(api.ConfigSaved(message))
        if message == "Saved!":          # W1e: a project save -- the Calibrate card that waits is now saved
            saved = getattr(getattr(getattr(self._app, "calibration", None), "ui", None), "project_saved", None)
            if callable(saved):
                saved()

    def show_toast(self, message: str, duration: float, color):
        self._app.bus.publish(api.Toast(message, duration, color))

    def set_active_profile(self, name: str):
        self._app.bus.publish(api.ActiveProfile(name))

    def show_project_picker(self, rows, last_project: str):
        self._app.bus.publish(api.ProjectPicker(rows, last_project))

    def sync_combo(self, name: str, value: str):
        self._app.bus.publish(api.ControlSync("combo", name, value))

    def set_trt_checkbox(self, enabled: bool):
        self._app.bus.publish(api.TrtCheckbox(enabled))

    def update_camera_sources(self, sources, current, unavailable):
        self._app.bus.publish(api.CameraSources(sources, current, unavailable))

    def update_camera_status(self, is_open: bool, source: str, reconnecting: bool):
        self._app.bus.publish(api.CameraStatus(is_open, source, reconnecting))

    def set_camera_type(self, camera_type: str):
        # Runtime keeps the authoritative copy (StatsTick reads it back).
        self._app._ui_camera_type = camera_type
        self._app.bus.publish(api.CameraType(camera_type))


class _CameraUiAdapter:
    """CameraUiPort publishing seam events; available mirrors GUI existence."""

    def __init__(self, app: "WallDanceApp"):
        self._app = app

    @property
    def available(self) -> bool:
        return self._app.bus.ui_ready

    def update_camera_sources(self, sources, current, unavailable):
        self._app.bus.publish(api.CameraSources(sources, current, unavailable))

    def update_camera_status(self, is_open: bool, source: str, reconnecting: bool):
        self._app.bus.publish(api.CameraStatus(is_open, source, reconnecting))

    def set_camera_type(self, camera_type: str):
        self._app._ui_camera_type = camera_type
        self._app.bus.publish(api.CameraType(camera_type))

    def set_camera_dimensions(self, width: int, height: int):
        self._app.bus.publish(api.CameraDimensions(width, height))

    def sync_checkbox(self, name: str, value: bool):
        self._app.bus.publish(api.ControlSync("checkbox", name, value))

    def sync_slider(self, name: str, value: float):
        self._app.bus.publish(api.ControlSync("slider", name, value))


class _ModelUiAdapter:
    """ModelUiPort publishing seam events; available mirrors GUI existence.

    Two synchronous exceptions stay direct calls into the DPG adapter (see
    runtime/api.py): the blocking TRT prompt and the render pump the model
    controller spins while a load/modal is in flight.
    """

    def __init__(self, app: "WallDanceApp"):
        self._app = app

    @property
    def available(self) -> bool:
        return self._app.bus.ui_ready

    def show_model_loading_modal(self, message: str):
        self._app.bus.publish(api.ModelLoadModal(message))

    def update_model_loading_progress(self, message: str, progress: float,
                                      detail: str, animate: bool = False):
        self._app.bus.publish(api.ModelLoadProgress(message, progress, detail, animate))

    def hide_model_loading_modal(self):
        self._app.bus.publish(api.ModelLoadModalHide())

    def update_engine_type_badge(self, is_trt: bool):
        self._app.bus.publish(api.EngineBadge(is_trt))

    def show_toast(self, message: str, duration: float, color):
        self._app.bus.publish(api.Toast(message, duration, color))

    def set_trt_checkbox(self, enabled: bool):
        self._app.bus.publish(api.TrtCheckbox(enabled))

    def sync_model_combo(self, name: str):
        self._app.bus.publish(api.ControlSync("combo", "model", name))

    def update_model_dropdown(self, name: str):
        self._app.bus.publish(api.ModelDropdown(name))

    def update_trt_banner(self, text, exporting: bool = False):
        self._app.bus.publish(api.TrtBanner(text, exporting))

    def show_tensorrt_prompt(self, model_name: str, on_choice):
        self._app.ui.show_tensorrt_prompt(model_name, on_choice)

    def update_gpu_stats(self):
        self._app.bus.publish(api.GpuStats())

    def render_frame(self):
        self._app.ui.render_frame_raw()


class _ModelCameraAdapter:
    """ModelCameraPort: pause/resume the legacy camera around a model load."""

    def __init__(self, app: "WallDanceApp"):
        self._app = app

    def snapshot(self):
        state = self._app.camera.state
        return (state.is_open, state.source)

    def close(self):
        self._app.camera.close()
        self._app.camera.state.is_open = False

    def reopen_and_flush(self, source):
        self._app.cameras._open_camera(source)
        # Give camera time to stabilize and flush any stale frames
        time.sleep(0.5)
        if self._app.camera.cap is not None:
            for _ in range(10):
                self._app.camera.cap.grab()


class _RecordingUiAdapter:
    """RecordingUiPort publishing seam events (the adapter drops them
    pre-GUI, preserving the old None-safety)."""

    def __init__(self, app: "WallDanceApp"):
        self._app = app

    @property
    def available(self) -> bool:
        return self._app.bus.ui_ready

    def update_recording_ui(self, **kwargs):
        self._app.bus.publish(api.RecordingUi(kwargs))

    def set_camera_dimensions(self, width: int, height: int):
        self._app.bus.publish(api.CameraDimensions(width, height))

    def show_toast(self, message: str, duration: float, color):
        self._app.bus.publish(api.Toast(message, duration, color))

    def show_slot_history_menu(self, slot, recordings, on_pick):
        # on_pick (a _play_recording closure) is intentionally unused: the
        # menu answers with a PlaySlotRecording command, whose handler routes
        # to the same controller method on the main loop.
        self._app.bus.publish(api.SlotHistory(slot, recordings))

    def show_import_status(self, state, slot, source, message, progress, dest):
        self._app.bus.publish(api.ImportProgress(state, slot, source, message,
                                                 progress, dest))


class _RecordingCameraAdapter:
    """RecordingCameraPort over the app's unified/legacy camera pair."""

    def __init__(self, app: "WallDanceApp"):
        self._app = app

    def set_frame_callback(self, callback):
        self._app.cameras._set_camera_frame_callback(callback)

    def start_acquisition(self):
        if self._app._use_unified_camera and self._app.unified_camera is not None:
            self._app.unified_camera.start_acquisition()

    def stop_acquisition(self):
        if self._app._use_unified_camera and self._app.unified_camera is not None:
            self._app.unified_camera.stop_acquisition()

    def live_dimensions(self):
        cam = self._app.unified_camera
        if cam and cam.is_open:
            return (cam.width, cam.height)
        return None

    def record_dimensions(self):
        # Slot files hold RAW frames (the camera callback is upstream of the
        # REQ-5 input transform), so the writer gets the sensor size.
        state = self._app.camera.state
        return self._app.input_transform.input_size(state.width, state.height)

    def capture_settings(self, fast: bool = False) -> dict:
        app = self._app
        cam = app.unified_camera if app._use_unified_camera else None
        if cam is not None and cam.is_open:
            return cam.get_capture_settings(fast=fast)
        st = app.camera.state
        return {"source": st.source, "frame_size": [st.width, st.height]}


class _RecordingSessionAdapter:
    """SessionInfoPort over the app's project/config/model state."""

    def __init__(self, app: "WallDanceApp"):
        self._app = app

    @property
    def config_dir(self) -> str:
        return self._app.configs.config_store.config_dir

    @property
    def current_project(self) -> str:
        return self._app.configs._current_project

    @property
    def model_name(self) -> str:
        return self._app.models.current_model_name

    @property
    def imgsz(self) -> int:
        return self._app.settings.imgsz

    def saveable_config(self) -> dict:
        return self._app._get_saveable_config()

    def take_provenance(self) -> dict:
        """Recording provenance (MRK-0): which code, project, config, profile,
        engine and rig produced the take, plus the full live config."""
        app = self._app
        cfg_path = app.configs.current_config_path
        try:
            trt_active = bool(app.models.model_manager.is_using_tensorrt())
        except Exception:
            trt_active = None
        return {
            "app": app_version(),
            "project": app.configs._current_project,
            "config_file": os.path.basename(cfg_path) if cfg_path else None,
            "profile": app.configs._active_profile,
            "system_state": app.system_state.name.lower(),
            "engine": {"model": app.models.current_model_name,
                       "imgsz": app.settings.imgsz,
                       "trt_requested": app.models._trt_requested,
                       "trt_active": trt_active},
            "rig": dict(app.rig_sheet),
            # REQ-5: frames on disk are raw; playback re-applies the project's
            # current transform (this records what was live at REC).
            "input_transform": app.input_transform.to_meta(),
            "config": app._get_saveable_config(),
        }


# P5's Apply button (6da8dcb): its tooltip, the one shown while the automatic swipe is off (gui_builder's default)
SWIPE_APPLY_TIP_P5 = ("STANDBY only: switches the model / network input to the swipe's\n"
                      "pick -- the engine reloads, a few seconds without tracking, as\n"
                      "when you change the model by hand.  Not saved: Save the project\n"
                      "to keep it.")


def _swipe_rebuild_text(models, c) -> str:
    """What fixes the engine of a swipe setting that did not load, for a fault's parentheses (information, never
    the thing to do now): its static file, or -- when the model's dynamic engine runs (or ran) that input -- the
    dynamic engine, rebuilt at set-up (#t-070 fitfix: never a static file that does not exist)."""
    try:
        from runtime.seamless_switch import rebuild_text
        choice = models.model_manager.engine_choice(c.model, int(c.imgsz), tuple(c.shape) if c.shape else None)
        return rebuild_text(c, choice)
    except Exception:  # noqa: BLE001 - a stand-in model manager, an odd setting: the static file, as before
        return f"rebuild {c.engine_file} (extra/build_engines)"


# #t-080: what « Use it » says once its input runs (it is held out of the autosave until its FPS hold)
USE_IT_TOAST_TAIL = ("runs now - it saves itself after 10 s of RUN with FPS out of the red "
                     "(FPS red: relaunch the app without saving)")


class WallDanceApp:
    """Main application orchestrator."""

    # #t-080: « Use it » held out of the autosave until its FPS hold ({"ran", "run_t", "ok_t"}), None: no hold
    _use_it_hold: Optional[dict] = None

    def __init__(self, startup_review: Optional[ReviewStartupOptions] = None):
        print("=" * 60)
        print("WallDance 1080p - Multi-Person Pose Detection")
        print("=" * 60)

        # The command/event seam (DECOMPOSITION_PLAN Phase 3): commands are
        # queued by UI clients and drained once per main-loop tick; events
        # fan out to subscribers (the DPG adapter is subscriber #1).
        self.bus = api.EventBus()
        self.api = api.RuntimeAPI()
        self.ui = DpgUiAdapter(self.api, self.bus)
        # Runtime-owned mirrors of state the GUI used to be queried for.
        # A4: RUN/STANDBY lives here only (set by _cmd_set_state); the GUI paints it from
        # StateChanged, starting with this one (the adapter keeps it until the GUI exists).
        self.system_state = SystemState.RUN
        self.bus.publish(api.StateChanged(self.system_state.name.lower()))
        self._ui_camera_type = ""

        # Model loading is deferred until after GUI is created
        # so we can show a progress modal
        # Model load/switch + TRT build orchestration (DECOMPOSITION_PLAN
        # Phase 2 (2)): the controller owns model identity/loading state;
        # processor/watchdog are late-bound (created after this point).
        self.models = ModelController(
            models_dir=MODELS_DIR,
            ui=_ModelUiAdapter(self),
            camera=_ModelCameraAdapter(self),
            processor=lambda: self.processor,
            watchdog=lambda: self._watchdog,
            restore_playback_dims=self._restore_playback_dims,
            update_topbar=lambda: self.configs._update_topbar_state(),
        )

        self.settings = ProcessingSettings(
            confidence=YOLO_CONFIDENCE,
            imgsz=YOLO_IMGSZ,
            use_fp16=True,
            enhance_enabled=ENHANCE_ENABLED,
            enhance_lite=False,
            # Always-on semantics: enhancement applies whenever enabled; the
            # legacy brightness gate is an expert-mode override.
            enhance_force=True,
            person_height_px=PERSON_HEIGHT_PX,
            motion_sensitivity=MOTION_BRIDGE_SENSITIVITY,
            person_height_min_ratio=PERSON_HEIGHT_MIN_RATIO,
            person_height_max_ratio=PERSON_HEIGHT_MAX_RATIO,
            brightness_threshold=BRIGHTNESS_THRESHOLD,
            denoise_strength=0.0,
            osc_enabled=OSC_ENABLED,
        )
        # P5: keep the frames a settings swipe runs on (project key swipe_collect)
        self.settings.swipe_collect = SWIPE_COLLECT

        # Camera: Use UnifiedCamera (IDS + OpenCV fallback) if available
        self._use_unified_camera = UNIFIED_CAMERA_AVAILABLE
        if self._use_unified_camera:
            self.unified_camera = UnifiedCamera()
            self.camera = CameraManager()  # Keep for compatibility with camera state
            print(f"[Camera] UnifiedCamera available (IDS Peak: {IDS_PEAK_AVAILABLE})")
        else:
            self.unified_camera = None
            self.camera = CameraManager()
            print("[Camera] Using OpenCV CameraManager")
        # Camera retry/swap + IDS parameter orchestration (DECOMPOSITION_PLAN
        # Phase 2 (3)): owns retry/backoff state, the ids_* parameter cache
        # and the deferred-refresh flag; the camera objects stay app-owned.
        self.cameras = CameraController(
            camera=self.camera,
            unified_camera=self.unified_camera,
            use_unified=self._use_unified_camera,
            ui=_CameraUiAdapter(self),
            preview_geometry=self._camera_preview_geometry,
            repush_preview_size=self._repush_preview_size,
            is_running=lambda: self.running,
            start_clean=self._cb_project_start_clean,   # A2: a camera source switch starts clean
        )
        
        self.osc: Optional[OSCSender] = None
        self.osc_ip = OSC_IP
        self.osc_port = OSC_PORT
        self.osc_enabled = OSC_ENABLED

        self.enhancer = ImageEnhancer()
        self.tracker = DancerTracker()
        self.tracker.logger.camera_id = CAMERA_INDEX
        self.tracker.set_person_height(PERSON_HEIGHT_PX)
        self.processor = FrameProcessor(
            model=self.models.model,
            settings=self.settings,
            enhancer=self.enhancer,
            tracker=self.tracker,
            osc_sender=self.osc,
        )
        # Sync initial GPU pipeline settings
        preview_w = int(CAMERA_WIDTH * PREVIEW_RENDER_SCALE)
        preview_h = int(CAMERA_HEIGHT * PREVIEW_RENDER_SCALE)
        self.processor.set_preview_size(preview_w, preview_h)
        # X6: the camera's exposure / gain now, for refusing a plate taken at another (read each frame)
        self.processor.set_camera_state(lambda: self.cameras.exposure_gain_now())
        # The preview never needs the full 20 fps (display only; tracking runs
        # on every frame): cap it by default, the operator toggle goes lower.
        self.processor.set_preview_fps_cap(PREVIEW_MAX_FPS)
        
        if self.osc_enabled:
            self._init_osc()

        # Video recording
        self.recorder = VideoRecorder()

        # Preview/display state
        self.preview_enabled = PREVIEW_ENABLED
        self.preview_fps_cap = False
        self.input_fps_cap = False
        self._input_fps_cap_interval = 1.0 / 20.0  # 20 FPS = 50ms
        self.preview_stride = 1
        self.preview = PreviewGeometry(
            render_scale=PREVIEW_RENDER_SCALE,
            width=int(CAMERA_WIDTH * PREVIEW_RENDER_SCALE),
            height=int(CAMERA_HEIGHT * PREVIEW_RENDER_SCALE),
        )
        self._pending_preview_resize = False

        # ROI/mask editor (DECOMPOSITION_PLAN Phase 2 (6)): mouse/drag/paint
        # state + preview compose in ui/roi_mask_editor.py; the runtime-side
        # ROI facts (source size, effective rect) in runtime/roi_state.py.
        self.settings.roi_x = 0
        self.settings.roi_y = 0
        self.settings.roi_w = CAMERA_WIDTH
        self.settings.roi_h = CAMERA_HEIGHT
        self.roi = RoiMaskEditor(
            state=RoiState(self.settings, (CAMERA_WIDTH, CAMERA_HEIGHT)),
            settings=self.settings,
            processor=self.processor,
            gui=lambda: self.ui.gui,
            request_reprocess=self._request_reprocess,
            on_edit=lambda: self._autosave_touch(),     # #t-080: a ROI drag or a mask paint ended
            profiles=lambda: (self.configs._profiles, self.configs._active_profile),   # #t-093: their masks follow
        )

        # Visualization flags
        self.show_trails = SHOW_TRAILS
        self.show_skeleton = SHOW_SKELETON
        self.show_keypoints = SHOW_KEYPOINTS
        self.show_bbox = SHOW_BBOX
        self.show_ids = SHOW_ID
        self.show_ball = SHOW_BALL

        # State for metrics
        self.frame_count = 0
        self.last_fps_time = time.time()
        self.fps = 0.0
        self.timing: Dict[str, float] = {}
        self.latency_ms = 0.0
        self.running = False
        self._web_monitor: Optional[WebMonitor] = None  # smartphone focus/lighting monitor
        self._remote = None  # services.remote_api.RemoteApi; created by MainLoop._startup()
        # S1b: the support line (a message on screen until acknowledged); off until a project's key turns it on
        self.support_line = SupportLine(self.bus)
        self._started_at = time.time()
        # Sensitivity macro (UX_PLAN U5): one operator dial; 50 = calibrated seed.
        self.sensitivity: float = 50.0
        self._sensitivity_conf_seed: float = YOLO_CONFIDENCE
        # A5 (#t-026 ①): the calibration's « Dial B helps here » verdict, held so a Save keeps it
        self._dial_b_relevant: bool = True
        self._sensitivity_var_anchor: float = self.processor.get_motion_var_threshold()
        # Rig sheet (MRK-0): lens/aperture/focus/illuminator/distances -- what
        # the camera cannot report; saved per project, copied into every .meta.
        self.rig_sheet: Dict = dict(RIG_DEFAULTS)
        # REQ-5 mirror/rotate at the source (shared config key, default off).
        self.input_transform: InputTransform = IDENTITY
        # Dial B "Gap bridging" (OPERATOR_V2 §2.2): 50 = the calibrated seed.
        self.gap_bridging: float = 50.0
        self._bridge_sens_seed: float = self.processor.get_motion_sensitivity()
        self.last_tracked: List[ScaledTrack] = []
        self._total_frame_count: int = 0  # Phase 0: cumulative frame counter (live mode)
        self._last_raw_frame: Optional[np.ndarray] = None  # Last raw camera frame for BG capture
        self._light_ratio: Optional[float] = None  # live / empty-wall snapshot light (ops tick, 10 s median)
        self._last_review_frame: Optional[np.ndarray] = None
        self._startup_review = startup_review or ReviewStartupOptions()
        # Recording/playback orchestration (DECOMPOSITION_PLAN Phase 2 (1)):
        # the controller owns slot/record/playback state and wires
        # recorder.on_playback_start itself.
        self.recording = RecordingController(
            recorder=self.recorder,
            tracker_logger=self.tracker.logger,
            camera=_RecordingCameraAdapter(self),
            ui=_RecordingUiAdapter(self),
            session=_RecordingSessionAdapter(self),
            on_playback_restart=self._on_playback_restart,
            startup_review=self._startup_review,
        )
        # Project/profile/config persistence flows (DECOMPOSITION_PLAN
        # Phase 2 (4)): owns the config store, current project, lighting
        # profile bundles and the deferred project-switch request; the
        # whole-app config appliers stay on the app, injected as callables.
        self.configs = ConfigManager(
            models=self.models,
            cameras=self.cameras,
            recording=self.recording,
            recorder=self.recorder,
            camera=self.camera,
            unified_camera=self.unified_camera,
            use_unified=self._use_unified_camera,
            settings=self.settings,
            ui=_ConfigUiAdapter(self),
            watchdog=lambda: self._watchdog,
            apply_config=self._apply_config_without_model,
            saveable_config=self._get_saveable_config,
            request_reprocess=self._request_reprocess,
            start_clean=self._cb_project_start_clean,
            camera_not_live=lambda: self.processor.camera_not_live(),   # A2: a failed switch
            set_swipe_auto=self._swipe_new_project,   # P6: a new project starts at the default mode
            # P7 sguard2 (G3): a Save during a slower model's watch; #t-080: an explicit Save keeps every value
            # held out of the autosave (the guard's height, an unconfirmed « Use it »), as it always did
            on_saved=lambda: (self._swipe_saved(), self._autosave_forget_holds()),
            auto_saveable_config=lambda: self._autosave_flat(),        # #t-080
            autosave_busy=lambda: self._autosave_busy(),
            on_loaded=lambda: self._autosave_forget_holds(),
            on_auto_saved=lambda: self.calibration.commit_pending_plate(),   # A6 ②: the plate at every save
        )
        # CALIBRATE / DANCERS orchestration (DECOMPOSITION_PLAN Phase 2
        # (5)): owns the calibration state machines stepped by the main
        # loop; the math stays in core/calibration.py + core/calib2.py.
        self.calibration = CalibrationFlows(
            processor=self.processor,
            enhancer=self.enhancer,
            tracker=self.tracker,
            settings=self.settings,
            recorder=self.recorder,
            camera=self.camera,
            unified_camera=self.unified_camera,
            use_unified=self._use_unified_camera,
            models=self.models,
            cameras=self.cameras,
            configs=self.configs,
            ui=_CalibrationUiAdapter(self),
            last_raw_frame=lambda: self._last_raw_frame,
            roi_source_size=lambda: self.roi.state.source_size,
            get_effective_roi=self.roi.state.effective_roi,
            reset_sensitivity_anchor=self._reset_sensitivity_anchor,
            sync_mask_ui=self.roi._sync_mask_ui,
            request_reprocess=self._request_reprocess,
            imgsz_change=self._cb_imgsz_change,
            capture_plate=lambda source: self._cb_capture_plate(PLATE_CAPTURE_FRAMES, source),
        )
        # #t-080: a successful Calibrate saves the project by itself (as « Save to project »)
        self.calibration.save_on_success = self.configs.save_calibration
        # #t-080: every command that changes a setting arms the autosave (GUI, keyboard, remote alike)
        self.api.on_executed = self._autosave_command
        
        # P5 settings swipe (runtime/swipe_controller.py): a worker thread beside the live loop tries the
        # other model / input settings on the kept frames; readiness reads its verdict, Apply acts on it.
        self.swipe = SwipeController(
            processor=lambda: self.processor,
            live=self._swipe_live_setting,
            engine_path=self._swipe_engine_path,
            plate_ready=self._swipe_plate_ready,
            on_progress=lambda state, text, progress: self.bus.publish(
                api.SettingsSwipeProgress(state, text, float(progress))),
            on_result=self._swipe_on_result,
            fitted=self._swipe_fitted_shapes,          # #t-070 F2c: the input fitted to the zone, per model
        )
        self._swipe_pending_apply: Optional[tuple] = None   # (winner, confidence, project, monotonic time)
        # P6 the seamless switch (runtime/seamless_switch.py): Apply loads the winner beside the live model on its
        # worker thread; the main loop swaps it in between two frames (MainLoop._tick_pumps -> drain).
        _engine_path = self._swipe_engine_path
        # in_run (P7 sguard2, G4): a swap made out of RUN ends the switch there -- Apply and Dismiss work in STANDBY
        self.swipe_switch = SeamlessSwitch(processor=lambda: self.processor, live=self._swipe_live_setting,
                                           engine_path=_engine_path, port=self.models, notify=self._swipe_notify,
                                           in_run=lambda: self.system_state == SystemState.RUN)
        # P6 the autonomous swipe (runtime/swipe_background.py): a looker thread, started with a mode that is not
        # off and ended by off; it switches through the seamless switch.  Its second engine loads and goes only
        # where a pause does not show: out of RUN, or on an empty wall in RUN.  Built off, never at the default:
        # nothing of it runs or loads before a project applies -- the project's load, or a new project, sets the
        # mode (``_apply_config_without_model``, ``_swipe_new_project``).
        self.swipe_bg = BackgroundSwipe(
            processor=lambda: self.processor, live=self._swipe_live_setting, engine_path=_engine_path,
            busy=self._swipe_bg_busy, switch=self.swipe_switch, notify=self._swipe_notify, mode="off",
            referee=self.swipe.referee,     # fix6: one plate-watch report for the operator's swipe and ours
            in_run=lambda: self.system_state == SystemState.RUN, wall_empty=self._swipe_wall_empty,
            standby=lambda: self.system_state == SystemState.STANDBY)    # no look there: the pool is frozen
        # what the swipe line shows: "operator" (his swipe: its run, its verdict), "background" (its suggestion),
        # "apply" (an Apply under way or its outcome, a fault's red line), "" (nothing: Dismiss, or nothing yet);
        # kept from what the app publishes to the line (``_swipe_line_drawn``)
        self._swipe_shown = ""
        self._swipe_line_said = ""      # ... and the text of the last state that took it (a fault's red line)
        self._swipe_save_t: Optional[float] = None   # time.monotonic() of the last Save (P7 sguard2, G3)
        self._swipe_save_n = 0                        # Saves so far: a press notes it, « saved since » = it grew (no clock)
        self.bus.subscribe(self._swipe_line_drawn)
        # the automatic swipe turned off: a switch asked before (the operator's seamless Apply, an automatic one)
        # and not yet swapped in does not happen -- the key-off build runs none
        self.swipe_switch.why_not = self._swipe_switch_held

        # Pending operations (deferred to main loop)

        # Ops cluster (TODO Phase 7): health alerts + main-loop watchdog
        self._health = HealthMonitor(gpu_stats_fn=get_gpu_stats)
        # A3 (#t-024): the hang's thread stacks go to the log file itself (the tee has no descriptor)
        self._watchdog = LoopWatchdog(dump_fd=app_log.log_fileno)
        # H3 (#t-026 ④): readiness runs by itself at start and after Calibrate, never over a toast on screen
        self.bus.subscribe(self._readiness_note_toast)

        # Wire the command vocabulary to its runtime handlers (Phase 3 seam).
        self._register_command_handlers()

    # ------------------------------------------------------------------
    # OSC
    # ------------------------------------------------------------------
    def _init_osc(self):
        try:
            self.osc = OSCSender(self.osc_ip, self.osc_port)
            self.processor.attach_osc(self.osc)
        except Exception as exc:
            print(f"OSC init failed: {exc}")
            self.osc = None
            self.processor.attach_osc(None)

    # ------------------------------------------------------------------
    # GUI integration helpers
    # ------------------------------------------------------------------
    def _get_gui_config(self) -> Dict:
        state = self.camera.state
        all_sources = list(set(state.available + state.unavailable))
        if state.source and state.source not in all_sources:
            all_sources.append(state.source)
        all_sources.sort(key=lambda x: (x not in state.available, x != "ids", x))
        
        # Get DPI scale for video display sizing
        dpi_scale = get_display_scale()
        cam_w = state.width if state.width > 0 else CAMERA_WIDTH
        cam_h = state.height if state.height > 0 else CAMERA_HEIGHT
        # Initial estimates – will be recomputed by gui._recompute_layout()
        video_w = int(cam_w * 0.5 * dpi_scale)
        video_h = int(cam_h * 0.5 * dpi_scale)
        
        return {
            "video_width": video_w,
            "video_height": video_h,
            "camera_width": cam_w,
            "camera_height": cam_h,
            "camera_source": state.source,
            "camera_sources": all_sources if all_sources else ["0"],
            "model": self.models.current_model_name,
            "use_tensorrt": self.models.model_manager.is_using_tensorrt(),
            "confidence": self.settings.confidence,
            "fp16": self.settings.use_fp16,
            "yolo_imgsz": self.settings.imgsz,
            "person_height_px": self.settings.person_height_px,
            "enhance_enabled": self.settings.enhance_enabled,
            "enhance_lite": self.settings.enhance_lite,
            "enhance_force": self.settings.enhance_force,
            "greyscale": self.settings.greyscale,
            "clahe_clip": CLAHE_CLIP_LIMIT,
            "gamma": GAMMA_CORRECTION,
            "show_skeleton": self.show_skeleton,
            "show_keypoints": self.show_keypoints,
            "show_bbox": self.show_bbox,
            "show_trails": self.show_trails,
            "show_ids": self.show_ids,
            "show_ball": self.show_ball,
            "tracker_max_age": TRACKER_MAX_AGE,
            "tracker_smoothing": 1,
            "tracking_mode": self.tracker.tracking_mode.value,
            "motion_sensitivity": self.settings.motion_sensitivity,
            "osc_enabled": self.osc_enabled,
            "osc_ip": self.osc_ip,
            "osc_port": self.osc_port,
            "preview_enabled": self.preview_enabled,
            "preview_fps_cap": self.preview_fps_cap,
            "input_fps_cap": self.input_fps_cap,
            "preview_scale": self.preview.render_scale,
            "roi_enabled": self.settings.roi_enabled,
            "roi_edit_mode": self.roi.roi_edit_mode,
            "roi_x": self.settings.roi_x,
            "roi_y": self.settings.roi_y,
            "roi_w": self.settings.roi_w,
            "roi_h": self.settings.roi_h,
            "ids_ratio": self.cameras.ids_ratio,
            "ids_gain_db": self.cameras.ids_gain_db,
            "ids_exposure_us": self.cameras.ids_exposure_us,
            "ids_exposure_max_us": max_exposure_for_fps(IDS_EXPOSURE_MIN_FPS),
            "ids_exposure_min_fps": IDS_EXPOSURE_MIN_FPS,
            "ids_exposure_warning_fps": IDS_EXPOSURE_WARNING_FPS,
            "texture_width": self.preview.width,
            "texture_height": self.preview.height,
            "camera_running": self.camera.state.is_open,
            "camera_reconnecting": self.cameras._camera_reconnecting,
            "active_profile": self.configs._active_profile,
            "sensitivity": self.sensitivity,
            "input_mirror": self.input_transform.mirror,
            "input_rotation": self.input_transform.rotation,
            "identity_slots_enabled": self.settings.identity_slots_enabled,
            "max_dancers": self.settings.max_dancers,
            "stability": self.settings.stability,
            "coast_s": self.settings.coast_s,
            "static_ghost_guard": self.settings.static_ghost_guard,
            "static_release_s": self.settings.static_release_s,
            "slot_filter_input": self.settings.slot_filter_input,
            "smart_hold": self.settings.smart_hold,
            "fg_enabled": self.settings.fg_enabled,
            "use_ir_belt": self.settings.use_ir_belt,
            "osc_send_state": self.settings.osc_send_state,
            "marker_source": self.settings.marker_source,
            "rope_source": self.settings.rope_source,
        }

    def _show_qr(self):
        """Show a QR code so a phone can open the web monitor URL."""
        mon = self._web_monitor
        if mon is None or not mon.running:
            self.bus.publish(api.Toast(
                "Web monitor is off (set WEB_MONITOR_ENABLED=True)",
                color=(255, 180, 80)))
            return
        self.bus.publish(api.QrDialog(mon.url(), mon.qr_matrix()))

    def _register_command_handlers(self):
        """Wire every seam command to its runtime handler (the former
        callbacks-dict targets, unchanged). Executed by ``self.api.drain()``
        at one point in the main loop tick -- never on a caller thread."""
        reg = self.api.register
        # state / lifecycle
        reg(api.SetState, self._cmd_set_state)
        reg(api.Quit, lambda c: self._cb_quit())
        reg(api.ShowQr, lambda c: self._show_qr())
        reg(api.SetRemoteControl, self._cmd_set_remote_control)
        reg(api.SupportMessage, self.support_line.show)          # S1b: remote API -> the band
        reg(api.AckSupportMessage, self.support_line.ack)        # S1b: the band's button
        reg(api.CheckReadiness, lambda c: self._cb_check_readiness())
        reg(api.RunDryRunReplay, lambda c: self._cb_run_dry_run())
        reg(api.RunCalibSweep, lambda c: self._cb_run_calib_sweep(c.n, c.slot))
        reg(api.ApplyCalibSweep, lambda c: self._cb_apply_calib_sweep())
        reg(api.RunKnownNTune, lambda c: self._cb_run_known_n())
        reg(api.ApplyKnownNTune, lambda c: self._cb_apply_known_n())
        reg(api.RunSettingsSwipe, lambda c: self._cb_run_settings_swipe())
        reg(api.CancelSettingsSwipe, lambda c: self.swipe.cancel())
        reg(api.ApplySettingsSwipe, lambda c: self._cb_apply_settings_swipe(c.label))
        reg(api.UseFittedInput, lambda c: self._cb_use_fitted_input())                       # #t-070 F2a
        reg(api.SetSwipeAuto, lambda c: self._cb_swipe_auto(c.mode))
        reg(api.DismissSwipeNotice, lambda c: self._cb_dismiss_swipe())
        # detection / sensitivity
        reg(api.SetSensitivity, lambda c: self._cb_sensitivity_change(c.value))
        reg(api.SetConfidence, lambda c: self._cb_confidence_change(c.value))
        reg(api.SetMotionSensitivity,
            lambda c: self._cb_motion_sensitivity_change(c.value))
        reg(api.SetGapBridging, lambda c: self._cb_gap_bridging_change(c.value))
        reg(api.SetOutputSmoothing,
            lambda c: self._cb_output_smoothing_change(c.value))
        reg(api.ToggleBoxClamp, lambda c: self._cb_box_clamp_toggle(c.value))
        # dancer ids (identity slots, CONT-6)
        reg(api.SetIdentitySlots,
            lambda c: self._cb_identity_slots(identity_slots_enabled=c.enabled))
        reg(api.SetMaxDancers, lambda c: self._cb_identity_slots(max_dancers=c.value))
        reg(api.SetStability, lambda c: self._cb_identity_slots(stability=c.value))
        reg(api.SetCoastSeconds, lambda c: self._cb_identity_slots(coast_s=c.value))
        reg(api.ToggleIrBelt, lambda c: self._cb_identity_slots(use_ir_belt=c.enabled))
        reg(api.SetIntermittentConfirm, lambda c: self._cb_intermittent_confirm(c.enabled))
        reg(api.SetTrackingMode, lambda c: self._cb_tracking_mode(c.value))
        reg(api.SetSmartHold, lambda c: self._cb_identity_slots(smart_hold=c.enabled))
        reg(api.CapturePlate, lambda c: self._cb_capture_plate(int(c.frames), "command"))
        reg(api.SetForeground, lambda c: self._cb_foreground(c.enabled))
        reg(api.SetMarkerSource, lambda c: self._cb_marker_source(c.enabled))
        reg(api.SetRopeSource, lambda c: self._cb_rope_source(c.enabled))
        reg(api.SetStaticGhostGuard,
            lambda c: self._cb_identity_slots(static_ghost_guard=c.enabled))
        reg(api.SetStaticRelease, lambda c: self._cb_identity_slots(static_release_s=c.value))
        reg(api.SetSlotFilterInput, lambda c: self._cb_identity_slots(slot_filter_input=c.value))
        reg(api.ToggleOscState, lambda c: self._cb_identity_slots(osc_send_state=c.enabled))
        reg(api.SetPersonHeight, lambda c: self._cb_person_height_change(c.value))
        reg(api.UseHeightProposal, lambda c: self._cb_height_proposal(True, c.value))      # #t-082
        reg(api.IgnoreHeightProposal, lambda c: self._cb_height_proposal(False))
        reg(api.SetImgsz, lambda c: self._cb_imgsz_change(c.value))
        reg(api.SetTrackerMaxAge, lambda c: self._cb_tracker_age_change(c.value))
        reg(api.SetMog2Scale, lambda c: self._cb_mog2_scale_change(c.value))
        reg(api.ResetTracker, lambda c: self._cb_tracker_reset())
        # enhancement
        reg(api.ToggleEnhance, self._cmd_toggle_enhance)
        reg(api.ToggleEnhanceLite, lambda c: self._cb_enhance_lite_toggle(c.enabled))
        reg(api.ToggleEnhanceForce, lambda c: self._cb_enhance_force_toggle(c.enabled))
        reg(api.ToggleGreyscale, lambda c: self._cb_greyscale_toggle(c.enabled))
        reg(api.SetEnhanceParam, self._cmd_set_enhance_param)
        # background subtraction
        reg(api.BgCapture, lambda c: self._cb_bg_capture())
        reg(api.BgClear, lambda c: self._cb_bg_clear())
        reg(api.ToggleBgSubtract, lambda c: self._cb_bg_enable_toggle(c.enabled))
        reg(api.SetBgSensitivity, lambda c: self._cb_bg_sensitivity_change(c.value))
        # overlays / preview
        reg(api.ToggleOverlay, self._cmd_toggle_overlay)
        reg(api.TogglePreview, self._cmd_toggle_preview)
        reg(api.ToggleInputFpsCap, lambda c: self._cb_input_fps_cap_toggle(c.enabled))
        reg(api.TogglePreviewCap, lambda c: self._cb_preview_cap_toggle(c.enabled))
        reg(api.SetPreviewScale, lambda c: self._cb_preview_scale_change(c.value))
        # ROI / mask (ui-side editor; commands route to its entry points)
        reg(api.SetRoi, lambda c: self.roi._cb_roi_toggle(c.enabled))
        reg(api.ResetRoi, lambda c: self.roi._cb_roi_reset())
        reg(api.EditMask, lambda c: self.roi._cb_mask_edit_toggle())
        reg(api.ClearMask, lambda c: self.roi._cb_mask_clear())
        reg(api.SetRoiRect, lambda c: self.roi.set_roi_norm(c.x, c.y, c.w, c.h))
        reg(api.ExcludeAt, lambda c: self.roi.exclude_at(c.x, c.y, int(c.radius), bool(c.include)))
        # model / TRT
        reg(api.LoadModel, lambda c: self.models._cb_model_change(c.name))
        reg(api.ToggleTrt, lambda c: self.models._cb_trt_toggle(c.enabled))
        reg(api.RebuildTrt, lambda c: self.models._cb_trt_rebuild(           # #t-070 fitfix: never in RUN
            in_run=self.system_state == SystemState.RUN))
        # camera
        reg(api.SelectSource, lambda c: self.cameras._cb_camera_change(c.source))
        reg(api.RefreshCameras, lambda c: self.cameras._cb_camera_refresh())
        reg(api.SetIdsParam, self._cmd_set_ids_param)
        reg(api.SetInputTransform, self._cmd_set_input_transform)
        # OSC
        reg(api.ToggleOsc, lambda c: self._cb_osc_toggle(c.enabled))
        reg(api.SetOscTarget, lambda c: self._cb_osc_config(c.ip, c.port))
        # calibration
        reg(api.StartCalibration, lambda c: self.calibration._cb_calibrate())
        reg(api.StartDancersRun, lambda c: self.calibration._cb_calib2())
        reg(api.ApplyCalib2, lambda c: self.calibration._cb_calib2_apply(c.selection, quiet=c.quiet))
        reg(api.ClearCalib2Pool, lambda c: self.calibration._cb_calib2_clear())
        reg(api.ViewCalib2Pool, lambda c: self.calibration._cb_view_calib2_pool())
        reg(api.ViewAimCalibState, lambda c: self.calibration._cb_view_aim_state())
        reg(api.StartDancerStep, lambda c: self.calibration._cb_dancer_step())                 # X4
        reg(api.DancerStepDecision, lambda c: self.calibration._cb_dancer_decision(bool(c.keep)))
        # config / project
        reg(api.SaveConfig, lambda c: (self.configs._cb_do_save_config(c.name)
                                       if c.name else self.configs._cb_save_config(),
                                       self.calibration.commit_pending_plate()))   # A6 ②: the plate at Save
        reg(api.SaveConfigAs, lambda c: self.configs._cb_save_as_config())
        reg(api.RequestLoadConfigDialog, lambda c: self.configs._cb_load_config())
        reg(api.LoadConfig, lambda c: self.configs._cb_do_load_config(c.filepath))
        reg(api.SelectProject, lambda c: self.configs._cb_project_select(c.name))
        reg(api.SelectConfigVersion,
            lambda c: self.configs._cb_config_select(c.project, c.display))
        reg(api.SwitchProfile, lambda c: self.configs._cb_profile_switch(c.name))
        reg(api.SaveSafeDefaults, lambda c: self.configs._cb_save_safe_defaults())
        reg(api.LoadSafeDefaults, lambda c: self.configs._cb_load_safe_defaults())
        reg(api.LaunchProject, lambda c: self.configs._cb_project_launch(c.name))
        reg(api.RenameProject, lambda c: self.configs._cb_project_rename(c.old, c.new))
        reg(api.DeleteProject, lambda c: self.configs._cb_project_delete(c.name))
        reg(api.StartBlankProject, lambda c: self.configs._cb_project_blank())
        reg(api.NewProject, lambda c: self.configs._cb_project_new(c.name))
        # recording / playback
        reg(api.PlaybackControl, self._cmd_playback_control)
        reg(api.SelectSlot,
            lambda c: self.recording._cb_rec_slot_click(c.slot, c.history))
        reg(api.PlaySlotRecording,
            lambda c: self.recording._play_recording(c.slot, c.path))
        reg(api.StartRecordingSlot,
            lambda c: self.recording.start_recording_slot(c.slot))
        reg(api.StopRecording, lambda c: self.recording.stop_recording_now())
        reg(api.ImportVideoToSlot, self._cmd_import_video)
        reg(api.SetRigSheet, self._cmd_set_rig_sheet)
        # review / misc
        reg(api.RequestIssueReport, lambda c: self._cmd_request_issue_report())
        reg(api.SubmitIssue,
            lambda c: self._cb_issue_submit(c.context, c.issue_type, c.note))
        reg(api.IssueDialogClosed, lambda c: self._cb_issue_dialog_closed())

    def _cmd_set_rig_sheet(self, c: api.SetRigSheet):
        """One rig-sheet field (GUI phase 1 or remote). Validated; saved with
        the project on the next Save, copied into every new take's .meta."""
        try:
            value, warning = config_schema.sanitize_rig_value(c.field, c.value)
        except KeyError:
            print(f"[Rig] unknown rig field {c.field!r} ignored")
            return
        if value is None:
            self.rig_sheet.pop(c.field, None)
        else:
            self.rig_sheet[c.field] = value
        if warning:
            print(f"[Rig] {warning}")
        if c.echo:   # never echo GUI keystrokes back (would fight the cursor)
            self._sync("input", f"rig.{c.field}", value)

    def _cmd_import_video(self, c: api.ImportVideoToSlot):
        """REQ-1. STANDBY-gated like the other heavy jobs (dry-run, tunes): a
        multi-GB copy / CPU transcode must not compete with a live show."""
        if self.system_state == SystemState.RUN:
            self.recording._import_status(
                "error", int(c.slot), c.path,
                "Video import runs in STANDBY (stop the show first)")
            return
        self.recording.import_video(int(c.slot), c.path, c.mode)

    def _cmd_set_remote_control(self, c: api.SetRemoteControl):
        """Operator toggle (phase 6 Live): remote control commands while in
        RUN. GUI-only -- the remote API cannot submit this command."""
        if self._remote is None:
            return
        self._remote.control_enabled = bool(c.enabled)
        active, who = self._remote.client_active()
        self.bus.publish(api.RemoteStatus(active, self._remote.control_enabled, who))
        print(f"[RemoteApi] remote control during RUN: "
              f"{'ALLOWED' if c.enabled else 'blocked'} (operator)")

    def _remote_status(self) -> Dict:
        """Snapshot for the remote API's /status (main thread, ~2 Hz)."""
        rec = self.recorder.status
        cam = self.camera.state
        try:
            trt_active = bool(self.models.model_manager.is_using_tensorrt())
        except Exception:
            trt_active = None
        cfg_path = self.configs.current_config_path
        return {
            "t": round(time.time(), 3),
            "uptime_s": round(time.time() - self._started_at, 1),
            "app": app_version(),
            "state": self.system_state.name.lower(),
            "project": self.configs._current_project,
            "profile": self.configs._active_profile,
            "config_file": os.path.basename(cfg_path) if cfg_path else None,
            "fps": round(float(getattr(self, "fps", 0.0) or 0.0), 2),
            "tracks": [t.track_id for t in self.last_tracked],
            "camera": {"source": cam.source, "open": bool(getattr(cam, "is_open", False)),
                       "type": self._ui_camera_type,
                       "size": [cam.width, cam.height]},
            "engine": {"model": self.models.current_model_name,
                       "imgsz": self.settings.imgsz,
                       "trt_requested": self.models._trt_requested,
                       "trt_active": trt_active},
            "recorder": {"state": rec.state.value, "slot": rec.current_slot,
                         "recording_frames": rec.recording_frames,
                         "playback_frame": rec.playback_frame,
                         "playback_total": rec.playback_total,
                         "playback_file": (os.path.basename(self.recorder.playback_path)
                                           if self.recorder.playback_path else None)},
            "osc": {"enabled": self.osc_enabled, "target": f"{self.osc_ip}:{self.osc_port}"},
            "sensitivity": self.sensitivity,
            "rig": dict(self.rig_sheet),
            "input_transform": self.input_transform.to_config(),
            "import_running": self.recording.import_running,
            "swipe": {**self.swipe.status_dict(), "switch": self.swipe_switch.status(),
                      "auto": self.swipe_bg.status()},
        }

    def _sync_rig_sheet(self):
        for field in config_schema.RIG_FIELDS:
            self._sync("input", f"rig.{field}", self.rig_sheet.get(field))

    # --- command handlers that fan out / carry key-shortcut semantics ---

    def _cmd_set_state(self, c: api.SetState):
        """The one STANDBY/RUN state (A4): a GUI click and the remote API both land here; it gates
        processing + readiness, and StateChanged turns the GUI's badge and buttons."""
        old_state = self.system_state
        self.system_state = SystemState[c.state.upper()]
        self.bus.publish(api.StateChanged(c.state))
        self._cb_system_state_change(self.system_state, old_state)

    def _cmd_set_enhance_param(self, c: api.SetEnhanceParam):
        {
            "brightness_threshold": self._cb_brightness_threshold_change,
            "clahe": self._cb_clahe_change,
            "gamma": self._cb_gamma_change,
            "denoise": self._cb_denoise_change,
        }[c.name](c.value)

    def _cmd_set_ids_param(self, c: api.SetIdsParam):
        {
            "ratio": self.cameras._cb_ids_ratio_change,
            "gain_db": self.cameras._cb_ids_gain_change,
            "exposure_us": self.cameras._cb_ids_exposure_change,
        }[c.name](c.value)
        # X5: by hand (GUI or remote) -- a project load and Calibrate call the camera directly and bring
        # or take their own plate.  The plate was taken at another exposure / gain / crop: off at once.
        what = {"ratio": "sensor crop", "gain_db": "gain", "exposure_us": "exposure"}[c.name]
        self.processor.invalidate_plate(f"{what} changed by hand - take the empty wall again")

    # --- input transform (REQ-5: mirror horizontal / rotate) ---

    def _cmd_set_input_transform(self, c: api.SetInputTransform):
        cur = self.input_transform
        new = InputTransform(cur.mirror if c.mirror is None else c.mirror,
                             cur.rotation if c.rotation is None else c.rotation)
        if new != cur and (self.calibration._calibrating or self.calibration._calibrating2):
            self.bus.publish(api.Toast(
                "Finish or cancel the calibration before changing Mirror/Rotate",
                4.0, (255, 200, 100)))
            self._sync_input_transform_ui()
            return
        self._set_input_transform(new, remap=True)

    def _set_input_transform(self, t: InputTransform, remap: bool) -> None:
        """Apply mirror/rotate to every frame source: the cameras (IDS mono8
        before the GPU upload, OpenCV) and slot playback, so ROI / mask /
        enhancement / YOLO all see the transformed image. ``remap`` (operator
        change, not a config load whose ROI/mask are already in its space)
        carries the ROI rect and the exclusion masks across so they keep
        covering the same physical region, and resets the models learned in
        the old orientation (tracker, MOG2, BG reference)."""
        old = self.input_transform
        self.input_transform = t
        if self.unified_camera is not None:
            self.unified_camera.set_input_transform(t)
        self.camera.set_input_transform(t)
        self.recorder.set_input_transform(t)
        uni = self.unified_camera
        if self._use_unified_camera and uni is not None and uni.is_open:
            self.camera.state.width, self.camera.state.height = uni.width, uni.height
        self._sync_input_transform_ui()
        if t == old:
            return
        getattr(self.processor, "forget_rope_anchors", lambda: None)()   # #t-092: anchors of the old orientation
        if self.recorder.is_playing:
            self.recording._apply_playback_dimensions()
        elif self.camera.state.is_open:
            self._camera_preview_geometry(self.camera.state.width, self.camera.state.height)
        if remap:
            delta = t.after(old.inverse())
            self.roi.state.apply_transform(delta)
            self.roi._sync_roi_ui()
            grid, auto, add, rem = self.processor.get_exclusion_state()
            mask = remap_exclusion_bundle(
                {"exclusion_grid": list(grid), "exclusion_cells": auto,
                 "exclusion_manual_add": add, "exclusion_manual_remove": rem}, delta)
            self.processor.set_exclusion(
                mask["exclusion_grid"], mask["exclusion_cells"],
                mask["exclusion_manual_add"], mask["exclusion_manual_remove"])
            profiles = self.configs._profiles      # the other lighting profile's mask
            for name in list(profiles):
                if name != self.configs._active_profile:
                    profiles[name] = remap_exclusion_bundle(profiles[name], delta)
            self.roi._sync_mask_ui()
            if self.processor.bg_subtractor.has_reference:
                self._cb_bg_clear()
            self._cb_tracker_reset()
            msg = (f"Mirror/Rotate: {t.label()} - ROI and mask moved with the "
                   "image (Save to keep)")
            if delta.swaps_axes:
                msg += ". Re-run Calibrate: heights were measured sideways"
            self.bus.publish(api.Toast(msg, 6.0, (120, 200, 255)))
        self._request_reprocess()
        print(f"[Input] transform {old.label()} -> {t.label()}"
              f"{' (ROI/mask remapped)' if remap else ''}")

    def _sync_input_transform_ui(self):
        self._sync("checkbox", "input_mirror", self.input_transform.mirror)
        self._sync("combo", "input_rotation", self.input_transform.rotation)

    def _cmd_playback_control(self, c: api.PlaybackControl):
        rec = self.recording
        if c.action == "live":
            rec._cb_rec_live()
        elif c.action == "record_toggle":
            rec._cb_rec_toggle()
        elif c.action == "speed":
            rec._cb_playback_speed_change(c.value)
        elif c.action == "pause_toggle":
            rec._cb_playback_pause()
        elif c.action == "force_pause":
            rec._cb_playback_force_pause()
        elif c.action == "next_frame":
            rec._cb_playback_next_frame()
        elif c.action == "prev_frame":
            rec._cb_playback_prev_frame()

    def _cmd_toggle_enhance(self, c: api.ToggleEnhance):
        if c.enabled is None or c.quiet:
            # Keyboard path (E): flip + checkbox sync only, no reprocess.
            enabled = (not self.settings.enhance_enabled
                       if c.enabled is None else c.enabled)
            self.settings.enhance_enabled = enabled
            self.bus.publish(api.ControlSync("checkbox", "enhance", enabled))
            print(f"Enhancement: {'ON' if enabled else 'OFF'}")
        else:
            self._cb_enhance_toggle(c.enabled)

    _OVERLAY_FLAGS = {
        "skeleton": ("show_skeleton", "Skeleton"),
        "keypoints": ("show_keypoints", "Keypoints"),
        "bbox": ("show_bbox", "Bounding box"),
        "trails": ("show_trails", "Trails"),
        "ids": ("show_ids", "IDs"),
        "ball": ("show_ball", "Output ball"),
    }

    def _cmd_toggle_overlay(self, c: api.ToggleOverlay):
        if c.enabled is None:
            # Keyboard path (T/S/K/B/I): flip + checkbox sync.
            attr, label = self._OVERLAY_FLAGS[c.name]
            enabled = not getattr(self, attr)
            setattr(self, attr, enabled)
            self.bus.publish(api.ControlSync("checkbox", c.name, enabled))
            print(f"{label}: {'ON' if enabled else 'OFF'}")
        else:
            self._cb_visualization_toggle(c.name, c.enabled)

    def _cmd_toggle_preview(self, c: api.TogglePreview):
        if c.enabled is None or c.quiet:
            # Keyboard path (P): flip + checkbox sync, no toast/placeholder.
            enabled = not self.preview_enabled if c.enabled is None else c.enabled
            self.preview_enabled = enabled
            self.bus.publish(api.ControlSync("checkbox", "preview", enabled))
            print(f"Preview: {'ON' if enabled else 'OFF (measure raw FPS)'}")
        else:
            self._cb_preview_toggle(c.enabled)

    def _cmd_request_issue_report(self):
        """F8 / Report-issue button: pause (if playing), then open the dialog
        via an IssueReportContext event built from runtime state."""
        self.recording._cb_playback_force_pause()
        context = self._cb_report_issue_request()
        if context:
            self.bus.publish(api.IssueReportContext(context))

    # ------------------------------------------------------------------
    # Config persistence
    # ------------------------------------------------------------------
    def _get_saveable_config(self) -> Dict:
        excl_grid, excl_cells, excl_add, excl_remove = \
            self.processor.get_exclusion_state()
        roi_x, roi_y, roi_w, roi_h, roi_src_w, roi_src_h = self.roi.state.stored_roi()
        return {
            "camera_source": self.camera.state.source,
            "model": self.models.current_model_name,
            # Save the *intent* (not the loaded state) so a fallback session
            # doesn't silently persist TRT=off and mute the alert banner.
            "use_tensorrt": self.models._trt_requested,
            "confidence": self.settings.confidence,
            "yolo_imgsz": self.settings.imgsz,
            # P1: the rectangle the project asks for (the intent, as use_tensorrt)
            "yolo_shape": shape_str(self.models.model_manager.shape),
            "fp16": self.settings.use_fp16,
            "person_height_px": self.settings.person_height_px,
            "person_height_min_ratio": self.settings.person_height_min_ratio,
            "person_height_max_ratio": self.settings.person_height_max_ratio,
            "mog2_var_threshold": self.processor.get_motion_var_threshold(),
            "exclusion_grid": list(excl_grid),
            "exclusion_cells": [list(c) for c in excl_cells],
            "exclusion_manual_add": [list(c) for c in excl_add],
            "exclusion_manual_remove": [list(c) for c in excl_remove],
            "enhance_enabled": self.settings.enhance_enabled,
            "enhance_lite": self.settings.enhance_lite,
            "enhance_force": self.settings.enhance_force,
            "greyscale": self.settings.greyscale,
            "brightness_threshold": self.settings.brightness_threshold,
            "denoise_strength": self.settings.denoise_strength,
            "clahe_clip": self.enhancer.clahe_clip,
            "gamma": self.enhancer.gamma,
            "show_skeleton": self.show_skeleton,
            "show_keypoints": self.show_keypoints,
            "show_bbox": self.show_bbox,
            "show_trails": self.show_trails,
            "show_ids": self.show_ids,
            "show_ball": self.show_ball,
            "tracking_mode": self.tracker.tracking_mode.value,
            "tracker_max_age": self.tracker.max_age,
            "tracker_smoothing": self.tracker.smoothing_depth,
            "max_persons": self.tracker.max_persons,
            # Known-N per-scene tracker knobs: persisted so a manual save after
            # a known-N Apply does not silently drop them (CONT-1 / BUG-4).
            "tracker_intermittent_confirm": self.tracker.intermittent_confirm,
            "tracker_ghost_skeleton_age": self.tracker.ghost_skeleton_age,
            # A5 (#t-026 ①): the five keys the load applies and the save used to drop (audit 2026-11
            # config-surface F4) -- written by the known-N / auto-tune Apply, lost at the next Save.
            "tracker_swap_correctors": self.tracker.swap_correctors,
            "crossval_skel_min_kpts": self.settings.crossval_skel_min_kpts,
            "crossval_skel_min_conf": self.settings.crossval_skel_min_conf,
            "crossval_motion_min_ratio": self.settings.crossval_motion_min_ratio,
            "dial_b_relevant": self._dial_b_relevant,
            # Dancer ids (identity slots, CONT-6) -- shared keys.
            "identity_slots_enabled": self.settings.identity_slots_enabled,
            "max_dancers": self.settings.max_dancers,
            "stability": self.settings.stability,
            "coast_s": self.settings.coast_s,
            "static_ghost_guard": self.settings.static_ghost_guard,
            "static_release_s": self.settings.static_release_s,
            "slot_filter_input": self.settings.slot_filter_input,
            "smart_hold": self.settings.smart_hold,
            "fg_enabled": self.settings.fg_enabled,
            "fg_clip_aware": self.settings.fg_clip_aware,
            "use_ir_belt": self.settings.use_ir_belt,
            "osc_send_state": self.settings.osc_send_state,
            "marker_source": self.settings.marker_source,      # #t-076
            "rope_source": self.settings.rope_source,          # #t-092
            "reach_floor_px": self.settings.reach_floor_px,    # t-077 (no GUI: a project key, 0 = off)
            "exact_n": self.settings.exact_n,                  # #t-086 (no GUI: a project key; Max dancers = N)
            "camera_stall_hold": self.settings.camera_stall_hold,
            "swipe_collect": self.settings.swipe_collect,
            # P6: written whatever the mode (28/11): off chosen stays off at the next load, whatever the default
            "swipe_auto": self.swipe_bg.mode,
            "motion_sensitivity": self.processor.get_motion_sensitivity(),
            "osc_enabled": self.osc_enabled,
            "osc_ip": self.osc_ip,
            "osc_port": self.osc_port,
            "support_line": self.support_line.enabled,       # S1b (no GUI: a project key)
            "preview_enabled": self.preview_enabled,
            "preview_fps_cap": self.preview_fps_cap,
            "input_fps_cap": self.input_fps_cap,
            "preview_scale": self.preview.render_scale,
            "roi_enabled": self.settings.roi_enabled,
            # the operator's drawn ROI and its source frame, not the rect fitted to a take
            # of another camera crop that may be playing (RoiState.stored_roi)
            "roi_x": roi_x,
            "roi_y": roi_y,
            "roi_w": roi_w,
            "roi_h": roi_h,
            "roi_source_w": roi_src_w,
            "roi_source_h": roi_src_h,
            "ids_ratio": self.cameras.ids_ratio,
            "ids_gain_db": self.cameras.ids_gain_db,
            "ids_exposure_us": self.cameras.ids_exposure_us,
            "ids_throughput_limit_mbps": self.cameras.ids_throughput_limit_mbps,   # no GUI: a project key
            "bg_subtract_enabled": self.settings.bg_subtract_enabled,
            "bg_subtract_sensitivity": self.settings.bg_subtract_sensitivity,
            "mog2_scale": self.processor.get_motion_scale(),
            "blur_budget_ms": self.calibration.blur_budget_ms,
            "sensitivity": self.sensitivity,
            "sensitivity_conf_seed": self._sensitivity_conf_seed,
            # Persist the calibrated anchor, not just the live macro output —
            # otherwise a save while the dial is loose ratchets the calibrated
            # varThreshold away on the next load (ROADMAP bug #8).
            "sensitivity_var_anchor": self._sensitivity_var_anchor,
            # Track S: calibration provenance (which phase set which knob + when).
            # A shared (non-profile) key — rides through the schema untouched
            # (validate_flat only clamps numerics); restored in apply below.
            "calibration_state": dict(self.calibration.calibration_state),
            # MRK-0: shooting setup the camera cannot report (shared key).
            "rig": dict(self.rig_sheet),
            # REQ-5: mirror/rotate at the source (shared keys).
            "input_mirror": self.input_transform.mirror,
            "input_rotation": self.input_transform.rotation,
        }

    # ------------------------------------------------------------------
    # #t-080: the project saves itself (runtime/autosave.py, ConfigManager.autosave)
    # ------------------------------------------------------------------
    def _autosave_flat(self) -> Dict:
        """What an automatic save (an autosave, Calibrate's own) writes: the saveable config with the values not
        confirmed yet held at what the project has -- the height guard's own height (the last height someone set
        before it: the operator, a load, a Calibrate's dancer step), an unconfirmed « Use it » and a swipe's slower
        model while its frames are watched (at the last save's values).  Ctrl+S writes them all, as always."""
        flat = self._get_saveable_config()
        saver = getattr(getattr(self, "configs", None), "autosave", None)
        base = (getattr(saver, "baseline_flat", None) or {}) if saver is not None else {}
        proc = getattr(self, "processor", None)
        owned = getattr(proc, "_height_owned_px", None)
        before = getattr(proc, "height_before_guard_px", None)
        try:
            if owned is not None and before is not None and int(flat.get("person_height_px")) == int(owned):
                flat["person_height_px"] = int(before)
        except (TypeError, ValueError):
            pass
        if self._use_it_hold is not None:
            for k in USE_IT_KEYS:
                if k in base:
                    flat[k] = base[k]
        if getattr(getattr(self, "swipe_bg", None), "watch", None) is not None:
            for k in SWIPE_WATCH_KEYS:
                if k in base:
                    flat[k] = base[k]
        return flat

    def _autosave_forget_holds(self) -> None:
        """An explicit Save wrote every live value, or a project loaded: nothing is held back any more."""
        self._use_it_hold = None
        proc = getattr(self, "processor", None)
        if proc is not None:
            proc.height_before_guard_px = None

    def _autosave_busy(self) -> Optional[str]:
        """Why an autosave waits now (None: it may go): a flow whose values are not the session's yet."""
        cal = getattr(self, "calibration", None)
        if cal is not None:
            if cal._calibrating or cal._calibrating2 or cal._snapshot is not None:
                return "a Calibrate"
            if cal.dancer_busy:
                return "the dancer step"
        m = self.models
        if (m._model_loading or m._pending_model_switch is not None or m._pending_trt_build is not None
                or getattr(m, "_setting_request", None) is not None):
            return "a model load"
        if self.configs._pending_project_switch is not None:
            return "a project switch"
        if getattr(getattr(self, "recording", None), "source_transitioning", False):
            return "a source change"
        if getattr(self, "_swipe_pending_apply", None) is not None:
            return "a swipe Apply"
        switch = getattr(self, "swipe_switch", None)
        if switch is not None and switch.busy():
            return "a model switch"
        return None

    def _autosave_command(self, command) -> None:
        """RuntimeAPI.on_executed: a command that changes a setting arms the autosave."""
        if type(command).__name__ not in NOT_A_SETTING:
            self._autosave_touch()

    def _autosave_touch(self, now: Optional[float] = None) -> None:
        saver = getattr(getattr(self, "configs", None), "autosave", None)
        if saver is not None:
            saver.touch(now)

    def _autosave_tick(self, now: Optional[float] = None) -> None:
        """Main loop, every tick (``MainLoop._tick``): the « Use it » hold, then the autosave.  Never raises."""
        saver = getattr(getattr(self, "configs", None), "autosave", None)
        if saver is None:
            return
        try:
            self._use_it_hold_tick(now)
            saver.tick(now)
        except Exception as exc:  # noqa: BLE001 - the show goes on
            if not getattr(self, "_autosave_tick_failed", False):
                self._autosave_tick_failed = True
                print(f"[Autosave] tick failed: {type(exc).__name__}: {exc}")

    def _use_it_hold_tick(self, now: Optional[float] = None) -> None:
        """#t-080: « Use it » is saved once the top bar's FPS stayed out of the red (> FPS_RED_AT, gui._fps_color)
        for USE_IT_HOLD_S of RUN with it -- STANDBY runs no detection, its FPS says nothing of the model.  A red
        second starts the count again; until then « relaunch without saving » undoes it."""
        hold = self._use_it_hold
        if hold is None or not hold.get("ran"):
            return
        now = time.monotonic() if now is None else now
        m = self.models
        if (self.system_state != SystemState.RUN or m._model_loading or not m._model_loaded
                or m.model is None):
            hold["run_t"] = hold["ok_t"] = None
            return
        if hold["run_t"] is None:
            hold["run_t"] = now
        if now - hold["run_t"] < USE_IT_RUN_WARMUP_S:
            return                            # the FPS figure still counts STANDBY's frames
        if float(getattr(self, "fps", 0.0) or 0.0) <= FPS_RED_AT:
            hold["ok_t"] = None
            return
        if hold["ok_t"] is None:
            hold["ok_t"] = now
        if now - hold["ok_t"] >= USE_IT_HOLD_S:
            self._use_it_hold = None
            say(f"[Autosave] Use it: FPS out of the red for {USE_IT_HOLD_S:.0f} s of RUN - the fitted input is saved")
            self._autosave_touch(now)

    def _apply_config_without_model(self, config: Dict):
        """Apply config settings except model/imgsz (those are handled separately during project switch)."""
        # Track S: restore calibration provenance (drives the Aim "Last
        # calibrated" line) before the value-applies; independent of them.
        # A lighting-profile switch applies only the profile bundle: shared
        # keys absent from it must be left alone (they used to be wiped here --
        # calibration_state was reset on every Show/Rehearsal switch).
        full_config = "model" in config or "camera_source" in config
        if "calibration_state" in config or full_config:
            self.calibration.calibration_state = dict(config.get("calibration_state") or {})
        # MRK-0 rig sheet: a project without one gets RIG_DEFAULTS (empty =
        # unknown; never the previous project's values -- only a blank start
        # inherits the on-camera part, ConfigManager._inherit_camera_rig).
        if "rig" in config or full_config:
            rig = config.get("rig")
            self.rig_sheet = (config_schema.sanitize_rig(rig)[0] if isinstance(rig, dict)
                              else dict(RIG_DEFAULTS))
            self._sync_rig_sheet()
        # REQ-5 input transform (shared keys; a full config without them = off).
        # Its ROI / mask are already in its transformed space: no remap.
        if "input_mirror" in config or "input_rotation" in config or full_config:
            self._set_input_transform(InputTransform.from_config(config), remap=False)
        if "support_line" in config or full_config:         # S1b (no GUI: a project key; absent = off)
            self.support_line.configure(config)
        if "ids_throughput_limit_mbps" in config or full_config:   # stall verdict §8.1 (absent = the camera's own)
            self.cameras.set_ids_throughput_limit(config.get("ids_throughput_limit_mbps"))
        # YOLO settings (except imgsz which is handled separately)
        if "confidence" in config:
            self.settings.confidence = config["confidence"]
            self._sync("slider","confidence", config["confidence"])
        if "person_height_px" in config:
            self.settings.person_height_px = config["person_height_px"]
            self.tracker.set_person_height(config["person_height_px"])
            self._sync("slider","person_height", config["person_height_px"])
        # Calibrated height ratios + MOG2 varThreshold (set by Go-Live calibration).
        if "person_height_min_ratio" in config:
            self.settings.person_height_min_ratio = float(config["person_height_min_ratio"])
        if "person_height_max_ratio" in config:
            self.settings.person_height_max_ratio = float(config["person_height_max_ratio"])
        if "mog2_var_threshold" in config:
            self.processor.set_motion_var_threshold(float(config["mog2_var_threshold"]))
            self._sensitivity_var_anchor = float(config["mog2_var_threshold"])
        # The persisted anchor (calibrated value) overrides the live macro
        # output above — older configs lack it and keep the fallback.
        if "sensitivity_var_anchor" in config:
            self._sensitivity_var_anchor = float(config["sensitivity_var_anchor"])
        # Sensitivity macro: restore the seed + dial (older configs lack them —
        # anchor on the loaded confidence at the midpoint).
        if "sensitivity_conf_seed" in config:
            self._sensitivity_conf_seed = float(config["sensitivity_conf_seed"])
        elif "confidence" in config:
            self._sensitivity_conf_seed = float(config["confidence"])
        if "sensitivity" in config:
            self.sensitivity = float(config["sensitivity"])
        elif "confidence" in config:
            self.sensitivity = 50.0
        self._sync("slider",'sensitivity', self.sensitivity)
        if "exclusion_cells" in config:
            grid = tuple(config.get("exclusion_grid") or AUTOCAL_EXCL_GRID)
            self.processor.set_exclusion(
                grid, config["exclusion_cells"],
                config.get("exclusion_manual_add") or (),
                config.get("exclusion_manual_remove") or ())
            self.roi._sync_mask_ui()
        if "yolo_imgsz" in config:
            # Just sync UI, don't trigger callback (imgsz already set)
            self._sync("combo","imgsz", str(config["yolo_imgsz"]))

        # Enhancement
        if "enhance_enabled" in config:
            self.settings.enhance_enabled = config["enhance_enabled"]
            _ds = (self.calibration.calibration_state or {}).get("dancer_step")      # X4: off by the step's choice
            self._sync("checkbox", "enhance_none_chosen", isinstance(_ds, dict) and _ds.get("enh") == "none")
            self._sync("checkbox","enhance", config["enhance_enabled"])
        if "enhance_lite" in config:
            self.settings.enhance_lite = config["enhance_lite"]
            self._sync("checkbox","enhance_lite", config["enhance_lite"])
        if "enhance_force" in config:
            self.settings.enhance_force = config["enhance_force"]
            self._sync("checkbox","enhance_force", config["enhance_force"])
        if "greyscale" in config:
            self.settings.greyscale = config["greyscale"]
            self._sync("checkbox","greyscale", config["greyscale"])
        if "brightness_threshold" in config:
            self.settings.brightness_threshold = config["brightness_threshold"]
            self._sync("slider","brightness_threshold", config["brightness_threshold"])
        if "denoise_strength" in config:
            self.settings.denoise_strength = config["denoise_strength"]
            self._sync("slider","denoise", config["denoise_strength"])
        if "clahe_clip" in config:
            self.enhancer.clahe_clip = config["clahe_clip"]
            self.enhancer._update_clahe()
            self._sync("slider","clahe", config["clahe_clip"])
        if "gamma" in config:
            self.enhancer.gamma = config["gamma"]
            self.enhancer._update_gamma_lut()
            self._sync("slider","gamma", config["gamma"])

        # Visualization
        if "show_skeleton" in config:
            self.show_skeleton = config["show_skeleton"]
            self._sync("checkbox","skeleton", config["show_skeleton"])
        if "show_keypoints" in config:
            self.show_keypoints = config["show_keypoints"]
            self._sync("checkbox","keypoints", config["show_keypoints"])
        if "show_bbox" in config:
            self.show_bbox = config["show_bbox"]
            self._sync("checkbox","bbox", config["show_bbox"])
        if "show_trails" in config:
            self.show_trails = config["show_trails"]
            self._sync("checkbox","trails", config["show_trails"])
        if "show_ids" in config:
            self.show_ids = config["show_ids"]
            self._sync("checkbox","ids", config["show_ids"])
        if "show_ball" in config:
            self.show_ball = bool(config["show_ball"])
            self._sync("checkbox","ball", self.show_ball)

        # Tracker
        if "tracker_distance" in config:
            pass  # Legacy: distance is now auto-derived from person_height_px
        # Load tracking_mode FIRST so its defaults don't clobber user settings
        if "tracking_mode" in config:
            try:
                mode = TrackingMode(config["tracking_mode"])
            except ValueError:
                mode = TrackingMode.YOLO_FIRST
            self.tracker.set_tracking_mode(mode)
            self.processor.set_tracking_mode(mode)
        # Load tracker_max_age AFTER tracking_mode so user value wins
        if "tracker_max_age" in config:
            self.tracker.max_age = config["tracker_max_age"]
            self._sync("slider","tracker_max_age", config["tracker_max_age"])
        if "tracker_smoothing" in config:
            self.tracker.smoothing_depth = config["tracker_smoothing"]
            self._sync("slider","tracker_smoothing", config["tracker_smoothing"])
        if "max_persons" in config:
            self.tracker.max_persons = int(config["max_persons"])
        # Per-scene tracker switches (bug #14 / §3a). The replay harness already
        # applies these (replay.py:241-244); the LIVE app dropped them, so a
        # project tuned for intermittent-confirm (aerial/dark) or swap-correctors
        # (sustained duo contact) never took effect at show time. Absent key =
        # the tracker's default (byte-identical), so this only changes behavior
        # for projects that explicitly set it.
        if "tracker_intermittent_confirm" in config:
            self.tracker.intermittent_confirm = bool(config["tracker_intermittent_confirm"])
        if "tracker_ghost_skeleton_age" in config:   # frozen-gate age (known-N, CONT-1)
            self.tracker.ghost_skeleton_age = int(config["tracker_ghost_skeleton_age"])
        # A5 (#t-026 ①): saved since A5, so a full project load without the key takes the code default --
        # never the previous project's value, which the next Save would now write into this project.
        if "tracker_swap_correctors" in config or full_config:
            self.tracker.swap_correctors = bool(config.get("tracker_swap_correctors", TRACKER_SWAP_CORRECTORS))
        # Per-scene crossval gates (θ_s / θ_m — the known-N tier, G4). Applied in
        # replay (replay.py:209-211) but dropped live; wire them so a known-N-tuned
        # project takes effect at show time. Absent = the ProcessingSettings default.
        if "crossval_skel_min_kpts" in config or full_config:
            self.settings.crossval_skel_min_kpts = int(config.get("crossval_skel_min_kpts",
                                                                  MOTION_CROSSVAL_CONFIDENT_MIN_KPTS))
        if "crossval_skel_min_conf" in config or full_config:
            self.settings.crossval_skel_min_conf = float(config.get("crossval_skel_min_conf",
                                                                    MOTION_CROSSVAL_CONFIDENT_MIN_CONF))
        if "crossval_motion_min_ratio" in config or full_config:
            self.settings.crossval_motion_min_ratio = float(config.get("crossval_motion_min_ratio",
                                                                       MOTION_CROSSVAL_FRAMEDIFF_MIN_RATIO))
        if "motion_sensitivity" in config:
            self.processor.set_motion_sensitivity(config["motion_sensitivity"])
            self._sync("slider","motion_sensitivity", config["motion_sensitivity"])
            # Re-seed Dial B on the loaded value and re-center it at 50.
            self._bridge_sens_seed = float(config["motion_sensitivity"])
            self.gap_bridging = 50.0
            self._sync("slider", "gap_bridging", 50.0)
        # Dancer ids (identity slots, CONT-6).  A full project load without the
        # keys gets the defaults (a project predating them -> slots ON), never
        # the previous project's values; a profile bundle leaves them alone.
        slot_kw = {}
        for key, default in (("identity_slots_enabled", IDENTITY_SLOTS_ENABLED),
                             ("max_dancers", IDENTITY_SLOTS_MAX_DANCERS),
                             ("stability", IDENTITY_SLOTS_STABILITY),
                             ("coast_s", IDENTITY_SLOTS_COAST_S),
                             ("static_ghost_guard", IDENTITY_SLOTS_STATIC_GUARD),
                             ("static_release_s", IDENTITY_SLOTS_STATIC_RELEASE_S),
                             ("slot_filter_input", IDENTITY_SLOTS_FILTER_INPUT),
                             ("smart_hold", IDENTITY_SLOTS_SMART_HOLD),
                             ("use_ir_belt", IDENTITY_SLOTS_USE_IR_BELT),
                             ("osc_send_state", OSC_SEND_STATE)):
            if key in config or full_config:
                slot_kw[key] = config.get(key, default)
        if slot_kw:
            self._cb_identity_slots(**slot_kw)
        if "camera_stall_hold" in config or full_config:     # D34 (no GUI: a project key)
            self.settings.camera_stall_hold = bool(config.get("camera_stall_hold", CAMERA_STALL_HOLD))
        if "fg_enabled" in config or full_config:
            self._cb_foreground(bool(config.get("fg_enabled", FOREGROUND_ENABLED)))
        if "marker_source" in config or full_config:         # #t-076 (project key + the 3 Live tick box)
            self._cb_marker_source(bool(config.get("marker_source", MARKER_SOURCE)))
        if "rope_source" in config or full_config:           # #t-092 (project key + the 3 Live tick box)
            self._cb_rope_source(bool(config.get("rope_source", ROPE_SOURCE)))
        if "exact_n" in config or full_config:               # #t-086 (no GUI: a project key; absent = on)
            self.settings.exact_n = bool(config.get("exact_n", IDENTITY_SLOTS_EXACT_N))
        if "reach_floor_px" in config or full_config:        # t-077 (no GUI: a project key; absent = 150, 0 = off)
            try:
                self.settings.reach_floor_px = max(0, int(config.get("reach_floor_px", TRACKER_REACH_MIN_PX)))
            except (TypeError, ValueError):
                self.settings.reach_floor_px = TRACKER_REACH_MIN_PX
        if "fg_clip_aware" in config or full_config:         # F1 (no GUI: a project key)
            self.settings.fg_clip_aware = bool(config.get("fg_clip_aware", FOREGROUND_CLIP_AWARE))
        if "swipe_collect" in config or full_config:         # P5 (no GUI: a project key)
            self.settings.swipe_collect = bool(config.get("swipe_collect", SWIPE_COLLECT))
        if "swipe_auto" in config or full_config:            # P6: absent = the default (core.swipe_auto), no mode = off
            keyed = "swipe_auto" in config
            asked = config["swipe_auto"] if keyed else swipe_auto_default()
            asked_mode = parse_swipe_mode(asked)
            if keyed and not swipe_auto_is_mode(asked):
                # the key names no mode (a hand edit; the schema's warning quotes it): off, said once -- never the
                # default, which would turn a background job on from a setting nobody could read
                self._cb_swipe_auto("off", quiet=True)
                say("[SwipeAuto] mode off - this project's setting could not be read")
                self.bus.publish(api.Toast("Automatic swipe: off - this project's setting could not be read",
                                           6.0, (255, 200, 100)))
            elif asked_mode not in swipe_auto_released():
                # not released in this build: the project's key is read as off, said once at this load
                self._cb_swipe_auto("off", quiet=True)
                say(f"[SwipeAuto] mode off - this project asks for {asked_mode}, "
                    "which is not released in this build")
                self.bus.publish(api.Toast(f"Automatic swipe: off - this project asks for "
                                           f"{swipe_auto_word(asked_mode)}, which is not released in this build",
                                           6.0, (255, 200, 100)))
            else:
                self._cb_swipe_auto(asked, quiet=True)
            if self.swipe_bg.mode != "off":                  # the project or the default turns it on: said once
                self._swipe_auto_said("from the project" if keyed else "the default")
        if full_config:
            self.swipe_bg.clear_bans()                       # a project load: failed automatic switches may retry
            self.bus.publish(api.SettingsSwipeHold(bool(self.swipe_switch.fault)))
        if full_config:
            self._load_project_plate()
        # Conditional Dial-B visibility (OPERATOR_V2 P3 / build #3): calibration
        # writes `dial_b_relevant` (drop-rate at the tuned config still leaves
        # gaps gap-bridging could address). Absent = visible (no regression);
        # False hides it on the live surface (raw slider stays in Advanced).
        # A5 (#t-026 ①): held and saved; a lighting-profile bundle without the key leaves it as it is.
        if "dial_b_relevant" in config or full_config:
            self._dial_b_relevant = bool(config.get("dial_b_relevant", True))
        self.bus.publish(api.DialBVisible(self._dial_b_relevant))

        # OSC
        if "osc_enabled" in config:
            self.osc_enabled = config["osc_enabled"]
            self.settings.osc_enabled = config["osc_enabled"]
            self._sync("checkbox","osc", config["osc_enabled"])
        if "osc_ip" in config:
            self.osc_ip = config["osc_ip"]
            self._sync("input","osc_ip", config["osc_ip"])
        if "osc_port" in config:
            self.osc_port = config["osc_port"]
            self._sync("input","osc_port", config["osc_port"])
        if self.osc_enabled and (config.get("osc_ip") or config.get("osc_port")):
            self._init_osc()

        # Preview
        if "preview_enabled" in config:
            self.preview_enabled = config["preview_enabled"]
            self._sync("checkbox","preview", config["preview_enabled"])
        if "preview_fps_cap" in config:
            self._cb_preview_cap_toggle(config["preview_fps_cap"])
            self._sync("checkbox","preview_cap", self.preview_fps_cap)
        if "input_fps_cap" in config:
            self.input_fps_cap = config["input_fps_cap"]
            self._sync("checkbox","input_fps_cap", self.input_fps_cap)
        if "preview_scale" in config:
            # Legacy config value – render scale is now auto-computed from layout.
            # Just store it; actual scale will be overridden by next layout recompute.
            pass

        if "roi_enabled" in config:
            self.settings.roi_enabled = bool(config["roi_enabled"])
        # (#12f) ROI is a SHARED setting, not per-profile.  Only re-apply the
        # rect when the config actually carries ROI data (a full project load) —
        # so a partial profile-bundle apply (profile switch) leaves ROI untouched
        # instead of re-normalizing it against possibly-stale source dims.
        # Use the frame size that was active when the config was saved so
        # that _normalize_roi_rect clamps against the correct dimensions
        # (not the current _roi_source_size which may be stale/default).
        if any(k in config for k in ("roi_x", "roi_y", "roi_w", "roi_h")):
            roi_frame_w = int(config.get("roi_source_w", self.roi.state.source_size[0]))
            roi_frame_h = int(config.get("roi_source_h", self.roi.state.source_size[1]))
            roi_x = int(config.get("roi_x", self.settings.roi_x))
            roi_y = int(config.get("roi_y", self.settings.roi_y))
            roi_w = int(config.get("roi_w", self.settings.roi_w or roi_frame_w))
            roi_h = int(config.get("roi_h", self.settings.roi_h or roi_frame_h))
            self.roi._set_roi_rect(
                roi_x,
                roi_y,
                roi_w,
                roi_h,
                frame_w=roi_frame_w,
                frame_h=roi_frame_h,
                sync_ui=False,
                request_reprocess=False,
            )
        self.roi.roi_edit_mode = False
        self.roi._sync_roi_ui()

        # IDS crop ratio
        if "ids_ratio" in config:
            ratio = max(0.5, min(2.0, float(config["ids_ratio"])))
            self.cameras._cb_ids_ratio_change(ratio)
            self._sync("slider","ids_ratio", ratio)

        # IDS gain
        if "ids_gain_db" in config:
            self.cameras._cb_ids_gain_change(config["ids_gain_db"])
            self._sync("slider","ids_gain_db", config["ids_gain_db"])

        # IDS exposure
        if "ids_exposure_us" in config:
            self.cameras._cb_ids_exposure_change(config["ids_exposure_us"])
            self._sync("slider","ids_exposure_us", self.cameras.ids_exposure_us)

        # Background subtraction
        if "bg_subtract_enabled" in config:
            self.settings.bg_subtract_enabled = config["bg_subtract_enabled"]
            self._sync("checkbox","bg_enable", config["bg_subtract_enabled"])
        if "bg_subtract_sensitivity" in config:
            self.settings.bg_subtract_sensitivity = config["bg_subtract_sensitivity"]
            self._sync("slider","bg_sensitivity", config["bg_subtract_sensitivity"])
        if "blur_budget_ms" in config:
            self.calibration.blur_budget_ms = float(config["blur_budget_ms"])
        # MOG2 scale
        if "mog2_scale" in config and self.processor.motion_detector is not None:
            self.processor.set_motion_scale(config["mog2_scale"])
            self._sync("slider","mog2_scale", config["mog2_scale"])
        # Update BG status display
        bg = self.processor.bg_subtractor
        self.bus.publish(api.BgStatus(bg.has_reference, self.settings.bg_subtract_enabled))

    # ------------------------------------------------------------------
    # GUI callbacks
    # ------------------------------------------------------------------
    def _sync(self, kind: str, name: str, value):
        """Push a control value to UI clients (no callback fired).

        Replaces the old guarded ``self.gui and self.gui.sync_*`` pushes; the
        adapter drops events while no GUI exists, preserving that guard."""
        self.bus.publish(api.ControlSync(kind, name, value))

    def _request_reprocess(self):
        """When paused, re-mark the current frame so the pipeline reruns it."""
        self.processor.invalidate_preview_cache()
        self.recorder.requeue_frame()

    def _cb_enhance_toggle(self, enabled: bool):
        self.settings.enhance_enabled = enabled
        print(f"Enhancement: {'ON' if enabled else 'OFF'}")
        self._request_reprocess()

    def _cb_enhance_lite_toggle(self, enabled: bool):
        self.settings.enhance_lite = enabled
        print(f"Enhancement Lite Mode: {'ON (gamma only)' if enabled else 'OFF (full CLAHE)'}")
        self._request_reprocess()

    def _cb_enhance_force_toggle(self, enabled: bool):
        self.settings.enhance_force = enabled
        print(f"Enhancement Force: {'ON (ignore brightness threshold)' if enabled else 'OFF (auto-bypass)'}")
        self._request_reprocess()

    def _cb_greyscale_toggle(self, enabled: bool):
        self.settings.greyscale = enabled
        print(f"Greyscale: {'ON (mono camera simulation)' if enabled else 'OFF'}")
        self._request_reprocess()

    def _cb_clahe_change(self, value: float):
        self.enhancer.clahe_clip = value
        self.enhancer._update_clahe()
        print(f"CLAHE clip: {value:.1f}")
        self._request_reprocess()

    def _cb_gamma_change(self, value: float):
        self.enhancer.gamma = value
        self.enhancer._update_gamma_lut()
        print(f"Gamma: {value:.2f}")
        self._request_reprocess()

    def _cb_brightness_threshold_change(self, value: int):
        self.settings.brightness_threshold = value
        print(f"Brightness threshold: {value}")
        self._request_reprocess()

    def _cb_denoise_change(self, value: float):
        self.settings.denoise_strength = value
        print(f"Denoise strength: {value:.2f}")
        self._request_reprocess()

    # --- Background subtraction callbacks ---
    def _cb_bg_capture(self):
        """Capture current frame as background reference."""
        frame = self._get_current_frame_for_bg()
        if frame is not None:
            # Clear any previous reference first to avoid stacking
            self.processor.bg_subtractor.clear()
            self.processor.bg_subtractor.capture_cpu(frame)
            # Auto-enable on capture
            self.settings.bg_subtract_enabled = True
            print(f"[BG] Background reference captured ({frame.shape[1]}x{frame.shape[0]}), auto-enabled")
            self._sync("checkbox", "bg_enable", True)
            self.bus.publish(api.BgStatus(True, True))
        else:
            print("[BG] No frame available for capture")

    def _cb_bg_enable_toggle(self, enabled: bool):
        self.settings.bg_subtract_enabled = enabled
        bg = self.processor.bg_subtractor
        if enabled and not bg.has_reference:
            print("[BG] Warning: enabled but no reference captured yet")
        print(f"[BG] Background subtraction: {'ON' if enabled else 'OFF'}")
        self.bus.publish(api.BgStatus(bg.has_reference, enabled))
        self._request_reprocess()

    def _cb_bg_clear(self):
        self.processor.bg_subtractor.clear()
        self.settings.bg_subtract_enabled = False
        self._sync("checkbox", "bg_enable", False)
        self.bus.publish(api.BgStatus(False, False))
        print("[BG] Background reference cleared")

    def _cb_bg_sensitivity_change(self, value: int):
        self.settings.bg_subtract_sensitivity = value
        print(f"[BG] Sensitivity: {value}")
        self._request_reprocess()

    def _get_current_frame_for_bg(self) -> 'Optional[np.ndarray]':
        """Get the current raw frame for BG capture (before any processing).
        
        Uses the last raw frame from the main loop (same frame the pipeline sees)
        to avoid mismatch from reading a separate camera buffer frame.
        Falls back to camera.read() if no stashed frame available.
        """
        # Prefer the stashed raw frame — same frame the pipeline processes
        if self._last_raw_frame is not None:
            return self._last_raw_frame.copy()
        
        # Fallback: read directly from camera
        try:
            if self._use_unified_camera and self.unified_camera is not None:
                cached = self.unified_camera.get_last_cpu_frame()
                if cached is not None:
                    return cached.copy()
                ret, frame = self.unified_camera.read()
            else:
                ret, frame = self.camera.read()
            if ret and frame is not None:
                return frame.copy()
        except Exception as e:
            print(f"[BG] Failed to get frame for capture: {e}")
        return None

    def _cb_confidence_change(self, value: float):
        # Expert override: also re-anchor the sensitivity macro on the new value.
        self.settings.confidence = value
        self._sensitivity_conf_seed = float(value)
        self.sensitivity = 50.0
        # Dial 50 means "anchor values": undo any macro-lowered varThreshold
        # so the dial position and the applied state agree (ROADMAP bug #8).
        self.processor.set_motion_var_threshold(self._sensitivity_var_anchor)
        self._sync("slider",'sensitivity', 50.0)
        # Visible re-anchor (never silent): the raw knob moved Dial A.
        self.bus.publish(api.Toast(
            f"Drops<->Ghosts dial re-anchored (conf {value:.2f})",
            3.0, (255, 200, 100)))
        print(f"Confidence: {value:.2f}")
        self._request_reprocess()

    def _cb_sensitivity_change(self, value: float):
        """Operator macro: one dial driving confidence (+var at the loose end)."""
        self.sensitivity = float(value)
        m = macro_to_settings(value, self._sensitivity_conf_seed,
                              self._sensitivity_var_anchor)
        self.settings.confidence = m["confidence"]
        self.processor.set_motion_var_threshold(m["mog2_var_threshold"])
        self._sync("slider",'confidence', m["confidence"])
        print(f"Sensitivity {value:.0f} -> confidence {m['confidence']:.2f}, "
              f"varThreshold {m['mog2_var_threshold']:.0f}")
        self._request_reprocess()

    def _reset_sensitivity_anchor(self, conf_seed: Optional[float] = None,
                                  var_anchor: Optional[float] = None):
        """Re-center the macro at 50 after a calibration set new seeds."""
        if conf_seed is not None:
            self._sensitivity_conf_seed = float(conf_seed)
        if var_anchor is not None:
            self._sensitivity_var_anchor = float(var_anchor)
        self.sensitivity = 50.0
        self._sync("slider",'sensitivity', 50.0)

    def _cb_gap_bridging_change(self, value: float):
        """Dial B 'Gap bridging' (OPERATOR_V2 §2.2): one dial -> motion_sensitivity.

        Monotonic 'fewer drops', calibrated-seeded at 50.  Keeps the Advanced raw
        motion_sensitivity knob in sync (visible)."""
        self.gap_bridging = float(value)
        m = bridge_macro_to_settings(value, self._bridge_sens_seed)
        self.processor.set_motion_sensitivity(m["motion_sensitivity"])
        self._sync("slider", "motion_sensitivity", m["motion_sensitivity"])
        print(f"Gap bridging {value:.0f} -> motion_sensitivity "
              f"{m['motion_sensitivity']:.2f}")
        self._request_reprocess()

    def _cb_motion_sensitivity_change(self, value: float):
        # Expert raw knob behind Dial B: re-anchor the gap-bridging dial at 50 on
        # the new value -- visible (toast), never silent (OPERATOR_V2 §2.2).
        self.processor.set_motion_sensitivity(value)
        self._bridge_sens_seed = float(value)
        self.gap_bridging = 50.0
        self._sync("slider", "gap_bridging", 50.0)
        self.bus.publish(api.Toast(
            "Gap-bridging dial re-anchored", 3.0, (255, 200, 100)))
        print(f"Motion bridge sensitivity: {value:.2f}")
        self._request_reprocess()

    def _cb_output_smoothing_change(self, value: int):
        """Output box-size smoothing depth L (Track X §B.2).  Output-only."""
        L = max(1, int(value))
        self.processor.set_output_smoothing(L)
        print(f"Output smoothing L = {L}")
        self._request_reprocess()

    def _cb_box_clamp_toggle(self, enabled: bool):
        """Output box-clamp toggle (Track X §B.1).  Output-only."""
        self.processor.set_box_clamp_enabled(bool(enabled))
        print(f"Box-clamp: {'ON' if enabled else 'OFF'}")
        self._request_reprocess()

    # Config key -> (GUI sync kind, GUI sync name) for the dancer-id knobs.
    _SLOT_SYNC = {
        "identity_slots_enabled": ("checkbox", "identity_slots"),
        "max_dancers": ("slider", "max_dancers"),
        "stability": ("slider", "stability"),
        "coast_s": ("slider", "coast_s"),
        "use_ir_belt": ("checkbox", "ir_belt"),
        "osc_send_state": ("checkbox", "osc_state"),
        "static_ghost_guard": ("checkbox", "static_guard"),
        "smart_hold": ("checkbox", "smart_hold"),
    }

    def _cb_intermittent_confirm(self, enabled: bool):
        """Tracker intermittent-confirm path (remote / known-N key); saved with the project."""
        self.tracker.intermittent_confirm = bool(enabled)
        print(f"Tracker: intermittent confirm {'ON' if enabled else 'OFF'}")

    def _cb_tracking_mode(self, value: str):
        """Tracker priority mode (remote).  Same order as a project load: the mode first
        (it resets min_hits / max_age), then the project's max_age is put back."""
        mode = TrackingMode(value)
        keep_age = self.tracker.max_age
        self.tracker.set_tracking_mode(mode)
        self.processor.set_tracking_mode(mode)
        self.tracker.max_age = keep_age
        print(f"Tracker: mode {mode.value} (max_age kept at {keep_age})")

    def _cb_identity_slots(self, sync: bool = True, **kw):
        """Dancer-id knobs (identity slots, CONT-6; phase 6 Live + remote API).
        Output-only: applied live, no reprocess of detection needed.

        Stable IDs are always on (Thomas, 11/12, the eve of the first show): with the
        box unticked for an hour on 11/12 the points sent jumped between 0 and 6.  A
        project saved with them off, the remote API or any caller asking for OFF is
        overruled here, the one door every dancer-id change goes through."""
        if "identity_slots_enabled" in kw:
            if not kw["identity_slots_enabled"]:
                print("Dancer ids: Stable IDs are always on - the request to turn them off is ignored")
            kw["identity_slots_enabled"] = True
        self.processor.configure_identity_slots(**kw)
        s = self.settings
        for key in kw:
            if sync and key in self._SLOT_SYNC:
                kind, name = self._SLOT_SYNC[key]
                self._sync(kind, name, getattr(s, key))
        print(f"Dancer ids: slots={'ON' if s.identity_slots_enabled else 'OFF'} "
              f"N={s.max_dancers} stability={s.stability:.2f} hold={s.coast_s:.1f}s "
              f"belt={'on' if s.use_ir_belt else 'off'} "
              f"ghost_guard={'on' if s.static_ghost_guard else 'off'} "
              f"smart_hold={'on' if s.smart_hold else 'off'} "
              f"release={s.static_release_s:.0f}s filter={s.slot_filter_input} "
              f"state_msg={'on' if s.osc_send_state else 'off'}")

    # ------------------------------------------------------------------
    # Clean plate ("background snapshot", core/foreground.py)
    # ------------------------------------------------------------------
    def _plate_dir(self) -> str:
        return os.path.join(self.configs.config_store.config_dir,
                            self.configs._current_project, "plates")

    def _plate_status_text(self) -> str:
        st = self.processor.plate_status
        det = getattr(self.processor, "_fg_detector", None)
        src = ""
        if det is not None:
            p = det.plate
            src = f" ({p.created[5:16].replace('T', ' ')}, {p.frame_size[0]}x{p.frame_size[1]})"
        return {"off": "empty wall: off",
                "none": "empty wall: none - Calibrate on the empty wall",
                "ready": "empty wall: ready" + src,
                "size": "empty wall: other camera crop - Calibrate on the empty wall" + src,
                "stale": "empty wall: scene changed - Calibrate on the empty wall" + src,
                "capturing": "empty wall: capturing..."}.get(st, st)

    def _publish_plate_status(self) -> None:
        self._sync("input", "fg_status", self._plate_status_text())

    def _load_project_plate(self) -> None:
        """The project's latest plate (plates/latest.npz), if any."""
        path = os.path.join(self._plate_dir(), "latest.npz")
        if os.path.isfile(path):
            self.settings.fg_plate_path = path
            self.processor._fg_loaded_path = None      # (re)load on the next frame
            self._resume_live_plate(path)              # A2 ②: or now, with the live plate saved with it
        else:
            self.settings.fg_plate_path = ""
            self.processor._fg_loaded_path = None
            self.processor.set_clean_plate(None)
        self._publish_plate_status()

    def _cb_marker_source(self, enabled: bool) -> None:
        """#t-076: the costume's tape as a detection source (« Markers », 3 Live; live, no reprocess).
        Turned on: the readiness counters restart."""
        was = bool(self.settings.marker_source)
        self.settings.marker_source = bool(enabled)
        if enabled and not was:
            self.processor.reset_marker_stats()
        self._sync("checkbox", "markers", self.settings.marker_source)
        print(f"Markers (costume tape): {'ON' if enabled else 'OFF'}")

    def _cb_rope_source(self, enabled: bool) -> None:
        """#t-092: the ropes as a co-detector of the output (« Ropes », 3 Live; live, no reprocess).  Turned on:
        a source a failure stopped is tried again."""
        was = bool(getattr(self.settings, "rope_source", False))
        self.settings.rope_source = bool(enabled)
        if enabled and not was:
            self.processor.reset_rope_stats()
        self._sync("checkbox", "ropes", self.settings.rope_source)
        self._sync("input", "ropes_status", "ropes: " + str(getattr(self.processor, "rope_status", "off")))
        print(f"Ropes (co-detector): {'ON' if enabled else 'OFF'}")

    def _cb_foreground(self, enabled: bool) -> None:
        self.settings.fg_enabled = bool(enabled)
        self._sync("checkbox", "foreground", self.settings.fg_enabled)
        print(f"Foreground (empty-wall snapshot): {'ON' if enabled else 'OFF'}")
        self._publish_plate_status()

    def _cb_capture_plate(self, frames: int = PLATE_CAPTURE_FRAMES, source: str = "button") -> None:
        """Record the empty wall as the clean plate; saved as plates/plate_<stamp>.npz and
        plates/latest.npz (loaded with the project)."""
        plate_dir = self._plate_dir()

        def stamp_camera(plate):
            # X6 ②: the camera it was taken at, so a later exposure / gain / crop is refused, not scaled -- read as
            # its capture ends: in ``done`` below, or by Calibrate's hold (A6 ②) that keeps ``done`` until Save
            exp, gain = self.cameras.exposure_gain_now()
            s = self.settings
            plate.camera = {"exposure_us": exp, "gain_db": gain, "crop": list(plate.frame_size),
                            "roi": ([int(s.roi_x), int(s.roi_y), int(s.roi_w), int(s.roi_h)]
                                    if s.roi_enabled else None)}

        def done(plate, error):
            if plate is None:
                print(f"[Foreground] plate capture failed: {error}")
                self.bus.publish(api.Toast(f"Empty-wall capture failed: {error}",
                                           duration=5.0, color=(255, 120, 90)))
                self._publish_plate_status()
                return
            stamp = time.strftime("%Y%m%d_%H%M%S")
            plate.source = f"{source}:{self.configs._current_project}"
            if not plate.camera:                       # its capture ended just now: nothing held this writer
                stamp_camera(plate)
            try:
                path = plate.save(os.path.join(plate_dir, f"plate_{stamp}.npz"))
                latest = plate.save(os.path.join(plate_dir, "latest.npz"))
                self.settings.fg_plate_path = str(latest)
                self.processor._fg_loaded_path = str(latest)   # already installed
                print(f"[Foreground] empty wall captured ({source}): {path} "
                      f"({plate.frame_size[0]}x{plate.frame_size[1]}, noise {plate.sigma:.2f} DN)")
                self.bus.publish(api.Toast("Empty wall captured (dancer-id evidence ready)",
                                           duration=3.0, color=(120, 220, 120)))
            except Exception as exc:  # noqa: BLE001
                print(f"[Foreground] plate not saved ({type(exc).__name__}: {exc})")
            self._publish_plate_status()

        done.stamp_camera = stamp_camera               # X6 follow-up: for the hold (runtime/calibration_flows.py)
        self.processor.start_plate_capture(int(frames), done)
        print(f"[Foreground] capturing the empty wall ({frames} frames, {source})")
        self.bus.publish(api.Toast("Capturing the empty wall (2 s): keep the wall empty",
                                   duration=2.5, color=(255, 200, 100)))
        self._publish_plate_status()

    def _resume_live_plate(self, latest: str) -> bool:
        """A2 ②: when the minute-save's plates/live.npz holds the snapshot ``latest`` with its live copy,
        install it now, live plate included, so a relaunch during the show comes back with the foreground it
        had.  The per-frame refusals still apply: another exposure, gain (X6 ③) or crop."""
        from core.foreground import LIVE_PLATE_FILE, resumable_live_plate, resume_live
        live_path = os.path.join(os.path.dirname(latest), LIVE_PLATE_FILE)
        plate = resumable_live_plate(live_path, latest)
        if plate is None:
            return False
        self.processor.set_clean_plate(plate)
        resume_live(self.processor._fg_detector, plate)
        self.settings.fg_plate_path = live_path
        self.processor._fg_loaded_path = live_path     # installed: no reload on the next frame
        print(f"[Foreground] live plate resumed ({self.configs._current_project}): {live_path} "
              f"(empty wall taken {plate.created}, live plate saved {plate.live_saved})")
        return True

    def _save_live_plate(self, wait: bool = False) -> Optional[str]:
        """A2 ②: the plate in use, live copy included, written to live.npz beside the file it was loaded
        from (so a plate never crosses projects), by one writer thread -- the loop only copies the
        quarter-size live plate and queues the write -- or in this one with ``wait`` (at quit).  Nothing is
        written without a plate installed from that file, during a capture, on an invalid or refused plate,
        while a recording plays (the live plate follows the camera), or when the live plate has not moved
        since the last save.  The path, else None."""
        from core.foreground import LIVE_PLATE_FILE, live_plate_of
        proc = self.processor
        det = getattr(proc, "_fg_detector", None)
        src = self.settings.fg_plate_path or ""
        if (det is None or not src or getattr(proc, "_fg_loaded_path", None) != src
                or getattr(proc, "_plate_capture", None) is not None or getattr(proc, "_plate_invalid", None)
                or getattr(proc, "plate_refusal", None) or getattr(self.recorder, "is_playing", False)):
            return None
        last = getattr(self, "_live_plate_last", None)      # (snapshot object, live array) last written
        if last is not None and last[0] is det.plate and np.array_equal(last[1], det._live):
            return None
        writer = getattr(self, "_live_plate_writer", None)  # the Future of the last write
        if writer is not None and not writer.done():
            if not wait:
                return None                                  # the last write still runs: next minute
            writer.result()
        plate = live_plate_of(det)
        path = os.path.join(os.path.dirname(src), LIVE_PLATE_FILE)
        self._live_plate_last = (det.plate, plate.live)

        def write():
            try:
                plate.save(path, compress=False)             # ~2 ms of CPU, not ~75: no load on the loop
            except Exception as exc:  # noqa: BLE001 - never the show's problem; retried next minute
                self._live_plate_last = None
                print(f"[Foreground] live plate not saved ({type(exc).__name__}: {exc})")

        if wait:
            write()
        else:                                                # one thread for the session: no start per save
            pool = getattr(self, "_live_plate_pool", None)
            if pool is None:
                from concurrent.futures import ThreadPoolExecutor
                pool = self._live_plate_pool = ThreadPoolExecutor(1, thread_name_prefix="LivePlateSave")
            self._live_plate_writer = pool.submit(write)
        return path

    def _cb_imgsz_change(self, value: int):
        new_imgsz = int(value)
        old_imgsz = self.settings.imgsz
        
        if new_imgsz == old_imgsz:
            return
        
        self.settings.imgsz = new_imgsz
        self.models.model_manager.set_imgsz(new_imgsz)

        max_cam_dim = max(self.camera.state.width, self.camera.state.height)
        if new_imgsz > max_cam_dim:
            print(f"⚠️  YOLO imgsz {new_imgsz} > camera {max_cam_dim}px - may reduce accuracy (padding)")
        else:
            print(f"YOLO imgsz: {new_imgsz}")
        
        # If TRT is enabled, we need to reload the model because engines are imgsz-specific
        if self.models.model_manager.is_using_tensorrt():
            base_name = self.models.current_model_name
            
            # Check if engine exists for new imgsz
            if self.models.model_manager.engine_exists(base_name):
                # Engine exists, reload with TRT
                print(f"TRT engine exists for {base_name}@{new_imgsz}, reloading...")
                self.models._pending_trt_switch = True
                self.models._pending_model_switch = base_name
                # Block processing until model is reloaded to prevent imgsz mismatch
                self.models._model_loading = True
                self.models._model_loaded = False
            else:
                # No engine for new imgsz - fall back to PyTorch (don't prompt, just switch)
                print(f"No TRT engine for {base_name}@{new_imgsz}, falling back to PyTorch")
                self.bus.publish(api.TrtCheckbox(False))
                self.models._pending_trt_switch = False
                self.models._pending_model_switch = base_name
                # Block processing until model is reloaded to prevent imgsz mismatch
                self.models._model_loading = True
                self.models._model_loaded = False
                self.bus.publish(api.Toast(
                    f"No TRT engine for {new_imgsz}px — running PyTorch (slower). "
                    f"Build the {new_imgsz}px engine or pick an imgsz that has one.",
                    5.0, (255, 200, 100)))

    def _cb_person_height_change(self, value: int):
        proc = getattr(self, "processor", None)
        if proc is not None:              # #t-080: the operator's height -- never held back as the guard's
            proc.height_before_guard_px = None
        self.settings.person_height_px = int(value)
        self.tracker.set_person_height(int(value))
        self._request_reprocess()

    def _cb_height_proposal(self, use: bool, value: int = 0):
        """#t-082: the height guard's band -- « Use N px » sets the height as the operator does (saved by the autosave;
        refused when that proposal went a moment before the press), « Ignore » puts it away and mutes its size."""
        proc = getattr(self, "processor", None)
        if proc is None or not hasattr(proc, "use_height_proposal"):
            return
        if not use:
            p = proc.ignore_height_proposal()
            if p is not None:
                from core.config import HEIGHT_PROPOSAL_MUTE_S
                self.bus.publish(api.Toast(f"Person height stays {int(self.settings.person_height_px)} px - "
                                           f"{p.value} px ignored for {HEIGHT_PROPOSAL_MUTE_S / 60:.0f} min",
                                           4.0, (160, 200, 255)))
            return
        p = proc.use_height_proposal(int(value))
        if p is None:
            self.bus.publish(api.Toast("Person height: that proposal is gone - nothing changed", 4.0))
            return
        self._cb_person_height_change(p.value)          # the operator's height: tracker, reprocess, never held back
        self._sync("slider", "person_height", p.value)
        self.bus.publish(api.Toast(f"Person height {p.old} -> {p.value} px (your choice)", 5.0, (160, 200, 255)))

    def _cb_visualization_toggle(self, name: str, enabled: bool):
        if name == "skeleton":
            self.show_skeleton = enabled
        elif name == "keypoints":
            self.show_keypoints = enabled
        elif name == "bbox":
            self.show_bbox = enabled
        elif name == "trails":
            self.show_trails = enabled
        elif name == "ids":
            self.show_ids = enabled
        elif name == "ball":
            self.show_ball = enabled
        print(f"{name.capitalize()}: {'ON' if enabled else 'OFF'}")

    def _cb_tracker_age_change(self, value: int):
        self.tracker.max_age = value
        print(f"Tracker max age: {value} frames")

    def _cb_mog2_scale_change(self, value: float):
        if self.processor.motion_detector is not None:
            self.processor.set_motion_scale(value)
            print(f"MOG2 scale: {value:.2f} ({int(1920*value)}x{int(1080*value)})")

    def _cb_tracker_reset(self):
        self.tracker.reset()
        self.processor.reset_output()   # identity slots restart with the tracker
        # Reset MOG2 background model so it re-learns the scene
        if hasattr(self.processor, 'motion_detector') and self.processor.motion_detector is not None:
            self.processor.reset_motion_detectors()
        self.tracker.logger.log_settings(self._get_saveable_config())
        if self.osc:
            self.osc.send_clear()
        print("Tracker reset")

    def _cb_project_start_clean(self):
        """A project switch (A2, #t-023 follow-up): the new project starts as a restart does --
        the tracker and the identity slots reset (the Reset button's path, OSC clear included)
        and the camera is not live (D34): the switch's silence is never bridged as a stall.
        The same step starts a camera source switch (another view) and Start blank / New project."""
        stop = getattr(getattr(self, "calibration", None), "dancer_stop", None)   # X4: a dancer step ends first
        if callable(stop):
            stop("stopped by a change of camera or project")
        self._cb_tracker_reset()
        self.processor.camera_not_live()

    def _camera_preview_geometry(self, width: int, height: int):
        """Preview geometry + GUI layout follow-up after a camera (re)open."""
        self.preview.width = int(width * self.preview.render_scale)
        self.preview.height = int(height * self.preview.render_scale)
        if self.processor:
            self.processor.set_preview_size(self.preview.width, self.preview.height)
        self.bus.publish(api.CameraDimensions(width, height))
        self._pending_preview_resize = True

    def _repush_preview_size(self):
        """Re-push the current preview size to the processor (IDS ratio change)."""
        if self.processor:
            self.processor.set_preview_size(self.preview.width, self.preview.height)

    def _restore_playback_dims(self):
        """Re-apply playback preview dimensions after a camera reopen (model load)."""
        if self.recorder.is_playing:
            self.recording._apply_playback_dimensions()

    def _on_playback_restart(self):
        """Playback loop/restart rollover: reset frame counter + tracker (main thread)."""
        self._total_frame_count = 0
        self._cb_tracker_reset()

    def _cb_report_issue_request(self):
        """Build the current playback context for issue reporting."""
        if not self.recorder.is_playing:
            self.bus.publish(api.Toast(
                "Issue reporting is available during playback only",
                2.5, (255, 180, 120)))
            return None

        self.tracker.logger.flush()
        return {
            "project": self.configs._current_project,
            "slot": self.recorder.status.current_slot,
            "frame": self.recorder.status.playback_frame,
            "playback_total": self.recorder.status.playback_total,
            "playback_fps": self.recorder.status.playback_fps,
            "playback_speed": self.recorder._playback_speed,
            "playback_path": self.recorder.playback_path,
            "model": self.models.current_model_name,
            "imgsz": self.settings.imgsz,
            "tracker_max_age": self.tracker.max_age,
            "person_height_px": self.settings.person_height_px,
            "system_state": self.system_state.name,
            "active_dancer_ids": sorted([t.track_id for t in self.last_tracked]),
        }

    def _cb_issue_submit(self, context: Dict, issue_type: str, note: str):
        """Persist a structured review issue for the current playback frame.

        issue_type contains comma-separated selected dancer IDs (e.g. "D1,D3")
        or empty string if none selected.

        When a session directory is active, issues are written there;
        otherwise falls back to the legacy ``review_issues/`` folder.
        """
        session_dir = self.tracker.logger.session_dir
        if session_dir:
            issue_dir = os.path.join(session_dir, "issues")
        else:
            issue_dir = os.path.join(
                self.configs.config_store.config_dir,
                self.configs._current_project,
                "review_issues",
            )
        os.makedirs(issue_dir, exist_ok=True)

        self.tracker.logger.flush()
        frame_num = int(context.get("frame", 0))
        slot_num = int(context.get("slot", 0))
        timestamp = time.strftime("%Y%m%d_%H%M%S")
        slug = f"{timestamp}_slot{slot_num}_f{frame_num:05d}_{issue_type}"
        json_path = os.path.join(issue_dir, f"{slug}.json")
        png_path = os.path.join(issue_dir, f"{slug}.png")
        summary_path = os.path.join(issue_dir, "issues.jsonl")

        payload = {
            "created_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "issue_type": issue_type,
            "note": note.strip(),
            "dancer_labels": context.get("dancer_labels", {}),
            "context": context,
            "tracker_events": self.tracker.logger.get_events_around_frame(frame_num, window=30),
            "config_snapshot": self._get_saveable_config(),
            "tracked_ids": [track.track_id for track in self.last_tracked],
        }

        if self._last_review_frame is not None:
            try:
                cv2.imwrite(png_path, self._last_review_frame)
                payload["snapshot_path"] = png_path
            except Exception:
                payload["snapshot_path"] = None
        else:
            payload["snapshot_path"] = None

        with open(json_path, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, indent=2, default=_json_default)

        summary = {
            "created_at": payload["created_at"],
            "issue_type": issue_type,
            "dancer_labels": payload["dancer_labels"],
            "frame": frame_num,
            "slot": slot_num,
            "project": self.configs._current_project,
            "note": payload["note"],
            "json_path": json_path,
            "snapshot_path": payload["snapshot_path"],
        }
        with open(summary_path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(summary, default=_json_default) + "\n")

        print(f"[Review] Saved issue report: {json_path}")
        self.bus.publish(api.Toast(
            f"Issue saved: slot {slot_num} frame {frame_num}",
            3.0, (120, 220, 140)))

    def _cb_osc_toggle(self, enabled: bool):
        self.osc_enabled = enabled
        self.settings.osc_enabled = enabled
        if enabled and not self.osc:
            self._init_osc()
        print(f"OSC: {'ON' if enabled else 'OFF'}")

    def _cb_osc_config(self, ip: str, port: int):
        if ip != self.osc_ip or port != self.osc_port:
            self.osc_ip = ip
            self.osc_port = port
            if self.osc_enabled:
                self._init_osc()
            print(f"OSC target: {ip}:{port}")

    def _cb_issue_dialog_closed(self):
        """Refresh playback controls after the review dialog closes."""
        self.recording._update_recording_ui()

    def _cb_quit(self):
        self.swipe.cancel()          # P5: stop a running settings swipe ...
        self.swipe.join(2.0)         # ... and let it drop its engine before the process tears CUDA down
        self.swipe_bg.stop(8.0)      # P6: the background swipe's looker (a load in progress ends, its engine goes) ...
        self.swipe_switch.stop(8.0)  # ... and the seamless switch's worker: a load in progress ends, what it holds goes
        self.tracker.logger.close()  # Phase 0: flush and close tracking log
        self.running = False
        self.recorder.close()

    def _cb_preview_toggle(self, enabled: bool):
        self.preview_enabled = enabled
        if enabled:
            print("Preview: ON (video pushed to GUI)")
            self.bus.publish(api.Toast("Preview ON", 2.0, (120, 220, 140)))
        else:
            print("Preview: OFF (no video output - measure raw FPS)")
            if self.bus.ui_ready:
                placeholder = np.zeros((max(1, self.preview.height),
                                        max(1, self.preview.width), 3),
                                       dtype=np.uint8)
                cv2.putText(
                    placeholder,
                    "PREVIEW OFF",
                    (max(20, self.preview.width // 8), max(40, self.preview.height // 2)),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    max(0.8, self.preview.width / 900.0),
                    (0, 200, 255),
                    2,
                    cv2.LINE_AA,
                )
                cv2.putText(
                    placeholder,
                    "Playback continues, but frames are not displayed.",
                    (max(20, self.preview.width // 10), min(self.preview.height - 30, self.preview.height // 2 + 40)),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    max(0.45, self.preview.width / 1600.0),
                    (180, 180, 180),
                    1,
                    cv2.LINE_AA,
                )
                self.bus.publish(api.PreviewFrame(placeholder))
                self.bus.publish(api.Toast(
                    "Preview OFF: playback keeps running but the image will not update",
                    3.5, (255, 200, 120)))

    def _cb_input_fps_cap_toggle(self, enabled: bool):
        self.input_fps_cap = enabled
        if enabled:
            print("Input FPS cap: ON (20 FPS limit)")
        else:
            print("Input FPS cap: OFF (uncapped)")

    def _cb_preview_cap_toggle(self, enabled: bool):
        self.preview_fps_cap = enabled
        # Sync to GPU pipeline if active
        if self.processor:
            self.processor.set_preview_fps_cap(
                PREVIEW_CAPPED_FPS if enabled else PREVIEW_MAX_FPS)
            # Also halve preview resolution when capped to reduce GPU→CPU transfer
            self._sync_preview_size_to_gpu()
        if enabled:
            print(f"Preview FPS cap: ON ({PREVIEW_CAPPED_FPS:.0f} FPS limit, 0.5x preview)")
        else:
            print(f"Preview FPS cap: OFF ({PREVIEW_MAX_FPS:.0f} FPS default, full preview)")

    def _apply_preview_scale(self, value: float, force: bool = False):
        value = max(0.05, min(1.0, float(value)))
        if not force and abs(value - self.preview.render_scale) < 1e-3:
            return
        self.preview.render_scale = value
        cam_w = self.camera.state.width if self.camera.state.width > 0 else CAMERA_WIDTH
        cam_h = self.camera.state.height if self.camera.state.height > 0 else CAMERA_HEIGHT
        self.preview.width = int(cam_w * self.preview.render_scale)
        self.preview.height = int(cam_h * self.preview.render_scale)
        self._pending_preview_resize = True
        # Sync to GPU pipeline if active (exact dimensions for GPU resize)
        self._sync_preview_size_to_gpu()
        print(
            f"Preview render scale set: {self.preview.render_scale:.2f}x -> tex {self.preview.width}x{self.preview.height} (will resize)"
        )

    def _sync_preview_size_to_gpu(self):
        """Send preview dimensions to GPU pipeline, halved when cap is on."""
        if not self.processor:
            return
        w, h = self.preview.width, self.preview.height
        if self.preview_fps_cap:
            w = max(1, w // 2)
            h = max(1, h // 2)
        self.processor.set_preview_size(w, h)

    def _cb_preview_scale_change(self, value: float):
        # Manual slider removed; kept for backward compat with configs
        pass

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _cb_system_state_change(self, state, old_state):
        """GUI system-state transitions; readiness check on entering RUN."""
        if state != old_state:
            self.swipe_bg.state_changed()   # P6: out of RUN its second model loads once the app has sat there
        if (OPS_READINESS_ENABLED and state == SystemState.RUN
                and old_state != SystemState.RUN):
            threading.Thread(target=self._run_readiness_check,
                             name="OpsReadiness", daemon=True).start()

    def _build_readiness_report(self):
        """Run the Go-Live readiness checks (~0.3 s) and return the report.

        Best-effort hardware/probe reads (the risky ones guard themselves);
        a bad result is a CheckResult, not an exception.  Shared by the Go-Live
        path and the phase-⑤ on-demand check.  May raise on an unexpected
        attribute error — callers wrap it so readiness never disturbs RUN."""
        results = []
        ids_frames = ids_dropped = 0
        try:
            if self._use_unified_camera and self.unified_camera is not None:
                ids_frames, ids_dropped = self.unified_camera.get_ids_counters()
        except Exception:
            pass
        link = None                     # the link throughput limit in force (stall verdict §8.1)
        try:
            if self._use_unified_camera and self.unified_camera is not None:
                link = self.unified_camera.get_throughput_limit()
        except Exception:
            pass
        results.append(check_camera(
            is_open=self.camera.state.is_open,
            reconnecting=self.cameras._camera_reconnecting,
            source=str(self.camera.state.source),
            fps=self.fps, min_fps=OPS_MIN_SHOW_FPS,
            ids_frames=ids_frames, ids_dropped=ids_dropped, link=link))
        try:
            engine_present = self.models.model_manager.engine_exists(
                self.models.current_model_name)
            # #t-070: the engine that runs, static or dynamic (« ..._dyn.engine (dynamic, 1792x992) »)
            engine_name = self.models.model_manager.engine_label(self.models.current_model_name)
        except Exception:
            engine_present, engine_name = None, ""
        results.append(check_tensorrt(
            trt_requested=bool(self.models._trt_requested),
            trt_active=self.models.model_manager.is_using_tensorrt(),
            fallback_reason=self.models.model_manager.get_tensorrt_fallback_reason(),
            gpu_fallback_reason=self.processor.gpu_fallback_reason or "",
            engine_present=engine_present, engine_name=engine_name))
        try:
            roi_w, roi_h = self.roi.state.stored_roi()[2:4]
        except Exception:
            roi_w = roi_h = 0
        results.append(check_input_shape(
            requested=self.models.model_manager.shape,
            running=self.settings.yolo_shape, imgsz=self.settings.imgsz,
            fallback_reason=self.models.model_manager.rect_fallback_reason,
            roi_w=roi_w, roi_h=roi_h, offer=self._fit_offer()))     # #t-093: the size « Use it » offers, or none
        results.append(check_osc(
            enabled=self.osc_enabled, ip=self.osc_ip, port=self.osc_port,
            timeout_s=OPS_OSC_PROBE_TIMEOUT_S))
        saved_at = None
        try:
            latest = self.configs.config_store.latest_for_project(self.configs._current_project)
            if latest:
                saved_at = datetime.fromtimestamp(
                    os.path.getmtime(latest)).isoformat()
        except Exception:
            pass
        try:
            mask_cells = len(self.processor.get_exclusion()[1])
        except Exception:
            mask_cells = None
        results.append(check_calibration(
            saved_at_iso=saved_at, active_profile=self.configs._active_profile,
            warn_age_h=OPS_CALIB_AGE_WARN_H, mask_cells=mask_cells))
        results.append(check_empty_wall(status=str(self.processor.plate_status),
                                        detail=self._plate_status_text(),
                                        light_ratio=getattr(self, "_light_ratio", None)))
        if self.settings.marker_source:                # #t-076: a row only while the key is on
            from core.ops_monitor import check_markers
            results.append(check_markers(seen_frames=int(self.processor.marker_seen_frames),
                                         points_frames=int(self.processor.marker_points_frames),
                                         failed=(str(getattr(self.processor, "marker_error", "") or "error")
                                                 if getattr(self.processor, "marker_failed", False) else "")))
        try:
            _roi_w, _roi_h = self.roi.state.stored_roi()[2:4]
        except Exception:
            _roi_w = _roi_h = 0
        _measured, _lb, _age = self._dancer_step_measure(_roi_w, _roi_h)   # X4: ok once the dancer step measured her
        results.append(check_dancer_size(measured=_measured, lb_scale=_lb,
                                         imgsz=int(self.settings.imgsz), max_age_s=_age,
                                         not_measured="not measured - the dancer step: one dancer on the wall, "
                                                      "2 Calibrate > A DANCER, 10 s",
                                         shape=self.settings.yolo_shape, roi_w=_roi_w, roi_h=_roi_h,
                                         fitted=self._fit_readiness_tip(_measured, _lb)))   # #t-070 F2b
        try:
            row = self._swipe_readiness_row()
            if row is not None:                 # advice, not a condition: usually no row at all
                results.append(row)
            row = self._swipe_resident_row()
            if row is not None:                 # information: what the automatic swipe holds on the GPU
                results.append(row)
        except Exception as e:  # noqa: BLE001 - one row must not sink the report
            print(f"[Readiness] swipe row failed: {e}")
        results.append(check_disk(
            recordings_dir=self.recorder.recordings_dir,
            warn_free_gb=OPS_DISK_WARN_FREE_GB,
            fail_free_gb=OPS_DISK_FAIL_FREE_GB))
        results.extend(self._readiness_setup_rows())   # H3 (#t-026 ④): enhancement, ROI, plate exposure
        try:                                           # A5 (#t-026 ③): the project against the validated recipe
            from core.ops_monitor import check_recipe
            live = self._get_saveable_config()
            devs = config_schema.recipe_deviations(live)
            results.append(check_recipe(deviations=devs, line=config_schema.recipe_line(devs),
                                        project=str(self.configs._current_project or "")))
        except Exception as e:  # noqa: BLE001 - one row never breaks the report
            from core.ops_monitor import CheckResult
            results.append(CheckResult("recipe", "skip", f"not checked ({type(e).__name__}: {e})"))
        self._reference_readiness(results)             # H4 (#t-063): the plate against the camera; provenance
        from core.ops_monitor import CheckResult, check_wall_light   # X2 (#t-054): the empty wall's light
        try:
            _det, _s = getattr(self.processor, "_fg_detector", None), self.settings
            _now = None                                       # H2: the live camera's picture now (« no light »)
            if self.camera.state.is_open and not self.recorder.is_playing:
                _cam = getattr(self, "unified_camera", None)
                _now = _cam.get_last_cpu_frame() if _cam is not None and getattr(_cam, "is_open", False) else None
                _now = _now if _now is not None else getattr(self, "_last_raw_frame", None)
            results.append(check_wall_light(
                plate=_det.plate if _det is not None else None,
                roi=((_s.roi_x, _s.roi_y, _s.roi_w, _s.roi_h)
                     if _s.roi_enabled and _s.roi_w > 0 and _s.roi_h > 0 else None),
                plate_status=str(self.processor.plate_status), frame=_now))
        except Exception as e:  # noqa: BLE001 - one row never breaks the report
            results.append(CheckResult("wall light", "skip", f"not judged ({type(e).__name__}: {e})"))
        results.append(check_gpu_temp(gpu_stats=get_gpu_stats(),
                                      warn_c=int(self._health.gpu_temp_c)))
        return ReadinessReport(results)

    def _run_readiness_check(self, why: str = "entering RUN"):
        """Best-effort Go-Live readiness line (~0.3 s, off the main loop).

        Prints a [Readiness] block + one toast. NEVER prevents RUN.
        """
        try:
            report = self._build_readiness_report()
            msg, color = report.toast_summary()
            self.bus.publish(api.Toast(msg, 6.0, color))
            say(report.console_block(
                f"({why + ', ' if why else ''}project={self.configs._current_project}, "
                f"profile={self.configs._active_profile}) "))
        except Exception as e:  # noqa: BLE001 - never disturb Go-Live
            print(f"[Readiness] check failed: {e}")

    def _cb_check_readiness(self, why: str = ""):
        """Phase-⑤ on-demand readiness: run checks, render rows, toast.  H3: also by itself, at start and
        after each Calibrate (``_readiness_auto_tick``; ``why`` names the cause in the log).

        Runs synchronously on the command/main-loop thread (the DPG-safe seam,
        ~0.3 s incl. the OSC probe) so the rows render without a cross-thread
        DPG mutation.  Never raises out -- readiness must not disturb the app."""
        try:
            report = self._build_readiness_report()
        except Exception as e:  # noqa: BLE001
            print(f"[Readiness] check failed: {e}")
            self.bus.publish(api.ReadinessResult(
                [{"name": "readiness", "status": "fail",
                  "detail": f"check error: {e}"}]))
            return
        rows = [{"name": r.name, "status": r.status, "detail": r.detail}
                for r in report.results]
        self.bus.publish(api.ReadinessResult(rows))
        msg, color = report.toast_summary()
        self.bus.publish(api.Toast(msg, 5.0, color))
        # after the rows: a console that cannot print a character (cp1252) must not hide them
        try:
            say(report.console_block(
                f"({why + ', ' if why else ''}project={self.configs._current_project}, "
                f"profile={self.configs._active_profile}) "))
        except Exception as e:  # noqa: BLE001
            print(f"[Readiness] console print failed: {type(e).__name__}")

    # --- H3 (#t-026 ④): readiness by itself, at start and after each Calibrate ---------------------
    def _readiness_auto(self):
        """The ReadinessAuto of this session (core/ops_monitor.py), made on first use."""
        auto = getattr(self, "_readiness_auto_state", None)
        if auto is None:
            from core.ops_monitor import ReadinessAuto
            auto = self._readiness_auto_state = ReadinessAuto()
        return auto

    def _readiness_calibrate_ended(self) -> None:
        """A Calibrate showed its result card (the scene pass, or the dancers' Apply): a report is due once
        nothing is busy."""
        self._readiness_auto().calibrate_ended()

    def _readiness_note_toast(self, event) -> None:
        """Bus subscriber: until when a toast is on screen, so an automatic report waits for it to go (the
        GUI shows one toast at a time: « Previous session crashed » must not be covered after 3 s)."""
        if isinstance(event, api.Toast):
            self._readiness_toast_until = time.monotonic() + float(event.duration or 0.0)

    def _readiness_auto_tick(self, now: Optional[float] = None) -> None:
        """Every main-loop tick (runtime/main_loop.py ``_tick``): the readiness report -- rows in the 2 Calibrate
        panel, the [Readiness] log block, the toast -- runs by itself once at start (the project loaded, the
        camera given its chance) and once after each Calibrate, never while a Calibrate runs
        (ReadinessAuto).  On this thread, as the button's (the DPG-safe seam).  It reads the state and never
        sets RUN/STANDBY (A4: one writer).  Never raises: readiness must not disturb the loop."""
        try:
            t = time.monotonic() if now is None else float(now)
            cal, models, proc = self.calibration, self.models, self.processor
            calibrating = bool(getattr(cal, "_calibrating", False))
            busy = (bool(getattr(cal, "_calibrating2", False))
                    or getattr(proc, "_plate_capture", None) is not None
                    or bool(getattr(cal, "dancer_busy", False)))    # X4: the dancer step, or its card open
            ready = (bool(self.bus.ui_ready) and bool(models._model_loaded) and not models._model_loading
                     and getattr(self.configs, "_pending_project_switch", None) is None)
            flowing = bool((self.camera.state.is_open and not self.cameras._camera_reconnecting)
                           or self.recorder.is_playing)
            quiet = t >= float(getattr(self, "_readiness_toast_until", 0.0) or 0.0)
            why = self._readiness_auto().poll(t, ready=ready, busy=busy, calibrating=calibrating,
                                              flowing=flowing, quiet=quiet)
        except Exception as e:  # noqa: BLE001 - never the loop's problem
            if not getattr(self, "_readiness_auto_failed", False):
                self._readiness_auto_failed = True
                print(f"[Readiness] automatic check off ({type(e).__name__}: {e})")
            return
        if why:
            print(f"[Readiness] automatic check: {why}")
            self._cb_check_readiness(why=why)

    # --- #t-050 ②: the band -- the dancers' height at the network, live, on the Live panel ------------------
    def _dancer_band_tick(self, now: Optional[float] = None) -> None:
        """Every main-loop tick (runtime/main_loop.py, beside the readiness tick): each newly processed frame feeds
        the band (core/dancer_step.py ``DancerBand``: the boxes and the foreground groups, no keypoint gate); once
        a second its state goes to the Live panel (api.DancerBand) when it changed.  It reads, never sets
        anything, and never raises."""
        try:
            from core.dancer_step import DancerBand, larger_input, observe
            from core.dancer_step import BandState, plate_cause      # X4h
            from core import reference_watch as rw
            proc, s = self.processor, self.settings
            band = getattr(self, "_dancer_band", None)
            if band is None:
                band = self._dancer_band = DancerBand()
            t = time.monotonic() if now is None else float(now)
            cause = plate_cause(proc, rw.watch_of(self))   # X4h: the empty-wall picture is not this view: no height
            boxes = getattr(proc, "last_raw_boxes", None)
            if boxes is not None and boxes is not getattr(self, "_dancer_band_boxes", None):
                self._dancer_band_boxes = boxes
                band.feed(t, observe(list(boxes), getattr(proc, "last_fg", None), conf=float(s.confidence),
                                     lb_scale=float(getattr(proc, "last_lb_scale", 0.0) or 0.0)))
            if cause is not None:                          # X4h: nothing measured against it is kept
                band.reset()
            if t - float(getattr(self, "_dancer_band_at", -1e9)) < 1.0:
                return
            self._dancer_band_at = t
            shape = s.yolo_shape
            where = f"{int(shape[0])}x{int(shape[1])}" if shape else f"{int(s.imgsz)}"
            try:
                roi_w, roi_h = (int(v) for v in self.roi.state.stored_roi()[2:4])
            except Exception:  # noqa: BLE001
                roi_w = roi_h = 0
            med = band.median()
            # #t-070 F2b: the input fitted to the zone, when there is one (else the larger built input, as before)
            fitted, fitted_smaller = getattr(self, "_fit_band_tips", lambda *a: (None, ""))(roi_w, roi_h, med, t)
            st = band.state(now=t, where=where, larger=larger_input(roi_w, roi_h, int(s.imgsz), shape, med)
                            if fitted is None else "", fitted=fitted, fitted_smaller=fitted_smaller)
            if cause is not None:
                st = BandState("skip", None, 0, cause.band())
            if (st.state, st.text) != getattr(self, "_dancer_band_last", None):
                self._dancer_band_last = (st.state, st.text)
                self.bus.publish(api.DancerBand(st.state, st.text, st.net_px))
        except Exception as e:  # noqa: BLE001 - the band must never disturb the loop
            if not getattr(self, "_dancer_band_failed", False):
                self._dancer_band_failed = True
                print(f"[Band] off ({type(e).__name__}: {e})")

    # -- #t-070 F2: the network input fitted to the zone (core/fit_input.py) --------------------------------------
    # One proposal, four places: the line under the zone and its « Use it » (F2a), the band's and the readiness
    # row's naming of a better input (F2b), the operator swipe's candidate (F2c).  It proposes; only the
    # technician's press (STANDBY or RUN, #t-083) changes the input -- and a stored project keeps what it stores.
    def _fit_timing(self):
        """This machine's timing table (core/fit_input.machine_timing), read once."""
        table = getattr(self, "_fit_timing_table", None)
        if table is None:
            import platform
            from core.fit_input import machine_timing
            table = self._fit_timing_table = machine_timing(
                getattr(self.models.model_manager, "models_dir", None), platform.node())
            print(f"[Fit] timing: {table.machine} ({table.what})")
        return table

    def _fit_zone(self):
        """(width, height) of the zone the network is fed -- the drawn ROI while it is on -- or None (no zone)."""
        if not getattr(self.settings, "roi_enabled", False):
            return None
        try:
            w, h = (int(v) for v in self.roi.state.stored_roi()[2:4])
        except Exception:  # noqa: BLE001
            return None
        return (w, h) if w > 0 and h > 0 else None

    def _fit_dancer_zone_px(self) -> Optional[float]:
        """Her height in zone pixels, as the dancer step measured it (saved with the project), or None."""
        st = (getattr(self.calibration, "calibration_state", None) or {}).get("dancer_step")
        try:
            h = float(st["height_px"])
        except (TypeError, KeyError, ValueError):
            return None
        return h if h > 0 else None

    def _fit_running_hw(self):
        """(height, width) of the input that runs now (the square as (imgsz, imgsz))."""
        s = self.settings
        return tuple(int(v) for v in s.yolo_shape) if s.yolo_shape else (int(s.imgsz), int(s.imgsz))

    def _fit_proposal(self, model: Optional[str] = None, now: Optional[float] = None):
        """The input fitted to the zone for ``model`` (None: the one running) -- a ``core.fit_input.Proposal``,
        recomputed when the zone, her measure or the model changed, and every ``FIT_RECHECK_S`` (an engine built
        meanwhile); None with no zone or no model.  Never raises."""
        try:
            model = model or self.models.current_model_name
            zone = self._fit_zone()
            if not model or zone is None:
                return None
            key = (zone, self._fit_dancer_zone_px(), str(model))
            t = time.monotonic() if now is None else float(now)
            cache = getattr(self, "_fit_cache", None)
            if cache is None or len(cache) > 8:
                cache = self._fit_cache = {}
            hit = cache.get(key)
            if hit is not None and 0.0 <= t - hit[0] < FIT_RECHECK_S:
                return hit[1]
            from core.fit_input import fit_input
            p = fit_input(zone[0], zone[1], rotation=0, dancer_h_zone=key[1], model=str(model),
                          timing=self._fit_timing(),     # the ROI lives in the turned picture: no rotation here
                          models_dir=self._fit_models_dir())
            cache[key] = (t, p)
            return p
        except Exception as e:  # noqa: BLE001 - a proposal must never disturb the loop
            if not getattr(self, "_fit_failed", False):
                self._fit_failed = True
                print(f"[Fit] no proposal ({type(e).__name__}: {e})")
            return None

    def _fit_models_dir(self) -> Optional[str]:
        """The folder the load path looks for engines in (the model manager's): the proposal's engine is the one
        a load would take."""
        d = getattr(getattr(self.models, "model_manager", None), "models_dir", None)
        return d if isinstance(d, str) and d else None

    def _fit_input_tick(self, now: Optional[float] = None) -> None:
        """#t-070 F2a: once a second, the line under the zone (``core.fit_input.zone_line``), published when it
        changed -- a zone drawn or redrawn, a project created or loaded, the dancer measured, the input reloaded,
        RUN / STANDBY.  It reads, never sets anything, and never raises."""
        try:
            t = time.monotonic() if now is None else float(now)
            if 0.0 <= t - float(getattr(self, "_fit_tick_at", -1e9)) < 1.0:
                return
            self._fit_tick_at = t
            from core.fit_input import zone_line
            text, state, use = zone_line(self._fit_proposal(now=t), running_hw=self._fit_running_hw(),
                                         in_run=self.system_state == SystemState.RUN)
            if (state, text, use) != getattr(self, "_fit_line_last", None):
                self._fit_line_last = (state, text, use)
                self.bus.publish(api.FittedInput(state, text, use))
        except Exception as e:  # noqa: BLE001
            if not getattr(self, "_fit_line_failed", False):
                self._fit_line_failed = True
                print(f"[Fit] line off ({type(e).__name__}: {e})")

    def _cb_use_fitted_input(self) -> None:
        """#t-070 F2a: « Use it » -- the running model reloads at the input fitted to the zone, through the model
        switch path (``ModelController.request_setting``: processing paused, camera closed, the engine loaded and
        the input it runs set, the camera reopened).  #t-083: STANDBY and RUN alike -- in RUN the operator's press
        accepts the few seconds without tracking its button says (the seamless switch never changes the input
        size: SIZE_CHANGE_SEAMLESS).  Onto an engine that exists, never a build; held out of the autosave until
        its FPS hold (#t-080).  The remote UseFittedInput stays STANDBY only (remote_api HEAVY)."""
        from core.fit_input import USE_IT_COST, engine_failed, runs_now, size_label
        warn = (255, 200, 100)
        in_run = self.system_state == SystemState.RUN
        sw = getattr(self, "swipe_switch", None)
        if sw is not None and sw.busy():          # a seamless switch loads or swaps: one model change at a time
            self.bus.publish(api.Toast("Use it: a model switch is under way - nothing changed; press Use it again "
                                       "once it ends", 5.0, warn))
            return
        self._fit_cache = {}                                  # the zone and the engines as they are now
        p = self._fit_proposal()
        running = self._fit_running_hw()
        if p is None:
            self.bus.publish(api.Toast("Use it: no zone to fit - tick Enable ROI and draw the zone (1 Rig)",
                                       5.0, warn))
            return
        if runs_now(p, running):
            self.bus.publish(api.Toast(f"Use it: {p.label} runs already - nothing to do", 4.0, warn))
            return
        if not p.served:                                      # nothing to do: never a build (#t-070 fitfix)
            self.bus.publish(api.Toast(
                (f"Use it: the fitted input {p.label} could not load on this laptop - the app keeps "
                 f"{size_label(running)}" if engine_failed(p.engine) else
                 f"Use it: no engine for {p.label} on this laptop - the app keeps {size_label(running)}"),
                8.0, warn))
            return
        if not getattr(self.models.model_manager, "use_tensorrt", True):
            self.bus.publish(api.Toast("Use it: TensorRT is off - tick TensorRT (Advanced > Model), then press "
                                       "Use it again", 6.0, warn))
            return
        why = self.models.request_setting(self.models.current_model_name, int(self.settings.imgsz), p.hw,
                                          on_done=lambda ok: self._fit_use_done(ok, p))
        if why:
            self.bus.publish(api.Toast(f"Use it: {why} - {size_label(running)} keeps running, nothing changed; "
                                       "Check readiness (2 Calibrate) says what is missing", 6.0, warn))
            return
        say(f"[Fit] Use it: {p.model} @ {p.label} ({p.engine.kind} engine) - {p.why}")
        # #t-080: held out of the autosave until FPS stays out of the red for 10 s of RUN with it (_use_it_hold_tick):
        # « FPS red -> relaunch without saving » still undoes a bad one
        self._use_it_hold = {"ran": False, "run_t": None, "ok_t": None}
        self.bus.publish(api.Toast(f"Network input {p.label}: the model reloads, a few seconds without tracking - "
                                   "wait for the picture to move again", 4.0, (160, 200, 255)))
        if in_run:
            say(f"[Fit] Use it in RUN: the operator accepted {USE_IT_COST} for {p.label}")

    def _fit_use_done(self, ok: bool, p) -> None:
        """The reload « Use it » asked for has run (main loop): the input runs, or the old one does.

        #t-070 fitfix: success only when TensorRT really runs the fitted input -- the engine loaded, at that
        input (``ModelManager.loaded_engine`` / ``effective_shape``); the switch is an exact load, so a failure
        left the previous input running and what Save writes as it was (nothing retries the fitted input at the
        next launch).  The toast says it plainly; the line follows (« could not load », nothing to press)."""
        from core.fit_input import size_label
        self._fit_tick_at = -1e9                              # the line follows at the next tick
        self._fit_cache = {}
        mm = self.models.model_manager
        try:
            loaded = mm.loaded_engine() if mm.is_using_tensorrt() else None
            eff = mm.effective_shape()
        except Exception:  # noqa: BLE001 - not told: not a success
            loaded, eff = None, None
        runs = (ok and loaded is not None and bool(getattr(loaded, "path", None))
                and tuple(eff or ()) == tuple(p.hw) and tuple(self._fit_running_hw()) == tuple(p.hw))
        hold = self._use_it_hold
        if runs:
            if hold is not None:
                hold["ran"] = True
                say(f"[Autosave] Use it: {p.label} is saved by itself once FPS stays out of the red for "
                    f"{USE_IT_HOLD_S:.0f} s of RUN (Ctrl+S keeps it now)")
            say(f"[Fit] running {p.model} @ {p.label} on {os.path.basename(loaded.path)}")
            # #t-080: not « Save the project to keep it » -- Ctrl+S at once would keep a bad one; it saves itself
            self.bus.publish(api.Toast(f"Network input {p.label} {USE_IT_TOAST_TAIL}",
                                       6.0, (120, 220, 140)))
            return
        self._use_it_hold = None          # #t-080: the input that ran before runs: nothing to hold back
        keeps = size_label(self._fit_running_hw())
        say(f"[Fit] Use it: {p.model} @ {p.label} did not run on TensorRT (ok={ok}, loaded="
            f"{getattr(loaded, 'path', None)}, input {eff}) - {keeps} runs")
        self.bus.publish(api.Toast(f"The fitted input {p.label} could not load: the app keeps {keeps} - "
                                   "nothing to do", 8.0, (255, 200, 100)))

    def _fit_band_tips(self, roi_w: int, roi_h: int, net_px: Optional[float], now: Optional[float] = None):
        """#t-070 F2b: (warn tip, note tip) for the band: the fitted input worded (``fitted_tip``), or (None, "")
        with no proposal -- the band then names the larger built input, as before."""
        from core.fit_input import fitted_tip
        from core.input_shape import letterbox_scale
        p = self._fit_proposal(now=now)
        if p is None or roi_w <= 0 or roi_h <= 0:
            return None, ""
        s = self.settings
        run_scale = letterbox_scale(int(roi_w), int(roi_h), int(s.imgsz), s.yolo_shape)
        in_run = self.system_state == SystemState.RUN
        return (fitted_tip(p, running_scale=run_scale, net_px=net_px, in_run=in_run),
                fitted_tip(p, running_scale=run_scale, net_px=net_px, in_run=in_run, smaller=True))

    def _fit_readiness_tip(self, measured, lb_scale: float) -> Optional[str]:
        """#t-070 F2b: the readiness « dancer size » row's naming of the fitted input; None with no proposal (the
        row's own rule)."""
        try:
            from core.fit_input import fitted_tip
            p = self._fit_proposal()
            if p is None:
                return None
            net = float(measured[0]) * float(lb_scale) if measured and lb_scale else None
            return fitted_tip(p, running_scale=float(lb_scale or 0.0), net_px=net,
                              in_run=self.system_state == SystemState.RUN)
        except Exception:  # noqa: BLE001 - the row's own rule
            return None

    def _fit_offer(self) -> str:
        """#t-093: the size « Use it » offers under the zone, worded for the readiness « net input » row; "" when
        there is nothing to press."""
        try:
            from core.fit_input import fitted_offer
            return fitted_offer(self._fit_proposal(), running_hw=self._fit_running_hw(),
                                in_run=self.system_state == SystemState.RUN)
        except Exception:  # noqa: BLE001 - the row names no size
            return ""

    def _swipe_fitted_shapes(self):
        """#t-070 F2c: model -> the input fitted to the zone (height, width), for the operator swipe's planner."""
        from core.fit_input import fitted_shapes
        return fitted_shapes({m: self._fit_proposal(m) for m in self.swipe.models})

    def _swipe_engine_path(self, c) -> str:
        """The engine a swipe candidate runs on: its static engine when built, else the one ``engine_for`` names
        (the model's dynamic engine, #t-070), else the static name (missing: the planner says so)."""
        mm = self.models.model_manager
        path = mm.get_engine_path(c.model, c.imgsz, c.shape)
        if os.path.exists(path):
            return path
        from core.fit_input import engine_choice
        choice = engine_choice(c.model, (int(c.shape[1]), int(c.shape[0])) if c.shape else int(c.imgsz),
                               models_dir=self._fit_models_dir())
        return getattr(choice, "path", None) or path

    def _dancer_step_measure(self, roi_w: int = 0, roi_h: int = 0):
        """X4: (measured, lb_scale, max_age_s) for the readiness « dancer size » row, from the dancer step's
        result in the provenance (saved with the project): ((height px, samples, when), the scale of the input
        that runs now, its validity) -- (None, scale, age) until the step has measured her.  The row is never
        green on anything else: not on the RUN-time skeleton measure, not on a guess."""
        from core.dancer_step import DANCER_STEP_VALID_S
        from core.input_shape import letterbox_scale
        st = (getattr(self.calibration, "calibration_state", None) or {}).get("dancer_step")
        lb = 0.0
        try:
            if roi_w > 0 and roi_h > 0:
                lb = letterbox_scale(int(roi_w), int(roi_h), int(self.settings.imgsz), self.settings.yolo_shape)
        except Exception:  # noqa: BLE001
            lb = 0.0
        lb = lb or float(getattr(self.processor, "last_lb_scale", 0.0) or 0.0)
        try:
            measured = (float(st["height_px"]), int(st.get("samples") or 0), float(st["epoch"]))
            lb = lb or float(st.get("lb_scale") or 0.0)
        except (TypeError, KeyError, ValueError):
            measured = None
        return measured, lb, DANCER_STEP_VALID_S

    def _readiness_setup_rows(self):
        """H3 (#t-026 ④): the enhancement, the ROI and the plate's exposure (core/ops_monitor.py), each read here
        and guarded: one row never breaks the report (an error is a NOT CHECKED row that says so)."""
        from core.ops_monitor import CheckResult, check_enhancement, check_plate_exposure, check_roi
        s, proc = self.settings, self.processor
        flowing = bool((self.camera.state.is_open and not self.cameras._camera_reconnecting)
                       or self.recorder.is_playing)
        frame = tuple(int(v) for v in self.roi.state.source_size) if flowing else None

        def enhancement():
            st = getattr(self.calibration, "calibration_state", None) or {}
            stamps = [v for k, v in st.items() if k in ("gamma", "clahe") and isinstance(v, dict)]
            when = str(max(stamps, key=lambda v: v.get("epoch") or 0).get("ts", "")) if stamps else ""
            bright = None
            if not s.enhance_force:
                bright = float((getattr(self, "timing", None) or {}).get("brightness", 0) or 0) or None
            return check_enhancement(enabled=bool(s.enhance_enabled), gamma=float(self.enhancer.gamma),
                                     clahe=float(self.enhancer.clahe_clip), lite=bool(s.enhance_lite),
                                     force=bool(s.enhance_force), brightness=bright,
                                     threshold=float(s.brightness_threshold), calibrated=when)

        def roi():
            return check_roi(enabled=bool(s.roi_enabled), drawn=tuple(self.roi.state.stored_roi()),
                             live=(int(s.roi_x), int(s.roi_y), int(s.roi_w), int(s.roi_h)), frame_size=frame)

        def plate():
            det = getattr(proc, "_fg_detector", None)
            path = str(getattr(s, "fg_plate_path", "") or "")
            pending = (os.path.basename(path)
                       if path and getattr(proc, "_fg_loaded_path", None) != path else "")
            exp, gain = self.cameras.exposure_gain_now()
            return check_plate_exposure(plate=det.plate if det is not None else None, exposure_us=exp,
                                        gain_db=gain, frame_size=frame,
                                        invalid=str(getattr(proc, "_plate_invalid", None) or ""),
                                        pending=pending, source=os.path.basename(path),
                                        capturing=getattr(proc, "_plate_capture", None) is not None)

        rows = []
        for name, fn in (("enhancement", enhancement), ("ROI", roi), ("plate exposure", plate)):
            try:
                rows.append(fn())
            except Exception as e:  # noqa: BLE001 - one row never breaks the report
                rows.append(CheckResult(name, "skip", f"not checked ({type(e).__name__}: {e})"))
        return rows

    # --- H4 (#t-063): the references watched (core/reference_watch.py) -------------------------------
    def _reference_readiness(self, results) -> None:
        """The report's « empty wall » row says what the reference watch read of the plate in use against the
        camera (moved, another wall: red, with the cause; not read: not checked), and a « references » row
        after it says where the references come from: the plate's capture time and age, the last Calibrate,
        the model and network input it was made with against what runs now.  A plate the watch has not read
        yet (a new one, the first frames) is read now in STANDBY, waiting up to 1.5 s a check, two for an alert
        (in RUN it says « not checked yet »: the loop is never held).  In place; never raises."""
        from core import reference_watch as rw
        from core.input_shape import shape_str
        from core.ops_monitor import CheckResult, check_empty_wall, check_references
        try:
            proc, s = self.processor, self.settings
            det = getattr(proc, "_fg_detector", None)
            plate = det.plate if det is not None else None
            watch = rw.watch_of(self)
            if plate is not None:
                watch.note_plate(plate, rw.zone_of(s))     # its own signal (a plate too dark for the foreground)
            ref = watch.current(plate) if plate is not None else None
            if (plate is not None and ref is None and getattr(proc, "_plate_capture", None) is None
                    and not getattr(self.calibration, "_calibrating", False)
                    and getattr(self, "system_state", None) != SystemState.RUN):   # never a wait in RUN
                for _ in range(2):                         # an alert is shown on its second check
                    cam = getattr(self, "unified_camera", None)
                    frame = (cam.get_last_cpu_frame() if cam is not None and getattr(cam, "is_open", False)
                             and not self.recorder.is_playing else None)
                    frame = frame if frame is not None else getattr(self, "_last_raw_frame", None)
                    if ref is not None or frame is None or not watch.submit(time.monotonic(), plate, frame,
                                                                            rw.zone_of(s), None, "readiness"):
                        break
                    watch.wait(1.5)
                    ref = watch.current(plate)
            at = len(results)
            for i, r in enumerate(results):
                if r.name == "empty wall":
                    results[i] = check_empty_wall(status=str(proc.plate_status), detail=self._plate_status_text(),
                                                  light_ratio=getattr(self, "_light_ratio", None),
                                                  reference=(ref if ref is not None
                                                             else ("pending" if plate is not None else None)))
                    at = i + 1
                    break
            st = getattr(self.calibration, "calibration_state", None) or {}
            stamps = [v for k, v in st.items() if isinstance(v, dict) and (v.get("source") == "aim" or k == "network")]
            when = str(max(stamps, key=lambda v: v.get("epoch") or 0).get("ts", "")) if stamps else ""
            net = st.get("network") if isinstance(st.get("network"), dict) else None
            results.insert(at, check_references(
                plate=plate, calibrated_at=when, calibrated_with=net,
                model=str(getattr(self.models, "current_model_name", "") or ""),
                net_input=shape_str(s.yolo_shape) or str(int(s.imgsz)), session_day=rw.session_day(),
                session_start=rw.session_started()))
        except Exception as e:  # noqa: BLE001 - one row never breaks the report
            results.append(CheckResult("references", "skip", f"not checked ({type(e).__name__}: {e})"))

    def _cb_run_dry_run(self):
        """Phase-⑤ dry-run: replay the last recording with the current config.

        Gated to STANDBY (a live RUN keeps the GPU/model); the replay runs in a
        SEPARATE process (isolated CUDA context — no contention with the live
        pipeline) on a daemon thread, posting a DryRunResult back to the panel."""
        if self.system_state == SystemState.RUN:
            self.bus.publish(api.Toast(
                "Dry-run runs in STANDBY (stop the show first).", 4.0,
                (255, 200, 100)))
            return
        threading.Thread(target=self._run_dry_run_replay,
                         name="DryRunReplay", daemon=True).start()
        self.bus.publish(api.Toast(
            "Dry-run: replaying the last recording...", 3.0, (120, 170, 220)))
        self._warn_offline_transform("Dry-run")

    def _warn_offline_transform(self, what: str) -> None:
        """REQ-5: the offline tools (tests/replay.py, calibrate_project /
        calibrate_segment, known_n.py / detect_cache.py) decode slot files
        themselves and apply the Mirror/Rotate of the config they read -- the
        project's SAVED config (scenarios: their pinned config). Warn when the
        live setting differs from the saved one (not saved since the change)."""
        saved = None
        try:
            path = self.configs.config_store.latest_for_project(
                self.configs._current_project)
            if path:
                with open(path, "r", encoding="utf-8") as f:
                    saved = InputTransform.from_config(
                        config_schema.flatten(json.load(f)))
        except Exception:  # noqa: BLE001 - a warning helper must not raise
            saved = None
        if saved is None:
            saved = IDENTITY
        if saved != self.input_transform:
            self.bus.publish(api.Toast(
                f"{what}: live Mirror/Rotate ({self.input_transform.label()}) differs "
                f"from the saved config ({saved.label()}), which the offline tools "
                "apply - save the project first", 6.0, (255, 180, 80)))

    def _run_dry_run_replay(self):
        """Background worker: subprocess replay.py on the newest recording.

        Posts a DryRunResult (summary or error).  Bounded to the first
        _DRYRUN_FRAMES frames so it stays a quick glance, not a full replay."""
        import subprocess
        import tempfile
        from pathlib import Path
        try:
            project = self.configs._current_project
            # Newest recording across all slots, by mtime.
            best = None  # (mtime, slot_id, path)
            for info in self.recorder.get_all_slots_info():
                path = info.latest_path
                if not path:
                    continue
                try:
                    mtime = os.path.getmtime(path)
                except OSError:
                    continue
                if best is None or mtime > best[0]:
                    best = (mtime, info.slot_id, path)
            if best is None:
                self.bus.publish(api.DryRunResult(
                    {}, error="no recordings found for this project"))
                return
            if not self.configs.config_store.latest_for_project(project):
                self.bus.publish(api.DryRunResult(
                    {}, error=f"no saved config for project '{project}' "
                              "- save one (calibrate) first"))
                return
            _, slot, _ = best
            replay_py = Path(__file__).resolve().parent.parent / "tests" / "replay.py"
            with tempfile.TemporaryDirectory() as td:
                out = Path(td) / "summary.json"
                proc = subprocess.run(
                    [sys.executable, str(replay_py),
                     "--project", project, "--slot", str(slot),
                     "--frames", str(_DRYRUN_FRAMES), "--out", str(out)],
                    capture_output=True, text=True, timeout=300)
                if not out.exists():
                    tail = (proc.stderr or proc.stdout or "")[-400:]
                    self.bus.publish(api.DryRunResult(
                        {}, error=f"replay failed (rc={proc.returncode}): {tail}"))
                    return
                summary = json.loads(out.read_text())
            self.bus.publish(api.DryRunResult(summary))
            self.bus.publish(api.Toast(
                f"Dry-run: {summary.get('frames_processed', '?')} frames, "
                f"{summary.get('real_tracks', '?')} real / "
                f"{summary.get('ghost_tracks', '?')} ghost tracks",
                8.0, (120, 220, 140)))
        except subprocess.TimeoutExpired:
            self.bus.publish(api.DryRunResult({}, error="replay timed out (>300 s)"))
        except Exception as e:  # noqa: BLE001
            print(f"[DryRun] failed: {e}")
            self.bus.publish(api.DryRunResult({}, error=str(e)[:200]))

    def _cb_run_calib_sweep(self, n: int, slot: int = -1):
        """Phase-④ auto-tune: CLAHE x confidence pass-line sweep over a recording
        (the chosen slot, or the newest if slot < 0), scored vs N. Runs in a
        SEPARATE process (isolated CUDA) on a daemon thread, posting a
        CalibSweepResult. STANDBY-gated (a live RUN keeps the GPU/model). ~2-4 min
        (CLAHE has no formula -> empirical sweep)."""
        if self.system_state == SystemState.RUN:
            self.bus.publish(api.Toast(
                "Auto-tune runs in STANDBY (stop the show first).", 4.0,
                (255, 200, 100)))
            return
        threading.Thread(target=self._run_calib_sweep, args=(int(n), int(slot)),
                         name="CalibSweep", daemon=True).start()
        self.bus.publish(api.Toast(
            "Auto-tune: sweeping CLAHE x confidence (~2-4 min)...", 4.0,
            (120, 170, 220)))
        self._warn_offline_transform("Auto-tune")

    def _run_calib_sweep(self, n: int, slot: int = -1):
        """Background worker: subprocess calibrate_segment.py on the chosen slot
        (or newest if slot < 0), scored vs N. Posts a CalibSweepResult (curves +
        seed config) and stashes the merged config for Apply."""
        import subprocess
        import tempfile
        from pathlib import Path
        try:
            project = self.configs._current_project
            chosen_slot = None
            if slot is not None and slot >= 0:
                # Operator picked a specific slot.
                for info in self.recorder.get_all_slots_info():
                    if info.slot_id == slot and info.latest_path:
                        chosen_slot = slot
                        break
                if chosen_slot is None:
                    self.bus.publish(api.CalibSweepResult(
                        {}, error=f"slot {slot} has no recording"))
                    return
            else:
                best = None  # (mtime, slot_id) — newest across all slots
                for info in self.recorder.get_all_slots_info():
                    path = info.latest_path
                    if not path:
                        continue
                    try:
                        mtime = os.path.getmtime(path)
                    except OSError:
                        continue
                    if best is None or mtime > best[0]:
                        best = (mtime, info.slot_id)
                if best is None:
                    self.bus.publish(api.CalibSweepResult(
                        {}, error="no recordings found for this project"))
                    return
                chosen_slot = best[1]
            slot = chosen_slot
            seg_py = Path(__file__).resolve().parent.parent / "tests" / "calibrate_segment.py"
            with tempfile.TemporaryDirectory() as td:
                out = Path(td) / "sweep.json"
                proc = subprocess.run(
                    [sys.executable, str(seg_py),
                     "--project", project, "--slot", str(slot),
                     "--frames", "500", "--n", str(int(n)), "--out", str(out)],
                    capture_output=True, text=True, timeout=900)
                if not out.exists():
                    tail = (proc.stderr or proc.stdout or "")[-400:]
                    self.bus.publish(api.CalibSweepResult(
                        {}, error=f"sweep failed (rc={proc.returncode}): {tail}"))
                    return
                result = json.loads(out.read_text())
            self._calib_sweep_seed = result.get("merged_config")
            self.bus.publish(api.CalibSweepResult(result))
            self.bus.publish(api.Toast(
                f"Auto-tune done: CLAHE {result.get('best_clahe')}, "
                f"conf {result.get('best_conf')} - review + Apply seed",
                8.0, (120, 220, 140)))
        except subprocess.TimeoutExpired:
            self.bus.publish(api.CalibSweepResult({}, error="sweep timed out (>15 min)"))
        except Exception as e:  # noqa: BLE001
            print(f"[CalibSweep] failed: {e}")
            self.bus.publish(api.CalibSweepResult({}, error=str(e)[:200]))

    def _cb_apply_calib_sweep(self):
        """Apply the last auto-tune seed: a profile-aware timestamped SAVE
        (gamma/clahe/conf/var/scale -> active profile; height/imgsz/blur/
        intermittent/dial_b_relevant -> shared) PLUS a live push of the tuned keys
        onto the running session. imgsz is saved but needs a reload to run at the
        new resolution (only the combo is synced live)."""
        from core import config_schema
        cfg = getattr(self, "_calib_sweep_seed", None)
        if not cfg:
            self.bus.publish(api.Toast(
                "No auto-tune result to apply yet - run it first.", 3.0,
                (255, 180, 80)))
            return
        project = self.configs._current_project
        latest = self.configs.config_store.latest_for_project(project)
        base = self.configs.config_store.load(latest) if latest else {}
        # migrate() also seeds BOTH profiles for a fresh (empty) project, so the
        # saved file is canonical v2 — parity with batch_projects.save_into_project.
        structured = config_schema.migrate(base or {})
        active = structured.get("active_profile", config_schema.DEFAULT_PROFILE)
        prof = structured.setdefault("profiles", {}).setdefault(active, {})
        TUNED = ("gamma", "clahe_clip", "confidence", "mog2_var_threshold",
                 "mog2_scale", "person_height_px", "person_height_min_ratio",
                 "person_height_max_ratio", "yolo_imgsz", "blur_budget_ms",
                 "tracker_intermittent_confirm", "dial_b_relevant")
        for k in TUNED:
            if k in cfg:
                (prof if k in config_schema.PROFILE_KEYS else structured)[k] = cfg[k]
        path = self.configs.config_store.save(project, structured)
        # Live-apply (v2): push the tuned detection keys onto the running session
        # via the normal config-apply path (minimal dict -> only these keys, so
        # OSC/model are untouched; the ROI block re-applies the current rect as a
        # value-preserving no-op and resets roi_edit_mode). Main loop refreshes on
        # the next tick. imgsz only syncs the combo here (no engine reload).
        apply_cfg = {k: cfg[k] for k in TUNED if k in cfg}
        self._apply_config_without_model(apply_cfg)
        cur_imgsz = int(getattr(self.settings, "imgsz", 0) or 0)
        imgsz_note = ""
        if cfg.get("yolo_imgsz") and int(cfg["yolo_imgsz"]) != cur_imgsz:
            imgsz_note = f" (imgsz {cfg['yolo_imgsz']} saved - reload to run at it)"
        print(f"[CalibSweep] applied seed live + saved -> {path}{imgsz_note}")
        self.bus.publish(api.Toast(
            f"Auto-tune applied: CLAHE {cfg.get('clahe_clip')} conf "
            f"{cfg.get('confidence')} + saved.{imgsz_note}", 7.0, (120, 220, 140)))

    # ------------------------------------------------------------------
    # Settings swipe (Plan Cordée P5)
    # ------------------------------------------------------------------
    def _swipe_plate_ready(self) -> bool:
        """The empty-wall plate the operator's swipe may start on, and its readiness row's word: ready
        (``plate_status``) and usable (``plate_usable``: loaded, not invalidated, not refused for its camera, not
        found stale -- the predicate the background swipe and the verdict's ``plate_ok`` use).  A plate that is
        ready but not usable would give a verdict judged against a plate that does not hold."""
        proc = self.processor
        return proc.plate_status == "ready" and bool(getattr(proc, "plate_usable", True))

    def _swipe_readiness_row(self):
        """The swipe's readiness row, or None (``SwipeController.readiness``).  The automatic swipe off: P5's row;
        its bans say nothing then (it tries nothing), a failed switch still waits for Dismiss, as P5's failed Apply
        does."""
        bans = self.swipe_bg.health() if self.swipe_bg.mode != "off" else None
        # the row names what the swipe line shows: once the background's suggestion (or its withdrawal) took the
        # line, the operator's verdict and its Apply button are no longer on screen -- no row quotes them
        on_line = self._swipe_shown != "background"
        return self.swipe.readiness(plate_ready=self._swipe_plate_ready(),
                                    live_now=self._swipe_live_setting() if on_line else None,
                                    other_fault=self.swipe_switch.health() or bans,
                                    seamless=self._swipe_seamless_winner() is not None,
                                    swipe_auto=self.swipe_bg.mode)

    def _swipe_resident_row(self):
        """P6: one information row while the automatic swipe keeps its second model loaded (what it holds on the
        GPU) -- P7: or while it is still to load (when it loads, what to do to have it before the show; while it
        waits for CALIBRATE -- the plate not valid, the references not right --, why, and that there is nothing to
        do for it now); None with the key off or nothing loaded nor to load."""
        from core.ops_monitor import check_swipe_resident
        bg = self.swipe_bg
        r = bg.resident
        pending = bg.to_load() if r is None else None
        return check_swipe_resident(swipe_auto=bg.mode, resident=r.candidate.label if r else None,
                                    mb=r.mb if r else None, to_load=pending[0] if pending else None,
                                    to_load_mb=pending[1] if pending else None, settle_s=bg.settle_s,
                                    empty_s=bg.empty_s, waits=bg.load_waits() if pending else None)

    def _swipe_wall_empty(self) -> bool:
        """No track on screen and no identity slot held -- the collector's own test (``core.gc_policy``), on the
        loop's last tracked dancers: in RUN the automatic swipe loads or frees its second engine only then."""
        from core.gc_policy import wall_empty
        return wall_empty(self.last_tracked, self.processor)

    def _swipe_live_setting(self) -> Optional[LiveSetting]:
        """What the live loop runs now (model, the input it really runs, the loaded model object); None while
        a model loads (a running swipe stops: no CUDA work beside the load's graph capture)."""
        if self.models.model is None or not self.models._model_loaded or self.models._model_loading:
            return None
        try:
            trt = bool(self.models.model_manager.is_using_tensorrt())
        except Exception:  # noqa: BLE001
            trt = False
        s = self.settings
        shape = s.yolo_shape
        try:
            frame = tuple(int(v) for v in self.roi.state.source_size)
        except Exception:  # noqa: BLE001
            frame = ()
        # what the processor does to the picture before the network pass (``FrameProcessor._sync_gpu_settings``,
        # the same list as the tap's key, ``_swipe_setting_key``): another value is another scene
        bg = getattr(self.processor, "bg_subtractor", None)
        enhance = (bool(s.enhance_enabled), bool(s.enhance_lite), bool(s.enhance_force),
                   round(float(self.enhancer.clahe_clip), 3), round(float(self.enhancer.gamma), 3),
                   bool(getattr(s, "greyscale", False)),
                   bool(s.bg_subtract_enabled and bg is not None and getattr(bg, "has_reference", False)),
                   int(s.bg_subtract_sensitivity), round(float(s.brightness_threshold), 1),
                   round(float(s.denoise_strength), 3))
        try:
            grid, cells = self.processor.get_exclusion()
            exclusion = (tuple(int(v) for v in grid), tuple(sorted((int(c[0]), int(c[1])) for c in cells)))
        except Exception:  # noqa: BLE001
            exclusion = ()
        # the plate the pipeline holds in memory (captured again = another scene), and that object itself: the one
        # the reference watch keys its verdict on (``WATCH.current(plate)``) -- read together, so both are the same
        det = getattr(self.processor, "_fg_detector", None)
        plate_ref = getattr(det, "plate", None) if det is not None else None
        plate = getattr(self.processor, "plate_identity", None)
        if plate_ref is not None and (not plate or plate[0] != id(plate_ref)):
            plate_ref = None              # swapped between the two reads: the next look reads the new one
        return LiveSetting(project=self.configs._current_project,
                           candidate=Candidate(self.models.current_model_name, int(s.imgsz),
                                               tuple(shape) if shape else None),
                           model_id=id(self.models.model), trt=trt,
                           roi=(bool(s.roi_enabled), int(s.roi_x), int(s.roi_y), int(s.roi_w), int(s.roi_h)),
                           plate=plate, plate_ok=bool(getattr(self.processor, "plate_usable", True)), frame=frame,
                           enhance=enhance, exclusion=exclusion, plate_ref=plate_ref,
                           confidence=round(float(getattr(s, "confidence", 0.0) or 0.0), 3))

    def _cb_run_settings_swipe(self):
        """Start the swipe (worker thread; the show runs on at the live setting)."""
        why = self.swipe.start()
        if why:
            self.bus.publish(api.Toast(f"Swipe: {why}", 5.0, (255, 200, 100)))
            return
        note = ("" if self.system_state == SystemState.RUN
                else " - frames are kept only while YOLO runs: press RUN")
        self.bus.publish(api.Toast("Swipe: keeping 150 frames with a dancer on the wall (about two and a half "
                                   "minutes of dancing), then trying other settings; the show runs on" + note,
                                   5.0, (120, 170, 220)))

    def _swipe_on_result(self, result, error) -> None:
        self._swipe_shown = "operator"
        res = self.swipe.outcome.result if self.swipe.outcome is not None else None
        if not error and res is not None and res.switch and res.winner is not None:
            result = {**result, **self._swipe_apply_hint(res.winner)}
        self.bus.publish(api.SettingsSwipeResult(result, error))

    def _swipe_refresh_apply(self) -> None:
        """The mode changed: the Apply button on screen for the operator's verdict says now which Apply a press
        runs (``_swipe_apply_hint``: P5's with the key off, the seamless one on), not at the next verdict.
        Nothing when no such button is on screen (no winner, applied, an Apply under way, the background's)."""
        out = self.swipe.outcome
        res = out.result if out is not None else None
        if (self._swipe_shown != "operator" or res is None or not res.switch or res.winner is None
                or self.swipe.applied is not None or self._swipe_pending_apply is not None):
            return
        self._swipe_on_result(out.to_dict(), "")

    def _swipe_apply_hint(self, winner) -> Dict:
        """The Apply button's label and tooltip: which Apply it will be.  The automatic swipe off: P5's."""
        if self.swipe_bg.mode == "off":
            return {"apply_seamless": False, "apply_label": f"Apply {winner.label} (STANDBY)",
                    "apply_tip": SWIPE_APPLY_TIP_P5}
        why = self.swipe_switch.can_switch(winner)
        if why is None:
            return {"apply_seamless": True, "apply_label": f"Apply {winner.label}",
                    "apply_tip": "Loads it beside the live model and switches between two frames: no pause, "
                                 "the show runs on.  Not saved: Save the project to keep it."}
        return {"apply_seamless": False,
                "apply_label": f"Apply {winner.label} (STANDBY: a few seconds without tracking)",
                "apply_tip": f"Reloads the model ({why}): the camera closes, a few seconds without tracking - "
                             "STANDBY only.  Not saved: Save the project to keep it."}

    def _swipe_seamless_winner(self):
        """The operator's verdict's winner when its Apply is seamless, else None (the readiness wording).  The
        automatic swipe off: None, Apply is P5's reload."""
        if self.swipe_bg.mode == "off":
            return None
        res = self.swipe.outcome.result if self.swipe.outcome is not None else None
        if res is None or res.winner is None or not res.switch:
            return None
        return res.winner if self.swipe_switch.can_switch(res.winner) is None else None

    def _cb_apply_settings_swipe(self, label: Optional[str] = None):
        """« Apply »: the winner of what the swipe line shows -- the background swipe's suggestion (its Apply button
        beside the advice, since 29/11) or the operator's swipe result.

        P7 sguard (the owner, 29/11 evening, after the blind review of the suggestion's Apply): ``label`` is the
        setting the pressed button was drawn for (``ApplySettingsSwipe.label``: the GUI's button, the remote's own
        word) -- when the line now holds another winner (a suggestion took the line a frame before the press, his
        verdict replaced it), nothing switches: « that suggestion changed - read the line again »; a command that
        names none is refused too (None: an internal call, no button).  Nothing is applied while a switch or a
        model load is under way (a double press, the way back after a slower model).  A suggestion whose model the
        looks measured slower than the live one is re-checked at the press (``BackgroundSwipe.cost_check``: the
        frame with it, estimated again on the last seconds of real RUN frames, over the 15 fps floor: refused --
        keep the current setting); once it has switched, its frames are watched (``_swipe_frame_tick``) and the
        app goes back to the model that ran when they cross the floor.

        Seamless whenever the winner's engine is built and the live model runs TensorRT: the engine loads beside
        the live one (``runtime.seamless_switch``: its worker thread, under ENGINE_LOAD_LOCK) and the loop swaps
        runner, input size and shape between two frames -- no camera close, no modal, usable in RUN; after a size change
        the tracker keeps its space (``FrameProcessor.adopt_model``), so no track moves.  A new engine that does
        not load or run never becomes live: the old one keeps running and the fault row says so.

        Otherwise the reload (the model-switch path: processing paused, camera closed, a few seconds without
        tracking), STANDBY only, like the dry-run, the calibration sweep and known-N.  Only once that switch has
        run the winner on TensorRT (``_swipe_apply_done``) is the recommended confidence applied and the result
        marked applied.  Neither is saved: the operator's Save keeps it (model, yolo_imgsz, yolo_shape,
        confidence, the dial's seed).

        The automatic swipe off (the project key swipe_auto): P5's Apply, word for word
        (``_apply_settings_swipe_p5``) -- never the seamless path, whatever engine is built.

        The background suggestion: as above -- its winner is the other model at the live input, its resident handed
        over (``BackgroundSwipe.request_switch``), so in RUN it switches between two frames; one that no longer stands
        (another setting or scene, too old, not confirmed by the last look) goes and nothing switches.  Its STANDBY
        reload (another input size, the engine not built, the live model on PyTorch) puts the suggestion away only
        once the load is asked: refused, the suggestion stays on the line.  While this build holds its Apply back
        (``core.config.SWIPE_AUTO_APPLY_RELEASED`` False): nothing switches, one toast -- a press that still reaches
        it (a button drawn before, the remote ApplySettingsSwipe).  The operator's own verdict: as above, whatever
        that flag."""
        if self.swipe_bg.mode == "off":
            self._apply_settings_swipe_p5(label)
            return
        if self._swipe_apply_under_way():
            # a double press, or an Apply while the way back switches: the first one's line says how it ends
            self.bus.publish(api.Toast("Swipe Apply: nothing switched - a switch or a model load is under way - "
                                       "wait for its line", 5.0, (255, 200, 100)))
            return
        sug = self.swipe_bg.suggestion
        from_bg = sug is not None and self._swipe_shown == "background"
        live = self._swipe_live_setting()
        if from_bg:
            winner, conf = sug["winner_c"], None
        else:
            why, winner, conf = self.swipe.applicable(live)
            if why:
                self.bus.publish(api.Toast(f"Swipe Apply: {why}", 5.0, (255, 200, 100)))
                return
        if label is not None and label != winner.label:
            # the button pressed was drawn for another winner than the line holds now: nothing switches
            if label:
                self.bus.publish(api.Toast("Swipe Apply: nothing switched - that suggestion changed - read the line "
                                           "again", 5.0, (255, 200, 100)))
            else:
                self.bus.publish(api.Toast(f"Swipe Apply: nothing switched - the Apply names no setting (the line "
                                           f"holds {winner.label})", 5.0, (255, 200, 100)))
            return
        back_to = None        # a slower model: the setting that runs now, the way back once it has switched
        pressed = self._swipe_save_n    # the Saves so far: one more after the press wrote the slower model (G3; a count, not
                                        # a time -- Windows' monotonic clock ticks ~15.6 ms, a Save and a press can share a tick)
        if from_bg:
            # judged on another setting, scene or project than the live one, or too old: it goes, nothing switches
            # (the looker would withdraw it at its next look, up to 5 s later -- after a project switch, too late)
            stale = self.swipe_bg.withdraw_stale(live, setting=True)
            if stale:
                self.bus.publish(api.Toast(f"Swipe Apply: nothing switched - suggestion withdrawn: {stale}",
                                           5.0, (255, 200, 100)))
                return
            if not swipe_auto_apply_released():
                # advice only: the technician notes the time and the line -- the build, not a rule on paper, holds it
                self.bus.publish(api.Toast(f"Swipe Apply: nothing switched - {APPLY_HELD_BACK}",
                                           5.0, (255, 200, 100)))
                return
            # a model the looks measured slower: its frame estimated again on the last seconds of real RUN frames
            refused = self.swipe_bg.cost_check(live)
            if refused:
                self.bus.publish(api.Toast(f"Apply refused: {refused}", 6.0, (255, 200, 100)))
                return
            mw, ml = sug.get("ms") or (None, None)
            if mw and ml and float(mw) > float(ml) and live is not None:
                back_to = live.candidate
        seamless_why = self.swipe_switch.can_switch(winner)
        if seamless_why is None:
            why = self.swipe_bg.request_switch(
                winner, f"switching to {winner.label} (Apply)",
                on_done=lambda ok, text: self._swipe_switch_done(ok, text, winner, conf, from_bg, back_to, pressed),
                **({"suggestion": True} if from_bg else {}))     # the suggestion's Apply says so: held back there too
            if why:
                self.bus.publish(api.Toast(f"Swipe Apply: {why}", 5.0, (255, 200, 100)))
                return
            say(f"[Swipe] applying {winner.label} between two frames")
            self.bus.publish(api.SettingsSwipeProgress(
                "applying", f"switching to {winner.label} between two frames...", 0.0))
            return
        if self.system_state == SystemState.RUN:
            self.bus.publish(api.Toast(f"Apply: stop the show first - this Apply reloads the model "
                                       f"({seamless_why}), a few seconds without tracking", 5.0, (255, 200, 100)))
            return
        why = self.models.request_setting(winner.model, winner.imgsz, winner.shape,
                                          on_done=self._swipe_apply_done)
        if why:
            # refused (a load under way, TensorRT off, no engine): nothing changed -- a suggestion stays on its line
            self.bus.publish(api.Toast(f"Swipe Apply: {why}", 5.0, (255, 200, 100)))
            return
        if from_bg:
            # applied, not « not now »: it goes; a ban goes only once its setting runs (``_swipe_apply_done``), other
            # bans stay for Dismiss (was: every ban lifted here)
            self.swipe_bg.applied(winner, lift=False)
        self._swipe_pending_apply = (winner, conf, self.configs._current_project, time.monotonic(),
                                     live.candidate if live is not None else None)
        self.models.ui.sync_model_combo(winner.model)
        self._sync("combo", "imgsz", str(int(winner.imgsz)))
        say(f"[Swipe] applying {winner.label} (reload)")
        self.bus.publish(api.SettingsSwipeProgress("applying", f"switching to {winner.label}...", 0.0))

    def _apply_settings_swipe_p5(self, label: Optional[str] = None):
        """P5's Apply (6da8dcb), the one Apply while the automatic swipe is off: switch to the swipe's winner
        through the model-switch path (as the model combo / Image Size do with TensorRT): engine check, processing
        paused until the engine is loaded, the input it runs set by ``_attach_model``.  Only once that switch has
        run the winner on TensorRT (``_swipe_apply_done``) is the recommended confidence applied and the result
        marked applied; a failed load keeps the old model, its input and its confidence.  Like a manual change it
        is not saved: the operator's Save keeps it (model, yolo_imgsz, yolo_shape, confidence, the dial's seed).

        STANDBY only, like the dry-run, the calibration sweep and known-N (and the remote API's HEAVY class):
        the reload closes the camera and stops tracking and OSC for a few seconds."""
        if self.system_state == SystemState.RUN:
            self.bus.publish(api.Toast("Apply: stop the show first - Apply reloads the model, a few seconds "
                                       "without tracking", 5.0, (255, 200, 100)))
            return
        live = self._swipe_live_setting()
        why, winner, conf = self.swipe.applicable(live)
        if why is None and label is not None and label != winner.label:
            # P7 sguard: the button pressed was drawn for another verdict than the line holds now (or none named)
            if label:
                self.bus.publish(api.Toast("Swipe Apply: nothing switched - that suggestion changed - read the line "
                                           "again", 5.0, (255, 200, 100)))
            else:
                self.bus.publish(api.Toast(f"Swipe Apply: nothing switched - the Apply names no setting (the line "
                                           f"holds {winner.label})", 5.0, (255, 200, 100)))
            return
        if why is None:
            why = self.models.request_setting(winner.model, winner.imgsz, winner.shape,
                                              on_done=self._swipe_apply_done)
        if why:
            self.bus.publish(api.Toast(f"Swipe Apply: {why}", 5.0, (255, 200, 100)))
            return
        self._swipe_pending_apply = (winner, conf, self.configs._current_project, time.monotonic(),
                                     live.candidate if live is not None else None)
        self.models.ui.sync_model_combo(winner.model)
        self._sync("combo", "imgsz", str(int(winner.imgsz)))
        say(f"[Swipe] applying {winner.label}")
        self.bus.publish(api.SettingsSwipeProgress("applying", f"switching to {winner.label}...", 0.0))

    def _swipe_switch_done(self, ok: bool, text: str, winner, conf, from_bg: bool, back_to=None,
                           pressed: Optional[int] = None) -> None:
        """A seamless Apply ran (loop thread): its first frames went well -- or, pressed in STANDBY, it was swapped
        in there (P7 sguard2, G4: its first frames run at RUN) --, or it failed and the old model runs.
        ``back_to``: the suggestion's winner was measured slower than the setting that ran (``back_to``): its frames
        are watched now (``BackgroundSwipe.watch_start``: from the first RUN frame), and its line says to Save only
        after the watch; ``pressed``: when the Apply was pressed (a Save after it wrote the slower model)."""
        if not ok:
            self._sync("combo", "imgsz", str(int(self.settings.imgsz)))
            if self.swipe_switch.fault is None:           # abandoned (the setting changed meanwhile): not a fault
                self.bus.publish(api.Toast(f"Swipe Apply: {text}", 5.0, (255, 200, 100)))
                self.bus.publish(api.SettingsSwipeProgress("auto_cleared", text, 0.0))
            # else the switch holds the fault (the readiness fail row) and published it
            return
        if conf is not None:
            self._swipe_set_confidence(float(conf))
        if from_bg:
            # applied, not « not now »: the suggestion goes, and the ban on that setting (it runs); bans held for
            # other settings stay for Dismiss (P7 sguard, F4 -- was: every ban lifted)
            self.swipe_bg.applied(winner)
        else:
            self.swipe.mark_applied(winner)
        self._sync("combo", "imgsz", str(int(winner.imgsz)))
        say(f"[Swipe] applied {winner.label} between two frames" +
            (f", confidence {conf:.2f}" if conf is not None else ""))
        if back_to is not None:
            # a slower model: its frames are watched for 10 s of RUN, the setting that ran kept loaded beside it --
            # Save only after that (a way back restores what ran; the project is never written by the app)
            from core.config import SWIPE_WATCH_S
            self.swipe_bg.watch_start(back_to, winner, self._swipe_model_id(), since=pressed)
            self.bus.publish(api.SettingsSwipeProgress("applied", self._swipe_watched_line(winner), 1.0))
            self.bus.publish(api.Toast(f"Running {winner.label} (the swipe's pick) - its frames are checked for "
                                       f"{SWIPE_WATCH_S:.0f} s of RUN, then Save the project to keep it",
                                       6.0, (120, 220, 140)))
            return
        self.bus.publish(api.SettingsSwipeProgress(
            "applied", f"running {winner.label}, the swipe's pick - Save the project to keep it", 1.0))
        self.bus.publish(api.Toast(f"Running {winner.label} (the swipe's pick) - Save the project to keep it",
                                   6.0, (120, 220, 140)))

    def _swipe_apply_done(self, ok: bool) -> None:
        """The Apply switch has run (main loop).  Applied only when the winner now runs on TensorRT."""
        pend, self._swipe_pending_apply = self._swipe_pending_apply, None
        if pend is None:
            return
        winner, conf, project, t0, prev = pend
        live = self._swipe_live_setting()
        trt = bool(self.models.model_manager.is_using_tensorrt())
        runs = (ok and trt and live is not None and live.candidate == winner
                and project == self.configs._current_project and time.monotonic() - t0 < 600.0)
        if not runs:
            now = live.candidate.label if live is not None else "no model"
            rebuild = f"{_swipe_rebuild_text(self.models, winner)} before applying it again"
            recovered = False                       # a setting that ran before runs on TensorRT: a notice (warn)
            if ok and not trt and prev is not None:
                # the TensorRT engine did not load and PyTorch would run the winner far over the frame budget:
                # back to the setting that ran, through the same switch
                back = self.models.request_setting(prev.model, prev.imgsz, prev.shape,
                                                   on_done=lambda ok2: self._swipe_restore_done(ok2, winner, prev))
                text = (f"Apply of {winner.label} failed: its engine did not load on TensorRT; going back to "
                        f"{prev.label} (a few seconds without tracking)" if back is None else
                        f"Apply of {winner.label} failed: its engine did not load and {now} runs on PyTorch, far "
                        f"over the frame budget - load {prev.label} by hand ({back})")
            elif ok:
                text = (f"Apply of {winner.label} did not complete: {now} runs - press Dismiss; run 'Try other "
                        f"settings' again for a new verdict")
                recovered = trt and live is not None
            else:
                text = (f"Apply of {winner.label} failed: its engine did not load; {now} still runs, as before - "
                        f"press Dismiss ({rebuild})")
                recovered = trt and live is not None
            self.swipe.set_fault(text, recovered=recovered)
            self.models.ui.sync_model_combo(self.models.current_model_name)
            self._sync("combo", "imgsz", str(int(self.settings.imgsz)))
            say(f"[Swipe] {text}")
            self.bus.publish(api.SettingsSwipeProgress("apply_failed", f"{text}; the confidence is unchanged", 0.0))
            return
        if conf is not None:
            self._swipe_set_confidence(float(conf))
        self.swipe.mark_applied(winner)
        self.swipe_bg.applied(winner)       # a ban on that setting goes: it runs (P7 sguard, F4)
        say(f"[Swipe] applied {winner.label}" + (f", confidence {conf:.2f}" if conf is not None else ""))
        self.bus.publish(api.SettingsSwipeProgress(
            "applied", f"running {winner.label}, the swipe's pick - Save the project to keep it", 1.0))
        self.bus.publish(api.Toast(f"Running {winner.label} (the swipe's pick) - Save the project to keep it",
                                   6.0, (120, 220, 140)))

    def _swipe_restore_done(self, ok: bool, winner, prev) -> None:
        """The way back after an Apply that fell back to PyTorch."""
        live = self._swipe_live_setting()
        trt = bool(self.models.model_manager.is_using_tensorrt())
        now = live.candidate.label if live is not None else "no model"
        back_ok = bool(ok and trt and live is not None and live.candidate == prev)
        if back_ok:
            text = (f"Apply of {winner.label} failed: its engine did not load on TensorRT; {prev.label} runs again, "
                    f"as before - press Dismiss ({_swipe_rebuild_text(self.models, winner)} before applying it again)")
        else:
            text = (f"Apply of {winner.label} failed and going back to {prev.label} failed too: {now} runs"
                    f"{' on PyTorch' if not trt else ''} - reload the project")
        self.swipe.set_fault(text, recovered=back_ok)
        self.models.ui.sync_model_combo(self.models.current_model_name)
        self._sync("combo", "imgsz", str(int(self.settings.imgsz)))
        say(f"[Swipe] {text}")
        self.bus.publish(api.SettingsSwipeProgress("apply_failed", text, 0.0))

    def _cb_dismiss_swipe(self) -> None:
        """Dismiss, one press, one meaning.  The operator's own verdict goes (its readiness row too), as before.
        A background suggestion on the swipe line: « not now » -- it goes and its setting is put aside a while
        (``BackgroundSwipe.dismiss``); a failed Apply or automatic switch and the bans stay, and Dismiss with them
        for a second press.  No background suggestion on the line: a failed Apply or automatic switch is
        acknowledged (its fail row goes) and the bans are lifted -- and a background suggestion behind what the
        line shows -- the operator's own verdict, a failed Apply's red line -- is « not now » too (its setting put
        aside, its streak over): after a failed Apply of it, shown again minutes later it would invite a second
        Apply that fails the same way.

        P7 sguard (F4): Dismiss while an Apply (or the way back) is under way stops nothing -- the switch goes on, and
        a toast says so; nothing is put aside nor lifted then (was: the setting being switched to put aside
        « not now » while it went live, every ban lifted).  Its line says how it ends; Dismiss after that."""
        if self.swipe_switch.busy() or self._swipe_reload_pending():
            say("[Swipe] Dismiss while a switch is under way: it goes on")
            self.bus.publish(api.Toast("Dismiss does not stop a switch already started: it goes on - wait for its "
                                       "line", 5.0, (255, 200, 100)))
            return
        self.swipe.dismiss()
        # P7 sguard2 (G3): during the watch after a slower model's Apply its line stays -- not yet Save
        watch = getattr(self.swipe_bg, "watch", None)
        cleared =(api.SettingsSwipeProgress("applied", self._swipe_watched_line(watch.new), 1.0) if watch is not None
                   else api.SettingsSwipeProgress("dismissed", "dismissed", 0.0))
        if self.swipe_bg.dismiss(not_now=self._swipe_shown == "background", behind=True):
            self.bus.publish(cleared)
            self.bus.publish(api.SettingsSwipeHold(bool(self.swipe_switch.fault) or self.swipe_bg.held()))
            return
        self.swipe_switch.dismiss()
        self.bus.publish(cleared)
        self.bus.publish(api.SettingsSwipeHold(False))       # nothing waits for Dismiss any more

    # -- P6 the autonomous swipe ------------------------------------------------------------------------------
    _SWIPE_AUTO_LABELS = SWIPE_AUTO_LABELS

    def _cb_swipe_auto(self, mode, quiet: bool = False) -> None:
        """The operator's (or the project's) mode.  The looker thread starts with a mode that is not off; off
        ends it once it has freed its second model (at once out of RUN).  Only the modes this build releases
        (``core.config.SWIPE_AUTO_RELEASED``) are accepted: any other is refused, whoever asks -- the combo, the
        remote SetSwipeAuto --, the mode stays what it was and nothing more of P6 starts; off is always accepted."""
        asked = parse_swipe_mode(mode)
        if asked not in swipe_auto_released():
            now = self.swipe_bg.mode
            self._sync("combo", "swipe_auto", self._SWIPE_AUTO_LABELS[now])
            say(f"[SwipeAuto] {asked} refused: not released in this build, it stays {now}")
            self.bus.publish(api.Toast(f"Automatic swipe: {swipe_auto_word(asked)} is not released in this build "
                                       f"- it stays {swipe_auto_word(now)}", 5.0, (255, 200, 100)))
            return
        before = self.swipe_bg.mode
        # quiet: a project's load or a new project -- not his click, so no load moment of its own (the looker waits
        # for a settled STANDBY or an empty wall); his click in RUN loads at once, out of RUN once settled
        m = self.swipe_bg.set_mode(mode, click=not quiet)
        if m != "off":
            self.swipe_bg.start()
        self._sync("combo", "swipe_auto", self._SWIPE_AUTO_LABELS[m])
        if m == "off":
            self._swipe_off_acknowledges()
        elif before == "off" and self.swipe_bg.held():
            # the bans kept through off: the readiness row says them again, and Dismiss is back beside it
            self.bus.publish(api.SettingsSwipeHold(True))
        if m != before:
            self._swipe_refresh_apply()
        if not quiet:
            say(f"[SwipeAuto] mode {m}")
            if m != "off" and not self.settings.swipe_collect:
                self.bus.publish(api.Toast("The automatic swipe needs the frame tap (project key swipe_collect)",
                                           5.0, (255, 200, 100)))

    def _swipe_auto_said(self, why: str) -> None:
        """The automatic swipe on after a project's load or a new project: said once, never silent -- one log line
        and one toast, ``why`` its cause ("from the project", "the default")."""
        m = self.swipe_bg.mode
        say(f"[SwipeAuto] mode {m} ({why})")
        self.bus.publish(api.Toast(f"Automatic swipe: {swipe_auto_word(m)} ({why})", 6.0, (150, 200, 255)))

    def _swipe_new_project(self, mode: str) -> None:
        """Start blank / New project (``ConfigManager._cb_project_blank``, once its load succeeded, before New's
        first Save): the new project starts at ``mode``, the build's default, whatever the session ran -- said once
        when that is not off.  A project switch or a camera switch keeps the mode."""
        if self.swipe_bg.mode != parse_swipe_mode(mode):
            self._cb_swipe_auto(mode, quiet=True)
            if self.swipe_bg.mode == "off":
                say("[SwipeAuto] mode off (the default)")
        if self.swipe_bg.mode != "off":
            self._swipe_auto_said("the default")

    def _swipe_off_acknowledges(self) -> None:
        """Auto set to off: the one thing a failure of the automatic swipe's own load or run tells him to do, so it
        acknowledges that fault (``SeamlessSwitch.turned_off``: its cause stays in the log and in /status's
        ``swipe.switch.last_fault``) -- its red line goes if the line still shows it, the readiness row with it,
        and Dismiss leaves the screen unless something else waits for it.  The bans stay (``set_mode`` keeps them),
        unsaid while off, as by the readiness row: they hold no Dismiss then.  A failed Apply or automatic switch is
        not acknowledged here: it waits for Dismiss."""
        fault = self.swipe_switch.fault
        if not self.swipe_switch.turned_off():
            return
        if self._swipe_shown == "apply" and self._swipe_line_said == str(fault):
            self.bus.publish(api.SettingsSwipeProgress("dismissed", "dismissed", 0.0))
        self.bus.publish(api.SettingsSwipeHold(False))   # the switch holds one fault, and off the bans hold none

    def _swipe_switch_held(self, req) -> Optional[str]:
        """Why a seamless switch asked earlier must not go on now (``SeamlessSwitch.why_not``: asked before its
        load, before its warm-up, and on the loop thread right before the swap), or None.  The automatic swipe
        off: Apply is P5's again, and nothing of P6 runs -- but the way back after a slower model's frames crossed
        the floor (P7 sguard2, G2: it returns to what ran; Auto off keeps that model loaded until the watch ends)."""
        if req is not None and req.get("way_back"):
            return None
        return "the automatic swipe is off" if self.swipe_bg.mode == "off" else None

    def _swipe_bg_busy(self) -> Optional[str]:
        """Why the background swipe must not look now (None: it may).  Not STANDBY: there the looker loads or frees
        its second engine and runs no look (``BackgroundSwipe.standby``) -- a reason here would stop the load too."""
        if self.swipe.busy:
            return "the operator's swipe runs"
        m = self.models
        if (m._model_loading or m._pending_model_switch is not None or m._pending_trt_build is not None
                or getattr(m, "_setting_request", None) is not None):
            return "a model load"
        if self._swipe_pending_apply is not None:
            return "an Apply is under way"
        if self.calibration._calibrating or self.calibration._calibrating2:
            return "a calibration"
        if getattr(self.processor, "_plate_capture", None) is not None:
            return "an empty-wall capture"
        if self.configs._pending_project_switch is not None:
            return "a project switch"
        return None

    # the swipe line's states (gui.py ``show_swipe_progress``) that take it from the background's suggestion -- the
    # operator's own swipe running, an Apply and its outcome (a failure's red line, the automatic swipe's own fault
    # among them: something he must still read) -- and Dismiss, which leaves it free
    _SWIPE_LINE_TAKEN = {"collecting": "operator", "running": "operator", "applying": "apply", "applied": "apply",
                         "apply_failed": "apply", "dismissed": ""}

    def _swipe_line_drawn(self, event) -> None:
        """Bus subscriber: what the swipe line shows (``_swipe_shown``), from each state published to it, whoever
        publishes it -- the operator's swipe, an Apply, the switch's fault, Dismiss.  A verdict sets it where it is
        published (``_swipe_on_result``, ``_swipe_notify``)."""
        if isinstance(event, api.SettingsSwipeProgress) and event.state in self._SWIPE_LINE_TAKEN:
            self._swipe_shown = self._SWIPE_LINE_TAKEN[event.state]
            self._swipe_line_said = str(event.text)

    def _swipe_notify(self, kind: str, payload: Dict) -> None:
        """The seamless switch's and the background swipe's events -> the swipe line beside the button, a toast,
        an alert (a failure only).  Never the health line: only a switch that failed is a fault (the readiness row,
        ``swipe_switch.health()``)."""
        text = str(payload.get("text", ""))
        if kind == "suggest" and payload.get("again") and self._swipe_shown not in ("background", ""):
            # named again, said silently: redrawn on its own line or a free one, never over what the operator must
            # still read -- his swipe running or its verdict, an Apply or its failure.  The suggestion stands
            # (``swipe_bg.suggestion``): a later look that names it draws it once the line is free
            return
        if kind == "suggest":
            self._swipe_shown = "background"
            res = dict(payload.get("result") or {})
            # a line that no longer invites (« ... - not confirmed at the last look (HH:MM) »: no winner) is
            # information, in the normal colour, without Apply; Dismiss stays for « not now »
            res["switch"] = payload.get("winner") is not None
            res["winner"] = payload.get("winner")
            res["auto"] = {k: payload.get(k) for k in ("kind", "level", "text", "seamless", "why_not_auto",
                                                       "winner")}
            sug = self.swipe_bg.suggestion
            # advice with its Apply button beside it (which Apply: ``_swipe_apply_hint``); while this build holds
            # that Apply back, advice only: no Apply on it, Dismiss for « not now »
            if res["winner"] is not None and not swipe_auto_apply_released():
                res["advice_only"] = True
            elif sug is not None:
                res.update(self._swipe_apply_hint(sug["winner_c"]))
            self.bus.publish(api.SettingsSwipeResult(res, ""))
            if not payload.get("again"):                  # said once: a look naming it again redraws the line only
                self.bus.publish(api.Toast(f"A better model may be available - see 'Try other settings' "
                                           f"({NOTE_THE_LINE})", 6.0, (255, 200, 100)))
        elif kind == "switching":
            # an automatic switch: information, in the green of the operator's own Apply -- only a failure is an
            # alert (red)
            self.bus.publish(api.Toast(text, 6.0, (120, 220, 140)))
            self.bus.publish(api.SettingsSwipeProgress("auto_switching", text, 0.5))
        elif kind == "switched":
            if payload.get("auto"):                       # the operator's Apply has its own line (_swipe_switch_done)
                self.bus.publish(api.SettingsSwipeProgress("auto_switched", text, 1.0))
            # the fault went with it; a ban may still hold: Dismiss stays on screen until it goes
            self.bus.publish(api.SettingsSwipeHold(bool(self.swipe_switch.fault) or self.swipe_bg.held()))
        elif kind == "fault":
            self.bus.publish(api.Alert("swipe_failed", text))
            self.bus.publish(api.SettingsSwipeProgress("apply_failed", text, 0.0))
            self.bus.publish(api.SettingsSwipeHold(True))         # Dismiss stays until it is pressed
        elif kind == "cleared":
            if self._swipe_shown == "background":         # never over the operator's own verdict
                self.bus.publish(api.SettingsSwipeProgress("auto_cleared", text, 0.0))

    def _swipe_reload_pending(self) -> bool:
        """The STANDBY reload of an Apply is queued and not over (its outcome comes within seconds; ten minutes on,
        it is not waited for: ``_swipe_apply_done``'s bound)."""
        pend = self._swipe_pending_apply
        return pend is not None and time.monotonic() - float(pend[3]) < 600.0

    def _swipe_apply_under_way(self) -> bool:
        """P7 sguard (F3): an Apply must not start now -- a seamless switch is asked, loading, swapping or on its
        first frames (the operator's Apply, the way back), an Apply's reload is queued, or a model loads."""
        m = self.models
        return bool(self.swipe_switch.busy() or self._swipe_reload_pending() or m._model_loading
                    or m._pending_model_switch is not None or getattr(m, "_setting_request", None) is not None)

    def _swipe_model_id(self) -> int:
        """The live model object's identity (``LiveSetting.model_id``), read cheaply once a frame."""
        return id(self.models.model)

    def _swipe_frame_tick(self) -> None:
        """Each loop tick, before the commands are drained (``MainLoop._tick``): the last live frame, when it ran in
        RUN, recorded for the Apply's re-check and handed to the watch after a slower model's Apply
        (``BackgroundSwipe.frame_seen``) -- whose end may switch back.  A few comparisons a frame; never raises."""
        try:
            end = self.swipe_bg.frame_seen(self.processor, self._swipe_model_id(),
                                           self.system_state == SystemState.RUN)
        except Exception as exc:  # noqa: BLE001 - the show goes on
            say(f"[SwipeAuto] the frame watch failed: {type(exc).__name__}: {exc}")
            return
        if end is None:
            return
        self._autosave_touch()            # #t-080: the watched model's keys are no longer held back
        try:
            if end["verdict"] == "back":
                self._swipe_way_back(end)
            elif end["verdict"] == "kept":
                self._swipe_watch_kept(end)
        except Exception as exc:  # noqa: BLE001
            say(f"[SwipeAuto] the way back failed: {type(exc).__name__}: {exc}")

    def _swipe_watch_kept(self, end) -> None:
        """The watched model's frames held the floor for the whole watch: its line, if it still shows the watch,
        says what runs and to Save, as any Apply's."""
        new = end["new_c"]
        if self._swipe_shown == "apply" and "its frames are checked for" in self._swipe_line_said:
            self.bus.publish(api.SettingsSwipeProgress(
                "applied", f"running {new.label}, the swipe's pick - Save the project to keep it", 1.0))

    @staticmethod
    def _swipe_over(end) -> str:
        """« with x @ 1280 the frames ran over the 15 fps floor (<why>) »: the watch's end in the way back's words."""
        return (f"with {end['new_c'].label} the frames ran over the {1000.0 / end['floor_ms']:.0f} fps floor "
                f"({end['why']})")

    def _swipe_watched_line(self, new) -> str:
        """The line while a slower model's frames are watched: what runs, and not to Save before the watch's end."""
        from core.config import SWIPE_WATCH_S
        return (f"running {new.label}, the swipe's pick - its frames are checked for "
                f"{SWIPE_WATCH_S:.0f} s of RUN, then Save the project to keep it")

    def _swipe_saved(self) -> None:
        """A Save of the project went (``ConfigManager.on_saved``): when (P7 sguard2, G3 -- a Save between a slower
        model's Apply and its way back wrote that model: the way back then says to Save again)."""
        self._swipe_save_t = time.monotonic()
        self._swipe_save_n += 1

    def _swipe_way_back(self, end, retried: bool = False) -> None:
        """The watched model's frames crossed the floor: back to the model that was running -- held beside it as
        the automatic swipe's second model, so the seamless switch without a load.  A return to what ran, never a
        new choice: no confidence, nothing saved (a Save after it writes what runs).  When it cannot go (that model
        is no longer loaded beside it, a switch under way): THE swipe fault says so, and what to do.  Never silent
        (P7 sguard2, G2): Auto set off does not hold it back (``_swipe_switch_held``), and one abandoned by the
        switch is asked once more (``retried``), then said as a fault (``_swipe_way_back_done``)."""
        new, back = end["new_c"], end["back_to_c"]
        over = self._swipe_over(end)
        say(f"[SwipeAuto] {over}: going back to {back.label}" + (" (asked again)" if retried else ""))
        why = (None if self.swipe_bg.holds(back) else f"{back.label} is no longer loaded beside it") or \
            self.swipe_switch.busy()
        if why is None:
            why = self.swipe_bg.request_switch(
                back, f"back to {back.label} ({over})", todo=WAY_BACK_TODO, way_back=True,
                on_done=lambda ok, text: self._swipe_way_back_done(ok, text, end, retried))
        if why:
            self.swipe_switch.fail(f"{over} and going back to {back.label} failed before it began ({why}): "
                                   f"{new.label} still runs - {WAY_BACK_TODO}")

    def _swipe_way_back_done(self, ok: bool, text: str, end, retried: bool = False) -> None:
        """The way back ran (the loop thread; its abandon before the swap: the switch's worker).  Failed: the
        switch's fault says it, with the way back's instruction (``WAY_BACK_TODO``); overtaken by a load: nothing
        to say (another setting runs).  P7 sguard2 (G2): abandoned by the switch without a fault -- the live setting
        moved between its request and the swap (a cell excluded, the ROI, an enhancement dial, a stale plate) --
        while the slower model still runs: asked once more, and if that one does not happen either, THE swipe fault
        says so (never a silent « then Save » line over a model that runs over the floor).  Done: the line and a
        toast say so -- « Save the project again » when a Save since the Apply wrote the slower model (G3)."""
        new, back = end["new_c"], end["back_to_c"]
        over = self._swipe_over(end)
        if not ok:
            if self.swipe_switch.fault is not None or self._swipe_model_id() != end.get("model_id"):
                return
            why = text.split(": ", 1)[1] if text.startswith("not switched to ") and ": " in text else text
            if not retried:
                say(f"[SwipeAuto] the way back to {back.label} did not happen ({why}): asked once more")
                self._swipe_way_back(end, retried=True)
                return
            self.swipe_switch.fail(f"{over} and going back to {back.label} failed before it began ({why}): "
                                   f"{new.label} still runs - {WAY_BACK_TODO}")
            return
        self._sync("combo", "imgsz", str(int(back.imgsz)))
        since = end.get("since")
        saved = since is not None and self._swipe_save_n > int(since)   # a Save after the press (counted, not timed)
        # the project file still holds the slower model after a Save since the Apply: Save again (it writes what runs)
        said = (f"back to {back.label}: {over} - Save the project again (it was saved with {new.label})" if saved else
                f"back to {back.label}: {over} - nothing to do")
        say(f"[Swipe] {said}")
        self.bus.publish(api.SettingsSwipeProgress("applied", said, 1.0))
        self.bus.publish(api.Toast(said, 8.0, (255, 200, 100)))

    def _swipe_set_confidence(self, conf: float) -> None:
        """The recommended confidence is the winner model's own calibrated seed: it becomes the Drops/Ghosts
        dial's anchor (what Calibrate's sensitivity_conf_seed is), the dial keeps its position, and the
        confidence and MOG2 varThreshold follow from the macro exactly as a dial move does -- at 50 the
        confidence IS the recommended one and varThreshold its calibrated anchor.  The confidence slider
        shows what runs (``_cb_sensitivity_change`` syncs it)."""
        self._sensitivity_conf_seed = float(conf)
        self._cb_sensitivity_change(self.sensitivity)

    # ------------------------------------------------------------------
    # Known-N auto-tune (K1) — phase ④ advanced
    # ------------------------------------------------------------------
    def _cb_run_known_n(self):
        """Phase-④ known-N auto-tune: joint coord-descent over the per-scene
        detection knobs (τ / θ_s / θ_m / tracker_max_age) against this project's
        labelled scenarios, on the GPU+TRT cache. Runs in a SEPARATE process on a
        daemon thread, posting a KnownNResult. STANDBY-gated (a live RUN keeps the
        GPU/model). Several minutes (it rebuilds the τ-sweep caches)."""
        if self.system_state == SystemState.RUN:
            self.bus.publish(api.Toast(
                "Known-N tune runs in STANDBY (stop the show first).", 4.0,
                (255, 200, 100)))
            return
        threading.Thread(target=self._run_known_n, name="KnownNTune",
                         daemon=True).start()
        self.bus.publish(api.Toast(
            "Known-N tune: searching vs known counts (several min)...", 5.0,
            (120, 170, 220)))
        self._warn_offline_transform("Known-N tune")

    def _run_known_n(self):
        """Background worker: subprocess known_n.py --dry-run on the current
        project, posting a KnownNResult and stashing the tuned knobs for Apply."""
        import subprocess
        import tempfile
        from pathlib import Path
        try:
            project = self.configs._current_project
            kn_py = Path(__file__).resolve().parent.parent / "tests" / "known_n.py"
            with tempfile.TemporaryDirectory() as td:
                out = Path(td) / "known_n.json"
                proc = subprocess.run(
                    [sys.executable, str(kn_py), "--project", project,
                     "--dry-run", "--out", str(out)],
                    capture_output=True, text=True, timeout=2400)
                if not out.exists():
                    tail = (proc.stderr or proc.stdout or "")[-400:]
                    self.bus.publish(api.KnownNResult(
                        {}, error=f"known-N failed (rc={proc.returncode}): {tail}"))
                    return
                result = json.loads(out.read_text())
            self._known_n_tuned = result.get("final")
            self.bus.publish(api.KnownNResult(result))
            self.bus.publish(api.Toast(
                f"Known-N done: {result.get('baseline_score')}→"
                f"{result.get('tuned_score')} ({result.get('delta'):+.3f}) "
                "— review + Apply", 8.0, (120, 220, 140)))
        except subprocess.TimeoutExpired:
            self.bus.publish(api.KnownNResult({}, error="known-N timed out (>40 min)"))
        except Exception as e:  # noqa: BLE001
            print(f"[KnownN] failed: {e}")
            self.bus.publish(api.KnownNResult({}, error=str(e)[:200]))

    def _cb_apply_known_n(self):
        """Apply the last known-N tune: a profile-aware timestamped SAVE
        (confidence → active profile; θ_s/θ_m/tracker_max_age → shared) plus a
        live push of the tuned keys onto the running session."""
        from core import config_schema
        knobs = getattr(self, "_known_n_tuned", None)
        if not knobs:
            self.bus.publish(api.Toast(
                "No known-N result to apply yet — run it first.", 3.0,
                (255, 180, 80)))
            return
        project = self.configs._current_project
        latest = self.configs.config_store.latest_for_project(project)
        base = self.configs.config_store.load(latest) if latest else {}
        structured = config_schema.migrate(base or {})
        active = structured.get("active_profile", config_schema.DEFAULT_PROFILE)
        prof = structured.setdefault("profiles", {}).setdefault(active, {})
        for k, v in knobs.items():
            (prof if k in config_schema.PROFILE_KEYS else structured)[k] = v
        path = self.configs.config_store.save(project, structured)
        self._apply_config_without_model(dict(knobs))
        print(f"[KnownN] applied tune live + saved -> {path}")
        self.bus.publish(api.Toast(
            f"Known-N applied + saved ({', '.join(knobs)}).", 7.0, (120, 220, 140)))

    # Keyboard shortcuts live in ui/adapter.py (_handle_key) since Phase 3:
    # runtime effects arrive as commands, GUI-local toggles stay in the adapter.

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------
    def run(self) -> int:
        """Run the session: startup → tick loop → shutdown. Returns the
        process exit code (non-zero = the launcher offers Restart).

        The whole driver lives in runtime/main_loop.py as explicit tick
        stages (DECOMPOSITION_PLAN Phase 4); WallDanceApp is the
        composition root: wiring, command handlers, lifecycle."""
        return MainLoop(self).run()


def main():
    # Persistent log first, so everything after it (incl. a native crash via
    # faulthandler) survives the launcher window and is readable remotely.
    from core.config import APP_LOG_ENABLED, APP_LOG_KEEP
    if APP_LOG_ENABLED:
        try:
            from services import app_log
            repo = Path(__file__).resolve().parents[2]
            app_log.install(repo / "logs", keep=APP_LOG_KEEP,
                            header=f"[AppLog] WallDance start {time.strftime('%Y-%m-%d %H:%M:%S')} "
                                   f"{app_version()} argv={sys.argv[1:]}")
        except Exception as e:  # noqa: BLE001 - logging must never stop the app
            print(f"[AppLog] disabled: {e}")
    parser = argparse.ArgumentParser(description="WallDance")
    parser.add_argument("--project", help="Load the latest config for this project at startup")
    parser.add_argument("--config", help="Load a specific config file at startup")
    parser.add_argument("--slot", type=int, help="Start playback from the given recording slot")
    parser.add_argument(
        "--recording-index",
        type=int,
        default=0,
        help="Playback history index for the chosen slot (0 = latest)",
    )
    parser.add_argument(
        "--speed",
        type=float,
        default=1.0,
        help="Initial playback speed for startup review mode",
    )
    parser.add_argument(
        "--paused",
        action="store_true",
        help="Start playback paused",
    )
    parser.add_argument(
        "--play-at-frame",
        type=int,
        help="Seek to this frame immediately after playback starts",
    )
    parser.add_argument(
        "--pause-at-frame",
        type=int,
        help="Automatically pause playback when this frame is reached",
    )
    args = parser.parse_args()

    startup_review = ReviewStartupOptions(
        config_path=args.config,
        project=args.project,
        slot=args.slot,
        recording_index=max(0, args.recording_index),
        playback_speed=max(0.1, args.speed),
        paused=args.paused,
        play_at_frame=args.play_at_frame,
        pause_at_frame=args.pause_at_frame,
    )

    app = WallDanceApp(startup_review=startup_review)
    exit_code = app.run()
    if exit_code:
        sys.exit(exit_code)


if __name__ == "__main__":
    main()
