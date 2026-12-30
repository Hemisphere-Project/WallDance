"""B2 ③: the pre-label helper (sure box + foreground) and its contact sheets, on synthetic frames."""
import json
import sys
from pathlib import Path

import numpy as np
import pytest

cv2 = pytest.importorskip("cv2")
sys.path.insert(0, str(Path(__file__).resolve().parent))
import prelabel as pl  # noqa: E402
import score_emitted as se  # noqa: E402

W, HH, DS, BODY = 400, 600, 4, 120.0
WALL_DN = 40


def frame_with(bodies, level=1.0):
    """A dark wall with bright rectangles for bodies, every pixel scaled by ``level`` (a gain step)."""
    g = np.full((HH, W), WALL_DN, np.float32)
    for x, y in bodies:
        g[int(y - BODY / 2):int(y + BODY / 2), int(x - 20):int(x + 20)] = 200
    return np.clip(g * level, 0, 255).astype(np.uint8)


def plate():
    return np.full((HH // DS, W // DS), WALL_DN, np.float32), 1.0


def box(x, y, conf):
    return (x - 20, y - BODY / 2, x + 20, y + BODY / 2, conf)


def test_sure_on_foreground_kept_unsure_and_bare_wall_dropped():
    g = frame_with([(100, 300), (300, 300)])
    p, s = plate()
    m = pl.foreground(g, p, s, DS)
    assert m[300, 100] and m[300, 300] and not m[100, 200]
    pts = pl.sure_points([box(100, 300, 0.8),          # sure, on her: kept
                          box(300, 300, 0.4),          # on her but unsure: dropped
                          box(200, 100, 0.95)], m)     # sure on the bare wall (a ghost): dropped
    assert pts == [(100.0, 300.0)]


def test_a_gain_step_between_plate_and_take_is_no_foreground():
    p, s = plate()
    m = pl.foreground(frame_with([(100, 300)], level=1.5), p, s, DS)
    assert not m[100, 300] and m[300, 100]


def test_names_follow_the_nearest_label_and_new_dancers_get_new_names():
    nm = pl.Namer(link=BODY)
    assert nm([(100, 300), (300, 300)]) == ["A", "B"]
    assert nm([(310, 320), (110, 310)]) == ["B", "A"]           # order of the boxes does not matter
    assert nm([(110, 310), (310, 320), (200, 550)]) == ["A", "B", "C"]
    assert nm([(200, 50)]) == ["D"]                              # too far from everyone: a new name
    assert pl._name(25) == "Z" and pl._name(26) == "AA"


def test_prelabel_writes_labels_score_emitted_reads():
    p, s = plate()
    track = {f: [(100 + f, 300), (300, 300 + f)] for f in range(0, 40, 10)}
    frames = [(f, frame_with(b)) for f, b in track.items()]

    def detect(f, gray):
        return [box(x, y, 0.9) for x, y in track[f]] + [box(200, 80, 0.99)]   # + a ghost on the bare wall

    wall = [(0, 150), (W, 150), (W, HH), (0, HH)]
    kept = []
    lab = pl.prelabel(frames, detect, p, s, DS, BODY, n=2, wall=wall, stem="synth", keep=kept)
    assert lab.meta == {"take": "synth", "h": "120", "n": 2, "source": "prelabel"}
    assert sorted(lab.frames) == [0, 10, 20, 30]
    assert [(lb.dancer, lb.x, lb.y, lb.wall) for lb in lab.frames[30]] == [("A", 130.0, 300.0, True),
                                                                          ("B", 300.0, 330.0, True)]
    assert len(kept) == 4


def test_off_the_wall_label(tmp_path):
    p, s = plate()
    lab = pl.prelabel([(0, frame_with([(100, 100)]))], lambda f, g: [box(100, 100, 0.9)], p, s, DS, BODY,
                      wall=[(0, 150), (W, 150), (W, HH), (0, HH)])
    assert [lb.wall for lb in lab.frames[0]] == [False]


def test_contact_sheets_tile_every_labelled_frame(tmp_path):
    p, s = plate()
    frames = [(f, frame_with([(100, 300)])) for f in range(0, 300, 10)]
    kept = []
    lab = pl.prelabel(frames, lambda f, g: [box(100, 300, 0.9)], p, s, DS, BODY, stem="t", keep=kept)
    se.write_labels(tmp_path / "t.labels.csv", lab)
    paths = pl.write_sheets(tmp_path, "t", kept, BODY, cols=6, rows=4, tile_w=100)
    assert [x.name for x in paths] == ["contact_t_00.png", "contact_t_01.png"]
    img = cv2.imread(str(paths[0]))
    assert img.shape == (4 * 150, 6 * 100, 3)
    assert cv2.imread(str(paths[1])).shape == (150, 6 * 100, 3)           # 30 frames: 24 + 6
    idx = json.loads(paths[1].with_suffix(".json").read_text())
    assert idx == {"labels": "t.labels.csv", "frames": [240, 250, 260, 270, 280, 290]}
    # the round trip: the pre-label scores against a stream that puts a point on her
    back = se.read_labels(tmp_path / "t.labels.csv")
    stream = [se.Emit(f, f / 30.0, [se.Point(1, 100.0, 300.0, "live")]) for f in range(300)]
    assert se.score_take(back, stream)["own_point"] == 1.0


def test_cli_with_a_timeline_and_a_video(tmp_path):
    vid = tmp_path / "take.avi"
    wr = cv2.VideoWriter(str(vid), cv2.VideoWriter_fourcc(*"MJPG"), 30, (W, HH))
    if not wr.isOpened():
        pytest.skip("no MJPG writer in this OpenCV")
    for f in range(20):
        wr.write(cv2.cvtColor(frame_with([(100 + f, 300)]), cv2.COLOR_GRAY2BGR))
    wr.release()
    tl = tmp_path / "take.ship.jsonl"
    tl.write_text("".join(json.dumps({"frame": f, "low": [[80 + f, 240, 120 + f, 360, 0.9, 17]]}) + "\n"
                          for f in range(20)))
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
    from core.foreground import CleanPlate
    pp = CleanPlate(plate=np.full((HH // DS, W // DS), WALL_DN, np.float32), sigma=1.0, frame_size=(W, HH), ds=DS)
    pp.save(tmp_path / "plate.npz")
    out = tmp_path / "out"
    assert pl.main([str(vid), "--plate", str(tmp_path / "plate.npz"), "--h", str(BODY), "--n", "1",
                    "--dets", str(tl), "--every", "5", "--out", str(out)]) == 0
    lab = se.read_labels(out / "take.labels.csv")
    assert sorted(lab.frames) == [0, 5, 10, 15] and [lb.x for lb in lab.frames[15]] == [115.0]
    assert (out / "contact_take_00.png").exists()
