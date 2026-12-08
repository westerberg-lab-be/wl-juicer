"""The exported netlist, read back: `parse_netlist(path) -> Netlist`.

`hardware/juicer/juicer.net` is `kicad-cli sch export netlist`'s own output, so it carries
KiCad's connectivity rather than this project's: `tests/test_netlist.py`'s `build_graph()`
reconstructs connectivity from the sheets by the house idiom (a global label at a pin's own
coordinate), and this module reads what KiCad's connectivity engine made of the same sheets.
`tests/test_netlist.py` holds the two to the same answer, net by net and pin by pin, so a
parser that drifts from KiCad, or a `juicer.net` left stale after a sheet changes, fails a
test rather than passing silently. Plan Task 12's `gen_juicer_pcb.py` reuses this parser
rather than writing a second one.

WHAT THE NETLIST CANNOT SEE. `kicad-cli sch export netlist` leaves out every symbol marked
`on_board no`. On this board those are the two NP-F packs (BT1, BT2) and the four
battery-entry feedthrough capacitors (FL1-FL4), and FL2 and FL4 join `GND` to `CHASSIS`
(case to the enclosure wall, through-conductor the pack's negative). So a check built on
`parse_netlist()` alone -- a GND-CHASSIS bond count, an isolation-boundary walk -- is blind
to them, and reads "one bond" where the box has three paths at RF. `tests/test_netlist.py`
asks every such question twice: on the board through this module, and off the board through
the sheets (`test_off_the_board_gnd_meets_chassis_only_through_the_pack_feedthroughs`). A
new check here needs the same second half.

`Netlist` exposes the members the plan's Task 10 interface lists, plus `pin_nets()` (added
at Task 10 fix round 1 for the pin-level agreement test), each one used by a test. `walk()` is the reachability device model, shared with `tests/test_netlist.py`'s
`reachable()` so that the walk over the sheets and the walk over the netlist cannot disagree
about what a part conducts; its rules are argued in that file's docstring.
"""
import re
from collections import defaultdict, deque
from pathlib import Path

# Electrical types, as KiCad writes them. A node left unconnected on purpose is exported as
# `<type>+no_connect` (`bidirectional+no_connect`, ...); the part before the `+` is the pin's
# own type, which is what the walk reasons about.
PASSIVE_TYPES = frozenset({"passive", "unspecified", "no_connect", "free"})
DRIVER_TYPES = frozenset({"output", "tri_state", "open_collector", "open_emitter",
                          "bidirectional", "power_out"})
SINK_TYPES = frozenset({"input", "bidirectional"})
_POWER_TYPES = frozenset({"power_in", "power_out"})

# Library parts, by `lib:part`. A two-terminal part in one of these families is in SERIES with
# a line when it joins two signal nets; a resistor is the one that limits current.
_ZERO_OHM = re.compile(r"^Device:(FerriteBead\w*|L|L_\w+|NetTie\w*)$")
_RESISTOR = re.compile(r"^Device:R(_\w+)?$")
_DIODE = re.compile(r"^(Diode:\w+|Device:D|Device:D_\w+)$")   # never Device:LED

_TOKEN = re.compile(r'\(|\)|"(?:[^"\\]|\\.)*"|[^\s()"]+')


def _sexpr(text):
    """Nested lists of strings; quoted atoms lose their quotes."""
    stack, cur = [], []
    for tok in _TOKEN.findall(text):
        if tok == "(":
            stack.append(cur)
            cur = []
        elif tok == ")":
            done, cur = cur, stack.pop()
            cur.append(done)
        else:
            cur.append(tok[1:-1].replace('\\"', '"') if tok.startswith('"') else tok)
    assert not stack, "unbalanced netlist"
    return cur[0]


def _child(node, key):
    for c in node[1:]:
        if isinstance(c, list) and c and c[0] == key:
            return c
    return None


def _children(node, key):
    return [c for c in node[1:] if isinstance(c, list) and c and c[0] == key]


def _atom(node, key):
    c = _child(node, key)
    return c[1] if c is not None and len(c) > 1 else ""


def is_controlled_channel(types):
    """True for a part whose pins, by their library electrical types, are a control terminal
    and a channel: no pin that drives (`DRIVER_TYPES`), at least one `input` pin (the gate or
    base) and at least two passive pins (drain and source, collector and emitter). That is how
    every discrete transistor symbol on this board types its pins, and on this board it
    selects the 20 transistors and nothing else. `types` is the part's pin types, one per pin."""
    types = list(types)
    return (not any(t in DRIVER_TYPES for t in types)
            and any(t == "input" for t in types)
            and sum(t in PASSIVE_TYPES for t in types) >= 2)


def walk(seeds, stop, net_pins, pin_net, comp_pins, pin_type, pin_unit):
    """Every net reachable from `seeds`, never entering a net in `stop`, under the device
    model `tests/test_netlist.py`'s docstring argues:
      * a part whose pins are all passive conducts between any two of them;
      * a controlled channel (`is_controlled_channel`: a discrete transistor) conducts
        channel to channel both ways, AND from its control pin to every channel pin -- a
        supervisor pin on a FET's gate moves whatever net its drain is on;
      * an active unit conducts only from its own input pins to its own output pins.
    The part kinds are read from the pins' library electrical types, never from a name.
    Returns `(seen, trace)`; `trace[net] = (from_net, ref, in_pin, out_pin)` for every net
    reached through a part, so a failure can print its path."""
    seen, trace, queue = set(), {}, deque()
    for n in seeds:
        if n not in stop and n not in seen:
            seen.add(n)
            queue.append(n)
    while queue:
        net = queue.popleft()
        for ref, pin in net_pins.get(net, ()):
            etype = pin_type.get((ref, pin), "passive")
            types = [pin_type.get((ref, p), "passive") for p in comp_pins[ref]]
            if all(t in PASSIVE_TYPES for t in types):
                outs = [p for p in comp_pins[ref] if p != pin]
            elif is_controlled_channel(types) and (etype in PASSIVE_TYPES or etype == "input"):
                # into the channel, from a channel pin or from the control pin
                outs = [p for p in comp_pins[ref] if p != pin
                        and pin_type.get((ref, p), "passive") in PASSIVE_TYPES]
            else:
                if etype not in SINK_TYPES:
                    continue
                unit = pin_unit.get((ref, pin))
                outs = [p for p in comp_pins[ref]
                        if pin_type.get((ref, p)) in DRIVER_TYPES
                        and pin_unit.get((ref, p)) == unit]
            for p in outs:
                nxt = pin_net[(ref, p)]
                if nxt in stop or nxt in seen:
                    continue
                seen.add(nxt)
                trace[nxt] = (net, ref, pin, p)
                queue.append(nxt)
    return seen, trace


class Netlist:
    """One exported netlist. Nets named `unconnected-(...)` are KiCad's names for pins left
    unconnected on purpose; they are nets of the file, so `.nets` lists them."""

    def __init__(self, root):
        self._value, self._lib, self._pin_unit = {}, {}, {}
        for comp in _children(_child(root, "components"), "comp"):
            ref = _atom(comp, "ref")
            # Two parts under one refdes would merge here -- one Value kept, both parts' pins
            # pooled -- so refuse the file rather than read it (Task 10 review 1, M-8).
            if ref in self._value:
                raise ValueError(f"refdes {ref} appears twice in the netlist")
            self._value[ref] = _atom(comp, "value")
            src = _child(comp, "libsource")
            self._lib[ref] = f"{_atom(src, 'lib')}:{_atom(src, 'part')}"
            units = _child(comp, "units")
            for unit in _children(units, "unit") if units is not None else ():
                for pin in _children(_child(unit, "pins"), "pin"):
                    self._pin_unit[(ref, _atom(pin, "num"))] = _atom(unit, "name")
        self._pin_net, self._pin_type = {}, {}
        self._net_pins = defaultdict(list)
        self._comp_pins = defaultdict(list)
        for net in _children(_child(root, "nets"), "net"):
            name = _atom(net, "name")
            self._net_pins[name]   # a net with no node is still a net of the file
            for node in _children(net, "node"):
                key = (_atom(node, "ref"), _atom(node, "pin"))
                self._pin_net[key] = name
                self._pin_type[key] = _atom(node, "pintype").split("+")[0]
                self._net_pins[name].append(key)
                self._comp_pins[key[0]].append(key[1])
        self.nets = set(self._net_pins)
        self._power_nets = {n for n, pins in self._net_pins.items()
                            if any(self._pin_type[k] in _POWER_TYPES for k in pins)}

    # ------------------------------------------------------------------ plain lookups

    def components(self):
        return sorted(self._value.items())

    def value_of(self, ref):
        return self._value[ref]

    def pin_nets(self):
        """{(ref, pin): net} for every pin in the file, the unconnected ones included."""
        return dict(self._pin_net)

    def nets_on_component(self, ref):
        return {self._pin_net[(ref, p)] for p in self._comp_pins[ref]}

    def components_on_net(self, net):
        return sorted({ref for ref, _pin in self._net_pins[net]})

    def refs_by_value_prefix(self, prefix):
        return sorted(r for r, v in self._value.items() if v.startswith(prefix))

    def components_bridging(self, net_a, net_b):
        return sorted(r for r in self._comp_pins
                      if {net_a, net_b} <= self.nets_on_component(r))

    # ------------------------------------------------------------------ series parts

    def _two_terminal(self, ref, pattern):
        return bool(pattern.match(self._lib[ref])) and len(self._comp_pins[ref]) == 2

    def _far_net(self, ref, net):
        (other,) = [self._pin_net[(ref, p)] for p in self._comp_pins[ref]
                    if self._pin_net[(ref, p)] != net] or [net]
        return other

    def _spread(self, net, pattern):
        """`net` and every signal net joined to it through two-terminal parts matching
        `pattern`, never stepping onto a net that carries a power pin."""
        group, todo = {net}, [net]
        while todo:
            n = todo.pop()
            for ref in self.components_on_net(n):
                if self._two_terminal(ref, pattern):
                    far = self._far_net(ref, n)
                    if far not in group and far not in self._power_nets:
                        group.add(far)
                        todo.append(far)
        return group

    def series_resistor_into(self, net):
        """The one resistor feeding `net`: a resistor with a pin on `net` whose other pin
        is on a signal net (a resistor to a rail is a pull, not a feed). Not exactly one is
        an error, never a guess."""
        feeds = sorted(r for r in self.components_on_net(net)
                       if self._two_terminal(r, _RESISTOR)
                       and self._far_net(r, net) not in self._power_nets
                       and self._far_net(r, net) != net)
        if len(feeds) != 1:
            raise ValueError(f"{net}: expected exactly one series resistor, found {feeds}")
        return feeds[0]

    def has_series_resistor(self, net):
        """True when `net` meets a resistor before it meets any semiconductor: walking out
        through zero-ohm series parts (ferrite beads, inductors, net ties) touches no diode,
        transistor or IC, and a resistor leads on from there to a signal net. That is the
        panel convention (spec Sec.4.1, "series R plus clamp"): the resistor limits what the
        clamp behind it has to carry, so a clamp ahead of it does not count."""
        group = self._spread(net, _ZERO_OHM)
        resistor = False
        for n in group:
            for ref in self.components_on_net(n):
                lib = self._lib[ref]
                # An optocoupler's symbol types every pin passive, so it is named here: its
                # LED on the line ahead of the resistor is the unprotected-LED defect.
                if _DIODE.match(lib) or lib.startswith(("Transistor_", "Isolator:")) or any(
                        self._pin_type[(ref, p)] not in PASSIVE_TYPES
                        for p in self._comp_pins[ref]):
                    return False
                if self._two_terminal(ref, _RESISTOR):
                    far = self._far_net(ref, n)
                    resistor |= far not in group and far not in self._power_nets
        return resistor

    def has_clamp_diode(self, net):
        """True when a diode (never an LED) sits across the line `net` belongs to: one
        terminal on a net joined to `net` through series parts (resistors, ferrite beads,
        inductors, net ties), the other off it."""
        line = self._spread(net, re.compile(f"{_ZERO_OHM.pattern}|{_RESISTOR.pattern}"))
        for n in line:
            for ref in self.components_on_net(n):
                if _DIODE.match(self._lib[ref]) and self.nets_on_component(ref) - line:
                    return True
        return False

    # ------------------------------------------------------------------ reachability

    def signal_reachable_from(self, ref, cut):
        """Every net reachable from `ref`'s own nets through components and nets, never
        entering a net in `cut` (see `walk()`)."""
        seen, _trace = walk(self.nets_on_component(ref) - set(cut), set(cut), self._net_pins,
                            self._pin_net, self._comp_pins, self._pin_type, self._pin_unit)
        return seen


def parse_netlist(path):
    """Read a `kicad-cli sch export netlist` file (KiCad's S-expression format)."""
    root = _sexpr(Path(path).read_text())
    assert root and root[0] == "export", f"{path} is not a KiCad netlist export"
    return Netlist(root)
