"""P7 (hub walldance#t-068): the readiness row « auto swipe » tells the truth while the second model waits for
CALIBRATE.

Found by the camera pass on the show laptop (30/11, kit29 step 2): on a wall whose references were not right yet
(« other wall », before CALIBRATE), the row said the second model was still to load and told the technician to
« stay 10 s in STANDBY, then press 'Check readiness' again » -- but the swipe waits for valid references before any
load (its look says « the references are not right (other wall) »): no wait in STANDBY loads it, CALIBRATE does.  Now
the row names the swipe's own reason (``BackgroundSwipe.load_waits``: the empty-wall plate not valid, or the
references not right with the watch's status) and says there is nothing to do for it now -- it loads after CALIBRATE
on the empty wall.  « stay 10 s in STANDBY » stays where that is what is missing: references right, an alert not
confirmed yet, the plate still loading at start-up.

CPU: the looker with the fake clock of ``test_swipe_auto_resident``, the real ``ReferenceWatch`` with its check
scripted (``test_swipe_auto_stand_down``), the app's own row (``WallDanceApp._swipe_resident_row``).  The tests of
the waiting states fail on the tree before (the row said « stay 10 s in STANDBY » in every state); the others guard
what stays (they fail before only for want of ``load_waits``)."""
import dataclasses
from types import SimpleNamespace

import pytest

from test_swipe_auto_load_settle import STILL_TO_LOAD, _pressed, _project_applies, _settled
from test_swipe_auto_resident import _kinds, _setup
from test_swipe_auto_stand_down import _Plate, _with_plate
from test_swipe_auto_stand_down import ref  # noqa: F401 - the fixture

WAITS_FOR_CALIBRATE = ("the automatic swipe's second model ({}) is still to load and waits for CALIBRATE: {} - "
                       "nothing to do for it now; after CALIBRATE on the empty wall, stay 10 s in STANDBY, then "
                       "press 'Check readiness' again")
# the camera pass's state, as the row says it now (the guide quotes it)
OTHER_WALL_ROW = ("the automatic swipe's second model (x @ 1920 x 1056) is still to load and waits for CALIBRATE: "
                  "the references are not right (other wall) - nothing to do for it now; after CALIBRATE on the "
                  "empty wall, stay 10 s in STANDBY, then press 'Check readiness' again")
PLATE_ROW = ("the automatic swipe's second model (l @ 1280) is still to load and waits for CALIBRATE: the empty-wall "
             "plate is not valid - nothing to do for it now; after CALIBRATE on the empty wall, stay 10 s in "
             "STANDBY, then press 'Check readiness' again")
OTHER = "the references are not right (other wall)"


def _row(e):
    pytest.importorskip("dearpygui")
    import app as appmod
    return appmod.WallDanceApp._swipe_resident_row(SimpleNamespace(swipe_bg=e.bg))


def _detail(e):
    row = _row(e)
    assert row is not None and (row.name, row.status) == ("auto swipe", "ok"), row
    return row.detail


def _standby_ten_seconds(e):
    """STANDBY kept past the settle, looked at on the way (the looker's own clock)."""
    _pressed(e, run=False)
    for _ in range(3):
        e.bg.tick()
        e.proc.clock += 6.0
    e.bg.tick()


def _calibrated(e):
    """CALIBRATE on the empty wall: a new plate, usable, that the watch has not read yet."""
    plate = _Plate()
    e.live["v"] = dataclasses.replace(e.live["v"], plate=(2, "t"), plate_ok=True, plate_ref=plate)
    return plate


def test_on_another_wall_the_row_says_it_waits_for_calibrate_and_standby_indeed_loads_nothing(ref):
    """The camera pass's state: the references are not right (other wall).  The row names the swipe's reason, the
    one its look says, and nothing to do now; STANDBY kept well past 10 s loads nothing (what the old row asked
    for); CALIBRATE: the row is the STANDBY one again, and 10 s in STANDBY load it.  Fails before: the row said
    « stay 10 s in STANDBY » on the wrong references."""
    e = _settled(_setup(mode="off", run=False, empty=True))
    plate = _Plate()
    _with_plate(e.live, plate)
    ref.say(ref.RW.OTHER_WALL, plate, times=2)               # confirmed: the health line shows it
    _project_applies(e.bg)
    assert e.bg.tick() == "waiting"
    assert e.bg.load_waits() == OTHER
    assert e.bg.status()["last_look"]["outcome"] == f"the automatic swipe waits: {OTHER} - see the health line"
    assert _detail(e) == WAITS_FOR_CALIBRATE.format("l @ 1280", OTHER)
    _standby_ten_seconds(e)
    assert e.loader.loads == [] and e.bg.resident is None and _kinds(e, "load") == [], "STANDBY loaded it"
    assert _detail(e) == WAITS_FOR_CALIBRATE.format("l @ 1280", OTHER)
    _calibrated(e)
    assert e.bg.load_waits() is None
    assert _detail(e) == STILL_TO_LOAD.format("l @ 1280")    # now a wait in STANDBY is what is missing
    _standby_ten_seconds(e)
    assert _kinds(e, "load") == ["load"] and e.bg.resident is not None
    assert _detail(e).startswith("the automatic swipe keeps a second model loaded")


def test_the_status_quoted_is_the_watchs_own(ref):
    """Another alert (the camera moved): the row quotes its status, as the look does."""
    e = _settled(_setup(mode="off", run=False, empty=True))
    plate = _Plate()
    _with_plate(e.live, plate)
    ref.say(ref.RW.MOVED, plate, times=2)
    _project_applies(e.bg)
    e.bg.tick()
    assert _detail(e) == WAITS_FOR_CALIBRATE.format("l @ 1280", "the references are not right (moved)")


def test_a_plate_not_valid_says_it_waits_for_calibrate_too():
    """The empty-wall plate not usable (invalidated, refused for its camera, stale): the look waits on it before any
    load -- the row names it, and the STANDBY row comes back once a usable plate is taken.  Fails before: « stay
    10 s in STANDBY »."""
    e = _settled(_setup(mode="off", run=False, empty=True))
    e.live["v"] = dataclasses.replace(e.live["v"], plate_ok=False)
    e.proc.plate_pending = False
    _project_applies(e.bg)
    assert e.bg.tick() == "waiting"
    assert _detail(e) == PLATE_ROW
    _standby_ten_seconds(e)
    assert e.loader.loads == [] and e.bg.resident is None
    _calibrated(e)
    assert _detail(e) == STILL_TO_LOAD.format("l @ 1280")


def test_the_standby_row_stays_where_a_wait_in_standby_is_what_is_missing(ref):
    """References right, a first alert not confirmed yet (the look does not wait on it either), the plate still
    loading at start-up (not known yet): the row of before, word for word."""
    e = _settled(_setup(mode="off", run=False, empty=True))
    plate = _Plate()
    _with_plate(e.live, plate)
    _project_applies(e.bg)
    e.bg.tick()
    assert e.bg.load_waits() is None and _detail(e) == STILL_TO_LOAD.format("l @ 1280")    # no verdict yet
    ref.say(ref.RW.MATCHES, plate)
    assert e.bg.load_waits() is None and _detail(e) == STILL_TO_LOAD.format("l @ 1280")    # a match
    ref.say(ref.RW.OTHER_WALL, plate)                                                     # once: not confirmed
    assert not ref.watch.current(plate).alert                                             # the match still shown
    assert e.bg.load_waits() is None and _detail(e) == STILL_TO_LOAD.format("l @ 1280")
    e.live["v"] = dataclasses.replace(e.live["v"], plate_ok=False)
    e.proc.plate_pending = True                                                           # start-up: loading
    assert e.bg.load_waits() is None and _detail(e) == STILL_TO_LOAD.format("l @ 1280")


def test_a_model_loaded_before_the_alert_is_said_loaded_and_the_mode_off_says_nothing(ref):
    """Loaded, then the watch says the references are wrong: the model is still there (the row says what it holds,
    not a wait); the mode off: no row, no reason."""
    e = _settled(_setup(mode="off", run=False, empty=True))
    plate = _Plate()
    _with_plate(e.live, plate)
    _project_applies(e.bg)
    _standby_ten_seconds(e)
    assert e.bg.resident is not None
    ref.say(ref.RW.OTHER_WALL, plate, times=2)
    e.bg.tick()
    assert e.bg.resident is not None
    assert _detail(e).startswith("the automatic swipe keeps a second model loaded")
    e.bg.set_mode("off")
    assert e.bg.load_waits() is None and _row(e) is None


def test_the_row_itself():
    """``check_swipe_resident`` with the swipe's reason: the camera pass's sentence, the size measured at an earlier
    load, plain ASCII; nothing changes for a model loaded or the key off."""
    from core.ops_monitor import check_swipe_resident
    row = check_swipe_resident(swipe_auto="suggest", to_load="x @ 1920 x 1056", waits=OTHER)
    assert (row.name, row.status, row.detail) == ("auto swipe", "ok", OTHER_WALL_ROW)
    assert OTHER_WALL_ROW.isascii() and "STANDBY, then CALIBRATE" not in OTHER_WALL_ROW
    assert check_swipe_resident(swipe_auto="suggest", to_load="l @ 1280", to_load_mb=812, waits=OTHER).detail == \
        WAITS_FOR_CALIBRATE.format("l @ 1280, about 812 MB", OTHER)
    assert check_swipe_resident(swipe_auto="suggest", to_load="l @ 1280", waits=None).detail == \
        STILL_TO_LOAD.format("l @ 1280")
    assert check_swipe_resident(swipe_auto="suggest", resident="l @ 1280", waits=OTHER).detail == \
        "the automatic swipe keeps a second model loaded"
    assert check_swipe_resident(swipe_auto="off", to_load="l @ 1280", waits=OTHER) is None
    from runtime.swipe_background import PLATE_INVALID, PLATE_NOT_VALID, REFERENCES_NOT_RIGHT, REFERENCES_WRONG
    assert PLATE_NOT_VALID.startswith(f"{PLATE_INVALID} - ") and REFERENCES_WRONG.startswith(
        f"{REFERENCES_NOT_RIGHT} - ")          # the look's facts, without their instruction
