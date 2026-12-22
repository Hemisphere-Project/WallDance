"""B2 ① ②: the sparse label format and score_emitted, on synthetic timelines (Plan Cordée rev 2)."""
import json
import math
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import score_emitted as se  # noqa: E402

FPS = 30.0
H = 200.0


def take(n_frames=300, every=15, dancers=None, point=None, wall=None, t=None, alerts=None, n=2):
    """A synthetic take: ``dancers`` {name: f -> (x, y)}; labels every ``every`` frames; the stream emits, per
    frame, ``point(f, name, (x, y))`` -> (x, y, state) or None for each dancer (default: exactly on her)."""
    dancers = dancers or {"A": lambda f: (300.0, 600.0 + f), "B": lambda f: (900.0, 700.0)}
    point = point or (lambda f, d, p: (p[0], p[1], "live"))
    wall = wall or (lambda f, d: True)
    lab = se.Labels(meta={"take": "synth", "h": str(H), "n": str(n)})
    for f in range(0, n_frames, every):
        lab.frames[f] = [se.Label(d, *fn(f), wall(f, d)) for d, fn in dancers.items()]
    stream = []
    for f in range(n_frames):
        pts = []
        for i, (d, fn) in enumerate(sorted(dancers.items())):
            q = point(f, d, fn(f))
            if q is not None:
                pts.append(se.Point(i + 1, q[0], q[1], q[2]))
        stream.append(se.Emit(f, (t(f) if t else f / FPS), pts, list(alerts(f)) if alerts else []))
    return lab, stream


def test_labels_round_trip(tmp_path):
    lab = se.Labels(meta={"take": "t", "h": "240", "n": "2"})
    lab.frames = {10: [se.Label("A", 1.0, 2.0, True), se.Label("B", 3.0, 4.0, False)], 20: []}
    p = tmp_path / "t.labels.csv"
    se.write_labels(p, lab)
    text = p.read_text()
    assert "# h: 240" in text and "20,-,,," in text
    back = se.read_labels(p)
    assert back.h == 240.0 and back.n == 2 and back.fps is None
    assert sorted(back.frames) == [10, 20] and back.frames[20] == []
    assert [(x.dancer, x.wall) for x in back.frames[10]] == [("A", True), ("B", False)]


def test_perfect_stream_meets_every_target():
    lab, stream = take()
    r = se.score_take(lab, stream)
    assert r["own_point"] == 1.0 and r["longest_gap_s"] == 0.0 and r["off_share"] == 0.0
    assert r["coast_share"] == 0.0 and r["over_n"] == 0 and r["jitter_rest_pct"] == 0.0
    assert r["ok"] and all(r["targets"].values())
    # labels every 0.5 s interpolate: every stream frame of the labelled span is scored for both dancers
    assert r["dancer_frames"] == 2 * (285 + 1)


def test_dropout_longer_than_a_second_misses_the_gap_target():
    lab, stream = take(point=lambda f, d, p: None if d == "A" and 100 <= f < 145 else (p[0], p[1], "live"))
    r = se.score_take(lab, stream)
    assert r["longest_gap_by_dancer_s"]["A"] == pytest.approx(45 / FPS, abs=1e-6)
    assert r["longest_gap_by_dancer_s"]["B"] == 0.0
    assert r["own_point_by_dancer"]["A"] == pytest.approx(1 - 45 / 286, abs=1e-3)
    assert r["targets"]["longest_gap_s"] is False and r["targets"]["own_point"] is False and not r["ok"]


def test_a_stall_counts_in_wall_clock_time():
    # every frame has both points, but the stream stops for 1.7 s after frame 150 (B1's stall)
    lab, stream = take(t=lambda f: f / FPS + (1.7 if f > 150 else 0.0))
    r = se.score_take(lab, stream, interp_s=3.0)
    assert r["longest_gap_s"] == pytest.approx(1.7, abs=1e-6)
    assert r["targets"]["longest_gap_s"] is False
    # with the default 1 s interpolation the stall's labels are too far apart: the frames around it go unscored
    assert se.score_take(lab, stream)["longest_gap_s"] < 1.0


def test_a_ghost_is_a_point_on_no_dancer():
    def point(f, d, p):
        return (p[0], p[1], "live")
    lab, stream = take(point=point)
    for e in stream:
        if e.frame % 30 == 0:
            e.points.append(se.Point(9, 600.0, 100.0, "live"))
    r = se.score_take(lab, stream, n=3)
    # labelled every 15 frames, a ghost on every other one: 10 ghosts among 20 x 2 + 10 points
    assert r["off_share"] == pytest.approx(10 / 50, abs=1e-4)
    assert r["targets"]["off_share"] is False and r["own_point"] == 1.0


def test_a_point_on_a_dancer_off_the_wall_is_no_ghost_and_she_is_not_scored():
    lab, stream = take(wall=lambda f, d: d == "A")
    r = se.score_take(lab, stream)
    assert r["off_share"] == 0.0 and set(r["own_point_by_dancer"]) == {"A"}


def test_in_contact_the_shared_point_counts_for_both():
    dancers = {"A": lambda f: (500.0, 600.0), "B": lambda f: (500.0 + 0.3 * H, 600.0)}
    mid = (500.0 + 0.15 * H, 600.0)
    lab, stream = take(dancers=dancers, point=lambda f, d, p: (mid[0], mid[1], "live") if d == "A" else None)
    r = se.score_take(lab, stream)
    assert r["own_point_by_dancer"] == {"A": 1.0, "B": 1.0}
    # apart, the same single point covers only one of them
    far = {"A": lambda f: (300.0, 600.0), "B": lambda f: (300.0 + 1.6 * H, 600.0)}
    lab, stream = take(dancers=far, point=lambda f, d, p: (p[0], p[1], "live") if d == "A" else None)
    r = se.score_take(lab, stream)
    assert r["own_point_by_dancer"] == {"A": 1.0, "B": 0.0}


def test_coasting_share():
    lab, stream = take(point=lambda f, d, p: (p[0], p[1], "coasting" if f % 4 == 0 else "live"))
    r = se.score_take(lab, stream)
    assert r["coast_share"] == pytest.approx(72 / 286, abs=1e-3)
    assert r["targets"]["coast_share"] is False


def test_more_than_n_counts_alert_onsets_and_episodes():
    lab, stream = take(n=1, alerts=lambda f: ["over_cap"] if 50 <= f < 60 or 200 <= f < 210 else [])
    r = se.score_take(lab, stream)
    # two dancers emitted against N = 1: one episode over the whole span; two over_cap onsets
    assert r["over_cap_alerts"] == 2 and r["over_n_episodes"] == 1 and r["over_n"] == 3
    assert r["targets"]["over_n"] is False
    assert se.score_take(lab, stream, n=2)["over_n_episodes"] == 0


def test_jitter_at_rest_is_the_rms_second_difference_in_percent_of_h():
    d = 1.0
    lab, stream = take(point=lambda f, dn, p: (p[0] + (d if f % 2 else -d), p[1], "live") if dn == "B"
                       else (p[0], p[1], "live"))
    r = se.score_take(lab, stream)
    # A climbs 1 px a frame: 15 px between labels < 0.15 H, so A is at rest too, with no jitter
    assert r["jitter_rest_pct"] == pytest.approx(100 * math.sqrt((4 * d) ** 2 / 2) / H, abs=1e-3)
    assert r["targets"]["jitter_rest_pct"] is True
    lab, stream = take(point=lambda f, dn, p: (p[0] + (4 if f % 2 else -4), p[1], "live"))
    assert se.score_take(lab, stream)["targets"]["jitter_rest_pct"] is False


def test_a_moving_dancer_is_not_at_rest():
    fast = {"A": lambda f: (300.0, 100.0 + 10.0 * f), "B": lambda f: (900.0, 100.0 + 10.0 * f)}
    lab, stream = take(dancers=fast, n_frames=150)
    r = se.score_take(lab, stream)
    assert r["jitter_rest_frames"] == 0 and r["jitter_rest_pct"] is None and r["targets"]["jitter_rest_pct"] is None
    assert r["ok"]


def test_labels_far_apart_do_not_interpolate():
    lab, stream = take(every=60)          # 2 s between labels
    r = se.score_take(lab, stream)
    assert r["dancer_frames"] == 2 * 5 and r["own_point"] == 1.0


def test_stream_shapes(tmp_path):
    p = tmp_path / "s.jsonl"
    rows = [{"frame": 0, "t": 0.0, "points": [{"id": 1, "x": 1, "y": 2, "state": "coasting"}], "alerts": ["over_cap"]},
            {"frame": 1, "emitted": {"tracks": [{"id": 2, "centroid": [3, 4], "state": "live"}]}},
            {"event": "FRAME_SUMMARY", "frame": 2, "data": {"sent": [[3, 5.0, 6.0]], "osc": True}},
            {"event": "OTHER", "frame": 3}]
    p.write_text("\n".join(json.dumps(r) for r in rows) + "\n{\"frame\": 4, \"poi")
    s = se.read_stream(p)
    assert [(e.frame, e.points[0].id, e.points[0].state) for e in s] == [(0, 1, "coasting"), (1, 2, "live"), (2, 3, "")]
    assert s[0].alerts == ["over_cap"]
    with pytest.raises(ValueError):
        se.stream_times(s, None)          # one record carries no time and no fps is known
    assert se.stream_times(s, 10.0) == [0.0, 0.1, 0.2]


def _write_take(d, stem, lab, stream):
    (d / "labels").mkdir(exist_ok=True)
    (d / "streams").mkdir(exist_ok=True)
    se.write_labels(d / "labels" / f"{stem}.labels.csv", lab)
    with open(d / "streams" / f"{stem}.emitted.jsonl", "w") as fh:
        for e in stream:
            fh.write(json.dumps({"frame": e.frame, "t": e.t, "alerts": e.alerts,
                                 "points": [{"id": p.id, "x": p.x, "y": p.y, "state": p.state} for p in e.points]})
                     + "\n")


def test_cli_verdict_keyed_by_commit_exit_codes_and_ratchet(tmp_path, capsys):
    good = take()
    _write_take(tmp_path, "take1", *good)
    args = ["score", str(tmp_path / "labels"), str(tmp_path / "streams"), "--verdicts", str(tmp_path / "v")]
    assert se.main(args + ["--commit", "aaa111"]) == 0
    v1 = json.loads((tmp_path / "v" / "aaa111.json").read_text())
    assert v1["commit"] == "aaa111" and v1["ok"] and v1["exit"] == 0 and v1["takes"]["take1"]["own_point"] == 1.0

    # a later commit drops A for 1.5 s: the target is missed (1) and, against aaa111, the ratchet breaks (3)
    bad = take(point=lambda f, d, p: None if d == "A" and 100 <= f < 145 else (p[0], p[1], "live"))
    _write_take(tmp_path, "take1", *bad)
    assert se.main(args + ["--commit", "bbb222"]) == 1
    assert se.main(args + ["--commit", "bbb222", "--baseline", str(tmp_path / "v" / "aaa111.json")]) == 3
    v2 = json.loads((tmp_path / "v" / "bbb222.json").read_text())
    assert v2["ratchet"]["baseline"] == "aaa111" and "take1" in v2["ratchet"]["worse"]
    assert any("longest_gap_s" in w for w in v2["ratchet"]["worse"]["take1"])
    assert "RATCHET take1" in capsys.readouterr().out

    # the ratchet holds against itself, and a take the baseline never scored is not judged by it
    assert se.verdict(v2["takes"], "ccc", v2)["ratchet"]["worse"] == {}
    assert se.ratchet({"other": v2["takes"]["take1"]}, v1) == {}


def test_ratchet_tolerates_half_a_point():
    base = {"takes": {"t": {"own_point": 0.90, "targets": {"own_point": False}}}}
    assert se.ratchet({"t": {"own_point": 0.896, "targets": {"own_point": False}}}, base) == {}
    assert se.ratchet({"t": {"own_point": 0.89, "targets": {"own_point": False}}}, base) == {"t": ["own_point 0.9 -> 0.89"]}


def test_no_height_no_score():
    lab, stream = take()
    lab.meta.pop("h")
    with pytest.raises(ValueError):
        se.score_take(lab, stream)
    assert se.score_take(lab, stream, h=H)["ok"]


def test_empty_dirs_are_a_usage_error(tmp_path):
    (tmp_path / "l").mkdir()
    (tmp_path / "s").mkdir()
    assert se.main(["score", str(tmp_path / "l"), str(tmp_path / "s")]) == 2
