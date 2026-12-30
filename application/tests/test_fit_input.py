"""#t-070 F1: the network input fitted to the working zone (core/fit_input.py) -- pure, CPU only.  ``engine_for`` (the
dynamic engine's unit, core/model_manager.py) is replaced here by a fake that records what it is asked: the design's
contract is ``engine_for(model, (width, height) | int) -> EngineChoice(path, kind, reason)``."""
import json
from types import SimpleNamespace

import pytest

import core.fit_input as F
from core.fit_input import (FRAME_FLOOR_MS, FRAME_TARGET_MS, LAPTOP_SEED, MGR_RAN_BENCH, SCALE_RANGE, SIDE_RANGE,
                            TimingTable, fit_input, fitted_shapes, fitted_tip, load_timing, machine_timing,
                            zone_line)

FACADE = (965, 1771)          # 08/10 mur2: the zone as drawn (width x height), in the turned picture
L, X = "yolo11l-pose", "yolo11x-pose"


FACADE_WH = (1056, 1920)      # its fitted input (width, height): a static engine on both machines (the stored preset)


class _Engines:
    """A fake ``engine_for``: every shape served by the dynamic engine, except those listed as missing (or failed:
    its dynamic engine failed to load) and those with a static engine.  ``dirs``: the models folder each call got."""

    def __init__(self, missing=(), static=(), failed=()):
        self.calls, self.missing, self.static, self.failed, self.dirs = [], set(missing), set(static), \
            set(failed), []

    def __call__(self, model, shape, models_dir=None):
        self.calls.append((model, shape))
        self.dirs.append(models_dir)
        if shape in self.failed or model in self.failed:
            return SimpleNamespace(path=None, kind="failed", reason=f"no engine for {model} @ {shape}: failed")
        if shape in self.missing or model in self.missing:
            return SimpleNamespace(path=None, kind=None, reason=f"no engine for {model} @ {shape}")
        if shape in self.static:
            return SimpleNamespace(path=f"models/{model}_{shape[1]}x{shape[0]}.engine", kind="static", reason="")
        return SimpleNamespace(path=f"models/{model}_dyn.engine", kind="dynamic", reason="")


@pytest.fixture
def engines(monkeypatch):
    fake = _Engines(static={FACADE_WH})
    monkeypatch.setattr(F, "_engine_for", fake)
    return fake


# ------------------------------------------------------------------------------------------------- the rule
def test_the_facade_zone_gives_the_measured_best(engines):
    """Not measured: scale 1.08 of the zone -> 1920 x 1056 (height x width), the facade's best (91.7 %)."""
    p = fit_input(*FACADE, rotation=0, model=L, timing=LAPTOP_SEED)
    assert p.shape == (1056, 1920) and p.hw == (1920, 1056) and p.label == "1920 x 1056"
    assert p.scale == pytest.approx(1.084, abs=0.001) and p.fill > 0.98
    assert p.dancer_px is None and p.limit == ""
    assert p.est_frame_ms == pytest.approx(31.9, abs=0.05)            # the laptop's own figure, seeded
    assert "seeded" in p.why and "not measured yet" in p.why
    assert engines.calls == [(L, (1056, 1920))]                        # engine_for gets (width, height)
    assert p.served and p.engine.kind == "static"
    assert "dynamic engine" not in p.why                               # its static engine: no dynamic cost


@pytest.mark.parametrize("timing", [LAPTOP_SEED, MGR_RAN_BENCH], ids=["laptop", "bench"])
@pytest.mark.parametrize("model", [L, X])
def test_the_dancer_height_is_a_floor_not_a_target(engines, model, timing):
    """#t-070 fitfix (Thomas's measures, fit1: 1920 x 1056 is the best even where she is 133 px): the facade's zone,
    not measured and measured at 100-133 px, proposes 1920 x 1056 -- never a smaller input (1536 x 832 before)."""
    for d in (None, 100.0, 108.0, 112.0, 116.0, 117.0, 125.0, 133.0, 250.0):
        p = fit_input(*FACADE, rotation=0, dancer_h_zone=d, model=model, timing=timing)
        assert p.label == "1920 x 1056", (d, p.label, p.why)
        assert p.scale == pytest.approx(1.084, abs=0.001)
        # her height at the network: at least the floor, as far as the profile's 1920 lets the zone grow
        assert p.dancer_px is None if d is None else p.dancer_px >= min(F.FLOOR_PX, d * p.scale) - 0.5
        assert p.dancer_px is None or d < 108 or p.dancer_px >= F.FLOOR_PX - 0.5
        text, state, use = zone_line(p, running_hw=(1920, 1056), in_run=False)
        assert state == "runs" and not use and text.endswith("- it runs now")
    assert "1536 x 832" not in {fit_input(*FACADE, rotation=0, dancer_h_zone=d, model=L, timing=LAPTOP_SEED).label
                                for d in range(60, 300, 4)}


def test_a_small_dancer_raises_the_scale_to_the_floor_and_never_over_1_2(engines):
    p = fit_input(800, 900, rotation=0, dancer_h_zone=100.0, model=L, timing=LAPTOP_SEED)
    assert p.label == "1056 x 960" and p.dancer_px == pytest.approx(117.3, abs=0.5) and p.limit == ""
    assert "raised to keep her at ~117 px or more" in p.why
    p = fit_input(800, 900, rotation=0, dancer_h_zone=90.0, model=L, timing=LAPTOP_SEED)
    assert p.scale == pytest.approx(1.2, abs=0.01) and p.limit == "scale" and "held at scale 1.20" in p.why
    for d in (60, 80, 100, 120, 150, 200, 260):          # never under the facade's scale 1.08 (no machine cap here)
        p = fit_input(800, 900, rotation=0, dancer_h_zone=d, model=L, timing=LAPTOP_SEED)
        assert 1.08 - 1e-6 <= p.scale <= 1.2 + 0.04 and p.dancer_px >= min(117.0, d * 1.2) - 1e-6


def test_a_quarter_turn_swaps_the_sides(engines):
    a = fit_input(*FACADE, rotation=0, model=L, timing=LAPTOP_SEED)
    b = fit_input(FACADE[1], FACADE[0], rotation=90, model=L, timing=LAPTOP_SEED)
    c = fit_input(FACADE[1], FACADE[0], rotation=270, model=L, timing=LAPTOP_SEED)
    assert a.shape == b.shape == c.shape and "turned 90" in b.why
    assert fit_input(*FACADE, rotation=180, model=L, timing=LAPTOP_SEED).shape == a.shape


def test_two_other_zone_shapes(engines):
    """A wide wall: its long side caps at the profile's 1920; a small zone with a tall dancer: down to her 117 px."""
    wide = fit_input(1800, 700, rotation=0, dancer_h_zone=90.0, model=L, timing=LAPTOP_SEED)
    assert wide.label == "768 x 1920" and wide.limit == "profile"
    assert wide.scale == pytest.approx(1.067, abs=0.001) and wide.dancer_px == pytest.approx(96, abs=1)
    assert "the largest input the engine takes" in wide.why and "the dancer stays small" in wide.why
    small = fit_input(900, 800, rotation=0, dancer_h_zone=160.0, model=L, timing=LAPTOP_SEED)
    assert small.label == "864 x 992" and small.dancer_px == pytest.approx(172.8, abs=1)    # a tall dancer: 1.08
    assert small.limit == "" and "keeps her over ~117 px" in small.why


def test_shapes_are_multiples_of_32_inside_the_profile_and_the_scale_bounds(engines):
    for zw in (300, 640, 965, 1260, 1800, 2400):
        for zh in (300, 700, 1080, 1771, 2400):
            for d in (None, 50.0, 117.0, 300.0):
                p = fit_input(zw, zh, rotation=0, dancer_h_zone=d, model=L, timing=LAPTOP_SEED)
                w, h = p.shape
                assert w % 32 == 0 and h % 32 == 0
                assert SIDE_RANGE[0] <= w <= SIDE_RANGE[1] and SIDE_RANGE[0] <= h <= SIDE_RANGE[1]
                assert p.scale == pytest.approx(min(w / zw, h / zh))
                if p.limit != "profile":                 # only the profile's 640 / 1920 can move it out
                    assert SCALE_RANGE[0] - 1e-6 <= p.scale <= SCALE_RANGE[1] + 0.04
                assert 0 < p.fill <= 1.0
                assert p.est_frame_ms <= FRAME_TARGET_MS + 1e-6


def test_the_scale_bounds_hold_a_wrong_measure(engines):
    big = fit_input(*FACADE, rotation=0, dancer_h_zone=250.0, model=L, timing=LAPTOP_SEED)
    assert big.label == "1920 x 1056" and big.limit == ""            # a tall dancer never shrinks the input
    assert big.dancer_px == pytest.approx(271, abs=1)
    tiny_dancer = fit_input(800, 900, rotation=0, dancer_h_zone=40.0, model=L, timing=LAPTOP_SEED)
    assert tiny_dancer.scale <= SCALE_RANGE[1] + 0.04 and "held at scale 1.20" in tiny_dancer.why
    assert "the dancer stays small" in tiny_dancer.why


def test_the_machine_caps_it_under_55_ms(engines):
    """x on a large zone on the laptop: 1920 x 1728 would cost ~84 ms a frame -- lowered until under 55 ms."""
    p = fit_input(1700, 1900, rotation=0, model=X, timing=LAPTOP_SEED)
    assert p.limit == "machine" and p.est_frame_ms <= FRAME_TARGET_MS
    assert p.label == "1504 x 1344" and p.scale >= SCALE_RANGE[0]      # its dynamic engine's +6 % counted
    assert "lowered to fit this machine" in p.why
    p_l = fit_input(1700, 1900, rotation=0, model=L, timing=LAPTOP_SEED)
    assert p_l.limit == "machine" and p_l.label == "1920 x 1696"     # l on the dynamic engine: +6 % -> 1696
    assert p_l.est_frame_ms == pytest.approx(54.3, abs=0.1)
    measured = fit_input(1700, 1900, rotation=0, dancer_h_zone=100.0, model=X, timing=LAPTOP_SEED)
    assert measured.dancer_px < 117 and "the most this machine carries" in zone_line(
        measured, running_hw=(1280, 1280), in_run=False)[0]


def test_over_the_target_at_0_7_only_the_15_fps_floor_goes_lower(engines):
    slow = TimingTable("slow box", ((L, 1.0, 50.0),))             # 50 ms per Mpx
    p = fit_input(*FACADE, rotation=0, model=L, timing=slow)       # 0.7 -> ~0.86 Mpx -> 43 ms: under 55
    assert p.limit == "machine" and p.est_frame_ms <= FRAME_TARGET_MS
    slower = TimingTable("slower box", ((L, 1.0, 70.0),))          # 0.7 -> ~60 ms: over 55, under the floor
    p = fit_input(*FACADE, rotation=0, model=L, timing=slower)
    assert p.limit == "floor" and FRAME_TARGET_MS < p.est_frame_ms <= FRAME_FLOOR_MS
    assert p.scale == pytest.approx(0.7, abs=0.02) and "lowered to keep 15 fps" not in p.why
    slowest = TimingTable("slowest box", ((L, 1.0, 100.0),))       # 0.7 -> ~86 ms: lowered to the floor
    p = fit_input(*FACADE, rotation=0, model=L, timing=slowest)
    assert p.limit == "floor" and p.est_frame_ms <= FRAME_FLOOR_MS and p.scale < 0.7
    assert "lowered to keep 15 fps" in p.why
    hopeless = TimingTable("hopeless", ((L, 0.1, 100.0),))
    p = fit_input(*FACADE, rotation=0, model=L, timing=hopeless)
    assert p.est_frame_ms > FRAME_FLOOR_MS and "cannot keep 15 fps" in p.why


def test_no_timing_table_no_cap(engines):
    p = fit_input(*FACADE, rotation=0, model=L, timing=None)
    assert p.est_frame_ms is None and "no timing table" in p.why and p.label == "1920 x 1056"
    assert ", a frame about" not in zone_line(p, running_hw=(1536, 1536), in_run=False)[0]


def test_an_empty_zone_is_refused(engines):
    with pytest.raises(ValueError):
        fit_input(0, 1771, rotation=0, model=L, timing=LAPTOP_SEED)


def test_engine_for_unavailable_is_no_engine_not_a_failure(monkeypatch):
    def boom(model, shape):
        raise ImportError("cannot import name 'engine_for'")
    monkeypatch.setattr(F, "_engine_for", boom)
    p = fit_input(*FACADE, rotation=0, model=L, timing=LAPTOP_SEED)
    assert not p.served and p.engine.path is None and "ImportError" in p.engine.reason


# ------------------------------------------------------------------------------------------------- timing
def test_timing_lines():
    assert LAPTOP_SEED.seeded and LAPTOP_SEED.line(L) == (0.0, pytest.approx(31.9 / 2.02752))   # one point: proportional
    assert LAPTOP_SEED.ms(X, 1920 * 1056 / 1e6) == pytest.approx(51.5)
    icpt, slope = MGR_RAN_BENCH.line(L)                                # least squares through six points
    assert 5.0 < icpt < 8.0 and 3.5 < slope < 5.0
    assert MGR_RAN_BENCH.ms(L, 2.03) == pytest.approx(14.9, abs=0.5)
    assert LAPTOP_SEED.line("yolo11m-pose") == LAPTOP_SEED.line(X)     # not timed: the heaviest model's line
    assert not LAPTOP_SEED.timed("yolo11m-pose")
    neg = TimingTable("t", ((L, 1.0, 5.0), (L, 2.0, 15.0)))            # a negative time at 0: proportional
    assert neg.line(L)[0] == 0.0
    assert TimingTable("empty", ()).ms(L, 2.0) is None


def test_the_machine_table(tmp_path):
    assert machine_timing(str(tmp_path), "tango-laptop") is LAPTOP_SEED
    assert machine_timing(str(tmp_path), "mgr-ran") is MGR_RAN_BENCH
    (tmp_path / "frame_timing.json").write_text(json.dumps(
        {"machine": "laptop 04/12", "what": "frame p95", "points": [[L, 1.78, 29.0], [L, 2.03, 31.5]]}))
    own = machine_timing(str(tmp_path), "mgr-ran")
    assert own.machine == "laptop 04/12" and not own.seeded and own.ms(L, 2.03) == pytest.approx(31.5)
    (tmp_path / "frame_timing.json").write_text("{not json")
    assert machine_timing(str(tmp_path), "x") is LAPTOP_SEED
    (tmp_path / "frame_timing.json").write_text(json.dumps({"points": [[L, 0, 3]]}))
    assert load_timing(str(tmp_path / "frame_timing.json")) is None


# ------------------------------------------------------------------------------------------------- the words
def test_the_zone_line_in_each_state(engines):
    p = fit_input(*FACADE, rotation=0, dancer_h_zone=108.0, model=L, timing=LAPTOP_SEED)
    text, state, use = zone_line(p, running_hw=(1536, 1536), in_run=False)
    assert text == ("Network input 1920 x 1056 fits your zone: dancers about 117 px, a frame about 32 ms - "
                    "press 'Use it'") and state == "use" and use
    text, state, use = zone_line(p, running_hw=(1536, 1536), in_run=True)
    # #t-083: in RUN too, a button to press, its cost said (was « after the show, in STANDBY », hidden)
    assert text == ("Network input 1920 x 1056 fits your zone: dancers about 117 px, a frame about 32 ms - "
                    "'Use it' switches now: a few s without tracking") and state == "use_run" and use
    text, state, use = zone_line(p, running_hw=(1920, 1056), in_run=False)
    assert text.endswith("- it runs now") and state == "runs" and not use
    assert zone_line(None, running_hw=(1536, 1536), in_run=False) == ("", "none", False)
    unmeasured = fit_input(*FACADE, rotation=0, model=L, timing=LAPTOP_SEED)
    assert "dancers not measured yet (A DANCER, 10 s on 2 Calibrate)" in zone_line(
        unmeasured, running_hw=(1536, 1536), in_run=False)[0]


def test_the_zone_line_without_an_engine(monkeypatch):
    monkeypatch.setattr(F, "_engine_for", _Engines(missing={(1056, 1920)}))
    p = fit_input(*FACADE, rotation=0, dancer_h_zone=108.0, model=L, timing=LAPTOP_SEED)
    assert not p.served
    text, state, use = zone_line(p, running_hw=(1536, 1536), in_run=False)
    assert state == "no_engine" and not use                            # nothing to press
    assert text == ("Network input 1920 x 1056 would fit your zone: dancers about 117 px, a frame about 34 ms - "
                    "no engine for 1920 x 1056 on this laptop - the app keeps 1536")
    text, state, use = zone_line(p, running_hw=(1536, 1536), in_run=True)
    assert state == "no_engine" and not use
    assert text == ("Network input 1920 x 1056 would fit your zone - no engine for 1920 x 1056 on this laptop - "
                    "the app keeps 1536")
    for in_run in (False, True):                                       # never a build, never a button
        assert "build" not in zone_line(p, running_hw=(1536, 1536), in_run=in_run)[0]


def test_the_zone_line_when_its_engine_could_not_load(monkeypatch):
    monkeypatch.setattr(F, "_engine_for", _Engines(failed={(992, 1920)}))
    p = fit_input(900, 1771, rotation=0, model=L, timing=LAPTOP_SEED)
    assert p.label == "1920 x 992" and not p.served and F.engine_failed(p.engine)
    for in_run in (False, True):
        text, state, use = zone_line(p, running_hw=(1920, 1056), in_run=in_run)
        assert (text, state, use) == ("The fitted input 1920 x 992 could not load on this laptop: the app keeps "
                                      "1920 x 1056", "no_engine", False)


def test_the_tip_for_the_band_and_the_readiness_row(engines):
    p = fit_input(*FACADE, rotation=0, model=L, timing=LAPTOP_SEED)
    sq = 1280 / 1771                                                  # the 1280 square on that zone
    assert fitted_tip(p, running_scale=sq, net_px=78.0, in_run=False) == \
        "1920 x 1056 fits your zone (~117 px): 'Use it' under the zone (1 Rig)"
    assert fitted_tip(p, running_scale=sq, net_px=78.0, in_run=True) == \
        "1920 x 1056 fits your zone (~117 px): 'Use it' under the zone (1 Rig) - a few s without tracking"
    assert fitted_tip(p, running_scale=p.scale, net_px=105.0, in_run=False) == ""     # it runs: nothing larger
    assert fitted_tip(p, running_scale=sq, net_px=78.0, in_run=False, smaller=True) == ""
    big = fit_input(*FACADE, rotation=0, dancer_h_zone=250.0, model=L, timing=LAPTOP_SEED)
    assert fitted_tip(big, running_scale=1.084, net_px=271.0, in_run=False, smaller=True) == ""   # never smaller
    assert fitted_tip(None, running_scale=sq, net_px=78.0, in_run=False) == ""


def test_the_offer_is_the_zone_line_s_size_or_none(engines, monkeypatch):
    """#t-093: the « net input » row names a size only while « Use it » can be pressed, and that size."""
    from core.fit_input import fitted_offer
    p = fit_input(*FACADE, rotation=0, model=L, timing=LAPTOP_SEED)
    for in_run, tail in ((False, ""), (True, " - a few s without tracking")):
        text, _state, use = zone_line(p, running_hw=(1280, 1280), in_run=in_run)
        offer = fitted_offer(p, running_hw=(1280, 1280), in_run=in_run)
        assert use and p.label in text and offer == f"{p.label} fits your zone: 'Use it' under the zone (1 Rig){tail}"
    assert fitted_offer(p, running_hw=p.hw, in_run=False) == ""                       # it runs already
    assert fitted_offer(None, running_hw=(1280, 1280), in_run=False) == ""            # no zone
    monkeypatch.setattr(F, "_engine_for", _Engines(missing={L}))
    p = fit_input(*FACADE, rotation=0, model=L, timing=LAPTOP_SEED)
    assert fitted_offer(p, running_hw=(1280, 1280), in_run=False) == ""               # nothing to press


def test_the_tip_without_an_engine_names_no_build_during_the_show(monkeypatch):
    monkeypatch.setattr(F, "_engine_for", _Engines(missing={L}))
    p = fit_input(*FACADE, rotation=0, model=L, timing=LAPTOP_SEED)
    sq = 1280 / 1771
    assert fitted_tip(p, running_scale=sq, net_px=78.0, in_run=True) == ""
    assert fitted_tip(p, running_scale=sq, net_px=78.0, in_run=False) == ""       # nothing to press: the ROI tip


def test_fitted_shapes_for_the_swipe(engines):
    props = {L: fit_input(*FACADE, rotation=0, model=L, timing=LAPTOP_SEED), X: None}
    assert fitted_shapes(props) == {L: (1920, 1056)}


# ------------------------------------------------------------------------------------------------- fitfix nits
def test_the_frame_estimate_counts_the_dynamic_engine(monkeypatch):
    """An input only the dynamic engine runs costs more than the static engines the tables were timed on: +6 % on
    the laptop's stack, +12 % on the bench's (fit1); a static engine's input keeps its own figure."""
    monkeypatch.setattr(F, "_engine_for", _Engines())                 # 1920 x 1056 on the dynamic engine here
    p = fit_input(*FACADE, rotation=0, model=L, timing=LAPTOP_SEED)
    assert p.est_frame_ms == pytest.approx(31.9 * 1.06, abs=0.05) and "+6 % for the dynamic engine" in p.why
    b = fit_input(*FACADE, rotation=0, model=L, timing=MGR_RAN_BENCH)
    assert b.est_frame_ms == pytest.approx(MGR_RAN_BENCH.ms(L, 1920 * 1056 / 1e6) * 1.12, abs=0.05)
    monkeypatch.setattr(F, "_engine_for", _Engines(static={FACADE_WH}))
    assert fit_input(*FACADE, rotation=0, model=L, timing=LAPTOP_SEED).est_frame_ms == pytest.approx(31.9)
    # x on a zone a little wider than the facade: 51.5 ms scaled and +6 % crosses 55 -- the cap lowers it
    monkeypatch.setattr(F, "_engine_for", _Engines())
    x = fit_input(1000, 1771, rotation=0, model=X, timing=LAPTOP_SEED)
    assert x.limit == "machine" and x.est_frame_ms <= FRAME_TARGET_MS


def test_a_timing_file_may_carry_its_dynamic_cost(tmp_path):
    (tmp_path / "frame_timing.json").write_text(json.dumps(
        {"machine": "laptop 04/12", "dynamic_cost": 1.05, "points": [[L, 2.03, 31.5]]}))
    assert load_timing(str(tmp_path / "frame_timing.json")).dynamic_cost == 1.05
    (tmp_path / "frame_timing.json").write_text(json.dumps({"points": [[L, 2.03, 31.5]]}))
    assert load_timing(str(tmp_path / "frame_timing.json")).dynamic_cost == F.DYNAMIC_COST == 1.06
    assert LAPTOP_SEED.dynamic_cost == 1.06 and MGR_RAN_BENCH.dynamic_cost == 1.12


def test_engines_are_found_through_the_given_models_folder(engines):
    fit_input(*FACADE, rotation=0, model=L, timing=LAPTOP_SEED, models_dir="/the/manager/models")
    assert engines.dirs and set(engines.dirs) == {"/the/manager/models"}
    assert F.engine_choice(L, (1056, 1920), models_dir="/m").path and engines.dirs[-1] == "/m"
