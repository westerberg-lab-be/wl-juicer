"""Step 9t fix round 4 (review 4, R4-1/2/5/6/8): every net of the queue, the dose and the prime logic,
stuck LOW and stuck HIGH, on the placed netlist. design-review.md BL-46 is this file's table.

`late()` sticks the net in a healthy armed box and sorts what follows into the KINDS below; `silent()`
takes those that then look healthy through a full queue, an overflow, a request at every phase of a dose
start, and a closing gate. `new_board()` is spec Sec.12's check on every new board, `limit()` the rules
Step 9u is to build (its brief: doses against requests, a cap on one run, credit cleared at a stop, a
request with no steps). It is a model of the plan, not of the firmware. Doses are 20 steps here.
"""
import functools
import re
from pathlib import Path

import pytest

import tests.box_sim as box_sim
from tests.queue_sim import DRIVEN, MS, US, cone
from tests.test_queue_overlap import Stuck, phases
from tests.test_witness_logic import build_graph

D = 20
REVIEW = Path(__file__).resolve().parent.parent / "hardware" / "juicer" / "design-review.md"


def pairs(high="", low=""):
    return {(n, True) for n in high.split()} | {(n, False) for n in low.split()}


KINDS = {
    "steps, and no stop ends them": pairs(
        "PARK PRIME_ACTIVE PURGE_ACTIVE PRIME_OR_PURGE PRIME_OR_PURGE_OR_PARK", "PRIME_RAW PURGE_RAW"),
    "steps while armed, with no request": pairs(
        "DOSE_ACTIVE DOSE_START_POS DOSE_START_RC DOSE_START_X QUEUE_NOT_EMPTY QUEUE_OR_AB QUEUE_OR_CD "
        "QUEUE_QA QUEUE_QB QUEUE_QC QUEUE_QD", "DOSE_ACTIVE_BAR SET_BAR"),
    "steps without end after one request": pairs(
        "DOSE_END_N DOSE_DONE_CLK DOWN_BORROW_0 DOWN_BORROW_1 DOWN_BORROW_2 PRESET_LOAD_N REWARD_EDGE_P",
        "DOWN_BORROW_0"),
    "a dose of one step at most": pairs("DOSE_ACTIVE_BAR", "DOSE_END_N DOSE_DONE_CLK DOWN_BORROW_1 DOWN_BORROW_2"),
    "no steps": pairs(
        "POR QUEUE_CLR REQ_WAIT_N REWARD_COUNT_P GATED_UP SET_BAR STEP GATED_STEP STEP_CLK STEP_CLK_AND_ARM "
        "PRIME_BYPASS_STEP",
        "ARM ARM_SW ARM_GATE_X ARM_PERMIT_PARK RUN_PERMIT STALL_N PARK_N POR_RC_RAW ARM_NO_REQ REQ_BUSY_N "
        "REQ_WAIT_N REWARD_IN REWARD_EDGE_P REWARD_COUNT_P GATED_UP QUEUE_ROOM QUEUE_NOT_EMPTY PRESET_LOAD_N "
        "DOSE_ACTIVE DOSE_START_POS DOSE_START_RC DOSE_START_X DOSE_START_Y RATE_LIMIT_READY "
        "STEP GATED_STEP STEP_CLK STEP_CLK_AND_ARM"),
    "some doses missing": pairs("REWARD_IN RATE_BORROW_0 RATE_BO_N", "RATE_BORROW_0 QUEUE_OR_AB QUEUE_QA QUEUE_QB"),
    "requests made while stopped are given": pairs("ARM ARM_SW", "QUEUE_CLR"),
}
QUIET = {                                   # healthy in late(); what silent() then shows
    "the race is back": pairs("REQ_BUSY_N ARM_NO_REQ DOSE_START_Y"),
    "no pause between waiting doses": pairs("RATE_LIMIT_READY", "RATE_BO_N RATE_LIMIT_READY_BAR"),
    "a full queue loses doses": pairs(
        "QUEUE_AND_AB QUEUE_AND_CD QUEUE_ROOM", "QUEUE_AND_AB QUEUE_AND_CD QUEUE_OR_CD QUEUE_QC QUEUE_QD"),
    "a refusal is not reported": pairs(
        "OVERFLOW_EVENT_N QUEUE_OVERFLOW_BAR", "OVERFLOW_RESET_N QUEUE_OVERFLOW QUEUE_OVERFLOW_CLR_N POR_N"),
    "a button, the park or a stall does not close the gate": pairs(
        "ARM_GATE_X ARM_PERMIT_PARK RUN_PERMIT PARK_N STALL_N PRIME_RAW PURGE_RAW", "PRIME_ACTIVE PURGE_ACTIVE"),
    "a dose starts late": pairs("RATE_LIMIT_READY_BAR"),
    "nothing in this model": pairs(
        "OVERFLOW_RESET_N POR_N POR_RC_RAW QUEUE_OVERFLOW_CLR_N",
        "PARK POR PRIME_BYPASS_STEP PRIME_OR_PURGE PRIME_OR_PURGE_OR_PARK"),
}
FLAG = pairs("QUEUE_OVERFLOW", "OVERFLOW_EVENT_N QUEUE_OVERFLOW_BAR")   # doses right, `ovf` always shown


@functools.cache
def graph():
    return build_graph()


@functools.cache
def nets():
    g = graph()
    return sorted({g.pin_net[x] for x in cone(g)} | {"DOSE_START_RC"} | (set(DRIVEN) - {"+5V", "GND"}))


CASES = [(n, v) for n in nets() for v in (False, True)]
ids = [f"{n}-{'HIGH' if v else 'LOW'}" for n, v in CASES]


def count(s, net, since):
    return len(s.rises(net, since))


@functools.cache
def late(net, value):
    s = Stuck(graph(), steps=D)
    s.drive(ARM_SW=True)
    s.cmd = [(s.t, True)]                                      # what the MCU told ARM_SW, and when
    s.run(100 * MS)
    out = {"from": s.t}
    if net:
        s.hold(net, value)

    def part(name, ms, requests=0):
        t = s.t
        if requests:
            s.request(requests, width=1 * MS, gap=1 * MS)
        s.run(ms * MS)
        out[name] = (count(s, "STEP", t), count(s, "DOSE_ACTIVE", t))
    part("idle", 300)
    part("one", 400, 1)
    part("three", 800, 3)
    out["ovf"] = s.net["QUEUE_OVERFLOW"]
    s.drive(ARM_SW=False)
    s.cmd.append((s.t, False))
    s.run(1 * MS)
    part("stopped", 200)
    part("asked while stopped", 200, 2)
    s.drive(ARM_SW=True)
    s.cmd.append((s.t, True))
    part("re-armed", 600)
    part("one more", 400, 1)
    out["sim"] = s
    return out


def kind(r):
    if r["stopped"][0] > 2:
        return "steps, and no stop ends them"
    if r["idle"][0] > D + 1:
        return "steps while armed, with no request"
    if r["one"][0] > D + 1:
        return "steps without end after one request"
    if r["one"] == (1, 1) and r["three"] == (1, 3):
        return "a dose of one step at most"
    if r["asked while stopped"][0] > 2 or r["re-armed"][0] > 2:
        return "requests made while stopped are given"
    given = [r[k][0] for k in ("one", "three", "one more")]
    if max(given) <= 1 and r["idle"][0] <= 1:
        return "no steps"
    if any(abs(a - b) > 1 for a, b in zip(given, (D + 1, 3 * D, D + 1))):
        return "some doses missing"
    return None


def limit(net, value):
    """What the planned rules say of late(): 'stopped', 'seen' (they fire and cannot stop it), 'as a
    button' (steps with the gate closed, which a held PRIME also gives), or None."""
    r = late(net, value)
    s = r["sim"]
    ev = [(t, "S", True) for t in s.rises("STEP", r["from"])]
    ev += [(t, "R", True) for t in s.rises("REWARD_IN", r["from"])]
    ev += [(t, "G", v) for t, n, v in s.log if n == "ARM_GATE_X" and t >= r["from"]]
    ev += [(t, "C", v) for t, v in s.cmd if t >= r["from"]]
    gate, cmd, asked, doses, run, last, owed, closed = True, True, 0, 0, 0, -1e18, None, 0
    for t, what, v in sorted(ev):
        if owed is not None and t - owed > 350 * MS and gate and cmd:
            return "stopped"                                   # asked for, and the pump never moved
        if what in "GC":
            gate, cmd = (v, cmd) if what == "G" else (gate, v)
            asked, doses, owed = 0, 0, None
        elif what == "R" and gate and cmd:
            asked, owed = min(asked + 1, doses + 16), t if owed is None else owed
        elif what == "S":
            run = run + 1 if t - last < 3 * MS else 1
            last, owed = t, None
            if not (gate and cmd):
                closed += 1
                if closed > 2:
                    return "seen" if gate else "as a button"
                continue
            doses += run == 1
            if doses > asked or run > D + 6:
                return "stopped" if r["stopped"][0] <= 2 else "seen"
    return None


@functools.cache
def silent(net, value):
    s = Stuck(graph(), steps=D)
    s.drive(ARM_SW=True)
    s.run(100 * MS)
    if net:
        s.hold(net, value)
    s.run(50 * MS)

    def burst(n):
        q = s.fork()
        t = q.t
        q.request(n, width=0.2 * MS, gap=0.2 * MS)
        q.run(1900 * MS)
        at = q.rises("STEP", t)
        gaps = [b - a for a, b in zip(at, at[1:]) if b - a > 3 * MS]
        return count(q, "DOSE_ACTIVE", t), q.net["QUEUE_OVERFLOW"], len(gaps)

    def gate(**on):
        q = s.fork()
        q.drive(**on)
        q.run(2 * MS)
        return not q.net["ARM"]
    def start_after(ms):
        q = s.fork()
        q.run(ms * MS)
        t = q.t
        q.request(1, width=0.2 * MS, gap=0)
        q.run(400 * MS)
        return q.rises("STEP", t)[0] - t if q.rises("STEP", t) else 1e18
    out = {15: burst(15), 19: burst(19), "late": max(map(start_after, (0, 130, 260))) / MS,
           "gate": (gate(PRIME_RAW=False), gate(PURGE_RAW=False), gate(PARK=True), gate(STALL_N=False))}
    if out["late"] > 5:
        return out
    q = s.fork()
    q.request(4, width=0.2 * MS, gap=0.2 * MS)
    while q.net["DOSE_ACTIVE"]:
        q.run(10 * US)
    ahead, held = q.fork(), q.queued
    ahead.run(60 * MS)
    start, bad = ahead.rises("DOSE_ACTIVE")[0], 0
    for o in phases(-90, 40, 1):
        c = q.fork()
        c.run(max(0, start + o * US - c.t))
        c.request(1, width=0.2 * MS, gap=0.2 * MS)
        bad += c.queued != held or len(c.rises("DOSE_ACTIVE")) != 1
    return {**out, "race": bad}


def quiet_kind(r):
    if r["late"] > 5:
        return "a dose starts late"
    if not all(r["gate"]):
        return "a button, the park or a stall does not close the gate"
    if r[15] == (15, False, 0):
        return "no pause between waiting doses"
    if r[15] != (15, False, 14) or r[19][0] < 15:
        return "a full queue loses doses"
    if r["race"]:
        return "the race is back"
    return None if r[19][1] else "a refusal is not reported"


@functools.cache
def new_board(net, value):
    """The items of spec Sec.12's check that a fault present from the start fails: (1) three requests 1 s
    apart, each given at once, then quiet; (4) PRIME held, a request, release, a request inside the frame, re-arm, no dose; (5) fifteen at once, then
    nineteen. Items 2 and 3 are scope readings: see test_the_race_faults_show_on_the_scope_reading."""
    s = Stuck(graph(), steps=D)
    s.hold(net, value)
    failed = set()

    def part(ms, requests=0):
        t = s.t
        if requests:
            s.request(requests, width=1 * MS, gap=1 * MS)
        s.run(ms * MS)
        return count(s, "STEP", t), count(s, "DOSE_ACTIVE", t)

    def prompt(t):
        return any(x - t < 5 * MS for x in s.rises("STEP", t))
    moved = part(100)[0]
    s.drive(ARM_SW=True)
    moved += part(200)[0]
    got, at_once = [], True
    for _ in range(3):
        t = s.t
        got.append(part(300, 1))
        at_once &= prompt(t)
    if not at_once or moved + part(300)[0] > 2 or any(abs(a - D) > 1 or b != 1 for a, b in got):
        failed.add(1)
    s.drive(PRIME_RAW=False)                                    # PRIME sets the park latch (U35, U36)
    s.run(10 * US)
    s.drive(PARK=s.net["PRIME_ACTIVE"] or s.net["PURGE_ACTIVE"])
    held = part(100, 1)
    closed = not s.net["ARM_GATE_X"]
    s.drive(PRIME_RAW=True, ARM_SW=False)                       # the supervisor followed the gate
    parked = part(50)[0] > 2                                    # the park runs on to the index
    s.drive(PARK=False)
    frame = part(100, 1)[0]                                     # a second request, inside the frame
    s.drive(ARM_SW=True)
    if frame + part(300)[0] > 2 or held[0] <= 2 or held[1] or not closed or not parked:
        failed.add(4)
    if 1 not in failed:
        r = silent(net, value)
        if r[15] != (15, False, 14) or r[19][0] < 15 or not r[19][1]:
            failed.add(5)
    return failed


# ------------------------------------------------------------------------------------------ the table

def test_the_table_is_complete():
    """Each net of the model, both ways, in exactly one row."""
    rows = [*KINDS.values(), *QUIET.values(), FLAG]
    assert sum(map(len, rows)) == len(CASES) == 124
    assert set().union(*rows) == set(CASES)


def test_a_healthy_box_is_none_of_these():
    assert kind(late(None, None)) is None and quiet_kind(silent(None, None)) is None
    assert limit(None, None) is None


@pytest.mark.parametrize("net, value", CASES, ids=ids)
def test_each_stuck_net_does_what_the_table_says(net, value):
    r = late(net, value)
    assert r["sim"].net[net] == value
    want = next((k for k, v in KINDS.items() if (net, value) in v), None)
    assert kind(r) == want
    if want is None:
        assert r["ovf"] == ((net, value) in FLAG)
        if (net, value) not in FLAG:
            quiet = next(k for k, v in QUIET.items() if (net, value) in v)
            assert (quiet_kind(silent(net, value)) or "nothing in this model") == quiet


@pytest.mark.parametrize("net", ["PRESET_LOAD_N", "DOSE_END_N", "DOSE_DONE_CLK", "DOWN_BORROW_2"])
def test_a_dose_without_end(net):
    """R4-1, R4-2: one request, 13,502 steps in 20 s and still running; a stop ends it."""
    s = Stuck(graph(), steps=200)
    s.drive(ARM_SW=True)
    s.run(100 * MS)
    s.stick(net, True)
    t = s.t
    s.request(1, width=1 * MS, gap=1 * MS)
    s.run(20_000 * MS - 2 * MS)
    assert len(s.rises("STEP", t)) == pytest.approx(13_502, abs=5) and s.net["DOSE_ACTIVE"]
    s.drive(ARM_SW=False)
    s.run(1 * MS)
    t = s.t
    s.run(200 * MS)
    assert not s.rises("STEP", t)


def test_dose_end_stuck_high_goes_on_by_itself_after_a_stop():
    """The other endless doses need a new request after a stop. This one keeps DOSE_ACTIVE through it."""
    again = [n for n, v in KINDS["steps without end after one request"] if late(n, v)["re-armed"][0] > 2]
    assert again == ["DOSE_END_N"]


def test_a_start_that_waits_for_the_rate_counter():
    """RATE_LIMIT_READY_BAR HIGH: READY is only the counter's own borrow, once in 256 step clocks, 379 ms.
    That is past the 350 ms a reader waits for its dark. CONTROL: a healthy start takes under 5 ms."""
    assert silent(None, None)["late"] < 5
    assert 100 < silent("RATE_LIMIT_READY_BAR", True)["late"] < 256 / 675 * 1000


@pytest.mark.parametrize("net", ["PARK", "PRIME_OR_PURGE", "PRIME_OR_PURGE_OR_PARK"])
def test_the_pump_can_run_while_the_box_reads_healthy(net):
    """R4-5: no request, the gate open and DOSE_ACTIVE LOW, so the box stays lit; ARM_SW does nothing."""
    r = late(net, True)
    assert r["idle"] == (pytest.approx(203, abs=2), 0) and r["stopped"][0] > 100
    assert r["sim"].net["ARM_GATE_X"]
    assert limit(net, True) == "seen"


# -------------------------------------------------------------------- what catches each

UNSTOPPABLE = {"PARK": "seen", "PRIME_OR_PURGE": "seen", "PRIME_OR_PURGE_OR_PARK": "seen",
               "PRIME_ACTIVE": "as a button", "PURGE_ACTIVE": "as a button", "PRIME_RAW": "as a button",
               "PURGE_RAW": "as a button"}


def test_what_the_planned_limit_does_with_each_row():
    for n, v in KINDS["steps, and no stop ends them"]:
        assert limit(n, v) == UNSTOPPABLE[n], n
    for row in ("steps while armed, with no request", "steps without end after one request"):
        assert {limit(n, v) for n, v in KINDS[row]} == {"stopped"}, row
    assert limit("QUEUE_CLR", False) == "stopped"
    assert limit("ARM", True) == limit("ARM_SW", True) == "seen"
    assert {limit(n, v) for n, v in KINDS["a dose of one step at most"]} == {None}


def test_what_the_new_board_check_finds():
    """Every fault but these. The race faults show on item 2's scope reading (below). PARK_N HIGH shows on
    the whole box, as no re-arm after the PRIME (below)."""
    missed = {c for c in CASES if not new_board(*c)} - QUIET["the race is back"]
    assert missed == (
        pairs("STALL_N")                                        # item 6, on the whole box (below)
        | pairs("PURGE_RAW", "PURGE_ACTIVE")                    # PURGE does nothing: the daily checklist
        | pairs("RUN_PERMIT PARK_N", "PRIME_OR_PURGE")          # the park latch covers for these
        | pairs("OVERFLOW_RESET_N QUEUE_OVERFLOW_CLR_N POR_N POR_RC_RAW", "POR"))


def test_a_request_to_a_stopped_box_is_what_finds_queue_clr():
    """R4-6: without item 4 the new-board check passes a box that keeps its queue through a stop."""
    assert new_board("QUEUE_CLR", False) == {4}


def test_the_race_faults_show_on_the_scope_reading():
    """Item 2: U25.6 (DOSE_START_Y) goes LOW with the request. With any of the three it stays HIGH until
    the dose starts, a WAIT (26 us) or more later, or for ever. U25.4 alone does not show the third."""
    def fall(net, value, on):
        s = late(net, value)["sim"]
        (t0, *_), end = s.rises("REWARD_IN", late(net, value)["from"]), s.cmd[1][0]
        falls = [t - t0 for t, n, v in s.log if n == on and not v and t0 <= t < end]
        return falls[0] / US if falls else 1e9
    assert fall(None, None, "DOSE_START_Y") < 1
    for net, value in QUIET["the race is back"]:
        assert fall(net, value, "DOSE_START_Y") > 20, net
    assert fall("DOSE_START_Y", True, "ARM_NO_REQ") < 1


# ---------------------------------------------------------------- the park latch and the direction

@pytest.fixture
def box(monkeypatch):
    monkeypatch.setattr(box_sim, "QueueSim", Stuck)

    def make(net, value):
        b = box_sim.BoxSim(graph())
        b.memo.next.clear()
        for ref, pins in b.memo.sim.pin.items():               # every reader of `net`, on a rail
            for p, n in pins.items():
                if n == net and graph().pin_type[(ref, p)] == "input":
                    pins[p] = "+5V" if value else "GND"
        if net in b.q.net:
            b.q.hold(net, value)
        return b
    return make


def went(b, steps, **raw):
    n, at = b.steps, b.pos
    b.set(**raw)
    b.run(steps)
    return b.steps - n, b.pos - at


@pytest.mark.parametrize("net, value", [("PARK_R_N", True), ("IDX_TICK", False)])
def test_a_park_that_never_ends(box, net, value):
    """Healthy until a PRIME; then the pump runs on after the button is up, and a stop does not end it."""
    b = box(net, value)
    b.request()
    assert went(b, 300)[0] == 200
    went(b, 30, PRIME_RAW=False)
    assert went(b, 500, PRIME_RAW=True)[0] == 500 and not b.net("ARM")
    b.set(ARM_SW=False)
    assert went(b, 60)[0] == 60


def test_panel_clear_low_parks_without_end_at_once(box):
    b = box("PANEL_CLEAR", False)
    assert went(b, 200)[0] == 200 and not b.net("ARM")


@pytest.mark.parametrize("net, value", [("PARK_R_N", False), ("PANEL_CLEAR", True), ("IDX_TICK", True)])
def test_no_park_after_a_prime(box, net, value):
    """The head stops where the button left it, off the index, and the box re-arms."""
    b = box(net, value)
    went(b, 30, PRIME_RAW=False)
    assert went(b, 300, PRIME_RAW=True)[0] == 0 and b.net("ARM")


@pytest.mark.parametrize("jam", [0, 5, 100, 190])
def test_stall_n_high_makes_a_jam_read_as_a_good_dose(box, jam):
    """One stuck net AND a jam: the dark ends by itself with the box still armed, inside the band a reader
    takes as one dose (152.6 to 500 ms at one turn). CONTROL: a healthy box stays dark and disarms. `jam` 0
    is spec Sec.12's item 6, one request with the encoder unplugged."""
    def dark(net):
        b = box(net, True)
        b.jam_at = b.steps + jam
        b.request()
        lit_again, start = None, None
        for k in range(600 * 8):
            b.run(1 / 8)
            if b.net("DOSE_PULSE"):
                start = k if start is None else start
            elif start is not None and lit_again is None:
                lit_again = (k - start) / 8 / 675
        return lit_again, b.net("ARM")
    assert dark("+3V3") == (None, False)
    width, armed = dark("STALL_N")
    assert armed and 0.1526 < width < 0.500
    assert width == pytest.approx(0.1926 if jam == 0 else 0.3344, abs=1e-3)


def test_park_n_high_shows_as_no_re_arm_after_a_prime(box):
    b = box("PARK_N", True)
    went(b, 30, PRIME_RAW=False)
    went(b, 560, PRIME_RAW=True)
    assert not b.net("ARM") and not b.net("STALL_N")
    b = box("+3V3", True)                                       # CONTROL: a healthy box
    went(b, 30, PRIME_RAW=False)
    went(b, 560, PRIME_RAW=True)
    assert b.net("ARM")


def test_the_direction(box):
    """PARK_REV LOW (DIR HIGH): PURGE pumps towards the animal. HIGH (DIR LOW): a dose turns backwards and
    the stall latch stops it. CONTROL: a healthy PURGE goes backwards."""
    assert went(box("+3V3", True), 30, PURGE_RAW=False)[1] < -100
    assert went(box("PARK_REV", False), 30, PURGE_RAW=False)[1] > 100
    b = box("PARK_REV", True)
    b.request()
    assert went(b, 300)[0] <= 2 and not b.net("STALL_N")


# ------------------------------------------------------------------------- the document

def test_bl46_names_every_net_of_the_table():
    text = REVIEW.read_text()
    at = text.index("- **BL-46: single faults")
    row = text[at:text.index("- **A limit on doses, whatever the cause", at)]
    named = set(re.findall(r"`([A-Z][A-Z0-9_]+)`", row))
    assert set(nets()) <= named, sorted(set(nets()) - named)
    assert {"PARK_R_N", "IDX_TICK", "PANEL_CLEAR", "PARK_REV", "DIR"} <= named
