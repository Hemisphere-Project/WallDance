"""Recording/playback orchestration peeled from WallDanceApp.

DECOMPOSITION_PLAN §5 Phase 2 (1). Method bodies moved verbatim from
app.py; ``self.<app attribute>`` references renamed to constructor-injected
dependencies. The constructor takes narrow ports (Protocols below) and core
objects — never the app instance.

Threading model is unchanged: ``_on_playback_start_event`` may fire on the
playback decoder thread and only queues; the main loop drains the queue via
``_drain_pending_playback_event`` / ``_handle_playback_start_event``.
"""
from __future__ import annotations

import json
import os
import time
import threading
import traceback
from collections import deque
from typing import Callable, Deque, Optional, Protocol

import numpy as np

from core import video_import
from core.config import (CAMERA_FPS, RECORDING_CAMLOG_INTERVAL_S,
                         TRACKER_EVENT_LOG_KEEP_LIVE)
from core.tracking_logger import _json_default
from core.video_recorder import RecorderState

IMPORT_PROGRESS_INTERVAL_S = 1.0   # throttle for ImportProgress events


class RecordingUiPort(Protocol):
    """The GUI surface the recording cluster needs (no dpg types).

    ``available`` is False until the GUI exists; push methods must be
    None-safe no-ops in that window.
    """

    @property
    def available(self) -> bool: ...

    def update_recording_ui(self, **kwargs) -> None: ...

    def set_camera_dimensions(self, width: int, height: int) -> None: ...

    def show_toast(self, message: str, duration: float, color) -> None: ...

    def show_slot_history_menu(self, slot, recordings, on_pick) -> None: ...

    def show_import_status(self, state: str, slot: int, source: str,
                           message: str, progress: float, dest: str) -> None: ...


class RecordingCameraPort(Protocol):
    """Camera surface for recording/playback transitions.

    Acquisition calls are no-ops when no unified (IDS) camera is active —
    the adapter owns that conditional, mirroring the previous inline checks.
    """

    def set_frame_callback(self, callback) -> None: ...

    def start_acquisition(self) -> None: ...

    def stop_acquisition(self) -> None: ...

    def live_dimensions(self) -> Optional[tuple]: ...

    def record_dimensions(self) -> tuple: ...

    def capture_settings(self, fast: bool = False) -> dict: ...


class SessionInfoPort(Protocol):
    """Facts `_start_session` records in the per-run session metadata."""

    @property
    def config_dir(self) -> str: ...

    @property
    def current_project(self) -> str: ...

    @property
    def model_name(self) -> str: ...

    @property
    def imgsz(self) -> int: ...

    def saveable_config(self) -> dict: ...

    def take_provenance(self) -> dict: ...


class RecordingController:
    """Owns slot/record/playback state transitions and their UI sync."""

    def __init__(
        self,
        recorder,
        tracker_logger,
        camera: RecordingCameraPort,
        ui: RecordingUiPort,
        session: SessionInfoPort,
        on_playback_restart: Callable[[], None],
        startup_review,
    ) -> None:
        self.recorder = recorder
        self.tracker_logger = tracker_logger
        self.camera = camera
        self.ui = ui
        self.session = session
        self._on_playback_restart = on_playback_restart
        self._startup_review = startup_review

        self._source_transitioning = False  # True during playback↔live transitions
        self._pending_rec_slot: Optional[int] = None  # Slot being recorded to
        self._rec_armed: bool = False  # True when REC clicked, waiting for slot selection
        self._pause_at_frame_target = startup_review.pause_at_frame
        self._pending_playback_events: Deque[str] = deque()
        self._pending_playback_events_lock = threading.Lock()
        self._last_camlog: float = 0.0
        # REQ-1 video import: one worker at a time; the worker flags the slot
        # list dirty and the main loop refreshes the slot buttons.
        self._import_thread: Optional[threading.Thread] = None
        self._slots_dirty: bool = False

        recorder.on_playback_start = self._on_playback_start_event

        # Live runs log into per-show folders next to the playback sessions
        # (CONT-10) instead of appending forever to ./tracking_events.jsonl.
        set_live = getattr(tracker_logger, "set_live_root_provider", None)
        if callable(set_live):
            set_live(self._live_sessions_root, meta_fn=self._live_session_meta,
                     keep=TRACKER_EVENT_LOG_KEEP_LIVE)

    def _live_sessions_root(self) -> Optional[str]:
        """Where a live show's tracker log folder goes; None during playback
        (the playback run owns its explicit ``<stamp>_slot<n>`` session)."""
        if self.recorder.is_playing:
            return None
        return os.path.join(self.session.config_dir,
                            self.session.current_project, "sessions")

    def _live_session_meta(self) -> dict:
        """``session.json`` facts of a live-show folder."""
        return {
            "project": self.session.current_project,
            "model": self.session.model_name,
            "imgsz": self.session.imgsz,
            "config": self.session.saveable_config(),
        }

    @property
    def source_transitioning(self) -> bool:
        """True during playback↔live transitions; the main loop skips processing."""
        return self._source_transitioning

    # ------------------------------------------------------------------
    # Playback start events (decoder thread → main loop)
    # ------------------------------------------------------------------
    def _on_playback_start_event(self, event: str):
        """Called by VideoRecorder on playback start/restart/loop.

        The callback may be invoked by the playback decoder thread on
        loop/restart. Queue the work and let the main loop perform the
        reset/session rollover so tracker state is mutated from one thread.
        """
        print(f"[Playback] Event '{event}' — queueing tracker reset")
        with self._pending_playback_events_lock:
            self._pending_playback_events.append(event)

    def _drain_pending_playback_event(self) -> Optional[str]:
        """Return the next deferred playback event, if any.

        Also the per-tick main-thread hook for a finished video import: the
        slot buttons are refreshed here (not on the import worker thread),
        without consuming the tick."""
        if self._slots_dirty:
            self._slots_dirty = False
            self._update_recording_ui()
        with self._pending_playback_events_lock:
            if not self._pending_playback_events:
                return None
            return self._pending_playback_events.popleft()

    def _handle_playback_start_event(self, event: str):
        """Apply deferred playback start/restart/loop handling."""
        print(f"[Playback] Event '{event}' — resetting tracker")
        self._on_playback_restart()
        self._start_session()

    def _start_session(self):
        """Create a per-run session directory and redirect the logger."""
        slot = self.recorder.status.current_slot
        stamp = time.strftime("%Y%m%d_%H%M%S")
        session_name = f"{stamp}_slot{slot}"
        sessions_root = os.path.join(
            self.session.config_dir,
            self.session.current_project,
            "sessions",
        )
        session_dir = os.path.join(sessions_root, session_name)
        os.makedirs(session_dir, exist_ok=True)

        # Redirect logger to the new session directory
        self.tracker_logger.start_session(session_dir)
        self.tracker_logger.log_settings(self.session.saveable_config())

        # Write session metadata
        meta = {
            "session": session_name,
            "created_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "project": self.session.current_project,
            "slot": slot,
            "model": self.session.model_name,
            "imgsz": self.session.imgsz,
            "playback_path": self.recorder.playback_path,
        }
        meta_path = os.path.join(session_dir, "session.json")
        with open(meta_path, "w", encoding="utf-8") as fh:
            json.dump(meta, fh, indent=2, default=_json_default)

        # Maintain a 'latest' symlink
        latest_link = os.path.join(sessions_root, "latest")
        try:
            if os.path.islink(latest_link):
                os.remove(latest_link)
            elif os.path.exists(latest_link):
                os.remove(latest_link)
            os.symlink(session_name, latest_link)
        except OSError as exc:
            print(f"[Session] Could not create 'latest' symlink: {exc}")

        print(f"[Session] {session_dir}")

    # ------------------------------------------------------------------
    # Playback controls (GUI callbacks)
    # ------------------------------------------------------------------
    def _cb_playback_speed_change(self, speed: float):
        """Handle playback speed change."""
        self.recorder.set_playback_speed(speed)

    def _cb_playback_pause(self):
        """Handle pause/resume toggle."""
        if self.recorder.is_paused():
            self.recorder.resume_playback()
        else:
            self.recorder.pause_playback()
            self.tracker_logger.flush()  # Phase 0: flush log on pause
        self._update_recording_ui()

    def _cb_playback_force_pause(self):
        """Pause playback without toggling — no-op if already paused."""
        if self.recorder.is_playing and not self.recorder.is_paused():
            self.recorder.pause_playback()
            self.tracker_logger.flush()
            self._update_recording_ui()

    def _cb_playback_next_frame(self):
        """Handle next frame button."""
        self.recorder.next_frame()
        self.tracker_logger.flush()  # Phase 0: flush log on frame step

    def _cb_playback_prev_frame(self):
        """Handle previous frame button."""
        self.recorder.prev_frame()
        self.tracker_logger.flush()  # Phase 0: flush log on frame step

    # ------------------------------------------------------------------
    # Startup review automation
    # ------------------------------------------------------------------
    def _apply_startup_review_mode(self):
        """Apply optional startup playback automation for review sessions."""
        opts = self._startup_review
        if opts.slot is None:
            return

        if not self.recorder.start_playback(
                opts.slot,
                opts.recording_index,
                start_frame=opts.play_at_frame):
            print(f"[Review] Failed to start playback for slot {opts.slot}")
            return

        if opts.playback_speed > 0:
            self.recorder.set_playback_speed(opts.playback_speed)
        if opts.paused:
            self.recorder.pause_playback()
        if opts.play_at_frame is not None:
            print(f"[Review] Jumped to frame {opts.play_at_frame}")

        self._pause_at_frame_target = opts.pause_at_frame
        self._update_recording_ui()
        if self.ui.available:
            message = f"Review mode: slot {opts.slot}"
            if opts.recording_index:
                message += f" item {opts.recording_index}"
            if opts.play_at_frame is not None:
                message += f" play@{opts.play_at_frame}"
            if opts.pause_at_frame is not None:
                message += f" pause@{opts.pause_at_frame}"
            self.ui.show_toast(message, duration=3.5, color=(120, 200, 255))

    def _maybe_pause_at_target_frame(self):
        """Pause playback automatically when the requested frame is reached."""
        if self._pause_at_frame_target is None:
            return
        if not self.recorder.is_playing or self.recorder.is_paused():
            return
        if self.recorder.status.playback_frame < self._pause_at_frame_target:
            return

        target = self._pause_at_frame_target
        self._pause_at_frame_target = None
        self.recorder.pause_playback()
        self.tracker_logger.flush()
        self._update_recording_ui()
        print(f"[Review] Auto-paused at frame {target}")
        if self.ui.available:
            self.ui.show_toast(
                f"Paused at frame {target}",
                duration=3.0,
                color=(120, 200, 255),
            )

    # ------------------------------------------------------------------
    # Record / live / slot transitions
    # ------------------------------------------------------------------
    def _camera_frame_callback(self, frame: np.ndarray, stamp=None):
        """Called from camera thread for each captured frame. Used for recording.
        ``stamp`` (IDS): the frame's ``FrameStamp``, its row in the take's ``.frames.csv``."""
        if self.recorder.is_recording:
            self.recorder.write_frame(frame, stamp)

    def _cb_rec_live(self):
        """Switch to live camera mode."""
        self._source_transitioning = True
        try:
            self.camera.set_frame_callback(None)  # Clear recording callback
            self.recorder.go_live()
            self._pending_rec_slot = None
            self._rec_armed = False
            # Restart IDS acquisition (was stopped during playback)
            self.camera.start_acquisition()
            # Restore live camera dimensions for preview aspect ratio
            dims = self.camera.live_dimensions()
            if self.ui.available and dims:
                self.ui.set_camera_dimensions(dims[0], dims[1])
            self._update_recording_ui()
            print("Switched to LIVE input")
        finally:
            self._source_transitioning = False

    def _apply_playback_dimensions(self):
        """Update GUI preview dimensions to match the video being played."""
        status = self.recorder.status
        if self.ui.available and status.playback_width > 0 and status.playback_height > 0:
            self.ui.set_camera_dimensions(status.playback_width, status.playback_height)

    def _cb_rec_toggle(self):
        """Toggle recording mode."""
        if self.recorder.is_recording:
            # Stop recording - clear callback first
            self.camera.set_frame_callback(None)
            filepath = self.recorder.stop_recording(meta=self._take_meta_stop())
            self._pending_rec_slot = None
            self._rec_armed = False
            self._update_recording_ui()
            print(f"Recording stopped: {filepath}")
        elif self.recorder.is_live:
            if self._rec_armed:
                # Cancel armed state
                self._rec_armed = False
                self._update_recording_ui()
                print("REC cancelled")
            else:
                # Arm for recording - waiting for slot selection
                self._rec_armed = True
                self._update_recording_ui()
                print("REC armed. Select a slot to start recording.")
        else:
            # Playing - ignore REC
            print("REC: Switch to LIVE mode first.")

    def _cb_rec_slot_click(self, slot: int, ctrl_held: bool):
        """Handle slot button click."""
        if ctrl_held:
            # Show history menu
            slot_info = self.recorder.get_slot_info(slot)
            if slot_info.has_recordings:
                self.ui.show_slot_history_menu(
                    slot,
                    slot_info.recordings,
                    lambda fp: self._play_recording(slot, fp)
                )
            else:
                print(f"Slot {slot} is empty")
            return

        if self.recorder.is_recording:
            # Already recording - stop and switch?
            print(f"Recording in progress. Stop first.")
            return

        slot_info = self.recorder.get_slot_info(slot)

        # If REC is armed, clicking any slot starts recording to it
        if self._rec_armed and self.recorder.is_live:
            fps = CAMERA_FPS
            size = self.camera.record_dimensions()
            # Wire up camera callback BEFORE starting recording
            self.camera.set_frame_callback(self._camera_frame_callback)
            if self.recorder.start_recording(slot, fps, size,
                                             meta=self._take_meta_start()):
                self._rec_armed = False
                self._pending_rec_slot = slot
                self._update_recording_ui()
                print(f"Recording to slot {slot}...")
            else:
                print(f"Failed to start recording to slot {slot}")
                self.camera.set_frame_callback(None)  # Remove callback on failure
                self._rec_armed = False
                self._update_recording_ui()
            return

        # Normal click: play if has recordings, show empty otherwise
        if slot_info.has_recordings:
            self._start_playback_safe(slot)
        else:
            print(f"Slot {slot} is empty")

    # ------------------------------------------------------------------
    # Take provenance (MRK-0) + explicit record commands (remote API)
    # ------------------------------------------------------------------
    def _take_meta_start(self) -> dict:
        """Everything known at REC: camera settings, app/config/rig provenance."""
        meta: dict = {}
        try:
            meta["camera"] = self.camera.capture_settings()
        except Exception as e:  # provenance must never block a recording
            meta["camera"] = {"error": str(e)}
        try:
            meta.update(self.session.take_provenance())
        except Exception as e:
            meta["provenance_error"] = str(e)
        return meta

    def _take_meta_stop(self) -> dict:
        try:
            return {"camera": self.camera.capture_settings()}
        except Exception as e:
            return {"camera": {"error": str(e)}}

    def _tick_camlog(self) -> None:
        """~1 Hz camera telemetry into the running take's camlog sidecar."""
        if not self.recorder.is_recording:
            return
        now = time.monotonic()
        if now - self._last_camlog < RECORDING_CAMLOG_INTERVAL_S:
            return
        self._last_camlog = now
        try:
            sample = self.camera.capture_settings(fast=True)
        except Exception as e:
            sample = {"error": str(e)}
        self.recorder.append_camlog({"t": round(time.time(), 3),
                                     "frames": self.recorder.status.recording_frames,
                                     **sample})

    def start_recording_slot(self, slot: int) -> bool:
        """One-shot "record into slot N" (no arm-then-click). Goes LIVE first
        when a recording is playing back. Returns True when recording."""
        if self.recorder.is_recording:
            print(f"[Record] already recording slot {self.recorder.status.current_slot}")
            return False
        if not self.recorder.is_live:
            self._cb_rec_live()
        self._rec_armed = True
        self._cb_rec_slot_click(int(slot), False)
        return self.recorder.is_recording

    def stop_recording_now(self) -> bool:
        if not self.recorder.is_recording:
            return False
        self._cb_rec_toggle()
        return True

    def _start_playback_safe(self, slot: int, recording_index: int = 0):
        """Start playback with proper IDS acquisition pause and transition guard.

        Ensures USB3 DMA from the IDS camera is stopped before playback
        begins, preventing PCIe bus contention with CUDA uploads that
        can trigger driver-level IRQ conflicts (BSOD).
        """
        self._source_transitioning = True
        try:
            # Flush any in-flight GPU work from the previous source
            try:
                import torch
                if torch.cuda.is_available():
                    torch.cuda.synchronize()
            except Exception:
                pass

            # Stop IDS acquisition BEFORE opening the new VideoCapture.
            # This eliminates USB3 DMA traffic during the transition and
            # prevents the main loop from reading a stale IDS frame in
            # the brief LIVE window inside start_playback().
            self.camera.stop_acquisition()

            if not self.recorder.start_playback(slot, recording_index):
                # Playback failed — restart acquisition
                self.camera.start_acquisition()
                return

            self._pending_rec_slot = None
            self._apply_playback_dimensions()
            self._update_recording_ui()
            self._hint_recorded_transform(slot)
        finally:
            self._source_transitioning = False

    def _hint_recorded_transform(self, slot: int) -> None:
        """REQ-5: playback applies the project's current mirror/rotate (slot
        files are raw). When the take's .meta says it was recorded under a
        different one, say so -- the operator may want to match it."""
        recorded = self.recorder.playback_recorded_transform
        current = self.recorder.input_transform
        if recorded is None or recorded == current or not self.ui.available:
            return
        self.ui.show_toast(
            f"Slot {slot} was recorded with mirror/rotate: {recorded.label()} "
            f"- the project now uses: {current.label()} (1 Rig > Input)",
            duration=6.0, color=(255, 200, 100))

    def _play_recording(self, slot: int, filepath: str):
        """Play a specific recording from history."""
        slot_info = self.recorder.get_slot_info(slot)

        def _norm(p):
            return os.path.normcase(os.path.realpath(p))

        # Exact path first; then the same file through another route (the DEV
        # slot's projects junction, a remote client's path); then a bare name.
        want = _norm(filepath)
        name = os.path.basename(filepath)
        by_name = [i for i, (_d, p) in enumerate(slot_info.recordings)
                   if os.path.basename(p) == name]
        for idx, (display, path) in enumerate(slot_info.recordings):
            if path == filepath or _norm(path) == want:
                self._start_playback_safe(slot, idx)
                return
        if len(by_name) == 1:
            self._start_playback_safe(slot, by_name[0])
            return
        print(f"Recording not found in slot {slot}: {filepath}")

    def _update_recording_ui(self):
        """Update the recording UI to match current state."""
        if not self.ui.available:
            return

        status = self.recorder.status
        slots_info = [(i, self.recorder.get_slot_info(i).has_recordings)
                      for i in range(1, self.recorder.NUM_SLOTS + 1)]

        # Map state to string, including armed state
        if self._rec_armed and status.state == RecorderState.LIVE:
            state_str = "armed"
        else:
            state_str = status.state.value  # 'live', 'recording', 'playing'

        current_slot = status.current_slot

        self.ui.update_recording_ui(
            state=state_str,
            current_slot=current_slot if current_slot > 0 else (self._pending_rec_slot or 0),
            slots_info=slots_info,
            recording_frames=status.recording_frames,
            playback_frame=status.playback_frame,
            playback_total=status.playback_total,
            playback_fps=status.playback_fps,
            paused=self.recorder.is_paused(),
            playback_speed=self.recorder._playback_speed,
        )

    # ------------------------------------------------------------------
    # Video import into a slot (REQ-1)
    # ------------------------------------------------------------------
    @property
    def import_running(self) -> bool:
        thread = self._import_thread
        return thread is not None and thread.is_alive()

    def _import_status(self, state: str, slot: int, source: str, message: str,
                       progress: float = 0.0, dest: str = "") -> None:
        print(f"[Import] {state}: {message}")
        try:
            self.ui.show_import_status(state, int(slot), str(source), message,
                                       float(progress), dest)
        except Exception as e:  # noqa: BLE001 - a UI hiccup must not kill the copy
            print(f"[Import] status publish failed: {e}")

    def import_video(self, slot: int, path: str, mode: str = "auto") -> bool:
        """Start importing ``path`` into ``slot`` on a worker thread
        (ImportVideoToSlot command; main thread). False when refused."""
        slot = int(slot)
        name = os.path.basename(str(path))
        if self.import_running:
            self._import_status("error", slot, path,
                                "An import is already running - wait for it to finish")
            return False
        if self.recorder.is_recording:
            self._import_status("error", slot, path,
                                "Stop the recording before importing a video")
            return False
        try:
            src = video_import.validate_source(path)
            resolved = video_import.resolve_mode(src, mode)
        except video_import.VideoImportError as e:
            self._import_status("error", slot, path, f"Import refused: {e}")
            return False
        how = "copy" if resolved == "copy" else "transcode to MJPG .avi"
        self._import_status("started", slot, src,
                            f"Importing {name} into slot {slot} ({how})...")
        extra = {"project": self.session.current_project}
        thread = threading.Thread(
            target=self._run_import, name="VideoImport", daemon=True,
            args=(slot, src, resolved, self.recorder.recordings_dir, extra))
        self._import_thread = thread
        thread.start()
        return True

    def _run_import(self, slot: int, src: str, mode: str, recordings_dir: str,
                    extra: dict) -> None:
        name = os.path.basename(src)
        last = [time.monotonic()]

        def progress(fraction: float, text: str) -> None:
            now = time.monotonic()
            if now - last[0] < IMPORT_PROGRESS_INTERVAL_S:
                return
            last[0] = now
            self._import_status("progress", slot, src,
                                f"Import slot {slot}: {fraction * 100:.0f}% ({text})",
                                fraction)

        try:
            result = video_import.import_video(src, recordings_dir, slot, mode,
                                               progress=progress, extra_meta=extra)
        except video_import.VideoImportError as e:
            self._import_status("error", slot, src, f"Import failed: {e}")
        except Exception as e:  # noqa: BLE001 - report, never crash the app
            traceback.print_exc()
            self._import_status("error", slot, src, f"Import failed: {e}")
        else:
            what = "transcoded" if result.mode == "transcode" else "copied"
            self._import_status(
                "done", slot, src,
                f"Slot {slot}: {name} {what} ({result.frames} frames @ "
                f"{result.fps:.1f} fps). Older takes: Ctrl+click the slot.",
                1.0, result.dest)
        finally:
            self._slots_dirty = True
