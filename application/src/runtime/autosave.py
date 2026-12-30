"""#t-080 (Thomas, 8/12): the project saves itself.

Two Calibrates were left unsaved on site, one until a remote save four minutes later: a relaunch would have lost
them.  The technician must not have to remember Ctrl+S.  Every change of a setting the project saves -- a GUI
slider, checkbox or combo, a keyboard shortcut, a remote command, a ROI drag or a mask paint -- arms this saver;
a few seconds after the LAST change (a slider drag is one save) it writes the project, the way Ctrl+S does
(``ConfigStore.save``: ``<project>_<YYYYmmdd_HHMMSS>.json``, so the Config version list in 1 Rig is the way back),
and only when the config differs from the last save or load.

Coalescing (the Config version list must stay readable): the autosaves of one stretch of work form a group; an
autosave within ``AUTOSAVE_COALESCE_S`` of its group's FIRST autosave replaces the group's file (written as a new
version, then the previous autosave of the group removed), a later one starts a new group.  So a long evening of
tweaks leaves one version per 10 minutes, and the newest state is always on disk.  Explicit saves (Ctrl+S, the
Save button, a remote SaveConfig, Save as, the dancer step's Keep) and Calibrate's own save always add a version
and close the group: what someone chose to keep is never replaced.  A group lives in memory only: the first
autosave after a launch or a load never touches a file of an earlier session.

Nothing is written while no project is loaded (the startup picker, Start blank), by a load (its baseline is what
the load left in memory, values the app set by itself included), while something is busy (a project switch, a
model load, a Calibrate, the dancer step and its card: ``busy``), and never from the main loop's thread when the
write may be slow: the payload is serialised on the loop (one json.dumps, well under a millisecond) and written by
a worker thread (fsync + an atomic replace: a few ms, up to ~0.4 s when Windows' antivirus holds the file).  The
outcome is taken back on the loop at the next tick.  A failed write logs one line and is retried at the next
change.  Nothing here raises into the main loop.
"""
from __future__ import annotations

import json
import os
import threading
import time
from datetime import datetime
from typing import Callable, Dict, Optional, Tuple

AUTOSAVE_DEBOUNCE_S = 3.0          # after the last change: a slider drag, a typed field are one save
AUTOSAVE_MAX_WAIT_S = 30.0         # ... but never later than this after the first change not saved (a remote
                                   # script, a dial turned for minutes: changes that never pause)
AUTOSAVE_COALESCE_S = 600.0        # an autosave within 10 min of its group's first replaces the group's file
USE_IT_HOLD_S = 10.0               # « Use it » is saved once FPS stayed out of the red that long in RUN
USE_IT_RUN_WARMUP_S = 1.5          # the FPS figure is a 1 s window: the first one in RUN still holds STANDBY's frames
FPS_RED_AT = 10.0                  # the top bar's FPS is red at or below this (gui.WallDanceGUI._fps_color)

# The commands that change no project setting by themselves -- or save / load the project, or start a flow whose
# outcome saves itself (Calibrate) or is answered by a later command (Apply, Keep): they arm nothing.  Any other
# command is a setting change; the comparison with the last save drops those that changed nothing.
NOT_A_SETTING = frozenset({
    "SetState", "Quit", "CheckReadiness", "RunDryRunReplay", "RunCalibSweep", "RunKnownNTune",
    "RunSettingsSwipe", "CancelSettingsSwipe", "DismissSwipeNotice", "ResetTracker", "CapturePlate",
    "BgCapture", "StartCalibration", "StartDancersRun", "ClearCalib2Pool", "ViewCalib2Pool", "ViewAimCalibState",
    "StartDancerStep", "DancerStepDecision", "UseFittedInput", "RebuildTrt", "RefreshCameras",
    "SaveConfig", "SaveConfigAs", "RequestLoadConfigDialog", "LoadConfig", "SelectProject", "SelectConfigVersion",
    "SaveSafeDefaults", "LaunchProject", "RenameProject", "DeleteProject", "StartBlankProject", "NewProject",
    "PlaybackControl", "SelectSlot", "PlaySlotRecording", "StartRecordingSlot", "StopRecording",
    "ImportVideoToSlot", "RequestIssueReport", "SubmitIssue", "IssueDialogClosed", "ShowQr",
    "SetRemoteControl", "SupportMessage", "AckSupportMessage",
    "IgnoreHeightProposal",          # #t-082 (« Use N px » is a setting change: it saves)
})

# The model and its input, as a project saves them: « Use it » changes them, held back until its FPS hold
USE_IT_KEYS = ("model", "yolo_imgsz", "yolo_shape")
# ... and what a swipe's Apply of a slower model changes, held back while its frames are watched (P7 sguard2)
SWIPE_WATCH_KEYS = ("model", "yolo_imgsz", "yolo_shape", "confidence", "sensitivity_conf_seed",
                    "mog2_var_threshold")


def canonical(payload: Dict) -> str:
    """The comparable form of a payload: what a save writes, keys sorted (tuples and lists alike)."""
    return json.dumps(payload, sort_keys=True, default=str)


def saved_label(when: Optional[datetime] = None, now: Optional[datetime] = None) -> str:
    """« saved 21:04:12 » today, « saved 07/12 21:04 » another day."""
    when = when or datetime.now()
    now = now or datetime.now()
    if when.date() == now.date():
        return f"saved {when.strftime('%H:%M:%S')}"
    return f"saved {when.strftime('%d/%m %H:%M')}"


class _Group:
    __slots__ = ("project", "path", "anchor")

    def __init__(self, project: str, path: str, anchor: float) -> None:
        self.project, self.path, self.anchor = project, path, anchor


class AutoSaver:
    """The debounce, the comparison, the coalescing and the off-loop write.  Every call comes from the main loop's
    thread except the worker's own write; the worker only writes and reports."""

    def __init__(
        self,
        snapshot: Callable[[], Optional[Tuple[str, Dict]]],
        write: Callable[[str, Dict], str],
        busy: Callable[[], Optional[str]] = lambda: None,
        on_saved: Optional[Callable[[str, str], None]] = None,
        on_status: Optional[Callable[[str, str], None]] = None,
        clock: Callable[[], float] = time.monotonic,
        threaded: bool = True,
        debounce_s: float = AUTOSAVE_DEBOUNCE_S,
        coalesce_s: float = AUTOSAVE_COALESCE_S,
        remove: Callable[[str], None] = os.remove,
        listing: Optional[Callable[[str], object]] = None,
    ) -> None:
        self.snapshot = snapshot           # () -> (project, structured payload) to save now, None: nothing may be
        self.write = write                 # (project, payload) -> path: ConfigStore.save (worker thread)
        self.busy = busy                   # () -> why not now (None: it may)
        self.on_saved = on_saved           # (project, path, listing) on the loop after an autosave
        self.listing = listing             # (project) -> the version list, read by the worker after its write
        self.on_status = on_status         # (text, state) state: "saved" | "saving" | "failed" | ""
        self.clock = clock
        self.threaded = threaded
        self.debounce_s = float(debounce_s)
        self.coalesce_s = float(coalesce_s)
        self.remove = remove
        self.project: Optional[str] = None     # the project the baseline is of; None: none loaded, nothing written
        self.baseline: Optional[str] = None    # canonical() of the last save or load
        self.baseline_flat: Optional[Dict] = None   # its flat values (what an excluded key keeps)
        self.touched_at: Optional[float] = None     # the last setting change not saved yet
        self.first_touch_at: Optional[float] = None  # the first one since the last save (AUTOSAVE_MAX_WAIT_S)
        self.max_wait_s = AUTOSAVE_MAX_WAIT_S
        self.status = ""
        self.saves = 0                          # autosaves written (tests, the log)
        self.last_error: Optional[str] = None
        self._group: Optional[_Group] = None
        self._worker: Optional[threading.Thread] = None
        self._result = None                     # (project, path, canon, flat, replaced, anchor, error)
        self._inflight = None                   # what the worker writes: (project, canon, flat, replace, anchor)

    # ------------------------------------------------------------------ the inputs
    def touch(self, now: Optional[float] = None) -> None:
        """A setting changed (an operator's act): save a few seconds after the last one."""
        if self.project is None:
            return
        self.touched_at = self.clock() if now is None else now
        if self.first_touch_at is None:
            self.first_touch_at = self.touched_at

    @property
    def pending(self) -> bool:
        return self.touched_at is not None or self._inflight is not None

    def saved(self, project: str, payload: Dict, flat: Optional[Dict] = None, when: Optional[datetime] = None,
              path: Optional[str] = None) -> None:
        """An explicit save or Calibrate's wrote ``payload`` (on the loop): it is the baseline, the autosave group
        closes (the next autosave adds a version), a change not saved yet is in it."""
        self.wait_idle()
        self.project = project
        self.baseline = canonical(payload)
        self.baseline_flat = dict(flat) if flat is not None else None
        self._group = None
        self.touched_at = self.first_touch_at = None
        self._set_status(saved_label(when), "saved")

    def loaded(self, project: str, payload: Dict, flat: Optional[Dict] = None, when: Optional[datetime] = None) -> None:
        """A project load: what the load left in memory is the baseline -- values the app set by itself while
        loading are never a change; nothing is written."""
        self.saved(project, payload, flat, when)

    def unloaded(self) -> None:
        """No project (Start blank, the current project deleted): nothing is written until one is saved or loaded."""
        self.wait_idle()
        self.project = None
        self.baseline = self.baseline_flat = None
        self._group = None
        self.touched_at = self.first_touch_at = None
        self._set_status("", "")

    def renamed(self, project: str) -> None:
        """The current project was renamed: its folder moved -- the group's file with it."""
        self.wait_idle()
        if self.project is not None:
            self.project = project
        self._group = None

    # ------------------------------------------------------------------ the loop
    def tick(self, now: Optional[float] = None) -> bool:
        """Each main-loop tick: take a finished write back, then write when the last change is old enough and
        nothing is busy.  True when a write started (or ran, unthreaded).  Never raises."""
        try:
            self._take_result()
            if self.touched_at is None or self._inflight is not None or self.project is None:
                return False
            now = self.clock() if now is None else now
            first = self.first_touch_at if self.first_touch_at is not None else self.touched_at
            if now - self.touched_at < self.debounce_s and now - first < self.max_wait_s:
                return False
            if self.busy():
                return False                  # stays armed: it goes once nothing is busy
            return self._start(now)
        except Exception as exc:  # noqa: BLE001 - the show goes on, the next change tries again
            self.touched_at = self.first_touch_at = None
            self._fail(f"{type(exc).__name__}: {exc}")
            return False

    def flush(self, timeout: float = 5.0) -> None:
        """At shutdown: a change still waiting for its few seconds is written now (unless something is busy), and
        the write is waited for.  Never raises."""
        try:
            self.wait_idle(timeout)
            if self.touched_at is not None and self.project is not None and not self.busy():
                threaded, self.threaded = self.threaded, False
                try:
                    self._start(self.clock())
                finally:
                    self.threaded = threaded
            self._take_result()
        except Exception as exc:  # noqa: BLE001
            self._fail(f"{type(exc).__name__}: {exc}")

    def wait_idle(self, timeout: float = 5.0) -> None:
        """Before an explicit save or a project switch: the autosave being written lands first (then the explicit
        save is the newest file, and the switch never meets a write of the project it leaves)."""
        w = self._worker
        if w is not None:
            w.join(timeout)
        self._take_result()

    # ------------------------------------------------------------------ the write
    def _start(self, now: float) -> bool:
        snap = self.snapshot()
        if snap is None:
            self.touched_at = self.first_touch_at = None
            return False
        project, payload, flat = snap if len(snap) == 3 else (snap[0], snap[1], None)
        canon = canonical(payload)
        self.touched_at = self.first_touch_at = None
        if project == self.project and canon == self.baseline:
            return False                      # changed back, or nothing that is saved changed
        g = self._group
        replace = g.path if (g is not None and g.project == project and now - g.anchor < self.coalesce_s) else None
        anchor = g.anchor if replace is not None else now
        self._inflight = (project, canon, flat, replace, anchor)
        self._set_status("saving...", "saving")
        if self.threaded:
            self._worker = threading.Thread(target=self._run, args=(project, canon, replace),
                                            name="autosave", daemon=True)
            self._worker.start()
        else:
            self._run(project, canon, replace)
            self._take_result()
        return True

    def _run(self, project: str, canon: str, replace: Optional[str]) -> None:
        """The worker: write a new version, then remove the group's previous autosave."""
        path, error, removed, listed = None, None, None, None
        try:
            path = self.write(project, json.loads(canon))
            if replace and os.path.abspath(replace) != os.path.abspath(path):
                try:
                    self.remove(replace)
                    removed = replace
                except FileNotFoundError:
                    pass
                except OSError as exc:        # kept: one more version in the list, never a lost one
                    print(f"[Autosave] the previous autosave {os.path.basename(replace)} stays ({exc})")
        except Exception as exc:  # noqa: BLE001 - reported on the loop
            error = f"{type(exc).__name__}: {exc}"
        if error is None and self.listing is not None:
            try:                              # the folder listing off the loop too (a stat per version)
                listed = self.listing(project)
            except Exception as exc:  # noqa: BLE001 - the list refreshes at the next save
                print(f"[Autosave] version list not read: {type(exc).__name__}: {exc}")
        self._result = (path, error, removed, listed)

    def _take_result(self) -> None:
        if self._inflight is None:
            return
        w = self._worker
        if w is not None and w.is_alive():
            return
        result, self._result = self._result, None
        inflight, self._inflight = self._inflight, None
        self._worker = None
        if result is None:
            return
        project, canon, flat, _replace, anchor = inflight
        path, error, removed, listed = result
        if error is not None:
            self._group = None                # the next one adds a version: the group's file may be gone
            self._fail(error)
            return
        self.saves += 1
        self.last_error = None
        self.project = project
        self.baseline = canon
        self.baseline_flat = dict(flat) if flat is not None else self.baseline_flat
        self._group = _Group(project, path, anchor)
        print(f"[Autosave] {project}: {os.path.basename(path)}"
              + (f" (replaces {os.path.basename(removed)})" if removed else ""))
        self._set_status(saved_label(), "saved")
        if self.on_saved is not None:
            try:
                self.on_saved(project, path, listed)
            except Exception as exc:  # noqa: BLE001 - the file is written
                print(f"[Autosave] after the save: {type(exc).__name__}: {exc}")

    def _fail(self, error: str) -> None:
        self.last_error = error
        print(f"[Autosave] NOT saved ({error}) - the next change tries again; Ctrl+S saves by hand")
        self._set_status("NOT saved", "failed")

    def _set_status(self, text: str, state: str) -> None:
        self.status = text
        if self.on_status is not None:
            try:
                self.on_status(text, state)
            except Exception as exc:  # noqa: BLE001
                print(f"[Autosave] status not shown: {type(exc).__name__}: {exc}")
