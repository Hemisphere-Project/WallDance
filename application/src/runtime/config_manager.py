"""Project/profile/config persistence flows peeled from WallDanceApp.

DECOMPOSITION_PLAN §5 Phase 2 (4). Method bodies moved verbatim from
app.py; ``self.<app attribute>`` references renamed to constructor-injected
dependencies. The manager owns the ``ConfigStore``, the current project
name, the lighting-profile bundles and the deferred project-switch request
drained by the main loop.

The two whole-app config translators stay on the app and are injected as
callables: ``saveable_config()`` (reads every subsystem) and
``apply_config(config)`` (writes every subsystem) — they dissolve into the
Phase 3 command/event seam rather than into this manager.

Sibling controllers are injected under their app attribute names
(``models``/``cameras``/``recording``) so moved bodies keep their
references verbatim.
"""
from __future__ import annotations

import os
import time
from datetime import datetime
from typing import Callable, Dict, Optional, Protocol

import core.config_schema as config_schema
from core.config_store import ConfigStore, format_config_display, sanitize_project_name
from core import gc_policy
from core.swipe_auto import default_mode as swipe_auto_default
from runtime.autosave import AutoSaver

try:
    from camera.ids_camera import CameraSource
except ImportError:
    CameraSource = None


class ConfigUiPort(Protocol):
    """The GUI surface the config cluster needs (no dpg types)."""

    @property
    def available(self) -> bool: ...

    def update_project_list(self, projects, current) -> None: ...

    def update_config_list(self, configs, current_display) -> None: ...

    def set_current_config(self, display: str) -> None: ...

    def show_save_config_dialog(self, project: str) -> None: ...

    def show_load_config_dialog(self, config_dir: str, project: str) -> None: ...

    def show_save_indicator(self, message: str) -> None: ...

    def show_autosave_status(self, text: str, state: str) -> None: ...   # #t-080 (optional on a port)

    def show_toast(self, message: str, duration: float, color) -> None: ...

    def set_active_profile(self, name: str) -> None: ...

    def show_project_picker(self, rows, last_project: str) -> None: ...

    def sync_combo(self, name: str, value: str) -> None: ...

    def set_trt_checkbox(self, enabled: bool) -> None: ...

    def update_camera_sources(self, sources, current, unavailable) -> None: ...

    def update_camera_status(self, is_open: bool, source: str, reconnecting: bool) -> None: ...

    def set_camera_type(self, camera_type: str) -> None: ...


class ConfigManager:
    """Owns config persistence, project switching and lighting profiles."""

    def __init__(
        self,
        models,
        cameras,
        recording,
        recorder,
        camera,
        unified_camera,
        use_unified: bool,
        settings,
        ui: ConfigUiPort,
        watchdog: Callable[[], object],
        apply_config: Callable[[Dict], None],
        saveable_config: Callable[[], Dict],
        request_reprocess: Callable[[], None],
        start_clean: Optional[Callable[[], None]] = None,
        camera_not_live: Optional[Callable[[], None]] = None,
        set_swipe_auto: Optional[Callable[[str], None]] = None,
        on_saved: Optional[Callable[[], None]] = None,
        auto_saveable_config: Optional[Callable[[], Dict]] = None,
        autosave_busy: Optional[Callable[[], Optional[str]]] = None,
        on_loaded: Optional[Callable[[], None]] = None,
        on_auto_saved: Optional[Callable[[], None]] = None,
    ) -> None:
        self.models = models
        self.cameras = cameras
        self.recording = recording
        self.recorder = recorder
        self.camera = camera
        self.unified_camera = unified_camera
        self._use_unified_camera = use_unified
        self.settings = settings
        self.ui = ui
        self.watchdog = watchdog
        self.apply_config = apply_config
        self.saveable_config = saveable_config
        self.request_reprocess = request_reprocess
        # A2 (#t-023 follow-up): the app's clean start of a new project (tracker, slots, stall clock)
        self.start_clean = start_clean
        # ... and its camera-not-live step alone (D34), for a failed switch that keeps the old project
        self.camera_not_live = camera_not_live
        # P6: the app's door to the automatic swipe's mode, for a new project (_cb_project_blank)
        self.set_swipe_auto = set_swipe_auto
        # P7 sguard2: the app told of each Save of the project (a Save during a slower model's watch wrote it)
        # -- an explicit Save only (#t-080): the automatic ones hold the watched model back
        self.on_saved = on_saved
        # #t-080: what an automatic save writes -- the saveable config with the values not confirmed yet (the
        # height guard's, an unconfirmed « Use it », a watched swipe model) held at their saved value
        self.auto_saveable_config = auto_saveable_config or saveable_config
        # ... and the app told of each project load (it forgets those holds: the loaded values are the project's)
        self.on_loaded = on_loaded
        # ... and of each autosave (A6 ②: the empty-wall plate a Calibrate recorded is written at every save)
        self.on_auto_saved = on_auto_saved

        self.config_store = ConfigStore()
        self._current_project = "default"
        # Lighting profiles (UX_PLAN U2): bundles of lighting-coupled values.
        # Empty bundles are seeded from live values on first switch.
        self._profiles: Dict[str, Dict] = {name: {} for name in config_schema.PROFILE_NAMES}
        self._active_profile: str = config_schema.DEFAULT_PROFILE
        # Provenance (MRK-0 / remote status): the config file last loaded or saved.
        self.current_config_path: Optional[str] = None
        self._pending_project_switch: Optional[str] = None  # Config filepath to switch to
        # A2 (#t-023 follow-up): the app's startup state, a new project's code defaults
        self._code_defaults: Optional[Dict] = None
        # #t-080: the project saves itself a few seconds after a change (runtime/autosave.py); nothing before a
        # project is loaded or saved
        self.autosave = AutoSaver(snapshot=self._autosave_snapshot, write=self._autosave_write,
                                  busy=autosave_busy or (lambda: None), on_saved=self._autosave_saved,
                                  on_status=self._autosave_status,
                                  listing=lambda project: self.config_store.project_history(project))

    # ------------------------------------------------------------------
    # Top bar / project bookkeeping
    # ------------------------------------------------------------------
    def _update_topbar_state(self, selected_filepath: Optional[str] = None):
        projects = self.config_store.list_projects()
        if self.ui.available:
            self.ui.update_project_list(projects, self._current_project)

        history = self.config_store.project_history(self._current_project)

        current_display = ""
        if selected_filepath:
            selected_abs = os.path.abspath(selected_filepath)
            for display, path in history.configs:
                if os.path.abspath(path) == selected_abs:
                    current_display = display
                    break
            if not current_display:
                current_display = format_config_display(os.path.basename(selected_filepath))

        if not current_display and history.configs:
            current_display = history.configs[0][0]

        if self.ui.available:
            self.ui.update_config_list(history.configs, current_display)
            if current_display:
                self.ui.set_current_config(current_display)

    # ------------------------------------------------------------------
    # Project switch (startup + runtime unified path)
    # ------------------------------------------------------------------
    def _execute_project_switch(self, config_filepath: str):
        """Project switch can block the loop for minutes (model/TRT load) -
        suppress the loop watchdog for the duration."""
        saver = getattr(self, "autosave", None)
        if saver is not None:
            saver.wait_idle()           # #t-080: an autosave of the project being left lands first
        self.watchdog().push_busy("project_switch")
        try:
            ok = self._execute_project_switch_impl(config_filepath)
            if ok and saver is not None:
                self._autosave_loaded(config_filepath)
            return ok
        finally:
            self.watchdog().pop_busy()
            gc_policy.request("project load")   # U3 (#t-029): a full collection between the next two frames

    def _execute_project_switch_impl(self, config_filepath: str):
        """Execute a full project switch with proper cleanup and initialization.

        This is the unified path for both startup and runtime project switching.
        It ensures everything is properly closed and reinitialized.

        Args:
            config_filepath: Path to the config file to load
        """
        self.capture_code_defaults()   # A2: a start that loads a project keeps the state before it
        self.current_config_path = config_filepath
        print(f"\n{'='*60}")
        print(f"[Project Switch] Starting switch to: {os.path.basename(config_filepath)}")
        print(f"{'='*60}")

        # 1. Stop any recording/playback (clear callback first)
        print("[Project Switch] Stopping recorder...")
        self.cameras._set_camera_frame_callback(None)
        self.recorder.stop_recording()
        self.recorder.stop_playback()

        # 2. Block processing
        self.models._model_loading = True

        # 3. Close camera
        camera_was_open = self.camera.state.is_open
        if camera_was_open:
            print("[Project Switch] Closing camera...")
            self.camera.close()
            self.camera.state.is_open = False

        # 4. Load the config (migrate to schema v2, keep both profile bundles,
        # then work on the flat view of the active profile)
        try:
            config = self.config_store.load(config_filepath)
        except Exception as e:
            print(f"[Project Switch] ERROR: Failed to load config: {e}")
            if self.ui.available:
                self.ui.show_toast(
                    f"Could not load {os.path.basename(config_filepath)} "
                    "(unreadable) - pick another save", duration=6.0,
                    color=(255, 80, 80))
            self.models._model_loading = False
            self._failed_switch_not_live()
            if camera_was_open:
                self.cameras._open_camera(self.camera.state.source)
            return False
        structured = config_schema.migrate(config)
        self._profiles = {n: dict(b) for n, b in structured["profiles"].items()}
        self._active_profile = structured.get("active_profile", config_schema.DEFAULT_PROFILE)
        flat, cfg_warnings = config_schema.validate_flat(config_schema.flatten(structured))
        self._report_config_warnings(cfg_warnings)
        # D33: a detection key the file lacks gets the code default (the D27
        # settings), not the previous project's in-memory value.
        config = self._fill_defaults(flat, os.path.basename(config_filepath))
        # A5 (#t-026 ③): the project against the validated recipe, said once at load (read-only)
        print(f"[Recipe] {os.path.basename(config_filepath)}: "
              f"{config_schema.recipe_line(config_schema.recipe_deviations(config))}")

        # 5. Extract model info before applying config
        model_name = config["model"]
        use_trt = bool(config["use_tensorrt"])
        self.models._trt_requested = bool(use_trt)
        new_imgsz = int(config["yolo_imgsz"])
        base_name = model_name.replace('.pt', '').replace('.engine', '')

        print(f"[Project Switch] Target: model={model_name}, TRT={use_trt}, imgsz={new_imgsz}")

        # 6. Update imgsz in model manager BEFORE loading model
        self.settings.imgsz = new_imgsz
        self.models.model_manager.set_imgsz(new_imgsz)
        # P1: the rectangle the project asks for (validate_flat already
        # normalised it); the engine decides at load whether it runs.
        from core.input_shape import parse_shape
        self.models.model_manager.set_shape(parse_shape(config.get("yolo_shape")))

        # 7. Determine if we need to reload the model.
        # (#12a) imgsz is NOT a reload trigger here: PT applies imgsz at call
        # time, and any TRT path is force-reloaded just below (engines are
        # size-specific).  The old `new_imgsz != self.settings.imgsz` term was
        # dead code — step 6 above already set the two equal.
        need_model_reload = (
            base_name != self.models.current_model_name or
            use_trt != self.models.model_manager.is_using_tensorrt()
        )

        # For TRT, we always need to reload if imgsz changed (engines are size-specific)
        if self.models.model_manager.is_using_tensorrt() or use_trt:
            need_model_reload = True

        # 8. Load the model if needed
        if need_model_reload:
            # Check if TRT engine exists
            force_pt = not use_trt
            if use_trt and not self.models.model_manager.engine_exists(base_name):
                from core.model_manager import is_tensorrt_available
                if is_tensorrt_available():
                    self.models.engine_missing_notice(base_name)
                    # Prompt user before starting long TRT build
                    if self.models._prompt_trt_build_sync(base_name):
                        print(f"[Project Switch] User accepted TRT build for {base_name}@{new_imgsz}")
                        force_pt = False
                    else:
                        print(f"[Project Switch] User declined TRT build, using PyTorch")
                        force_pt = True
                        use_trt = False
                        # D33: not a silent PyTorch -- banner + readiness FAIL,
                        # and the project keeps asking for TensorRT.
                        self.models.keep_trt_intent_after_decline(base_name)
                else:
                    # Keep _trt_requested True: the banner must flag the fallback
                    print(f"[Project Switch] TRT not available, using PyTorch")
                    force_pt = True
                    use_trt = False

            print(f"[Project Switch] Loading model {model_name}... (TRT={use_trt}, force_pt={force_pt})")
            if not self.models._load_model_with_progress(model_name, force_pt=force_pt):
                print(f"[Project Switch] ERROR: Failed to load model")
                self.models._model_loading = False
                self._failed_switch_not_live()
                if camera_was_open:
                    self.cameras._open_camera(self.camera.state.source)
                return False

        # P1: the input the loaded model runs -- the rectangle when its engine
        # loaded (or on PyTorch), else the square, which readiness flags.  A
        # PyTorch model kept without a reload takes any shape.
        mm = self.models.model_manager
        self.settings.yolo_shape = (mm.effective_shape() if need_model_reload or mm.is_using_tensorrt()
                                    else mm.shape)
        if mm.rect_fallback_reason:
            print(f"[Project Switch] {mm.rect_fallback_reason}")
        elif self.settings.yolo_shape:
            print(f"[Project Switch] network input {self.settings.yolo_shape[0]}x"
                  f"{self.settings.yolo_shape[1]} (rectangle)")

        # 9. Apply the rest of the config (skip model since we just loaded it)
        # Also skip imgsz since we already set it.  A2 ①: the project being loaded is the
        # current one before its config applies, so the apply reads ITS empty-wall plate
        # (plates/ of that project), never the previous project's (audit runtime-core#4).
        self._current_project = self.config_store.infer_project_from_config(config, config_filepath)
        print("[Project Switch] Applying config settings...")
        self.apply_config(config)
        # A2 (#t-023 follow-up): the new project starts as a restart does -- no track, no slot,
        # no hold of the old one -- and this switch's silence is never a camera stall (D34).
        if self.start_clean is not None:
            self.start_clean()

        # 10. Update project tracking
        self.config_store.remember_last_project(self._current_project)

        # 11. Update recorder
        self.recorder.set_project(self._current_project)

        # 12. Clear any pending operations that were set during config apply
        self.models._pending_model_switch = None
        self.models._pending_trt_switch = None
        self.models._pending_trt_build = None
        self.models._pending_model_for_trt_build = None

        # 13. Reopen camera if it was open (using new camera source from config if specified)
        camera_source = config.get("camera_source", self.camera.state.source)
        if camera_was_open or camera_source != self.camera.state.source:
            print(f"[Project Switch] Opening camera {camera_source}...")
            if self.cameras._attempt_camera_connect(camera_source):
                time.sleep(0.3)
                if self.camera.cap:
                    for _ in range(5):
                        self.camera.cap.grab()

        # 14. Update UI
        self._update_topbar_state(selected_filepath=config_filepath)
        self.recording._update_recording_ui()
        if self.ui.available:
            self.ui.sync_combo("model", base_name)
            self.ui.set_trt_checkbox(self.models.model_manager.is_using_tensorrt())
            self.models._update_trt_banner()
            self.ui.set_active_profile(self._active_profile)
            self.ui.update_camera_sources(self.cameras._camera_ui_sources(), self.camera.state.source, self.camera.state.unavailable)

            cam_type_str = ""
            if self._use_unified_camera and self.unified_camera is not None and self.unified_camera.is_open:
                if self.unified_camera.source_type == CameraSource.IDS_PEAK:
                    cam_type_str = "IDS_PEAK"
                else:
                    cam_type_str = "OPENCV"
            elif self.camera.state.is_open:
                cam_type_str = "OPENCV"
            self.ui.set_camera_type(cam_type_str)

            self.ui.update_camera_status(
                self.camera.state.is_open,
                self.camera.state.source,
                reconnecting=self.cameras._camera_reconnecting,
            )

        # 15. Resume processing
        self.models._model_loading = False

        print(f"[Project Switch] Complete: {self._current_project}")
        print(f"{'='*60}\n")
        return True

    def _failed_switch_not_live(self):
        """A2 (#t-023 follow-up): a switch that fails keeps the old project -- same wall, same
        dancers: its tracks and slots stay -- but the camera it closed was not live meanwhile
        (D34): that silence is not a camera stall, no keep-alive re-sends the old frame."""
        if self.camera_not_live is not None:
            self.camera_not_live()

    # ------------------------------------------------------------------
    # Save / load / profile callbacks
    # ------------------------------------------------------------------
    def _cb_save_config(self):
        self._cb_do_save_config(self._current_project)

    def _cb_save_as_config(self):
        if self.ui.available:
            self.ui.show_save_config_dialog(self._current_project)

    def _cb_load_config(self):
        if self.ui.available:
            self.ui.show_load_config_dialog(self.config_store.config_dir, self._current_project)

    def _snapshot_active_profile(self) -> Dict:
        """Capture live lighting-coupled values into the active profile bundle."""
        _, profile = config_schema.split_profile(self.saveable_config())
        self._profiles[self._active_profile] = dict(profile)
        return profile

    def _get_structured_config(self) -> Dict:
        """v2 payload for persistence: current values + the inactive profile bundle."""
        self._snapshot_active_profile()
        return config_schema.structure(
            self.saveable_config(), self._profiles, self._active_profile)

    def _cb_profile_switch(self, profile_name: str):
        """Top-bar switch: apply the other lighting profile atomically
        (pipeline values + IDS hardware via the existing apply path)."""
        name = str(profile_name).lower()
        if name not in config_schema.PROFILE_NAMES or name == self._active_profile:
            return
        current = self._snapshot_active_profile()
        self._active_profile = name
        # First switch to a never-calibrated profile: seed it from the current
        # one so the operator starts from a working state, then calibrates.
        bundle = self._profiles.get(name) or dict(current)
        self._profiles[name] = dict(bundle)
        print(f"[Profile] Switching lighting profile -> {name}")
        self.apply_config(bundle)
        self.request_reprocess()
        if self.ui.available:
            self.ui.set_active_profile(name)
            self.ui.show_toast(f"Lighting profile: {name.upper()}",
                               duration=2.5, color=(150, 200, 255))

    def _cb_do_save_config(self, project_name: str, kind: str = "explicit") -> bool:
        """A save of the project: ``kind`` "explicit" (Ctrl+S, the Save button, a remote SaveConfig, Save as, New
        project, the dancer step's Keep) writes every live value, as always; "calibrate" (#t-080: a successful
        Calibrate saves itself) writes what an autosave would -- the values not confirmed yet held back.  Both
        add a version.  True when written."""
        self.autosave.wait_idle()       # #t-080: an autosave being written lands first: this one is the newest
        automatic = kind != "explicit"
        try:
            if automatic:
                payload = config_schema.structure(dict(self.auto_saveable_config()), self._profiles,
                                                  self._active_profile)
                filepath = self.config_store.save(project_name, payload, meta={"saved_by": kind})
            else:
                payload = self._get_structured_config()
                filepath = self.config_store.save(project_name, payload)
        except (OSError, TypeError, ValueError) as e:
            # The write is atomic (ARCH-8): a failed save leaves the previous
            # history intact; say so instead of a silent console line.
            print(f"[Config] ERROR: save failed, previous saves untouched: {e}")
            if self.ui.available:
                self.ui.show_toast(f"Save FAILED: {e}", duration=6.0,
                                   color=(255, 80, 80))
            return False
        if filepath:
            self.current_config_path = filepath
        if self.on_saved is not None and not automatic:
            try:
                self.on_saved()
            except Exception as e:  # noqa: BLE001 - the save itself went
                print(f"[Config] save hook failed: {type(e).__name__}: {e}")
        new_project = sanitize_project_name(project_name)
        # Only switch recorder project if the name actually changed
        # (avoids stopping playback when saving to the same project)
        if new_project != self._current_project:
            self._current_project = new_project
            self.recorder.set_project(self._current_project)
            self.recording._update_recording_ui()  # Refresh slots for new project
        try:                            # #t-080: what was written is the autosave's baseline; its group closes
            self.autosave.saved(self._current_project, payload, config_schema.flatten(payload))
        except Exception as e:  # noqa: BLE001 - the save itself went
            print(f"[Autosave] baseline not taken: {type(e).__name__}: {e}")
        self._update_topbar_state()
        if self.ui.available:
            self.ui.show_save_indicator("Saved!")
        print(f"Config saved{' (' + kind + ')' if automatic else ''}: {filepath}")
        return True

    def save_calibration(self) -> bool:
        """#t-080: a successful Calibrate saves the project by itself, as « Save to project » does -- only when a
        project is loaded (the startup picker, Start blank: the card keeps its « Save to project »)."""
        if self.autosave.project is None:
            print("[Calibrate] not saved by itself: no project loaded - the card keeps « Save to project »")
            return False
        return self._cb_do_save_config(self._current_project, kind="calibrate")

    # ------------------------------------------------------------------
    # #t-080 autosave: the manager's side (runtime/autosave.py has the rules)
    # ------------------------------------------------------------------
    @property
    def project_loaded(self) -> bool:
        return self.autosave.project is not None

    def _autosave_snapshot(self):
        """(project, structured payload, flat) an autosave writes now (the loop's thread)."""
        flat = dict(self.auto_saveable_config())
        return self._current_project, config_schema.structure(flat, self._profiles, self._active_profile), flat

    def _autosave_write(self, project: str, payload: Dict) -> str:
        """The worker thread: a normal timestamped version (ConfigStore.save, atomic), marked as an autosave."""
        return self.config_store.save(project, payload, meta={"saved_by": "autosave"})

    def _autosave_saved(self, project: str, path: str, history=None) -> None:
        """An autosave landed (the loop): it is the version in use, the Config version list shows it (the list the
        worker read after its write: no folder walk on the loop -- ``_update_topbar_state`` lists every project)."""
        if project != self._current_project:
            return
        self.current_config_path = path
        if history is None:
            self._update_topbar_state(selected_filepath=path)
        elif self.ui.available:
            here = os.path.abspath(path)
            display = next((d for d, p in history.configs if os.path.abspath(p) == here),
                           format_config_display(os.path.basename(path)))
            self.ui.update_config_list(history.configs, display)
            self.ui.set_current_config(display)
        if self.ui.available:           # the check beside the Save button; an open Calibrate card says saved
            self.ui.show_save_indicator("Saved!")
        if self.on_auto_saved is not None:
            self.on_auto_saved()

    def _autosave_status(self, text: str, state: str) -> None:
        show = getattr(self.ui, "show_autosave_status", None)
        if self.ui.available and callable(show):
            show(text, state)

    def _autosave_loaded(self, config_filepath: str) -> None:
        """After a project load: what it left in memory is the baseline -- never a change to write."""
        try:
            if self.on_loaded is not None:
                self.on_loaded()
            flat = dict(self.saveable_config())
            payload = config_schema.structure(flat, self._profiles, self._active_profile)
            try:
                when = datetime.fromtimestamp(os.path.getmtime(config_filepath))
            except OSError:
                when = None
            self.autosave.loaded(self._current_project, payload, flat, when)
        except Exception as e:  # noqa: BLE001 - the load went; no autosave until a save
            print(f"[Autosave] off until the next save: the loaded state was not read ({type(e).__name__}: {e})")
            self.autosave.unloaded()

    def _cb_do_load_config(self, filepath: str):
        """Handle config load request - defers to main loop for proper sequencing."""
        # Defer the actual project switch to main loop to avoid race conditions
        # The main loop will call _execute_project_switch() which handles:
        # - Stopping recording/playback
        # - Closing camera
        # - Loading model with correct imgsz
        # - Applying config
        # - Reopening camera
        print(f"Queuing project switch to: {os.path.basename(filepath)}")
        self._pending_project_switch = filepath
        self.models._model_loading = True  # Block processing immediately

    def _cb_project_select(self, project_name: str):
        latest = self.config_store.latest_for_project(project_name)
        if latest:
            self._cb_do_load_config(latest)
            print(f"Loaded latest config for project: {project_name}")
        else:
            print(f"No configs found for project: {project_name}")

    def _cb_config_select(self, project_name: str, config_display: str):
        history = self.config_store.project_history(project_name)
        for display, filepath in history.configs:
            if display == config_display:
                self._cb_do_load_config(filepath)
                return
        print(f"Config not found: {config_display}")

    # ------------------------------------------------------------------
    # Startup project picker (ROADMAP §7B)
    # ------------------------------------------------------------------
    def _show_startup_project_picker(self):
        """Populate and show the launch-time project picker."""
        self.capture_code_defaults()   # A2: nothing has loaded yet -- the code defaults
        if not self.ui.available:
            return
        infos = self.config_store.list_projects_by_date()
        rows = [(i.name, i.last_saved_display, i.save_count) for i in infos]
        last = self.config_store.read_last_project() or ""
        self.ui.show_project_picker(rows, last_project=last)

    def _cb_project_launch(self, name: str):
        """Picker 'Launch' / Enter → queue a switch to the project's latest config."""
        print(f"[Picker] Launching project: {name}")
        self._cb_project_select(name)

    def _cb_project_rename(self, old: str, new: str):
        self.autosave.wait_idle()               # #t-080: no autosave lands in a folder that moves
        result = self.config_store.rename_project(old, new)
        if result is None:
            if self.ui.available:
                self.ui.show_toast("Rename failed - name already in use?",
                                   duration=3.0, color=(255, 180, 80))
        else:
            print(f"[Picker] Renamed '{old}' -> '{result}'")
            if self._current_project == old:
                self._current_project = result
                self.autosave.renamed(result)   # #t-080
        self._show_startup_project_picker()  # refresh the list

    def _cb_project_delete(self, name: str):
        self.autosave.wait_idle()               # #t-080: no autosave lands in a folder being deleted
        if self.config_store.delete_project(name):
            print(f"[Picker] Deleted project: {name}")
            if name == self._current_project:
                self.autosave.unloaded()        # #t-080: never written back by itself
        elif self.ui.available:
            self.ui.show_toast(f"Could not delete '{name}'",
                               duration=3.0, color=(255, 180, 80))
        self._show_startup_project_picker()  # refresh (may now be empty)

    def _cb_project_new(self, name: str) -> bool:
        """Picker 'New': a project named by the operator, from the defaults (the
        D33 detection settings: l@1536 since 28/11, confidence 0.15, intermittent confirm)
        plus the last project's camera rig -- the blank start below -- saved at
        once under its name, so the session never works in 'default'."""
        project = sanitize_project_name(name or "")
        if not (name or "").strip() or project == "default":
            if self.ui.available:
                self.ui.show_toast("New project: give it a name", duration=3.0,
                                   color=(255, 180, 80))
            self._show_startup_project_picker()
            return False
        if project in self.config_store.list_projects():
            if self.ui.available:
                self.ui.show_toast(f"'{project}' already exists - pick another name",
                                   duration=3.0, color=(255, 180, 80))
            self._show_startup_project_picker()
            return False
        print(f"[Picker] New project: {project}")
        if not self._cb_project_blank():
            return False
        self._cb_do_save_config(project)
        return True

    def _cb_project_blank(self):
        """Picker 'Start blank' → load the default model, no project.

        The new project keeps the CAMERA RIG of the most recently used project
        (crop, exposure/gain, mirror/rotation, camera source, on-camera rig
        sheet) and the venue's set-up (OSC target, camera link limit; the owner,
        27/11): a blank start used to reopen the IDS at the code's crop 1.0
        while every project ran 1.37.  The scene (ROI, mask, calibration,
        empty-wall plate) starts from the code defaults -- and so does EVERY project key off
        that rig (A2: _start_from_code_defaults), never the previous project's session value;
        the automatic swipe starts at the build's default mode (P6, core.swipe_auto.default_mode:
        suggest while the build releases it, else off), set here for every caller."""
        print("[Picker] Starting blank (default model)")
        self.autosave.unloaded()        # #t-080: no project until New's save -- nothing saves itself before
        defaults = self._start_from_code_defaults()
        source = self._inherit_camera_rig()
        ok = self.models._load_default_model_startup()
        if ok and defaults:
            self._apply_code_defaults(defaults)   # A2: a failed load keeps what was there
        # A2 (#t-023 follow-up): a new project starts clean as a switch does (no track, no slot,
        # no stall bridged over its model load); a failed load keeps what was there, not live.
        if ok and self.start_clean is not None:
            self.start_clean()
        elif not ok:
            self._failed_switch_not_live()
        # P6: before New's first Save, so that Save writes it; a failed load keeps the mode
        if ok and self.set_swipe_auto is not None:
            self.set_swipe_auto(swipe_auto_default())
        # After the model load (it pauses/reopens the current camera): one open
        # of the inherited camera, already at the inherited crop.
        if ok and source is not None:
            source = self.cameras._normalize_camera_source(source)
            if source != self.cameras._normalize_camera_source(self.camera.state.source) \
                    or not self.camera.state.is_open:
                print(f"[New project] Opening the inherited camera {source}...")
                self.cameras._attempt_camera_connect(source)
        return ok

    def _last_used_project_config(self):
        """(project, config path, validated flat config, validation warnings) of
        the most recently used project: the last-project pointer, else the most
        recently saved project; an unreadable latest save falls through to the
        next project.  None when there is no readable project."""
        last = self.config_store.read_last_project()
        names = [last] if last else []
        names += [i.name for i in self.config_store.list_projects_by_date() if i.name != last]
        for name in names:
            path = self.config_store.latest_for_project(name)
            if not path:
                continue
            try:
                raw = self.config_store.load(path)
            except (OSError, ValueError) as e:
                print(f"[New project] {name}: {os.path.basename(path)} unreadable ({e})")
                continue
            flat, warnings = config_schema.validate_flat(config_schema.flatten(raw))
            return name, path, flat, warnings
        return None

    def _inherit_camera_rig(self) -> Optional[str]:
        """Apply the camera-rig subset (config_schema.inherited_rig) of the most
        recently used project to the live session; log + toast what came from
        where.  Returns the inherited camera source (None: nothing inherited)."""
        found = self._last_used_project_config()
        if found is None:
            print("[New project] No previous project: camera rig at the code defaults")
            return None
        name, path, flat, warnings = found
        rig = config_schema.inherited_rig(flat)
        rig_keys = config_schema.NEW_PROJECT_CARRIED_KEYS
        for w in warnings:
            if w.split(":", 1)[0].split(".", 1)[0] in rig_keys:
                print(f"[New project] {name}: {w}")
        source = rig.pop("camera_source", None)
        source = str(source) if source is not None else None
        if rig:
            # A partial apply (no model/camera_source key): only these keys change.
            self.apply_config(rig)
        parts = []
        if source is not None:
            parts.append(f"camera {source}")
        if "ids_ratio" in rig:
            parts.append(f"crop {float(rig['ids_ratio']):.2f}")
        if "ids_exposure_us" in rig:
            parts.append(f"exposure {float(rig['ids_exposure_us']):.0f} us")
        if "ids_gain_db" in rig:
            parts.append(f"gain {float(rig['ids_gain_db']):.1f} dB")
        if "input_mirror" in rig or "input_rotation" in rig:
            parts.append(f"mirror {'on' if rig.get('input_mirror') else 'off'}"
                         f" / rotation {int(rig.get('input_rotation') or 0)}")
        if "osc_ip" in rig or "osc_port" in rig:              # A2: the venue's set-up
            parts.append(f"OSC to {rig.get('osc_ip', '(kept)')}:{rig.get('osc_port', '(kept)')}")
        if "ids_throughput_limit_mbps" in rig:
            mbps = float(rig["ids_throughput_limit_mbps"] or 0)
            parts.append("link limit " + (f"{mbps:g} MB/s" if mbps > 0 else "the camera's own"))
        sheet = rig.get("rig") or {}
        parts.append("rig sheet " + (", ".join(f"{k}={v}" for k, v in sheet.items())
                                     if sheet else "empty"))
        print(f"[New project] Camera rig inherited from '{name}' "
              f"({os.path.basename(path)}): " + "; ".join(parts))
        print("[New project] Not inherited (per scene, code defaults): ROI, exclusion mask, "
              "gamma/CLAHE/MOG2 calibration, sensitivity, empty-wall plate, rig distances/"
              "focus/markers/notes")
        if self.ui.available:
            short = [p for p in parts if not p.startswith("rig sheet")]
            self.ui.show_toast(f"New project: camera rig from '{name}' ("
                               + ", ".join(short or ["rig sheet"]) + ")",
                               duration=6.0, color=(150, 200, 255))
        return source

    # ------------------------------------------------------------------
    # A2 (#t-023 follow-up, two reviews 27/11): a new project starts from the code defaults
    # ------------------------------------------------------------------
    def capture_code_defaults(self) -> None:
        """Keep the app's startup state -- what a fresh launch saves: the code default of every
        project key -- for New project / Start blank.  Called at the startup doors (the picker,
        a project switch) before any project applies; the first capture is kept."""
        if self._code_defaults is None:
            self._code_defaults = dict(self.saveable_config())

    def _start_from_code_defaults(self) -> Dict:
        """New project / Start blank: every project key OFF the rig a new project carries
        (config_schema.NEW_PROJECT_CARRIED_KEYS) goes back to its code default, so the new
        project's first Save never writes the previous project's session value.  The rig keys
        are not touched here (_inherit_camera_rig applies them: one camera open).  The model
        keys are set now, for the default model load that follows (as a switch's step 6); the
        others are returned, for _apply_code_defaults once that load succeeded."""
        if self._code_defaults is None:
            print("[New project] No startup state kept: the session stands for the code defaults")
            self.capture_code_defaults()
        # swipe_auto is not among them: the startup state holds off (nothing of the automatic swipe
        # runs before a project applies), a new project the default -- _cb_project_blank sets it
        defaults = {k: v for k, v in self._code_defaults.items()
                    if k not in config_schema.NEW_PROJECT_CARRIED_KEYS and k != "swipe_auto"}
        model = {k: defaults.pop(k) for k in ("model", "use_tensorrt", "yolo_shape", "fp16")
                 if k in defaults}
        if "yolo_imgsz" in defaults:
            self.settings.imgsz = int(defaults["yolo_imgsz"])
            self.models.model_manager.set_imgsz(self.settings.imgsz)
        if "yolo_shape" in model:
            from core.input_shape import parse_shape
            shape = parse_shape(model["yolo_shape"])
            self.models.model_manager.set_shape(shape)
            self.settings.yolo_shape = shape
        if "use_tensorrt" in model:
            self.models._trt_requested = bool(model["use_tensorrt"])
        if "fp16" in model:
            self.settings.use_fp16 = bool(model["fp16"])
        return defaults

    def _apply_code_defaults(self, defaults: Dict) -> None:
        """A PARTIAL apply (no model / camera_source key): each default given explicitly, the rig
        keys absent, so the full-config resets (mirror, rig sheet, plate) stay off."""
        self.apply_config(defaults)
        print(f"[New project] {len(defaults)} project keys at their code defaults (+ the model "
              "keys); carried from the last project: "
              + ", ".join(config_schema.NEW_PROJECT_CARRIED_KEYS))

    # ------------------------------------------------------------------
    # Safe defaults / validation warnings
    # ------------------------------------------------------------------
    def _cb_save_safe_defaults(self):
        """Save current settings as safe defaults for this project."""
        filepath = self.config_store.save_safe_defaults(self._current_project, self._get_structured_config())
        if self.ui.available:
            self.ui.show_save_indicator("Safe defaults saved!")
        print(f"Safe defaults saved: {filepath}")

    def _report_config_warnings(self, cfg_warnings):
        """Console detail + one summary toast for config-load validation warnings."""
        for w in cfg_warnings:
            print(f"[Config] {w}")
        if cfg_warnings:
            if self.ui.available:
                self.ui.show_toast(
                    f"Config: {len(cfg_warnings)} value(s) adjusted on load - see console",
                    duration=4.0, color=(255, 200, 100),
                )

    @staticmethod
    def _fill_defaults(flat: Dict, source: str) -> Dict:
        """D33: fill the detection keys a full config lacks with the code
        defaults (the D27 settings) and say which; stored keys are kept."""
        config, filled = config_schema.fill_detection_defaults(flat)
        if filled:
            print(f"[Config] {source} has no " + ", ".join(filled)
                  + " -> code defaults (D33): "
                  + ", ".join(f"{k}={config[k]}" for k in filled))
        return config

    def _cb_load_safe_defaults(self):
        """Load safe defaults for this project."""
        raw = self.config_store.load_safe_defaults(self._current_project)
        if raw:
            structured = config_schema.migrate(raw)
            config, cfg_warnings = config_schema.validate_flat(config_schema.flatten(structured))
            self._report_config_warnings(cfg_warnings)
            config = self._fill_defaults(config, "_safe_defaults.json")
            # Check if model or imgsz would change
            model_changes = config.get("model", self.models.current_model_name) != self.models.current_model_name
            imgsz_changes = config.get("yolo_imgsz", self.settings.imgsz) != self.settings.imgsz
            trt_changes = config.get("use_tensorrt", self.models.model_manager.is_using_tensorrt()) != self.models.model_manager.is_using_tensorrt()

            if model_changes or imgsz_changes or trt_changes:
                # Need full project switch for model/imgsz/trt changes
                # Save the config temporarily and trigger a project switch
                temp_path = self.config_store.save(self._current_project, structured)
                self._pending_project_switch = temp_path
                self.models._model_loading = True
            else:
                # No model changes, just apply config directly
                self._profiles = {n: dict(b) for n, b in structured["profiles"].items()}
                self._active_profile = structured.get("active_profile", config_schema.DEFAULT_PROFILE)
                self.apply_config(config)
                if self.ui.available:
                    self.ui.set_active_profile(self._active_profile)
            if self.ui.available:
                self.ui.show_save_indicator("Safe defaults loaded!")
            print(f"Safe defaults loaded for project: {self._current_project}")
        else:
            print(f"No safe defaults found for project: {self._current_project}")
