#!/usr/bin/env python3
"""A static worst-case cycle bound for code in the STM32G030 image (plan 2026-11-07 Task 13,
review 1, I-2; ruling F-R23).

    python3 firmware/tools/wcet.py firmware/build/target/juicer.elf read_inputs wlj_tick_policy \
        after_the_write

reads the linked image with arm-none-eabi-objdump and arm-none-eabi-nm, and prints, for each
root function, the longest path in cycles through it and everything it calls, libgcc's helpers
included. tests/test_firmware_build.py runs it on every build.

THE MODEL. Cortex-M0+ instruction timings (Arm Cortex-M0+ Technical Reference Manual, Table
"Cortex-M0+ instruction summary"; DS12991 Rev 6 Sec.3.1: the STM32G030's core has the
single-cycle multiplier), at zero flash wait states (16 MHz, RM0454 Rev 5 Table 10):

    data processing, MULS, CPSID, NOP, ADR ........ 1
    LDR/STR (any width, literal included) ......... 2
    LDM/STM, PUSH ................................. 1 + N
    POP ........................................... 1 + N; with PC 3 + N (N counts PC)
    B ............................................. 2;  B<cond> 1, taken 2
    BL ............................................ 3;  BX/BLX 2
    DSB/DMB/ISB ................................... 3

A peripheral access may stall on the APB bridge or behind the DMA; the tool counts every load
and store at 2 cycles. tests/test_firmware_build.py's PERIPHERAL_WAIT_CYCLES adds those stalls,
with their sources, for the read (wlj_read_raw: TIM3, the ADC, the DMA) and the tail after the
write (the IWDG, USART2, the DMA); the GPIO ports are on the single-cycle IOPORT.

THE METHOD. Each function is cut into basic blocks. A conditional branch costs 1 in its block,
and its taken edge 1 more. A call (BL, or a B into another function, a tail call) costs its
instruction plus the callee's own bound, computed the same way and memoised; there is no
recursion and no indirect branch in the counted code, and the tool refuses either. Cycles in the
control flow are found as strongly connected components. LOOP_BOUNDS below must give, for every
loop of every function reached, the most times per entry that control goes from inside the loop
back to one of its entries. A loop then costs bound x (its longest stretch from an entry back
to an entry) plus its longest way out, inner loops first. A loop with several entries (libgcc's
unrolled divide jumps into its middle) is bounded the same way, over all of them. What is left
is a DAG, and the bound is its longest path from the entry to a return. Every bound is an
over-estimate: it adds the worst of every branch, feasible together or not, and a function's
bound is the same at every call (a "name<-caller" entry in LOOP_BOUNDS is the one exception: a
tighter bound that holds while `caller` is on the call stack).

A function whose loops differ in number from its LOOP_BOUNDS entry stops the tool: a change to
the code must be re-bounded by a reader, not by a guess. --survey lists every loop reached, with
its source line, to help that reader.

WHAT IT REFUSES (an indirect branch, which a static walk cannot follow):
  - BLX, BX to any register but LR, and an ADD, MOV or LDR into PC;
  - any write to LR but by BL (re-review 1, RI-1): libgcc's case-table helpers
    (__gnu_thumb1_case_uqi, _sqi, _uhi, _shi, _si; a `switch` that GCC compiles to a jump table)
    compute their return address into LR and return through BX LR, which would otherwise read
    as an ordinary return to the instruction after the BL;
  - a BL to one of those helpers, by name (the same fault, caught in the caller);
  - data inside a function, before its last instruction (the case table follows the BL; a
    literal pool after the last instruction is the only data a counted function may hold).
"""
from __future__ import annotations

import re
import subprocess
import sys
from dataclasses import dataclass, field

# The most times each loop's back edges are taken per entry, per function, in the order of the
# loops' header addresses. Each bound says where it comes from.
LOOP_BOUNDS: dict[str, list[tuple[int, str]]] = {
    # libgcc (Arm GNU Toolchain 15.3.Rel2, armv6-m): fixed code.
    "__udivsi3": [(5, "the unrolled loop is entered at bit 15 or bit 11 and runs 8 quotient "
                      "bits a pass; the divisor is pre-shifted left 8 at most twice, so the bcs "
                      "back edge is taken at most twice and the bit-11 entry crossed at most "
                      "three times: 5 edges into the loop's entries")],
    "__udivmoddi4": [(64, "one quotient bit a turn, at most 64")],
    # firmware/core/wlj_levels.c
    # firmware/core/wlj_frame.c
    "wlj_frame_segment": [(4, "WLJ_FIELDS")],
    # firmware/core/wlj_monitors.c
    "wlj_battery_step": [(14, "floored_mean, inlined: 14 quotient bits")],
    # firmware/core/wlj_tick.c
    "execute_actions": [(3, "n <= WLJ_ACTIONS_MAX"), (2, "then_n <= WLJ_ACTIONS_MAX - 1")],
    "copy_text": [(19, "WLJ_CFG_TEXT_CAP")],
    "wlj_tick_policy": [(19, "same_text: WLJ_CFG_TEXT_CAP"),
                        (19, "copy_text, inlined: WLJ_CFG_TEXT_CAP"),
                        (2, "then_n <= WLJ_ACTIONS_MAX - 1")],
    "wlj_tick": [(19, "same_text: WLJ_CFG_TEXT_CAP"), (2, "then_n <= WLJ_ACTIONS_MAX - 1")],
    # firmware/core/wlj_report.c
    "put_str": [(32, "the longest string put: fw, at most WLJ_FW_VERSION_MAX_LEN (32), as "
                     "wlj_fw_version_fits checks first; cfg 18, literals 13, why names 10")],
    "wlj_config_text_whole": [(7, "append, inlined, of bad: rev, air, noair, float, nofloat "
                                  "(at most 7), or the digits of a uint16 preset word (at most "
                                  "5); 7 for each loop, so their order cannot matter")] * 3,
    "put_u32": [(10, "one digit a turn, p from at most 9 down to 0")],
    "emit_line": [(6, "WHY_NAMES: 6 bits")],
    "wlj_fw_version_fits": [(33, "WLJ_FW_VERSION_MAX_LEN + 1 characters looked at")],
    "same": [(18, "n < WLJ_CFG_TEXT_CAP")],
    "same<-wlj_report_valid": [(13, "cfg_valid compares 4 bytes, or the rest after `Nrev,`: "
                                    "n - 5 <= 13")],
    "wlj_format_report": [(19, "cfg_valid's strlen: WLJ_CFG_TEXT_CAP"),
                          (5, "cfg_valid's bad: digits, at most 5")],
    "wlj_report_valid": [(19, "cfg_valid's strlen: WLJ_CFG_TEXT_CAP"),
                         (5, "cfg_valid's bad: digits, at most 5")],
    "format_byte": [(5, "lowest_why, inlined twice: k < 5")] * 2,
    "wlj_report_step": [(5, "WLJ_REPORT_CHUNK bytes a pass (tests/test_firmware_build.py "
                            "holds this to the header's value)")],
    # firmware/platform/g030/dip.c (plan Task 14): the two holds of the load, the 16 rounds, and
    # each round's three holds. A hold is WLJ_DIP_HOLD_TURNS (6) turns of SUBS/BNE, 5 back edges;
    # the rounds are WLJ_DIP_SAMPLES (16), 15 back edges. tests/test_firmware_platform.py holds
    # both to dip.c's values.
    "wlj_dip_shift_in": [(5, "hold_1us: WLJ_DIP_HOLD_TURNS - 1"),
                         (5, "hold_1us: WLJ_DIP_HOLD_TURNS - 1"),
                         (15, "WLJ_DIP_SAMPLES - 1"),
                         (5, "hold_1us: WLJ_DIP_HOLD_TURNS - 1"),
                         (5, "hold_1us: WLJ_DIP_HOLD_TURNS - 1"),
                         (5, "hold_1us: WLJ_DIP_HOLD_TURNS - 1")],
}


@dataclass
class Insn:
    addr: int
    op: str
    args: str


@dataclass
class Function:
    name: str
    start: int
    end: int
    insns: list[Insn] = field(default_factory=list)
    data: list[int] = field(default_factory=list)     # addresses objdump shows as .word etc.


COND = {"eq", "ne", "cs", "cc", "hs", "lo", "mi", "pl", "vs", "vc", "hi", "ls", "ge", "lt",
        "gt", "le"}
ONE = {"movs", "mov", "adds", "add", "subs", "sub", "cmp", "cmn", "ands", "orrs", "eors",
       "bics", "mvns", "negs", "rsbs", "lsls", "lsrs", "asrs", "rors", "adcs", "sbcs", "tst",
       "uxtb", "uxth", "sxtb", "sxth", "rev", "rev16", "revsh", "muls", "cpsid", "cpsie",
       "nop", "adr"}
LOADSTORE = {"ldr", "ldrb", "ldrh", "ldrsb", "ldrsh", "str", "strb", "strh"}
# Instructions whose first operand is read, not written: lr there is no write to lr.
READS_FIRST = {"str", "strb", "strh", "cmp", "cmn", "tst", "bx", "blx", "push", "stm", "stmia"}
CASE_HELPERS = "__gnu_thumb1_case_"


def run(tool: str, *args: str) -> str:
    return subprocess.run([f"arm-none-eabi-{tool}", *args], capture_output=True, text=True,
                          check=True).stdout


def nregs(args: str) -> int:
    regs = re.search(r"\{([^}]*)\}", args)[1]
    n = 0
    for part in regs.split(","):
        part = part.strip()
        if "-" in part:
            a, b = (int(x.strip().lstrip("r")) for x in part.split("-"))
            n += b - a + 1
        else:
            n += 1
    return n


def base_op(op: str) -> str:
    return op.split(".")[0]


def is_cond_branch(op: str) -> bool:
    b = base_op(op)
    return len(b) == 3 and b[0] == "b" and b[1:] in COND


def target(args: str) -> int:
    return int(args.split()[0], 16)


def insn_cycles(i: Insn) -> int:
    b = base_op(i.op)
    if b in ONE:
        return 1
    if b in LOADSTORE:
        return 2
    if b in ("ldmia", "ldm", "stmia", "stm", "push"):
        return 1 + nregs(i.args)
    if b == "pop":
        return (3 if "pc" in i.args else 1) + nregs(i.args)
    if b == "b" or is_cond_branch(i.op):
        return 2 if b == "b" else 1
    if b == "bl":
        return 3
    if b in ("bx", "blx"):
        return 2
    if b in ("dsb", "dmb", "isb"):
        return 3
    raise ValueError(f"no timing for {i.op} {i.args} at {i.addr:#x}")


def load(elf: str) -> dict[str, Function]:
    """Every code symbol, one Function per address. libgcc's assembly routines carry no size;
    each of those ends where the next symbol starts."""
    sized: dict[int, tuple[str, int]] = {}
    sizeless: dict[int, str] = {}
    for line in run("nm", "-S", "--defined-only", elf).splitlines():
        parts = line.split()
        if len(parts) == 4 and parts[2] in "TtWw" and int(parts[1], 16) > 0:
            start = int(parts[0], 16) & ~1
            if start not in sized or parts[3].startswith("__aeabi"):
                sized.setdefault(start, (parts[3], int(parts[1], 16)))
        elif len(parts) == 3 and parts[1] in "TtWw" and not parts[2].startswith("."):
            sizeless.setdefault(int(parts[0], 16) & ~1, parts[2])
    starts = sorted(set(sized) | set(sizeless))
    funcs: dict[str, Function] = {}
    for k, start in enumerate(starts):
        if start in sized:
            name, size = sized[start]
            end = start + size
        else:
            name = sizeless[start]
            end = starts[k + 1] if k + 1 < len(starts) else start
        funcs[name] = Function(name, start, end)
    by_start = sorted(funcs.values(), key=lambda f: f.start)
    for line in run("objdump", "-d", "--no-show-raw-insn", elf).splitlines():
        m = re.match(r"\s*([0-9a-f]+):\s+(\S+)\s*(.*)$", line)
        if not m:
            continue
        addr = int(m[1], 16)
        for f in by_start:
            if f.start <= addr < f.end:
                if m[2].startswith("."):
                    f.data.append(addr)
                else:
                    f.insns.append(Insn(addr, m[2], m[3]))
                break
    return funcs


class Bounder:
    def __init__(self, funcs: dict[str, Function], survey: bool = False):
        self.funcs = funcs
        self.survey = survey          # list every loop found, bounding each at 1, and go on
        self.loops: dict[str, list[int]] = {}
        self.memo: dict[tuple, int] = {}
        self.active: set[int] = set()
        self.stack: list[str] = []    # the callers, outermost first
        self.context_callers = {k.split("<-")[1] for k in LOOP_BOUNDS if "<-" in k}

    def owner(self, addr: int) -> Function:
        for f in self.funcs.values():
            if f.start <= addr < f.end:
                return f
        raise ValueError(f"no function holds {addr:#x}")

    def bound(self, entry: int) -> int:
        """The worst-case cycles from `entry` to the function's return."""
        key = (entry, tuple(c for c in self.stack if c in self.context_callers))
        if key in self.memo:
            return self.memo[key]
        if entry in self.active:
            raise ValueError(f"recursion through {entry:#x}")
        self.active.add(entry)
        f = self.owner(entry)
        self.stack.append(f.name.split(".")[0])
        result = self.function_bound(f, entry)
        self.stack.pop()
        self.active.discard(entry)
        self.memo[key] = result
        return result

    def loop_bounds(self, name: str) -> list[tuple[int, str]]:
        """LOOP_BOUNDS for `name`; a "name<-caller" entry wins while caller is on the stack,
        the nearest caller first."""
        for caller in reversed(self.stack[:-1]):
            if f"{name}<-{caller}" in LOOP_BOUNDS:
                return LOOP_BOUNDS[f"{name}<-{caller}"]
        return LOOP_BOUNDS.get(name, [])

    def function_bound(self, f: Function, entry: int) -> int:
        insns = f.insns
        index = {i.addr: k for k, i in enumerate(insns)}
        leaders = {entry, f.start}
        if insns and [a for a in f.data if a < insns[-1].addr]:
            raise ValueError(f"data among {f.name}'s instructions at "
                             f"{min(f.data):#x} (a case table?)")
        for k, i in enumerate(insns):
            b = base_op(i.op)
            first = i.args.replace(" ", "").split(",")[0]
            if b == "blx" or (b == "bx" and i.args.strip() != "lr") \
                    or (b in ("add", "mov") and first == "pc") \
                    or (b == "ldr" and first == "pc"):
                raise ValueError(f"an indirect branch at {i.addr:#x} in {f.name}")
            if first == "lr" and b not in READS_FIRST:
                raise ValueError(f"a write to lr at {i.addr:#x} in {f.name}, not by bl "
                                 f"(a computed return)")
            if b == "bl" and self.owner(target(i.args)).name.startswith(CASE_HELPERS):
                raise ValueError(f"a call to {self.owner(target(i.args)).name} at "
                                 f"{i.addr:#x} in {f.name}: a jump table")
            if b == "b" or is_cond_branch(i.op):
                t = target(i.args)
                if f.start <= t < f.end:
                    leaders.add(t)
            if b in ("b", "bx", "pop") or is_cond_branch(i.op):
                if k + 1 < len(insns):
                    leaders.add(insns[k + 1].addr)
        blocks: dict[int, tuple[int, list[tuple[int | None, int]]]] = {}

        def block(lead: int):
            """(cycles, [(successor, or None for a return, and the edge's own cycles)])."""
            if lead in blocks:
                return blocks[lead]
            if lead not in index:
                raise ValueError(f"{f.name}: a branch to {lead:#x}, not an instruction")
            k, cost = index[lead], 0
            while True:
                i = insns[k]
                b = base_op(i.op)
                cost += insn_cycles(i)
                if b == "bl":
                    cost += self.bound(target(i.args))
                if b == "b":
                    t = target(i.args)
                    if f.start <= t < f.end:
                        succ = [(t, 0)]
                    else:                                   # a tail call
                        succ = [(None, self.bound(t))]
                    break
                if is_cond_branch(i.op):
                    t = target(i.args)
                    nxt = insns[k + 1].addr
                    if f.start <= t < f.end:
                        succ = [(t, 1), (nxt, 0)]
                    else:                                   # a conditional tail call
                        succ = [(None, 1 + self.bound(t)), (nxt, 0)]
                    break
                if (b == "bx" and i.args.strip() == "lr") or (b == "pop" and "pc" in i.args):
                    succ = [(None, 0)]
                    break
                if k + 1 >= len(insns):
                    raise ValueError(f"{f.name} runs off its end at {i.addr:#x}")
                if insns[k + 1].addr in leaders:
                    succ = [(insns[k + 1].addr, 0)]
                    break
                k += 1
            blocks[lead] = (cost, succ)
            return blocks[lead]

        def reachable(start):
            seen, todo = set(), [start]
            while todo:
                a = todo.pop()
                if a in seen:
                    continue
                seen.add(a)
                todo.extend(t for t, _ in block(a)[1] if t is not None)
            return {a: blocks[a] for a in seen}

        # Pass 1 finds the loops' headers over the whole function, so they are numbered the same
        # whatever the entry; pass 2 bounds the paths from `entry`.
        whole = reachable(f.start)
        headers: list[int] = []
        self._region(whole, set(whole), f.start, lambda h: headers.append(h) or 1)
        order = sorted(headers)
        expected = self.loop_bounds(f.name.split(".")[0])
        self.loops[f.name] = order
        if self.survey:
            expected = [(1, "")] * len(order)
        if len(order) != len(expected):
            raise ValueError(f"{f.name}: {len(order)} loop(s) at {[hex(h) for h in order]}, "
                             f"LOOP_BOUNDS gives {len(expected)}")

        def bound_of(h):
            if h not in order:
                raise ValueError(f"{f.name}: a loop at {h:#x} seen only from {entry:#x}")
            return expected[order.index(h)][0]

        reach = reachable(entry)
        exits = self._region(reach, set(reach), entry, bound_of)
        return max(c for t, c in exits if t is None)

    @staticmethod
    def _sccs(blocks, nodes):
        index, low, stack, on, out, n = {}, {}, [], set(), [], [0]

        def visit(v):
            index[v] = low[v] = n[0]
            n[0] += 1
            stack.append(v)
            on.add(v)
            for w, _ in blocks[v][1]:
                if w is None or w not in nodes:
                    continue
                if w not in index:
                    visit(w)
                    low[v] = min(low[v], low[w])
                elif w in on:
                    low[v] = min(low[v], index[w])
            if low[v] == index[v]:
                comp = set()
                while True:
                    w = stack.pop()
                    on.discard(w)
                    comp.add(w)
                    if w == v:
                        break
                out.append(frozenset(comp))

        for v in sorted(nodes):
            if v not in index:
                visit(v)
        return out

    def _region(self, blocks, nodes: set[int], entry: int, bound_of):
        """Longest paths from `entry` through `nodes`, every loop collapsed. Returns
        [(exit target, cycles)]: a target outside `nodes`, BACK, or None for a return."""
        comps = self._sccs(blocks, nodes)
        comp_of = {a: c for c in comps for a in c}
        summary = {}   # component -> (its entry, [(target, cycles from its entry)])
        for comp in comps:
            first = next(iter(comp))
            looping = len(comp) > 1 or any(s == first for s, _ in blocks[first][1])
            if not looping:
                cost, succ = blocks[first]
                summary[comp] = (frozenset({first}), [(s, cost + e) for s, e in succ])
                continue
            entries = {s for a in nodes if a not in comp for s, _ in blocks[a][1] if s in comp}
            if entry in comp:
                entries.add(entry)
            # A loop is named by its lowest entry. One with several entries (libgcc's unrolled
            # divide jumps into its middle) is bounded as a whole: every edge from inside it to
            # any of its entries counts against its bound, each costs the longest stretch from
            # any entry to any such edge, and the way out the longest from any entry.
            h = min(entries)
            bound = bound_of(h)
            cut = {a: (c, [(BACK if s in entries else s, e) for s, e in succ])
                   for a, (c, succ) in blocks.items() if a in comp}
            inner = [x for e in sorted(entries) for x in self._region(cut, set(comp), e, bound_of)]
            iteration = max((c for t, c in inner if t == BACK), default=0)
            ways_out: dict = {}
            for t, c in inner:
                if t != BACK:
                    ways_out[t] = max(ways_out.get(t, 0), bound * iteration + c)
            summary[comp] = (frozenset(entries), list(ways_out.items()))
        # the components form a DAG: longest path from the entry's
        succs = {c: [comp_of[t] for t, _ in ex if t in comp_of] for c, (_, ex) in summary.items()}
        order, seen = [], set()

        def visit(c):
            if c not in seen:
                seen.add(c)
                for d in succs[c]:
                    visit(d)
                order.append(c)

        visit(comp_of[entry])
        best = {comp_of[entry]: 0}
        result = []
        for comp in reversed(order):
            for t, c in summary[comp][1]:
                total = best[comp] + c
                if t in comp_of:
                    nxt = comp_of[t]
                    if t not in summary[nxt][0]:
                        raise ValueError(f"an edge into the middle of a loop, at {t:#x}")
                    best[nxt] = max(best.get(nxt, 0), total)
                else:
                    result.append((t, total))
        return result


BACK = -1


def find(funcs: dict[str, Function], name: str) -> Function:
    """The function `name`, or its one GCC clone (`name.constprop.0`, `name.isra.0`): a static
    function called with a constant argument is compiled as such a clone."""
    if name in funcs:
        return funcs[name]
    clones = [f for n, f in funcs.items() if n.split(".")[0] == name]
    if len(clones) != 1:
        raise ValueError(f"{name}: {len(clones)} functions of that name in the image")
    return clones[0]


def bound_cycles(elf: str, roots: list[str]) -> dict[str, int]:
    funcs = load(elf)
    b = Bounder(funcs)
    return {name: b.bound(find(funcs, name).start) for name in roots}


def survey(elf: str, roots: list[str]) -> list[str]:
    """Every loop reached from `roots`: function, header address, source line."""
    funcs = load(elf)
    b = Bounder(funcs, survey=True)
    for name in roots:
        b.bound(find(funcs, name).start)
    lines = []
    for name, headers in b.loops.items():
        if headers:
            where = run("addr2line", "-e", elf, *[hex(h) for h in headers]).split("\n")
            for h, w in zip(headers, where):
                lines.append(f"{name:32s} {h:#010x}  {w.split('/')[-1]}")
    return lines


def main(argv: list[str]) -> int:
    args = [a for a in argv[1:] if a != "--survey"]
    if len(args) < 2:
        print(__doc__.split("\n\n")[1], file=sys.stderr)
        return 2
    elf, roots = args[0], args[1:]
    if "--survey" in argv:
        print("\n".join(survey(elf, roots)))
        return 0
    result = bound_cycles(elf, roots)
    total = sum(result.values())
    for name, cycles in result.items():
        print(f"{name:24s} {cycles:7d} cycles  {cycles / 16:8.1f} us at 16 MHz")
    print(f"{'total':24s} {total:7d} cycles  {total / 16:8.1f} us at 16 MHz")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
