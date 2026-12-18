"""M3 (B1 ④, hub #t-030): the app's own playback runs on the take's clock.

Gate (plan M3): two playbacks of one file give the same output.  The output stage (slot coast
timers, One-Euro, hold clocks) reads one clock; during playback the main loop installs the
recorder's ``playback_clock`` -- the take's ``.frames.csv`` seconds (B1), ``index / fps``
without one -- so what it reads no longer depends on the playback speed, pauses or the host's
load.  A silence the take holds goes through the stall clock as B1's offline replay does.
"""
import os
import time
from types import SimpleNamespace

import cv2
import numpy as np
import pytest

import core.video_recorder as vr
from core.camera_stall import CameraStallClock
from core.frame_times import FrameStamp, FrameTimesWriter, frame_times_path
from runtime.main_loop import MainLoop

N = 12
FPS = 20.0
# a 1.7 s camera silence after frame 4, as the 7/12 rehearsal's stalls
SIDECAR = [0.0, 0.05, 0.1, 0.15, 1.85, 1.9, 1.95, 2.0, 2.05, 2.1, 2.15, 2.2]


@pytest.fixture
def rec(tmp_path):
    r = vr.VideoRecorder(projects_dir=str(tmp_path / "projects"))
    r.set_project("p")
    yield r
    r.stop_playback()


def _take(rec, slot=1, times=None):
    os.makedirs(rec.recordings_dir, exist_ok=True)
    path = os.path.join(rec.recordings_dir, f"slot_{slot}_20261218_120000.avi")
    w = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*"MJPG"), FPS, (64, 48))
    for i in range(N):
        w.write(np.full((48, 64, 3), 10 + 20 * i, np.uint8))
    w.release()
    if times is not None:
        fw = FrameTimesWriter(frame_times_path(path))
        for i, t in enumerate(times):
            fw.write(i, FrameStamp(100.0 + t, frame_id=i))
        fw.close()
    return path


def _play(rec, slot, speed, busy_s=0.0):
    """One playback of the whole take: the clock at every frame the main loop gets."""
    assert rec.start_playback(slot)
    rec.set_playback_speed(speed)
    out = []
    deadline = time.time() + 30.0
    while len(out) < N and time.time() < deadline:
        if rec.read_frame() is not None:
            out.append(rec.playback_clock())
            time.sleep(busy_s)                 # a slow consumer (the decoder waits for it)
        else:
            time.sleep(0.001)
    rec.stop_playback()
    assert len(out) == N
    return out


def test_two_playbacks_read_the_same_take_clock(rec):
    _take(rec, times=SIDECAR)
    fast = _play(rec, 1, speed=4.0)
    slow = _play(rec, 1, speed=1.0, busy_s=0.02)
    assert fast == slow
    assert fast == pytest.approx(SIDECAR, abs=1e-6)


def test_a_take_without_sidecar_runs_on_index_over_fps(rec):
    _take(rec)
    a = _play(rec, 1, speed=2.0)
    b = _play(rec, 1, speed=1.0, busy_s=0.01)
    assert a == b == pytest.approx([i / FPS for i in range(N)])


def test_the_clock_never_goes_back(rec):
    rec._playback_fps = FPS
    rec._playback_times = None
    seen = []
    for index in (0, 1, 2, 3, 1, 2, 0):        # a seek back, then a loop
        rec._advance_clock(index)
        seen.append(rec.playback_clock())
    assert all(b > a for a, b in zip(seen, seen[1:]))
    assert seen[4] == pytest.approx(seen[3] + 1 / FPS)


def _loop(recorder, proc):
    loop = MainLoop.__new__(MainLoop)           # the clock hooks only, no app
    loop.app = SimpleNamespace(recorder=recorder, processor=proc)
    loop._clock_owner = (False, None)
    return loop


class _Proc:
    def __init__(self):
        self.clocks = []
        self.not_live = 0
        self.stall = CameraStallClock(period_s=1 / FPS)
        self.removed = []

    def set_output_clock(self, clock):
        self.clocks.append(clock)

    def camera_not_live(self):
        self.not_live += 1
        self.stall.forget()

    def note_camera_frame(self, now, period_s=None):
        if period_s:
            self.stall.period_s = period_s
        self.removed.append(self.stall.on_frame(now))
        return self.removed[-1]


def test_the_main_loop_installs_the_take_clock_and_restores_the_wall_clock():
    recorder = SimpleNamespace(playback_clock=lambda: 1.5)
    proc = _Proc()
    loop = _loop(recorder, proc)
    loop._sync_output_clock(True)
    loop._sync_output_clock(True)               # once per change, not per tick
    assert proc.clocks == [recorder.playback_clock] and proc.not_live == 1
    loop._sync_output_clock(False)
    assert proc.clocks[-1] is time.perf_counter and proc.not_live == 2
    other = _Proc()                              # a rebuilt processor gets the clock too
    loop.app.processor = other
    loop._sync_output_clock(False)
    assert other.clocks == [time.perf_counter]


def test_a_take_silence_is_bridged_as_the_replay_does():
    t = {"now": 0.0}
    recorder = SimpleNamespace(playback_clock=lambda: t["now"],
                               status=SimpleNamespace(playback_fps=FPS))
    proc = _Proc()
    loop = _loop(recorder, proc)
    loop._sync_output_clock(True)
    for now in SIDECAR:
        t["now"] = now
        loop._stall_take_frame()
    threshold = proc.stall.threshold_s
    assert proc.stall.stalls == 1
    assert proc.removed[4] == pytest.approx(1.7 - threshold)
    assert sum(proc.removed) == pytest.approx(1.7 - threshold)
