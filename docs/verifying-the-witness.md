# Verifying the witness

Read this before changing anything in `_place_witness()`, `tests/test_witness_logic.py`, or
the reachability check in `tests/test_netlist.py`.

## Why this circuit gets its own document

There is **no lick detector and none planned** (design spec §6). The witness line is the only
evidence that a reward reached the animal. A dose pulse that is wrong is not a logged error —
it is a welfare record that says an animal was rewarded when it was not, and nothing else in
the system will ever contradict it.

That is why the supervisor MCU has no electrical path to `DOSE_PULSE` (§4.3), why the
completion test is built from discrete logic rather than firmware, and why this file exists.

## The one thing that has gone wrong, eighteen times

Across the whole build of this circuit, **not once has the circuit been carelessly built.**
Every defect that survived into a commit survived because **a check encoded the same
assumption as the claim it was checking**, so the check and the claim failed together and the
suite stayed green.

A reviewer put it better than we can:

> A green run of a suite that shares its model with the claim is another instance of the
> pattern, not evidence against it.

The instances, grouped by how the check failed rather than by what it missed:

| Kind | What happened |
|---|---|
| **Wrong property** | The supervisor-isolation test asserted net *membership* — no MCU refdes on the net named `WITNESS_OUT`. The property is *reachability*: the MCU drove the mux's armed input through two buffers and never appeared on that net. The board shipped a forgeable witness and the test passed. |
| **Wrong property** | The reachability walk, once written, treated a transistor as a dead end in both directions (KiCad types drain/source `passive`, and `passive` is neither a driver nor a sink). An MCU pin on a FET gate with the drain on `DOSE_PULSE` reads clean. The same walk was also defeated by laundering through a net the walk had been told to cut at. *Corrected 2026-12-08:* this row read as if the transistor case had been fixed, and it had not. Step 9g taught the walk to cross a transistor's channel, drain to source, but never from the gate into it, so the case named here still read clean. Task 10's review 1 (I-2) found it on 2026-12-08, with an N-FET (Q20) and with a P-FET driving the line HIGH from `VBAT` (Q3's shape). The walk now crosses from the control pin (gate or base) into the channel. It recognises a transistor by its library pin types: no driving pin, an `input` control pin and at least two passive pins. Both forges are committed controls, on the netlist and on the sheets. |
| **Wrong property** | C1's rule, amended at Task 9d Step 8g to "every non-clock path from the index ends at the samplers' arming inputs", was checked by a graph walk that did not cross passive parts. The claim was *every* path; the walk checked every path through active devices. The defect the rule exists for, rebuilt through one series resistor — the ordinary way to bring a cable signal to a gate — passed it. The walk now crosses two-pin passives, and the resistor rebuild is its negative control. |
| **Missing axis** | A 260-configuration sweep reported 0.0000 % under-delivery while the build it tested certified up to 46.5 %. Every configuration sat at rest phase ≈ 0; none ran through the interior of the band the design documented as safe. |
| **Missing axis** | A 2280-configuration sweep had no *direction* axis. `Bench.dose()`'s shaft advance was never negative, so the model enforced monotone rotation — strictly stronger than the physical premise it stated, and it deleted the failure mode in which a jammed rotor rings across the index. |
| **Missing axis** | The closure grid never started a dose with the rotor *behind* the index window. It shared the claim's own assumption that the rotor starts the dose at the index, which the closure took as `p = 0` from a premise that gives only `p ≤ 0`. So nothing tried the one route there that runs inside the dose: the dose's first transition going backwards. That edge is the one that raises the line, and so arms the direction samplers, which made it the one edge they could not see. A first count backwards out of the window, crept back in late, was certified having turned nothing, under every delay model. |
| **Missing axis** | The harness's rotor reached every commanded position in that position's own sub-tick. A loaded stepper trails its field by its load angle, a sizeable fraction of a step. On the instant rotor the one-count index window was always crossed between two step-clock edges, never across one. So a candidate fix whose hold was timed from the end of that crossing behaved exactly like the board without it on 5 580 of 5 580 stop-ring runs, and was reported as costing nothing, structurally. With the rotor a quarter to three quarters of a step late, about one rest in eight has its crossing straddle an edge, and there the candidate refused the next dose like the costlier option it was being preferred to. A reviewer's copy of the harness with a delayed rotor found it. `Bench(rotor_lag=...)` is now an axis. |
| **Missing axis** | The harness derived the index `Z` from the same floored count as `A` and `B`, so `Z`'s edges sat exactly on `A`/`B` count boundaries — the premise P-INDEX states, made true by construction where nothing could violate it. The placed fix (W′) held the samplers armed for a *time* after `Z` fell, and so needed `Z`'s lower edge to coincide with the `A`/`B` boundary in *position*: with it 0.02 count inside the window's count, a rotor that rested in the gap longer than the hold crossed the boundary unarmed, and a late creep was certified. A reviewer's encoder with `Z` computed from the real shaft position found it, and the same axis then showed the sub-count residual every board shares, at *both* edges. `Bench(index_edges=...)` is now an axis, and the fix that replaced W′ (NB) is held by position. The residual itself was then described, and pinned, by one route only: every case of its pin started from a `PRIME` rest in `Z` and added a *settle* across the `Z` edge, as the text said it arises. The board's own parks leave the rotor in the same gaps with no settle at all — the `PRIME` park in an upper gap, a `PURGE`'s park in a lower one — and the placement review's random hunt found 19 such runs certified, on NB and on the board before it alike. The residual was then stated and pinned by three routes (settle, `PRIME` park, `PURGE` park), with `PRIME` after `PURGE` named as closing the third and only the third — and those were not all of them (the next row). |
| **Missing axis** | Every route the residual was stated by arrived *through* `Z`: a settle, the `PRIME` park, a `PURGE`'s park, each leaving the rotor in a gap beside an edge it reached from inside the window. Closure step c4 — a rotor that leaves the window forwards must come back from above, and a Z rise with `v < 192` clears `IDX_TICK` — was argued only for a re-entry *between* doses, and no case moved the rotor backwards between doses with NEAR already cleared by a forward pass. So nothing tried the approach from above: a forward overshoot past channel `B`'s first forward edge after `Z` falls (which clears NEAR), then a rest, unarmed, in the count that holds `Z`'s upper edge; the next dose stalls, and its sag back into `Z` by under a count is honoured. The review of G's design pass (G gates the `v ≥ 192` term on NEAR) found it by moving the rotor back between doses: it forms after every stop at every rotor lag measured, NB and the board Step 8g started from both certify it, and each event costs one revolution (50 µL). G closes only the routes through `Z`. The residual is now stated by four routes, with the upper overlap (`hi > 0`, the band (1 + hi, 2)) beside the three gaps, and the approach from above is pinned, with a `hi = 0` cell it must refuse (ruling R-L47). GL, placed at Step 9n Part 1b, closes all four by position: a latch set while `Z` is HIGH and cleared only by a forward `B` edge of each polarity, so it is set at every `Z` rise the rotor reached without going forward past `Z` since it was last there. Each pin was flipped to "refused", and each keeps the board without GL as the control that still certifies. |
| **Missing axis** | Every price measurement of the same fix rang the rotor at the stop of a *dose*, and none at the stop of a `PRIME` park — where the board without the fix is not armed at all and the fix was. The price the fix was chosen on left out its largest term: a fast one-count ring at the park's stop lost the next dose at nearly every rest, and a second `PRIME` rang the same way. The price pins now ring all three stops (a dose's, a `PRIME` park's, a `PURGE`'s park then the `PRIME`), and slow settles as well as rings. |
| **Missing axis** | Every encoder in the harness had an index one quadrature count wide, because the part then chosen stated it (Step 9n, 2026-12-13). The pump was changed to one whose data sheet gives no width, and the whole suite still passed. Swept, the width splits the claims in two: a false dose is never certified at any width from half a count to 400, but at three counts or more nearly every dose after a ring at the stop is *refused*. `tests/test_index_width.py` is the axis. An index gate (`Z` with `A` and `B`) brings two to four counts back to one; used on an index wider than four counts it certifies doses that never happened, so its links move only after the width has been measured. |
| **Wrong constant** | The gate-level simulation set `ALIGNED = CPR − 1`, putting the index window one quadrature count *before* the rest angle, while §6.1 instructed the builder to put it *on* the rest angle. The suite never once exercised the configuration the design tells you to create — and in that configuration the stall watchdog was switched off entirely. |
| **Wrong model** | `Sim._settle()` runs combinational logic to a fixed point before any latch reads its inputs. Its docstring calls this a correctness fix: "No latch ever sees an unsettled gate." It does not resolve races — **it abolishes them**. The completion reset beats the stall trip by 26 ns on datasheet typicals (16 ns since Step 9n's index gate; 31 ns since its fix round 1's encoder input filter, which is slower falling than rising, and up to 119 ns at the filters' worst spread), and no test in a zero-delay model could ever see it. |
| **Wrong model** | GL is set by the same `Z` rise that clocks the index latch, so it relies on a delay: the latch must take its `D` before L arrives. The zero-delay model had no element for an RC, so it applied L at once, and GL refused every healthy dose there. A timed model without the RC lost healthy doses with the latch's clock 200 ns late. The RC is now a node in both models (`timedsim.find_rc_nodes`): an exponential with VT+ and VT− in the timed model, and a follower at the end of each tick in the zero-delay one. GL's race test moves the latch's clock 2.3 µs late, and its controls remove the RC, one in each model. |
| **Wrong model** | `Bench.dose()` counted the dose window in wall-clock commanded steps. The board gates its dose counter with `ARM`, which a button press holds low — so every button-press-during-a-dose test ran on a timeline the board cannot produce. |
| **Wrong model** | A rebuilt rotor loop made the trajectory a function of dose steps consumed, which freezes the rotor through the idle tail — exactly where "late, not absent" lives. Every test passed, and the negative control silently stopped reproducing its own defect (below). |
| **Wrong model** | `Bench._one_step()` read `DIR` on every sub-tick. The step translator is a synchronous up/down counter: it samples `DIR` at the step edge and its outputs change only there, so a real rotor finishes every step in the direction it started. When a `PURGE`'s park cleared `PARK` partway through its last step, the modelled rotor turned round and came to rest on the index; the real one comes to rest up to seven counts behind it. The model hid a route to certifying a dose that turned almost nothing (creep back in late after a `PURGE`) and a refusal of the next healthy dose, and one test asserted the turn-round's own result as the invariant the turn-round was breaking. |
| **Vacuous check** | The check said to catch a missing power-up clear passes identically with the defect present and absent: a zero-delay settle transient clears the latch either way. |
| **Contradicted check** | `test_a_purge_parks_the_same_way_running_backwards` held `direction = -1` through the park loop, modelling a reverse park the board does not perform — asserting a behaviour the schematic contradicts, in the test named for the case. |
| **Unchecked invariant** | A cross-sheet reference-designator collision passed ERC, the netlist contract tests *and* the reachability walk. Nobody had ever checked that two sheets do not use the same refdes, because it had always been true. |

## What follows from that

**1. The rotor model is part of the proof.** `Bench.dose()` is not test scaffolding; every
constraint in it is a premise of the closure. Motion is forward; motion is uniform within a
phase; a stall is exact; the dose window is wall-clock; gates have no delay. Each of those was
load-bearing and none was written down until it failed.

So: **every premise the closure depends on is named in `_place_witness()`'s own argument, and
each has a test that violates it.** A premise no test can violate is not a premise, it is an
assumption.

**2. A zero-delay model is the wrong tool for this circuit.** It is right for logic and wrong
for correctness that turns on which of two paths arrives first. Keep it for what it is good
at; the timed model is where the completion claims live. Per-device delays come from the parts
actually placed, cited to the manufacturer's own datasheet, and claims hold at typ **and** max.

**3. A documented-and-accepted bound needs a sweep through its interior before it is
accepted** — because documenting a bound is exactly what stops anyone from looking at it
again. The 46.5 % hole lived inside a band the design described as safe.

**4. Every negative control must fail without its fix, and must not pass for free.** Two
controls here were discovered to be passing by accident: with only their own mechanism
disconnected, a *different* mechanism refused the case anyway. Check both directions — disable
the fix, and disable everything else. Placing GL (Step 9n Part 1b) failed 21 tests, most of them controls, at
once: GL refuses families b and c, rings across the index and the race rings too, so each
control that removed only its own mechanism was refused by GL. Every control now starts from
the board without GL (`without_gl`), and the redundancy is recorded rather than hidden — on
the cheaper-decode grid, with GL placed, the one-sampler (x1) decode leaves no hole.

**5. Prefer structural arguments to thresholds — and when one fails, change the domain rather
than the number.** Three successive closures were timing heuristics — a floor, a window, a rate
— and each left a residual shaped like "some ring rate defeats it", because a timing argument
has a rate axis and a ring has a rate.

Both closures that held did the same thing instead. *Direction:* the index window is one
quadrature count wide (measured or gated to it, since Step 9n), so both its edges are count boundaries, so a ring either produces no
index edge at all or crosses a boundary backwards — no rate, amplitude or threshold in the
argument. *The trip/reset race:* the obvious repair shortened the trip path by one gate, which
wins by 2 ns at typicals and loses by 24 ns under a uniform delay model — a coin-flip dressed
as a fix. The repair that held moved the reset out of the encoder's edge domain through a
two-stage synchroniser, so the margin is one step-clock period rather than nanoseconds. One
stage is not enough, and the first written reason was a correct bound stated as if it held
everywhere. At the worst clock phase one stage subtracts exactly one flip-flop clock-to-Q
from the race margin, and what is left (40 ns at the datasheet maxima, about 23 ns since Step 9n's index gate, and 67 ns since its fix round 1's input filter, up to 126 ns at the filters' worst spread) still clears the latch;
outside one narrow band of phases it holds the reset past the trip, by up to a full period.
No test could check either half: the timed model applied every input of a sub-tick at one
instant, and at that one clock phase a single stage refuses every race ring two do. The
difference lives on an axis nobody had added — how far the encoder edge leads the step-clock
edge — and a board with one stage certifies 15 of the 36 race rings once the clock edge lands
inside the race. `tests/test_timed_model.py` section 6 sweeps that axis; `_place_witness()`
has the arithmetic.

When a fix needs a number tuned, the property has not been found yet.

**6. Count parts every time, do not copy the count.** Package count went 34 → 44 across three
fix rounds, a few per round, with nobody adding them up. Two separate documents carried stale
figures, including — twice — the paragraph whose purpose was to catch stale figures.

## If you are changing this circuit

- Run the timed model, not only the zero-delay one.
- Add your axis to the sweep before you add your mechanism, and check the grid you trimmed
  against the grid you did not.
- Write your premise down where the argument lives, not in a commit message.
- Assume the next defect is in your check. It has been, every time.

The eleventh instance was caught by rule 4 and nothing else. A rebuilt rotor loop made the
trajectory a function of dose steps consumed, which freezes the rotor through the idle tail —
exactly where "late, not absent" lives. Every test passed, **and the negative control silently
stopped reproducing its own defect.** Only running the control with its fix removed caught it.
