"""#t-093: a redrawn zone leaves the masked squares where they are on the wall (Thomas 25/12).

The mask is a cell grid laid over the zone, so a zone dragged, set from the remote, reset or turned off used to slide
every square with it.  Locked here: the overlap rule, one rounding per edit however many mouse moves, the squares
left outside coming back, both lighting profiles, and what must NOT move a mask -- a project load, a picture of
another size.  All but the last test (the editor, DearPyGui) run in the CPU-only gate."""
from types import SimpleNamespace

import numpy as np
import pytest

from core.calibration import ExclusionMaskBuilder
from core.input_transform import WallMask, rezone_cells, rezone_exclusion_bundle
from runtime.roi_state import MasksOnWall, RoiState

GRID = (16, 10)
FRAME = (1776, 1300)
ZONE = (160, 100, 1600, 1000)                          # cells of 100 x 100 px
CELLS = {(0, 0), (3, 4), (4, 4), (15, 9)}


def _on_wall(cells, rect, grid=GRID):
    """The mask as pixels of the picture (1 px = 4)."""
    x, y, w, h = rect
    m = np.zeros((FRAME[1] // 4 + 1, FRAME[0] // 4 + 1), bool)
    for c, r in cells:
        m[round((y + r * h / grid[1]) / 4):round((y + (r + 1) * h / grid[1]) / 4),
          round((x + c * w / grid[0]) / 4):round((x + (c + 1) * w / grid[0]) / 4)] = True
    return m


# ------------------------------------------------------------------------------------------------ the overlap rule
def test_a_zone_moved_by_whole_cells_moves_the_cells_the_other_way():
    x, y, w, h = ZONE
    assert rezone_cells(CELLS, *GRID, ZONE, ZONE) == CELLS
    assert rezone_cells(CELLS, *GRID, ZONE, (x - 100, y, w, h)) == {(1, 0), (4, 4), (5, 4)}     # (15, 9) is outside
    assert rezone_cells(CELLS, *GRID, ZONE, (x, y + 200, w, h)) == {(3, 2), (4, 2), (15, 7)}


def test_a_lone_square_moved_by_half_a_cell_is_still_one_square():
    x, y, w, h = ZONE
    for dx, dy in ((50, 0), (0, 50), (50, 50), (-50, 50)):
        out = rezone_cells({(7, 5)}, *GRID, ZONE, (x + dx, y + dy, w, h))
        assert len(out) == 1 and abs(next(iter(out))[0] - 7) <= 1 and abs(next(iter(out))[1] - 5) <= 1


def test_a_square_under_narrow_cells_takes_as_many_as_its_size():
    """A zone made narrow and tall: one cell would cover a fifth of the square."""
    new = (760, 90, 640, 1200)                         # cells of 40 x 120 px; the square is 800..900 x 550..650
    out = rezone_cells({(6, 4)}, *GRID, (200, 150, 1600, 1000), new)
    covered = (_on_wall(out, new) & _on_wall({(6, 4)}, (200, 150, 1600, 1000))).sum()
    assert covered >= 0.45 * 625 and len(out) <= 3


def test_a_square_mostly_outside_the_new_zone_masks_nothing_inside_it():
    x, y, w, h = ZONE
    assert rezone_cells({(0, 5)}, *GRID, ZONE, (x + 70, y, w, h)) == set()
    assert rezone_cells({(0, 5)}, *GRID, ZONE, (x + 30, y, w, h)) == {(0, 5)}


def test_whatever_the_new_zone_the_mask_stays_on_its_spots():
    rng = np.random.default_rng(93)
    for _ in range(400):
        cells = {(int(c), int(r)) for c, r in zip(rng.integers(0, 16, 12), rng.integers(0, 10, 12))}
        x, y = int(rng.integers(0, 500)), int(rng.integers(0, 400))
        new = (x, y, int(rng.integers(500, FRAME[0] - x)), int(rng.integers(400, FRAME[1] - y)))
        out = rezone_cells(cells, *GRID, ZONE, new)
        before, after = _on_wall(cells, ZONE), _on_wall(out, new)
        for c in cells:                                # a square inside the new zone stays covered: at worst by its
            #                                            nearest cell, a quarter of it (less the 4 px raster)
            sq = _on_wall({c}, ZONE)
            zx, zy = ZONE[0] + c[0] * 100, ZONE[1] + c[1] * 100
            if new[0] <= zx and new[1] <= zy and zx + 100 <= new[0] + new[2] and zy + 100 <= new[1] + new[3]:
                assert (after & sq).sum() >= 0.2 * sq.sum()
        for c in out:                                  # and nothing is masked where no square was
            assert (before & _on_wall({c}, new)).any()


# ---------------------------------------------------------------------------------------------- the three cell lists
def _bundle(auto=(), add=(), rem=(), **extra):
    return {"exclusion_grid": list(GRID), "exclusion_cells": [list(c) for c in sorted(auto)],
            "exclusion_manual_add": [list(c) for c in sorted(add)],
            "exclusion_manual_remove": [list(c) for c in sorted(rem)], **extra}


def _applied(b):
    auto, add, rem = ({tuple(c) for c in b[k]} for k in
                      ("exclusion_cells", "exclusion_manual_add", "exclusion_manual_remove"))
    return (auto | add) - rem


def test_the_split_follows_what_is_masked():
    src = _bundle(auto={(2, 2), (3, 2), (8, 8)}, add={(5, 5)}, rem={(3, 2)}, confidence=0.4)
    x, y, w, h = ZONE
    out = rezone_exclusion_bundle(src, ZONE, (x - 100, y, w, h))
    assert out == _bundle(auto={(3, 2), (4, 2), (9, 8)}, add={(6, 5)}, rem={(4, 2)}, confidence=0.4)
    assert src["exclusion_cells"] == [[2, 2], [3, 2], [8, 8]]                         # the input is untouched
    for new in ((x + 37, y - 20, w - 210, h + 90), (0, 0, *FRAME), (x, y, 900, 640)):
        out = rezone_exclusion_bundle(src, ZONE, new)
        assert _applied(out) == rezone_cells({(2, 2), (8, 8), (5, 5)}, *GRID, ZONE, new)
    assert rezone_exclusion_bundle({"confidence": 1}, ZONE, (0, 0, *FRAME)) == {"confidence": 1}
    # the mask of a square the operator freed after a later Calibrate (a veto on no auto cell) is kept
    out = rezone_exclusion_bundle(_bundle(rem={(3, 2)}), ZONE, (x - 100, y, w, h))
    assert out["exclusion_manual_remove"] == [[4, 2]] and not _applied(out)


# --------------------------------------------------------------------------------------------- one start, many steps
def test_a_drag_of_many_steps_rounds_once_and_a_widened_zone_gets_its_squares_back():
    x, y, w, h = ZONE
    live, wall, rect = _bundle(add=CELLS), WallMask(), ZONE
    for i in range(1, 201):                            # the left edge dragged 440 px in, 2.2 px a move
        new = (x + int(2.2 * i), y, w - int(2.2 * i), h)
        live, rect = wall.follow(live, rect, new, FRAME), new
    assert _applied(live) == rezone_cells(CELLS, *GRID, ZONE, rect)
    assert len(rezone_cells({(0, 0)}, *GRID, ZONE, rect)) == 0                          # (0, 0) is outside now
    assert wall.follow(live, rect, ZONE, FRAME) == _bundle(add=CELLS)                   # and back: the same mask


def test_a_mask_painted_since_is_a_new_start():
    x, y, w, h = ZONE
    wall, narrow = WallMask(), (x + 400, y, w - 400, h)
    live = wall.follow(_bundle(add=CELLS), ZONE, narrow, FRAME)
    live["exclusion_manual_add"].append([9, 9])
    back = wall.follow(live, narrow, ZONE, FRAME)
    assert _applied(back) == rezone_cells(_applied(live), *GRID, narrow, ZONE)
    # the same numbers in a picture of another size are another place on the wall
    live = wall.follow(_bundle(add=CELLS), ZONE, narrow, FRAME)
    other = wall.follow(live, narrow, ZONE, (1488, 1528))
    assert _applied(other) == rezone_cells(_applied(live), *GRID, narrow, ZONE)


# ------------------------------------------------------------------------------------------------ the app's two masks
def _rig(auto=CELLS, enabled=True, other=None):
    settings = SimpleNamespace(roi_x=ZONE[0], roi_y=ZONE[1], roi_w=ZONE[2], roi_h=ZONE[3], roi_enabled=enabled)
    state = RoiState(settings, FRAME)
    state.set_drawn(*ZONE, *FRAME)
    mask = ExclusionMaskBuilder(GRID)
    mask.set_cells(GRID, auto)
    proc = SimpleNamespace(get_exclusion_state=mask.get_state, move_exclusion=mask.move_cells)
    profiles = {"show": {}, "rehearsal": other if other is not None else _bundle(add={(7, 5)}, confidence=0.4)}
    return MasksOnWall(state, settings, proc, lambda: (profiles, "show")), settings, state, mask, profiles


def _zone(settings, rect):
    settings.roi_x, settings.roi_y, settings.roi_w, settings.roi_h = rect


def test_an_edit_carries_the_live_mask_and_the_other_profile_s():
    masks, settings, _state, mask, profiles = _rig()
    held = profiles["rehearsal"]                       # a save under way may hold it
    x, y, w, h = ZONE
    with masks.edit():
        _zone(settings, (x - 100, y, w, h))
    assert mask.get_state() == (GRID, [(1, 0), (4, 4), (5, 4)], [], [])
    assert profiles["rehearsal"] == _bundle(add={(8, 5)}, confidence=0.4) and held == _bundle(add={(7, 5)}, confidence=0.4)
    assert profiles["show"] == {}                      # the active one's stored copy: the live mask wins
    with masks.edit():
        _zone(settings, ZONE)
    assert mask.get_state() == (GRID, sorted(CELLS), [], [])
    assert profiles["rehearsal"] == held


def test_the_zone_turned_off_and_on_leaves_the_squares_in_place():
    masks, settings, _state, mask, _p = _rig()
    with masks.edit():
        settings.roi_enabled = False
    assert mask.effective_cells() == rezone_cells(CELLS, *GRID, ZONE, (0, 0, *FRAME))
    with masks.edit():
        settings.roi_enabled = True
    assert mask.get_state() == (GRID, sorted(CELLS), [], [])


def test_a_picture_of_another_size_moves_nothing_and_an_edit_on_it_starts_there():
    masks, settings, state, mask, _p = _rig()
    with masks.edit():                                 # the picture changes size during the edit: not the zone's move
        state.source_size = (1488, 1528)
        _zone(settings, (160, 100, 1328, 1000))
    assert mask.get_state() == (GRID, sorted(CELLS), [], [])


def test_a_profile_never_calibrated_and_no_processor_are_nothing_to_move():
    masks, settings, _state, _mask, profiles = _rig(other={})
    with masks.edit():
        _zone(settings, (0, 0, 800, 800))
    assert profiles["rehearsal"] == {}
    masks.processor = None
    with masks.edit():
        _zone(settings, ZONE)


def test_a_calibrate_under_way_goes_on_through_an_edit():
    masks, settings, _state, mask, _p = _rig()
    mask.start()
    mask.observe(None, [(0.5, 0.5)])
    with masks.edit():
        _zone(settings, (60, 100, 1600, 1000))
    assert mask.collecting and mask._frames == 1


# ------------------------------------------------------------------------------------------- the editor (DearPyGui)
def _editor():
    pytest.importorskip("dearpygui.dearpygui")
    from ui.roi_mask_editor import RoiMaskEditor
    settings = SimpleNamespace(roi_x=0, roi_y=0, roi_w=0, roi_h=0, roi_enabled=True)
    mask = ExclusionMaskBuilder(GRID)
    mask.set_cells(GRID, CELLS)
    proc = SimpleNamespace(get_exclusion_state=mask.get_state, move_exclusion=mask.move_cells)
    profiles = {"show": {}, "rehearsal": _bundle(add={(7, 5)})}
    ed = RoiMaskEditor(state=RoiState(settings, FRAME), settings=settings, processor=proc, gui=lambda: None,
                       request_reprocess=lambda: None, profiles=lambda: (profiles, "show"))
    ed._set_roi_rect(*ZONE, frame_w=FRAME[0], frame_h=FRAME[1], sync_ui=False, request_reprocess=False)
    assert mask.get_state() == (GRID, sorted(CELLS), [], [])           # a project load moves nothing
    return ed, settings, mask, profiles


def test_every_operator_change_of_the_zone_goes_through_the_edit():
    ed, settings, mask, profiles = _editor()
    x, y, w, h = ZONE

    def expect(new):
        assert mask.effective_cells() == rezone_cells(CELLS, *GRID, ZONE, new)
        assert _applied(profiles["rehearsal"]) == rezone_cells({(7, 5)}, *GRID, ZONE, new)

    ed._roi_drag_mode, ed._roi_drag_origin, ed._roi_drag_start_rect = "move", (800, 600), ZONE      # the drag
    for i in range(1, 101):
        ed._apply_roi_drag(800 - i, 600 + i // 2, *FRAME)
    assert (settings.roi_x, settings.roi_y) == (x - 100, y + 50)
    expect((x - 100, y + 50, w, h))
    ed.set_roi_norm(0.25, 0.25, 0.5, 0.5)                                                           # the remote
    expect((444, 325, 888, 650))
    ed._cb_roi_reset()                                                                              # Reset
    expect((0, 0, *FRAME))
    ed.set_roi_norm(x / FRAME[0], y / FRAME[1], w / FRAME[0], h / FRAME[1])
    expect(ZONE)
    ed._cb_roi_toggle(False)                                                                        # the tick box
    expect((0, 0, *FRAME))
    ed._cb_roi_edit_toggle(True)                                                 # the double-click turns it on again
    assert settings.roi_enabled
    expect(ZONE)


def test_the_fit_to_another_picture_and_a_load_leave_the_mask_alone():
    ed, _settings, mask, profiles = _editor()
    before = (mask.get_state(), dict(profiles["rehearsal"]))
    ed._clamp_roi_to_source(1488, 1528, sync_ui=False)                                    # a take of another crop
    ed._clamp_roi_to_source(*FRAME, sync_ui=False)
    ed._set_roi_rect(300, 200, 700, 700, frame_w=FRAME[0], frame_h=FRAME[1])              # another project's load
    assert (mask.get_state(), profiles["rehearsal"]) == before
