"""ROI rectangle editor + exclusion-mask paint editor peeled from WallDanceApp.

DECOMPOSITION_PLAN §5 Phase 2 (6). Method bodies moved verbatim from
app.py; ``self.<app attribute>`` references renamed to constructor-injected
dependencies. This module lives in ``ui/`` and may import dearpygui — it
owns the mouse/drag/paint interaction state and the preview-compose
drawing. The runtime-side ROI facts (source size, effective rect) live in
``runtime/roi_state.py`` (``self.state`` here) so headless code never
imports this module.

``gui`` is a provider callable (the GUI does not exist yet at
construction); each method resolves it locally, mirroring the original
``self.gui`` guards.
"""
from __future__ import annotations

from typing import Callable, Optional

import cv2
import dearpygui.dearpygui as dpg
import numpy as np

from core.visualization import scaled_roi_rect
from runtime.roi_state import MasksOnWall, RoiState


class RoiMaskEditor:
    """Owns ROI drag editing, mask cell painting and their preview overlays."""

    def __init__(
        self,
        state: RoiState,
        settings,
        processor,
        gui: Callable[[], object],
        request_reprocess: Callable[[], None],
        on_edit: Optional[Callable[[], None]] = None,
        profiles: Optional[Callable[[], tuple]] = None,
    ) -> None:
        self.state = state
        self.settings = settings
        self.processor = processor
        self.gui = gui
        self.request_reprocess = request_reprocess
        # #t-080: told when a mouse edit ends (a ROI drag, a mask paint): the autosave's « a setting changed »
        self.on_edit = on_edit
        # #t-093: an operator's change of the zone leaves the masked squares where they are on the wall
        self.masks = MasksOnWall(state, settings, processor, profiles)

        # ROI state (stored in full-frame source coordinates)
        self.roi_edit_mode = False
        self._roi_drag_active = False
        self._roi_drag_mode: Optional[str] = None
        self._roi_drag_origin: Optional[tuple] = None
        self._roi_drag_start_rect: Optional[tuple] = None
        self._roi_mouse_was_down = False

        # Exclusion-mask manual editor (ROADMAP §4.2 Phase 2 ④)
        self.mask_edit_mode = False
        self._mask_paint_active = False
        self._mask_paint_value: Optional[bool] = None
        self._mask_painted_cells: set = set()
        self._mask_mouse_was_down = False

    # ------------------------------------------------------------------
    # ROI rect + imgsz advice
    # ------------------------------------------------------------------
    def _sync_roi_ui(self):
        gui = self.gui()
        if not gui:
            return
        gui.sync_checkbox("roi_enable", self.settings.roi_enabled)
        gui.update_roi_rect_text(
            self.settings.roi_x,
            self.settings.roi_y,
            self.settings.roi_w,
            self.settings.roi_h,
            edit_mode=self.roi_edit_mode,
        )

    def _set_roi_rect(
        self,
        x: int,
        y: int,
        w: int,
        h: int,
        *,
        frame_w: Optional[int] = None,
        frame_h: Optional[int] = None,
        sync_ui: bool = True,
        request_reprocess: bool = True,
        drawn: bool = True,
    ):
        """Set the live ROI for frames of ``frame_w`` x ``frame_h``.  ``drawn`` (an operator edit, a
        config load, a remote set) also makes it the operator's ROI that a save persists; the
        frame-size clamp passes False so a foreign-size frame never overwrites it."""
        if frame_w is None or frame_h is None:
            frame_w, frame_h = self.state.source_size
        x, y, w, h = self.state.normalize_rect(x, y, w, h, frame_w, frame_h)
        self.settings.roi_x = x
        self.settings.roi_y = y
        self.settings.roi_w = w
        self.settings.roi_h = h
        self.state.source_size = (frame_w, frame_h)
        if drawn:
            self.state.set_drawn(x, y, w, h, frame_w, frame_h)
        if sync_ui:
            self._sync_roi_ui()
        if request_reprocess:
            self.request_reprocess()

    def _clamp_roi_to_source(self, frame_w: int, frame_h: int, *, sync_ui: bool = True):
        """Frames of a new size (camera crop change, a take of another crop played back): the
        live ROI becomes the operator's drawn ROI fitted to them -- exactly as drawn when the
        size is its own, clamped otherwise -- without touching the drawn ROI."""
        x, y, w, h = self.state.rect_for_frame(frame_w, frame_h)
        self._set_roi_rect(
            x, y, w, h,
            frame_w=frame_w,
            frame_h=frame_h,
            sync_ui=sync_ui,
            request_reprocess=False,
            drawn=False,
        )

    # ------------------------------------------------------------------
    # Preview-space mouse mapping
    # ------------------------------------------------------------------
    def _get_preview_item_rect(self) -> Optional[tuple]:
        if not dpg.does_item_exist("video_image"):
            return None
        try:
            state = dpg.get_item_state("video_image")
        except Exception:
            state = None

        rect_min = None
        rect_size = None
        if isinstance(state, dict):
            rect_min = state.get("rect_min")
            rect_size = state.get("rect_size")

        if rect_min is None or rect_size is None:
            try:
                rect_min = dpg.get_item_rect_min("video_image")
                rect_size = dpg.get_item_rect_size("video_image")
            except Exception:
                return None

        if len(rect_min) < 2 or len(rect_size) < 2:
            return None

        img_x, img_y = int(rect_min[0]), int(rect_min[1])
        img_w, img_h = int(rect_size[0]), int(rect_size[1])
        if img_w <= 0 or img_h <= 0:
            return None
        return img_x, img_y, img_w, img_h

    def _get_preview_mouse_point(self) -> Optional[tuple]:
        if not self.gui():
            return None
        rect = self._get_preview_item_rect()
        if rect is None:
            return None
        img_x, img_y, img_w, img_h = rect
        try:
            mouse_x, mouse_y = dpg.get_mouse_pos(local=False)
        except TypeError:
            mouse_x, mouse_y = dpg.get_mouse_pos()
        if mouse_x < img_x or mouse_y < img_y or mouse_x >= img_x + img_w or mouse_y >= img_y + img_h:
            return None
        frame_w, frame_h = self.state.source_size
        frame_x = int((mouse_x - img_x) * frame_w / img_w)
        frame_y = int((mouse_y - img_y) * frame_h / img_h)
        frame_x = max(0, min(frame_w - 1, frame_x))
        frame_y = max(0, min(frame_h - 1, frame_y))
        return frame_x, frame_y, frame_w, frame_h

    # ------------------------------------------------------------------
    # ROI drag interaction
    # ------------------------------------------------------------------
    def _classify_roi_drag_mode(self, frame_x: int, frame_y: int, frame_w: int, frame_h: int) -> str:
        roi_x, roi_y, roi_w, roi_h = self.state.effective_roi(frame_w, frame_h)
        roi_x2 = roi_x + roi_w
        roi_y2 = roi_y + roi_h
        # Generous grab band so a click *just outside* an edge still resizes it
        # (the operator's "I clicked slightly outside while resizing" case).
        edge_margin = max(12, int(min(frame_w, frame_h) * 0.025))

        near_left = abs(frame_x - roi_x) <= edge_margin
        near_right = abs(frame_x - roi_x2) <= edge_margin
        near_top = abs(frame_y - roi_y) <= edge_margin
        near_bottom = abs(frame_y - roi_y2) <= edge_margin
        inside = roi_x <= frame_x <= roi_x2 and roi_y <= frame_y <= roi_y2
        # Edge resize triggers when within the edge's perpendicular span (± the
        # grab band), so the click does NOT have to be strictly inside the rect.
        within_x = (roi_x - edge_margin) <= frame_x <= (roi_x2 + edge_margin)
        within_y = (roi_y - edge_margin) <= frame_y <= (roi_y2 + edge_margin)

        if near_left and near_top:
            return "resize_tl"
        if near_right and near_top:
            return "resize_tr"
        if near_left and near_bottom:
            return "resize_bl"
        if near_right and near_bottom:
            return "resize_br"
        if near_left and within_y:
            return "resize_l"
        if near_right and within_y:
            return "resize_r"
        if near_top and within_x:
            return "resize_t"
        if near_bottom and within_x:
            return "resize_b"
        if inside:
            return "move"
        return "new"

    def _apply_roi_drag(self, frame_x: int, frame_y: int, frame_w: int, frame_h: int):
        if self._roi_drag_origin is None or self._roi_drag_start_rect is None or self._roi_drag_mode is None:
            return

        start_x, start_y = self._roi_drag_origin
        roi_x, roi_y, roi_w, roi_h = self._roi_drag_start_rect
        roi_x2 = roi_x + roi_w
        roi_y2 = roi_y + roi_h
        dx = frame_x - start_x
        dy = frame_y - start_y
        min_size = 8

        if self._roi_drag_mode == "new":
            left = min(start_x, frame_x)
            top = min(start_y, frame_y)
            right = max(start_x, frame_x)
            bottom = max(start_y, frame_y)
            # Don't nuke the existing ROI on a stray click / tiny drag outside it:
            # only commit a brand-new box once it's a deliberate, sizeable drag.
            min_new = max(min_size, int(min(frame_w, frame_h) * 0.05))
            if (right - left) < min_new or (bottom - top) < min_new:
                return
        elif self._roi_drag_mode == "move":
            left = roi_x + dx
            top = roi_y + dy
            left = max(0, min(left, frame_w - roi_w))
            top = max(0, min(top, frame_h - roi_h))
            right = left + roi_w
            bottom = top + roi_h
        else:
            left = roi_x
            top = roi_y
            right = roi_x2
            bottom = roi_y2
            resize_mode = self._roi_drag_mode.replace("resize_", "")
            if "l" in resize_mode:
                left = min(frame_x, right - min_size)
            if "r" in resize_mode:
                right = max(frame_x, left + min_size)
            if "t" in resize_mode:
                top = min(frame_y, bottom - min_size)
            if "b" in resize_mode:
                bottom = max(frame_y, top + min_size)

        left = max(0, min(left, frame_w - 1))
        top = max(0, min(top, frame_h - 1))
        right = max(left + 1, min(right, frame_w))
        bottom = max(top + 1, min(bottom, frame_h))

        with self.masks.edit():
            self._set_roi_rect(
                left,
                top,
                right - left,
                bottom - top,
                frame_w=frame_w,
                frame_h=frame_h,
                sync_ui=True,
                request_reprocess=False,
            )
        self._sync_mask_ui()

    def _update_roi_drag_from_mouse(self):
        if not self._roi_drag_active:
            return
        point = self._get_preview_mouse_point()
        if point is None:
            return
        frame_x, frame_y, frame_w, frame_h = point
        self._apply_roi_drag(frame_x, frame_y, frame_w, frame_h)

    def _poll_roi_mouse_interaction(self):
        if not self.roi_edit_mode or not self.settings.roi_enabled:
            self._roi_mouse_was_down = False
            return

        try:
            is_down = dpg.is_mouse_button_down(dpg.mvMouseButton_Left)
        except Exception:
            return

        if is_down and not self._roi_mouse_was_down:
            self._handle_roi_mouse_down(app_data=dpg.mvMouseButton_Left)
        elif is_down and self._roi_mouse_was_down:
            self._update_roi_drag_from_mouse()
        elif (not is_down) and self._roi_mouse_was_down:
            self._handle_roi_mouse_up(app_data=dpg.mvMouseButton_Left)

        self._roi_mouse_was_down = is_down

    # ------------------------------------------------------------------
    # Preview compose / overlays
    # ------------------------------------------------------------------
    def _draw_roi_mask(self, frame: np.ndarray, source_w: int, source_h: int):
        if not self.settings.roi_enabled:
            return
        frame_h, frame_w = frame.shape[:2]
        x, y, w, h = self.state.effective_roi(source_w, source_h)
        x = int(round(x * frame_w / max(source_w, 1)))
        y = int(round(y * frame_h / max(source_h, 1)))
        w = max(1, int(round(w * frame_w / max(source_w, 1))))
        h = max(1, int(round(h * frame_h / max(source_h, 1))))
        border_color = (80, 220, 120) if self.roi_edit_mode else (100, 180, 240)
        cv2.rectangle(frame, (x, y), (x + w, y + h), border_color, 2)
        if self.roi_edit_mode:
            handle = max(4, min(10, int(min(frame_w, frame_h) * 0.01)))
            for hx, hy in ((x, y), (x + w, y), (x, y + h), (x + w, y + h)):
                cv2.rectangle(frame, (hx - handle, hy - handle), (hx + handle, hy + handle), border_color, -1)

    def _compose_roi_preview(self, preview_frame: Optional[np.ndarray], source_w: int,
                             source_h: int, out_w: Optional[int] = None,
                             out_h: Optional[int] = None) -> Optional[np.ndarray]:
        """Black canvas with the ROI image pasted where the ROI sits.

        ``out_w`` x ``out_h`` is the canvas size (the preview texture); the GPU
        pipeline already downloads the ROI at that scale (``scaled_roi_rect``),
        so no full-resolution canvas / resize is needed.  Without it the canvas
        is source-sized (the old behaviour)."""
        if preview_frame is None or source_w <= 0 or source_h <= 0:
            return None

        x, y, w, h = self.state.effective_roi(source_w, source_h)
        roi_frame = preview_frame
        if preview_frame.shape[1] == source_w and preview_frame.shape[0] == source_h:
            roi_frame = preview_frame[y:y + h, x:x + w]

        if roi_frame.size == 0:
            return None

        if not out_w or not out_h:
            out_w, out_h = source_w, source_h
        x0, y0, x1, y1 = scaled_roi_rect(x, y, w, h, source_w, source_h, out_w, out_h)
        if x1 <= x0 or y1 <= y0:
            return None
        if roi_frame.shape[1] != x1 - x0 or roi_frame.shape[0] != y1 - y0:
            roi_frame = cv2.resize(roi_frame, (x1 - x0, y1 - y0))

        canvas = np.zeros((out_h, out_w, 3), dtype=roi_frame.dtype)
        canvas[y0:y1, x0:x1] = roi_frame
        return canvas

    def _draw_roi_note(self, frame: np.ndarray, source_w: int, source_h: int):
        if not self.settings.roi_enabled:
            return

        # No imgsz suggestion here: the ROI-ratio rule (1.5-2x long edge) was
        # measured wrong by the Phase 2b benchmark (oversizing worsens quality;
        # the dancer-height target in calib2.select_imgsz owns the pick).
        _, _, roi_w_src, roi_h_src = self.state.effective_roi(source_w, source_h)
        note_lines = [f"ROI {roi_w_src}x{roi_h_src} | imgsz {self.settings.imgsz}"]

        frame_h, frame_w = frame.shape[:2]
        font = cv2.FONT_HERSHEY_SIMPLEX
        font_scale = max(0.45, min(frame_w, frame_h) / 1400.0)
        thickness = 1
        line_height = max(18, int(24 * font_scale))
        box_width = 0
        for line in note_lines:
            (text_width, _), _ = cv2.getTextSize(line, font, font_scale, thickness)
            box_width = max(box_width, text_width)
        box_height = 12 + line_height * len(note_lines)
        cv2.rectangle(frame, (8, 8), (20 + box_width, 8 + box_height), (0, 0, 0), -1)
        text_y = 8 + line_height
        for idx, line in enumerate(note_lines):
            color = (0, 140, 255) if idx > 0 else (220, 220, 220)
            cv2.putText(frame, line, (12, text_y), font, font_scale, color, thickness, cv2.LINE_AA)
            text_y += line_height

    # ------------------------------------------------------------------
    # ROI mouse handlers (dpg handler_registry callbacks)
    # ------------------------------------------------------------------
    def _handle_roi_mouse_down(self, sender=None, app_data=None):
        if not self.roi_edit_mode or not self.settings.roi_enabled:
            return
        if app_data != dpg.mvMouseButton_Left:
            return
        point = self._get_preview_mouse_point()
        if point is None:
            return
        frame_x, frame_y, frame_w, frame_h = point
        self._roi_drag_active = True
        self._roi_drag_origin = (frame_x, frame_y)
        self._roi_drag_start_rect = self.state.effective_roi(frame_w, frame_h)
        self._roi_drag_mode = self._classify_roi_drag_mode(frame_x, frame_y, frame_w, frame_h)
        self._clamp_roi_to_source(frame_w, frame_h, sync_ui=False)

    def _handle_roi_mouse_move(self, sender=None, app_data=None):
        if not self._roi_drag_active:
            return
        point = self._get_preview_mouse_point()
        if point is None:
            return
        frame_x, frame_y, frame_w, frame_h = point
        self._apply_roi_drag(frame_x, frame_y, frame_w, frame_h)

    def _handle_roi_mouse_up(self, sender=None, app_data=None):
        if app_data != dpg.mvMouseButton_Left:
            return
        if self._roi_drag_active:
            self._roi_drag_active = False
            self._roi_drag_mode = None
            self._roi_drag_origin = None
            self._roi_drag_start_rect = None
            self.request_reprocess()
            self._edited()

    # ------------------------------------------------------------------
    # Exclusion-mask manual editor (ROADMAP §4.2 Phase 2 ④)
    # ------------------------------------------------------------------
    def _mask_space_rect(self, frame_w: int, frame_h: int) -> tuple:
        """The source-frame rect the exclusion grid is normalized over.

        The mask lives in the motion model's input space: the ROI crop when
        ROI is enabled, else the full frame (``MasksOnWall.rect``).
        """
        return self.masks.rect(frame_w, frame_h)

    def _mask_norm_point(self, frame_x: int, frame_y: int,
                         frame_w: int, frame_h: int) -> Optional[tuple]:
        """Map a source-frame point into the mask's normalized [0,1) space."""
        rx, ry, rw, rh = self._mask_space_rect(frame_w, frame_h)
        if rw <= 0 or rh <= 0:
            return None
        nx = (frame_x - rx) / rw
        ny = (frame_y - ry) / rh
        if not (0.0 <= nx < 1.0 and 0.0 <= ny < 1.0):
            return None
        return nx, ny

    def _handle_mask_mouse_down(self, sender=None, app_data=None):
        if not self.mask_edit_mode or self._mask_paint_active:
            return
        if app_data != dpg.mvMouseButton_Left:
            return
        point = self._get_preview_mouse_point()
        if point is None:
            return
        nxy = self._mask_norm_point(*point)
        if nxy is None:
            return
        # The pressed cell's flip decides the paint value for the whole drag
        # (classic paint semantics: press on a clear cell → masking drag).
        result = self.processor.toggle_exclusion_cell(*nxy)
        if result is None:
            return
        col, row, state = result
        self._mask_paint_active = True
        self._mask_paint_value = state
        self._mask_painted_cells = {(col, row)}
        self._sync_mask_ui()

    def _handle_mask_mouse_move(self, sender=None, app_data=None):
        if not self._mask_paint_active:
            return
        point = self._get_preview_mouse_point()
        if point is None:
            return
        nxy = self._mask_norm_point(*point)
        if nxy is None:
            return
        cell = self.processor.paint_exclusion_cell(*nxy, self._mask_paint_value)
        if cell is not None and cell not in self._mask_painted_cells:
            self._mask_painted_cells.add(cell)
            self._sync_mask_ui()

    def _handle_mask_mouse_up(self, sender=None, app_data=None):
        if app_data != dpg.mvMouseButton_Left:
            return
        if self._mask_paint_active:
            self._mask_paint_active = False
            verb = "masked" if self._mask_paint_value else "unmasked"
            print(f"[Mask] {verb} {len(self._mask_painted_cells)} cell(s) "
                  f"manually")
            self._mask_paint_value = None
            self._mask_painted_cells = set()
            self.request_reprocess()
            self._edited()

    def _edited(self) -> None:
        """#t-080: a mouse edit ended -- the autosave saves it a few seconds later."""
        if self.on_edit is not None:
            try:
                self.on_edit()
            except Exception as exc:  # noqa: BLE001 - the edit stands
                print(f"[ROI] autosave not told: {type(exc).__name__}: {exc}")

    def _poll_mask_mouse_interaction(self):
        """Mirror of _poll_roi_mouse_interaction for the mask editor."""
        if not self.mask_edit_mode:
            self._mask_mouse_was_down = False
            return
        try:
            is_down = dpg.is_mouse_button_down(dpg.mvMouseButton_Left)
        except Exception:
            return
        if is_down and not self._mask_mouse_was_down:
            self._handle_mask_mouse_down(app_data=dpg.mvMouseButton_Left)
        elif is_down and self._mask_mouse_was_down:
            self._handle_mask_mouse_move(app_data=dpg.mvMouseButton_Left)
        elif (not is_down) and self._mask_mouse_was_down:
            self._handle_mask_mouse_up(app_data=dpg.mvMouseButton_Left)
        self._mask_mouse_was_down = is_down

    def _draw_exclusion_overlay(self, frame: np.ndarray, source_w: int, source_h: int):
        """Draw the exclusion mask on the preview.

        Masked cells stay visible **at all times** (dimmed), so the operator
        always knows what's blinded (OPERATOR_V2 decision 5 / §2.5). The grid,
        veto outlines and status note are editing aids, shown only while the
        mask editor is active. Preview-cosmetic only — reads get_exclusion_state
        and paints pixels; never mutates the mask data or the detection path.
        """
        grid, auto, manual_add, manual_remove = self.processor.get_exclusion_state()
        gx, gy = grid
        if gx <= 0 or gy <= 0:
            return
        effective = (set(map(tuple, auto)) | set(map(tuple, manual_add))) \
            - set(map(tuple, manual_remove))
        # Outside edit mode only the masked cells are worth drawing; if nothing
        # is masked there is nothing to show.
        if not self.mask_edit_mode and not effective:
            return
        frame_h, frame_w = frame.shape[:2]
        rx, ry, rw, rh = self._mask_space_rect(source_w, source_h)
        # Scale the mask-space rect into preview-frame coordinates.
        sx = frame_w / max(source_w, 1)
        sy = frame_h / max(source_h, 1)
        rx, ry = rx * sx, ry * sy
        rw, rh = rw * sx, rh * sy

        def cell_rect(col: int, row: int) -> tuple:
            x0 = int(round(rx + col / gx * rw))
            y0 = int(round(ry + row / gy * rh))
            x1 = int(round(rx + (col + 1) / gx * rw))
            y1 = int(round(ry + (row + 1) / gy * rh))
            return x0, y0, x1, y1

        manual_add_set = set(map(tuple, manual_add))
        overlay = frame.copy()
        for col, row in effective:
            x0, y0, x1, y1 = cell_rect(col, row)
            color = (60, 60, 230) if (col, row) in manual_add_set \
                else (40, 40, 180)
            cv2.rectangle(overlay, (x0, y0), (x1, y1), color, -1)
        # Bright while editing (interactive); dimmed always-on when monitoring.
        alpha = 0.4 if self.mask_edit_mode else 0.18
        cv2.addWeighted(overlay, alpha, frame, 1.0 - alpha, 0, dst=frame)

        if not self.mask_edit_mode:
            return  # editing aids (veto outlines / grid / status) are edit-only

        # Manually unmasked auto cells: outline only (auto wanted them, the
        # operator vetoed) so the veto stays visible and re-clickable.
        for col, row in set(map(tuple, manual_remove)) & set(map(tuple, auto)):
            x0, y0, x1, y1 = cell_rect(col, row)
            cv2.rectangle(frame, (x0, y0), (x1, y1), (140, 140, 140), 1)
        # Grid lines (thin) + status note.
        grid_color = (90, 90, 90)
        for col in range(gx + 1):
            x = int(round(rx + col / gx * rw))
            cv2.line(frame, (x, int(ry)), (x, int(ry + rh)), grid_color, 1)
        for row in range(gy + 1):
            y = int(round(ry + row / gy * rh))
            cv2.line(frame, (int(rx), y), (int(rx + rw), y), grid_color, 1)
        cv2.putText(frame, "MASK EDIT: click/drag cells to mask (red) / unmask",
                    (int(rx) + 8, int(ry) + 22), cv2.FONT_HERSHEY_SIMPLEX,
                    max(0.45, min(frame_w, frame_h) / 1400.0),
                    (80, 220, 120), 1, cv2.LINE_AA)

    def _cb_mask_edit_toggle(self):
        """GUI button: toggle the exclusion-mask manual editor."""
        self.mask_edit_mode = not self.mask_edit_mode
        if self.mask_edit_mode and self.roi_edit_mode:
            self._cb_roi_edit_toggle(False)  # one paint mode at a time
        self._mask_paint_active = False
        self._mask_paint_value = None
        self._mask_painted_cells = set()
        gui = self.gui()
        if gui:
            gui.set_mask_edit_state(self.mask_edit_mode)
            message = ("Mask edit: click/drag preview cells"
                       if self.mask_edit_mode else "Mask edit: off")
            gui.show_toast(message, duration=2.5, color=(160, 200, 255))
        self._sync_mask_ui()

    def _cb_mask_clear(self):
        """GUI button: drop the whole mask (auto cells + manual overlays)."""
        self.processor.clear_exclusion()
        self._sync_mask_ui()
        self.request_reprocess()
        gui = self.gui()
        if gui:
            gui.show_toast("Exclusion mask cleared (auto + manual)",
                           duration=2.5, color=(255, 180, 80))
        print("[Mask] cleared (auto + manual)")

    def set_roi_norm(self, x: float, y: float, w: float, h: float):
        """API: ROI rect from normalized source-frame coords; enables ROI."""
        fw, fh = self.state.source_size
        with self.masks.edit():
            self.settings.roi_enabled = True
            self._set_roi_rect(int(round(x * fw)), int(round(y * fh)),
                               int(round(w * fw)), int(round(h * fh)),
                               frame_w=fw, frame_h=fh)
        self._sync_mask_ui()
        print(f"[ROI] set remotely to x={x:.3f} y={y:.3f} w={w:.3f} h={h:.3f} (normalized)")

    def exclude_at(self, x: float, y: float, radius: int = 0, include: bool = False):
        """API: (un)mask the exclusion cell under a normalized source-frame
        point (OSC centroid space) and ``radius`` cells around it."""
        fw, fh = self.state.source_size
        center = self._mask_norm_point(x * fw, y * fh, fw, fh)
        if center is None:
            print(f"[Mask] remote point ({x:.3f}, {y:.3f}) is outside the mask area (ROI)")
            return
        grid = self.processor.get_exclusion_state()[0]
        cols, rows = (int(grid[0]), int(grid[1])) if grid else (16, 10)
        value = not include
        cells = set()
        for dc in range(-radius, radius + 1):
            for dr in range(-radius, radius + 1):
                nx = center[0] + dc / cols
                ny = center[1] + dr / rows
                if 0.0 <= nx < 1.0 and 0.0 <= ny < 1.0:
                    cell = self.processor.paint_exclusion_cell(nx, ny, value)
                    if cell is not None:
                        cells.add(tuple(cell))
        self._sync_mask_ui()
        self.request_reprocess()
        print(f"[Mask] {'unmasked' if include else 'masked'} {len(cells)} cell(s) remotely "
              f"at ({x:.3f}, {y:.3f}) r={radius}: {sorted(cells)}")

    def _sync_mask_ui(self):
        """Push the current mask cell counts to the GUI label."""
        gui = self.gui()
        if not gui:
            return
        _grid, auto, manual_add, manual_remove = self.processor.get_exclusion_state()
        effective = (set(map(tuple, auto)) | set(map(tuple, manual_add))) \
            - set(map(tuple, manual_remove))
        gui.update_exclusion_mask_text(
            len(effective), len(auto), len(manual_add), len(manual_remove))

    # ------------------------------------------------------------------
    # ROI GUI callbacks
    # ------------------------------------------------------------------
    def _cb_roi_toggle(self, enabled: bool):
        with self.masks.edit():
            self.settings.roi_enabled = bool(enabled)
            if self.settings.roi_enabled and (self.settings.roi_w <= 0 or self.settings.roi_h <= 0):
                frame_w, frame_h = self.state.source_size
                self._set_roi_rect(0, 0, frame_w, frame_h, sync_ui=False, request_reprocess=False)
        self._sync_mask_ui()
        if not self.settings.roi_enabled:
            self.roi_edit_mode = False
        self._sync_roi_ui()
        print(f"ROI: {'ON' if self.settings.roi_enabled else 'OFF'}")
        self.request_reprocess()

    def _cb_roi_edit_toggle(self, enabled: bool):
        if enabled and not self.settings.roi_enabled:
            with self.masks.edit():
                self.settings.roi_enabled = True
            self._sync_mask_ui()
        if enabled and self.mask_edit_mode:
            self._cb_mask_edit_toggle()  # one paint mode at a time
        self.roi_edit_mode = bool(enabled) and self.settings.roi_enabled
        if not self.roi_edit_mode:
            self._roi_drag_active = False
            self._roi_drag_mode = None
            self._roi_drag_origin = None
            self._roi_drag_start_rect = None
        self._sync_roi_ui()
        gui = self.gui()
        if gui:
            message = "ROI edit mode: drag on preview" if self.roi_edit_mode else "ROI edit mode: off"
            gui.show_toast(message, duration=2.0, color=(120, 200, 255))

    def exit_edit_modes(self):
        """Leave both ROI-drag and mask-paint edit modes.

        Called when the operator navigates away from the Rig phase so a later
        stray preview click cannot mutate the ROI/mask from another phase.
        Idempotent — safe to call when neither mode is active.
        """
        if self.roi_edit_mode:
            self._cb_roi_edit_toggle(False)
        if self.mask_edit_mode:
            self._cb_mask_edit_toggle()

    def _handle_preview_double_click(self, sender=None, app_data=None):
        """Double-click on the preview toggles ROI edit mode."""
        if app_data != dpg.mvMouseButton_Left:
            return
        if self.mask_edit_mode:
            return  # mask editor owns preview clicks
        gui = self.gui()
        if gui and gui.project_picker_visible():
            return
        if self._get_preview_mouse_point() is None:
            return
        self._cb_roi_edit_toggle(not self.roi_edit_mode)

    def _cb_roi_reset(self):
        frame_w, frame_h = self.state.source_size
        with self.masks.edit():
            self._set_roi_rect(0, 0, frame_w, frame_h)
        self._sync_mask_ui()
        print("ROI reset to full frame")
