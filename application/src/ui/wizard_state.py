"""Calibrate All wizard — the pure state machine (no dpg anywhere).

DECOMPOSITION_PLAN post-Phase-3 follow-up: one guided operator flow chaining
Calib1 (scene/lighting) → report card → Calib2 (dancers) → pool review →
apply → save, built **only** on the Phase 3 command/event vocabulary. H1 (hub
walldance#t-057) adds a second flow on the same machine, ``open_setup``: the
four setup steps -- the frame, the empty wall, a dancer, the card -- that a
new project walks to Save (tests/test_h1_setup_wizard.py). The two
calibration engines stay separate (different stage directions, cadence, trust
models) — this merges nothing but the UX.

This module is deliberately renderer-free so it is:
- headless-testable (tests/test_wizard_state.py), and
- reusable verbatim by the Phase 5 tablet client (a websocket renderer would
  serialize the same returned commands and feed the same events).

Contract:
- Operator actions (``start_scene``, ``apply_pool``, ...) mutate ``step`` and
  return the list of ``runtime.api`` commands the renderer must submit.
- Seam events are fed via ``on_progress`` / ``on_report_card`` /
  ``on_pool_changed``; the report/pool intakes return True when the wizard
  consumed the event (the adapter falls back to the classic dialogs on False,
  so both entry points — wizard and plain buttons — keep working).
- Run-end detection: the flows publish ``CalibProgress(None)`` both on success
  (immediately followed by the report card / pool event in the same drain) and
  on cancellation/stall (followed by nothing). ``on_progress(None)`` therefore
  moves RUNNING → *_ENDED, and the success event — arriving before the next
  render — moves *_ENDED onward; if nothing follows, the renderer shows the
  retry affordance. No timers needed.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from runtime import api

# Steps (string constants; trivially JSON-transportable for the tablet client)
INTRO = "intro"
SCENE_RUNNING = "scene_running"
SCENE_ENDED = "scene_ended"          # run ended, no report card (cancel/stall)
SCENE_REPORT = "scene_report"
DANCERS_READY = "dancers_ready"
DANCERS_RUNNING = "dancers_running"
DANCERS_ENDED = "dancers_ended"      # run ended, no pool event (cancel/stall)
POOL_REVIEW = "pool_review"
APPLIED = "applied"
CLOSED = "closed"

# H1 (hub walldance#t-057): the four setup steps -- the frame, the empty wall, a dancer, the card -- as a
# second flow on this machine (``open_setup``), beside Calibrate All. Each step is one screen; its states are
# what that screen shows. The wall is Calibrate (StartCalibration), the dancer is X4's dancer step
# (StartDancerStep / DancerStepDecision), the card is the readiness check (CheckReadiness), at most four lines.
FRAME = "frame"                      # 1: the wall drawn on the picture, how many dancers
WALL_READY = "wall_ready"            # 2: « the wall is empty » not pressed yet
WALL_RUNNING = "wall_running"
WALL_ENDED = "wall_ended"            # run ended, no report card (cancel/stall): try again
WALL_REPORT = "wall_report"          # its report shows: again, or next
DANCER_READY = "dancer_ready"        # 3: one dancer on the wall, then the press
DANCER_RUNNING = "dancer_running"
DANCER_ENDED = "dancer_ended"        # run ended, no card (cancel/stall/refusal): try again
DANCER_CARD = "dancer_card"          # its card: keep, or cancel - put back
CARD = "card"                        # 4: at most four lines, then Save

SETUP_STEP_NUMBER = {
    FRAME: 1,
    WALL_READY: 2, WALL_RUNNING: 2, WALL_ENDED: 2, WALL_REPORT: 2,
    DANCER_READY: 3, DANCER_RUNNING: 3, DANCER_ENDED: 3, DANCER_CARD: 3,
    CARD: 4,
}
SETUP_STEPS = 4
CARD_LINES = 4                       # the card reads four lines at most
_CARD_ORDER = {"fail": 0, "warn": 1, "skip": 2, "ok": 3}   # worst first; « not checked » is never green

MODE_CALIBRATE_ALL = "calibrate_all"
MODE_SETUP = "setup"


class WizardState:
    """State + transitions for the Calibrate All flow, and for the four setup steps (H1)."""

    def __init__(self) -> None:
        self.step: str = CLOSED
        self.mode: str = MODE_CALIBRATE_ALL
        self.progress_text: Optional[str] = None
        self.scene_summary: Optional[str] = None
        self.pool_rows: List[Dict[str, Any]] = []
        self.pool_proposal: str = ""
        self.applied_summary: Optional[str] = None
        self.apply_requested: bool = False
        # #t-080: the project was saved since this report (a Calibrate saves itself; an Apply autosaves)
        self.saved: bool = False
        # H1: the setup flow's facts
        self.dancers: Optional[int] = None         # how many dancers the operator set on step 1
        self.roi_set: bool = False                 # the wall is drawn (mouse in the editor, or a rect)
        self.dancer_line: Optional[str] = None     # the dancer step's card (DancerStepCard)
        self.dancer_details: str = ""
        self.dancer_check: str = ""
        self.dancer_kept: Optional[bool] = None    # True kept · False put back · None not run to a card
        self.card_requested: bool = False
        self.card_rows: List[Dict[str, Any]] = []

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------
    @property
    def active(self) -> bool:
        return self.step != CLOSED

    def open(self) -> List[api.Command]:
        """(Re)open the wizard at the intro step. No runtime effect."""
        self.__init__()
        self.step = INTRO
        return []

    def close(self) -> List[api.Command]:
        """Close from any step; cancels a run still collecting."""
        cmds: List[api.Command] = []
        if self.step in (SCENE_RUNNING, WALL_RUNNING):
            cmds.append(api.StartCalibration())   # toggle-cancel
        elif self.step == DANCERS_RUNNING:
            cmds.append(api.StartDancersRun())    # toggle-cancel
        elif self.step == DANCER_RUNNING:
            cmds.append(api.StartDancerStep())    # toggle-cancel
        elif self.step == DANCER_CARD:
            cmds.append(api.DancerStepDecision(keep=False))   # its card open: everything put back
        self.step = CLOSED
        return cmds

    # ------------------------------------------------------------------
    # H1 · the four setup steps
    # ------------------------------------------------------------------
    @property
    def setup_step(self) -> int:
        """1..4 while the setup flow shows a step, else 0 (the renderer's « step N of 4 »)."""
        if self.mode != MODE_SETUP:
            return 0
        return SETUP_STEP_NUMBER.get(self.step, 0)

    @property
    def frame_ready(self) -> bool:
        return self.step == FRAME and self.roi_set and self.dancers is not None

    def open_setup(self, dancers: Optional[int] = None, roi_set: bool = False) -> List[api.Command]:
        """(Re)open at step 1. ``dancers`` / ``roi_set``: what the project already holds (a loaded project
        has a wall and a count; a new one may not). No runtime effect."""
        self.__init__()
        self.mode = MODE_SETUP
        self.step = FRAME
        self.dancers = dancers if dancers is None or 1 <= int(dancers) <= 16 else None
        self.roi_set = bool(roi_set)
        return []

    # 1 · the frame
    def set_dancers(self, n: int) -> List[api.Command]:
        if self.step != FRAME:
            return []
        try:
            cmd = api.SetMaxDancers(int(n))
        except (TypeError, ValueError):
            return []
        self.dancers = int(n)
        return [cmd]

    def set_frame_rect(self, x: float, y: float, w: float, h: float) -> List[api.Command]:
        """The wall as a rect (normalized frame coords) -- the remote / tablet path; the desktop draws it with
        the mouse in the ROI editor and reports it with ``on_roi_drawn``."""
        if self.step != FRAME:
            return []
        try:
            cmd = api.SetRoiRect(x, y, w, h)
        except (TypeError, ValueError):
            return []
        self.roi_set = True
        return [cmd]

    def on_roi_drawn(self) -> bool:
        if self.step != FRAME:
            return False
        self.roi_set = True
        return True

    def frame_next(self) -> List[api.Command]:
        if not self.frame_ready:
            return []
        self.step = WALL_READY
        return []

    # 2 · the empty wall (Calibrate)
    def start_wall(self) -> List[api.Command]:
        if self.step not in (WALL_READY, WALL_ENDED, WALL_REPORT):
            return []
        self.step = WALL_RUNNING
        self.progress_text = None
        return [api.StartCalibration()]

    def cancel_wall_run(self) -> List[api.Command]:
        if self.step != WALL_RUNNING:
            return []
        self.step = WALL_READY
        return [api.StartCalibration()]          # toggle-cancel

    def wall_next(self) -> List[api.Command]:
        if self.step != WALL_REPORT:
            return []
        self.step = DANCER_READY
        return []

    # 3 · a dancer (X4's dancer step)
    def start_dancer(self) -> List[api.Command]:
        if self.step not in (DANCER_READY, DANCER_ENDED):
            return []
        self.step = DANCER_RUNNING
        self.progress_text = None
        self.dancer_line, self.dancer_details, self.dancer_check = None, "", ""
        return [api.StartDancerStep()]

    def cancel_dancer_run(self) -> List[api.Command]:
        if self.step != DANCER_RUNNING:
            return []
        self.step = DANCER_READY
        return [api.StartDancerStep()]           # toggle-cancel

    def decide_dancer(self, keep: bool) -> List[api.Command]:
        """The dancer step's card: keep (the app saves the project) moves on to the card; cancel puts
        everything back and stays on step 3 (again, or go on without it)."""
        if self.step != DANCER_CARD:
            return []
        self.dancer_kept = bool(keep)
        cmds: List[api.Command] = [api.DancerStepDecision(keep=bool(keep))]
        if keep:
            cmds += self._to_card()
        else:
            self.step = DANCER_READY
        return cmds

    def skip_dancer(self) -> List[api.Command]:
        """Go on to the card without a kept dancer step: the card then says her size is not measured."""
        if self.step not in (DANCER_READY, DANCER_ENDED):
            return []
        return self._to_card()

    def _to_card(self) -> List[api.Command]:
        self.step = CARD
        self.card_requested = True
        self.card_rows = []
        self.saved = False
        return [api.CheckReadiness()]

    # 4 · the card
    def save_setup(self) -> List[api.Command]:
        if self.step != CARD:
            return []
        self.step = CLOSED
        return [api.SaveConfig()]

    def back(self) -> List[api.Command]:
        """One step back, from a screen that is not running anything."""
        if self.step in (WALL_READY, WALL_ENDED, WALL_REPORT):
            self.step = FRAME
        elif self.step in (DANCER_READY, DANCER_ENDED):
            self.step = WALL_REPORT if self.scene_summary is not None else WALL_READY
        elif self.step == CARD:
            self.card_requested = False
            self.step = DANCER_READY
        return []

    def on_dancer_card(self, line: str, details: str = "", check: str = "") -> bool:
        if self.step not in (DANCER_RUNNING, DANCER_ENDED):
            return False
        self.dancer_line, self.dancer_details, self.dancer_check = line, details, check
        self.step = DANCER_CARD
        return True

    def on_readiness(self, rows: List[Dict[str, Any]]) -> bool:
        """The readiness rows the card asked for: the worst four, worst first."""
        if self.step != CARD or not self.card_requested:
            return False
        ranked = sorted(rows, key=lambda r: _CARD_ORDER.get(str(r.get("status", "")), 2))
        self.card_rows = ranked[:CARD_LINES]
        self.card_requested = False
        return True

    @property
    def card_colour(self) -> str:
        """green · orange · red, from the worst row on the card (« not checked » is orange, never green)."""
        worst = min((_CARD_ORDER.get(str(r.get("status", "")), 2) for r in self.card_rows), default=None)
        if worst is None:
            return ""
        return {0: "red", 1: "orange", 2: "orange"}.get(worst, "green")

    # ------------------------------------------------------------------
    # Operator actions (renderer buttons) → commands to submit
    # ------------------------------------------------------------------
    def start_scene(self) -> List[api.Command]:
        if self.step not in (INTRO, SCENE_ENDED):
            return []
        self.step = SCENE_RUNNING
        self.progress_text = None
        return [api.StartCalibration()]

    def cancel_scene_run(self) -> List[api.Command]:
        if self.step != SCENE_RUNNING:
            return []
        self.step = INTRO
        return [api.StartCalibration()]          # toggle-cancel

    def continue_to_dancers(self) -> List[api.Command]:
        if self.step != SCENE_REPORT:
            return []
        self.step = DANCERS_READY
        return []

    def start_dancers(self) -> List[api.Command]:
        if self.step not in (DANCERS_READY, DANCERS_ENDED):
            return []
        self.step = DANCERS_RUNNING
        self.progress_text = None
        return [api.StartDancersRun()]

    def cancel_dancers_run(self) -> List[api.Command]:
        if self.step != DANCERS_RUNNING:
            return []
        self.step = DANCERS_READY
        return [api.StartDancersRun()]           # toggle-cancel

    def add_another_run(self) -> List[api.Command]:
        """Pool is accumulative across runs — loop back for another costume /
        position / recording."""
        if self.step != POOL_REVIEW:
            return []
        self.step = DANCERS_READY
        return []

    def apply_pool(self, selected_paths: List[str]) -> List[api.Command]:
        if self.step != POOL_REVIEW:
            return []
        # Stay on POOL_REVIEW until the applied report card arrives — a
        # rejected proposal (toast) leaves the operator exactly where they
        # can change the selection.
        self.apply_requested = True
        return [api.ApplyCalib2(list(selected_paths))]

    def skip_apply(self) -> List[api.Command]:
        """Finish without applying the pool (Calib1 results stay applied)."""
        if self.step != POOL_REVIEW:
            return []
        self.applied_summary = None
        self.step = APPLIED
        return []

    def save_project(self) -> List[api.Command]:
        """'Save to project' = a normal timestamped save (ROADMAP bug #6)."""
        if self.step not in (SCENE_REPORT, APPLIED):
            return []
        self.step = CLOSED
        return [api.SaveConfig()]

    def keep_session(self) -> List[api.Command]:
        if self.step not in (SCENE_REPORT, APPLIED):
            return []
        self.step = CLOSED
        return []

    # ------------------------------------------------------------------
    # Seam-event intake (adapter routes; bool = consumed)
    # ------------------------------------------------------------------
    def on_progress(self, text: Optional[str]) -> None:
        if not self.active:
            return
        self.progress_text = text
        if text is None:
            # Run ended: success events follow within the same drain (before
            # the next render); otherwise the *_ENDED retry UI shows.
            if self.step == SCENE_RUNNING:
                self.step = SCENE_ENDED
            elif self.step == DANCERS_RUNNING:
                self.step = DANCERS_ENDED
            elif self.step == WALL_RUNNING:
                self.step = WALL_ENDED
            elif self.step == DANCER_RUNNING:
                self.step = DANCER_ENDED

    def on_report_card(self, summary: str) -> bool:
        if self.step in (SCENE_RUNNING, SCENE_ENDED):
            self.scene_summary = summary
            self.step = SCENE_REPORT
            self.saved = False
            return True
        if self.step in (WALL_RUNNING, WALL_ENDED):
            self.scene_summary = summary
            self.step = WALL_REPORT
            self.saved = False
            return True
        if self.step == POOL_REVIEW and self.apply_requested:
            self.apply_requested = False
            self.applied_summary = summary
            self.step = APPLIED
            self.saved = False
            return True
        return False

    def on_project_saved(self) -> bool:
        """#t-080: the project was saved (a Calibrate's own save, an autosave, Ctrl+S) while a report shows: it
        says so, and offers no « Save » or « Keep session only » any more.  True when the step shows it."""
        if self.step in (SCENE_REPORT, APPLIED, WALL_REPORT, CARD) and not self.saved:
            self.saved = True
            return True
        return False

    def on_pool_changed(self, rows: List[Dict[str, Any]], proposal: str) -> bool:
        if self.step in (DANCERS_RUNNING, DANCERS_ENDED):
            self.pool_rows = list(rows)
            self.pool_proposal = proposal
            self.step = POOL_REVIEW
            return True
        if self.step == POOL_REVIEW:
            # e.g. a re-aggregate while reviewing — refresh in place.
            self.pool_rows = list(rows)
            self.pool_proposal = proposal
            return True
        return False

    # ------------------------------------------------------------------
    # Renderer helpers
    # ------------------------------------------------------------------
    def default_selection(self) -> List[str]:
        """Pre-check non-stale runs (stale = framing changed since the run)."""
        return [r["path"] for r in self.pool_rows if not r.get("stale", False)]
