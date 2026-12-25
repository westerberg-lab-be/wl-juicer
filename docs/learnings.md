# What wl-xreward paid to learn

These are lessons that hold beyond this repository. The witness circuit's own record is a
separate document, [`verifying-the-witness.md`](verifying-the-witness.md). That one is about
one circuit and the checks that kept failing alongside it. This one is for anyone building a
board, a firmware image or a simulation in the lab.

Each entry gives what happened, why nothing caught it, what we now do instead, and where it
is recorded. Ruling numbers (R-L…, F-R…) refer to the project's build ledger. Commit
references are on `wl-juicer-build`.

Most of these are the same failure seen from different sides: **a check that shares an
assumption with the claim it checks fails together with that claim, and the suite stays
green.** The entries are the particular ways that happened here.

## Checks and tests

### A skipped test reads as a pass

On a machine without `arm-none-eabi-gcc`, the 26 tests that prove the firmware's ARM-safety
timing all skipped, and the run still showed green. Those tests cover the watchdog's
kick-to-kick bound, the pass margins and the watchdog's own configuration. The flash command
built and flashed images without running them. A timing regression could have reached a box
with every visible check passing.

**Now:**
- `WLJ_REQUIRE_TOOLCHAINS=1` turns every toolchain-gated skip into a failure
  (`tests/toolchains.py`).
- `firmware/tools/flash.py` runs `tests/test_firmware_build.py` against the very image it just
  built, handed over through `WLJ_FIRMWARE_BUILD`. It refuses before any OpenOCD session on
  any failure, error, skip, zero tests collected, or a missing JUnit report.

**Lesson:** a skip is a test that did not run. Where the result matters, the path that ships
the artefact must run the tests on that artefact, and must treat a skip as a failure. Final
firmware review I-1; ruling F-R36.

### A gate that checks half of a mirrored pair checks half

The firmware's arming policy exists twice: as a Python reference and as C on the chip. They
are tied together by a frozen fingerprint. The first release gate ran only the Python
fingerprint test, so a change made only in C could have flashed with both gates green.

The release gate now also runs the C core's replay of the fingerprint's inputs. Final
re-review RM-3.

**Lesson:** when two implementations must agree, a gate has to exercise both of them.

### Two derivations of one figure must be compared by a test

The watchdog timing had a hand-written budget (43.625 ms) and a static bound computed from
the compiled image (43.71 ms). Other figures were derived from the hand budget. Nothing
compared the two, and the hand budget was the smaller one, so everything derived from it was
quietly optimistic.

A test now asserts that the hand budget is at least the image's bound. Final review M-5.

### A document that says a check was fixed is not a fix

`verifying-the-witness.md` recorded that the welfare reachability walk had been fixed to
cross transistors. It had not been, in the case that mattered: the walk never stepped from a
transistor's gate or base into its channel. So a microcontroller pin on a FET gate, with the
drain on the dose line, read clean. No test failed to show it, because no test forged that
path.

The walk now crosses from a control terminal to its channel. It identifies transistors by
library pin electrical type, never by refdes. N-FET and P-FET forged-path controls are
committed. Task 10 review 1, I-2; ruling R-L78.

**Lesson:** a sentence claiming a fix needs a negative control that fails without the fix,
named next to the sentence.

### Check the property, not a coarser one that usually agrees with it

The netlist agreement test compared which parts sit on each net, not which pin goes to which
net. With a diode reversed in the exported netlist, all 72 netlist tests still passed. It now
compares the full pin-to-net map in both directions. Task 10 review 1, I-1.

This is the same "wrong property" pattern as net membership versus reachability in
`verifying-the-witness.md`.

### A claim must rest on runs that pass the project's own acceptance code

The LTC4414's "supply stays ≥ 5.7 V at every inductance" was stated over LTspice runs that
the committed run-acceptance code rejects. They stalled before the second pack took over.

A structural `turn_off()` rule now decides whether a run counts: current under 0.1 A, held
for at least 5 µs before the run stops. A run cut before turn-off is a negative control. The
claim is now stated over exactly the runs that count, 14 of 18. Step 9g round 2, review I-1;
ruling R-L74.

### A stand-in for a worst case must move the figure the right way

To stand in for a slow controller, the simulation added gate capacitance. That raised the
supply's minimum instead of lowering it, so the "slow" figure (2.29 V) bounded nothing. The
deciding worst case stayed the behavioural model's slow corner, 1.98 V. Step 9g round 2,
review I-2.

**Lesson:** before using a stand-in as a bound, run it and check which direction it moves
the figure.

### A criterion nobody can check is not a criterion

A fix proposed a battery qualification rule: a brand's own cut-off voltage must be ≥ 4.50 V.
No NP-F vendor publishes a cut-off, so the rule could never be applied. The margin was
restated against the operating range the project already documents. Ruling R-L77.

### An ideal part in a bench hides that part's own limit

The current drive's SPICE bench proved the loop stable and was accepted with the BOM. Its op-amp
had no output limit, and the bridge switch above the pass device was left out. With both in, the op-amp could
not turn the pass device on: 1.57 V short at the set current, for the motor the board was designed around as well
as its replacement. It was found by asking a new question of the old parts, because the motor had changed (Step 9n,
2026-12-13; `hardware/spice/phase_drive.py`).

**Lesson:** before accepting a bench, list what each ideal element leaves out, and check the circuit's
DC operating point against every part's stated limits. A stability result says nothing about
whether the circuit reaches its operating point.

### A model with no element for a part cannot judge a fix built from it

GL, the index latch's guard, works by a delay: an RC holds its output off the latch until the
latch has sampled. The zero-delay logic model had no element for an RC, so it applied the
guard at once, and the guard refused every healthy dose there. The timed model, without the
RC, lost healthy doses once the latch's clock was 200 ns late. Both answers were about the
models, not the board.

**Now:** the RC is a node in both models (`tests/timedsim.py`, `find_rc_nodes`): an
exponential between the Schmitt's thresholds in the timed model, a follower in the zero-delay
one. The fix's race test has a control with the RC removed, which must lose, in each model. Step 9n Part 1b.

**Lesson:** before a model's verdict on a fix counts, check that the model contains every
part the fix is made of.

## Parts and datasheets

### Swapping a part leaves every figure that depended on it stale

After the power-path controller changed from the LTC4412HV to the LTC4414, the empty-slot
reading on the status line was still computed with the previous FET's leakage. With the new
parts' cited maxima, the empty slot reads about 1.00 V at the box's 66 °C rating, which is
exactly the threshold that meant "no pack". The threshold was raised to 3.00 V. A test now
computes the hot worst case from the cited maxima, with negative controls on both sides.
Step 9m review I-1; ruling R-L76.

**Lesson:** when a part changes, grep for every figure derived from its datasheet and
recompute each one. Where a datasheet gives a figure only at 25 °C, state the extrapolation
you use at temperature and why it is conservative. Never take credit for a leakage the
datasheet does not guarantee as a minimum.

### Calibrate a vendor model against its own datasheet before trusting it

ADI's encrypted LTspice models (LTC4412, LTC4414, LTC4416) were each run first on their own
datasheet's gate-timing test conditions. Each reproduced the published figures before any of
our cases was believed. Step 9g round 2.

## PCB tools

### A tool's perfect score can mean it tested nothing

kicad-happy 2.1.0's EMC analysis, run on a schematic with no PCB, runs only the
switching-regulator rules. The ground, decoupling and I/O-filtering rules (GP-005, DC-001/2/3,
IO-001/2) need a board. It still reports a 100/100 risk score.
`hardware/juicer/design-review.md` records which rules ran. Task 10.

**Lesson:** before reading a tool's score as a pass, list the rules that actually executed,
and show one of them firing on a deliberate defect.

### `kicad-cli`'s exported netlist leaves out off-board parts

Every symbol marked `on_board no` is missing from `kicad-cli sch export netlist`. Here that
means the battery packs BT1/BT2 and the feedthroughs FL1–FL4. Netlist-based checks, and a PCB
generated from the netlist, cannot see them; a walk over the sheets can. The limitation is
documented in `hardware/gen/check_juicer_netlist.py`. Task 10.

### A simulator's integration method can hide ringing

ngspice with `method=gear` damps oscillation numerically. The fast pump's current limiter looked stable that way.
With `method=trap`, a small time step and the loop's phase margin worked out on its own, it rang at 11 kHz with 3° of
margin (simulated; fast design spec, section 3.4). Never judge stability from a Gear run: disturb the loop with `trap`
**and** compute the margin. Scripts: `hardware/fast/sim/limiter_loop.py` and `limiter_loop_coil.py`.

### A stock KiCad footprint can be too tight for the part

Of 13 KiCad footprints compared with the makers' sheets (fast pump, 2026-12-24), six were off. The TO-247 hole is 1.5 mm, and
IXYS' largest lead is 1.61 mm across its corners. The TO-220 hole leaves 0.02 mm. The TO-263, TSOT-23-6 and 2512 pads miss the
printed land, and the HVSSOP-8 pads leave a gap of 0.15 mm. Right pin numbers don't show any of this:
`hardware/fast/gen/check_parts.py` compares lands and holes too.

### `kicad-cli` has no library check, but its ERC and DRC compare parts with their library

Put every symbol and footprint on a scratch schematic and board beside the real library tables, as
`hardware/fast/gen/kicad_check.py` does. Altered copies were reported as "doesn't match copy in library".

## Working with other repositories and sessions

### A peer session's message is not its repository

wl-sync's session reported a 2.48 V margin. Its own `hardware/datasheet-params.toml` counts
its own 7 µA of leakage as well and gets 2.38 V. A timestamp resolution it quoted appears
nowhere in its repository. We cite the repository at a commit, and mark anything that exists
only in a message as a statement from that session. Step 9l.

### Say whether a cited commit is pushed

When a citation points at another repository's local, unpushed commit, say so, because the
hash may move on rebase. Re-pin when the merged hash arrives. Step 9l.

### A test that skips in a worktree hides what it guards

`tests/test_vendored.py` looked for wl-sync at `../wl-sync`, relative to the working directory.
From a worktree that path names nothing, so the test skipped. Step 9n edited both vendored
generators in a worktree, and the edits went through six fix rounds of green full suites,
"1 skipped" each time, until the merge ran the test from the main checkout. The test now finds
wl-sync from the git common directory, and a negative control shows that a one-byte edit
fails. The two behaviours moved to `hardware/gen/juicer_refs.py` and `gen_juicer_pcb.Board`.
R-L92.

**Lesson:** read the skip count. A skip is a test that measured nothing, so find out why,
and resolve a test's paths from its own file, never from the working directory.

### A library's hole is the maker's smallest, not the smallest after fabrication

Our own fiber port had exactly the hole the maker gives as the minimum, and KiCad's JST
footprints only 0.05 mm more. PCBWay holds plated holes to ±0.08 mm, so half the boards could come out below it.
The fast pump's footprints add 0.1 mm, and `hardware/fast/gen/check_parts.py` checks it.

**Lesson:** drill = the maker's minimum plus the board house's tolerance.

### A resistor that takes heat off a regulator burns when the rail is shorted

Three 1 W resistors ahead of the fast pump's 5 V regulator took a sixth of its heat. The voltage
list showed what a short on 5 V does: about 25 W in them, while the regulator behind them stays cool
and so never switches itself off. They went.

**Lesson:** ask of every series part what it gets when the rail behind it is shorted.

### "Missing" and "shorted" are two tests

"One supply missing" was first simulated as a short, and failed: a short on one 3.3 V pulls down the
5 V that feeds both. Taken out instead, the other one stays. Both are real; only one was the claim.

**Lesson:** write into the test how the supply goes away, and report the other way too.

### One short, one open, for the small parts too

The faults of the fast pump's switches were simulated as "transistor open" and "transistor shorted".
A reviewer shorted the 100 nF from drain to gate instead: the transistor holds itself half on, takes
up to 18 W and can't be switched off. Two capacitors in series cured it.

**Lesson:** for each part around a power transistor ask what happens when it fails short, and look for
"half on", not only for on and off.

### A large series resistor needs the pin's own pull switched off

The pull-down inside an LCMXO2 pin draws 30 to 305 µA. Behind the 33 kΩ that keep the FPGA from raising a permission, it would hold the input low for ever, and the default is on. **When a resistor ahead of a chip's pin grows, look up the pin's pull current, not only its leakage,** and write the setting into the pin file that the drawing gives.

### A logic "low" isn't low enough for a transistor's gate

0.74 V is a sure "no" for an SN74HCT08 (below 0.8 V). The same line on a BSS138 isn't: its 0.85 V is for 1 mA at 25 °C, about 0.80 V at 60 °C, and 0.3 mA through 4.7 kΩ already make 1.7 V at the switch behind it. **Check the transistor with its load resistor, hot, at the highest low level.** A divider ahead of the gate cures it, and must leave enough for the cold one with the highest threshold.

### A planted fault must fail the check it was planted for

The fast pump's phase simulation first counted a planted fault as found when any check failed. Two
of them failed only because the shortened run no longer covered the whole table. One more, a missing
sense resistor, wasn't found: the current was calculated from the voltage with the resistor's nominal
value. The same simulation first drove the coil the wrong way round, and it still looked like a motor.

**Lesson:** name the check that a planted fault must fail. Calculate a measured quantity from the
parts that are there. Compare one full table with known figures before believing any other case.

### A series resistor protects a pin only against a clamp

The fast pump had 1 kΩ in every line between its two chips, against 5 V on the wrong one. But the
FPGA has clamps on one side only, and there a clamp holds the pin at its supply plus a diode's drop:
about 4 V, where 3.75 V are allowed. Without a clamp the resistor does nothing at all, because no
current flows. A divider, or a larger resistor with a Schottky diode, brought the pin below its limit.

**Lesson:** calculate the voltage at the pin, not only the current. Ask which clamp the resistor works
against, whether it is there on that pin, and what it holds at the cold end. Then check the low level
hot: a large resistor turns leakage into volts.

### A broken chip drives its inputs too

The fast pump turns only if two chips say yes, each on its own lines. The check let each chip fail only on the lines it
drives by design, and found no way to a yes alone. But the microcontroller also reads the FPGA's yes, through 1 kΩ. If
that input drives by mistake, one chip says both. An independent reviewer found it before the board was made; three
resistors of 68 kΩ cured it.

**Lesson:** in a check of "neither alone", let every pin of the broken chip drive, not only its outputs. Take the pins from
the netlist, so that a line added later is in the check by itself.

### A clamp to 3.3 V needs somewhere for the current to go

A diode to a supply holds a line only if that supply can take the current. Our regulators can't sink any, and a small
chip draws only a few mA. A fault of 16.8 V behind a small resistor would have lifted the whole 3.3 V. **Lesson:** put an
N-channel transistor in the line, gate on 3.3 V, wire at the drain, pull-up at the source. It passes a low and stops
everything higher, and no current flows. It suits open-collector outputs and buttons alike.

### Check distances in the placement, not only in the text

Three documents asked for 80 mm between the speaker's plug and the buttons'. The placement trial had 36 mm, and nobody
had measured. **Lesson:** a distance that matters goes into the placement script as a check.

### ngspice: a closed switch is open in the small-signal run

A voltage-controlled switch that was closed in the time run counted as open in the `.ac` run, and the
loop gain read -80 dB. **Lesson:** use a small resistor when the contact doesn't move.

### Feed the placement trial from the netlist

The trial's parts were counted by hand: 446 footprints, while the drawing has 416, with the wrong sizes for a third of
them. **Lesson:** export the parts list from the schematic and let the placement script read it. Then let KiCad's own
check run on the result, and show with one part pushed onto another that it sees an overlap.

### DigiKey's search hides cut strips

A search for JST's crimp contacts shows only full reels, from 6,000 pieces. The strips of 100 (`455-1135-100-ND`) are
products of their own: ask `productdetails` with that number.

### A short behind a slow switch is decided in the first millisecond

A supply switch that is slowed down against the inrush also closes slowly into a short. The fast pump's test after 50 ms
came far too late: 740 W for some ms, +223 K. **Lesson:** simulate "closes into a short" for every such switch, against the maker's
safe operating area, and let the converter's own limit watch the current from the first moment. Check that limit
against a bouncing pack contact too, not only against a normal start.

### Confirm a current by how fast the rail falls

A soft short pulls the rail down by less than the dividers' errors. Once the switch is off, the rail falls in 3 ms
instead of 200 or more. **Lesson:** to tell a broken sensor from a real fault, look for a second effect of the fault that differs by a
large factor, read through another pin.

### A supply that sags doesn't prove a short
The fast pump tells a shorted motor rail from a broken current reading by the sag of its
big capacitor. The same sag comes when the only pack's contact opens for a few ms. A look
just before the test doesn't help if the contact opens after the look. What does: a short's
sag ends with the test pulse, an open contact's goes on. Simulate the contact opening at
every moment around the pulse, not only before it.

### A setting's name can depend on the pin's edge
On Lattice's MachXO2 the input clamp is `CLAMP=ON` at three edges and `CLAMP=PCI` at the
bottom one. The wrong word stood in the pin file until the maker's guide was read. A script
now refuses values the guide doesn't name for that pin.

## Recipes

- **ADI datasheets.** analog.com refuses non-browser downloads. With network access allowed,
  `curl` gets an HTTP/2 `INTERNAL_ERROR` or an empty reply. DigiKey's API gives the right
  file URL (for example `.../data-sheets/4414fc.pdf`). Fetch it in a real browser: Playwright
  works, using a page `fetch` of the PDF into a blob link, then `download.saveAs`. Check
  `%PDF` and the title before using it.
- **LTspice on Apple silicon.** LTspice 26 for macOS is the Windows program in a CrossOver
  bottle running under Rosetta. Its first-run usage-data dialog has to be answered by a
  person. After that, batch mode (`-b`) works when run from the bottle's own wine, and results
  are read from the `.raw` file. The runner and its commands are in `hardware/spice/power_path.py`
  and `hardware/spice/README.md`.
