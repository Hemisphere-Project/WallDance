"""The readiness « net input » row never asks a technician alone to build an engine (29/11, review of #t-070)."""
from core.ops_monitor import check_input_shape


def test_a_missing_rectangle_engine_names_no_build_and_ends_in_nothing_to_do():
    r = check_input_shape(requested=(1920, 992), running=None, imgsz=1536,
                          fallback_reason="no engine for yolo11l-pose @ 1920x992: build the dynamic engine "
                                          "(about 5 min, at set-up only)")
    assert r.status == "warn"
    assert "build" not in r.detail.lower()
    assert "no engine for it on this laptop" in r.detail
    assert r.detail.endswith("nothing to do: the show runs on the square")


def test_another_reason_is_kept_word_for_word():
    r = check_input_shape(requested=(1920, 992), running=None, imgsz=1536,
                          fallback_reason="yolo11l-pose_dyn.engine failed to load (out of memory)")
    assert "failed to load (out of memory)" in r.detail
