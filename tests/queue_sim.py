"""An event-driven, gate-level model of the DOSE QUEUE and the dose it starts (Step 9t).

`tests/test_witness_logic.py`'s `Sim` covers the witness stage and drives DOSE_ACTIVE itself; nothing
simulated the path from a reward request to a dose. This does, read from the placed schematic: the
request and load monostables, the queue counter and its guard, the ARM gate, the dose latch and its
down-counter, the 50 ms rate counter and the overflow latch. `cone()` walks back from the nets below
to the driven inputs, so a gate added to or moved in that path is simulated or refuses to build.

DRIVEN BY THE CALLER: REWARD_IN (the receiver's Schmitt output), ARM_SW, STALL_N, PARK (and PARK_N),
PRIME_RAW, PURGE_RAW, POR_RC_RAW, STEP_CLK, QUEUE_OVERFLOW_CLR_N, QUIET_SW and the preset switches.

DELAYS are tests/timedsim.py's TYP and MAX tables, transport, in ns; the SN74HCT04 (U54, not in those
tables) is TI SCLS042's 14 ns typical and 24 ns maximum over -40 to +85 C at 4.5 V, ASSUMED from the
family and not decisive: `test_a_request_at_the_re_arm_...` sweeps the edges past every delay here.
THE 74HC123: an edge on ~A with B HIGH, or on B with ~A LOW, starts or restarts a pulse (the '123
truth table, TI CD74HC123 SCHS142; the placed Nexperia part's sheet could not be downloaded on
2026-12-23, and the '123 function is the family's). Widths are K R C with K = 0.55 at 1 nF (Step 9t fix
round 3; hardware/spice/request_hold_off.py): 12 us for the load and overflow pulses, 26 us for a
request's WAIT and 55 us for its BUSY. `widths`
moves them. `factor(ref, pin)` scales one output's delay: a '123's Q and ~Q are then independent. GUARD and HOLD do not reach a dose and are not modelled.
THE DOSE START'S RC (R220, C218) into U30's Schmitt is solved as an exponential; `start_rc` picks its corner.
THE 74HC193: CLR overrides both clocks. An UP or DOWN edge within T_REC of CLR's fall is a recovery
violation: 33 ns, the largest figure in TI SN74HC193 (SCLS122) at 4.5 V over temperature. It is
logged, and `recovery` says what the counter did with it: "count" or "ignore". From 0000 those are the
only two outcomes, because only stage A may toggle on the next UP edge.
"""
import copy
import heapq
import itertools
import math

from tests.timedsim import MAX, TYP

US, MS = 1e3, 1e6
STEP_NS = 1e9 / 675
T_REC = 33.0
HCT04 = {"typ": 14, "max": 24}
MONO_WIDTH = {"REWARD_EDGE_N_RC": 55.1 * US, "REQ_WAIT_RC": 25.9 * US,
              "PRESET_LOAD_N_RC": 12.1 * US, "OVERFLOW_EVENT_N_RC": 12.1 * US}   # by Cext net
MONO = {1: dict(A="1", B="2", R="3", Q="13", QN="4", CX="14"),
        2: dict(A="9", B="10", R="11", Q="5", QN="12", CX="6")}
MONO_PD = {"typ": 25, "max": 75}             # trigger to Q: TI SCHS142, 5 V typical, 4.5 V and 85 C maximum
# DOSE_START_POS -> R -> DOSE_START_RC (C to ground) -> U30, a 74HCT14 (Step 9t fix round 2):
# (tau in ns, VCC, VT+, VT-). TI SCLS225G at 4.5 V: VT+ 1.2 to 1.9 V, VT- 0.5 to 1.2 V, 0.4 V apart at least.
START_RC = {"typ": (10e3, 5.0, 1.6, 0.9), "quick": (9.4e3, 5.184, 1.2, 0.8), "slow": (10.7e3, 4.788, 1.9, 0.5),
            "narrow": (9.4e3, 4.788, 1.9, 1.5)}
GATE4 = {"3": ("1", "2"), "6": ("4", "5"), "8": ("9", "10"), "11": ("12", "13")}
INV6 = {"2": "1", "4": "3", "6": "5", "8": "9", "10": "11", "12": "13"}
NOR3 = {"12": ("1", "2", "13"), "6": ("3", "4", "5"), "8": ("9", "10", "11")}
GATE2G = {"7": ("1", "2"), "3": ("5", "6")}
MUX = {"4": ("1", "2", "3"), "7": ("1", "5", "6")}        # (S, I0, I1); ~E is grounded
HC157 = {"typ": 17, "max": 40}                              # TI SCLS113, S or data to Y, rounded up
CTR_Q, CTR_D = ("3", "2", "6", "7"), ("15", "1", "10", "9")
CTR_IN = ("4", "5", "11", "14") + CTR_D

ROOTS = ("DOSE_ACTIVE", "GATED_STEP", "STEP", "QUEUE_OVERFLOW", "ARM", "QUEUE_NOT_EMPTY")
DRIVEN = {"REWARD_IN": False, "ARM_SW": False, "STALL_N": True, "PARK": False, "PARK_N": True,
          "PRIME_RAW": True, "PURGE_RAW": True, "POR_RC_RAW": False, "STEP_CLK": False,
          "QUEUE_OVERFLOW_CLR_N": True, "+5V": True, "GND": False}


def _part(graph, ref):
    return graph.lib_id[ref].split(":", 1)[1]


def cell(graph, ref, pin):
    """(kind, input pins) of the cell of `ref` whose output is `pin`."""
    part = _part(graph, ref)
    if part in ("74LS08", "74HC00", "74LS32", "74HC86"):
        return part, GATE4[pin]
    if part == "74LVC2G08":
        return part, GATE2G[pin]
    if part == "74LVC1G08":
        return "74LVC2G08", ("1", "2")
    if part == "74LS157":
        return part, MUX[pin]
    if part in ("74HC14", "74HCT04"):
        return part, (INV6[pin],)
    if part == "74LS27":
        return part, NOR3[pin]
    if part == "74HC123":
        m = next(m for m in MONO.values() if pin in (m["Q"], m["QN"]))
        return part, (m["A"], m["B"], m["R"])
    if part == "74HC193":
        return part, CTR_IN
    raise AssertionError(f"{ref}.{pin}: the queue's cone reaches a {part}, which is not modelled")


def cone(graph):
    """{(ref, output pin)} of every cell behind ROOTS, stopping at the driven nets."""
    out, todo, seen = set(), list(ROOTS), set()
    while todo:
        net = todo.pop()
        if net in seen or net in DRIVEN or net.startswith("DIP_BIT"):
            continue
        seen.add(net)
        if net == "DOSE_START_RC":           # an RC, not a cell: QueueSim._start_node()
            todo.append("DOSE_START_POS")
            continue
        drivers = [(r, p) for r, p in graph.net_pins[net] if graph.pin_type[(r, p)] == "output"]
        assert len(drivers) == 1, f"{net} has drivers {drivers}"
        ref, pin = drivers[0]
        out.add((ref, pin))
        todo += [graph.pin_net[(ref, p)] for p in cell(graph, ref, pin)[1]]
    return out


def moved(graph, pins, mono_width=None):
    """A copy of `graph` with each (ref, pin) of `pins` on another net: a control."""
    g = copy.deepcopy(graph)
    for (ref, pin), net in pins.items():
        old = g.pin_net.get((ref, pin))
        g.net_pins[old] = [rp for rp in g.net_pins.get(old, []) if rp != (ref, pin)]
        g.pin_net[(ref, pin)] = net
        g.pin_type.setdefault((ref, pin), "output")          # an output the sheet leaves unconnected
        g.net_pins.setdefault(net, []).append((ref, pin))
    if mono_width:
        g.mono_width = mono_width
    return g


def before_the_hold_off(graph):
    """The queue as it was until Step 9t fix round 2: UP is the request's own 12 us pulse, at once, and
    nothing keeps it off the dose start's 12 us load pulse, the DOWN clock."""
    return moved(graph, {("U16", "2"): "REWARD_IN", ("U19", "13"): "REWARD_EDGE_P",
                         ("U20", "2"): "REWARD_EDGE_P", ("U25", "4"): "ARM",
                         ("U30", "9"): "DOSE_START_POS"}, {"REWARD_EDGE_N_RC": 12.1 * US})


class QueueSim:
    def __init__(self, graph, steps=200, delays="typ", recovery="count", power_up=True,
                 widths=None, start_rc="typ", factor=None):
        self.g, self.recovery, self.t = graph, recovery, 0.0
        self.D = {"typ": TYP, "max": MAX}[delays]
        self.hct04, self.hc157 = HCT04[delays], HC157[delays]
        self.widths = {**MONO_WIDTH, **getattr(graph, "mono_width", {}), **(widths or {})}
        self.mono_pd = MONO_PD[delays]
        self.factor = factor or (lambda ref, pin: 1.0)     # each output's own share of its delay
        self.start_rc, self.rc = START_RC[start_rc], (0.0, 0.0, 0.0)   # (t, volts, the drive)
        self.overlaps = []                   # clock edges with the other clock LOW (data sheet note B)
        self.net = dict(DRIVEN)
        for i in range(16):
            self.net[f"DIP_BIT{i}"] = bool(steps >> i & 1)
        self.q, self._n = [], itertools.count()
        self.due, self.dead = {}, set()      # each net's pending events, and those replaced
        self.last = {}                       # net -> the value it will have once the queue drains
        self.log = []                        # (t, net, value) of every change
        self.violations = []                 # recovery violations: (t, ref, clock pin)
        self.cells = {}
        self.ctr, self.mr_fell, self.mono = {}, {}, {}
        self.loads = {}
        for ref, pin in cone(graph):
            kind, ins = cell(graph, ref, pin)
            key = (ref, ins)
            self.cells.setdefault(key, (kind, []))[1].append(pin)
            for p in ins:
                self.loads.setdefault(graph.pin_net[(ref, p)], set()).add(key)
            if kind == "74HC193":
                self.ctr[ref], self.mr_fell[ref] = 5, -1e18     # an undefined power-up count
        # The power-up: every cell evaluated until nothing moves, POR asserted.
        for net in {graph.pin_net[(r, p)] for (r, _), (_, ps) in self.cells.items() for p in ps}:
            self.net.setdefault(net, False)
        if "DOSE_START_RC" in self.loads:
            self.net["DOSE_START_RC"] = False
        for _ in range(60):
            for key in self.cells:
                self._eval(key, None)
            if not self.q:
                break
            self._drain()
        assert not self.q
        self.log.clear()
        self.violations.clear()
        self.overlaps.clear()
        if power_up:
            self.run(40 * MS)                # POR holds 27-58 ms
            self.drive(POR_RC_RAW=True)
            self.run(1 * MS)

    def fork(self):
        """An independent copy from this instant on, with empty records."""
        q = copy.copy(self)
        for n in ("net", "due", "last", "ctr", "mr_fell", "mono"):
            setattr(q, n, dict(getattr(self, n)))
        q.q, q.dead, q.log, q.violations, q.overlaps = list(self.q), set(self.dead), [], [], []
        return q

    # -- events
    def _put(self, dt, net, value):
        """Transport delay: a new output value replaces any still due at or after it, so a counter's
        faster arc (CLR) cannot be overtaken by a slower one (a clock) begun before it."""
        if self.last.get(net, self.net[net]) != value:
            self.last[net] = value
            n, due = next(self._n), self.t + dt
            keep = [(t, k) for t, k in self.due.get(net, []) if self.t <= t]
            self.dead.update(k for t, k in keep if t >= due)
            self.due[net] = [(t, k) for t, k in keep if t < due] + [(due, n)]
            heapq.heappush(self.q, (due, n, net, value))

    def pin(self, ref, p):
        return self.net[self.g.pin_net[(ref, p)]]

    def _out(self, ref, p, dt, value):
        net = self.g.pin_net.get((ref, p))
        if net in self.net:
            self._put(dt * self.factor(ref, p), net, value)

    def _eval(self, key, changed):
        (ref, ins), (kind, outs) = key, self.cells[key]
        v = [self.pin(ref, p) for p in ins]
        if kind == "74HC193":
            self._counter(ref, changed)
        elif kind == "74HC123":
            self._monostable(ref, ins, changed)
        else:
            y = {"74LS08": all, "74LVC2G08": all, "74HC00": lambda x: not all(x), "74LS32": any,
                 "74LS27": lambda x: not any(x), "74HC14": lambda x: not x[0],
                 "74HCT04": lambda x: not x[0], "74LS157": lambda x: x[2] if x[0] else x[1],
                 "74HC86": lambda x: x[0] != x[1]}[kind](v)
            own = {"74HCT04": self.hct04, "74LS157": self.hc157}
            self._out(ref, outs[0], own[kind] if kind in own else self.D[kind], y)

    def _start_node(self, high):
        """The dose start's RC: when U30 sees the node cross, if the drive does not turn back first."""
        tau, vcc, up, down = self.start_rc
        t, v, drive = self.rc
        v = drive + (v - drive) * math.exp(-(self.t - t) / tau)
        drive = vcc if high else 0.0
        self.rc = (self.t, v, drive)
        for _, k in self.due.pop("DOSE_START_RC", []):
            self.dead.add(k)
        self.last["DOSE_START_RC"] = self.net["DOSE_START_RC"]
        vt = up if high else down
        if self.net["DOSE_START_RC"] != high:
            self._put(max(0.0, tau * math.log((v - drive) / (vt - drive))), "DOSE_START_RC", high)

    def _counter(self, ref, changed):
        up, down = self.pin(ref, "5"), self.pin(ref, "4")
        c, arc = self.ctr[ref], "CTR_CP"
        rising = changed and self.net[changed]
        if changed and changed == self.g.pin_net[(ref, "14")] and not rising:
            self.mr_fell[ref] = self.t
        if self.pin(ref, "14"):
            c, arc = 0, "CTR_MR"
        elif not self.pin(ref, "11"):
            c, arc = sum(self.pin(ref, p) << i for i, p in enumerate(CTR_D)), "CTR_PL"
        elif rising:
            for p, other, step in (("5", down, 1), ("4", up, -1)):
                if self.g.pin_net[(ref, p)] == changed and not other:
                    self.overlaps.append((self.t, ref, p))
                if self.g.pin_net[(ref, p)] == changed and other:
                    if self.t - self.mr_fell[ref] < T_REC:
                        self.violations.append((self.t, ref, p))
                        if self.recovery == "ignore":
                            continue
                    c = (c + step) % 16
        self.ctr[ref] = c
        for i, p in enumerate(CTR_Q):
            self._out(ref, p, self.D[arc], bool(c >> i & 1))
        self._out(ref, "13", self.D["CTR_TC"], not (c == 0 and not down))
        self._out(ref, "12", self.D["CTR_TC"], not (c == 15 and not up))

    def _monostable(self, ref, ins, changed):
        m = next(m for m in MONO.values() if m["A"] == ins[0])
        a, b, r = (self.pin(ref, p) for p in ins)
        assert r, f"{ref}: a cleared 74HC123 is not modelled"
        net = {k: self.g.pin_net[(ref, m[k])] for k in ("A", "B")}
        if changed and ((changed == net["A"] and not a and b) or (changed == net["B"] and b and not a)):
            until = self.mono[ref, m["A"]] = self.t + self.widths[self.g.pin_net[(ref, m["CX"])]]
            self._out(ref, m["Q"], self.mono_pd, True)
            self._out(ref, m["QN"], self.mono_pd, False)
            heapq.heappush(self.q, (until, next(self._n), ("mono", ref, m["A"]), until))
        elif changed is None:
            self._out(ref, m["Q"], 0, False)
            self._out(ref, m["QN"], 0, True)

    def _fire(self, net, value):
        if isinstance(net, tuple):                       # a monostable's end
            _, ref, a = net
            if self.mono[ref, a] == value:               # not retriggered since
                m = next(m for m in MONO.values() if m["A"] == a)
                self._out(ref, m["Q"], self.mono_pd, False)
                self._out(ref, m["QN"], self.mono_pd, True)
            return
        if self.net[net] == value:
            return
        self.net[net] = value
        self.log.append((self.t, net, value))
        if net == "DOSE_START_POS" and "DOSE_START_RC" in self.net:
            self._start_node(value)
        for key in self.loads.get(net, ()):
            self._eval(key, net)

    def _drain(self, until=None):
        while self.q and (until is None or self.q[0][0] <= until):
            self.t, n, net, value = heapq.heappop(self.q)
            if n in self.dead:
                self.dead.discard(n)
            else:
                self._fire(net, value)

    # -- the caller's side
    def drive(self, **nets):
        for n, v in nets.items():
            assert n in DRIVEN, n
            self._put(0, n, v)
            if n == "PARK":
                self._put(0, "PARK_N", not v)
        self._drain(self.t)

    def at(self, dt, **nets):
        """Schedule a drive `dt` ns from now."""
        for n, v in nets.items():
            assert n in DRIVEN, n
            self.last[n] = v
            heapq.heappush(self.q, (self.t + dt, next(self._n), n, v))

    def run(self, ns):
        """Run for `ns` with the step clock free-running at 675 Hz."""
        end = self.t + ns
        while True:
            edge = (int(self.t / (STEP_NS / 2) + 1e-9) + 1) * STEP_NS / 2
            if edge > end:
                break
            self._drain(edge)
            self.t = edge
            self._put(0, "STEP_CLK", not self.net["STEP_CLK"])
            self._drain(edge)
        self._drain(end)
        self.t = end

    def request(self, n=1, width=5 * MS, gap=5 * MS):
        for _ in range(n):
            self.drive(REWARD_IN=True)
            self.run(width)
            self.drive(REWARD_IN=False)
            self.run(gap)

    @property
    def queued(self):
        ref = next(r for (r, p), n in self.g.pin_net.items()
                   if n == "QUEUE_QA" and self.g.pin_type[(r, p)] == "output")
        return self.ctr[ref]

    def rises(self, net, since=0.0):
        return [t for t, n, v in self.log if n == net and v and t >= since]

    def doses(self, since=0.0):
        """[steps commanded] for each dose that began at or after `since`."""
        out = []
        ends = [t for t, n, v in self.log if n == "DOSE_ACTIVE" and not v] + [float("inf")]
        steps = self.rises("GATED_STEP")
        for t in self.rises("DOSE_ACTIVE", since):
            end = min(e for e in ends if e > t)
            out.append(sum(t <= s <= end for s in steps))
        return out

    def steps_since(self, since):
        return len(self.rises("GATED_STEP", since))
