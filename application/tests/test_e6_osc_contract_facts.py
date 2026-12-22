"""E6 (#t-042): the facts of docs/OSC_CONTRACT.md that the TouchDesigner patch is built on, against the code.

Every OSC address and every dancer state the contract names exists in application/src, and everything the code
can send is in the contract, so neither side moves alone.  When one of these fails, the contract and the code
disagree: correct the one that is wrong (a change of what is sent is Thomas's to confirm).

The sender is driven for real with a recording client.  The rest is read from the source (``ast``), so the file
runs without torch: core/pipeline.py cannot be imported on CI.
"""
import ast
import functools
import pathlib
import re
from types import SimpleNamespace

import numpy as np
import pytest

from core import identity_slots
from core.config import OSC_SEND_STATE
from core.osc_output import OSCSender

APP = pathlib.Path(__file__).resolve().parents[1]
SRC = APP / "src"
CONTRACT = APP.parent / "docs" / "OSC_CONTRACT.md"

# Names the contract cites because they are NOT sent: removed, or only proposed.
NOT_SENT = {"/walldance/dancer_lagged/*", "/dancer/source"}

# The functions a [id, state, age_s] row goes through on its way to OSCSender.send_states.
STATE_ROWS = {"core/pipeline.py": ("slot_states", "sent_slot_states", "_emit"),
              "core/camera_stall.py": ("stall_states",)}
STATE_SENDERS = {("core/pipeline.py", "_emit"), ("core/pipeline.py", "osc_keepalive")}


# ---------------------------------------------------------------------------
# The code's side
# ---------------------------------------------------------------------------
@functools.lru_cache(maxsize=None)
def _trees():
    return tuple((path.relative_to(SRC).as_posix(), ast.parse(path.read_text(encoding="utf-8")))
                 for path in sorted(SRC.rglob("*.py")))


def _functions(tree):
    return [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]


def _track():
    return SimpleNamespace(track_id=1, bbox=np.array([10., 20., 30., 60.]), velocity=np.zeros(2),
                           keypoints=np.zeros((17, 2)), confidence=np.zeros(17),
                           smoothed_centroid=np.array([25., 50.]))


SENDER_CALLS = {
    "send_frame": ([_track()], 100, 200),
    "send_dancer": (_track(), 100, 200),
    "send_count": (1, [1]),
    "send_states": ([(1, "live", 0.0)],),
    "send_latency_ms": (0.0,),
    "send_clear": (),
}


def _sender_addresses():
    """What OSCSender really sends, every send_* method called once."""
    methods = {n for n in dir(OSCSender) if n.startswith("send_") and callable(getattr(OSCSender, n))}
    assert methods == set(SENDER_CALLS), "a send_* method came or went: update SENDER_CALLS"
    seen = []
    sender = OSCSender("127.0.0.1", 9)
    sender.enabled = True
    sender.client = SimpleNamespace(send_message=lambda address, args: seen.append(address))
    for name, args in SENDER_CALLS.items():
        getattr(sender, name)(*args)
    return set(seen)


def _literal_addresses():
    """Every whole-string OSC address written in application/src (text, or raw datagram bytes), so an address
    sent past OSCSender is found too.  Docstrings and comments never match: the string must BE the address."""
    found = set()
    for _name, tree in _trees():
        for node in ast.walk(tree):
            if not isinstance(node, ast.Constant):
                continue
            text = node.value
            if isinstance(text, bytes):                      # an OSC datagram: the address, NUL-padded
                text = text.split(b"\0", 1)[0].decode("ascii", "replace")
            if isinstance(text, str) and re.fullmatch(r"/walldance(/\w+)+", text):
                found.add(text)
    return found


def _code_addresses():
    sent = _sender_addresses()
    # "/walldance/dancer" is send_dancer's prefix, not an address: the messages are the names under it.
    literals = _literal_addresses()
    return sent | {a for a in literals if not any(s.startswith(a + "/") for s in sent)}


def _code_states():
    """The slot states, plus the ones written into a state row after the slots (``follow``, a stall's
    ``coasting``)."""
    states = {v for k, v in vars(identity_slots).items() if k.startswith("STATE_")}
    trees = dict(_trees())
    for name, functions in STATE_ROWS.items():
        found = {f.name: f for f in _functions(trees[name]) if f.name in functions}
        assert set(found) == set(functions), f"{name}: a function of STATE_ROWS is gone, update the list"
        for func in found.values():
            for row in ast.walk(func):
                if isinstance(row, ast.Tuple) and len(row.elts) == 3:
                    states |= {n.value for n in ast.walk(row.elts[1])
                               if isinstance(n, ast.Constant) and isinstance(n.value, str)}
    return states


# ---------------------------------------------------------------------------
# The contract's side
# ---------------------------------------------------------------------------
@pytest.fixture(scope="module")
def contract():
    return CONTRACT.read_text(encoding="utf-8")


def _heading_addresses(text):
    return re.findall(r"^#{3,4} .*?`(/walldance(?:/\w+)+)`", text, re.M)


def _cited_addresses(text):
    """Every address of the prose: whole ones and `/walldance/x/*` families, and the short forms in backticks
    (`/centroid`, `/dancer/state`)."""
    whole = set(re.findall(r"/walldance(?:/\w+)*(?:/\*)?", text))
    short = set(re.findall(r"`(/\w+(?:/\w+)*)`", text)) - whole
    return whole, short


def _state_table(text):
    section = re.search(r"^### D\.2 .*?(?=^##)", text, re.M | re.S)
    assert section, "§D.2 (the dancer states) is gone from the contract"
    return section.group(0), re.findall(r"^\| `(\w+)` \|", section.group(0), re.M)


# ---------------------------------------------------------------------------
# The facts
# ---------------------------------------------------------------------------
def test_each_address_the_code_sends_has_its_heading_and_no_other(contract):
    headings = _heading_addresses(contract)
    assert len(headings) == len(set(headings)), "one heading per address"
    assert set(headings) == _code_addresses()


def test_every_address_the_contract_cites_exists(contract):
    sent = _code_addresses()
    whole, short = _cited_addresses(contract)
    unknown = {a for a in whole - NOT_SENT
               if not (a in sent or (a.endswith("/*") and any(s.startswith(a[:-1]) for s in sent)))}
    unknown |= {a for a in short - NOT_SENT if not any(s.endswith(a) for s in sent)}
    assert not unknown


def test_the_names_cited_as_not_sent_are_cited_and_not_sent(contract):
    for name in NOT_SENT:
        assert name in contract, f"{name}: no longer cited, drop it from NOT_SENT"
        assert not any(name.rstrip("*") in s + "/" for s in _code_addresses()), f"{name} is sent now"


def test_the_state_table_is_the_states_the_code_sends(contract):
    _section, table = _state_table(contract)
    assert len(table) == len(set(table)), "one row per state"
    assert set(table) == _code_states()


def test_every_state_the_prose_names_exists(contract):
    named = set(re.findall(r"\bstates? `(\w+)`", contract))
    assert named and named <= _code_states()


def test_states_leave_only_from_the_functions_read_here():
    senders = {(name, func.name) for name, tree in _trees() for func in _functions(tree)
               for node in ast.walk(func)
               if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
               and node.func.attr == "send_states"}
    assert senders == STATE_SENDERS, "states are sent from elsewhere: read their rows in STATE_ROWS too"


def test_the_contract_says_whether_the_states_are_sent_by_default(contract):
    section, _table = _state_table(contract)
    word = "ON" if OSC_SEND_STATE else "OFF"
    assert f"`osc_send_state`, default {word}" in section.splitlines()[0]
    assert re.search(rf"^\| Send state \(`osc_send_state`\) \| {word} \|", contract, re.M)
