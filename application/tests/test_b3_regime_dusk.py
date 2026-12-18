"""B3 · regime « dusk fade » (audit 2026-11 §3, regime-dusk-light-drift.md), as TODAY's behaviour.

Plan Cordée discipline: these tests state what the shipped chain does now; the Phase C commit that changes
it flips the expectation in the same commit. Harness: ``regime_harness.py``.

Light: IR constant (two hot spots), daylight 70 % of the wall light at Calibrate (a vertical gradient),
gone in 5 s: a fast change against the plate as captured. A static false person (a person-shaped stain,
YOLO box every other frame, 10 keypoints) probes the ghost veto; cap 3.

Today differs from the audit: the clip-aware comparison (F1) never flags this plate « stale » (the audit:
stale by 0.72x as a step, veto and hold off). Instead its threshold climbs with the light change, the
plate stays « valid » and sees less: the ghost stays vetoed, and so, for seconds, does a real dancer
entering after the fade.
"""
import cv2
import numpy as np
import pytest

pytest.importorskip("torch")  # the pipeline pulls in torch/ultralytics
from regime_harness import PH, chain, make_det, make_proc, path, plate_from, score, step, sway  # noqa: E402

H = PH
FW, FH = 1280, 720
E = 60
GHOST = (1050, 250)


class DuskScene:
    """Wall = K x R x (IR + daylight x day); a body is a brighter reflectance under the same light."""

    w, h = FW, FH

    def __init__(self, seed=0, day_frac=0.7):
        rng = np.random.default_rng(seed)
        f = cv2.GaussianBlur(rng.normal(0, 1, (FH, FW)).astype(np.float32), (0, 0), 40)
        R = 1.0 + 0.15 * f / f.std()
        cv2.ellipse(R, GHOST, (int(0.2 * H), int(0.5 * H)), 0, 0, 360, 1.5, -1)
        yy, xx = np.mgrid[0:FH, 0:FW].astype(np.float32)
        e = (0.25 + np.exp(-(((xx - 400) / 260) ** 2 + ((yy - 360) / 220) ** 2))
             + np.exp(-(((xx - 880) / 260) ** 2 + ((yy - 360) / 220) ** 2)))
        self.ir = (1 - day_frac) * e / np.median(e)
        d = 1.25 - 0.5 * yy / FH
        self.day = day_frac * d / np.median(d)
        self.R = R
        self.K = 60.0 / float(np.median(R * (self.ir + self.day)))
        self.noise = [rng.normal(0, 2.0, (FH, FW)).astype(np.float32) for _ in range(8)]
        self.i = 0

    def render(self, bodies, light=1.0):
        R = self.R.copy()
        for (x, y, ph) in bodies:
            cv2.ellipse(R, (int(x), int(y)), (int(0.2 * ph), int(0.5 * ph)), 0, 0, 360, 2.2, -1)
        img = self.K * R * (self.ir + self.day * light) + self.noise[self.i % 8]
        self.i += 1
        return np.clip(img, 0, 255).astype(np.uint8)


def _show(fade):
    """a on the wall from 3 s; daylight gone between 6 and 11 s (``fade``); c enters from the right at 13 s."""
    d = {"a": sway(350, 400, H, start=E),
         "c": chain(path([(E + 200, 1270, 500), (E + 240, 900, 500)], H), sway(900, 500, H, start=E + 241))}
    day = (lambda i: float(np.interp(i, [E + 60, E + 160], [1.0, 0.0]))) if fade else (lambda i: 1.0)
    sc = DuskScene()
    p = make_proc(max_dancers=3, plate=plate_from(sc))
    rng = np.random.default_rng(0)
    gts, outs = [], []
    for i in range(E + 400):
        g = {n: f(i) for n, f in d.items() if f(i) is not None}
        dets = [make_det(*g[n], rng) for n in g]
        if i % 2 == 0:
            dets.append(make_det(*GHOST, H, rng, conf=0.5, n_visible=10, jitter=0.003))
        outs.append(step(p, dets, sc.render(list(g.values()), light=day(i)), i, FW, FH))
        gts.append(g)
    ghost_points = sum(1 for o in outs for _sid, x, y, _st in o if np.hypot(x - GHOST[0], y - GHOST[1]) < 0.5 * H)
    return p, score(gts, outs)["per_dancer"], ghost_points


@pytest.fixture(scope="module")
def steady():
    return _show(fade=False)


@pytest.fixture(scope="module")
def faded():
    return _show(fade=True)


def test_steady_light_ghost_vetoed_newcomer_on_time(steady):
    p, s, ghost_points = steady
    assert ghost_points == 0
    assert s["c"]["first_point_after_s"] <= 1.0 and s["c"]["coverage"] > 0.9
    assert p._fg_detector.last_thr < 10.0


def test_fast_fade_plate_never_stale_but_its_threshold_climbs(faded):
    p, _s, _g = faded
    assert p.last_fg is not None and p.last_fg.valid
    assert not p._fg_detector.stale_latched
    assert p._fg_detector.last_thr > 25.0          # ~6 DN at Calibrate light


def test_fast_fade_ghost_still_vetoed(faded):
    _p, _s, ghost_points = faded
    assert ghost_points == 0


def test_fast_fade_newcomer_vetoed_for_seconds(faded):
    """A dancer entering after the fade gets her point ~3.85 s after appearing (0.65 s in steady light)."""
    _p, s, _g = faded
    assert 2.5 <= s["c"]["first_point_after_s"] <= 5.0
    assert s["c"]["coverage"] < 0.8
    assert s["a"]["coverage"] > 0.9                # continuation on her own track is exempt
