"""#t-070 F2b: the live band and the readiness « dancer size » row name the input fitted to the zone (worded by
``core.fit_input.fitted_tip``) instead of a larger square; without a proposal (no zone) they name the ROI and a larger
square, never a rectangle (#t-093).  CPU only."""
import numpy as np

from core.dancer_step import DancerBand, observe
from core.foreground import FgBlob, FgFrame
from core.ops_monitor import check_dancer_size


def _fg(r, w=1296, h=1776):
    ds = 4
    m = np.zeros((h // ds, w // ds), np.uint8)
    m[int(r[1]) // ds:int(r[3]) // ds, int(r[0]) // ds:int(r[2]) // ds] = 1
    area = float((r[2] - r[0]) * (r[3] - r[1]))
    return FgFrame(m, 0.0, 0.0, ds, blobs=[FgBlob(x=(r[0] + r[2]) / 2, y=(r[1] + r[3]) / 2, area=area, mass=area,
                                                   bbox=tuple(float(v) for v in r))])


def test_the_band_names_the_fitted_input():
    band = DancerBand()
    r = (200.0, 300.0, 240.0, 404.0)                  # 104 px in the zone
    for i in range(60):
        band.feed(i * 0.05, observe([(*r, 0.4)], _fg(r), conf=0.15, lb_scale=1280 / 1771))
    tip = "1920 x 1056 fits your zone (~113 px): 'Use it' under the zone (1 Rig, STANDBY)"
    st = band.state(where="1280", larger="Image Size 1536 gives ~90 px", fitted=tip)
    assert st.state == "warn" and st.text == f"dancer ~75 px at 1280: too small for this input - {tip}"
    st = band.state(where="1280", fitted="")          # a proposal that is no larger: the ROI alone
    assert st.text.endswith("too small for this input - narrow the ROI to the dancers' area")
    st = band.state(where="1280", larger="Image Size 1536 gives ~90 px")     # no proposal: a larger square
    assert "use the larger one (Image Size 1536" in st.text
    big = DancerBand()
    for i in range(60):
        big.feed(i * 0.05, observe([(*r, 0.4)], _fg(r), conf=0.15, lb_scale=2.2))
    assert big.state(fitted_smaller="1248 x 704 fits your zone (~150 px): 'Use it' under the zone (1 Rig, "
                                    "STANDBY)").text.endswith("large - 1248 x 704 fits your zone (~150 px): 'Use it' "
                                                              "under the zone (1 Rig, STANDBY)")
    assert big.state().text.endswith("large - a smaller input would do")


def test_the_readiness_row_names_the_fitted_input():
    now = 1e6
    tip = "1920 x 1056 fits your zone (~113 px): 'Use it' under the zone (1 Rig, STANDBY)"
    r = check_dancer_size(measured=(104.0, 200, now), lb_scale=1280 / 1771, imgsz=1280, now=now, roi_w=965,
                          roi_h=1771, fitted=tip)
    assert r.status == "warn"
    assert r.detail == ("dancers ~104 px -> ~75 px in YOLO's input at 1280, below the ~100 px YOLO needs: "
                        f"{tip}; or narrow the ROI to the dancers' area (965x1771 now)")
    assert "yolo_shape" not in r.detail and "Image Size" not in r.detail
    r = check_dancer_size(measured=(104.0, 200, now), lb_scale=1280 / 1771, imgsz=1280, now=now, roi_w=965,
                          roi_h=1771)                    # no proposal: the ROI, a larger square, no rectangle
    assert r.detail.endswith("narrow the ROI to the dancers' area (long side 1771 -> <= 1331 px); "
                             "Image Size 1536 gives ~90 px")
