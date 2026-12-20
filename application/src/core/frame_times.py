"""Per-frame times of a take (B1, 2026-12): the ``<take>.frames.csv`` sidecar.

A recorded take used to carry pixels only: the ``.meta``'s ``actual_fps`` is frames over the
encoder thread's lifetime, so a replay ran on a uniform ``frame / fps`` clock and the camera's
1.6-1.7 s stalls were flattened into a lower average rate (audit 2026-11: camera-recording#2, #6,
tests-harness#9).  The recorder now writes one row per frame it puts in the file:

    index,t_s,frame_id,device_ts_ns
    0,0.000000,18233,912877122000
    1,0.050113,18234,912927122000

* ``index``: the frame's position in the video file (0-based, every row, in order).
* ``t_s``: host time of the frame's arrival (``time.perf_counter()`` on the acquisition thread,
  the clock the stall diagnostics use), in seconds from the take's first frame.  This is the
  replay clock: it is what the live main loop saw, stalls and late frames included.
* ``frame_id`` / ``device_ts_ns``: the IDS camera's frame counter and its own timestamp (ns),
  empty for a source that has none (OpenCV).  Forensics only: a ``frame_id`` step > 1 says the
  frames were lost in transfer, a step of 1 over a long gap says the camera was silent.

The file is complete or absent: the recorder deletes it when a row could not be written, so a
reader never mixes a partial clock with a guessed one.  Pure (no cv2, no camera).
"""
from __future__ import annotations

import csv
import os
from typing import List, NamedTuple, Optional, Tuple

FRAMES_SUFFIX = ".frames.csv"
HEADER = ("index", "t_s", "frame_id", "device_ts_ns")


class FrameStamp(NamedTuple):
    """When a frame arrived: host seconds (``time.perf_counter()``), and the camera's own frame
    id and timestamp (ns) when the source gives them."""
    host_s: float
    frame_id: Optional[int] = None
    device_ts_ns: Optional[int] = None


def frame_times_path(video_path: str) -> str:
    return str(video_path) + FRAMES_SUFFIX


class FrameTimesWriter:
    """Writes the sidecar row by row (encoder thread).  ``t_s`` counts from the first row."""

    def __init__(self, path: str):
        self.path = path
        self.rows = 0
        self._t0: Optional[float] = None
        self._f = open(path, "w", encoding="utf-8", newline="")
        self._f.write(",".join(HEADER) + "\n")

    def write(self, index: int, stamp: FrameStamp) -> None:
        if self._t0 is None:
            self._t0 = float(stamp.host_s)
        t = float(stamp.host_s) - self._t0
        fid = "" if stamp.frame_id is None else str(int(stamp.frame_id))
        dev = "" if stamp.device_ts_ns is None else str(int(stamp.device_ts_ns))
        self._f.write(f"{int(index)},{t:.6f},{fid},{dev}\n")
        self.rows += 1

    def close(self) -> None:
        if self._f is not None:
            self._f.close()
            self._f = None


def read_frame_times(video_path: str) -> Optional[List[float]]:
    """The take's per-frame times in seconds (``t_s`` by file index), or None when the take has
    no sidecar or it cannot be trusted (unreadable, an index missing or out of order, time going
    backwards).  None means: use the frame / fps clock, as before B1."""
    path = frame_times_path(video_path)
    if not os.path.exists(path):
        return None
    times: List[float] = []
    try:
        with open(path, encoding="utf-8", newline="") as f:
            reader = csv.reader(f)
            if tuple(next(reader, ())) != HEADER:
                return None
            for row in reader:
                if not row:
                    continue
                if int(row[0]) != len(times):
                    return None
                t = float(row[1])
                if times and t < times[-1]:
                    return None
                times.append(t)
    except (OSError, ValueError, IndexError):
        return None
    return times or None


def median_fps(times: List[float]) -> Optional[float]:
    """The take's frame rate from its sidecar: one over the median frame interval (a stall does
    not move it, unlike frames over duration).  None below two frames or with no positive step."""
    steps = sorted(b - a for a, b in zip(times, times[1:]) if b > a)
    if not steps:
        return None
    mid = steps[len(steps) // 2] if len(steps) % 2 else 0.5 * (steps[len(steps) // 2 - 1]
                                                                + steps[len(steps) // 2])
    return 1.0 / mid if mid > 0 else None


def silences(times: List[float], threshold_s: float) -> List[Tuple[int, float]]:
    """``(index, gap_s)`` of every frame that ends a silence longer than ``threshold_s`` (the
    stall clock's ``stall_periods x period_s``): the stalls the take holds."""
    return [(i, round(b - a, 6)) for i, (a, b) in enumerate(zip(times, times[1:]), start=1)
            if b - a > threshold_s]
