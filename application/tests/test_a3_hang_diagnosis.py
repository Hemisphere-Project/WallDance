"""A3 (hub #t-024): a hang leaves a diagnosis -- the thread stacks are in the log.

Audit 2026-11 config-ops#5: the watchdog dumped the stacks into ``sys.stderr``, which the persistent log
(``services/app_log``) replaces with a tee that has no ``fileno()``.  ``faulthandler`` raised
``UnsupportedOperation``, the watchdog swallowed it, and the log held the « thread stacks follow » line and
nothing after it.  A main loop stuck in a C call that holds the GIL was worse: the watchdog's Python thread
could not run until the call returned.

Now the stacks are written by ``faulthandler.dump_traceback_later`` on the log file's own descriptor, re-armed
at most once a second while the loop beats, cancelled by a busy bracket and by ``stop()`` -- the first step of
the shutdown (test_main_loop_guards / test_a2_restart_restores pin that order).

Each case runs in a child process: the tee replaces the process's ``sys.stdout``/``sys.stderr`` for good, and
the faulthandler timer is one per process.  The test then reads the log file the child wrote.
"""
from __future__ import annotations

import subprocess
import sys
import textwrap
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent / "src"

CHILD = textwrap.dedent('''
    import re, sys, time
    from pathlib import Path
    sys.path.insert(0, {src!r})
    from services import app_log
    from core.ops_monitor import LoopWatchdog

    case, log_dir = sys.argv[1], Path(sys.argv[2])
    app_log.install(log_dir, keep=5, header="[AppLog] A3 test " + case)
    HANG = 0.5
    w = LoopWatchdog(hang_s=HANG, poll_s=0.05, dump_fd=app_log.log_fileno)


    def blocked_main_loop_tick(seconds):          # the loop stuck, the GIL free (a wait, I/O, a sleep)
        time.sleep(seconds)


    def held_gil_tick():                          # the loop stuck in ONE C call that keeps the GIL
        pattern = re.compile(r"(a+)+$")           # catastrophic backtracking: the regex engine never lets go
        n = 14
        while True:                               # calibrate: the first size that takes >= 50 ms ...
            t0 = time.perf_counter()
            pattern.match("a" * n + "b")
            if time.perf_counter() - t0 >= 0.05:
                break
            n += 1
        w.beat()                                  # ... then 32x that (>= 1.6 s), well past HANG
        pattern.match("a" * (n + 5) + "b")


    def resume():
        for _ in range(5):                        # the loop beats again: the watchdog sees the resume (0.2 s,
            w.beat()                              # short of the timer these beats re-arm, which stop() cancels)
            time.sleep(0.04)


    w.start()
    if case == "sleep":
        w.beat()
        blocked_main_loop_tick(1.5)
        resume()
    elif case == "gil":
        w.beat()
        held_gil_tick()
        resume()
    elif case == "busy":
        w.beat()
        w.push_busy("model_load")
        blocked_main_loop_tick(1.5)               # a TRT build: no hang, no dump
        w.pop_busy()
        resume()
    elif case == "stopped":
        w.beat()
        w.stop()                                  # the shutdown's first step
        blocked_main_loop_tick(1.5)               # a slow teardown after it: no dump
    elif case == "fallback":
        # Never armed (the loop has not beaten since start): the watchdog thread dumps the stacks itself,
        # into the same log file -- the audit's reproduction, which wrote nothing.
        blocked_main_loop_tick(1.5)
        resume()
    w.stop()
    print("[A3] child done")
''')


def _run(case: str, tmp_path: Path) -> str:
    script = tmp_path / "child.py"
    script.write_text(CHILD.format(src=str(SRC)), encoding="utf-8")
    log_dir = tmp_path / "logs"
    proc = subprocess.run([sys.executable, str(script), case, str(log_dir)],
                          capture_output=True, text=True, timeout=120)
    assert proc.returncode == 0, proc.stderr
    logs = sorted(log_dir.glob("walldance_*.log"))
    assert len(logs) == 1
    text = logs[0].read_text(encoding="utf-8", errors="replace")
    assert "[A3] child done" in text
    return text


def test_a_hang_writes_the_stacks_into_the_log(tmp_path):
    log = _run("sleep", tmp_path)
    assert log.count("Timeout (") == 1                      # the C timer's dump, once
    assert "blocked_main_loop_tick" in log                  # the stuck frame: the diagnosis
    assert "Thread 0x" in log or "Current thread 0x" in log
    assert "[Alert] Main loop hang" in log
    assert "« Timeout » dump next to this line" in log      # the line points at it, no second dump
    assert "[Alert] Main loop resumed" in log


def test_a_hang_inside_a_c_call_that_holds_the_gil_still_writes_the_stacks(tmp_path):
    log = _run("gil", tmp_path)
    assert log.count("Timeout (") == 1
    assert "held_gil_tick" in log                           # written while the call ran: only the C timer can


def test_a_busy_block_writes_no_dump(tmp_path):
    log = _run("busy", tmp_path)
    assert "Timeout (" not in log
    assert "[Alert] Main loop hang" not in log


def test_stop_cancels_the_timer_before_a_slow_shutdown(tmp_path):
    log = _run("stopped", tmp_path)
    assert "Timeout (" not in log
    assert "[Alert] Main loop hang" not in log


def test_without_the_timer_the_watchdog_thread_dumps_into_the_log(tmp_path):
    log = _run("fallback", tmp_path)
    assert "Timeout (" not in log
    assert "thread stacks follow" in log
    assert "blocked_main_loop_tick" in log                  # under the tee: it wrote nothing before A3


def test_beat_rearms_at_most_once_a_second(monkeypatch):
    from types import SimpleNamespace

    from core import ops_monitor
    from core.ops_monitor import LoopWatchdog

    calls = []
    clock = {"t": 100.0}
    monkeypatch.setattr(ops_monitor, "faulthandler", SimpleNamespace(
        dump_traceback_later=lambda *a, **k: calls.append(("arm", k)),
        cancel_dump_traceback_later=lambda: calls.append(("cancel", None))))
    monkeypatch.setattr(ops_monitor, "time", SimpleNamespace(monotonic=lambda: clock["t"]))
    w = LoopWatchdog(hang_s=10.0, poll_s=60.0, dump_fd=lambda: 2)
    assert w.arm_s == 1.0
    w.beat()
    assert calls == []                                      # not started: nothing armed
    w.start()
    try:
        for _ in range(30):                                 # 30 beats over 0.9 s: one arming
            w.beat()
            clock["t"] += 0.03
        assert [c[0] for c in calls] == ["arm"]
        assert calls[0][1]["file"] == 2 and calls[0][1]["exit"] is False
        clock["t"] += 0.2
        w.beat()                                            # 1.1 s after it: re-armed
        assert [c[0] for c in calls] == ["arm", "arm"]
        w.push_busy("model_load")
        assert calls[-1][0] == "cancel"
        w.beat()                                            # busy: never armed
        assert calls[-1][0] == "cancel"
        w.pop_busy()
        w.beat()                                            # the first beat after it re-arms
        assert calls[-1][0] == "arm"
    finally:
        w.stop()
    assert calls[-1][0] == "cancel"
    w.beat()                                                # stopped: never re-armed
    assert calls[-1][0] == "cancel"
