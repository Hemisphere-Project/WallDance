"""Calibrate All wizard — the DPG renderer over ui/wizard_state.py.

One modal window whose content swaps per wizard step. All runtime effects go
through ``submit`` (the RuntimeAPI queue) using the commands returned by the
state machine; all runtime feedback arrives as seam events routed here by the
adapter (``on_progress`` / ``on_report_card`` / ``on_pool_changed``). The
window itself is GUI-local state — opening it has no runtime effect, exactly
like the future tablet client opening its own wizard page.
"""
from __future__ import annotations

from typing import Callable, List, Optional

import dearpygui.dearpygui as dpg

from gui_builder import scaled
from gui_constants import BRIGHT_GREEN, TEXT_DIM, TEXT_MUTED, TEXT_NORMAL, WARN_ORANGE
from ui import wizard_state as ws
from ui.wizard_state import WizardState

TAG = "calibrate_all_modal"
_BODY = "calall_body"
_PROGRESS = "calall_progress"
_DANCERS_INPUT = "setup_dancers_input"     # H1 step 1
SETUP_LABEL = "Setup"
_STEP_NAMES = {1: "The frame", 2: "The empty wall", 3: "A dancer", 4: "The card"}
_ROW_COLOURS = {"fail": (255, 80, 80), "warn": WARN_ORANGE, "skip": WARN_ORANGE, "ok": BRIGHT_GREEN}
_ROW_WORDS = {"fail": "FAIL", "warn": "WARN", "skip": "NOT CHECKED", "ok": "OK"}


class CalibrateAllWizard:
    """Renders the wizard modal and bridges it to the command/event seam."""

    def __init__(self, gui, submit: Callable) -> None:
        self._gui = gui            # WallDanceGUI: _center_modal / recentering
        self._submit = submit
        self.state = WizardState()
        self._checkbox_tags: List[tuple] = []

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------
    @property
    def active(self) -> bool:
        return self.state.active

    def open(self) -> None:
        self._run(self.state.open)
        w, h = scaled(580), scaled(460)
        if dpg.does_item_exist(TAG):
            dpg.delete_item(TAG)
        with dpg.window(
            label="Calibrate All",
            modal=True,
            tag=TAG,
            width=w,
            height=h,
            pos=self._gui._center_modal(TAG, w, h),
            no_resize=True,
            no_move=True,
            no_close=True,
            no_collapse=True,
        ):
            dpg.add_group(tag=_BODY)
        self._render()

    def open_setup(self) -> None:
        """H1: the four setup steps. Not modal: step 1 draws the wall on the picture behind the window. It starts
        from what the project holds (its dancer count, a wall already drawn)."""
        cfg = getattr(self._gui, "config", None) or {}
        n = cfg.get("max_dancers")
        self._run(self.state.open_setup, int(n) if n else None, bool(cfg.get("roi_enabled")))
        w, h = scaled(580), scaled(460)
        if dpg.does_item_exist(TAG):
            dpg.delete_item(TAG)
        with dpg.window(
            label=SETUP_LABEL,
            modal=False,
            tag=TAG,
            width=w,
            height=h,
            pos=self._gui._center_modal(TAG, w, h),
            no_resize=True,
            no_close=True,
            no_collapse=True,
        ):
            dpg.add_group(tag=_BODY)
        self._render()

    def _close(self) -> None:
        self._run(self.state.close)
        if dpg.does_item_exist(TAG):
            dpg.delete_item(TAG)

    # ------------------------------------------------------------------
    # Seam-event intake (routed by the adapter; bool = consumed)
    # ------------------------------------------------------------------
    def on_progress(self, text: Optional[str]) -> None:
        before = self.state.step
        self.state.on_progress(text)
        if not self.state.active or not dpg.does_item_exist(TAG):
            return
        if self.state.step != before:
            self._render()
        elif text and dpg.does_item_exist(_PROGRESS):
            dpg.set_value(_PROGRESS, text)

    def on_report_card(self, summary: str) -> bool:
        consumed = self.state.on_report_card(summary)
        if consumed:
            self._render()
        return consumed

    def on_pool_changed(self, rows, proposal: str) -> bool:
        consumed = self.state.on_pool_changed(rows, proposal)
        if consumed:
            self._render()
        return consumed

    def on_project_saved(self) -> None:
        """#t-080: a project save while a report shows -- the report says it is saved."""
        if self.state.on_project_saved() and dpg.does_item_exist(TAG):
            self._render()

    def on_dancer_card(self, line: str, details: str = "", check: str = "") -> bool:
        """H1 step 3: the dancer step's card shows inside the setup window, not as its own dialog."""
        consumed = self.state.on_dancer_card(line, details, check)
        if consumed:
            self._render()
        return consumed

    def on_readiness(self, rows) -> bool:
        """H1 step 4: the readiness rows the card asked for."""
        consumed = self.state.on_readiness(list(rows or []))
        if consumed:
            self._render()
        return consumed

    # ------------------------------------------------------------------
    # Internals
    # ------------------------------------------------------------------
    def _run(self, action: Callable, *args) -> None:
        """Run a state action and submit whatever commands it returns."""
        for cmd in action(*args):
            self._submit(cmd)

    def _act(self, action: Callable, *args) -> None:
        self._run(action, *args)
        if self.state.active:
            self._render()
        elif dpg.does_item_exist(TAG):
            dpg.delete_item(TAG)

    def _render(self) -> None:
        if not dpg.does_item_exist(_BODY):
            return
        dpg.delete_item(_BODY, children_only=True)
        step = self.state.step
        build = {
            ws.INTRO: self._build_intro,
            ws.SCENE_RUNNING: self._build_scene_running,
            ws.SCENE_ENDED: self._build_scene_ended,
            ws.SCENE_REPORT: self._build_scene_report,
            ws.DANCERS_READY: self._build_dancers_ready,
            ws.DANCERS_RUNNING: self._build_dancers_running,
            ws.DANCERS_ENDED: self._build_dancers_ended,
            ws.POOL_REVIEW: self._build_pool_review,
            ws.APPLIED: self._build_applied,
            ws.FRAME: self._build_frame,
            ws.WALL_READY: self._build_wall_ready,
            ws.WALL_RUNNING: self._build_wall_running,
            ws.WALL_ENDED: self._build_wall_ended,
            ws.WALL_REPORT: self._build_wall_report,
            ws.DANCER_READY: self._build_dancer_ready,
            ws.DANCER_RUNNING: self._build_dancer_running,
            ws.DANCER_ENDED: self._build_dancer_ended,
            ws.DANCER_CARD: self._build_dancer_card,
            ws.CARD: self._build_card,
        }.get(step)
        if self.state.setup_step:
            n = self.state.setup_step
            self._text(f"Step {n} of {ws.SETUP_STEPS} · {_STEP_NAMES[n]}", TEXT_DIM)
            self._spacer(4)
        if build is not None:
            build()

    # --- step panels ----------------------------------------------------

    def _text(self, s: str, color=TEXT_NORMAL, wrap: int = 540):
        dpg.add_text(s, color=color, wrap=scaled(wrap), parent=_BODY)

    def _spacer(self, h: int = 8):
        dpg.add_spacer(height=scaled(h), parent=_BODY)

    def _buttons(self, *specs):
        with dpg.group(horizontal=True, parent=_BODY):
            first = True
            for label, cb, width in specs:
                if not first:
                    dpg.add_spacer(width=scaled(10))
                dpg.add_button(label=label, callback=cb, width=scaled(width))
                first = False

    def _build_intro(self) -> None:
        self._text("Guided calibration in two steps:")
        self._spacer(6)
        self._text("1.  SCENE & LIGHTING  -  clear the stage (rigging-time).\n"
                   "     Drives exposure/gain (IDS), seeds gamma/CLAHE, sweeps\n"
                   "     MOG2, captures the clean plate. (Exclusion masks are a\n"
                   "     manual paint step in phase ①.)", TEXT_MUTED)
        self._spacer(4)
        self._text("2.  DANCERS  -  1-4 dancers moving on stage (live or\n"
                   "     playback). Pools evidence runs: person height, image\n"
                   "     size, sensitivity seed.", TEXT_MUTED)
        self._spacer(10)
        self._text("Results apply to the session as you go; you choose what "
                   "to save at the end.", TEXT_DIM)
        self._spacer(12)
        self._buttons(("Start scene calibration",
                       lambda: self._act(self.state.start_scene), 190),
                      ("Close", self._close, 90))

    def _build_scene_running(self) -> None:
        self._text("Scene & lighting calibration running...")
        self._spacer(6)
        dpg.add_text(self.state.progress_text or "Starting...",
                     tag=_PROGRESS, color=(160, 200, 255), parent=_BODY)
        self._spacer(8)
        self._text("Keep the stage clear.", TEXT_MUTED)
        self._text("If nothing starts, check the message at the bottom "
                   "(model loaded? camera or playback running?).", TEXT_DIM)
        self._spacer(12)
        self._buttons(("Cancel run",
                       lambda: self._act(self.state.cancel_scene_run), 120),
                      ("Close", self._close, 90))

    def _build_scene_ended(self) -> None:
        self._text("The scene run ended without a result "
                   "(cancelled, or the source stalled).", WARN_ORANGE)
        self._spacer(12)
        self._buttons(("Start again",
                       lambda: self._act(self.state.start_scene), 130),
                      ("Close", self._close, 90))

    def _build_scene_report(self) -> None:
        self._text("Scene calibration - measured and applied to this session:")
        self._spacer(6)
        self._text(self.state.scene_summary or "", TEXT_MUTED)
        self._spacer(10)
        self._text("Next: dancer calibration. Get 1-4 dancers on stage "
                   "(or pick a recording with dancers).", TEXT_DIM)
        self._spacer(12)
        if self.state.saved:                       # #t-080: a Calibrate saves itself
            self._text("Saved to project.", BRIGHT_GREEN)
            self._spacer(6)
            self._buttons(("Continue: dancers",
                           lambda: self._act(self.state.continue_to_dancers), 160),
                          ("Finish", self._close, 90))
            return
        self._buttons(("Continue: dancers",
                       lambda: self._act(self.state.continue_to_dancers), 160),
                      ("Save & finish now",
                       lambda: self._act(self.state.save_project), 150),
                      ("Close",                    # #t-080: « Keep session only » is gone -- changes save
                       lambda: self._act(self.state.keep_session), 90))

    def _build_dancers_ready(self) -> None:
        self._text("Dancer calibration - evidence run")
        self._spacer(6)
        self._text("Have 1-4 dancers move around the stage; vary positions "
                   "and distance. Works live or during recording playback.",
                   TEXT_MUTED)
        self._spacer(12)
        self._buttons(("Start dancers run",
                       lambda: self._act(self.state.start_dancers), 160),
                      ("Close", self._close, 90))

    def _build_dancers_running(self) -> None:
        self._text("Dancer calibration running...")
        self._spacer(6)
        dpg.add_text(self.state.progress_text or "Starting...",
                     tag=_PROGRESS, color=(160, 200, 255), parent=_BODY)
        self._spacer(8)
        self._text("Keep the dancers moving.", TEXT_MUTED)
        self._spacer(12)
        self._buttons(("Cancel run",
                       lambda: self._act(self.state.cancel_dancers_run), 120),
                      ("Close", self._close, 90))

    def _build_dancers_ended(self) -> None:
        self._text("The dancers run ended without a result "
                   "(cancelled, or the source stalled).", WARN_ORANGE)
        self._spacer(12)
        self._buttons(("Start again",
                       lambda: self._act(self.state.start_dancers), 130),
                      ("Close", self._close, 90))

    def _build_pool_review(self) -> None:
        self._text("Runs in the pool (uncheck to exclude):")
        self._checkbox_tags = []
        defaults = set(self.state.default_selection())
        with dpg.child_window(height=scaled(130), border=True, parent=_BODY):
            for i, row in enumerate(self.state.pool_rows):
                tag = f"calall_run_chk_{i}"
                with dpg.group(horizontal=True):
                    dpg.add_checkbox(tag=tag,
                                     default_value=row["path"] in defaults)
                    if row.get("stale"):
                        dpg.add_text(row["label"] + "  [STALE - framing changed]",
                                     color=WARN_ORANGE)
                    else:
                        dpg.add_text(row["label"])
                self._checkbox_tags.append((tag, row["path"]))
            if not self.state.pool_rows:
                dpg.add_text("(empty - add a run)", color=TEXT_DIM)
        self._spacer(6)
        self._text("Pooled proposal (selected runs):")
        self._text(self.state.pool_proposal, TEXT_MUTED)
        self._spacer(6)
        self._text("Add more runs (other costumes / positions / recordings) "
                   "for a more robust pool, or apply now.", TEXT_DIM)
        self._spacer(10)
        self._buttons(("Apply selected", self._on_apply, 140),
                      ("Add another run",
                       lambda: self._act(self.state.add_another_run), 140),
                      ("Skip apply",
                       lambda: self._act(self.state.skip_apply), 110))

    def _on_apply(self) -> None:
        selected = [path for tag, path in self._checkbox_tags
                    if dpg.does_item_exist(tag) and dpg.get_value(tag)]
        self._act(self.state.apply_pool, selected)

    def _build_applied(self) -> None:
        self._text("Calibration complete.")
        self._spacer(6)
        if self.state.applied_summary:
            self._text(self.state.applied_summary, TEXT_MUTED)
        else:
            self._text("Pool not applied - the scene results remain applied "
                       "to this session.", TEXT_MUTED)
        self._spacer(10)
        if self.state.saved:                       # #t-080: the Apply saved itself a few seconds later
            self._text("Saved to project.", BRIGHT_GREEN)
            self._spacer(12)
            self._buttons(("Close", self._close, 90))
            return
        self._text("'Save to project' writes a normal timestamped project "
                   "save (what startup and the picker load).", TEXT_DIM)
        self._spacer(12)
        self._buttons(("Save to project",
                       lambda: self._act(self.state.save_project), 150),
                      ("Close",                    # #t-080: « Keep this session only » is gone
                       lambda: self._act(self.state.keep_session), 90))

    # --- H1 · the four setup steps ---------------------------------------

    def _on_dancers(self, _sender=None, value=None) -> None:
        self._run(self.state.set_dancers, value)

    def _on_wall_drawn(self) -> None:
        self.state.on_roi_drawn()
        self._render()

    def _on_frame_next(self) -> None:
        if dpg.does_item_exist(_DANCERS_INPUT):
            v = dpg.get_value(_DANCERS_INPUT)
            if self.state.dancers != v:
                self._run(self.state.set_dancers, v)
        self._act(self.state.frame_next)

    def _build_frame(self) -> None:
        self._text("Draw the wall on the picture: the zone the dancers work in. "
                   "The camera keeps that crop.", TEXT_MUTED)
        self._spacer(6)
        dpg.add_slider_int(tag=_DANCERS_INPUT, label="Dancers", parent=_BODY,
                           default_value=int(self.state.dancers or 1), min_value=1, max_value=8,
                           width=scaled(200), callback=self._on_dancers)
        self._spacer(6)
        if self.state.roi_set:
            self._text("The wall is drawn.", BRIGHT_GREEN)
            self._spacer(12)
            self._buttons(("Next: the empty wall", self._on_frame_next, 180),
                          ("Close", self._close, 90))
            return
        self._text("Not drawn yet: draw it on the picture, then press « The wall is drawn ».", WARN_ORANGE)
        self._spacer(12)
        self._buttons(("The wall is drawn", self._on_wall_drawn, 160),
                      ("Close", self._close, 90))

    def _build_wall_ready(self) -> None:
        self._text("Nobody on the wall, the lights as for the show. Then press « The wall is empty »: the app "
                   "checks it is empty, sets the exposure and takes the plate.", TEXT_MUTED)
        self._spacer(12)
        self._buttons(("The wall is empty", lambda: self._act(self.state.start_wall), 160),
                      ("Back", lambda: self._act(self.state.back), 80),
                      ("Close", self._close, 90))

    def _build_wall_running(self) -> None:
        self._text("Calibrating on the empty wall...")
        self._spacer(6)
        dpg.add_text(self.state.progress_text or "Starting...",
                     tag=_PROGRESS, color=(160, 200, 255), parent=_BODY)
        self._spacer(8)
        self._text("Keep the wall clear.", TEXT_MUTED)
        self._spacer(12)
        self._buttons(("Cancel run", lambda: self._act(self.state.cancel_wall_run), 120))

    def _build_wall_ended(self) -> None:
        self._text("The empty-wall run ended without a result (cancelled, refused, or the source stalled): "
                   "read the message at the bottom.", WARN_ORANGE)
        self._spacer(12)
        self._buttons(("Try again", lambda: self._act(self.state.start_wall), 110),
                      ("Back", lambda: self._act(self.state.back), 80),
                      ("Close", self._close, 90))

    def _build_wall_report(self) -> None:
        self._text("The empty wall - measured and applied:")
        self._spacer(6)
        self._text(self.state.scene_summary or "", TEXT_MUTED)
        if self.state.saved:
            self._spacer(6)
            self._text("Saved to project.", BRIGHT_GREEN)
        self._spacer(12)
        self._buttons(("Next: a dancer", lambda: self._act(self.state.wall_next), 150),
                      ("Again", lambda: self._act(self.state.start_wall), 90),
                      ("Close", self._close, 90))

    def _build_dancer_ready(self) -> None:
        self._text("One dancer on the wall, hanging for 10 s. Then press « A DANCER, 10 s »: the app measures "
                   "her size, chooses the enhancement on her and checks the belt glare.", TEXT_MUTED)
        if self.state.dancer_kept is False:
            self._spacer(6)
            self._text("Put back. Run it again, or go on without it.", WARN_ORANGE)
        self._spacer(12)
        self._buttons(("A DANCER, 10 s", lambda: self._act(self.state.start_dancer), 150),
                      ("Go on without", lambda: self._act(self.state.skip_dancer), 130),
                      ("Back", lambda: self._act(self.state.back), 80))

    def _build_dancer_running(self) -> None:
        self._text("The dancer step is running...")
        self._spacer(6)
        dpg.add_text(self.state.progress_text or "Starting...",
                     tag=_PROGRESS, color=(160, 200, 255), parent=_BODY)
        self._spacer(12)
        self._buttons(("Cancel run", lambda: self._act(self.state.cancel_dancer_run), 120))

    def _build_dancer_ended(self) -> None:
        self._text("The dancer step ended without a card (cancelled, refused, or the source stalled): "
                   "read the message at the bottom.", WARN_ORANGE)
        self._spacer(12)
        self._buttons(("Try again", lambda: self._act(self.state.start_dancer), 110),
                      ("Go on without", lambda: self._act(self.state.skip_dancer), 130),
                      ("Close", self._close, 90))

    def _build_dancer_card(self) -> None:
        self._text(self.state.dancer_line or "")
        if self.state.dancer_details:
            self._spacer(4)
            self._text(self.state.dancer_details, TEXT_MUTED)
        if self.state.dancer_check:
            self._spacer(4)
            self._text(self.state.dancer_check, WARN_ORANGE)
        self._spacer(12)
        self._buttons(("Keep and save", lambda: self._act(self.state.decide_dancer, True), 140),
                      ("Cancel - put back", lambda: self._act(self.state.decide_dancer, False), 160))

    def _build_card(self) -> None:
        if self.state.card_requested:
            self._text("Checking...", TEXT_MUTED)
        else:
            colour = self.state.card_colour
            self._text({"green": "Ready.", "orange": "Ready, with something to watch.",
                        "red": "Not ready: fix the red line first."}.get(colour, ""),
                       {"green": BRIGHT_GREEN, "orange": WARN_ORANGE, "red": (255, 80, 80)}.get(colour, TEXT_NORMAL))
            self._spacer(6)
            for r in self.state.card_rows:
                st = str(r.get("status", ""))
                detail = f" - {r['detail']}" if r.get("detail") else ""
                self._text(f"{_ROW_WORDS.get(st, st.upper())}  {r.get('name', '')}{detail}",
                           _ROW_COLOURS.get(st, TEXT_NORMAL))
        if self.state.saved:
            self._spacer(6)
            self._text("Saved to project.", BRIGHT_GREEN)
        self._spacer(12)
        self._buttons(("Save", lambda: self._act(self.state.save_setup), 100),
                      ("Back", lambda: self._act(self.state.back), 80),
                      ("Close", self._close, 90))
