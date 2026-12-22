"""B1 (plan 2026-11, hub #t-030) -- time-faithful takes.

* ``core.frame_times``: the ``<take>.frames.csv`` sidecar is read back by file index, refused when it
  cannot be trusted, and gives the take's rate and its silences.
* ``tests/replay.py`` runs a take on that clock: a 1.7 s gap in the sidecar (the field laptop's IDS
  stall) reaches the output stage and the stall clock as 1.7 s, and is replayed as a stall -- the
  main loop's polls, the keep-alive, the silence taken off the hold clocks -- offline, on CPU.  The same
  take on the old ``frame / fps`` clock flattens it to one frame period.

The recorder side (one row per written frame) is in ``test_recording_provenance.py``; the IDS stamp in
``test_ids_stream_diag.py``.
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace

import cv2
import numpy as np
import pytest

from core.camera_stall import CameraStallClock
from core.frame_times import (FRAMES_SUFFIX, FrameStamp, FrameTimesWriter, median_fps,
                              read_frame_times, silences)

HERE = Path(__file__).resolve().parent
STALL_TIMES = [0.0, 0.05, 0.10, 1.80, 1.85, 1.90]       # 20 fps, the camera silent 1.7 s before frame 3


def _sidecar(video: Path, times, ids=None):
    w = FrameTimesWriter(str(video) + FRAMES_SUFFIX)
    for i, t in enumerate(times):
        w.write(i, FrameStamp(1000.0 + t, None if ids is None else ids[i]))
    w.close()


def _take(tmp_path, times=STALL_TIMES, sidecar=True) -> Path:
    path = tmp_path / "slot_1_20261218_010000.avi"
    w = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), 20.0, (40, 24))
    for i in range(len(times)):
        w.write(np.full((24, 40, 3), 10 * i, np.uint8))
    w.release()
    if sidecar:
        _sidecar(path, times)
    return path


# ------------------------------------------------------------------------------------------------- #
# The sidecar
# ------------------------------------------------------------------------------------------------- #
def test_the_sidecar_reads_back_by_file_index(tmp_path):
    video = tmp_path / "take.avi"
    _sidecar(video, STALL_TIMES, ids=[7, 8, 9, 11, 12, 13])
    assert read_frame_times(str(video)) == pytest.approx(STALL_TIMES)
    rows = (tmp_path / ("take.avi" + FRAMES_SUFFIX)).read_text().splitlines()
    assert rows[4] == "3,1.800000,11,"                    # frame id +2 across the stall, no camera time


@pytest.mark.parametrize("body", [
    "",                                                   # empty
    "index,t_s,frame_id,device_ts_ns\n",                  # header only
    "i,t\n0,0.0\n",                                       # not the header
    "index,t_s,frame_id,device_ts_ns\n0,0.0,,\n2,0.1,,\n",    # an index missing
    "index,t_s,frame_id,device_ts_ns\n0,0.0,,\n1,-0.1,,\n",   # time going backwards
    "index,t_s,frame_id,device_ts_ns\n0,0.0,,\n1,abc,,\n",    # unreadable
])
def test_a_sidecar_that_cannot_be_trusted_reads_as_none(tmp_path, body):
    video = tmp_path / "take.avi"
    (tmp_path / ("take.avi" + FRAMES_SUFFIX)).write_text(body)
    assert read_frame_times(str(video)) is None


def test_no_sidecar_reads_as_none(tmp_path):
    assert read_frame_times(str(tmp_path / "take.avi")) is None


def test_the_rate_ignores_the_stall_and_the_silences_find_it():
    """Frames over duration would say 3.2 fps here (6 frames in 1.9 s); the median step says 20."""
    assert median_fps(STALL_TIMES) == pytest.approx(20.0)
    assert silences(STALL_TIMES, 0.15) == [(3, pytest.approx(1.7))]
    assert silences(STALL_TIMES, 2.0) == []
    assert median_fps([0.0]) is None


# ------------------------------------------------------------------------------------------------- #
# The replay on the take's clock
# ------------------------------------------------------------------------------------------------- #
def _load_replay(monkeypatch):
    """Import tests/replay.py without its CUDA re-exec, as ``replay`` for this test only."""
    monkeypatch.setenv("_WD_LD_BOOTSTRAPPED", "1")
    spec = importlib.util.spec_from_file_location("_replay_under_test_b1", HERE / "replay.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    monkeypatch.setitem(sys.modules, "replay", mod)
    return mod


class _StallProc:
    """No model, no GPU: the output clock and the REAL ``CameraStallClock`` behind the processor's
    ``note_camera_frame`` / ``osc_keepalive`` (as ``FrameProcessor`` wires them: the keep-alive re-sends
    the last frame on the stall clock's grid, only when it came from the last live camera frame)."""
    gpu_path_active = True

    def __init__(self):
        self.stall = CameraStallClock()
        self.settings = SimpleNamespace(camera_stall_hold=True, osc_enabled=False, osc_send_state=False)
        self.osc = None
        self._output_clock = None
        self.seen_t = []                  # the output clock at each process()
        self.removed = []                 # the silent time each frame took off the hold clocks
        self._emitted_at = None           # the stall clock's frame count when the last frame was sent
        self.tracker = SimpleNamespace(
            reset=lambda: None,
            logger=SimpleNamespace(start_session=lambda d: None, close=lambda: None))

    def set_output_clock(self, clock):
        self._output_clock = clock

    def note_camera_frame(self, now, period_s=None):
        self.stall.enabled = bool(self.settings.camera_stall_hold)
        if period_s:
            self.stall.period_s = float(period_s)
        removed = self.stall.on_frame(now)
        self.removed.append(removed)
        return removed

    def osc_keepalive(self, now):
        if not self.stall.keepalive_due(now):
            return False
        if self._emitted_at != self.stall.frames or not self.osc or not self.settings.osc_enabled:
            return False
        self.osc.send_frame([], 40, 24)
        self.stall.keepalive_sent(now)
        return True

    def process(self, frame, need_preview=False, frame_number=0):
        self.seen_t.append(round(float(self._output_clock()), 6))
        self._emitted_at = self.stall.frames
        return [], None, {}, 0.0


def _replay(monkeypatch, video, **kw):
    replay = _load_replay(monkeypatch)
    proc = _StallProc()
    monkeypatch.setattr(replay, "_build_processor", lambda *a, **k: proc)
    monkeypatch.setattr(replay, "_summary_from_log", lambda *a, **k: {"per_frame": a[-1]})
    summary = replay.replay_recording(str(video), {}, **kw)
    return replay, proc, summary


def test_a_17s_gap_in_the_sidecar_replays_as_a_stall(monkeypatch, tmp_path):
    """The take's clock reaches the output stage; the 1.7 s silence before frame 3 is a stall to the
    stall clock: the polls ran, the keep-alive re-sent the last frame on its 50 ms grid, and only 3 frame
    periods stay on the hold clocks."""
    _r, proc, summary = _replay(monkeypatch, _take(tmp_path))
    assert summary["clock"] == "take"
    assert proc.seen_t == pytest.approx(STALL_TIMES)
    rows = summary["per_frame"]
    assert [i for i, r in enumerate(rows) if "stall" in r] == [3]
    stall = rows[3]["stall"]
    assert stall["take"] is True and stall["silence_s"] == pytest.approx(1.7)
    assert stall["removed_s"] == pytest.approx(1.7 - 0.15, abs=1e-3)
    # the keep-alive grid: from the threshold (0.25 s) every 50 ms until the frames came back
    assert 30 <= stall["resends"] <= 31
    assert proc.stall.stalls == 1 and proc.stall.offset == pytest.approx(1.55, abs=1e-3)


def test_the_same_take_on_the_frame_clock_flattens_the_stall(monkeypatch, tmp_path):
    """Before B1 (or ``--frame-clock``): six frames 50 ms apart, no stall anywhere."""
    _r, proc, summary = _replay(monkeypatch, _take(tmp_path), fps=20.0, take_clock=False)
    assert summary["clock"] == "frame"
    assert proc.seen_t == pytest.approx([0.0, 0.05, 0.10, 0.15, 0.20, 0.25])
    assert not any("stall" in r for r in summary["per_frame"])
    assert proc.removed == []                             # the stall clock never ran


def test_a_take_without_a_sidecar_runs_as_before(monkeypatch, tmp_path):
    _r, proc, summary = _replay(monkeypatch, _take(tmp_path, sidecar=False), fps=20.0)
    assert summary["clock"] == "frame"
    assert proc.seen_t == pytest.approx([0.0, 0.05, 0.10, 0.15, 0.20, 0.25])


def test_a_replay_from_a_start_frame_counts_from_there(monkeypatch, tmp_path):
    """``--start 2``: the clock starts at 0 on frame 2, the stall is the second replayed frame."""
    _r, proc, summary = _replay(monkeypatch, _take(tmp_path), start_frame=2)
    assert proc.seen_t == pytest.approx([0.0, 1.70, 1.75, 1.80])
    assert [i for i, r in enumerate(summary["per_frame"]) if "stall" in r] == [1]


def test_the_stream_rate_prefers_the_take_over_the_meta(monkeypatch, tmp_path):
    """camera-recording#6: ``actual_fps`` is frames over the encoder's lifetime (here 12.5, an encoder
    that lagged); the take's own median step says 20."""
    replay = _load_replay(monkeypatch)
    video = _take(tmp_path)
    Path(str(video) + ".meta").write_text('{"actual_fps": 12.5}')
    assert replay._stream_fps(None, video) == pytest.approx(20.0)
    assert replay._stream_fps({"fps": 25}, video) == 25.0
    Path(str(video) + FRAMES_SUFFIX).unlink()
    assert replay._stream_fps(None, video) == 12.5


# ------------------------------------------------------------------------------------------------- #
# flow_check on the take's clock
# ------------------------------------------------------------------------------------------------- #
def _load_flow_check(monkeypatch):
    _load_replay(monkeypatch)
    spec = importlib.util.spec_from_file_location("_flow_check_under_test_b1", HERE / "flow_check.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _rows(n, empty, t_of=None):
    """One dancer emitted on every row but ``empty``; rows carry ``t`` when ``t_of`` is given."""
    rows = []
    for i in range(n):
        tracks = [] if i in empty else [{"id": 1, "bbox": [100.0, 200.0, 40.0, 120.0], "state": "live"}]
        row = {"frame": i, "emitted": {"tracks": tracks}}
        if t_of is not None:
            row["t"] = t_of(i)
        rows.append(row)
    return rows


def test_flow_check_counts_a_hole_in_the_takes_seconds(monkeypatch):
    """Five rows without a point: 0.25 s on the frame clock (no hole); with the 1.7 s stall inside them on
    the take's clock it is a 1.9 s hole (3.0 s to 4.9 s), at the take's time."""
    fc = _load_flow_check(monkeypatch)
    empty = set(range(60, 65))
    assert fc.analyse(_rows(90, empty))["holes"] == []

    def t_of(i):                                          # the camera silent 1.7 s before row 62
        return i * 0.05 + (1.7 - 0.05 if i >= 62 else 0.0)
    holes = fc.analyse(_rows(90, empty, t_of))["holes"]
    assert len(holes) == 1
    assert holes[0]["frame"] == 60 and holes[0]["t"] == 3.0 and holes[0]["dur_s"] == pytest.approx(1.9, abs=0.01)
    assert holes[0]["startup"] is False
    jumps = fc.analyse(_rows(90, empty, t_of))["jumps"]
    assert jumps == []                                    # the same point after the stall is no jump
