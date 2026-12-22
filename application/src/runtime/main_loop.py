"""The WallDance session driver: startup -> tick loop -> shutdown.

DECOMPOSITION_PLAN §5 Phase 4: ``WallDanceApp.run()`` moved here verbatim and
split into named tick stages; the old in-loop ``continue`` statements became
early stage returns. Statement order inside and across stages is exactly the
historical order -- NO reordering (the loop's ordering dependencies are
intentional; see the ops-heartbeat and camera-retry comments below).

Tick anatomy (one iteration of ``MainLoop.run()``):

    heartbeat -> drain commands -> pumps -> ui input -> acquire -> process
    -> preview -> events -> record -> render

A stage that consumes the tick (pending switch executed, camera waiting,
TRT reload queued, no composable preview input, ...) ends it early --
identical control flow to the old ``continue`` paths.

State split: cadence/diagnostic counters only the loop ever touched moved
onto ``MainLoop``; everything also read or written by command handlers,
controllers, or UI ports stays on the app and is reached through
``LoopHost`` (the explicit inventory of the loop's surface).
"""
from __future__ import annotations

import os
import time
import traceback
from pathlib import Path
from collections import deque
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Protocol

import cv2
import numpy as np

from core.config import (
    CAMERA_FPS,
    CAMERA_HEIGHT,
    CAMERA_WIDTH,
    IDS_MAX_FPS,
    IDS_USE_GPU_DIRECT,
    LIGHT_CHANGE_MIN_SAMPLES,
    LIGHT_CHANGE_S,
    OPS_HEIGHT_MIN_SAMPLES,
    OPS_HEIGHT_WINDOW_S,
    OPS_TICK_ERROR_ALERT_INTERVAL_S,
    OPS_TICK_ERROR_EXIT_STREAK,
    PROJECT_PICKER_ON_START,
    REMOTE_API_ENABLED,
    REMOTE_API_HOST,
    REMOTE_API_PORT,
    REMOTE_API_STATUS_INTERVAL_S,
    REMOTE_API_TOKEN_FILE,
    WEB_MONITOR_ENABLED,
    WEB_MONITOR_HOST,
    WEB_MONITOR_JPEG_QUALITY,
    WEB_MONITOR_MAX_FPS,
    WEB_MONITOR_PORT,
)
from core.config_store import sanitize_project_name
from core.pipeline import ScaledTrack
from core.visualization import BallSizer, draw_dancer, draw_slot
from runtime import api
from runtime.api import SystemState
from services.web_monitor import WebMonitor
from services import app_log
from services.remote_api import RemoteApi, load_or_create_token
from core.config_store import PROJECTS_DIR
from core.ops_monitor import Alert
from core import points_report
from core.version import app_version
from services import crash_marker
from core import gc_policy

_REPO = Path(__file__).resolve().parents[3]


def _safe(fn, default=None):
    """Call ``fn()`` for best-effort diagnostics; never raises."""
    try:
        return fn()
    except Exception:  # noqa: BLE001
        return default


class UiClientPort(Protocol):
    """The UI surface the loop drives (the DPG adapter today; any client
    satisfying this can host the runtime)."""

    def create_gui(self, config: Dict) -> None: ...

    def setup_viewport(self, roi) -> None: ...

    def is_running(self) -> bool: ...

    # Wait-path render (wraps toast expiry) vs bare loop-tail/pump render --
    # the split is deliberate, see ui/adapter.py.
    def render_frame(self) -> None: ...

    def render_frame_raw(self) -> None: ...

    def consume_layout_change(self) -> Optional[tuple]: ...

    def destroy(self) -> None: ...


class LoopHost(Protocol):
    """The exact WallDanceApp surface the main loop drives.

    Everything listed here is *shared* -- also read or written by command
    handlers, controllers, or UI ports outside the loop -- and therefore
    stays on the app. State only the loop touches lives on ``MainLoop``.
    """

    # command/event seam
    api: Any                  # runtime.api.RuntimeAPI
    bus: Any                  # runtime.api.EventBus
    ui: UiClientPort
    system_state: Any         # SystemState mirror (gates processing)
    running: bool

    # runtime controllers + the ui-side ROI/mask editor (never imported here)
    cameras: Any              # CameraController
    models: Any               # ModelController
    configs: Any              # ConfigManager
    recording: Any            # RecordingController
    calibration: Any          # CalibrationFlows
    roi: Any                  # ui.roi_mask_editor.RoiMaskEditor

    # core objects
    camera: Any               # CameraManager
    unified_camera: Any       # Optional[UnifiedCamera]
    _use_unified_camera: bool
    recorder: Any             # VideoRecorder
    processor: Any            # FrameProcessor
    enhancer: Any             # ImageEnhancer
    tracker: Any              # DancerTracker
    settings: Any             # ProcessingSettings

    # ops cluster (objects stay app-owned: controllers pause/resume them)
    _health: Any              # HealthMonitor
    _watchdog: Any            # LoopWatchdog
    _web_monitor: Any         # Optional[WebMonitor]; created by _startup()

    # preview / display state
    preview: Any              # PreviewGeometry
    preview_enabled: bool
    preview_stride: int
    preview_fps_cap: bool
    input_fps_cap: bool
    _input_fps_cap_interval: float
    _pending_preview_resize: bool
    show_skeleton: bool
    show_keypoints: bool
    show_bbox: bool
    show_trails: bool
    show_ids: bool
    show_ball: bool

    # OSC / stats payload
    osc_enabled: bool
    osc_ip: str
    osc_port: int
    _ui_camera_type: str

    # per-session metrics + frame stashes (shared with command handlers)
    frame_count: int
    last_fps_time: float
    fps: float
    timing: Dict[str, float]
    latency_ms: float
    last_tracked: List[ScaledTrack]
    _total_frame_count: int
    _last_raw_frame: Optional[np.ndarray]
    _last_review_frame: Optional[np.ndarray]

    # startup
    _startup_review: Any      # ReviewStartupOptions

    def _get_gui_config(self) -> Dict: ...


@dataclass
class _Tick:
    """Per-iteration locals carried between tick stages (the old ``run()``
    body locals, unchanged in meaning)."""

    frame: Optional[np.ndarray] = None
    gpu_tensor: Any = None  # GPU tensor path for IDS camera, None for playback/OpenCV
    camera_read_ms: float = 0.0
    preview_source_frame: Optional[np.ndarray] = None
    display_frame_num: int = 0
    process_wall_ms: float = 0.0
    display_frame: Optional[np.ndarray] = None
    tracked: List[ScaledTrack] = field(default_factory=list)
    gui_stats_ms: float = 0.0
    # Set by the preview stage when this tick's timing should feed the
    # [Budget]/[PerfSpike] log; the render stage prints it once dpg_render /
    # gui_stats are in the dict (PERF-11: printing in the preview stage meant
    # the GUI tail was never reported -- the next tick overwrote it first).
    log_timing: bool = False


class MainLoop:
    """Runs one WallDance session against a ``LoopHost``."""

    def __init__(self, app: LoopHost, logs_dir: Optional[Path] = None):
        self.app = app
        # Loop-internal cadence/diagnostic state (moved from
        # WallDanceApp.__init__ in Phase 4 -- nothing else touches it).
        self._last_input_frame_time = 0.0
        self._last_preview_upload_time = 0.0
        self._last_gpu_stats_time = app.last_fps_time
        self._last_spike_log_time = 0.0
        self._last_diag_log_time = 0.0
        self._last_fresh_preview_time = time.time()
        self._last_fresh_frame_time = time.time()
        self._last_preview_stalled_state = False
        self._last_ops_tick = 0.0
        self._last_render_t = 0.0        # perf_counter of the last DPG render
        # M3 (#t-030 ④): (playing, processor) the output clock was last installed for
        self._clock_owner: tuple = (False, None)
        # Rolling (t, raw det height px) samples for the staleness alarm (⑤d)
        self._height_samples: deque = deque()
        # Rolling (t, live / empty-wall-snapshot brightness) samples for the light-change alert
        self._light_samples: deque = deque()
        self._light_plate_id = None
        self._rec_ui_update_counter = 0
        # Crash hygiene (audit 2026-10 ARCH-6): <repo>/logs holds the crash
        # marker; consecutive-failure streaks decide "transient, skip the
        # frame" vs "persistent, exit cleanly".
        self._logs_dir = Path(logs_dir) if logs_dir is not None else _REPO / "logs"
        self._proc_fail_streak = 0       # consecutive frame-processing failures
        self._tick_fail_streak = 0       # consecutive failures in other stages
        self._failures_since_report = 0
        self._last_failure_report: Optional[float] = None
        self._last_failure: Optional[tuple] = None   # (where, exception text, traceback)
        self._failure_t: Dict[str, float] = {}       # E2: alert kind -> its last failure (monotonic), until cleared
        self._fatal: Optional[str] = None            # set => clean exit, marker written
        self._previous_crash: Optional[Dict] = None
        self._marker_project: Optional[str] = None

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------
    def run(self) -> int:
        """Run one session; returns the process exit code (0 = normal quit,
        2 = startup failed, 3 = stopped after a persistent tick failure).

        Shutdown (recordings finalised, servers stopped, tracker log
        flushed) runs on EVERY exit path, including an uncaught exception,
        which additionally leaves ``logs/last_crash.json`` for the next start.
        """
        app = self.app
        self._previous_crash = crash_marker.begin_session(
            self._logs_dir, log_path=app_log.current_log_path(),
            version=_safe(app_version))
        if self._previous_crash is not None:
            print(crash_marker.format_report(self._previous_crash)[0])
        exit_code = 0
        try:
            if not self._startup():
                return 2
            print("Starting main loop...")
            app.running = True
            app._watchdog.start()
            while app.running and app.ui.is_running():
                self._guarded_tick()
            if self._fatal is not None:
                where, exc_text, tb = self._last_failure or ("", "", "")
                self._write_crash_marker(self._fatal, exc_text, tb)
                exit_code = 3
        except BaseException as exc:
            if not isinstance(exc, (KeyboardInterrupt, SystemExit)):
                self._write_crash_marker(
                    "uncaught exception in the main loop",
                    f"{type(exc).__name__}: {exc}", traceback.format_exc())
            raise
        finally:
            self._shutdown()
            crash_marker.end_session(self._logs_dir)
        return exit_code

    def _guarded_tick(self) -> None:
        """One tick inside the exception boundary (ARCH-6). A failure in any
        stage outside frame processing (pumps, preview, events, record,
        render) is reported and the rest of the tick skipped; only a
        persistent streak ends the session (cleanly)."""
        collected = _safe(lambda: gc_policy.POLICY.collected_n)     # P6: see the finally
        try:
            self._tick()
        except Exception as exc:  # noqa: BLE001 - the boundary is the point
            self._tick_fail_streak += 1
            self._on_failure("tick", exc, self._tick_fail_streak)
        else:
            self._tick_fail_streak = 0
        finally:
            # P6: the tick's live frame, if one ran, is over (its OSC out, its screen drawn): where an engine
            # the switch lets go delays no output (``FrameProcessor.frame_ended``).  Not after a tick in which the
            # collector policy ran a full collection (core/gc_policy.py, 120-175 ms at this same tail): the two
            # would stack in one gap between frames; the release goes at the end of the next tick without one
            if collected is None or _safe(lambda: gc_policy.POLICY.collected_n) == collected:
                _safe(getattr(getattr(self.app, "processor", None), "frame_ended", None) or (lambda: None))

    def _startup(self) -> bool:
        """Bring the session up: camera -> GUI -> project -> recording UI ->
        web monitor. False = fatal (project/model load failed)."""
        app = self.app
        print("Detecting cameras...")
        app.cameras._do_camera_refresh()

        print(f"Opening camera {app.camera.state.source}...")
        if not app.cameras._attempt_camera_connect(app.camera.state.source):
            print(f"Warning: Camera {app.camera.state.source} not available, app will start without camera")

        print("Initializing GUI...")
        app.ui.create_gui(app._get_gui_config())
        app.ui.setup_viewport(app.roi)
        app.roi._sync_roi_ui()

        # Project startup (unified switch path). A deliberate picker (ROADMAP §7B)
        # unless a CLI override (--project / config path), the kiosk env var, or
        # the config flag says to auto-load the last project.
        last_project = app.configs.config_store.read_last_project()
        startup_config = None
        if app._startup_review.config_path:
            startup_config = os.path.abspath(app._startup_review.config_path)
        elif app._startup_review.project:
            startup_config = app.configs.config_store.latest_for_project(
                sanitize_project_name(app._startup_review.project)
            )
        cli_override = startup_config is not None
        autolaunch_env = os.environ.get(
            "WALLDANCE_AUTOLAUNCH_LAST", "").lower() in ("1", "true", "yes")
        show_picker = PROJECT_PICKER_ON_START and not cli_override and not autolaunch_env

        if show_picker and app.configs.config_store.list_projects():
            # Nothing loads until the operator picks (or "Start blank"); the
            # picker queues a project switch handled by the main loop.
            print("Showing startup project picker")
            app.configs._show_startup_project_picker()
        else:
            if startup_config is None and last_project:
                startup_config = app.configs.config_store.latest_for_project(last_project)
            if startup_config:
                print(f"Loading project: {last_project or os.path.basename(startup_config)}")
                if not app.configs._execute_project_switch(startup_config):
                    print("ERROR: Failed to load project. Exiting.")
                    return False
            elif not app.models._load_default_model_startup():
                print("ERROR: Failed to load model. Exiting.")
                return False

        # Initialize recording UI
        app.recorder.set_project(app.configs._current_project)
        app.recording._update_recording_ui()
        app.recording._apply_startup_review_mode()

        # Show CPU fallback badge immediately if GPU is not available
        if app.processor:
            app.bus.publish(api.ComputeModeBadge(app.processor.gpu_fallback_reason or ""))
            if app.processor.gpu_fallback_reason:
                app.bus.publish(api.Toast(
                    "/!\\ Running on CPU - no GPU acceleration",
                    6.0, (255, 120, 120)))

        # Smartphone monitor (focus + IR-lighting assist). Best-effort: a
        # failure here must never stop the app. See docs/ROADMAP.md (P0).
        if WEB_MONITOR_ENABLED:
            try:
                app._web_monitor = WebMonitor(
                    port=WEB_MONITOR_PORT,
                    host=WEB_MONITOR_HOST,
                    jpeg_quality=WEB_MONITOR_JPEG_QUALITY,
                    max_fps=WEB_MONITOR_MAX_FPS,
                )
                if not app._web_monitor.start():
                    app._web_monitor = None
            except Exception as e:  # noqa: BLE001 - monitor is non-critical
                print(f"[WebMonitor] disabled (startup error): {e}")
                app._web_monitor = None

        # Remote ops API (REMOTE_OPS): loopback-only, reached over an SSH
        # tunnel. Best-effort like the monitor: never blocks the show.
        if REMOTE_API_ENABLED:
            try:
                repo = Path(__file__).resolve().parents[3]
                app._remote = RemoteApi(
                    app.api, app.bus,
                    token=load_or_create_token(Path(REMOTE_API_TOKEN_FILE)),
                    roots={"projects": Path(PROJECTS_DIR), "logs": repo / "logs"},
                    state_fn=lambda: app.system_state.name.lower(),
                    log_path_fn=app_log.current_log_path,
                    snapshot_fn=lambda: (app._web_monitor.get_jpeg()
                                         if app._web_monitor is not None else None),
                    host=REMOTE_API_HOST,
                    port=int(os.environ.get("WD_REMOTE_API_PORT", REMOTE_API_PORT)),
                    version=app_version(),
                    allow_quit=os.environ.get("WD_REMOTE_ALLOW_QUIT") == "1")
                app._remote.support = getattr(app, "support_line", None)   # S1b: the support line
                # Remote control in RUN starts enabled in every launch since 11/12
                # (#t-081, Thomas); the operator's toggle still turns it off.
                # WD_REMOTE_CONTROL=1 (DEV-slot launches) is kept for old scripts.
                if os.environ.get("WD_REMOTE_CONTROL") == "1":
                    app._remote.control_enabled = True
                if not app._remote.start():
                    app._remote = None
            except Exception as e:  # noqa: BLE001 - remote API is non-critical
                print(f"[RemoteApi] disabled (startup error): {e}")
                app._remote = None

        # After the project load, so the toast lands on the live UI.
        self._toast_previous_crash()
        # U3 (#t-029): the app is up, the live model warm -- no full collection by itself from here on; the
        # start-up one now, before the first RUN frame (core/gc_policy.py).
        gc_policy.start()
        return True

    def _shutdown(self):
        """Tear the session down (order preserved from run()).

        Runs from ``run()``'s ``finally`` -- also after a crash or a startup
        failure -- so every step is isolated: one failing teardown must not
        skip the next (above all the recording finalise)."""
        app = self.app

        def step(name, fn):
            try:
                fn()
            except Exception as e:  # noqa: BLE001 - keep tearing down
                print(f"[Shutdown] {name} failed: {type(e).__name__}: {e}")

        def stop_web_monitor():
            if app._web_monitor is not None:
                app._web_monitor.stop()
                app._web_monitor = None

        def stop_remote():
            if getattr(app, "_remote", None) is not None:
                app._remote.stop()
                app._remote = None

        def release_camera():
            if app.camera.cap is not None:
                app.camera.cap.release()

        # A3 (#t-024): the watchdog first -- its stack timer cancelled before any slow step (the live plate
        # saved with wait=True, a recording finalised), so a long teardown never writes a « Timeout » dump.
        step("watchdog stop", app._watchdog.stop)
        # Final drain: commands queued during the last frame (notably Quit,
        # which flushes/closes the tracker logger) must still execute --
        # gui.stop() ends the dpg loop before the next tick would drain them.
        step("command drain", app.api.drain)
        # #t-080: a change still waiting for its few seconds is saved now (a quit right after it keeps it)
        step("autosave", lambda: getattr(getattr(app, "configs", None), "autosave", None) is not None
             and app.configs.autosave.flush())
        # Crash path: Quit never ran, so flush/close the tracker JSONL here
        # (idempotent after Quit).
        step("tracker log flush", lambda: app.tracker.logger.close())
        # A2 ②: a quit keeps the live plate of its last seconds, not of the last minute-save
        step("live plate save", lambda: getattr(app, "_save_live_plate", lambda wait: None)(wait=True))
        step("rope source close",                                              # #t-092: its thread
             lambda: getattr(app.processor, "close_rope_source", lambda: None)())
        step("web monitor stop", stop_web_monitor)
        step("remote API stop", stop_remote)
        step("recorder close", app.recorder.close)
        step("camera release", release_camera)
        step("UI destroy", app.ui.destroy)
        print("WallDance stopped.")

    # ------------------------------------------------------------------
    # Crash hygiene (ARCH-6)
    # ------------------------------------------------------------------
    def _on_frame_error(self, exc: BaseException) -> bool:
        """Frame-processing boundary: a CUDA/TRT/tracker/OSC error on one
        frame skips that frame instead of ending the show. Returns False
        (ends the tick, like the other early-return paths). A persistent
        fault (e.g. a dead CUDA context) still ends the session, cleanly,
        after OPS_TICK_ERROR_EXIT_STREAK consecutive failures."""
        self._proc_fail_streak += 1
        self._on_failure("frame processing", exc, self._proc_fail_streak)
        try:
            self.app.ui.render_frame()   # keep the UI (and the alert) alive
        except Exception:  # noqa: BLE001
            pass
        return False

    def _on_failure(self, where: str, exc: BaseException, streak: int) -> None:
        """Account one failure: remember it for the crash marker, report it
        (console traceback + operator alert, rate-limited), and request a
        clean exit once the streak says the fault is persistent."""
        tb = traceback.format_exc()
        exc_text = f"{type(exc).__name__}: {exc}"
        self._last_failure = (where, exc_text, tb)
        self._failures_since_report += 1
        now = time.monotonic()
        self._failure_t["frame_error" if where == "frame processing" else "tick_error"] = now   # E2
        if (self._last_failure_report is None
                or now - self._last_failure_report >= OPS_TICK_ERROR_ALERT_INTERVAL_S):
            n = self._failures_since_report
            self._failures_since_report = 0
            self._last_failure_report = now
            print(f"[Error] {where} failed ({n} since the last report, "
                  f"{streak} in a row) - skipping this frame:\n{tb.rstrip()}")
            short = exc_text if len(exc_text) <= 120 else exc_text[:117] + "..."
            self._emit_ops_alert(Alert(
                "frame_error" if where == "frame processing" else "tick_error",
                f"{where} error, frame skipped: {short}",
                {"where": where, "streak": streak, "count": n}))
        if streak >= OPS_TICK_ERROR_EXIT_STREAK and self._fatal is None:
            self._fatal = (f"persistent {where} failure: {streak} consecutive "
                           f"errors (last: {exc_text})")
            print(f"[Fatal] {self._fatal} - stopping cleanly (recordings "
                  "finalised, logs flushed, crash marker written)")
            self.app.running = False

    def _toast_previous_crash(self) -> None:
        if self._previous_crash is not None:
            toast = crash_marker.format_report(self._previous_crash)[1]
            self.app.bus.publish(api.Toast(toast, 15.0, (255, 80, 80)))

    def _write_crash_marker(self, reason: str, exc_text: str, tb: str) -> None:
        app = self.app
        state = _safe(lambda: app.system_state.name)
        project = _safe(lambda: app.configs._current_project)
        path = crash_marker.write_crash(
            self._logs_dir, reason=reason, exception=exc_text,
            traceback_text=tb, project=project, state=state,
            log_path=app_log.current_log_path(), version=_safe(app_version))
        if path is not None:
            print(f"[Crash] {reason} - details written to {path}")

    # ------------------------------------------------------------------
    # One tick
    # ------------------------------------------------------------------
    def _tick(self):
        app = self.app
        self._ops_heartbeat()
        # P7 sguard: the last live frame of RUN, recorded before the commands (an Apply's re-check reads it) and
        # handed to the frame watch after a slower model's Apply (which may switch back) -- cheap, never raises
        getattr(app, "_swipe_frame_tick", lambda: None)()
        # The single command execution point (Phase 3 seam): everything
        # the UI queued since the last tick runs here, on this thread.
        app.api.drain()
        self._tick_remote()
        self._live_plate_minute()
        getattr(app, "_readiness_auto_tick", lambda: None)()   # H3: readiness at start and after Calibrate
        getattr(app, "_fit_input_tick", lambda: None)()        # #t-070: the input fitted to the zone, its line
        getattr(app, "_autosave_tick", lambda: None)()         # #t-080: the project saves itself after a change
        getattr(app, "_dancer_band_tick", lambda: None)()      # #t-050 ②: the dancer's height at the network, live
        getattr(getattr(app, "calibration", None), "dancer_watch", lambda: None)()   # X4: a step whose frames stop
        if self._tick_pumps():
            return
        self._tick_ui_input()
        t = self._tick_acquire()
        if t is None:
            return
        if not self._tick_process(t):
            return
        if not self._tick_preview(t):
            return
        self._tick_events(t)
        self._tick_record()
        self._tick_render(t)

    def _tick_remote(self) -> None:
        """~2 Hz: snapshot runtime state for the remote API's /status and
        keep the operator's REMOTE chip in sync. Cheap, never raises."""
        app = self.app
        remote = getattr(app, "_remote", None)
        if remote is None:
            return
        getattr(getattr(app, "ui", None), "serve_window_shot", lambda r: None)(remote)   # S1c: /window.jpg
        now = time.monotonic()
        if now - getattr(self, "_remote_t", 0.0) < REMOTE_API_STATUS_INTERVAL_S:
            return
        self._remote_t = now
        try:
            remote.publish_status(app._remote_status())
            active, who = remote.client_active()
            key = (active, remote.control_enabled)
            if key != getattr(self, "_remote_chip", None):
                self._remote_chip = key
                app.bus.publish(api.RemoteStatus(active, remote.control_enabled, who))
        except Exception as e:  # noqa: BLE001 - observation must not stop the show
            print(f"[RemoteApi] status snapshot failed: {e}")
        hit = getattr(remote, "hit_rate", None)      # S1a: the live hit rate (services/live_watch.py)
        if hit is not None:
            hit.feed_from(getattr(app, "processor", None))

    def _tick_pumps(self) -> bool:
        """Deferred-work pumps (project switch, playback event, camera
        refresh/retry, TRT build, model switch, load wait). True = the pump
        consumed this tick (the old ``continue``)."""
        app = self.app
        # Handle pending project switch (deferred from callback)
        # This is the unified path for project/config switching
        if app.configs._pending_project_switch is not None:
            config_filepath = app.configs._pending_project_switch
            app.configs._pending_project_switch = None
            app.configs._execute_project_switch(config_filepath)
            return True  # Restart loop after switch

        # Handle pending playback events (deferred from decoder thread)
        pending_playback_event = app.recording._drain_pending_playback_event()
        if pending_playback_event is not None:
            app.recording._handle_playback_start_event(pending_playback_event)
            return True  # Restart loop after tracker/session reset

        # Handle pending camera refresh (deferred from callback)
        if app.cameras._pending_camera_refresh:
            app.cameras._pending_camera_refresh = False
            app.cameras._do_camera_refresh()
            return True  # Restart loop after refresh

        if (
            not app.recorder.is_playing
            and not app.camera.state.is_open
            and app.cameras._next_camera_retry_time > 0.0
            and time.perf_counter() >= app.cameras._next_camera_retry_time
        ):
            app.cameras._attempt_camera_connect(app.camera.state.source)
            return True

        # Handle pending TRT build request (user clicked TRT checkbox, engine doesn't exist)
        if app.models._drain_pending_trt_build():
            return True  # Restart loop after build prompt

        # Handle pending model switch (deferred from callback to avoid race condition)
        if app.models._drain_pending_model_switch():
            return True  # Restart loop after model switch

        # Skip processing while model is loading/switching
        if app.models._model_loading or app.recording.source_transitioning:
            app.ui.render_frame_raw()
            time.sleep(0.016)  # ~60 FPS UI update
            return True

        # P6: a seamless model switch (the operator's Apply or the automatic swipe's), between two frames: no
        # camera close, no pause -- the tick goes on to the next frame with the new model
        switch = getattr(app, "swipe_switch", None)
        if switch is not None:
            try:
                switch.drain()
            except Exception as e:  # noqa: BLE001 - the old model keeps running
                print(f"[SwipeAuto] switch failed: {type(e).__name__}: {e}")
        return False

    def _tick_ui_input(self):
        """ROI/mask mouse polling + preview-resize/layout maintenance."""
        app = self.app
        app.roi._poll_roi_mouse_interaction()
        app.roi._update_roi_drag_from_mouse()
        app.roi._poll_mask_mouse_interaction()

        if app._pending_preview_resize and app.bus.ui_ready:
            app.bus.publish(api.PreviewResize(app.preview.width, app.preview.height))
            app._pending_preview_resize = False

        # Process layout changes (viewport resize or camera dimension change)
        layout = app.ui.consume_layout_change()
        if layout is not None:
            new_scale, cam_w, cam_h = layout
            cam_w = cam_w or CAMERA_WIDTH
            cam_h = cam_h or CAMERA_HEIGHT
            app.preview.render_scale = new_scale
            app.preview.width = max(1, int(cam_w * new_scale))
            app.preview.height = max(1, int(cam_h * new_scale))
            if app.processor:
                app.processor.set_preview_size(app.preview.width, app.preview.height)
            app._pending_preview_resize = True

    def _tick_acquire(self) -> Optional[_Tick]:
        """Acquire stage: one frame (or GPU tensor) from playback or camera,
        plus ROI source clamp + raw-frame stash. None ends the tick (waiting,
        reconnecting, playback rollover -- the old ``continue`` paths)."""
        app = self.app
        # Get frame from appropriate source
        frame = None
        gpu_tensor = None  # GPU tensor path for IDS camera, None for playback/OpenCV
        camera_read_ms = 0.0
        preview_source_frame = None

        if app.recorder.is_playing:
            self._sync_output_clock(True)     # M3: a take plays on its own clock
            # Read from video file
            frame = app.recorder.read_frame()
            if frame is not None:
                preview_source_frame = frame
                self._stall_take_frame()      # the take's silences, as B1's replay (D34)
            if frame is None:
                # No new frame yet -- decoder paces at video FPS, so we
                # wait briefly to avoid spinning and re-processing the
                # same frame (which would speed up playback and waste GPU).
                if app.recorder.is_playback_active:
                    self._render_while_waiting()
                    time.sleep(0.005)
                    return None
                # Decoder thread exited -- playback truly ended
                app.recorder.go_live()
                # Restart IDS acquisition (was stopped when playback started)
                if app._use_unified_camera and app.unified_camera is not None:
                    app.unified_camera.start_acquisition()
                if app.unified_camera and app.unified_camera.is_open:
                    app.bus.publish(api.CameraDimensions(
                        app.unified_camera.width, app.unified_camera.height))
                app.recording._update_recording_ui()
                return None
        else:
            self._sync_output_clock(False)    # M3: the camera on the wall clock
            # Read from camera - with safety checks for sudden disconnection
            # Use UnifiedCamera if available (supports IDS + OpenCV)
            if app._use_unified_camera and app.unified_camera is not None:
                camera_ready = app.unified_camera.is_open and not app.unified_camera.has_error()
            else:
                try:
                    camera_ready = app.camera.state.is_open and not app.camera.has_capture_error()
                except Exception:
                    camera_ready = False

            if not camera_ready:
                self._stall_not_live()        # camera lost: as before (D34)
                if app.camera.state.is_open:
                    # Capture/acquisition error while the camera is still
                    # marked open (e.g. the IDS acquisition thread died
                    # after 100 consecutive errors). The retry pump only
                    # runs when is_open is False, so without this the loop
                    # idles here forever with a green badge. Funnel into
                    # the existing reconnect state machine.
                    print("[Camera] Capture error while marked open - scheduling reconnect")
                    app.cameras._mark_camera_unavailable(app.camera.state.source,
                                                         close_active=True)
                    app.cameras._schedule_camera_retry(delay=0.5)
                    return None
                app.ui.render_frame()
                # Still update GPU stats periodically when waiting for camera
                self._update_gpu_stats_if_due()
                time.sleep(0.033)
                return None

            if app.cameras._ids_stream_timed_out():
                self._stall_not_live()
                print("[Camera] IDS stream stalled, reconnecting silently")
                app.cameras._mark_camera_unavailable(app.camera.state.source, close_active=True)
                app.cameras._schedule_camera_retry(delay=0.5)
                return None

            # Read frame (BGR numpy or GPU tensor for IDS)
            gpu_tensor = None
            frame = None
            camera_read_ms = 0.0

            try:
                _cam_t0 = time.perf_counter()
                if app._use_unified_camera and app.unified_camera is not None:
                    if (
                        IDS_USE_GPU_DIRECT
                        and app.cameras._is_ids_camera_active()
                        and app.processor.gpu_path_active
                        and app.models._model_loaded
                    ):
                        ret, gpu_tensor = app.unified_camera.read_gpu()
                    else:
                        ret, frame = app.unified_camera.read()
                else:
                    ret, frame = app.camera.read()
                camera_read_ms = (time.perf_counter() - _cam_t0) * 1000.0
            except Exception as e:
                print(f"Camera read exception: {e}")
                ret, frame, gpu_tensor = False, None, None
                camera_read_ms = 0.0

            # ret=False means camera error, ret=True with frame=None means still initializing
            if not ret:
                self._stall_not_live()
                print("Camera read failed, marking as unavailable")
                app.cameras._mark_camera_unavailable(app.camera.state.source, close_active=True)
                app.cameras._schedule_camera_retry(delay=0.5)
                app.ui.render_frame()
                # Update GPU stats
                self._update_gpu_stats_if_due()
                return None

            # Camera is open but no frame yet (still initializing) - skip this iteration
            if frame is None and gpu_tensor is None:
                self._log_runtime_diag_if_stalled(
                    camera_read_ms=camera_read_ms,
                    process_wall_ms=0.0,
                    preview_new=False,
                    frame_available=False,
                    gpu_tensor_available=False,
                    camera_waiting=True,
                )
                self._stall_keepalive()       # a camera stall: keep OSC alive (D34)
                self._render_while_waiting()
                # Update GPU stats periodically
                self._update_gpu_stats_if_due()
                time.sleep(0.01)
                return None

            if frame is not None:
                preview_source_frame = frame
            elif gpu_tensor is not None and app.unified_camera is not None:
                preview_source_frame = app.unified_camera.get_last_cpu_frame()

            self._stall_frame()               # a new live frame: ends a stall, if any (D34)

            # Input FPS cap: wait if too soon since last processed frame
            if app.input_fps_cap and (frame is not None or gpu_tensor is not None):
                now = time.perf_counter()
                elapsed = now - self._last_input_frame_time
                if elapsed < app._input_fps_cap_interval:
                    remaining = app._input_fps_cap_interval - elapsed
                    app.ui.render_frame()
                    time.sleep(remaining)
                self._last_input_frame_time = time.perf_counter()

            # Update frame acquisition timestamp for stall detection.
            # Must happen here (not just in diag callback) because the diag
            # heartbeat may fire from a "waiting" iteration where frame=None.
            self._last_fresh_frame_time = time.time()

            # Recording is handled via camera callback thread - no write_frame here

        if preview_source_frame is not None:
            src_h, src_w = preview_source_frame.shape[:2]
            if (src_w, src_h) != app.roi.state.source_size:
                app.roi._clamp_roi_to_source(src_w, src_h, sync_ui=True)
        elif gpu_tensor is not None:
            _, _, src_h, src_w = gpu_tensor.shape
            if (src_w, src_h) != app.roi.state.source_size:
                app.roi._clamp_roi_to_source(src_w, src_h, sync_ui=True)

        # Stash raw frame for BG capture and Calibrate's exposure servo (before any
        # processing). Works for both camera and playback sources; on the GPU path
        # (IDS read_gpu) `frame` is None and the raw frame is the camera's CPU copy --
        # without it the servo measured a stale frame (2026-10-08: the startup picker's
        # 1920x1080 webcam frame drove the IDS exposure to its 0.2 ms minimum).
        raw_frame = frame if frame is not None else preview_source_frame
        if raw_frame is not None:
            app._last_raw_frame = raw_frame

        return _Tick(frame=frame, gpu_tensor=gpu_tensor,
                     camera_read_ms=camera_read_ms,
                     preview_source_frame=preview_source_frame)

    def _tick_process(self, t: _Tick) -> bool:
        """Process stage: YOLO + tracking via the pipeline (RUN / calibration)
        or the STANDBY preview path. False ends the tick (TRT-mismatch reload
        queued, no processable input)."""
        app = self.app
        should_process = True

        # Skip YOLO inference if model not loaded
        if not app.models._model_loaded or app.models.model is None:
            should_process = False

        # Skip YOLO inference if not in RUN state (Phase 3 gating).
        # Exception: a scene calibration forces YOLO on (even in Standby /
        # during playback) so it can measure detection heights, and so does a
        # "Capture empty wall" in progress (its frames are fed by the processing
        # path; the Calibrate phase is used in Standby).
        if (app.system_state != SystemState.RUN
                and not app.calibration._calibrating and not app.calibration._calibrating2
                and getattr(app.processor, "_plate_capture", None) is None):
            should_process = False

        # Phase 0: compute display frame number for tracker logging
        # (set outside should_process so overlay works even in STANDBY)
        if app.recorder.is_playing:
            t.display_frame_num = app.recorder.status.playback_frame
        else:
            app._total_frame_count += 1
            t.display_frame_num = app._total_frame_count

        if should_process:
            process_wall_ms = 0.0

            try:
                _proc_t0 = time.perf_counter()
                _need_preview = app.preview_enabled and (app.frame_count % app.preview_stride == 0)
                if t.gpu_tensor is not None:
                    # Pass cached CPU frame for MOG2 motion detection
                    _raw_frame = None
                    if app.unified_camera is not None:
                        _raw_frame = app.unified_camera.get_last_cpu_frame()
                    tracked, display_frame, timing, latency_ms = app.processor.process_gpu_direct(
                        t.gpu_tensor, need_preview=_need_preview, frame_number=t.display_frame_num,
                        raw_frame=_raw_frame
                    )
                elif t.frame is not None:
                    tracked, display_frame, timing, latency_ms = app.processor.process(
                        t.frame, need_preview=_need_preview, frame_number=t.display_frame_num
                    )
                else:
                    time.sleep(0.001)
                    return False
                process_wall_ms = (time.perf_counter() - _proc_t0) * 1000.0
            except AssertionError as exc:
                if app.models.model_manager.is_using_tensorrt() and app.models._is_trt_input_size_mismatch_error(exc):
                    base_name = app.models.current_model_name
                    print(f"[TRT] Detected engine/input size mismatch during switch: {exc}")
                    print(f"[TRT] Queuing safe reload for {base_name}@{app.settings.imgsz}...")
                    if app.models.model_manager.engine_exists(base_name):
                        app.models._pending_trt_switch = True
                    else:
                        app.models._pending_trt_switch = False
                        app.bus.publish(api.TrtCheckbox(False))
                        app.bus.publish(api.Toast(
                            f"No TRT for {app.settings.imgsz}px, using PyTorch",
                            3.0, (255, 200, 100)))
                    app.models._pending_model_switch = base_name
                    app.models._model_loading = True
                    app.models._model_loaded = False
                    time.sleep(0.01)
                    return False
                return self._on_frame_error(exc)
            except Exception as exc:  # noqa: BLE001 - per-frame boundary (ARCH-6)
                return self._on_frame_error(exc)
            self._proc_fail_streak = 0
            app.last_tracked = tracked
            self._points_frame = getattr(self, "_points_frame", 0) + 1   # F4h: a frame processed (_points_sent)
            if display_frame is not None:
                app._last_review_frame = display_frame.copy()
            elif t.preview_source_frame is not None:
                app._last_review_frame = t.preview_source_frame.copy()
            app.timing = timing
            app.timing["camera_read"] = t.camera_read_ms
            app.timing["process_wall"] = process_wall_ms
            app.latency_ms = latency_ms
            if app.calibration._calibrating:
                app.calibration._step_calibration(tracked, process_wall_ms)
            elif app.calibration._calibrating2:
                app.calibration._step_calib2(tracked, process_wall_ms)
        else:
            process_wall_ms = 0.0
            # No processing (STANDBY mode) - show preview without YOLO.
            # For IDS GPU-direct: use cached CPU frame instead of expensive
            # GPU→CPU download which causes PCIe/USB3 contention.
            if t.gpu_tensor is not None:
                # Use CPU-cached frame from read_gpu() -- zero GPU download
                if app.unified_camera is not None:
                    cached = app.unified_camera.get_last_cpu_frame()
                    if cached is not None:
                        display_frame = cached
                    else:
                        display_frame = None
                else:
                    display_frame = None
            elif t.frame is not None:
                # Apply BG subtraction in STANDBY mode too (for preview)
                standby_frame = t.frame
                if (app.settings.bg_subtract_enabled and
                        app.processor.bg_subtractor.has_reference):
                    standby_frame = app.processor.bg_subtractor.apply_cpu(
                        t.frame, app.settings.bg_subtract_sensitivity
                    )

                should_enhance = app.settings.enhance_enabled
                if should_enhance and not app.settings.enhance_lite and not app.settings.enhance_force:
                    # Check brightness threshold (same logic as pipeline)
                    gray = cv2.cvtColor(standby_frame, cv2.COLOR_BGR2GRAY)
                    brightness = float(np.mean(gray))
                    if brightness >= app.settings.brightness_threshold:
                        should_enhance = False

                if should_enhance:
                    if app.settings.enhance_lite:
                        display_frame = app.enhancer.enhance_simple(standby_frame)
                    else:
                        display_frame, _ = app.enhancer.enhance(standby_frame)
                else:
                    display_frame = standby_frame.copy()
            else:
                display_frame = None
            tracked = app.last_tracked

        t.process_wall_ms = process_wall_ms
        t.display_frame = display_frame
        t.tracked = tracked
        return True

    def _tick_preview(self, t: _Tick) -> bool:
        """Preview stage: compose + publish the preview frame (stride/rate
        gated) + the stall diagnostics that ride on it. False ends the tick
        (no composable preview input -- the old ``continue`` paths)."""
        app = self.app
        if app.preview_enabled and (app.frame_count % app.preview_stride == 0):
            timing = dict(app.timing) if app.timing else {}

            # Determine whether a fresh preview frame is available.
            # GPU pipeline sets timing['preview_new'] based on its rate limiter.
            # For CPU pipeline or when no timing, fall back to FPS cap check.
            if 'preview_new' in timing:
                preview_new = timing['preview_new']
            elif app.preview_fps_cap:
                now_pv = time.time()
                preview_new = (now_pv - self._last_preview_upload_time) >= 0.1
            else:
                preview_new = True

            preview_input_available = t.display_frame is not None or (
                (not app.settings.roi_enabled) and t.preview_source_frame is not None
            )
            if preview_new and preview_input_available:
                render_w, render_h = app.preview.width, app.preview.height

                if app.settings.roi_enabled and t.preview_source_frame is not None:
                    src_h, src_w = t.preview_source_frame.shape[:2]
                elif app.settings.roi_enabled:
                    src_w, src_h = app.roi.state.source_size
                elif 'original_w' in timing and 'original_h' in timing:
                    src_w = int(timing['original_w'])
                    src_h = int(timing['original_h'])
                else:
                    preview_base = t.display_frame if t.display_frame is not None else t.preview_source_frame
                    if preview_base is None:
                        return False
                    src_h, src_w = preview_base.shape[:2]

                if app.settings.roi_enabled:
                    preview_base = app.roi._compose_roi_preview(
                        t.display_frame, src_w, src_h, render_w, render_h)
                else:
                    preview_base = t.display_frame if t.display_frame is not None else t.preview_source_frame

                if preview_base is None:
                    return False

                # Resize preview source to render target
                dh, dw = preview_base.shape[:2]
                if dw == render_w and dh == render_h:
                    preview_frame = np.ascontiguousarray(preview_base)
                else:
                    preview_frame = cv2.resize(preview_base, (render_w, render_h))

                # Push the CLEAN preview (pre-overlay) to the smartphone
                # monitor so focus/lighting metrics are not polluted by the
                # skeleton/bbox overlays. update_frame() copies internally.
                if app._web_monitor is not None:
                    app._web_monitor.update_frame(preview_frame)

                scale_x = render_w / src_w if src_w > 0 else 1.0
                scale_y = render_h / src_h if src_h > 0 else 1.0

                if scale_x != 1.0 or scale_y != 1.0:
                    scaled_tracks = []
                    for track in t.tracked:
                        scaled_tracks.append(
                            ScaledTrack(
                                track_id=track.track_id,
                                keypoints=track.keypoints * np.array([scale_x, scale_y]),
                                confidence=track.confidence,
                                bbox=track.bbox * np.array([scale_x, scale_y, scale_x, scale_y]),
                                history=[pt * np.array([scale_x, scale_y]) for pt in track.history],
                                velocity=track.velocity * np.array([scale_x, scale_y]),
                            )
                        )
                    thickness_scale = min(scale_x, scale_y)
                else:
                    scaled_tracks = t.tracked
                    thickness_scale = 1.0

                preview_t0 = time.perf_counter()
                if app.settings.roi_enabled:
                    app.roi._draw_roi_mask(preview_frame, src_w, src_h)
                app.roi._draw_exclusion_overlay(preview_frame, src_w, src_h)
                # Identity slots (CONT-6): the ids OSC sends are D1..Dn (state
                # colour); the tracker's internal ids become T<n>.
                slot_tracks = (getattr(app.processor, "last_emitted", None)
                               if getattr(app.settings, "identity_slots_enabled", False)
                               else None)
                for track in scaled_tracks:
                    draw_dancer(
                        preview_frame,
                        track,
                        show_skeleton=app.show_skeleton,
                        show_keypoints=app.show_keypoints,
                        show_bbox=app.show_bbox,
                        show_trail=app.show_trails,
                        show_id=app.show_ids,
                        thickness_scale=thickness_scale,
                        id_prefix="T" if slot_tracks is not None else "D",
                    )
                if slot_tracks:
                    sizer = getattr(self, "_ball_sizer", None)
                    if sizer is None:
                        sizer = self._ball_sizer = BallSizer()
                    now = time.monotonic()
                    show_ball = getattr(app, "show_ball", True)
                    for st in slot_tracks:
                        draw_slot(preview_frame, st, scale_x, scale_y, thickness_scale,
                                  show_ball=show_ball,
                                  ball_scale=sizer.scale(int(st.track_id), st, src_h, now))
                # (the yellow person-height ruler left the preview: the height is dynamic, height guard)
                # Phase 0: frame number overlay (top-right)
                self._draw_frame_number_overlay(preview_frame, t.display_frame_num)
                if app.settings.roi_enabled:
                    app.roi._draw_roi_note(preview_frame, src_w, src_h)
                app._last_review_frame = preview_frame.copy()
                preview_draw_ms = (time.perf_counter() - preview_t0) * 1000
                upload_t0 = time.perf_counter()
                app.bus.publish(api.PreviewFrame(preview_frame))
                preview_upload_ms = (time.perf_counter() - upload_t0) * 1000
                self._last_preview_upload_time = time.time()
                timing["preview_draw"] = preview_draw_ms
                timing["preview_upload"] = preview_upload_ms
                app.timing = timing
                t.log_timing = True  # [Budget]/[PerfSpike] printed after render (PERF-11)
                self._log_runtime_diag_if_stalled(
                    camera_read_ms=t.camera_read_ms,
                    process_wall_ms=t.process_wall_ms,
                    preview_new=bool(preview_new),
                    frame_available=t.display_frame is not None,
                    gpu_tensor_available=t.gpu_tensor is not None,
                    camera_waiting=False,
                )
            else:
                # No fresh preview -- still log diagnostics
                self._log_runtime_diag_if_stalled(
                    camera_read_ms=t.camera_read_ms,
                    process_wall_ms=t.process_wall_ms,
                    preview_new=False,
                    frame_available=(t.frame is not None or t.display_frame is not None),
                    gpu_tensor_available=t.gpu_tensor is not None,
                    camera_waiting=False,
                )
        else:
            if app.timing:
                app.timing["preview_draw"] = 0.0
                app.timing["preview_upload"] = 0.0
                t.log_timing = True  # [Budget]/[PerfSpike] printed after render (PERF-11)
                self._log_runtime_diag_if_stalled(
                    camera_read_ms=t.camera_read_ms,
                    process_wall_ms=t.process_wall_ms,
                    preview_new=False,
                    frame_available=t.frame is not None,
                    gpu_tensor_available=t.gpu_tensor is not None,
                    camera_waiting=False,
                )
        return True

    def _tick_events(self, t: _Tick):
        """Events stage: FPS bookkeeping + StatsTick / BgStatus on the bus."""
        app = self.app
        app.frame_count += 1
        now = time.time()
        if now - app.last_fps_time >= 1.0:
            app.fps = app.frame_count / (now - app.last_fps_time)
            app.frame_count = 0
            app.last_fps_time = now
        self._update_gpu_stats_if_due(now)

        # Get brightness from pipeline timing (already calculated there)
        # Fall back to enhancer status if not available
        brightness = app.timing.get("brightness", 0)
        if brightness == 0:
            brightness = app.enhancer.get_status().get("brightness", 0)
        enhance_bypassed = (
            app.settings.enhance_enabled
            and not app.settings.enhance_lite
            and brightness >= app.settings.brightness_threshold
        )
        _stats_t0 = time.perf_counter()
        sent = self._points_sent("stats")     # F4h: what this tick's frame sent on OSC (None: nothing)
        app.bus.publish(api.StatsTick(dict(
            fps=app.fps,
            # F4h: the points OSC sends (a held slot counts), not the tracker's reported tracks
            **points_report.stats_fields(sent, t.tracked),
            slots_text=self._slots_text(sending=sent is not None),
            latency_ms=app.latency_ms,
            brightness=brightness,
            timing=app.timing,
            input_res=(app.camera.state.width, app.camera.state.height),
            preview_tex=(app.preview.width, app.preview.height),
            model_name=app.models.current_model_name,
            yolo_imgsz=app.settings.imgsz,
            preview_enabled=app.preview_enabled,
            preview_render_scale=app.preview.render_scale,
            osc_enabled=app.osc_enabled,
            osc_ip=app.osc_ip,
            osc_port=app.osc_port,
            camera_running=app.camera.state.is_open,
            camera_reconnecting=app.cameras._camera_reconnecting,
            camera_type=app._ui_camera_type,
            enhance_bypassed=enhance_bypassed,
            gpu_fallback_reason=app.processor.gpu_fallback_reason or "",
        )))
        t.gui_stats_ms = (time.perf_counter() - _stats_t0) * 1000.0

        # Output latency (Track X).  Published on change (incl. fps drift) so the
        # phase-⑥ readout and /walldance/meta/latency_ms stay current without
        # per-frame spam.  The single /walldance/dancer/* stream is lagged by
        # L frames when L>1, so latency = L / fps; 0 when L=1 (causal/live).
        # While L>1 but fps isn't known yet (startup / stall) the latency is
        # "pending": the readout shows it, but we DON'T assert a misleading 0 ms
        # on /walldance/meta/latency_ms.
        s = app.settings
        lag_active = int(getattr(s, "output_smoothing_l", 1)) > 1
        pending = lag_active and app.fps <= 0
        latency_ms = (int(s.output_smoothing_l) / app.fps * 1000.0
                      if lag_active and app.fps > 0 else 0.0)
        # osc_enabled is part of the key so an OSC off→on toggle (with L/fps
        # unchanged) re-asserts /walldance/meta/latency_ms — a reconnecting
        # consumer must re-learn the stream delay even if nothing else moved.
        key = (round(latency_ms, 1), lag_active, pending, bool(app.osc_enabled))
        if getattr(app, "_output_latency_pub", None) != key:
            app._output_latency_pub = key
            app.bus.publish(api.OutputLatency(latency_ms, lag_active))
            if app.osc_enabled and app.processor.osc is not None and not pending:
                app.processor.osc.send_latency_ms(latency_ms)

        # Update BG subtraction status (piggyback on stats update cycle)
        bg = app.processor.bg_subtractor
        if bg.has_reference:
            fg_ratio = app.timing.get("bg_fg_ratio", bg.foreground_ratio)
            is_mismatched = app.timing.get("bg_mismatched", bg.is_mismatched)
            app.bus.publish(api.BgStatus(
                True, app.settings.bg_subtract_enabled,
                fg_ratio, is_mismatched))

    def _points_sent(self, reader: str):
        """F4h: the points OSC sends now, for one reader (« stats » each tick, « health » once a second): what
        the last processed frame put out (points_report.sent_tracks), or None when no frame was processed since
        this reader last asked (STANDBY, a model reload, the camera down: the processor's record is stale)."""
        n = getattr(self, "_points_frame", 0)
        seen = self.__dict__.setdefault("_points_seen", {})
        fresh = n != seen.get(reader, 0)
        seen[reader] = n
        return points_report.sent_tracks(self.app.processor) if fresh else None

    def _slots_text(self, sending: bool = True) -> str:
        """Phase-6 'Dancer IDs' readout: each slot's state + the belt status."""
        proc = self.app.processor
        settings = self.app.settings
        if not getattr(settings, "identity_slots_enabled", False):
            return "ids: raw tracker ids (stable ids off)"
        try:
            states = proc.slot_states()
            states = getattr(proc, "sent_slot_states", lambda s: s)(states)   # #t-092: the ids OSC sends
            belt = proc.belt_status
        except Exception:  # noqa: BLE001 - a readout must never stop the loop
            return ""
        return points_report.slots_text(states, belt, settings.max_dancers, sending)   # F4h: the states in words

    def _tick_record(self):
        """Record stage: periodic recording-UI refresh + pause-at-frame.
        (Recording itself rides the camera callback thread, not the loop.)"""
        app = self.app
        # Update recording UI periodically (every 10 frames to avoid overhead)
        self._rec_ui_update_counter += 1
        if self._rec_ui_update_counter >= 10:
            self._rec_ui_update_counter = 0
            app.recording._update_recording_ui()
        app.recording._maybe_pause_at_target_frame()
        app.recording._tick_camlog()

    def _tick_render(self, t: _Tick):
        """Render stage: one UI frame + GUI overhead into the timing dict."""
        app = self.app
        _dpg_t0 = time.perf_counter()
        app.ui.render_frame_raw()
        self._last_render_t = time.perf_counter()
        _dpg_render_ms = (self._last_render_t - _dpg_t0) * 1000.0

        # Inject GUI overhead into timing dict for spike logging
        if app.timing:
            app.timing["dpg_render"] = _dpg_render_ms
            app.timing["gui_stats"] = t.gui_stats_ms
            if 'camera_read_ms' not in app.timing:
                app.timing["camera_read"] = t.camera_read_ms
        if t.log_timing:
            self._log_timing_spikes_if_any(app.timing)
        # U3 (#t-029): a full collection only here, between two frames, never with a dancer on the wall.
        gc_policy.app_tick(app, t.tracked)

    # ------------------------------------------------------------------
    # Loop-only helpers (moved verbatim from WallDanceApp in Phase 4)
    # ------------------------------------------------------------------
    # The frame-wait paths poll every 5-10 ms; rendering on every poll (vsync
    # is off) meant up to ~100+ DPG renders/s between frames, each one a full
    # ImGui draw + preview-texture upload -- GPU/CPU taken from the show (and
    # from TouchDesigner on the same laptop) for nothing.  60 Hz is plenty for
    # an idle UI; the per-frame render at the tick tail is unaffected.
    IDLE_RENDER_MIN_INTERVAL_S = 1.0 / 60.0

    # ------------------------------------------------------------------
    # Camera stalls (D34, core/camera_stall.py via FrameProcessor)
    # ------------------------------------------------------------------
    def _camera_period_s(self) -> float:
        """1 / the live camera's target fps: the IDS acquisition runs at
        min(CAMERA_FPS, IDS_MAX_FPS) (20 fps), an OpenCV camera at CAMERA_FPS."""
        fps = float(CAMERA_FPS)
        if _safe(self.app.cameras._is_ids_camera_active, False):
            fps = min(fps, float(IDS_MAX_FPS))
        return 1.0 / max(1.0, fps)

    def _stall_frame(self) -> None:
        """A new live camera frame: tell the processor (it ends a stall, if any)."""
        proc = getattr(self.app, "processor", None)
        if proc is None or not hasattr(proc, "note_camera_frame"):
            return
        removed = proc.note_camera_frame(time.perf_counter(), self._camera_period_s())
        if isinstance(removed, float) and removed > 0.0:
            st = proc.stall.last_stall or {}
            print(f"[CameraStall] {st.get('silence_s', 0.0):.2f} s without a frame: hold clocks "
                  f"paused {removed:.2f} s, OSC re-sent {st.get('resends', 0)}x "
                  f"(#{proc.stall.stalls})")

    def _stall_keepalive(self) -> None:
        """The live camera has no new frame: during a stall, re-send the last OSC frame."""
        proc = getattr(self.app, "processor", None)
        if proc is not None and hasattr(proc, "osc_keepalive"):
            proc.osc_keepalive(time.perf_counter())

    def _sync_output_clock(self, playing: bool) -> None:
        """M3 (#t-030 ④): the output stage (slot coast timers, One-Euro, hold clocks) reads
        the take's own clock while a take plays -- the recorder's ``playback_clock``, the clock
        B1's offline replay installs -- and the wall clock live.  Installed once per change of
        source or processor; the stall clock forgets across the switch."""
        proc = getattr(self.app, "processor", None)
        if self._clock_owner[0] == playing and self._clock_owner[1] is proc:
            return
        self._clock_owner = (playing, proc)
        setter = getattr(proc, "set_output_clock", None)
        if callable(setter):
            clock = getattr(self.app.recorder, "playback_clock", None)
            setter(clock if playing and callable(clock) else time.perf_counter)
        self._stall_not_live()

    def _stall_take_frame(self) -> None:
        """A new frame of a take: its time through the stall clock, as B1's replay does -- a
        silence the take holds (its ``.frames.csv``) pauses the hold clocks as the live camera's
        did; a take without one runs on ``index / fps`` and holds none."""
        proc = getattr(self.app, "processor", None)
        if proc is None or not hasattr(proc, "note_camera_frame"):
            return
        rec = self.app.recorder
        fps = float(getattr(rec.status, "playback_fps", 0.0) or 0.0)
        t = rec.playback_clock()
        st = getattr(proc, "stall", None)
        if st is not None and hasattr(st, "waiting"):
            st.waiting(t)     # the take's silence, seen as the live loop's polls saw the camera's
        proc.note_camera_frame(t, (1.0 / fps) if fps > 0 else None)

    def _stall_not_live(self) -> None:
        proc = getattr(self.app, "processor", None)
        if proc is not None and hasattr(proc, "camera_not_live"):
            proc.camera_not_live()

    def _render_while_waiting(self) -> None:
        now = time.perf_counter()
        if now - self._last_render_t >= self.IDLE_RENDER_MIN_INTERVAL_S:
            self._last_render_t = now
            self.app.ui.render_frame()

    def _update_gpu_stats_if_due(self, now: Optional[float] = None, interval_s: float = 1.0):
        """Update top-bar GPU stats at a fixed cadence without affecting FPS timing."""
        app = self.app
        if not app.bus.ui_ready:
            return
        t = now if now is not None else time.time()
        if t - self._last_gpu_stats_time >= interval_s:
            self._last_gpu_stats_time = t
            app.bus.publish(api.GpuStats())

    def _ops_heartbeat(self):
        """Watchdog beat + 1 Hz health tick.

        Must run on EVERY main-loop iteration - including the camera-down /
        no-frame continue paths, which never reach the FPS block at the loop
        tail. That guarantee is what lets the camera-down alert keep ringing
        during an outage.
        """
        app = self.app
        app._watchdog.beat()
        self._health_line_frame()             # H2: signal (a), on each newly processed frame
        now = time.time()
        if now - self._last_ops_tick < 1.0:
            return
        self._last_ops_tick = now
        self._poll_osc_alert()
        self._clear_quiet_failures()           # E2: a frame/tick error entry goes after a quiet report interval
        self._note_project_for_crash_marker()
        in_run = bool(app.bus.ui_ready and app.system_state == SystemState.RUN)
        # Person-height staleness input (⑤d): 1 Hz sample of RAW detection
        # heights (pre-size-gate, original-space px) over a rolling window.
        for h in getattr(app.processor, "last_raw_det_heights", ()):
            self._height_samples.append((now, h))
        self._height_proposal_tick()          # #t-082: the height guard proposes (D29), the operator decides
        cutoff = now - OPS_HEIGHT_WINDOW_S
        while self._height_samples and self._height_samples[0][0] < cutoff:
            self._height_samples.popleft()
        height_median = None
        height_gate = None
        if len(self._height_samples) >= OPS_HEIGHT_MIN_SAMPLES:
            ph = float(app.settings.person_height_px)
            height_gate = (ph * float(app.settings.person_height_min_ratio),
                           ph * float(app.settings.person_height_max_ratio))
            height_median = float(np.median([h for _t, h in self._height_samples]))
        light_median, light_ref = self._light_median(now)
        picture_dn = self._picture_level(now)     # H2: « no light » (HealthMonitor.tick)
        self._plate_tick()
        self._ropes_tick()                    # #t-092: the « ropes » status line
        self._reference_tick(in_run)          # H4 (#t-063): the references watched, off the frame path
        try:
            alerts = app._health.tick(
                now,
                fps=app.fps,
                n_tracked=len(app.last_tracked),
                in_run=in_run,
                model_ready=app.models._model_loaded and not app.models._model_loading,
                camera_open=app.camera.state.is_open,
                camera_reconnecting=app.cameras._camera_reconnecting,
                playback_active=app.recorder.is_playing,
                n_over_cap=app.tracker.last_over_cap,
                height_median=height_median,
                height_gate=height_gate,
                light_ratio=light_median,
                light_ref=light_ref,
                picture_dn=picture_dn,
                points=points_report.points_summary(self._points_sent("health")),   # F4h: what OSC sends
                height_proposal=getattr(getattr(app.processor, "height_proposal", None), "value", None),   # #t-082
            )
        except Exception as e:  # noqa: BLE001 - monitoring must never kill the loop
            print(f"[Alert] health tick failed: {e}")
            return
        for alert in alerts:
            self._emit_ops_alert(alert)
        for kind in app._health.pop_cleared():
            app.bus.publish(api.AlertCleared(kind))
        self._health_line_tick(in_run)        # H2: the one health line, once a second

    def _latest_raw_frame(self):
        """The newest raw frame on the CPU: the camera's (the IDS GPU path keeps a CPU copy), else
        the one the loop stashed (playback, OpenCV cameras)."""
        app = self.app
        cam = getattr(app, "unified_camera", None)
        if cam is not None and getattr(cam, "is_open", False) and not app.recorder.is_playing:
            try:
                frame = cam.get_last_cpu_frame()
            except Exception:  # noqa: BLE001 - monitoring only
                frame = None
            if frame is not None:
                return frame
        return getattr(app, "_last_raw_frame", None)

    def _light_median(self, now: float):
        """Live / empty-wall-snapshot brightness (FrameProcessor.light_ratio) sampled at 1 Hz in
        standby and RUN alike -> (median of the last LIGHT_CHANGE_S or None, snapshot stamp).
        Paused while Calibrate runs or a snapshot is being captured (the remedy at work), and
        while no frames flow; restarted when the snapshot changes."""
        app = self.app
        proc = app.processor
        det = getattr(proc, "_fg_detector", None)
        plate_id = id(getattr(det, "plate", None)) if det is not None else None
        busy = (bool(getattr(app.calibration, "_calibrating", False))
                or getattr(proc, "_plate_capture", None) is not None)
        if busy or plate_id != self._light_plate_id:
            self._light_samples.clear()
            self._light_plate_id = plate_id
        flowing = bool(app.camera.state.is_open or app.recorder.is_playing)
        if not busy and flowing:
            try:
                ratio = proc.light_ratio(self._latest_raw_frame())
            except Exception:  # noqa: BLE001 - monitoring must never kill the loop
                ratio = None
            if ratio is not None:
                self._light_samples.append((now, ratio))
        # the plate may have been (re)loaded by that call: a new one restarts the window
        det = getattr(proc, "_fg_detector", None)
        plate_id = id(getattr(det, "plate", None)) if det is not None else None
        if plate_id != self._light_plate_id:
            self._light_samples.clear()
            self._light_plate_id = plate_id
        cutoff = now - LIGHT_CHANGE_S
        while self._light_samples and self._light_samples[0][0] < cutoff:
            self._light_samples.popleft()
        median = (float(np.median([r for _t, r in self._light_samples]))
                  if len(self._light_samples) >= LIGHT_CHANGE_MIN_SAMPLES else None)
        app._light_ratio = median            # the pre-show check's empty-wall row reads it
        return median, str(getattr(proc, "plate_stamp", "") or "")

    def _picture_level(self, now: float):
        """H2 (#t-040, follow-up): the live camera picture's brightest 1 % over the zone (core/light_verdict
        .zone_level, on the plate's grid), sampled at 1 Hz -> the median of the last LIGHT_CHANGE_S, or None (no
        live camera -- a recording plays, the camera is down -- Calibrate running, too few samples): the input of
        « no light » (HealthMonitor.tick).  Never raises."""
        app = self.app
        samples = getattr(self, "_picture_samples", None)
        if samples is None:
            samples = self._picture_samples = deque()
        try:
            proc = app.processor
            busy = (bool(getattr(app.calibration, "_calibrating", False))
                    or getattr(proc, "_plate_capture", None) is not None)
            live = bool(app.camera.state.is_open and not app.cameras._camera_reconnecting
                        and not app.recorder.is_playing)
            if busy or not live:
                samples.clear()
                return None
            from core.light_verdict import LIGHT_GRID_DS, zone_level
            frame = self._latest_raw_frame()
            s = proc.settings
            roi = ((s.roi_x, s.roi_y, s.roi_w, s.roi_h)
                   if s.roi_enabled and s.roi_w > 0 and s.roi_h > 0 else None)
            plate = getattr(getattr(proc, "_fg_detector", None), "plate", None)
            level = zone_level(frame, roi, 1, int(getattr(plate, "ds", 0) or LIGHT_GRID_DS))
        except Exception:  # noqa: BLE001 - monitoring must never kill the loop
            level = None
        if level is not None:
            samples.append((now, level))
        while samples and samples[0][0] < now - LIGHT_CHANGE_S:
            samples.popleft()
        return (float(np.median([v for _t, v in samples]))
                if len(samples) >= LIGHT_CHANGE_MIN_SAMPLES else None)

    def _ropes_tick(self) -> None:
        """#t-092: the « ropes » status line under the Ropes tick box updates itself (1 Hz, as the empty wall's):
        off / starting / the finder's own words (« learning 40 % », « 2 ropes ») / what it does to the points /
        failed."""
        app = self.app
        try:
            text = "ropes: " + str(app.processor.rope_status)
        except Exception:  # noqa: BLE001 - monitoring must never kill the loop
            return
        if app.bus.ui_ready and text != getattr(self, "_ropes_text", None):
            self._ropes_text = text
            app._sync("input", "ropes_status", text)

    def _plate_tick(self) -> None:
        """F2 (Plan Cordée rev 2, C5 ②): the « empty wall » status line updates itself (1 Hz), so a plate
        found stale shows without an operator action and, latched, stays until a new plate; a stale
        snapshot is also a persistent alert (HealthMonitor.plate_tick).  Foreground off: neither."""
        app = self.app
        try:
            proc = app.processor
            det = getattr(proc, "_fg_detector", None)
            why = ""
            if det is not None and bool(getattr(proc.settings, "fg_enabled", False)):
                if getattr(proc, "_plate_invalid", None):
                    why = str(proc._plate_invalid)
                elif getattr(det, "stale_since", ""):
                    why = f"stale since {det.stale_since}"
            for alert in app._health.plate_tick(why):
                self._emit_ops_alert(alert)
            text = app._plate_status_text()
        except Exception as e:  # noqa: BLE001 - monitoring must never kill the loop
            print(f"[Alert] plate tick failed: {e}")
            return
        if app.bus.ui_ready and text != getattr(self, "_plate_text", None):
            self._plate_text = text
            app._publish_plate_status()

    def _poll_osc_alert(self) -> None:
        """Surface a (rate-limited) OSC send failure as an operator alert.
        The sender drops the failing datagrams and keeps going (ARCH-6).
        E2 (#t-040 ②): the strip entry goes once a whole alert interval passes with no send failure."""
        osc = getattr(self.app.processor, "osc", None)
        take = getattr(osc, "take_alert", None)
        if take is None:
            return
        try:
            msg = take()
            cleared = bool(getattr(osc, "take_cleared", lambda: False)())
        except Exception:  # noqa: BLE001
            return
        if msg:
            self._emit_ops_alert(Alert(
                "osc_send", msg,
                {"target": f"{osc.ip}:{osc.port}", "errors": osc.send_errors}))
        elif cleared:
            self.app.bus.publish(api.AlertCleared("osc_send"))

    def _clear_quiet_failures(self, now: Optional[float] = None) -> None:
        """E2 (#t-040 ②): a frame or tick error stays in the alerts strip until a whole report interval
        (OPS_TICK_ERROR_ALERT_INTERVAL_S, the alert's own rate limit) has gone by without another one of its
        kind -- then its entry goes.  Never raises."""
        now = time.monotonic() if now is None else now
        for kind, t in list(self._failure_t.items()):
            if now - t >= OPS_TICK_ERROR_ALERT_INTERVAL_S:
                del self._failure_t[kind]
                try:
                    self.app.bus.publish(api.AlertCleared(kind))
                except Exception:  # noqa: BLE001 - monitoring must never kill the loop
                    pass

    def _live_plate_minute(self) -> None:
        """A2 ②: every LIVE_PLATE_SAVE_S (a minute, the first one a minute after start) the live plate is
        saved beside the project's plate, so a relaunch during the show resumes it.  The write runs off
        the loop (``app._save_live_plate``); a failure is logged and never stops the tick."""
        from core.foreground import LIVE_PLATE_SAVE_S
        now = time.monotonic()
        last = getattr(self, "_live_plate_t", None)
        if last is not None and now - last < LIVE_PLATE_SAVE_S:
            return
        self._live_plate_t = now
        save = getattr(self.app, "_save_live_plate", None)
        if last is None or save is None:
            return
        try:
            save()
        except Exception as exc:  # noqa: BLE001 - never the show's problem
            print(f"[Foreground] live plate save failed ({type(exc).__name__}: {exc})")

    def _note_project_for_crash_marker(self) -> None:
        project = _safe(lambda: self.app.configs._current_project)
        if project != self._marker_project:
            self._marker_project = project
            crash_marker.note_project(self._logs_dir, project)

    def _height_proposal_tick(self):
        """#t-082: the height guard's proposal on screen (``api.HeightProposal``: the band over the picture, the
        remote API's events) and its end (``api.HeightProposalCleared``: expired, ignored, used, withdrawn,
        replaced).  The guard never sets the height; « Use » does (app._cb_height_proposal)."""
        app = self.app
        proc = getattr(app, "processor", None)
        tick = getattr(proc, "tick_height_proposal", None)
        if tick is None:
            return
        try:
            tick()                                # STANDBY runs no detector: the expiry runs here too
            p = getattr(proc, "height_proposal", None)
            shown = getattr(self, "_height_proposal_shown", None)
            if shown is not None and shown[0] is not p:
                gone = shown[0]
                app.bus.publish(api.HeightProposalCleared(int(gone.value), str(gone.outcome or "withdrawn")))
                self._height_proposal_shown = shown = None
            if p is None:
                return
            if shown is not None and shown[1] == int(p.value):
                return
            from core.config import HEIGHT_PROPOSAL_IMPLAUSIBLE
            s = app.settings
            zone_h = int(s.roi_h) if getattr(s, "roi_enabled", False) and int(s.roi_h or 0) > 0 else 0
            if zone_h <= 0:
                zone_h = int(getattr(getattr(getattr(app, "camera", None), "state", None), "height", 0) or 0)
            implausible = bool(zone_h > 0 and p.value > HEIGHT_PROPOSAL_IMPLAUSIBLE * zone_h)
            self._height_proposal_shown = (p, int(p.value))
            app.bus.publish(api.HeightProposal(int(p.old), int(p.value), str(p.why), implausible, zone_h))
        except Exception as e:  # noqa: BLE001 - an offer on screen must never kill the loop
            print(f"[HeightGuard] proposal tick failed: {e}")

    def _emit_ops_alert(self, alert):
        app = self.app
        print(f"[Alert] {alert.message}")
        app.bus.publish(api.Alert(alert.kind, alert.message, alert.data))
        try:
            app.tracker.logger.log("OPS_ALERT", {"kind": alert.kind, **alert.data})
        except Exception:
            pass

    # ------------------------------------------------------------------
    # H2 (#t-040 ①): the one health line (core/ops_monitor.py HealthLine)
    # ------------------------------------------------------------------
    def _health_line_obj(self):
        from core.ops_monitor import HealthLine
        hl = getattr(self.app, "_health_line", None)
        if hl is None:
            hl = self.app._health_line = HealthLine()
        return hl

    def _h2_once(self, what: str, e: Exception) -> None:
        failed = getattr(self, "_h2_failed", None)
        if failed is None:
            failed = self._h2_failed = set()
        if what not in failed:
            failed.add(what)
            print(f"[Health] {what} failed ({type(e).__name__}: {e}); the line goes on without it")

    def _health_line_frame(self) -> None:
        """Every tick: a newly processed frame feeds signal (a) -- its foreground's dancer groups (as the live
        hit rate's referee reads them, without the excluded cells) and the points OSC sends.  Never raises."""
        proc = getattr(self.app, "processor", None)
        fg = getattr(proc, "last_fg", None)
        if fg is None or fg is getattr(self, "_h2_fg", None):
            return
        self._h2_fg = fg
        try:
            from core.ops_monitor import foreground_groups
            det = getattr(proc, "_fg_detector", None)
            zone_ok = None
            if det is not None and hasattr(proc, "_zone_ok_fn"):
                fw, fh = (int(v) for v in det.plate.frame_size)   # a valid foreground is on the plate's frame
                zone_ok = proc._zone_ok_fn(fw, fh)
            groups, why = foreground_groups(fg, zone_ok)
            pts = []
            for tr in getattr(proc, "last_emitted", None) or ():
                x, y = proc.sent_xy(tr)
                pts.append((x, y, float(tr.bbox[3]), getattr(tr, "slot_state", None)))   # F4h: held ones counted
            measured = getattr(proc, "dancer_height", None)
            body_h = float(measured[0]) if measured else float(self.app.settings.person_height_px)
            bounds = None
            if getattr(fg, "mask", None) is not None:
                hm, wm = fg.mask.shape[:2]
                bounds = (float(fg.x0), float(fg.y0), float(fg.x0) + wm * fg.ds, float(fg.y0) + hm * fg.ds)
            self._health_line_obj().bare.update(time.monotonic(), groups, pts, body_h=body_h, bounds=bounds,
                                                why=why)
        except Exception as e:  # noqa: BLE001 - (a) then reads « not checked: no new frame », never green
            self._h2_once("signal (a)", e)

    def _health_line_tick(self, in_run: bool) -> None:
        """Once a second: the line from every source (core/ops_monitor.py: the camera, the output, the points,
        the empty wall, the frames, the engine, the stall rate, the alerts' conditions, the setup rows that
        fail), published as api.HealthLine (the GUI's band, /status).  Never raises."""
        app = self.app
        try:
            from core.ops_monitor import (health_alert_rows, health_camera_row, health_engine_row,
                                          health_frames_row, health_output_row, health_plate_row)
            hl = self._health_line_obj()
            mono, wall = time.monotonic(), time.time()
            proc, cam = app.processor, app.camera.state
            playing = bool(app.recorder.is_playing)
            reconnecting = bool(app.cameras._camera_reconnecting)
            stall = getattr(proc, "stall", None)
            hl.stalls.update(mono, int(getattr(stall, "stalls", 0) or 0),
                             bool(cam.is_open and not reconnecting and not playing))
            status = str(getattr(proc, "plate_status", "") or "")
            if not in_run:
                hl.bare.not_checked(mono, "STANDBY: no frame is processed")
            elif status != "ready":
                hl.bare.not_checked(mono, f"the empty wall is {status or 'unknown'}")
            last = getattr(proc, "last_fg", None)
            reason = str(getattr(proc, "_plate_invalid", None) or getattr(proc, "plate_refusal", None)
                         or (getattr(last, "reason", "") if last is not None and not last.valid else ""))
            det = getattr(proc, "_fg_detector", None)
            down = getattr(app._health, "_cam_down_since", None)
            osc = getattr(proc, "osc", None)
            errs = int(getattr(osc, "send_errors", 0) or 0)
            hist = getattr(self, "_h2_osc", None)
            if hist is None:
                hist = self._h2_osc = deque()
            hist.append((mono, errs))
            while hist and mono - hist[0][0] > 5.0:
                hist.popleft()
            try:
                trt_active = (bool(app.models.model_manager.is_using_tensorrt())
                              if app.models._model_loaded else None)
            except Exception:  # noqa: BLE001
                trt_active = None
            ref, prompt = self._reference_line(det, status, in_run, mono)    # H4: the plate named as the cause
            rows = [
                health_camera_row(is_open=bool(cam.is_open), reconnecting=reconnecting, playing=playing,
                                  source=str(cam.source or ""), fps=float(app.fps or 0.0),
                                  down_s=(wall - down) if down is not None else None),
                health_output_row(enabled=bool(app.osc_enabled), target=f"{app.osc_ip}:{app.osc_port}",
                                  errors=errs - hist[0][1]),
                health_plate_row(status=status, reason=reason,
                                 stale_since=str(getattr(det, "stale_since", "") or ""),   # F2's latch, if any
                                 reference=ref, prompt=prompt),
                health_frames_row(fail_streak=int(self._proc_fail_streak)),
                health_engine_row(trt_requested=bool(app.models._trt_requested), trt_active=trt_active),
            ]
            rows += health_alert_rows(app._health, wall)
            setup = getattr(app, "_readiness_setup_rows", None)
            if setup is not None:     # enhancement, ROI, plate exposure: in the line when they fail
                try:
                    rows += [r for r in setup() if r.status == "fail"]
                except Exception as e:  # noqa: BLE001 - those rows go, the line stays
                    self._h2_once("the setup rows", e)
            line = hl.compose(mono, rows)
            app.bus.publish(api.HealthLine(line.state, line.text, dict(hl.to_dict(mono), t=round(wall, 3))))
        except Exception as e:  # noqa: BLE001 - the line must never disturb the show
            self._h2_once("the health line", e)

    # ------------------------------------------------------------------
    # H4 (#t-063): the references watched (core/reference_watch.py)
    # ------------------------------------------------------------------
    def _reference_tick(self, in_run: bool) -> None:
        """Once a second: a reference check when one is due -- at load on the STANDBY preview as soon as frames
        arrive, after each Calibrate (a new plate, or Calibrate's end), every few seconds -- handed to the watch's
        worker thread (off the frame path); in RUN it leaves out the detector's boxes and the foreground's
        groups.  Then whether the wall is provably empty (the prompt).  Never raises."""
        app = self.app
        try:
            from core import reference_watch as rw
            watch = rw.watch_of(app)
            proc = app.processor
            det = getattr(proc, "_fg_detector", None)
            plate = det.plate if det is not None else None
            if plate is None:
                watch.forget()
            dark = watch.note_plate(plate, rw.zone_of(app.settings)) if plate is not None else None
            if dark is not None:                  # a plate captured or loaded too dark: said once, at once
                print(f"[Reference] {dark.text}")
                app.bus.publish(api.Toast(f"{dark.text[:1].upper()}{dark.text[1:]}", 10.0, (255, 200, 100)))
            busy = (bool(getattr(app.calibration, "_calibrating", False))
                    or getattr(proc, "_plate_capture", None) is not None)
            # X4h: the dancer step (``_calibrating``) changes neither the light nor the plate: checked through it
            # as in RUN (her boxes left out), so a picture that is not this wall ends it (``dancer_watch``)
            step = (busy and getattr(app.calibration, "_dancer", None) is not None
                    and getattr(proc, "_plate_capture", None) is None)
            flowing = bool(app.camera.state.is_open or app.recorder.is_playing)
            frame = self._latest_raw_frame() if flowing else None
            s = app.settings
            roi = rw.zone_of(s)
            now = time.monotonic()
            why = (watch.due(now, plate, in_run=in_run or step, busy=busy and not step)
                   if frame is not None else None)
            if why:
                exclude = None
                if in_run or step:
                    measured = getattr(proc, "dancer_height", None)
                    body_h = float(measured[0]) if measured else float(s.person_height_px)
                    h, w = frame.shape[:2]
                    exclude = rw.exclude_boxes(proc, body_h=body_h,
                                               zone_area=float(roi[2] * roi[3]) if roi else float(w * h))
                watch.submit(now, plate, frame, roi, exclude, why)
            dets = (len(getattr(proc, "last_raw_dets", None) or ())
                    if in_run and not busy and getattr(app.models, "_model_loaded", False) else None)
            watch.note_scene(now, frame, roi, dets)
            if in_run and not busy and dets is not None:     # the foreground that sees nothing (item 7)
                watch.note_foreground(plate, rw.confident_dancers(proc), rw.foreground_groups(proc))
        except Exception as e:  # noqa: BLE001 - the watch goes, the show stays
            self._h2_once("the reference watch", e)

    def _reference_line(self, det, status: str, in_run: bool, now: float):
        """(the watch's verdict on the plate in use, None before the first one is shown -- a second or two; the
        prompt) for the health line's « empty wall » source, and the prompt's one toast.  (None, None) when the
        foreground is off or on error."""
        app = self.app
        try:
            from core import reference_watch as rw
            if status in ("off", "capturing") or (det is None and status != "none"):
                return None, None
            watch = rw.watch_of(app)
            ref = watch.current(det.plate) if det is not None else None
            problem = rw.plate_problem(status=status, stale_since=str(getattr(det, "stale_since", "") or ""),
                                       verdict=ref)
            prompt = watch.prompt(now, problem, ref, in_run=in_run)
            toast = watch.take_toast(prompt)
            if toast:
                print(f"[Reference] {problem}: {toast}")
                app.bus.publish(api.Toast(f"{problem[:1].upper()}{problem[1:]} - {toast}", 10.0, (255, 200, 100)))
            return ref, prompt              # no verdict yet (a new plate, an alert being confirmed): as before
        except Exception as e:  # noqa: BLE001 - the line goes on without it
            self._h2_once("the reference watch", e)
            return None, None

    def _log_timing_spikes_if_any(self, timing: Optional[Dict[str, float]]):
        """Diagnosis-only: print timing spikes with per-stage breakdown (throttled)."""
        if not timing:
            return

        now = time.time()
        if now - self._last_spike_log_time < 1.0:
            return

        watch_keys = [
            "preview_download",
            "preview_download_sync",
            "preview_download_numpy",
            "preview_download_cast",
            "extract_cpu_total",
            "extract_kpts_cpu",
            "extract_boxes_cpu",
            "yolo",
            "total",
            "dpg_render",
            "gui_stats",
            "camera_read",
            "preview_upload",
        ]
        spikes = []
        for key in watch_keys:
            value = timing.get(key)
            if value is None:
                continue
            threshold = 20.0 if key not in ("yolo", "total", "dpg_render", "process_wall") else 35.0
            if float(value) >= threshold:
                spikes.append((key, float(value)))

        # Periodic full budget breakdown (every 5s regardless of spikes)
        if not hasattr(self, '_last_budget_log_time'):
            self._last_budget_log_time = 0.0
        if now - self._last_budget_log_time >= 5.0:
            self._last_budget_log_time = now
            budget_keys = ["camera_read", "process_wall", "yolo", "preview_upload",
                           "preview_draw", "dpg_render", "gui_stats",
                           "preview_download", "extract_cpu_total",
                           "mog2_cvt", "mog2_feed", "mog2_wait", "tracker_update",
                           "track", "enhance"]
            parts = []
            for k in budget_keys:
                v = timing.get(k)
                if v is not None and float(v) > 0.1:
                    parts.append(f"{k}={float(v):.1f}")
            if parts:
                print(f"[Budget] {', '.join(parts)}  (FPS={self.app.fps:.1f})")

        if not spikes:
            return

        self._last_spike_log_time = now
        spikes.sort(key=lambda item: item[1], reverse=True)
        summary = ", ".join([f"{name}={value:.1f}ms" for name, value in spikes[:6]])
        print(f"[PerfSpike] {summary}")

    def _log_runtime_diag_if_stalled(
        self,
        camera_read_ms: float,
        process_wall_ms: float,
        preview_new: bool,
        frame_available: bool,
        gpu_tensor_available: bool,
        camera_waiting: bool = False,
    ):
        """Diagnosis-only: emit a compact runtime heartbeat + stall transitions."""
        app = self.app
        now = time.time()
        # Stall detection: based on frame ACQUISITION, not preview generation.
        frame_acquired = frame_available or gpu_tensor_available
        if frame_acquired:
            self._last_fresh_frame_time = now
        if preview_new:
            self._last_fresh_preview_time = now

        stall_age_s = now - self._last_fresh_frame_time
        stalled = stall_age_s >= 0.25
        state_changed = stalled != self._last_preview_stalled_state
        if not state_changed:
            return  # only log on STALL ↔ OK transitions

        self._last_diag_log_time = now
        self._last_preview_stalled_state = stalled
        path = "ids" if app.cameras._is_ids_camera_active() else "opencv"
        timing = app.timing or {}
        state = "STALL" if stalled else "OK"

        ids_read_age_s = float("inf")
        ids_acq_age_s = float("inf")
        ids_frame_count = 0
        ids_dropped = 0
        if app.cameras._is_ids_camera_active() and app.unified_camera is not None:
            try:
                ids_read_age_s = float(app.unified_camera.get_last_frame_age_s())
                ids_acq_age_s = float(app.unified_camera.get_last_acquired_age_s())
                ids_frame_count, ids_dropped = app.unified_camera.get_ids_counters()
            except Exception:
                pass

        print(
            "[Diag] "
            f"state={state} "
            f"path={path} "
            f"stall_age={stall_age_s:.2f}s "
            f"cam_wait={int(camera_waiting)} "
            f"cam_read={camera_read_ms:.1f}ms "
            f"proc_wall={process_wall_ms:.1f}ms "
            f"preview_new={int(preview_new)} "
            f"frame={int(frame_available)} gpu_tensor={int(gpu_tensor_available)} "
            f"ids_read_age={ids_read_age_s:.2f}s ids_acq_age={ids_acq_age_s:.2f}s "
            f"ids_frames={ids_frame_count} ids_drop={ids_dropped} "
            f"yolo={float(timing.get('yolo', 0.0)):.1f} "
            f"extract_cpu={float(timing.get('extract_cpu_total', 0.0)):.1f} "
            f"preview_sync={float(timing.get('preview_download_sync', 0.0)):.1f}"
        )

    def _draw_frame_number_overlay(self, frame, frame_number: int):
        """Phase 0: Draw frame number overlay in the top-right corner.

        Shows 'Frame: NNN' (or 'Frame: NNN / TTT' during playback)
        in white text on a dark semi-transparent background so it's
        always readable regardless of scene content.
        """
        h, w = frame.shape[:2]
        # Build label
        if self.app.recorder.is_playing:
            total = self.app.recorder.status.playback_total
            label = f"Frame: {frame_number}/{total}"
        else:
            label = f"Frame: {frame_number}"
        font = cv2.FONT_HERSHEY_SIMPLEX
        font_scale = 0.6
        thickness = 1
        color = (255, 255, 255)
        bg_color = (0, 0, 0)
        (tw, th), baseline = cv2.getTextSize(label, font, font_scale, thickness)
        margin = 8
        text_x = w - tw - margin
        text_y = th + margin
        # Dark background rectangle
        cv2.rectangle(
            frame,
            (text_x - 4, text_y - th - 4),
            (text_x + tw + 4, text_y + baseline + 4),
            bg_color, -1,
        )
        cv2.putText(frame, label, (text_x, text_y), font, font_scale, color, thickness)
