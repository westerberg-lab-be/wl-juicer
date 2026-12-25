# wl-juicer design spec

> **Parked as the fallback, 2026-12-24:** the faster design is [`2026-12-24-wl-xreward-fast-design.md`](2026-12-24-wl-xreward-fast-design.md), on paper only.

**Written 2026-09-12.** A metered-dose peristaltic reward device for the primate rig,
replacing the Crist Instrument gravity-feed solenoid dispenser.

Every claim below about another repository was checked by opening that repository's own
files and reading the passage relied on, per this repo's `CLAUDE.md`. File paths are cited
so the next reader can re-check rather than trust. Nothing here has been fabricated,
assembled or measured — see §13.

> **Step 9n (2026-12-13) changed the pump, the dose time and the step clock.** The owner chose the
> Boxer 9QX, part number 9802.740, with its own NEMA 14 motor and encoder, and a nominal dose of
> **300 ms** (it was 200). So:
>
> | | Until Step 9n | Now |
> |---|---|---|
> | Step clock | 1000 Hz, 4.096 MHz / 2¹² | **675 Hz**, 11.0592 MHz / 2¹⁴ |
> | One step | 1 ms | **1.4815 ms** |
> | One revolution, on the board | 200 ms | **296.30 ms** |
> | One revolution, **published** | 200 ms | **300 ms** |
> | `T_fault`, 1 to 4 revolutions | 400 / 600 / 800 / 1000 ms | **500 / 800 / 1100 / 1400 ms** |
> | Minimum dose, 1 to 4 revolutions | 103 / 303 / 503 / 703 ms | **152.6 / 448.9 / 745.2 / 1041.5 ms** |
> | Gap after a dose | 50 steps, 50 ms | **34 steps, 49.6 to 51.1 ms** |
> | Highest sustained rate | 4.0 doses/s | **2.88 doses/s** |
> | Encoder | 400 PPR, 8 counts a step, `Z` one count wide (stated) | **200 PPR, 4 counts a step, `Z` width not stated** |
> | Coil, per phase | 5.6 Ω, 3.08 mH | **2.7 Ω ±10 %, 4.3 mH ±20 %** |
>
> Where a paragraph below gives a step count, it still holds. **Where a dated paragraph written before
> Step 9n gives milliseconds for a step count, multiply by 1.4815.** The logic counts steps, and no
> step threshold moved. The clock's numbers have one source, `wl_juicer/witness.py`, and
> `tests/test_step_clock.py` compares the board and the published note with it.

---

## 1. What this is, and what it replaces

A sealed, battery-powered, shielded box containing a stepper-driven peristaltic pump head.
**One BNC in, one BNC out.** Every rising edge on the input delivers exactly one calibrated
**50 µL** dose. Every dose *actually delivered* emits one pulse on the output.

It replaces a Crist gravity-feed dispenser (bottle + solenoid + interface box). The two
failures being designed out:

- **Air bubbles stop flow.** A gravity head of ~20 cm of water is ~0.3 kPa. The Laplace
  pressure of a bubble lodged in a narrow tube can exceed that, so flow stops entirely. A
  positive-displacement pump generates many times that and pushes the bubble through.
- **Calibration drifts.** Gravity delivery rate depends on fluid resistance, which changes
  as biofilm accumulates. Published work on liquid reward delivery notes both the drift and
  the non-linearity of valve-open-time versus volume at small volumes.

Both failures are *silent* in the current system: nothing in the record distinguishes a
delivered reward from a commanded one. Making that distinction recordable is as much the
point of this design as the pump is.

### 1.1 Prior art considered

- **Mitz 2005**, *A liquid-delivery device that provides precise reward control*
  (J Neurosci Methods; PMID 16168492) — pressurised reservoir, solenoid, on-board
  calibration tables with interpolation, calibrated directly in mL. The precision
  reference. **Rejected** as an architecture: a pressurised reservoir meters by *time*, and
  this design requires metering by *displacement* (§3).
- Automated macaque training rigs drive juice peristaltic pumps from an Arduino + L298N
  H-bridge (PMC13220691) with no timing or noise characterisation. Establishes that
  peristaltic juice delivery for NHP works; contributes nothing to the hard parts.
- Typical NHP reward volumes in the literature are **0.08–0.17 mL** per trial, and
  MonkeyLogic's manual reward defaults to a 100 ms pulse. Both informed the 50 µL dose.

---

## 2. Interfaces

### 2.1 Inbound — from `wl-sync` `J6`, "Reward driver out"

Read from `wl-sync/hardware/gen/gen_breakout_taskpc_digital.py`
(`_place_reward_or()`, and the `FINDING M3, 2026-08-16` comment block):

| Property | Value |
|---|---|
| Source | 74HCT32 OR gate output (`RWD_DLVR`), +5 V logic |
| Polarity | **Active-HIGH**, idle LOW, pulses HIGH |
| Series impedance | **100 Ω** (`R203`) between gate and BNC centre pin |
| Shell | `DGND` (sync-box digital ground) |
| Manual-button path | fixed **~199 ms** one-shot (74HCT123, `U69`) |
| Task-PC path | `RWD_CMD`, width set by the controller |

`R203` exists because that pin's problem is fault current, and its justification is
explicit: *"into a solenoid driver's own high-impedance logic input it costs nothing."*
**This design honours that premise** — §4.1 presents ~4.9 kΩ, so the 100 Ω costs 100 mV.

`wl-sync`'s `hardware/README.md` also records that **MonkeyLogic's `RewardPolarity` must be
`HIGH`** to match that board. Unchanged by this design.

**We are edge-triggered. Pulse width carries no information to this device.** See §3.

### 2.2 Outbound — the witness line, to `wl-sync` `J5B`

> **Step 9o Part A (2026-12-14): the witness leaves on a fiber.** The owner's decisions are
> recorded in `hardware/juicer/design-review.md`, "Owner's answers since the sign-off".
>
> - **Unchanged:** the line's states, widths, `T_fault`, `min_dose` and the configuration frame
>   in this section.
> - **What carries them:** an HFBR-1414TZ (`U206`) that is **lit for LOW** (armed, healthy, idle)
>   and **dark for HIGH**. It is switched by `Q201` from `U205`'s inversion of `WITNESS_OUT`.
>   Dark is also what a powered-off box, a cut fiber or an empty port shows, so each of these
>   still reads as a fault.
> - **What no longer applies:** "How the LOW is made", `U9`, `NT2`, `J5`, the braid, and the
>   10–47 kΩ / 10–18 kΩ pull-up ranges below.
> - **The far end's pull-up** is now set by the receiver's guaranteed 250 µA dark leakage
>   (typically 5 µA): ≤ 3.94 kΩ to 3.3 V, or ≤ 10.4 kΩ to 5 V for an input with V_IH 2.0 V
>   (`docs/fiber-interface-draft.md` §2.2).
> - **Ready, and queue empty (fix round 2; re-review 1, I-7; ruling R-L95).** The lit interval
>   between queued doses is the inhibit (33.5–34.5 steps) plus the next dose's onset: up to a step
>   to the first commanded edge and up to a step to the first quadrature transition. That is **at
>   most 54.2 ms** with a rotor in step (54.16; published as 54.1 until Step 9t fix round 3). A rotor that does not start keeps the line lit until it is
>   forced dark at v = 96: **at most 194.9 ms** (`fiber_links.longest_lit_gap_*`; both include the 82 µs a start
>   can wait for a request it meets, §3.1).
>   - **Ready = lit > 60 ms** (4.8 ms margin after a reader's 1 ms timestamps). Since Step 9t it shows
>     only with `ARM` HIGH: the frame's lit terminator is 50 ms (100 until then), so `ARM` rises at most
>     52.5 ms after the line goes lit, 6.5 ms before the earliest "ready" a 1 ms reader can call. **Residual:** a stalled MCU tick
>     can keep the line lit up to 126 ms with `ARM` still LOW, and a request sent
>     then is discarded and never witnessed. `ARM` is not late: the late tick abandons the frame, the line goes
>     dark, and the whole frame replays, about 3.5 s. That dark explains the request, so the reader logs it
>     "unwitnessed" and goes on (rule 4; simulated, `tests/test_stop_discard.py`). "Ready" can also show during
>     a stalled start, with doses owed, so it **never zeroes a reader's outstanding count**.
>   - **Queue empty (resync) = lit > 350 ms since the later of the end of the last dark and the
>     last request sent** (fix round 3, re-review 2, I-8, for the timer's start; **350 ms since fix
>     round 5, I-9, ruling R-L99; 200 ms until then**). A request into a lit, idle box goes dark
>     within 3.3 ms in step, or 144.0 ms stalled, counted from the request. **Since Step 9t no dose is
>     held at a re-arm** (a stop empties the queue), so the longest lit interval with a dose owed,
>     counted from the later event, is a stalled start after another dose, **194.9 ms**, and 350 ms
>     keeps 154.1 ms over it after a reader's 1 ms. (350 was sized on a re-arm with doses held, lit
>     243.7–319.7 ms before a stalled first dose went dark; it stays, since the peers agreed it.) Counted from the last dark alone, a request just before the mark could be
>     written off. `ARM_LIT` (200 ms: the witness record reads "armed" once the lit run from a
>     frame's terminator passes it; wl-xcon's F5, `fiber_links.ARM_LIT`) is a different rule and is
>     unchanged.
>   - **The reader's rules** (`docs/fiber-interface-draft.md` §9; ruling R-L99). It counts requests
>     sent less doses witnessed (§3.1), never zeroes or lowers the count on "ready", and keeps
>     sending only while the count is under 15. **Rule 3: it sends nothing while the witness has been
>     dark for `T_fault` or longer, timed across lit pulses of 35 ms or less** (so a frame's fields do
>     not restart it). **Rule 4: it resyncs only on the 350 ms rule**, and then: with the count no
>     higher than the lowest it has been since the end of the last dark that was not a dose and is at
>     least `min_dose` long (a fault, a disarm, a bridged run, the record's first dark), it zeroes the
>     count and logs the difference as **"unwitnessed: delivered or not"**, never as doses and never
>     as "lost"; **otherwise the witness has lost doses silently, and it stops sending until the
>     session is reset.** §12's "longest lit gap" row measures the bounds.
>   - **A dose fault stops the box** (it held the queue until Step 9t, which empties it; Step 9p, the stall hold; design-review BL-45; the owner's
>     "Design the hold", 2026-12-19). Until this step it did not (fix round 5, C-1): `ARM` had no
>     stall term, so after a stall the line read `armed=1` and every request still started. Now
>     `ARM_GATE_X = RUN_PERMIT · PARK_N · STALL_N` (`U208`, §4.2), so a latched stall closes the ARM
>     gate: nothing new starts until `PRIME` clears the latch, the status line reads
>     **`armed=0 why=gate`** within 149.5 ms (the same as `PRIME`, `PURGE` and the park: it cannot tell
>     them apart), and the witness reads disarmed. The dose in flight at the stall **ends there**,
>     its remainder abandoned, never resumed (`DOSE_END_N`, §6.1). The rig's time pacing with its pause on `armed=0` is **not** enough on its
>     own (Step 9r): a silent status line, a lost sync-box report or a dose never witnessed also
>     pauses it (`docs/fiber-interface-draft.md` §6; the owner's "Both A and B").
>   - **A stop throws the waiting rewards away (Step 9t; the owner's "Throw them away when stopped",
>     2026-12-23).** Every stop (a stall, `PRIME`, `PURGE`, their park, a supervisor disarm, an MCU
>     reset, power-up) holds `ARM` LOW, and `QUEUE_CLR = NOT(ARM)` empties the queue at once and holds it
>     empty until `ARM` returns (§3.1, §4.2). Requests made while stopped are never given. A reward
>     earned but not yet given at a stop is lost, and staff make it up. The box does not count what it
>     threw away; a peer knows it from the witness, as the requests it sent and never saw witnessed
>     (rule 4's "unwitnessed").
> - **Contract:** `docs/fiber-interface-draft.md` (agreed on paper by its peers, Step 9r; Step 9t's changes to it are
>   not agreed yet). **Parts:** `hardware/part-selection.md`
>   §19.

`wl-sync` has exactly one spare front-panel BNC port. `hardware/gen/bnc_dual.py`'s
`spare_port` docstring names it: *"The FRONT spare is J5B, the second port of
taskpc-digital's own reward-remote body."* It is physically on the reward connector body,
which is the right place for a reward return line.

One port, so witness and fault share it.

> **Correction, 2026-09-12, made during Task 0's review — this section rested on a false
> premise.** It previously read: *"Every `wl-sync` input uses pull-ups (10 kΩ to +5 V; 1 kΩ on
> the frame-time input) and there are no pull-downs."* **That is wrong.** It generalised two
> special-purpose parts into an input convention instead of reading the input stage, which is
> the precise failure `CLAUDE.md` warns about.
>
> Checked directly this time: `_place_inbound()`
> (`wl-sync/hardware/gen/gen_breakout_taskpc_digital.py:1138-1153`) gives each of the 19
> inbound channels **100 Ω plus a BAT54S clamp and nothing else**, and `bidirectional_clamp()`
> (same file, :448-480) places only the diode pair — no resistor, on any of the 19. The only
> 10 kΩ on that sheet is at :1544, on `RWD_BTN`: a mechanical-switch and remote-jack debounce
> pull-up, not an input convention. The only 1 kΩ is on a different sheet
> (`gen_breakout_comparators.py:658`), for the frame-time comparator.
>
> **Consequence: a disconnected cable on a standard `wl-sync` inbound channel does not read
> HIGH — it floats** into a clamp and an LVC541 CMOS input, which is indeterminate and may
> oscillate. The encoding below is unchanged, but the absence detector is **not free**, and
> §2.3 now has to ask for it.

The line carries three states:

| Line state | Meaning |
|---|---|
| **LOW** (we actively sink) | armed, healthy, idle |
| **HIGH pulse, ~300 ms** | one dose (296.3 ms at the board's clock). **Rising edge = encoder-confirmed rotor onset (±1 ms about a fixed offset; below). Falling edge = encoder-confirmed completion of the revolution.** Pulse width is the true delivery interval |
| **HIGH for > T_fault** | fault, inhibited, priming/purging, powered off, cable unplugged, **or a dose that started and failed to complete** |
| **HIGH pulse shorter than `min_dose`** | **not a dose**: no pulse the encoder path certifies is this short. It is evidence of a supervisor or wiring fault on the disarmed path, and it is recorded as an event of its own. See below |
| **HIGH that the record begins inside, ending before `T_fault`** | **not counted**: its rising edge came before the record, so the record cannot say whether it was a dose. Recorded as an event of its own. See below |
| **HIGH broken by short LOWs (each ≤ 35 ms), lasting less than `T_fault`** | **not counted**: a real dose is one continuous HIGH, so this is not one. Recorded as an event of its own; at `T_fault` or longer it is still a fault. See below |
| **HIGH before the record's first LOW longer than 35 ms, lasting less than `T_fault`** | **not counted**: the armed baseline is not yet visible, so the record cannot say what the HIGH was. Recorded as an event of its own. See below |
| **Short LOW pulses (20 ms) while the line is HIGH** | configuration announcement, emitted while **disarmed** only — see §2.2.1 |

**How the LOW is made (Step 9f, ruling R-L60).** `U9`'s phototransistor sinks the line to
`J5`'s own shell — through `WIT_RTN` and the net tie `NT2`, whose `CHASSIS` pad is tracked to
that shell's pad (plan Task 12) — which is
`wl-sync`'s DGND through the braid, the only reference `wl-sync`'s input can see. Nothing on
the cable side touches the box's internal `GND` or `+5V`; `U9`'s LED, driven by the
multiplexer, is the internal side (§7.2). Before Step 9f the emitter sat on internal `GND`,
which floats: the LOW existed only through a clamp diode into the reward cable, and a
reward command lifted `GND` ~4.9 V and put a HIGH on this line for the command's length.
`wl-sync`'s pull-up must be **10–47 kΩ to +5V, or 10–18 kΩ to +3V3 — a requirement**, the
floor 10 kΩ nominal with ±1 % allowed, so ≥ 9.90 kΩ actual (§2.3; rulings R-L65 and R-L71,
the floor, and R-L70/R-L70a, the rail-specific ceiling). The floor holds the LOW at `wl-sync`'s pin to ≤ 0.65 V in the worst case up to the box's 66 °C
interior limit and through ten years of the coupler's CTR ageing, with 139 mV to spare at
the floor — its LVC541's 0.8 V V_IL less a 0.15 V guard band (§2.3).

`T_fault = nominal dose duration + 200 ms`, where nominal dose duration = revolutions ×
the **published** revolution period, 300 ms — so **500 ms at the nominal one-revolution dose**, and
800, 1100 and 1400 ms at two to four. The board's own period is 296.30 ms (200 steps at 675 Hz).
The published figure is rounded **up** on purpose, and it is the only one a reader uses for
`T_fault`: a period shorter than the board's would call a late healthy dose a fault, and one 1.2 %
longer only reports a fault 3.7 ms a revolution later. So 496.3 ms is never a `T_fault`. It is a fixed number once the box is commissioned, and it is recorded
in the session snapshot alongside the dose calibration (§9) — a decoder needs both, and
neither is guessable from the line.

**What the rising edge carries (Step 9n).** The line rises on the first quadrature transition after
the dose starts. A count is now a quarter of a step, so that transition can trail the first
commanded step by up to one step, 1.48 ms, depending on where the rotor rests. The offset is the same for every dose
from the same rest, so the edge spreads by at most ±0.74 ms about its mean: the ±1 ms guarantee
holds about a fixed offset, and not from the first motion. §12 measures the offset and the spread
on the first board.

> **A minimum dose width, added 2026-11-07 (Task 9e item 1; fix round 1 the same day).**
> The decoder used to call any completed HIGH shorter than `T_fault` a dose, with no lower
> limit. While the box is disarmed, the multiplexer of §4.3 shows the supervisor's
> push-pull `CFG_PULSE`. So a wrong or faulty supervisor could put a 20 ms HIGH on a LOW
> line, and the record counted 50 µL for it (Task 9b review 1, P-2). That review's C-3 did
> exactly this by accident, decoding 150 µL from two frames whose polarity was inverted.
> The decoder now refuses any completed HIGH shorter than
>
> `min_dose = (200 × revolutions − 97) × step period`, with step period = min(snapshot revolution period, 296.30 ms) / 200
>
> That is **152.6, 448.9, 745.2 and 1041.5 ms** at 1–4 revolutions (103, 303, 503 and 703 ms
> until Step 9n). In the form Task 9e's decision
> used, it is revolutions × period × (1 − 0.485 / revolutions).
>
> **The number is the encoder path's own lower bound, not a tolerance.** It comes from
> three facts of the sequencer sheet (`hardware/gen/gen_juicer_sequencer.py`):
>
> - **The line has risen by the dose's 97th commanded step edge** (`_place_witness()`).
>   `DOSE_PULSE`'s flip-flop is set only through `MOVED_N`. That happens at the dose's
>   first quadrature transition (`ENC_DIFF`), or when `IDX_FRESH` falls at v = 96, which
>   forces the line HIGH whether or not the rotor moves (§6.1's "rotor never moves at all"
>   row). v is 0 at a HOMED dose's start, because `IDX_TICK_N` still holds the watchdog's
>   reload. The edge that releases the reload may or may not be counted (its ±1 step of
>   slop), so the forced rise comes by edge 97.
> - **The line cannot fall before the falling edge of the dose's last commanded step**
>   (`_place_witness()`, `_place_control_logic()`, `_place_down_counter()`). On a line
>   armed from the dose's start to its fall, `DOSE_PULSE` is reset only through
>   `DOSE_PULSE_RESET_N`, the completion NAND4, and one of its inputs is `DA_N`. Its other
>   clear, the single `POR_N` clock edge, acts only while `RUN_PERMIT`, and so ARM, is
>   LOW, when the multiplexer shows `CFG_PULSE`. `DOSE_ACTIVE` ends on `DOSE_DONE_CLK`,
>   the down counter's final borrow, which goes LOW when the count is 0 and `GATED_STEP`
>   is LOW. The other terms of the fall only delay it: an honoured crossing (v ≥ 192 since
>   the last) within the last 96 steps, through a two-stage synchroniser.
> - **The step period is fixed** (`_place_step_clock()`). `STEP_CLK` is an 11.0592 MHz crystal
>   divided by 2¹⁴ in the 74HC4060: exactly 675 Hz, at about 50 ppm, so 296.30 ms per revolution
>   (4.096 MHz / 2¹², 1 ms and 200 ms, until Step 9n).
>
> From edge 97 to the falling edge of step 200N is 200N − 96.5 step periods. This assumes
> the down counter and the watchdog see the same commanded edges, which they do on a line
> armed throughout. A runt first step, when `DOSE_ACTIVE` rises inside a `STEP_CLK` HIGH
> half, is held out of the down counter by `PRESET_LOAD_N`, so it only widens the pulse. An
> ARM re-asserted mid-dose could hand one counter a runt the other misses, at worst half a
> step under the minimum. That case is refused, never counted. So every pulse the
> encoder path can certify is at least 200N − 96.5 steps long, whatever the rotor did.
> The extreme is a rotor that sits still until v = 96 and then completes. On a board
> without Task 9d Step 8g's fix, its families b and c reach it one revolution short; with
> the fix they are refused. A rotor that does it and then catches up delivers in full, on
> either board. Rounding down to a whole step leaves half a step for recording jitter
> and crystal error. A rotor in step rises within a step of the dose's start, so its pulse
> clears the minimum by about 96 steps. **The 192-step crossing floor (`_place_witness()`,
> fix round 3) gives a weaker bound here, not a stronger one.** It keeps the honoured
> crossings at least 192 commanded steps apart, so K = N honoured crossings take at least
> 192N steps from the dose's start. But the rise can trail the start by up to 96 steps, so
> on its own the floor bounds the pulse at only 192N − 96.
>
> **The period is capped at the board's (fix round 1, review 1 I-2).** The snapshot's
> revolution period can be wrong. When this was written §5.1's 300 ms dose was a fallback the
> 1 kHz board never invoked, and the repository's own decode configurations used it anyway;
> since Step 9n it is the design (296.3 ms at 675 Hz, published as 300 ms). A minimum scaled by a period
> that is too long refuses every healthy dose: a measured 400.906 ms 2-revolution pulse
> was refused under a 300 ms snapshot, and so were 3 and 4 revolutions. So the minimum
> uses the shorter of the snapshot's period and the board's own, `BOARD_REVOLUTION_PERIOD_MS`:
> 296.30 ms since Step 9n, 200 ms before. A record made by a 1 kHz box still decodes, because its
> snapshot's 200 ms is the shorter. **The one thing
> this costs:** a board whose step clock ran slower than that constant would get a smaller
> minimum than its own bound allows. That direction refuses fewer forgeries and never a
> dose, so it cannot cry wolf. `T_fault` is unaffected and still uses the snapshot's
> period.
>
> **Measured as well as derived, at commit `34a35f7`, with an uncommitted probe** (a pytest
> plugin wrapping `Bench.dose()`). The committed simulations produce 504 certified pulses
> across the default `tests/test_witness_logic.py` and `tests/test_timed_model.py` runs,
> healthy and under-delivered, and none is under the minimum. The narrowest pulse that
> delivered in full is P-UNIFORM's rotor that moves in bursts, which rises 5 steps late
> and measures 195.9 steps for N = 1. The narrowest certified pulse is 200N − 96 steps. It
> comes from families b and c, and from rewired negative-control boards whose rotor first
> moves after v = 96. The suite runs these only at N = 1; at N = 2–4 the same creep
> followed by N − 1 revolutions, run separately, measures 200N − 96 as well. The model
> holds `DOSE_ACTIVE` for whole steps, so the board's extreme is half a step narrower than
> this. **These counts change when Step 8g's fix merges:** families b and c then stop being
> certified, and the extreme becomes the full-delivery rotor that
> `tests/test_witness_min_width.py` pins on the placed board, at 200N − 95 in the model.
> That committed test is the standing check; the 504 is a dated measurement.
>
> **What a refused HIGH becomes.** It becomes an event of its own, not a dose, and not
> folded into FAULT. A FAULT is a state the box reports.
> - A `ShortHigh` is a completed HIGH, both edges seen, shorter than `min_dose`: a pulse
>   the box's dose logic could not have made, which is worth keeping in the record.
> - A `PartialAtRecordStart` is a HIGH the record **begins inside**, lasting less than
>   `T_fault`. Its rising edge came before the record, so the record cannot say what it
>   was, and it is never counted, whatever its observed width (fix round 1, review 1 I-1,
>   Jake's decision). **Its cost:** at most one HIGH run per record goes uncounted, the
>   one in flight when recording began. That run is usually one dose. It can hold a
>   second: a pulse that falls late leaves 35 ms or less of LOW before the next queued
>   dose (the "Qualified" paragraph below), and the two bridge into the one run. A record
>   started 100–150 ms into a lagging rotor's dose loses both (fix round 4, re-review 1
>   NB-2). One that reaches `T_fault` is still a FAULT.
> - A `HighBeforeBaseline` is a HIGH, rising edge seen, that starts before the record's
>   **first LOW longer than 35 ms**, lasting less than `T_fault` (fix round 3, ruling
>   R-L36). That LOW is the first point at which the armed baseline is visible. Until the
>   record has shown one, it cannot tell a LOW it began inside from a config pulse, nor
>   the HIGH after it from that pulse's frame. So nothing before it is judged a dose. The
>   rule holds whatever the supervisor emits.
>   - It is the record-start rule's sibling of `PartialAtRecordStart`: one rule, and the
>     two events say whether the rise was seen.
>   - **Its cost:** at most one HIGH run per record that would otherwise have counted.
>     Only one HIGH run can start before the first long LOW, because a short LOW after it
>     is bridged into it. On the board that run holds a real dose only if the record
>     started within the last 35 ms of the armed-idle LOW before it. Like
>     `PartialAtRecordStart`'s, it can hold a second dose behind a late fall. This is the
>     class Jake accepted for the record-start rule.
>   - Checked before it was implemented: 987 committed `decode()` calls returning 992
>     doses. The only doses before a LOW over 35 ms were the frame-tail forgeries below.
> - **Precedence**, for a run shorter than `T_fault`: `PartialAtRecordStart`, then
>   `HighBeforeBaseline`, then `BridgedHigh`, then `ShortHigh`, otherwise a dose.
> - A `BridgedHigh` is a HIGH run the decoder had to bridge across one or more short LOWs
>   (each ≤ 35 ms, anchoring no config frame: Task 3's C2), lasting less than `T_fault`.
>   It is never counted, whatever its width (fix round 2, ruling R-L34). The reason: a
>   real dose is one continuous hardware HIGH, `DOSE_PULSE` through the multiplexer while
>   ARM is HIGH. `MOVED` holds `DOSE_PULSE`'s set input from the dose's first transition
>   until `DOSE_ACTIVE` falls, so the flip-flop cannot go LOW mid-dose. Every dose window in
>   the committed simulations bears this out: 2225 of them, all eleven models, 520
>   certified, each a single HIGH (measured at fix round 2 with an uncommitted probe). C2's
>   merge is unchanged for faults: a bridged run that reaches `T_fault` is a FAULT, as
>   before. **Its cost, in the refuse direction only:**
>   - A real dose with a recording glitch inside it is refused.
>   - *(Until Step 9t; a stop now empties the queue, so no dose waits behind a gate closure. The only one
>     left is a request in the last ~76 µs before `ARM` returns: its count comes after `ARM`, §3.1.)* **So is a dose
>     queued behind a gate closure** (fix round 4, re-review 1 NB-1, kept
>     by ruling R-L37). A PRIME or PURGE tap, its park, or N-2's arming into a closed gate
>     holds ARM LOW, and the multiplexer shows the supervisor's `CFG_PULSE` HIGH. A reward
>     request queued meanwhile starts its dose the moment ARM returns, and both simulators
>     put its rise 0.094 steps later. So the line shows the CFG HIGH, a LOW of 0.1–1 ms,
>     then a certified dose. If the recorder resolves that LOW, the dose is bridged onto
>     the CFG HIGH: a `BridgedHigh` if the run is under `T_fault`, where round 0 counted
>     one dose, and a FAULT if not. Requests during a PRIME are rare.
>   - So are two real doses bridged into one run under `T_fault`. That needs a witness
>     LOW between them of 35 ms or less. §3.1's 50 ms minimum runs from `DOSE_ACTIVE`'s
>     fall, not the witness's (`_place_rate_limit_counter()`), so only a pulse that falls
>     more than about 15 ms late shortens the gap that far. Two healthy doses bridged that
>     way reach `T_fault` and were already a FAULT. A pair stays under `T_fault` only at
>     N = 1, when the first pulse rose more than about 48 steps late.
>   - It matches Jake's record-start decision: don't count it, report it separately.
> - A HIGH the record **ends inside** is not judged on width, since it may yet become a
>   dose, and it is not counted either way.
>
> **What it does not close.**
> - The decoder still reads a HIGH from a LOW baseline as a dose if it is one continuous
>   HIGH lasting at least `min_dose` and less than `T_fault`, wherever it came from. That
>   window is `T_fault − min_dose`: 297 ms at 1 kHz at every N, and 100N + 297 ms under a
>   300 ms snapshot. Before fix round 2 a bridged run counted too: two 90 ms supervisor
>   HIGHs split by a 20 ms LOW decoded as one 200 ms dose. Now that is a `BridgedHigh`,
>   at 0 µL.
> - **The record-start class is closed at the decoder (fix round 3, R-L36).** A correct
>   frame, recorded from any instant, counts nothing:
>   - inside its lead, `PartialAtRecordStart` (fix round 1);
>   - inside an earlier config pulse, the rest of the frame bridges before the baseline,
>     so `HighBeforeBaseline` (it was a `BridgedHigh` at fix round 2). Since plan
>     2026-11-07 Task 7 the bridged run holds the frame's 1450 ms tail, so it is a FAULT;
>   - inside the **last** config pulse, the frame's tail is one continuous HIGH with a rise
>     seen, before the terminator. At 400 ms it was a `HighBeforeBaseline` too; at fix
>     round 2 it counted 100 µL at N = 2, 1 kHz, and 50–100 µL at N = 1–2 under a 300 ms
>     snapshot. Since Task 7 (option A, below) it is 1450 ms, a FAULT on its own.
>
>   `test_a_correct_frame_recorded_from_any_instant_counts_nothing_at_every_generation`
>   sweeps every 0.5 ms start offset across all 16 configurations, at 1 kHz and under a
>   300 ms snapshot, at every policy generation 0–7, and asserts 0 µL. That was 1480 and
>   2520 forged offsets at fix round 1, 160 and 320 at fix round 2, and is 0 and 0 now.
>   Its sibling asserts that no start offset announces a configuration other than the
>   truth.
> - **Option (A) is adopted (plan 2026-11-07 Task 7), and the premise it removes is gone.**
>   Until then a premise held up the no-forge claim: config pulses must be recorded at
>   35 ms or less (fix round 4, re-review 1 NB-3). `config_frame` emits its own continuous
>   HIGH, the tail from the last config pulse to the terminator, and at 400 ms it had a
>   dose's shape. Once the armed baseline was visible, only the last config pulse staying
>   under `CONFIG_PULSE_MAX_MS` kept the frame anchored and the tail consumed. Recorded at
>   35.5 ms, the tail decoded as a dose: 100 µL at N = 2 at 1 kHz, and 50 and 100 µL at
>   N = 1 and 2 under a 300 ms snapshot. **The tail is now at least the largest legal
>   `T_fault`** (1450 ms, the lead's length), so a stretched last pulse can no longer
>   count volume: the tail is a FAULT on its own, however wide the pulse before it. That
>   needs the tail to keep its width when that pulse widens, and until Task 7 fix round 1 a
>   supervisor stall did not: every edge was timed from the frame's start, so a stall of d
>   ms in the last pulse shortened the tail by d, and under the largest `T_fault` a 51 ms
>   stall forged 200 µL (22 ms at HSI16's fast corner; review 1, I-1). **The supervisor now
>   times every segment from the tick that ended the one before it** (ruling F-R10), and
>   since fix round 1b **abandons the frame on any late tick** (a tick 2 ms or more after
>   the one before it, ruling F-R11a) **except in the tail**, which a late tick only
>   lengthens (fix round 2, ruling F-R11c: abandoned there, a record that started inside
>   the frame read its last three fields, a 300–1400 ms tail and the LOW as an old frame, a
>   wrong announcement; re-review 1, N-1). Elsewhere, after the lead, the line goes LOW
>   for the terminator's length in all (50 ms; 100 until Step 9t),
>   closing what was played as an attempt of its own, then a fresh 1450 ms lead and the
>   whole frame, whose end alone arms. A field or intra-field gap that has already run
>   250 ms goes straight to the lead instead, merging the partial with the attempt after
>   it, whose announcement is then lost. So since fix round 2b an attempt that may be
>   unannounced never arms (ruling F-R12a): one in which any gap between ticks exceeds
>   103 ms, Task 13's bound, and, since fix round 3, the first attempt after a power-up or
>   reset, whose cut predecessor a reset may leave open (ruling F-R14). After its terminator
>   the frame plays again from a fresh lead, and only an unmarked attempt arms. In a marked
>   attempt a late tick in the first preamble pulse restarts the lead without the abandon's
>   LOW (ruling F-R15), which would otherwise close the merged scan as a frame. A frame that
>   arms is announced. **One residual is accepted (ruling F-R15a): a reset or loss of power
>   that leaves gen-field pulses open, followed by a stall that holds the post-reset first
>   preamble pulse LOW for more than 35 ms, can announce generation k−1 once** (k the
>   generation field's pulses on the line before the reset; rev and flags read true). The
>   reset is any: the IWDG's, a HardFault's `NVIC_SystemReset`, BOR, NRST, or an unplug and
>   replug. Such a LOW, then the 1450 ms lead, is the merged scan's terminator, and the core
>   cannot shorten a LOW a stall holds. The true announcement follows, and the box arms only
>   after it. The stall is itself a breach of plan Task 13's punctuality line (no tick 2 ms or
>   more late while a frame plays).
>
>   The stall need not end in a tick. On the box a stall over about 66–76 ms is itself an
>   IWDG reset (plan Task 13). The outputs then float, which ends the LOW with the line HIGH,
>   and the next frame is again the first since a reset, so it is marked: it plays, plays
>   again, and the replay, announced truly, arms. The truth still precedes the arm.
>
>   Pinned at its measured boundary through `supervisor_tick`: a stall from 4 ms into the
>   pulse of 31 ms announces nothing wrong, and one of 32 ms announces generation 0
>   (`test_the_f_r15a_residual_*`). The stall that ends in a second reset is
>   `test_f_r16b_*`.
>
>   **Attribution (ruling F-R16b).**
>   - **The rule.** A consumer attributes to an arm the last `ConfigAnnouncement` decoded
>     within one frame before that arm's ARM edge, that is, within **3930 ms**: the longest
>     frame_ms, 4 revolutions, air and float fitted, generation 7 (the shortest is 3410 ms; 50 ms more
>     each until Step 9t's shorter terminator).
>     If no announcement falls in that window, the arm is **unannounced**. It is never
>     attributed to an older announcement, which may be from another session or another
>     DIP setting.
>   - **The ARM edge, as the consumer sees it**, is the status line's `armed` field going
>     from 0 to 1, on wl-xcon's clock.
>     - The edge is the first `JUICER` line with `armed=1` after one with `armed=0`, or the
>       first line after `seq` restarts at 0 that reads `armed=1`.
>     - `armed` is the hardware ARM as the box drove it on the tick that sent the line
>       (`wl_juicer/status_link.py`). The witness line has no edge at an arm.
>     - A change goes out at once, but never less than 50 ms after the last line. *Corrected
>       2026-12-07 (firmware plan Task 17; ruling F-R28 (3)):* the line that shows the arm
>       has finished on the wire at most **149.5 ms** after the box armed, the box's figure
>       and not the wire's alone: the 50 ms spacing, the core's chunked formatting of a line
>       up to its 256-byte cap (ruling F-R24), the line before it still going out, and one
>       flash write of the count (`STATUS_EDGE_LAG_MAX_MS`). It was "0–50 ms late, plus up
>       to 18 ms on the wire" before Tasks 13 and 15.
>   - **The announcement's time** is the decoder's `ConfigAnnouncement.t_ms` (the start of
>     the first preamble pulse) on the witness record's clock (wl-sync's `J5B`, recorded by the sync box; the Intan
>     or NI input's fallback was not taken, since Ask 1 was accepted, 2026-12-07).
>   - **The two clocks must be aligned within ±250 ms.**
>   - **The margins.** The arming attempt's own announcement starts frame_ms − 1450 ms
>     before ARM: 1960–2480 ms by shape, or 2553 ms at the slow HSI16 corner (Step 9t's 50 ms
>       terminator; 50 ms more until then).
>     - With the line's 149.5 ms and the 250 ms alignment, it is at most 2952 ms before the
>       edge, 978 ms inside the window.
>     - Any earlier announcement starts at least one whole frame before the arming attempt:
>       (3410 + 1960) × 0.980 = 5262 ms before ARM at the fast corner, or 5012 ms with the
>       alignment, 1082 ms outside the window.
>   - **So the window holds exactly one announcement, the arming attempt's own.** In F-R15a's
>     residual the wrong one is several frames older, outside the window. An arm whose own
>     attempt is unreadable (I-3's slow −40 °C corner, or a recorder past its budget) stays
>     unannounced, which a consumer can detect, instead of inheriting.
>   - Pinned on every board scenario and on the residual's cases, under three decoders and
>     with the edge moved ±250 ms (`test_f_r16b_*` in `tests/test_supervisor_abandon.py`).
>     There is no consumer-side code yet; wl-xcon implements the rule (plan 2026-11-07
>     Task 17's note).
>
>   Gaps past 103 ms happen on the box only as a hang the IWDG ends in a
>   reset (plan Task 13, ruling F-R13b). `tests/test_supervisor_abandon.py` holds a wire model of the rule to
>   `supervisor_tick` on 2000 frames and decodes every segment of all 128 frames with a late
>   tick at every ms inside it and 1–300 ms past its end, at DS12991's HSI16 corners, from
>   records that hold the whole frame and from records that start in its lead or any gap:
>   no dose, no volume, no wrong announcement but the residual above, and the replay
>   announced except where the
>   tolerance budget (§2.2.1) or the 250 ms rule loses it. **A stretched pulse anywhere in the frame makes it
>   `AnnouncementUnreadable`**
>   (Jake, §2.2.1), so the ≤ 35 ms premise is gone, and so is any announcement-correctness
>   residual: a stretched pulse cannot make the decoder announce a wrong configuration
>   either. `test_option_a_counts_nothing_however_long_the_last_pulse_is_recorded`
>   records the last pulse at 35.0, 35.5, 50 and 100 ms over five configurations and both
>   generation extremes, and asserts 0 µL and an unreadable announcement for every one.
> - §4.3 states what the no-forge claim now rests on. `min_dose` takes its revolutions
>   from the session snapshot, as `T_fault` and µL/dose do, and not from an announcement in
>   the record. A snapshot that claims more revolutions than the box runs therefore
>   refuses the box's doses as `ShortHigh`, where before they were counted at the
>   snapshot's larger µL/dose.

The pulse *is* the delivery interval rather than a token marking it. Three properties fall
out of that, none of which a fixed-width pulse would give:

- The **rising edge carries the ±1 ms timing guarantee** and sits immediately before fluid
  motion, rather than 300 ms after it at end-of-dose.
- The **falling edge is the completion proof.** A dose that starts and stalls simply never
  produces one, and decays into the fault state on the 500 ms threshold — the failure mode
  and the fault encoding are the same mechanism, so there is nothing extra to get wrong.
- **Delivered volume is the count of *completed* pulses** (those with a falling edge inside
  500 ms), so a partial dose is excluded from the welfare count by construction.

At the 2.88 doses/s sustained maximum the line is HIGH 296 ms, LOW about 50 ms — hardware enforces a
minimum LOW between dose pulses, at least 46 ms as observed (§3.1), so consecutive doses can never merge into
something a reader would score as a stuck-HIGH fault.

> **Qualified 2026-11-07 (Task 9e item 1 fix round 2).** The 50 ms is counted from
> `DOSE_ACTIVE`'s fall (`_place_rate_limit_counter()`), not from the witness's fall. A
> dose whose rotor lags crosses the index after its last step, and its pulse falls late
> by that much. §6.1's budget allows up to 23 steps a revolution. The witness LOW before
> the next dose is then 50 ms less that lateness. Past about 15 ms late it is under the
> decoder's 35 ms ceiling, and the two doses merge. A rotor in step, lagging under two
> full steps, keeps it above 45 ms. What a merge decodes as is in the `BridgedHigh`
> paragraph above. *(Step 9n: the gap is 34 steps, 49.6 to 51.1 ms. The budget is still 23 steps,
> now 34 ms. Two full steps of lag are now 3.0 ms, so a rotor in step keeps the LOW above 46 ms.)*

#### 2.2.1 Configuration announcement

**The problem it solves is not the air sensor; it is that two numbers a decoder needs are
otherwise carried only by a human.** Delivered volume is `completed pulses × µL/dose`, and
`T_fault` derives from the dose setting — so revolutions-per-dose and the fitted capability
set have to reach the session snapshot. Before this, they did so by someone reading DIP
switches onto a checklist, which is precisely the kind of fact this lab has learned not to
trust.

On each transition into the armed state, and again on any configuration change, the box
emits a short burst of **20 ms LOW-going pulses while the line is otherwise HIGH**: a
fixed preamble, then revolutions-per-dose, then capability flags (air sensor fitted, float
switch fitted), then the firmware's policy generation. The line then settles LOW = armed.

> **The format since plan 2026-11-07 Task 7 (amended 2026-12-05).** After a HIGH lead of at
> least the largest legal `T_fault` plus 50 ms (1450 ms), four fields of 20 ms LOW pulses,
> 20 ms apart within a field and 100 ms apart between fields:
>
> 1. the preamble, 3 pulses;
> 2. revolutions per dose, 1–4 pulses;
> 3. the capability flags + 1, 1–4 pulses (bit 0 air sensor fitted, bit 1 float switch
>    fitted);
> 4. the **policy generation + 1**, 1–8 pulses. The generation is 0–7, bumped whenever
>    arming policy changes. **Generation 0 is an untagged development build.** A zero-pulse
>    field cannot exist on the line, so the field carries generation + 1, as the flags do.
>
> Then the **tail**, a HIGH of **at least the largest legal `T_fault`: 1450 ms** (option A,
> §2.2), and the **50 ms LOW terminator** (Step 9t; 100 ms until then). `ARM` rises at its end. It is
> longer than the 35 ms pulse ceiling and than the 46 ms LOW between doses even on the fastest HSI16
> (49.0 ms), and on the slowest, a tick late, it is 52.5 ms, under the 60 ms "ready" rule (§2.2).
> **Policy generation 2** marks it (generation 3, Step 9u, adds the limit on doses and `stall`; the frame is the same). **The longest frame is 3930 ms** (4 revolutions,
> both flags, generation 7); before Task 7 it was 2530 ms. The decoder has no frame-length
> bound, so the longer frame breaks none of the terminator or minimum-width rules (the
> record-start sweep at every generation is the evidence).
>
> **A three-field frame is a record made before Task 7** (a 400 ms tail, no generation
> field). It still decodes, with no generation (`policy_generation = None`), when its tail
> lasts from 300 ms to under 1400 ms (below).
>
> **The field-count rule (added by Task 7).** Only a frame of exactly 3 fields, or exactly
> 4 with a 4th field of 1–8 pulses, decodes. Any other preamble-anchored frame is a FAULT.
> Until Task 7 the fields past the third were ignored. The rule closes a hazard the
> firmware itself can cause: **a reset mid-frame** leaves a cut frame, and the post-reset
> frame follows it across one HIGH (the reset's gap and the next lead). The decoder merged
> the two, and accepted them as a wrong announcement: a 2 rev / no air / float frame cut
> after its preamble decoded as 3 rev, air fitted, no float (firmware plan reading R2). Any
> such merge has at least 5 fields, so it is now a FAULT; cuts after 3, 5, 7, 8, 10 and 11
> pulses are tested. **The cost:** a post-reset announcement merged that way is lost. Since
> plan 2026-11-07 Task 7 fix round 3 (ruling F-R14) the first frame after a power-up or
> reset never arms: it plays again after its terminator, and the replay, announced, arms, so
> the record shows a FAULT, then the announcement, then arming. A cut, by a reset or loss of
> power, that leaves the generation field open can still read as generation k−1 once, if a
> stall then holds the post-reset first preamble pulse LOW for more than 35 ms (§2.2, ruling
> F-R15a). A consumer attributes an arm only to an announcement within one frame before it
> (ruling F-R16b), and that is always the true one. The decoder
> still takes volume from the session snapshot, so no welfare number moves.
>
> **Out-of-spec frames are unreadable (Jake, 2026-11-07).** A frame is accepted only if
> every config pulse and every gap in it is within its specified width, to
> `CONFIG_PULSE_TOLERANCE_MS` = **2.5 ms**. It must stay under 3 ms, so that 102.5 ms, a
> field gap at the top of the tolerance, stays under the shortest certified dose, 103 ms.
> Otherwise the decoder reports an `AnnouncementUnreadable` and takes **no** configuration
> from it; its span is a FAULT and it is never counted. Never a confident wrong one.
> **The tolerance's budget (Task 7 review 1, I-3).** DS12991 Rev 6 Table 38 (p.55) puts
> HSI16 at −1.85/+1.55 % from nominal over 0–85 °C, so a 100 ms field gap lasts
> 98.5–101.9 ms, and a correct frame reads correctly only if 100 ms × 1.885 % + J_edge +
> r_rec ≤ 2.5 ms, i.e. **J_edge + r_rec ≤ 0.6 ms** (J_edge: the spread of CFG_PULSE's
> edge latency within a frame; r_rec: the recorder's timestamp error). A 1 ms tick and a
> 1 ms recorder do not meet it; plan Task 13 must show it, or accept the loss. It fails
> safe: a correct frame that misses it is unreadable, never a wrong announcement or a dose.
>
> Five shapes count as out of spec besides a single width: **a frame whose preamble
> follows an observed HIGH shorter than 1400 ms** (every frame's lead is longer, so it is
> the rest of a frame cut by a widened pulse; Task 7 fix round 1's hunt found two late ticks
> making such a rest announce a wrong configuration, and three making the field gap before
> it a 50 µL dose); a frame whose last field is not closed by a HIGH longer than any gap
> inside a frame (its last pulse may have been stretched into a terminator); **a
> three-field frame with a tail of 1400 ms or more, after any HIGH** (no box emits one: it
> is the last three fields of a 3-revolution frame, seen from a record that starts inside
> the preamble, or after a wide preamble pulse ended the scan; review 1, C-1, where Task 7
> first refused it only after a short HIGH, and the field gap before it then decoded as a
> 50 µL dose); **a three-field frame with a tail under 300 ms** (it may be a four-field
> frame whose generation field a widened pulse cut off, and would announce no generation;
> review 1, I-2, which proposed 200 ms, but one late tick within Task 13's 103 ms bound
> makes a field gap 203 ms); and a four-field frame whose tail is under 1400 ms. A record
> that starts inside a frame's lead is exempt from the first: it sees any part of the lead.
> A LOW wider than 35 ms but under 97.5 ms, with a gap (not a lead) and config traffic
> after it, is read as a stretched pulse, so the frame stays in one piece and is unreadable
> rather than two frames.
>
> **Old records.** Every in-spec record made with the three-field format decodes exactly
> as before: an uncommitted differential of the previous decoder against this one, over
> every 0.5 ms record start and record end of all 16 old frames at both periods (314 912
> records), found no difference, and review 1's own grid (222 112 records) none either.
> **An old frame with an out-of-spec pulse or gap, a coarse recorder or a cold clock is now
> unreadable** (Jake's rule): review 1's extended differential (8.58 M records, clock ×0.98
> and ×1.03, recorder resolution 0–5 ms, doses after the frame) found 825 694 that differ,
> and 11 392 of 19 520 glitched old frames. Every difference is a lost announcement; none
> changes a volume or an announcement.

> **A frame is terminated by an observed LOW longer than the config-pulse ceiling (35 ms) —
> added 2026-09-12, because without it the format was ambiguous.** Task 3's review found that
> a frame truncated partway through its last field decodes *confidently and wrongly*: a
> 2-pulse flags field cut to 1 pulse reported `air_sensor_fitted=False` when the truth was
> `True`. The cause was not the decoder. **A complete frame and a truncated one both ended in
> a long HIGH, so nothing on the line distinguished them** — the format had no terminator, and
> the implementer correctly refused to guess one rather than paper over it.
>
> The terminator costs nothing physically, because in the primary case it is **what already
> happens**: arming pulls the line LOW, and any LOW above the 35 ms ceiling is unambiguous
> against a 20 ms config pulse. The configuration-change-while-disarmed case emits the same
> LOW deliberately. There is no collision with the 50 ms minimum inter-dose gap, because that
> gap occurs between dose pulses **while armed** and a frame is anchored by its preamble.
>
> **A frame with no observed terminator decodes to nothing.** At a record boundary that is the
> conservative answer and the right one: this frame is what tells a reader whether a dose count
> means *volume delivered* or *revolutions completed* (§6.4), so a wrong answer is worse than
> no answer.

**The two encodings cannot be confused, structurally rather than by convention:**

| | Polarity | Baseline | Width | Arm state |
|---|---|---|---|---|
| Dose | HIGH-going | LOW | ≥ `min_dose` (§2.2); ~200·N ms nominal | armed only |
| Config | LOW-going | HIGH | 20 ms | disarmed only |

Opposite polarity, opposite baseline, an order of magnitude apart in width, and mutually
exclusive arm states. A decoder that confuses them has to get all four wrong at once.

See §4.3 for why letting the supervisor drive this line does not cost the "can only
subtract" property.

Consequences:

- **Counting completed pulses gives delivered volume exactly**: N × µL/dose. Not a
  calibrated estimate of an open time — a count of positive displacements.
- **A flat battery, a dead box or an unplugged cable is a recorded state**, not silence.
  `wl-shook`'s design spec lists "no low-battery cutoff, fails silently" as an accepted
  unresolved risk (its decision 9); the same failure is closed here at no cost.
- Dose pulses are active-HIGH, matching house convention for event lines.

### 2.3 What §2.2 asks of `wl-sync` — a board change

**Answered 2026-12-07 (ruling R-L73): `wl-sync` accepted both.** At `8a0cdeb` on `wl-sync`'s branch `breakout-rev-b` (local to `wl-sync`, not pushed, not merged to `main`; the hash may move if they rebase before merging), `wl-sync`'s own
documents record `J5B` as our reward-witness input, in rev B of the breakout (not rev A; not yet
built): `docs/superpowers/plans/2026-11-22-breakout-routing-rulings.md` ruling 93 (line 107),
`docs/superpowers/specs/2026-12-07-breakout-rev-b-design.md` (addendum, lines 206-223) and
`hardware/breakout/netlist-contract.json` (lines 3155-3168). The wiring: `J5` pad 3 →
`RWD_WIT_BNC` → `R264` 100 Ω → `RWD_WIT_CLAMP` (`D49` BAT54S, high side +5V, low side `DGND`) →
`U7` (SN74LVC541) A3 → Y3 → `RWD_WIT_PI` → `J7` pin 12, the Pi's GPIO18. `R265`, 15 kΩ 1 %, pulls
the line up to +3V3 (inside item 2's 10–18 kΩ), and there is no pull-down. **There is no AHCT541
leg and no NI optocoupler copy**, because all 24 NI optocoupler channels are in use: the sync box
alone records the witness, and it reaches NI and Intan time through the box's barcode alignment.
Silkscreen: "J5B RWD WITNESS". Our two requirements on the recorder: a HIGH bias (met) and
J_edge + r_rec ≤ 0.6 ms (met by design, to be confirmed when bring-up measures it on the real
recorder). **From `wl-sync`'s session, not yet in their repository:** the timestamp resolution is
about 1 µs by design (PIO `tick_us`), and GPIO18 logging needs a `wl-sync` software change that
has not been written (their addendum, line 223, says the same of the box's software); and the
pull-up's worst case is 15.15 kΩ at 43 µA, 3.135 − 0.65 = 2.48 V against the 2.15 V needed (their
`[reward_witness_pullup]`, `hardware/datasheet-params.toml` line 1527, also counts 7 µA of their
own leakage and gets 2.38 V, still 0.23 V over). The two items below are the ask as made; the
answer is above.

`J5B` existed as a connector but was not wired to an input when we asked. Two things were needed,
and the second was missed until Task 0's review.

**1. One inbound channel** — 100 Ω + BAT54S clamp + one LVC541 channel + one buffer channel,
the same front end every other `wl-sync` input has (answered: the front end without the buffer
channel; see above). `wl-sync/hardware/README.md:1058-1079`
shows `U10`'s channel table fully populated ("spent its last 5 spare channels"), so channel
availability must be confirmed, not assumed. *(Narrowed 2026-09-12: this spec previously said
"several buffer banks are fully spent"; only `U10` is supportable from the source — `U11` and
`U15` show unassigned channels. The ask is unchanged.)*

**2. A bias pull-up on that channel, of 10–47 kΩ to +5V or 10–18 kΩ to +3V3 — a requirement**
(ruling R-L65 for the floor, 10 kΩ nominal with ±1 % allowed, so ≥ 9.90 kΩ actual, ruling
R-L71; R-L70 and R-L70a for the ceiling, which depends on the rail; it was "4.7 kΩ or more, 10 kΩ recommended" under R-L64) — because the standard front end has
none, and without one an unplugged cable floats rather than reading FAULT (see §2.2's
correction). The value is `wl-sync`'s to choose **within that range**; 10 kΩ, the `RWD_BTN`
precedent, meets it exactly. **The ceiling depends on the rail and on the receiver (rulings R-L70, R-L70a, R-L71).** The released HIGH is the pull-up less what leaks into `WITNESS_DRV`, and this side promises **≤ 43 µA** at 66 °C (§12). The ceiling is computed against `wl-sync`'s receiver, its LVC541's V_IH of 2.0 V plus the same 0.15 V guard, with the rail 5 % low: to **+5V** (4.75 V) 43 µA allows (4.75 − 2.15) V / 43 µA = 60.5 kΩ, and the ceiling is **47 kΩ**, leaving 2.73 V, 0.58 V over (2.68 V in `bnc_loops.py` case Z, with the bench's TVS shunt; 1.78 V at 68 kΩ); 56 kΩ, the E12 value just below the limit, would leave only 0.19 V, and 72 mV for a +5 % part. To **+3V3** (3.135 V; `wl-sync`'s LVC541 rail, an LD1117S33 from +5V; 3.135 V is conservative against ST DocID2572 Rev 38 Table 6's 3.235 V minimum, and Table 12's 3.16 V for the C grade, at Vin ≥ 4.75 V) it allows (3.135 − 2.15) V / 43 µA = 22.9 kΩ, and the ceiling is **18 kΩ**, leaving 2.36 V, 0.21 V over (2.34 V in case Z3); 22 kΩ would leave 39 mV, and 47 kΩ 1.11 V, below V_IH. At the floor, nominal 10 kΩ, the same arithmetic allows ≈ 260 µA (+5V) or ≈ 99 µA (+3V3) (more at 9.90 kΩ), so the floor is set by the LOW and the ceiling by the HIGH. The ask names the rail because `wl-sync`'s inbound clamp goes to +5V and its LVC541 to +3V3, and either reading is natural. **A receiver with a higher threshold computes its own ceiling:** `wl-touchtrain`'s SN74LVC1G17 (VT+ max 2.74 V) on +3V3 at 3.2505 V, with its own 7 µA and our 43 µA, allows (3.2505 − 2.74) V / 50 µA = 10.2 kΩ, which its pull-up, `R34`, meets: since its ruling R71 a 10 kΩ 0.1 % thin-film part, YAGEO RT0603BRB0710KL, 9.99–10.01 kΩ (`wl-touchtrain` `hardware/part-selection.md` §15.4 and `hardware/carrier/carrier-bom.csv`, `main` at 3e11dcf; until R71 a 1 % part, at most 10.1 kΩ). Its §15.4 takes its budget at that +0.1 % end, 10.01 kΩ: **51.00 µA in all, 44.00 µA ours**, 43.95 µA once its own ESD321 (≤ 50 nA) is counted, so our 43 µA leaves it **about 0.95 µA, about 9.5 mV** at its node; its R71 calls 43 µA a hard ceiling. The +3V3 ceiling above is not its ceiling. The only receiver known to exist, `wl-touchtrain`'s, uses
10 kΩ to +3V3 (its `hardware/part-selection.md` §7), and `wl-sync` has no PCB yet, so the
floor costs nothing to any board. **State the requirement, not the topology** — the same courtesy
§11.1's second ask already extends.

*Why the bound (added 2026-12-06, Step 9f; worst case added in fix round 1).* Our LOW is
`U9`'s phototransistor sinking that pull-up through two 100 Ω resistors in series, `wl-sync`'s
own and our `R23`, so the LOW at `wl-sync`'s pin is `U9`'s VCE(sat) plus the line current
through 200 Ω. **The threshold it is held under** is `wl-sync`'s receiver: an SN74LVC541A
channel, **V_IL max 0.8 V** (the figure `wl-sync`'s own `gen_breakout_taskpc_digital.py` note
cites). Less a **0.15 V guard band** for ground offset and noise at that input, the
requirement is a **LOW ≤ 0.65 V**. **The worst case** takes VCE(sat) at Toshiba's guarantee,
**0.3 V** (TLP291 data sheet, 2014-09-22, p.4: at IC = 2.4 mA, IF = 8 mA for every rank, and
at IC = 0.2 mA, IF = 1 mA for Rank GB; at the 10 kΩ floor `U9` runs between them, IC ≤ 0.49 mA
at IF ≈ 6.3–8.1 mA, a forced ratio IC/IF ≤ 0.08 against the guarantees' 0.30 and 0.20, so this
is an interpolation of two guarantees, said as one), the weakest LED drive (6.3 mA: VF 1.4 V
max, p.3) and the pull-up's rail 5 % high. **Those are 25 °C figures**: p.4's table
is stated at Ta = 25 °C. **Temperature is covered by a hot case.** The box's stated interior
range tops out at **66 °C** (§5: the pass devices' heatsinks give Tj = Ta_inside + 58.9 K
≤ 125 °C; §14), and the cold end is the lab's 25 ± 15 °C (§6.4), where p.7 puts VCE(sat) at or
below its 25 °C value. The hot case scales the 0.3 V guarantee by p.7's VCE(sat)–Ta reference
curve (×1.20 from 25 to 66 °C, the steeper of its two curves) and the sink by its IC–Ta curve
(×0.75) — a reference curve, not a guarantee, which is why §12's witness row measures at the
hot soak. **The forced ratio must also survive ageing** (ruling R-L65). `U9`'s LED is lit whenever the box is armed and idle, for hours a day, and a
phototransistor coupler's CTR falls with LED current-hours. Toshiba publishes one ageing
figure: **Dt = 0.5**, CTR halved over ten years (44,000 h at a 50 % working ratio;
application note AKX00788, *Basic Characteristics and Application Circuit Design of
Transistor Output Photocouplers*, Rev.3.0, p.12 — a generic example: "consider the
degradation of CTR to be 50% (Dt =0.5)", drawn from its Fig. 2.14, a life test at
IF = 20 mA and Ta = 25 °C; `U9` runs at 6.3–8.1 mA and up to 66 °C, conditions it does not
test). Taken with the saturated CTR of ≥ 30 % at VCE = 0.4 V — two guarantees anchor it, Rank
GB's row at IF = 1 mA and the all-rank row at IF = 8 mA (IC ≥ 2.4 mA at VCE(sat) ≤ 0.3 V),
p.4, which bracket the drive — at the weakest 6.3 mA drive and the 66 °C factor above
(×0.75), the aged, hot `U9` sinks **0.71 mA** at VCE = 0.4 V. **That is a design figure, not
a guarantee:** it is Toshiba's saturated-CTR guarantee × its application note's generic Dt ×
its reference IC–Ta curve, and a reference curve is not a met requirement (ruling R-L64). The
method is the application note's own (AKX00788 p.16: minIC = IC(min) · DIF · Dt · DVCE · DTa,
evaluated at VCE = 0.4 V), so the knee is the guarantee's VCE and temperature enters once, as
DTa — unlike the unaged hot case, which also scales the knee ×1.20. Counted both ways (knee
0.48 V as well), the aged LOW at 10 kΩ is 0.589 V, still within 0.65 V (`bnc_loops.py` W7).
A 10 kΩ pull-up asks at most **0.485 mA** of the 0.71 mA at nominal — 1.46×, so the LOW holds
until CTR has fallen to 0.34 of new rather than 0.5 — and **0.490 mA (1.45×) at 9.90 kΩ**,
the floor's −1 % end (ruling R-L71; 0.512 V, case W6m) — while 4.7 kΩ asks 1.00 mA, more than that
figure, so its VCE(sat) ≤ 0.3 V is no longer covered.
The aged column models that sink: 0.71 mA at VCE 0.40 V, at 66 °C. `hardware/spice/bnc_loops.py`:

| Pull-up | Worst, 25 °C (W2/W1) | Worst, 66 °C (W5/W4) | to 0.65 V | to 0.8 V | **Aged, 66 °C (W6/Y)** | to 0.65 V | to 0.8 V | Typical, 25 °C |
|---|---|---|---|---|---|---|---|---|
| **10 kΩ — the floor (a requirement, nominal, ±1 % allowed; 10–47 kΩ to +5V, 10–18 kΩ to +3V3)** | 0.399 V | 0.458 V | 192 mV | 342 mV | **0.511 V** | **139 mV** | 289 mV | 0.22 V |
| 9.90 kΩ — the floor's −1 % end (R-L71) | — | — | — | — | **0.512 V** (W6m) | **138 mV** | 288 mV | — |
| 4.7 kΩ — below the floor (retired, R-L65) | 0.505 V | 0.564 V | 86 mV | 236 mV | **1.9 V — not a LOW** | — | — | 0.32 V |
| 3.3 kΩ — below the floor (retired, R-L64) | 0.587 V | 0.645 V | 5 mV | 155 mV | — | — | — | 0.40 V |

**Why the floor is 10 kΩ (ruling R-L65).** The bound was 3.3 kΩ until the
re-review of Step 9f's fix round 1: at 66 °C it met 0.65 V by 5 mV, on a scaled reference
curve — too thin to call a requirement met (ruling R-L64 raised it to 4.7 kΩ, 10 kΩ
recommended). Then ageing came in, through `wl-touchtrain`'s counterpart note and our
cross-check of it: with Toshiba's only
published ageing figure, the aged hot sink is 0.71 mA (a design figure, above), and 4.7 kΩ
asks 1.00 mA of it, so the 4.7 kΩ LOW is no longer covered once the part has aged. At 10 kΩ nominal it asks 0.485 mA
(0.490 mA, 1.45×, at 9.90 kΩ) and keeps 139 mV (138 mV at 9.90 kΩ) under the requirement, aged and hot, on top of the 0.15 V guard band. The
recommendation therefore becomes the requirement. It costs nothing: `wl-sync` has no PCB,
the kiosk already fits 10 kΩ. What the released HIGH costs is a leakage budget, not a
pull-up value: this side promises **≤ 43 µA** at 66 °C, inside the kiosk's budget of
43.95 µA (`wl-touchtrain` `hardware/part-selection.md` §15.4 at 3e11dcf; rulings R-L69, R-L71), and §12's hot-soak row holds every
board to it. The ~4.2 V (about 80 µA through 10 kΩ from 5 V) estimated when R-L65 was made was the
unscaled case, which that budget rejects; no data-sheet row closes the budget at 66 °C
(`hardware/part-selection.md` §13.3; §14). The typical column uses VCE(sat) ≈ 0.13 V from
p.7's reference curve. Rank GB's CTR (≥ 100 % at IF = 5 mA, p.2) leaves `U9` able to sink
several mA; saturation, not CTR, sets the LOW. At 1 kΩ the line asks ~4.2 mA and the two
100 Ω alone drop ~0.84 V, past V_IL whatever the rank (0.94 V typical, 1.14 V worst). **The
1 kΩ frame-time-input precedent, which this section used to cite, is struck** — it was never
an input convention (§2.2's correction), and at that value the witness LOW is not a LOW.
`docs/wl-sync-interface-note.md` carries the bound to `wl-sync`.

Without item 2, the witness line's most valuable property — that a dead, unpowered or
unplugged box is a *recorded* state rather than silence — does not exist, and nothing on
either board would reveal its absence.

**`wl-sync` has no `.kicad_pcb` yet.** *(Stale since 2026-12-06; it was true when this was
written, and it is why the interface note (§11.1) is an early deliverable rather than a closing
one. The answer landed in rev B, the replacement for the routed rev A board.)* This ask was cheap
then and a respin later.

**Fallback if no channel is free — not taken (2026-12-07).** Route the witness to a spare Intan or
NI input instead; loses co-location with the reward connector; loses nothing electrically. It was
the plan if `wl-sync` said no. They said yes, so `J5B` carries the witness and no Intan or NI input
is used for it. The fallback stays written here in case rev B is dropped or `J5B` is taken back.

### 2.4 A naming hazard to raise with `wl-sync`, not to fix unilaterally

`wl-sync` currently calls the OR-gate output `RWD_DLVR` and optocouples it to both NI and
Intan as *reward delivered*. Once this device exists, that net is **reward commanded**
(including manual), and the `J5B` line is reward *delivered*. The nets are theirs to name;
the interface note raises the ambiguity and proposes the distinction.

---

## 3. Dose model: volume is doses, not time

`wl-expcontroller/docs/superpowers/specs/2026-08-31-S6-io-subsystem-design.md` §4 states
the current model verbatim:

> **Volume is time**, so the pump calibration (ml per ms) is what makes the accounting mean
> anything. [...] An uncalibrated pump makes every fluid number fiction.

and, of the reward line, *"we never drive the pump"*. Its open item #4 is "Pump calibration
procedure and schedule", blocking "fluid accounting meaning anything".

**This design breaks "volume is time" deliberately.** A peristaltic pump's mL-per-ms is not
constant — motor dynamics dominate at short pulse widths, so a 50 ms pulse delivers far less
than half what a 100 ms pulse does. Honouring the existing contract with a bare pump would
silently corrupt welfare accounting in exactly the regime the rig uses most.

Instead:

- **One rising edge → one dose of 50 µL.** Pulse width discarded.
- **A larger reward is a burst of N pulses = N doses.** Quantised, and since `wl-sync`
  records every edge, delivered volume is a count.
- Dose size is a calibration constant (§9), set by DIP switches, recorded in the session
  snapshot.

This closes `wl-expcontroller` open item #4 and upgrades its §4 claim — *"Our commanded
total is a lower bound on fluid delivered"* — from a bound to a measurement.

### 3.1 Rates and queueing

| | |
|---|---|
| Dose duration | **296.3 ms** (200 steps at 675 steps/s); published as 300 ms |
| Inter-dose gap | **≥ 49.6 ms (34 steps of the crystal clock), measured from dose COMPLETION** — see below |
| Dose period | dose duration + 34 steps → 346.7 ms and **2.88 doses/s at the nominal 1-revolution dose**; 1.56, 1.06 and 0.81 doses/s at two, three and four revolutions |
| Dose queue depth | 15, **while armed**. **Saturates — never wraps.** Overflow latches `QUEUE_OVERFLOW` until the supervisor clears it. **Empty whenever `ARM` is LOW (Step 9t)** — see below |
| Hardware re-trigger inhibit | **34 steps, 49.6 to 51.1 ms, counted from dose COMPLETION**, off the crystal step clock, independent of firmware — see below |
| Minimum LOW between dose pulses | **46 ms** as a recorder sees it: 33.5 steps, less the fall's two-step synchroniser (§6.1). It is what keeps consecutive doses from merging into an apparent stuck-HIGH fault (§2.2) |
| Minimum LOW between **commands** at `J4` | **≥ 5 ms** (added 2026-12-06, Step 9f review M-2) — `U6` turns off in ~2 ms into `R19`'s 100 kΩ (§4.1), so two commands closer than that reach the sequencer as one edge and one dose is lost. Owed to `wl-sync`'s burst (§11.1) and to the kiosk |
| Minimum HIGH of a **command** at `J4` | **≥ 1 ms — an accepted minimum** (added 2026-12-07, Step 9h; ruling R-L66). The kiosk (`wl-touchtrain`, its spec §3.5) states "Pulses ≥ 1 ms" from an earlier reply of this project's, which no document here recorded until now. The pulse's width carries nothing (one rising edge is one dose, §3); it need only be long enough for `U6` to turn on and `REWARD_IN` to rise through the 74HCT14, which at the kiosk's 0.613 mA LED current is **estimated at tens of µs**: Toshiba gives turn-on only at IF = 16 mA (RL = 1.9 kΩ: 2 µs typ in the 2014 data sheet, p.4; 0.5 µs in the 2026-09-30 `TLP291(SE` sheet, §10 and Fig. 11.14), and neither sheet has a switching curve against IF. Scaled inversely with IF, 0.5–2 µs at 16 mA is ~15–50 µs at 0.613 mA — an estimate, not a data-sheet figure, which §12's per-board input row checks with a 1 ms command. 1 ms is about 20× the estimate. The kiosk sends 10 ms |

> **Why the limiter counts from dose COMPLETION — corrected 2026-09-12 by Task 7's review.**
> This table used to say "250 ms minimum re-trigger interval" and "max sustained 4 doses/s",
> both written while implicitly assuming a 1-revolution dose. Measured from dose *start*, a
> 250 ms inhibit delivers the required gap only at 1 revolution:
>
> | Preset | Dose | Ready at | Gap |
> |---|---|---|---|
> | 1 rev | 200 ms | 250 ms | 50 ms ✓ |
> | 2 rev | 400 ms | 250 ms | **~1 ms — doses merge** |
> | 4 rev | 800 ms | 250 ms | **~1 ms — doses merge** |
>
> 2–4 revolutions are **spec-legal presets** (§4.2), so this is reachable configuration rather
> than misuse — and the point of putting the limiter in hardware was to stop depending on an
> operator convention.
>
> *(The table above is the 1 kHz board's. At 675 Hz the same fault would come at the same place: the
> gap must be counted from completion.)*
>
> **The invariant is the gap, not the period.** Count 50 ms from `DOSE_DONE`: period = dose
> duration + 50 ms, giving 250 ms / 4 doses/s at 1 revolution exactly as before, and
> 850 ms / 1.18 doses/s at 4. That fall-off is **the correct welfare property, not a side
> effect** — a fixed doses-per-second cap would permit four times the *volume* per second at a
> 4-revolution preset. Volume rate is what matters to an animal; dose rate was a proxy that
> coincided with it at exactly one setting.
>
> **And the queue must saturate rather than wrap.** A bare binary counter rolls 15→0 on the next
> edge, which does not lose one request — it forgets fifteen pending doses and silently
> under-delivers. `QUEUE_OVERFLOW` must also **latch** until cleared: a momentary level pulse can
> be missed entirely by a supervisor not watching at that instant. Dropping requests beyond the
> depth is acceptable and recordable; losing the queue's contents while reporting nothing is not.
>
> The latch needs a clear line: **`QUEUE_OVERFLOW_CLR_N`**, active-low, driven by the
> supervisor (§4.3), idling HIGH so **a hung or absent supervisor leaves the fault standing**
> rather than silently clearing it. Polarity is in the name deliberately — this is exactly
> the class of signal that inverts silently.

> **Why the rate limiter is a counter and not an RC monostable — added 2026-09-12 from Task 7.**
> That 50 ms is not slack; it is the margin the witness decoder needs. It must stay above the
> **35 ms config-pulse ceiling** (§2.2.1) or two consecutive doses decode as a *configuration
> frame*, silently dropping reward events from the welfare count.
>
> `gap = T_retrigger − T_dose = 250 − 200 ms`, so the tolerance budget on `T_retrigger` is
> **−6 %**. A 74HC123's width varies **±20 %** routinely once K-factor, R and C tolerances stack.
> At −10 % the gap is 25 ms and the doses merge.
>
> The sequencer already carries a crystal-derived 1 kHz step clock. Counting 250 of its edges
> gives the same interval at ~50 ppm. **A timing constant that the recorded data's interpretation
> depends on does not belong in an RC network** — and the coupling is invisible from the sheet
> that hosts it, since the consequence lands three tasks away in the decoder.
>
> **Step 9n (ruling R-L82): the preset is 34 steps of 1.4815 ms, 50.4 ms.** Fifty steps would have
> been 74 ms and cost 6 % of the rate for nothing. Thirty-four is the count nearest to the old
> 50 ms, and it leaves the observed LOW 11 ms above the 35 ms ceiling.

**Step 9t (the owner's "Throw them away when stopped", 2026-12-23): a stop empties the queue.**
`QUEUE_CLR = NOT(ARM)`, from a spare inverter of `U54`, drives the queue counter's clear (`U11` pin 14,
which only `POR` drove before). So the queue holds rewards only behind a running dose or the 50 ms
inhibit, never through a stop, and nothing is given late. The clear is hardware: it works with the MCU
dead or in reset. It needs no POR term, because `RUN_PERMIT` holds `ARM` LOW through POR.
`QUEUE_OVERFLOW` cannot be set by a stop or a re-arm: the clear only makes room. It still means what it
meant, that the queue filled while armed; a discard at a stop is not counted there. **The host sees a
discard as `armed=0` with its `why`, and the peers as a dark witness.**

**The overflow latch sets only on a refused request (Step 9t fix round 1).** Until then it also set as the
15th *waiting* request was accepted, so a reader that kept 15 outstanding set it with nothing lost. `U20`
pin 2 now reads the start of a request (`REWARD_EDGE_P`, `U16` pin 13) instead of its end; no part was added.
Fix round 2 removed the one case left, a request within one pulse of a dose start that was both counted and flagged:
the latch now sets exactly when a request is refused (`tests/test_queue_overlap.py`).

**A request that meets a dose start is counted once (Step 9t fix round 2, ruling R-L111).** The queue counter
(`U11`, a 74HC193) counts requests on one clock and doses on the other, and each count needs the other clock HIGH
(TI SCLS122, note B). Both clocks were 12 µs LOW pulses started by unrelated events. So a request in the 12 µs before
a dose start was lost, and one in the 12 µs after it added a dose nobody asked for. `ovf` showed neither. Now:

| Pulse | Made by | Starts at | Nominal | Range (ngspice, §12) |
|---|---|---|---|---|
| WAIT | `U20` unit 2, `R219` 47 kΩ, `C216` 1 nF | the request (`REWARD_IN` rising) | 26 µs | 19.3–34.6 µs |
| BUSY | `U16` unit 1, its R now 100 kΩ (was 22 kΩ) | WAIT's start, on the same output (`REQ_WAIT_N`) that holds the count shut | 55 µs | 40.2–75.4 µs |
| LOAD | `U16` unit 2, unchanged | the dose's start | 12 µs | 9.1–16.0 µs |

*(Fix round 3: these widths were 21, 45 and 10 µs. They used K = 0.45, which holds only above 10 nF. The Philips sheet's
Fig 10 (74HC123, Rev. 03, 2004) gives 1.17 to 1.28 times that at 1 nF, so K is about 0.55. These are typical curves from one maker's old
sheet. The placed part is Nexperia's, so §12 measures the widths.)*

- **The count.** `REWARD_COUNT_P = REWARD_EDGE_P · REQ_WAIT_N` (`U209`, an SN74LVC1G08) is HIGH from WAIT's end to BUSY's
  end, and it is the request clock. A dose that started before the request has finished its LOAD by then.
- **The count cannot rise twice (fix round 3, ruling R-L112).** BUSY is triggered by `REQ_WAIT_N`, the output that holds
  the count shut, so the gate is shut before BUSY begins. In fix round 2 it was triggered by the same monostable's other
  output, and a board whose `REQ_WAIT_N` was the slower of the two, by 35 ns at typical delays, counted every request twice.
- **No dose starts during BUSY.** `ARM_NO_REQ = ARM · REQ_BUSY_N` (a spare section of `U8`) replaces `ARM` in the start gate `U25`.
- **A start is whole or absent.** BUSY can close the gate in the middle of a start. `R220` 10 kΩ and `C218` 1 nF now feed
  `U30`'s Schmitt input, so its set pulse is at least 1.9 µs long or does not happen. Without them a phase window of
  84 to 160 ns gave a dose without its count.
- **What it costs in time.** A request reaches the count 40 to 76 µs after `REWARD_IN` (was about 12), inside the 0.1 ms
  that the request figures always allowed. A start that meets a request waits up to 82 µs, so the stalled gap
  is 194.9 ms (was 194.8) and the in-step gap 54.2 ms (was 54.1). The 60 and 350 ms rules stay.
- **Limit: two edges very close together.** Contract commands are at least 1 ms, so each is counted. Stray light is not
  bound by that. The input filter can pass edges 32.2 µs apart, and WAIT is 26 µs but can reach 34.6. Two edges inside one WAIT
  are **not counted at all**; they never give an extra dose.
- **Limit: chatter holds dose starts off.** Edges closer together than BUSY (40 to 75 µs, by board; so about 13 to 31 kHz) keep BUSY
  running, and no dose starts while they last. Three requests followed by 0.3 s of such chatter gave one dose start, where the old circuit gave four.
  The queue fills and sets `ovf`, as before, and the waiting doses run when the chatter stops. **Meanwhile the
  box reads armed and lit with doses owed, so a reader's "queue empty" at 350 ms would be wrong.** It needs an uncapped reward
  port under fast-flickering light, or a noisy transmitter at the far end. The cap prevents the first.
- **Evidence.** Simulated on the placed netlist (`tests/test_queue_overlap.py`): 1 to 14 waiting, an empty and a full queue,
  typical and maximum delays, every corner of the three pulses, at 0.5 µs steps and at 2 ns where they contend. The old
  circuit is the failing control. Also 240 random boards with every output's delay independent, at 0.2 to 2 times its
  data sheet's figure: none wrong, where fix round 2's wiring fails. Single faults: design-review BL-46. Not measured: §12 has the row.

**A limit on doses, whatever the cause (ruling R-L113; wired in Step 9t, in the firmware since Step 9u).** One stuck net can
give doses, or one dose, without end (BL-46). Three can run the pump while the box reads armed and lit, and `ARM_SW` does not stop those (R4-5). The supervisor counts requests and doses itself and drops `ARM_SW` when they disagree. `REWARD_IN` reaches it ahead of the queue: `U50`'s third buffer, 1 kΩ (`R221`), PA8 (`REQUEST_TAP_MCU`, `TIM1_CH1`).
`R222`, 100 kΩ to GND at the buffer's input, makes an open trace read "no request". The buffer is one-way, so nothing
the MCU does reaches `REWARD_IN`. TIM1 counts its rising edges in hardware, as TIM3 counts `STEP`'s.

- **What it compares** (`dose_limit_step` in `wl_juicer/supervisor.py`; `wlj_limit_step` in the C core). A request adds
  one credit, to at most 16 (the queue's 15 and the dose under way). A dose is a run of steps after 10 ms with none; its
  start takes one credit. All credit is cleared while the box is disarmed, and after 100 ms with no step and no request.
- **It stops the box** when any of these happens: (1) a dose starts with no credit; (2) one unbroken run is more than 4 steps
  longer than the preset the box announced, whatever the credit; (3) a request on its own is followed by
  100 ms with no step; (4) steps are seen on 8 ticks while `ARM_SW` is LOW and the gate is open, so they are not a dose, `PRIME`, `PURGE` or a park.
- **Stopping is two things at once:** `ARM_SW` falls, and the motor's current is cut (`MOTOR_CUT_MCU`, §4.2). The cut is what stops the steps that `ARM_SW` does not: the step
  logic runs on, and the pump stands still. While it lasts, `PRIME` and `PURGE` pump nothing either.
- **It stays stopped until a person switches the box off for at least 10 s, and on** (`why=limit`). `PRIME`, `PURGE`, a stall and a DIP change do not
  release it. Nor does an MCU reset: the latch is kept in RAM that a reset does not clear, with a check word, and counts only if the reset was not a power-up. The cut is driven again
  before anything else in the start-up. *(That this RAM keeps its contents over a reset is not stated in RM0454: §12 has the row. If it did not, the box would find the fault again, as below.)*
- **What still reaches the animal** (simulated on the netlist, the real tick, `tests/test_dose_limit.py`):

| Case | Extra fluid before the stop |
|---|---|
| A stuck net, the tick on time | at most 3 steps of the first extra dose (of 200 to 800), and 4 more when the fault leaves no gap between doses |
| The same with a flash write (a 45 ms tick) over it | at most 36 steps; 68 if one falls on the dose's start and another on its end (42 the most simulated). Writes are 100 revolutions apart, so not both |
| A stuck net after an overflow | one whole dose, then as above: a refused request still counts as a request |
| A stuck net within 100 ms of up to 16 edges that the queue did not count (closer than WAIT) | up to 16 whole doses, then the 17th is stopped. Contract commands are 1 ms or more and cannot do this |
| Steps that do not pass through `ARM` (the button bypass gate, BL-46), or `ARM` stuck HIGH while the box withholds it | at most 14 steps (3.5 µL); 45 with a flash write over it |
| The motor's current falling after any cut (§4.2) | about 5 ms, so up to 4 steps on top (reasoned; the cut alone is simulated) |
| Each MCU reset once it has stopped | 1 step at most, before the start-up drives the cut again (reasoned) |
| An MCU hang while a bypass fault runs, before it was caught | once: the watchdog's 74.7 ms, the start-up's 25 ms or so and the 14 steps, about 85 steps (21 µL; reasoned) |
| Each power cycle into the same fault | at most 3 steps, or 14 for a bypass fault |

- **What a single fault of the limit's own parts does:**

| Fault | Result |
|---|---|
| The request tap dead, LOW or HIGH (trace, `U50` section, PA8, TIM1) | the first dose asked for is stopped in its first steps: safe |
| The `STEP` tap dead (`U50` section, PD2, TIM3) | rule 3 stops the first request that comes on its own, about 100 ms (70 steps) into its dose |
| `U50` dead whole | the gate tap reads closed too, so the box never arms |
| The request tap noisy | **not covered:** extra edges are extra credit. Up to 16 doses with a second fault |
| The MCU hung | the watchdog resets it; `ARM_SW` falls to its pull-down |
| The MCU dead | **not covered:** no limit and no cut. The power switch stops the pump |
| `ARM_SW` or `ARM` stuck HIGH after the MCU | the cut stops the motor |
| The cut itself dead (§4.2) | `ARM_SW` still stops every dose. Steps that do not pass through `ARM` are reported as `limit` and go on |

- **Why a healthy box is not stopped, with one known exception (open item R1 below) and none tested for electrical noise (R2).** The tick reads the step count before the request count, and a request reaches its count
  before its dose's first step, so no dose is seen before its request. The margins (10 ms against a gap of 49.6 ms or more, 4 steps against 200 or 201
  edges, 100 ms against a start) hold over the HSI16's 0–85 °C, a 45 ms late tick and both 16-bit counters' wrap.
  Edges the queue merges, refuses or ignores only ever add credit. A tick 13 ms late or more does not itself make the dose rules stop the box, since it can hide a button's
  whole press; the next tick with a step does. (So an MCU whose every tick were that late would have no limit.)
- **The cut follows the two limits and nothing else** (the same tests, and the board model's). In no test of a healthy box did a reset, a flash write, a DIP change, a late tick or a press drive it. R1 below, which those tests do not hold, does. PB5 is not among the pins the boot loader drives, so `R223` holds it off there too.
- **Not measured.** §12 has the rows. RM0454 does not say in one sentence that TIM1 counts through a flash write's CPU stall.

**Fix before this design is ever built (review 1 of Step 9u, 2026-12-24).** This design is parked; nothing below is fixed. Simulated or reasoned, not measured.

- **R1. A healthy box can be stopped for good.** If the queue is emptied and the gate opens again between two ticks (a button's whole press, or a `POR` pulse, inside one flash write) and a request falls in that time, the hardware
  rightly drops the request. The firmware sees a request, an open gate and no steps, and rule 3 latches `limit` 100 ms later. It is rare, and it fails to a stop, not to fluid. Tried in the review: a tick 13 ms late or more neither
  starts nor continues rule 3, which does not cover a closure hidden in a shorter gap. Better: a hardware latch that says "the gate closed since you last looked".
- **R2. One false edge stops the box.** One extra `STEP` count while armed with no request owed, or one extra or missed count on the request tap, latches `limit` until power-off. Neither timer input is filtered. No noise has been seen or
  looked for. Consider a short digital filter on both, shorter than the shortest pulse the queue accepts, and two or three steps before rule 1 latches.
- **R3. A stop is lost if its kept words are damaged.** After a reset that was not a power-up, a pair that fails its check counts as "no stop". It should count as "stay stopped". The words also lie where a stack overflow comes first,
  and a supply dip under about 2.0 V reads as a power-up.
- **R4. A rule has no test.** Edges closer than 1 ms restart rule 3, and the code is right, but no test fails without it. Add: one request in the gap after a dose, then 0.3 s of edges 33, 40 or 54 µs apart.
- **R5. Not detected:** too little fluid (a counter that loads 200 steps for 800, or a queue output stuck LOW), and slow dripping while disarmed (two steps every 12 ms never latch; no single fault is known that does it).
- **R6. Values no test holds.** Letting go after 5 ms in place of 100 ms passes every test: pin it. The one credit at the arm edge and `was_open` can go, or be named as second guards.
- **R7. Off means off for 10 s.** The staff text (§9) now says so. That 10 s is enough has not been measured.
- **The `Q203` short, drain to gate.** PB5 LOW then holds `VREF` down and the pump is dead, but asserting the cut drives `VREF` to about 3 V: 2 to 3 A a phase, and the pump runs. The firmware does that if a button is
  held, or `SW10` left in, for 120 s: the pump then runs, with no limit, until the button is out. The motor gets hot first (22 to 49 W in its coils, against 5.4 W rated), and neither the fuses nor anything else dependably ends
  it. **Proposed:** about 1 µs after driving PB5 HIGH, read it back, and drive it LOW again if it reads LOW. Healthy, the pin drives only `Q203`'s gate and reads HIGH; shorted, it drives `VREF`'s 470 nF and reads LOW, and LOW is what stops the
  pump in that state. About 10 lines, on every pass and in `wlj_safe_outputs`. It needs a bench row with a real `Q203`, and with drain and gate bridged.

**A limit on `PRIME` and `PURGE`** (the owner, 2026-12-24: "Yes, with a generous limit"; Step 9u). **The figure below was decided by the owner on 2026-12-24 ("2 minutes is fine").**
A press that runs for **81 000 steps, 120 s at 675 steps/s, 20.25 mL at 50 µL a revolution,** has the motor's current cut, and the status line says `why=prime`.

- **Where the figure comes from.** The longest normal fill is §12's session prime, 5 to 10 mL (up to two volumes of §8's 5.0 mL line): 59.3 s for 10 mL. The limit is twice that.
  It also passes a fill with a tube worn to 80 % (74 s), and three volumes of a 3 m line (18 mL, 107 s). No document gives the reservoir's suction line or a daily flush volume: a longer flush is two presses.
- **It counts steps, so it is a volume,** and neither a clock's error nor a late tick moves it. A press that ends short of it starts the next from 0.
- **To go on: let go for a second, and press again.** The MCU has no tap on the buttons. It sees that `STEP` runs with the gate closed, which the cut does not change. Let go, the park steps on for at
  most 255 steps (0.38 s) with the rotor still, the stall trip ends it, and `STEP` stops; 0.1 s later the motor has its current back. The stall holds the box disarmed (`why=stall` or `gate`) until the next
  `PRIME`, which pumps on and parks on the index as ever. A press within that half second is the same press, and the cut holds.
- **A lead shorted to GND, or any stuck net that looks like a held button, is one press:** 20.25 mL at most, once, whatever resets the MCU (the count is kept as the latch is). Each power cycle allows it again.
  A lead that makes and breaks its contact is a new press each time.

**Not reachable, stated:** if `ARM` fell and rose again inside the same 12 µs load pulse, the queue would count
down from 0 to 15. Every real stop lasts at least one step, 1.48 ms, and a supervisor stop over 3.4 s.

A burst arriving faster than the pump can run is absorbed by the queue and delivered at the
sustained rate; the witness reports each dose as it actually happens, so the record stays
truthful about timing rather than about intent.

---

## 4. Signal chain and the dose sequencer

### 4.1 Input

> **Step 9o Part A (2026-12-14): the input is a fiber receiver.** The drawing and the
> optocoupler argument below are kept as the record.
>
> - **The chain is now** `U204` HFBR-2412TZ (pin 6 DATA, open collector) → `REWARD_IN_RAW`,
>   pulled up by `R19` (**2.2 kΩ 1 %** to +5V, was 100 kΩ) → **`R218` 10 kΩ 1 % → `REWARD_IN_FILT`,
>   `C214` 10 nF C0G to GND** (fix round 1) → `U205` unit 1 (**74HC14**, was `U7`'s HCT14) →
>   `REWARD_IN`.
> - **The lit-width filter (fix round 1, review I-2; ruling R-L94).** A lit interval shorter than
>   **54.9 µs at every corner** (about 85 µs typically), when **isolated**, never reaches `U205`, and so never reaches
>   the request's monostables (`U20` and `U16`, §3.1), which count any pulse that gets that far. A **1 ms command** passes at every
>   corner **within 238 µs**; the input releases within 0.21 ms. The added delay (55–238 µs) is
>   inside the witness's ±1 ms budget. It is not a POR hold: it filters at every moment, not only
>   at power-up. Timed model: `fiber_links.lit_pulse_reaches_schmitt`. It does not reject a train
>   of short pulses (chatter in the receiver's unspecified band) lit more than about half the
>   time, which walks `C214` down; the cap, the unplug-first rule and the link budget guard
>   against sustained light at the threshold (re-review 1, m-1).
> - **Lit pulls DATA LOW, so `REWARD_IN` goes HIGH: lit is a command.** Dark, a cut fiber or an
>   unpowered sender is no command.
> - **Thresholds.** Dark gives ≥ 4.23 V against VT+ max 3.15 V. Lit gives ≤ 0.5 V against VT− min
>   0.9 V; the receiver sinks ≤ 2.4 mA.
> - **Supply.** The receiver's VCC is +5V. U1's divider changed (12.4k/4.02k, 0.1 %) so that +5V
>   stays inside the receiver's 4.75–5.25 V: it is now 4.788–5.184 V.
> - **Retired:** `J4`, `FB1`, `R17`, `R18`, `D4`, `TVS1`, `NT1`, `U6`.
> - **What the fiber adds.**
>   - **Ambient light.** The receiver is guaranteed dark (DATA HIGH) only below **0.1 µW
>     (−40 dBm)**, and guaranteed lit only above 4 µW (−24 dBm). Between, its output is not
>     specified. Light of milliseconds into an open port can be a command. The reward port wears a
>     metal cap (L-com DSTCP-RSTADPTN) whenever it is empty; design-review BL-40.
>   - The receiver's power-up behaviour is unpublished: a §12 row.
>   - **The ≥ 5 ms command gap (§3.1) rested on `U6`'s ~2 ms turn-off** into 100 kΩ (its turn-on
>     was about 2 µs). The receiver turns off in about 0.1 µs and the filter releases within
>     0.21 ms, so the reason is gone. The figure is **kept** all the same (the controller's
>     ruling R-L95): no peer needs less, and it costs nothing.
> - **Arithmetic:** `hardware/gen/fiber_links.py`.

```
  CABLE SIDE: CHASSIS-referenced, never +5 V or GND              ║  INTERNAL SIDE: GND
                                                                 ║
J6 ══coax══ J4 ── FB1 ── R17 100 Ω ──┬───────┬── R18 3.6 kΩ ── U6 LED ─┐  ║        +5 V
            │                         │       │                         │  ║          │ R19 100 kΩ
            │                     D4 BAT54  TVS1 CDSOD323-T08L          │  ║  U6 photo-├── REWARD_IN_RAW ── 74HCT14 ── REWARD_IN
            │                  (both K: line, A: RWD_RTN)               │  ║  transistor   (Schmitt, inverting)
            │                         │       │                         │  ║          │
            │                         └───────┴──────── RWD_RTN ────────┘  ║         GND
            │                                              │               ║
       J4 shell (CHASSIS) ────────── NT1 net tie ──────────┘               ║
       (NT1's CHASSIS pad: a dedicated track ≤ 5 mm to a J4 shell pad; plan Task 12)
```

The isolation boundary runs through **U6** (TLP291(GB,E), ruling R-L61): its LED and
everything between `J4`'s centre pin and `J4`'s shell sit on the cable side, referenced to
`CHASSIS`, and touch neither `+5V` nor `GND`; its phototransistor, `R19` and the 74HCT14 are
on `GND` (§7.2). The LED current returns through `RWD_RTN`, which meets `CHASSIS` only through
the net tie `NT1`, whose `CHASSIS` pad is tracked to `J4`'s own shell pad (a layout rule, plan
Task 12 — the net tie alone only keeps `RWD_RTN` its own net), and from there through the
braid to `wl-sync`'s DGND — the reference its 74HCT32 drives against. `D4` is a single BAT54
(Nexperia `BAT54,215`), anode on `RWD_RTN`, cathode on the line: it holds the LED's reverse
voltage to one Schottky drop if the line goes below the shell, inside the TLP291's VR = 5 V
(Toshiba TLP291 data sheet, 2014-09-22, p.3).

**Positive transients: `TVS1` (fix round 1, ruling R-L62).** In normal drive nothing stresses
the line: the 74HCT32's output is 0 to VCC with VCC ≤ 5.5 V (TI SCLS064G, recommended
operating conditions), which puts 1.2 mA in the LED (IF max 50 mA) and 5.5 V across `D4`
(VR 30 V). But §7.5 ES-001 states the panel threat — 8 kV IEC 61000-4-2 — and a positive
strike on the centre pin reaches `RWD_IN_PROT` through `R17`'s 100 Ω and meets `D4`
reverse-biased: without a TVS, the BAT54's **30 V** VR (Nexperia Table 5, no avalanche or ESD
rating) is the binding rating on this line. *(An earlier version of this paragraph said no
document gives a source for a positive clamp; §7.5 does.)* So `TVS1`, a Bourns
**CDSOD323-T08L** (data sheet REV. 04/25/23), sits beside `D4`, cathode on the line, anode on
`RWD_RTN`:

| Question (R-L62) | Answer, from the data sheet |
|---|---|
| Standoff ≥ 5.5 V | VWM **8.0 V**; VBR ≥ 8.5 V at 1 mA |
| IEC 61000-4-2 rating | **±8 kV contact** (minimum), ±15 kV air |
| Leakage | **≤ 2 µA at VWM**, so no more at the line's ≤ 5.5 V: ≤ 0.2 % of 1.03 mA, ≤ 0.33 % of the kiosk's bounded 0.613 mA |
| Capacitance | **1.0 pF typical** at 0 V, 1 MHz (no maximum published): 0.1 ns against `R17` |
| What it clamps to | VC ≤ 13.4 V at 1 A; 18.3 V typical at 15 A (8/20 µs) — under the BAT54's 30 V |

`hardware/spice/bnc_loops.py` carries its worst-case leakage (2 µA at 5.5 V) and its 1 pF:
the LED current is 1.013 mA with it, as without. What the data sheet does not give is a
clamping voltage under the IEC waveform itself (first peak ~30 A at 8 kV), so the BAT54's
30 V during that first nanosecond rests on the TVS's rating and its placement (ES-001), not
on a stated residual (§14).

> **Corrected 2026-12-06 (Step 9f, ruling R-L60).** This drawing used to return the LED to
> `GND` and clamp the line with a BAT54S to `+5V`/`GND`, contradicting §7.2's floating
> internal 0 V. The generator followed the drawing. In a battery-only box the LED's only DC
> return was `R13`'s 1 MΩ: ~4 µA steady, ~1 mA for microseconds per edge through the EMC
> capacitors. The same fault on the witness side (§2.2) let a reward command lift `GND`
> ~4.9 V and put a HIGH on the witness for the command's length — a forged dose. Any earthed
> cable on the bench hid it. §12's floating-box BNC row now tests it.

LED current: (5 V − 1.2 V) / (3600 + 100) Ω = **1.03 mA** (ngspice on the fixed loop:
1.01 mA for the whole 199 ms command). **`R17` and `R18` are 1 % parts** (ruling R-L66): their
Value says so (`100 1%`, `3.6k 1%`), as `hardware/part-selection.md` §10.5 did for the VBAT
string, because the kiosk's bounded drive below is computed with them at +1 %, and at 5 % it
would fall to ~0.59 mA. The 100 Ω costs 103 mV; the HCT32 sees an equivalent
DC load of ~4.9 kΩ — the high-impedance logic input `R203`'s comment assumes. Series R
plus clamp is this lab's panel convention.

**The CTR argument (corrected 2026-12-06, fix round 1, ruling R-L61).** The TLP291 is a
phototransistor coupler: its output is CTR × IF. `R19` = 100 kΩ needs 5 V / 100 kΩ = 50 µA of
collector current to pull `REWARD_IN_RAW` fully LOW, which is **CTR ≥ 4.9 % at 1.03 mA**, and
**CTR ≥ 8.2 % at 0.613 mA** — the kiosk's bounded worst-case drive (`wl-touchtrain`, its
ruling R37: 74AHCT1G126 at VOH 3.8 V, guaranteed at −8 mA and VCC 4.5 V; `U6`'s LED at
1.4285 V, VF max 1.4 V plus the 10 °C cold end; their 100 Ω and our `R17`/`R18` at +1 %, their
47 kΩ BNC pull-down at −1 %; `hardware/spice/bnc_loops.py` case `I_kiosk_bounded`, 0.613 mA,
held ≥ 0.61 mA). The 0.68 mA this paragraph quoted until Step 9h was the same drive with the
LED at its nominal 1.2 V, not a worst case. **`U6` is ordered as Rank GB**, because GB is the only rank
the data sheet guarantees at this operating point. Toshiba's p.4 (Coupled Electrical
Characteristics) gives Rank GB two production-tested rows at IF = 1 mA: **saturated CTR
≥ 30 %** at VCE = 0.4 V, and **VCE(sat) ≤ 0.3 V** at IC = 0.2 mA. At 1.03 mA that is
≥ 0.31 mA available against the 50 µA needed — **6×, guaranteed** — and `REWARD_IN_RAW` sits
at ≤ 0.3 V, under the 74HCT14's VT− minimum of 0.5 V at VCC = 4.5 V (TI SCLS225G). Rank Y,
which this section named until fix round 1, has no row below IF = 5 mA (p.2's rank table is
CTR at 5 mA only); that is what an earlier version of this paragraph read as "nothing is
guaranteed for any rank", which was wrong for GB. The 1 mA guarantee does not reach the
kiosk's 0.613 mA, but 30 % at 1 mA against 8.2 % at 0.613 mA is a short extrapolation, and
§12's per-board row **confirms** it on every board, at ambient and at the hot soak (REWARD_IN
must switch at ≤ 0.5 mA; 0.613 mA is a **1.23×** margin over that screen). The LED current cannot be raised for margin: it is fixed by `R203`'s
premise above. If a board fails that row, the fix is a logic-output coupler, not a larger
`R19`. The 74HCT14 is a Schmitt trigger, so the slow phototransistor edge still gives one
clean edge.

The earlier "TLP2361-class" wording is **retired**: a TLP2361 is a logic-output coupler
whose output does not depend on CTR, and the board never had one.

**Propagation (corrected 2026-12-06, review M-2).** Turn-on — the dose-onset edge, `U6`
conducting and `REWARD_IN` going HIGH through the 74HCT14 — is microseconds: Toshiba's
Switching time vs RL curve (p.7, a reference curve at IF = 16 mA, not production-tested)
gives ton ≈ 2 µs at RL = 100 kΩ, inside the ±1 ms budget; the witness (§6.1) is derived from
the encoder rather than from this edge in any case. **Turn-off is about 2 ms** on the same
curve (toff ≈ 2 ms at 100 kΩ; p.4's 4–7 µs is at RL = 100 Ω and does not apply), so
`REWARD_IN` falls ~2 ms after the command does. Two commands with less LOW than that between
them merge into one, and one dose is lost. **The input therefore needs ≥ 5 ms LOW between
commands** (§3.1), which `wl-sync`'s burst (§11.1) and the kiosk (`wl-touchtrain`) are told.

### 4.2 Dose sequencer — hardware only

```
crystal ─→ 74HC4060 divider ─→ step clock (675 Hz)
                                    │
REWARD_IN ─→ edge detect ─→ [dose queue, up/down counter, depth 15]
                                    │
                        ┌───────────▼────────────┐
                        │ 74HC40103 ×2 (16-bit)  │  preset = revolutions × 200 steps
                        │ presettable down-count │  counts down, then stops
                        └───────────┬────────────┘
                                    │ AND: ARM (from supervisor)
                                    │ AND: rate-limit counter (crystal-derived)
                                    ▼
                              step pulses → §5 linear drive
```

**The stall hold (Step 9p; design-review BL-45; the owner's "Design the hold", 2026-12-19).** `ARM`
also needs the stall latch clear. `U208`, an SN74LVC2G08 at +5 V, adds two AND gates:
`ARM_GATE_X = ARM_PERMIT_PARK · STALL_N` (with `ARM_PERMIT_PARK = RUN_PERMIT · PARK_N`), so
`ARM = RUN_PERMIT · PARK_N · STALL_N · ARM_SW`; and **`DOSE_END_N = DOSE_DONE_CLK · ARM`** on the
dose latch's reset (Step 9t; `ARM_GATE_X` in its place from ruling R-L103, `STALL_N` at 3a3347d), so **any
stop** -- a stall, `PRIME`, `PURGE`, the park they start, or the supervisor's disarm -- ends the dose in flight
(§6.1, "A stall in the middle of a dose" and "A dose still in flight when `PRIME`/`PURGE` is
pressed"). Until Step 9t a disarm through `ARM_SW` (the supervisor: DIP, float, battery, air, or an MCU
reset) froze the dose and left it to the watchdog to end (§6.1). The park cannot fall during a normal dose: its
latch's only set is `PANEL_CLEAR`, a held button, and a dose cannot start while it is set. Both
gates are logic-level, active-HIGH permits. Levels: the LVC's V_IH 0.7 × VCC (3.63 V at the rail's
maximum) against an HC output's VCC − 0.1 V, and V_IL 0.3 × VCC against 0.1 V. Delay: 1–3.8 ns at 5 V
(TI SCES557E), one gate added to `RUN_PERMIT`/`PARK_N` → `ARM` and two to `DOSE_DONE_CLK` →
`DOSE_ACTIVE_BAR`'s gate path; `DOSE_DONE_CLK` is a level, LOW between normal doses (NOTE9). The
rate-limit ordering of fix round 4 starts downstream of it and is unchanged
(`tests/test_timed_model.py`, at datasheet maxima); the gate's own edges are clean on the timed model
(`tests/test_stall_hold.py`: one fall and one rise of `DOSE_END_N` per closure, the reset released
before any set can arrive).

**The queue's clear (Step 9t).** `QUEUE_CLR = NOT(ARM)` (`U54` unit 6, an SN74HCT04 inverter that was
spare) drives `U11` pin 14: §3.1. No package was added; five nets changed. **Fix round 2** adds one package
(`U209`), a spare half of `U20` and a spare section of `U8`, to keep a request and a dose start apart: §3.1.

`ARM_GATE_TAP` already reads `ARM_GATE_X`, so the
supervisor sees the closed gate with no new pin. **The supervisor still has no pin on `STALL`.**

**The crystal (Step 9n). 11.0592 MHz, Abracon ABL-11.0592MHZ-B2, divided by 2¹⁴ (the 74HC4060's
last stage) gives exactly 675 Hz. The network changed with it: 1 MΩ across the inverter, and the
second 27 pF at the crystal rather than at the inverter's output, so the 1 kΩ and that capacitor
form the phase-shift network. On the old network this crystal would have had 1.5 times the gain it
needs at typical values, and none at the worst corner. On the new one the calculated margin is at least 4.8 times the crystal's
largest ESR at every corner of `hardware/spice/step_clock_osc.py`, and the crystal's drive is at
most 0.67 mW of the 1 mW allowed. Calculated, not measured: §12 checks that it starts.

**Fallback, solderable.** The pads take any HC-49/US crystal. If the motor needs more time, a
10.000 MHz part gives 610 Hz and 327.7 ms a revolution, for about 11 % more energy a dose and the
same current and heat rate, and the sustained rate falls from 2.88 to about 2.6 doses/s (327.7 ms
plus the 34-step gap, 55.7 ms). Its limit is `T_fault`, which the firmware holds to
`WLJ_MAX_T_FAULT_MS` = 1400 ms so that it stays inside the configuration frame's 1450 ms lead and
tail (§2.2.1): at four revolutions, 4 × period + 200 ms ≤ 1400 ms, so the revolution may not exceed
300 ms. A 10 MHz box would have to be limited to three. The decoder's constants and the published
note would change with it. **Until a revision of `docs/fiber-interface-draft.md` and a firmware version
that identifies the crystal both exist, every juicer runs at 675 Hz** (ruling R-L100; the draft's §6):
a 10 MHz box is not fitted.

Discrete 74HC logic, matching the house style (`wl-sync` uses 74HCT123/32/14 for its own
reward path). Auditable, no firmware, deterministic timing.

**Dose size is set in whole revolutions, never in steps, and is nominally 1.** Two cascaded
74HC40103 give a 16-bit preset; the DIP switches set it to an integer multiple of 200 steps.
Keeping every setting a whole number of revolutions is what makes §5.2's phase-repeatability
property true for all of them rather than only for the nominal one. A preset that is *not* a
multiple of 200, or is outside 1–4 revolutions, is a configuration error: the supervisor
detects it and refuses to assert `ARM` — a use of its inhibit-only authority (§4.3) that
needs no new mechanism.

**This is a commissioning setting, not the reward-scaling mechanism.** Routine variation in
reward magnitude is by burst count from the task (decision 3); the DIP exists so the box can
be brought up against a different head geometry or recovered after a tube-bore change. The
1–4 bound is what keeps the witness pulse width, and therefore `T_fault` (§2.2), inside a
range a reader can interpret — an unbounded setting would let a dose pulse become
indistinguishable from a stuck line.

Finer adjustment than 50 µL comes from tube bore at calibration, not from trimming the step
count. Trimming steps would buy resolution by giving up the rotor-phase guarantee, which is
the wrong trade.

### 4.3 Supervisor MCU — can only ever subtract

Reads the encoder, air sensor, float switch, battery and temperature. Drives exactly three
things: `ARM` (one AND-gate input), `QUIET` (§6.2), and the configuration announcement
(§2.2.1).

> **Superseded 2026-12-07 (firmware plan 2026-11-07 Task 17): it drives more than three
> things.** It also drives `QUEUE_OVERFLOW_CLR_N`, which clears the reward-queue overflow latch
> (§3.1; firmware plan Task 4), and the one-way, isolated status TX (`STATUS_TX_MCU`, PA2,
> through the ISO7710 to the status M8; §7.2, `docs/wl-xcon-interface-note.md`). **Neither can
> reach `ARM`:** `ARM = RUN_PERMIT AND PARK_N AND STALL_N AND ARM_SW` (`STALL_N` since Step 9p,
> §4.2), with `RUN_PERMIT` made from PRIME, PURGE and power-on reset alone
> (`gen_juicer_sequencer.py`), and the status link has no receive path. A stall closes the gate
> the tap reads, so it reads `why=gate` for its first 10 ms and then `why=stall` (Step 9u, ruling R-L106: the gate closed with no
> `STEP` in it), where `PRIME`, `PURGE` and the park read `why=gate`. **A fifth input to its decision, Step 9u:** `REWARD_IN`'s own count
> (`REQUEST_TAP_MCU`, PA8), for the limit on doses (§3.1); it too can only withhold `ARM`. `QUIET` is the hardware-derived OR with `QUIET_SW` (the main plan's net-naming note).
> **N-2 is closed by the gate tap:** the supervisor reads the ARM gate's own output through a
> one-way buffer (`ARM_GATE_TAP_MCU`, PB14; firmware plan Tasks 2 and 9), and announces and
> asserts `ARM_SW` only while the gate is open; N-2's strict xfail is a passing test.

**Operating range: 0–85 °C at the MCU (firmware plan Task 13 review 1).** This is a stated
requirement, not only a test row's caveat. The supervisor runs on HSI16, whose error over
0–85 °C (DS12991 Rev 6 Table 38: −1.85/+1.55 %) uses 1.885 ms of the configuration
announcement's 2.5 ms tolerance (§2.2.1). Over −40–85 °C the clock alone takes 2.93 ms and
overruns it, so a box colder than 0 °C fails safe (every announcement unreadable, never a wrong
one), and is outside what this design supports. The lead margin, 50/1450 = 3.45 %, holds over
the full −40–85 °C range. The hot end is bounded first by §5's 66 °C interior; §12's thermal
row measures the interior.

**It can also cut the motor's current (Step 9t fix round 5; the owner, 2026-12-24: "Add it"). Step 9u's firmware drives it: §3.1.** `ARM_SW` does not stop `PRIME`, `PURGE`, the park, or a stuck gate in their path (design-review BL-46). `MOTOR_CUT_MCU` (PB5, pad 44)
HIGH turns on `Q203` (AO3400A), which shorts `VREF` to GND. `VREF` sets both phases' current (§5), so the motor loses its torque whatever `STEP` does.
- **How well it cuts** *(simulated, `hardware/spice/motor_cut.py`):* from 0.68 A to at most 0.04 A a phase within 5 ms. On release the current peaks no higher than in an ordinary reversal.
- **Off unless driven.** `R223` (100 kΩ, at `Q203`'s gate) holds it off while the MCU is in reset, in its boot loader or without power. `PRIME`, `PURGE` and
  doses then work as before. So it does not help if the MCU itself has failed.
- **In health** *(calculated and simulated):* `Q203`'s hot leakage lowers the phase current by at most 1.0 % at 55 °C and 2.1 % at 66 °C (scaled), about as much as
  the op-amp's own offset can. An undriven gate track moves `VREF` by at most 0.09 %. This is torque only: a dose is a count of steps.
- **After a cut the rotor is free,** so the tube may turn it back. One `PRIME` is needed before the next certified dose.
- **It cannot give fluid by itself:** it adds no path to `STEP` or `DIR`. Its own faults are in BL-46: one of them (`Q203` failed open, or its gate track cut) shows nowhere, so §12 tests it on every new board.
- **A time limit on `PRIME` and `PURGE`, in software** (the owner, 2026-12-24: "Yes, with a generous limit"): **81 000 steps: 120 s, 20.25 mL**, accepted by the owner the same day. Built in Step 9u's firmware (§3.1, §7.3).

**It has no path to generate a step pulse.** A hung, wrong or malicious supervisor can stop
rewards; it cannot cause one, enlarge one, or speed them up. `wl-expcontroller`'s
architecture doc lists "reward scheduling and per-delivery limits" among modules requiring
human review as welfare-critical; this obtains the property by construction rather than by
review.

**Nor can it forge a dose on the witness line**, despite driving that line during the
announcement. One hardware gate sources the witness output from the encoder path while
`ARM` is asserted and from the supervisor while it is not:

```
WITNESS = ARM ? encoder_dose_pulse : mcu_config_pulse
```

A dose pulse is by definition HIGH-going from a LOW baseline, and the LOW baseline exists
only in the armed state — where the supervisor's driver is physically disconnected. So the
supervisor can say what the box *is*, and never that it *delivered*. The distinction is
enforced by the multiplexer, not by firmware discipline.

> **Corrected 2026-11-07 (Task 9e item 1). The multiplexer enforces this only while armed,
> and the decoder now carries part of the rest.** While the box is disarmed the multiplexer
> shows `CFG_PULSE`, which the supervisor drives push-pull. The LOW baseline is not the
> armed state's alone: the announcement's own terminator is a LOW the supervisor drives
> (§2.2.1), and nothing stops a wrong supervisor driving more. So a supervisor can put a
> HIGH-from-LOW pulse on the line while disarmed. Until this correction the decoder counted
> any such pulse that completed under `T_fault` (Task 9b review 1, P-2). Of §2.2.1's four
> distinctions only arm state is enforced in hardware, and the decoder cannot see arm
> state.
>
> **The claim now holds at the decoder for every HIGH shorter than `min_dose` (§2.2),
> and for every HIGH before the record's first LOW longer than 35 ms.** No pulse the encoder path certifies is
> shorter than `min_dose`, so the record refuses such a HIGH and keeps it as a `ShortHigh`.
> The premise is the closure in `_place_witness()`, on a line armed from the dose's start
> to its fall, and assuming the down counter and the watchdog see the same commanded
> edges. The line then rises by the dose's 97th commanded step, at v = 96 if the rotor has
> not moved, and falls no earlier than its last. The 192-step crossing floor and K = N
> decide whether a pulse is certified at all, and they can only delay its fall, never
> bring it forward. A HIGH whose rising edge came before the record is a
> `PartialAtRecordStart`, and it never counts, whatever its width (fix round 1, review 1
> I-1, Jake's decision). That closes a phantom dose that needed no supervisor fault:
> review 1 counted 50–200 µL from a correctly formed frame recorded from inside its lead.
> It costs at most one HIGH run per record, the one in flight when recording began,
> which can hold a second dose behind a late fall. More generally, no HIGH that starts before the record's first LOW longer than 35 ms is
> a dose (fix round 3, ruling R-L36). That LOW is the first point at which the armed
> baseline is visible, and a rise seen before it is a `HighBeforeBaseline`. This holds
> whatever the supervisor emits, which is why it is the decoder's rule and not a
> firmware convention. **The record-start class is therefore closed at the decoder**: a
> correct frame recorded from any instant counts nothing, swept at every 0.5 ms offset
> over all 16 configurations. The cost is the same class Jake accepted for the
> record-start rule: at most one HIGH run per record that would otherwise have counted,
> holding a real dose only when recording began within the last 35 ms of the armed-idle
> LOW before it. It can hold a second dose behind a late fall (§2.2).
> And a HIGH run the decoder had to bridge across a short LOW is a `BridgedHigh`, never
> a dose (fix round 2, ruling R-L34). A real dose is one continuous hardware HIGH. The
> real doses this refuses, all in the refuse direction, are listed with `BridgedHigh`'s
> cost in §2.2: one with a recording glitch inside it, one queued behind a gate closure,
> and two bridged into one run under `T_fault`. Every shape Task 9b's reviews found falls
> inside these:
>
> - a config pulse with its polarity inverted, 20 ms;
> - an inverted frame's fields, 60–140 ms. At 1 kHz they now decode to 0 µL at every legal
>   configuration, where before they decoded to 100–450 µL;
> - re-review N-2, whenever the hardware gate opens within `min_dose` of the terminator.
>
> **It does not hold for a supervisor HIGH that is one continuous HIGH, of at least
> `min_dose` and under `T_fault`.** Since fix round 2 a run with short LOWs inside it does
> not count, so two 90 ms HIGHs split by a 20 ms LOW are no longer a dose. A continuous
> HIGH of that length has a dose's shape on the line, and no decoder can tell the two
> apart. For the disarmed state the claim therefore rests on firmware discipline after
> all: the supervisor must never hold the line continuously HIGH from a LOW baseline for
> between `min_dose` and `T_fault`. Task 9b's firmware keeps that for every shape it
> controls, through `config_frame`'s lead of more than the largest `T_fault`, and, since
> plan 2026-11-07 Task 7, **through a tail of the same length: option (A) is adopted.**
> Until then it did so on the premise that each config pulse is recorded at 35 ms or
> less: the frame's own 400 ms tail was such a HIGH, held off only by the pulse before it
> staying under the ceiling, and a last pulse recorded at 35.5 ms made the tail count,
> 100 µL at N = 2 at 1 kHz (§2.2). The tail is now at least the largest `T_fault`, a FAULT
> on its own, and the supervisor times it from the tick that ended the last pulse, so a
> stall cannot shorten it (Task 7 fix round 1, ruling F-R10); since fix round 1b a late
> tick abandons the frame and replays it after a LOW and a fresh lead (ruling F-R11a), or,
> in the tail, only lengthens it (fix round 2, ruling F-R11c). The announcement is never
> misread but in one accepted residual (ruling F-R15a, §2.2): a reset or loss of power that
> leaves gen-field pulses open, followed by a stall that holds the post-reset first preamble
> pulse LOW for more than 35 ms, can announce generation k−1 once. The stall may itself end
> in a second reset. The true announcement follows, the box arms only after it, and the
> attribution rule (ruling F-R16b: the last announcement within 3930 ms before the ARM edge,
> or none) gives the arm the true one. M-5, a gate closure inside one armed stall over 103 ms, forges a
> Dose no supervisor rule can undo; plan Task 13's IWDG rules exclude the stall (ruling
> F-R13b). A frame with any
> out-of-spec pulse or gap is `AnnouncementUnreadable` (§2.2.1), so the premise is gone.
> It cannot keep the discipline for N-2:
>
> - **N-2,** where the HIGH ends when the hardware gate opens, which the supervisor cannot
>   see. N-2's committed case leaves a 200 ms HIGH after a 1-revolution announcement, the
>   shape of a healthy dose at 1 kHz. It is pinned as a strict xfail at the box's own
>   configuration (Task 9e item 2). Closing it needs the hardware to act: a gate-state
>   input to the MCU, a hardware-made terminator, or a limit on the disarmed input.
> - **Closed at plan 2026-11-07 Task 7 fix round 1b (ruling F-R11a):** three late ticks in
>   one frame. A late tick lengthened the segment it ended, so a field gap widened to 103 ms
>   or more between two config pulses widened past 35 ms was such a HIGH, a 50 µL dose under
>   a 1-revolution decoder, with all three within Task 13's 103 ms bound (it predated
>   Task 7). The first late tick now abandons the frame: 2 M such triples, 0 doses.
> - **Closed at fix round 3:** a record that starts inside the frame's last config pulse.
>   There the frame's 400 ms tail is a continuous HIGH with an observed rise, and
>   `config_frame` itself makes it. It counted at N = 2 at 1 kHz and N = 1–2 under a 300 ms
>   snapshot. It comes before the record's first long LOW (the terminator), so it was a
>   `HighBeforeBaseline` from fix round 3, refused whatever the supervisor's frame looks
>   like. Since Task 7 the tail is 1450 ms, so it is a FAULT as well.

---

## 5. Motor drive — linear, not chopped

A MOSFET H-bridge per phase that **changes state only at step boundaries and never PWMs**.
Current magnitude set by a linear regulator in each bridge's low-side return: op-amp +
sense resistor + pass MOSFET. The only switching events in the motor path are 675 Hz
direction transitions, deliberately slew-limited since there is no efficiency penalty.

Rejected alternative: a modern low-noise chopper (TMC2209/TMC5160). €5 and smaller, but it
is a switching regulator bolted to two inductors 1.5 m from a headstage, chopping at
20–50 kHz with harmonics into VHF. Containing that is strictly worse than not creating it.

Linear drive is normally rejected on efficiency. The duty cycle rescues it:

| | |
|---|---|
| Motor | **Boxer 9QX 9802.740's own NEMA 14**, bipolar, rated 1.0 A/phase, **2.7 Ω ±10 %, 4.3 mH ±20 %** (Boxer D9032.003 p.2; §5.1), run at 0.68 A |
| Coil voltage needed | I·R = **1.84 V** (it was 3.75 V) |
| Rail | **Two NP-F L-series 2S Li-ion packs, each fused and ideal-diode ORed, then Q1; VBAT 6.4–8.45 V while armed** (supervisor floor 6.70 V rested at hold since ruling F-R17, less the 135 mV dose increment and the reading's own error, §5.4); no regulator between battery and drive. 8.45 V is an assumption: no NP-F vendor publishes a charge voltage (§14) |
| Pass dissipation, simulated (`hardware/spice/phase_drive.py`) | **1.2 to 2.8 W/phase** during a dose; **at the 50 % hold, 2.5 W/phase at 8.4 V, continuously**; 4.26 W with VREF stuck at full |
| Motor I²R | **2.5 W** during a dose; 0.65 W at hold |
| **Total during a dose** | **8.7–11.4 W** at full current in both phases (`2·V_rail·I`, whatever the coil resistance) |
| Dose energy | **2.6–3.4 J** (296 ms) |

**The coil now drops half the voltage it did, so the pass devices take more heat.** With VREF stuck
at full each dissipates **4.26 W** at 8.4 V (4.38 W with a coil at its low limit), and 2.54 W at hold. So the heatsink
changed (Step 9n): one Boyd **531102B02500G** per device, 38.1 mm high and 10.4 °C/W (Boyd
board-level catalogue p.59), on the same Bergquist Sil-Pad 900S (3.41 °C/W) with an insulating
shoulder washer, since the tab is the drain. Then Tj ≤ 125 °C allows **51 °C** inside the box
(49 °C with the coil at its low limit); the old 25.4 mm 531002B02500G would have allowed 39 °C.

**The interior limit is 50 °C, and it is the motor's (ruling R-L81).** It is the lower of two: what the pass devices
allow (51 °C, and **49 °C with a coil at its low limit**) and the motor's stated ambient range, −20 to +50 °C
(D9032.003 p.2). At the low-coil corner the pass devices' 49 °C is the lower, by 1 °C; that corner is
a coil the box cannot see, so §12's tab-temperature check under VREF stuck at full governs there rather than
the 50 °C figure. The air that counts is the air **at
the motor**, which §12's lid-closed row measures. Until Step 9n the limit was the pass devices'
66 °C. Budgets elsewhere in this document that were worked at 66 °C (the witness line's leakage,
the couplers' ageing) are kept: they are now conservative. The sealed enclosure's interior rise is
not known (§14). With VREF stuck at full the limit is for a fault that the two-hour §12 row provokes on purpose; in use the box sits at hold.

**Two parts of the drive had to change, and one of them was already wrong.** The pass device sits
under a low-side bridge switch whose source rides on the coil's return, and its gate is driven from
+5 V. With the IRF510 (V_GS about 5 V at this current, Vishay 91015 Rev D) and the LM2904 (output
stops about 1.5 V below its supply), the drive simulated **1.57 V short of headroom at 0.68 A**: the
board accepted on 2026-12-08 could not have reached its current with either motor. It was never built. The
logic-level **IRL510PBF** (91297 Rev C) and the rail-to-rail **MCP6002T-I/SN** (DS20001733L) leave
**+2.13 V typical** at 0.68 A and +1.82 V at 1.0 A. Moving Vishay's typical Fig. 3 curve by the distance from its
own fitted threshold to the stated maximum (a threshold-shift estimate, not a stated worst case) leaves +1.79 V and
+1.48 V; moving it by the whole stated range, 1.0–2.0 V, as if Fig. 3's part had sat at the minimum, still leaves
**+0.90 V and +0.59 V** (review minor 2; the sheet gives no typical threshold).

**The whole box contains no switching regulator.** Battery → LDOs → logic; battery → linear
current sources → motor. Since Step 9e there is no charger on board at all: the packs are
charged off the box (§7.3), and the per-pack ideal-diode controllers (LTC4414 since Step 9m,
ruling R-L75; LTC4412HV before) are linear,
with no charge pump and no oscillator. This is `wl-shook`'s all-analog reasoning applied to a
device with far more to gain from it.

### 5.1 Motor selection constraint

> **Corrected 2026-09-12, during Task 1's parts research. The constraint this section
> originally stated was wrong, and it was wrong in a way that rejected the design's own
> example motor.** It read: *"the motor spec therefore includes τ = L/R ≤ ⅓ of the step
> period — a low-inductance winding — or the dose lengthens to ~300 ms."*
>
> `τ = L/R` is the settling constant of a coil driven by a **fixed voltage**, asymptoting to
> `V/R`. This design does not do that: §5 drives each phase from a **linear current source**
> with rail headroom, which slews the coil at very nearly the full rail until the setpoint is
> reached. The governing number is therefore the time to reach `I`, not the time to reach
> `V/R`:
>
> **`t_rise = −(L/R) · ln(1 − I·R / V_rail)`**
>
> The original rule's own worked example gives it away: the motor §5's table is built around
> (2.6 Ω, 1.35 mH) has τ = 1.35 ms and **fails** the stated rule by 4×, yet actually reaches
> 0.67 A in **0.31–0.43 ms** — a third of a 1 ms step. A constraint that rejects the part the
> surrounding arithmetic assumes is a mis-statement, not a finding about the market.

> **Second correction, same day, from Task 1's review.** The first pass replaced the τ rule
> with "`t_rise` ≤ ⅓ of the step period at the low rail" — and then declared the adopted part
> compliant without applying it. **485 µs against a 333 µs threshold is a 46 % miss**, not a
> pass. Stating a criterion and not applying it is worse than the original error, because it
> reads as verified.
>
> The ⅓ figure was itself a proxy. What actually bears on whether the rotor turns is **average
> current over a step**, since torque follows current. So state that instead, and state its
> value.

> **Third correction, Step 9n (2026-12-13): the motor is the pump's own.** The owner chose the Boxer
> 9QX 9802.740, whose NEMA 14 motor and encoder come mounted. The table, the adoption and the
> escape routes below this note's table are the record of the earlier motor.
>
> | Average phase current over one step, 6.4 V, 0.67 A | This section's formula | With the loop's 0.45 Ω |
> |---|---|---|
> | Old motor, 1000 Hz | 79.3 % | 78.7 % |
> | 9QX, nominal coil, 1000 Hz | 75.0 % | 74.5 % |
> | **9QX, nominal coil, 675 Hz** | **83.1 %** | **82.8 %** |
> | 9QX, slowest coil (+10 % R, +20 % L), 1000 Hz | 69.7 % | 69.0 % |
> | **9QX, slowest coil, 675 Hz** | **79.5 %** | **79.1 %** |
>
> The formula starts each step from zero current. Full-step drive **reverses** a phase every second
> step, which takes longer. Simulated over a reversal at 675 Hz (`phase_drive.py`): 81 % at 6.4 V and 90 %
> at 8.4 V with the nominal coil; 75 % and 86 % with the slowest. **The slowest corner's 75 % includes the loop's
> overshoot**: `C_c` winds up during the reversal and the current peaks at 0.99 A against 0.68 A; without it the
> review's hand estimate is about 69 % (review minor 1). It is 75.0 % to the model's resolution (74.98 % with the
> 470 Ω gate resistor, 75.01 % with 100 Ω), and `tests/test_spice_phase_drive.py` holds it at 74.5 %. At 1000 Hz the slowest coil gave 49 %. **So the 300 ms dose is what
> makes this motor meet the 75 % rule, with nothing to spare at the slowest coil and an empty pack.** All of it is calculated.
>
> **These shares leave out the motor's back-EMF.** It needs a torque constant, which Boxer does not give.
> `hardware/spice/motor_start.py` puts it in, with the torque inferred below: about 74 % at 6.4 V with the nominal
> coil. That model also runs the rotor itself, from rest, against a constant load:
>
> | Inertia | Largest load that keeps step, 1000 Hz | 675 Hz |
> |---|---|---|
> | the motor's own, 14 g·cm² | 40–50 mN·m | 60 mN·m |
> | 30 g·cm² (assumed, for the pump head) | 20 mN·m | 40–50 mN·m |
>
> The step rate is worth about a factor of two in load. The absolute figures rest on an inferred motor, a pump load nobody has
> measured, and loads tried in steps of 10 mN·m.
>
> **Torque is not published for the pump's load.** Boxer's STEP file name suggests that the motor is a SOYO
> SY35ST36-1004A (**inferred**, not stated by Boxer); that sheet gives 1.4 kg·cm of holding torque at 1.0 A.
> Boxer states that the motor may start without a ramp below 300 rpm (D9032.003 p.4, p.6). We start at
> 202.5 rpm, at 0.68 A rather than 1.0 A. §12 measures it on the first board: there is no bench test first (owner, 2026-12-13).
>
> **The fallbacks, both solderable on the first board:**
>
> | If the motor loses steps | Change | Gets | Costs in heat |
> |---|---|---|---|
> | More current | `R84`'s 470 Ω becomes **698 Ω** (ERJ-3EKF6980V), in the VREF divider | 0.99 A a dose, 0.41 A at hold; Boxer's own limiter figure | VREF stuck at full: 5.25 W a device, so ≤ 34 °C inside. Hold also rises, by about a fifth |
> | More time | a 10.000 MHz crystal (§4.2) | 327.7 ms a revolution | about 11 % more energy a dose, the same rate; three revolutions at most |

**The constraint: average phase current ≥ 75 % of setpoint over one step, at the low rail**
(6.4 V, battery empty — the case an end-of-charge session actually runs at).

| Candidate | R | L | τ | `t_rise` @6.4 V | avg current @6.4 V | @8.4 V |
|---|---|---|---|---|---|---|
| **NEMA11-13-01D-AMT112S** (adopted, 0.67 A) | 5.6 Ω | 3.08 mH | 0.550 ms | 0.485 ms | **79 %** | 85 % |
| NEMA11-18-02D-AMT112S (1.3 A) | **1.3 Ω** | **0.63 mH** | 0.485 ms | 0.149 ms | 93 % | 95 % |
| the assumed motor this spec was written around | 2.6 Ω | 3.51 mH | 1.350 ms | 0.429 ms | 81 % | 86 % |

*(The 1.3 A row read 2.1 Ω / 1.02 mH until Task 1's review caught it — `L` had been
back-computed from τ against a wrong `R` instead of read from the table. The corrected figures
make that alternative **better** than the error showed, which is the direction that matters:
the mistake flattered the option this spec went on to adopt.)*

**Adopted: NEMA11-13-01D at 0.67 A/phase, nominal 200 ms dose, `T_fault` stays 400 ms.** At
79 % average current the torque derate is ~21 % at worst-case charge.

> **This is a margin call made without a measured load torque, and it is recorded as one.**
> A peristaltic head's load is dominated by tube-occlusion friction, which is roughly constant
> and modest, and steppers are normally specified with far more headroom than 21 %. But nobody
> has measured this pump. Two things make the call defensible rather than optimistic:
> **the failure mode is detected, not silent** — insufficient torque means a stalled or
> step-losing rotor, the encoder never confirms a completed revolution, and the witness line
> decays into FAULT (§2.2); since Step 9p the stall also ends the dose and disarms the box until
> `PRIME` (§4.2), so a weak motor is not driven into the next request — and **two escape routes
> stay open with known costs**:
>
> | If the bench disagrees | Gets | Costs |
> |---|---|---|
> | 300 ms dose, same motor | 86 % avg | `T_fault` 400 → 500 ms, a published constant |
> | NEMA11-18-02D at 1.3 A | 93 % avg | runtime falls about in proportion to the higher hold and dose current (not recomputed since Step 9e); pass dissipation up; sense resistor and `V_ref` change |
>
> **Task 16 must measure this** — no missed steps at 6.4 V with the tube at its tightest
> occlusion — before the margin is treated as closed.

**Adopted: NEMA11-13-01D-AMT112S at 0.67 A/phase** — target current unchanged, so the sense
resistor and `V_ref` are unchanged too. Its 5.6 Ω is higher than the 2.6 Ω this spec assumed,
which **shifts dissipation out of the pass device and into the coil** (§5's table). That is an
improvement: total power is `2·V_rail·I` either way, but the semiconductor runs cooler. *(Superseded
by Step 9n, above: the 9QX's 2.7 Ω moves it back.)*

### 5.2 Dose geometry: one dose = one full revolution

A peristaltic head has flow ripple tied to roller position, so a dose that is an arbitrary
fraction of a revolution leaves the rotor at a different phase each time and dose-to-dose
variability follows the ripple.

One roller pitch was considered and fails on arithmetic: 200 steps ÷ 3 rollers = 66.67, not
an integer. **One dose = one full revolution — 200 steps exactly, rotor geometrically back
where it started, any roller count.**

Head geometry follows: 50 µL per revolution with a ~20 mm rotor (62.8 mm circumference)
requires a tube bore of √(4 × 50 µL / (π × 62.8 mm)) = **1.0 mm ID**. A standard size.

### 5.3 Loop stability — the topology in §5 oscillates as written

> **Re-swept for the Boxer motor, Step 9n (2026-12-13). `C_c` is now 1.5 nF C0G.** The loop was
> simulated with the maker's coil and tolerances, the IRL510 and the MCP6002, with the low-side
> bridge switch in the loop as the source follower it is (`hardware/spice/phase_drive.py`,
> `tests/test_spice_phase_drive.py`):
>
> | | Crossover | Phase margin |
> |---|---|---|
> | 1.5 nF, over the coil's tolerance, 6.4 and 8.4 V | 3.74–4.16 kHz | **66.3 to 81.4°** |
> | 470 pF (the old value) | — | under 60° |
> | no `C_c` | — | **−75.5°, oscillates** |
>
> The rest of this section is the record of how the topology was found, with the earlier motor and
> the earlier bench, whose netlist (`current_source_loop.cir`) `phase_drive.py` replaced: it left out
> the bridge switch and the op-amp's output limit, which is why it did not see the headroom fault in §5.

**Added 2026-09-12 after SPICE simulation on ngspice 47.** The `kicad-happy:spice` skill states
plainly that "regulator control loop stability" is **not** among the things it simulates
(behavioural models cover DC feedback only), and it needs analyzer JSON from a schematic that does
not exist yet — so this testbench was hand-built on its simulator backend. The question was too
important to defer: **an oscillating linear current source is precisely the switching noise source
this entire design exists to avoid**, and worse than a chopper, because it is unintentional,
unplanned-for and unfiltered.

**§5 as written — "op-amp + sense resistor + pass MOSFET" with no compensation — does not work.**

| Op-amp GBW | Crossover | Phase margin | |
|---|---|---|---|
| 10 MHz (an ordinary part) | 209 kHz | **−33°** | **oscillates** |
| 1 MHz | 75 kHz | +7.7° | marginal, rings |
| 100 kHz | 16.6 kHz | +61° | stable, but an odd part to specify |

**Two mechanisms, separated by simulation rather than guessed at.** Removing `C_gd` entirely
recovers ~36° (−32.6° → +3.8° at 10 MHz GBW), so **Miller feedthrough from the swinging drain
dominates** — the coil is ~1 kΩ at these frequencies, so the drain node is anything but stiff, and
`C_gd` carries it straight back to the gate. The residual +3.8° says the loop is simply too fast
as well. Both have to be fixed.

**The obvious compensation does nothing, and the reason is worth recording.** A capacitor from the
op-amp output to its inverting input changed the margin by less than a degree at every value from
100 pF to 10 nF. The inverting input in this topology is tied *directly to the sense node*, which
is a low-impedance node driven hard by the source follower — there is no summing junction to
compensate. Anyone who reaches for Miller compensation here will conclude the simulation is broken.

**The fix, with values and margin:**

```
sense node ──[ R_fb 10 kΩ ]──┬── op-amp inverting input
                             │
op-amp output ──[ C_c 220 pF ]┘

op-amp output ──[ R_gate 100 Ω ]── MOSFET gate      (470 Ω since Step 9n fix round 1, below)
```

`R_fb` makes the inverting input a real summing junction; `C_c` then sets a dominant pole;
`R_gate` isolates the op-amp output from `C_iss`.

> **Re-swept 2026-09-12 against the real motor.** The values below originally read
> 220 pF / 12.4 kHz / 67.9°, derived against the 2.6 Ω / 1 mH winding this spec assumed before
> Task 1 chose a part. Against the adopted **5.6 Ω / 3.08 mH** coil that same 220 pF gives only
> **45.8°** — the larger coil impedance raises the drain swing and so raises the `C_gd`
> feedthrough that §5.3 already identified as the dominant term.

| `C_c` (real coil) | Crossover | Phase margin | Settling ≈ 3/f_c |
|---|---|---|---|
| 220 pF *(old value)* | 9.5 kHz | **45.8°** | 315 µs |
| 330 pF | 7.1 kHz | 54.4° | 422 µs |
| **470 pF** | **5.4 kHz** | **61.8°** | **558 µs** |
| 680 pF | 3.9 kHz | 68.8° | 767 µs |

**470 pF is the recommendation**, still insensitive to battery state (61.8° at 8.4 V, 61.6° at
6.4 V). `R_gate` was swept over 10 Ω–470 Ω and moves the margin by under a degree: the lag is
Miller feedthrough, not the gate-drive network, so 100 Ω stands.

> **Step 9n Part 1 fix round 1 (review minor 3): `R_gate` is 470 Ω** (`R71`, `R82`). The op-amp is now the MCP6002,
> and Microchip asks for an isolating resistor when it drives more than about 100 pF at a noise gain of 1 (DS20001733L
> §4.3, Fig. 4-4), which is what the gate is at the loop's high frequencies, where `C_c` ties the output to the input.
> The gate is about 200 pF there (the IRL510's 245 pF `C_gs`, partly bootstrapped by the source, and 45 pF `C_gd`;
> calculated), where Fig. 4-4 reads about 650–700 Ω. **470 Ω is a compromise, not the figure's value**: in
> `hardware/spice/phase_drive.py` it costs about 2° of the outer loop's margin (64.2° at the worst corner, against 66.3°
> with 100 Ω) and nothing measurable of the reversal share (74.98 % against 75.01 % at the slowest coil and 6.4 V), while
> 680 Ω costs 3.7° and takes that share to 73.8 %, under §5.1's 75 %. The bench's op-amp has one pole and so cannot show
> the op-amp's own output-pole interaction that Fig. 4-4 is about; Microchip's macro model was not run (no copy from
> Microchip was found; third-party copies were not used). **The first board's gate is the check: §12's "Hold transition, measured"
> row, with the gate node probed for ringing on each step edge.**

**One consequence worth stating, because it did not exist at 220 pF.** Loop settling is now
**558 µs against a coil current rise of 325–485 µs** (§5.1) — the loop has become the *slower*
of the two, so current establishment costs ~56 % of a 1 ms step rather than being dominated by
the coil. That is acceptable for a peristaltic head at low back-pressure, but it is thin, and
it makes one part choice load-bearing that would otherwise be routine: **the pass MOSFET must
be selected for low `C_rss`.** `C_gd` is the term eating the margin, so Task 8 Step 2b's
re-sweep is now a selection criterion and not merely a confirmation.

**This requirement and §7.5's are the same requirement.** A **5.4 kHz** loop crossover cannot
produce the ~200 kHz oscillation the uncompensated version would, and it is consistent with the
≥ 1 µs gate slew EMC asks for. Slow is what both want.

**The DC operating point confirms §5's table** rather than merely agreeing with it —
**re-simulated against the adopted motor**, not carried over: 0.670 A through the sense
resistor, **3.751 V across the coil** (I·R = 0.67 × 5.6 = 3.752 V) and **2.97 W in the pass
device** at VBAT = 8.4 V, matching §5's corrected 1.8–3.1 W/phase row.

### 5.4 PDN under a dose — and one constraint it imposes

*(Step 9n: the dose is now 296 ms at the same current, so the droop below is unchanged and only
lasts longer.)* Simulated as a 1.34 A step (both phases) for 200 ms with 1 µs edges, into a ~100 mΩ pack-plus-
wiring resistance.

**Bulk capacitance on `VBAT` does nothing for this load, and specifying more is waste.** Sag is
**134 mV at every value tried from 100 µF to 2200 µF** — a 200 ms flat-top is far longer than any
practical RC, so the sag is purely `I × R_pack`. Bulk capacitance is still needed for the 1 µs
edges and for HF decoupling; it is not a lever on the dose-length droop.

**The real constraint this exposes is the `+5V` LDO's dropout.** At a 6.4 V pack the rail sits at
**6.27 V during a dose**, leaving 1.27 V of headroom. A 7805-class
regulator (≈2 V dropout) **fails here**, quietly, and only while a reward is being delivered.
Specify a low-dropout part and state its dropout against *the supervisor floor minus the dose
increment* (135 mV since Step 9e, below), at the full
`+5V` load including the air sensor's 60 mA.

**Step 9e (R-L55, R-L56): the dose increment is now measured from a hold baseline, through a
longer series path.** Between doses the drive holds 50 % current (HOLD), so the supervisor's
rested reading is taken at 2 × 0.348 A, and a dose adds ΔI = 2 × (0.680 − 0.348) = **0.664 A**.
The supervisor reads VBAT downstream of Q1, so every series element is inside the reading. One
pack supplying is the worst case:

| Element | Resistance | Source |
|---|---|---|
| Pack + plate + wiring | ~100 mΩ | this section's prior assumption; unmeasured for NP-F (§12 row 2 measures it) |
| Fuse, Littelfuse 0297003 (MINI 297, 3 A) | 33.75 mΩ | typical cold resistance, datasheet REV11042021. Littelfuse also publishes 153 mV typ at the 3 A rating (≈ 51 mΩ hot); at ~0.9 A the fuse is ≈ cold (≈ +1 mV) |
| Ideal-diode FET, Vishay SI4435DDY (Step 9e) | ≤ 35 mΩ | at VGS −4.5 V (68841, S09-0863-Rev. C). **Since Step 9g fix round 1 (R-L67) the Vishay SiRA01DP: ≤ 8.2 mΩ** at VGS −4.5 V (75510, S17-1412-Rev. A; round 0's SiR167DP was ≤ 9.3 mΩ) |
| Q1, Vishay SI4435DDY (Step 9e) | ≤ 35 mΩ | same (R-L56 2: it replaces the IRF9540N). **Since Step 9g fix round 1 the SiRA01DP, ≤ 8.2 mΩ** |
| Feedthrough conductor | — | not published; a solid pin, treated as negligible |
| **Total** | **≈ 204 mΩ** (Step 9e); **≈ 150 mΩ** with the SiRA01DP | |

**ΔV_dose ≈ 0.664 A × 0.204 Ω = 135 mV.** **135 mV holds under stated conditions, not as a
bound:** 25 °C, a cold fuse, and an *assumed* 100 mΩ for pack, plate and wiring, which carries
most of the uncertainty. The SI4435DDY's 35 mΩ is its 25 °C maximum; at 40 °C its normalised
RDS(on) adds about 6 %, ~4 mV across the two FETs, and the fuse ~1 mV.

**Step 9g (ruling R-L63): 135 mV is KEPT AS A BOUND.** The SiRA01DP (fix round 1, R-L67)
gives 0.664 A × 0.150 Ω ≈ **100 mV** under the same conditions (the SiR167DP, 101 mV), so every
threshold below, and firmware's budget built on 135 mV, stand unchanged and now carry ~35 mV in
hand. (While the controller regulates its FET's drop to VFR, ~20 mV — 10–32 mV for the LTC4412HV
and for the LTC4414 that replaced it at Step 9m, 4414fc p.2 — below about 2 A, the ideal
diode adds even less than 8.2 mΩ × ΔI.) RDS(on) did not choose the FET: the plate short did
(§7.3). The
firmware model's 35 mΩ per FET (`wl_juicer/supervisor.py`, `tests/supervisor_board.py`) is the
Step 9e part and is now the pessimistic side; it was left for the firmware task to restate.

**`VBAT_OFF_MV = 6700`, `VBAT_ON_MV = 6900` (ruling F-R17, owner, 2026-12-06; no hardware
change).** Until then they were 6550 and 6750 (R-L56 2, R-L57): 6.55 V − 0.135 V = 6.415 V
cleared the 6.4 V torque floor, but it left only 6550 − 135 − 6400 = 15 mV for the
measurement's own error. The VREFINT calibration error alone uses that up: Table 6's VDDA of
3.000 V ± 10 mV is ±0.33 %, **±21.8 mV** at 6.55 V. Firmware plan Task 8 computed the whole
budget from DS12991 Rev 6 (`hardware/part-selection.md` §10.6): **114.8 mV** worst case, linear
(46.7 mV root-sum-square), and **141.3 mV** with the error of ST's own `VREFINT_CAL`
acquisition, which ST does not state and Task 8 inferred. The threshold that needs is
6400 + 135 + 5 + 141.3 ≈ 6690 mV; 6700 is the owner's choice. At 6.70 V the error is 143.9 mV
(the proportional terms grow ~2 %), and 6700 − 135 − 5 − 143.9 = 6416 mV ≥ 6400 mV. **That
holds for the MCU and the VBAT string at an interior temperature of 40 °C or less, and for 1000 h
or less of VREFINT drift** (ruling F-R18). The interior is allowed up to 50 °C (§5; 66 °C until Step 9n, where
E was about 156 mV). §12's thermal row feeds the measured interior back into the budget, and §9's
meter check, at each tube change, measures the drift.
6.70 V − 0.135 V = 6.565 V. The cost is runtime (§7.4), unpriced until §12 row 2 logs Ah to
6.70 V. §12 also measures the increment per pack brand; if it exceeds 135 mV the threshold
moves again. (With the IRF9540N kept, 117 mΩ is specified only at VGS −10 V; the increment
would be ≥ 190 mV and 6.55 V would no longer have cleared 6.4 V.)

The governing inequality for the `+5V` LDO, stated in full rather than as a headroom figure:

**`VBAT_OFF − ΔV_dose ≥ 5.00 V + V_dropout`**: 6.70 − 0.135 = 6.565 V ≥ 5.30 V, a margin of
**+1.265 V** at the 300 mV dropout column (+1.115 V at 6.55 V, before ruling F-R17).

**The supervisor floor (6.70 V off / 6.90 V on, rested, at VBAT; ruling F-R17) and the per-pack fuse are the
documented protection.** NP-F pack protection is vendor-claimed only: no vendor publishes its
thresholds (battery pass 4). The 2S2P pack and its required ≥ 3.00 V/cell BMS cut-off, which
this section specified until Step 9e, are gone with the pack. A flat pack makes the box refuse to
arm — witness line to FAULT (§2.2) — rather than brown out mid-dose.

Datasheets read for the Step 9g figures: Vishay SiRA01DP, document 75510, S17-1412-Rev. A
(11-Sep-17), and its PSpice model's ECN S17-1635 Rev. A (fix round 1); Vishay SiR167DP, document
76017, S18-0209-Rev. A (19-Feb-18), and its PSpice model's ECN S18-1217 Rev. A (round 0). Datasheets read for this section's
figures (Step 9e): Vishay SI4435DDY, document 68841,
S09-0863-Rev. C; Littelfuse MINI 297 (0297 series), REV11042021; ADI LTC4412HV,
`4412hvfs.pdf` (https://www.analog.com/media/en/technical-documentation/data-sheets/4412hvfs.pdf,
downloaded 2026-12-06, 181,317 bytes, SHA-256
`369c086c5cd0d751814c68747f4bea5f6d1e9b64840aac6d5ecf9d91ae23ff7c`; no revision letter printed). The
dropout column and the ADC terms rest on documents read before Step 9e (TI SLVS720F, ST
DS12991 Rev 6).

**`V_ref` for the current sources comes from the regulated `+5V` rail, never from `VBAT`.**
Note what this does and does not protect: dose *volume* is geometric — it is set by encoder-
confirmed revolutions, not by current — so a current droop cannot change the delivered volume.
What it would change is **torque margin**, and a stall is caught by the encoder as a missing
witness pulse. Referencing `V_ref` to the regulated rail keeps phase current constant across the
pack's whole discharge, so torque margin does not quietly erode across a session.

---

## 6. Delivery proof

There is **no lick detector and none planned**, so the witness line is the only evidence a
reward occurred. It has to detect failure, not merely report success.

### 6.1 Rotor encoder — how the witness pulse is actually made

A rotor-shaft encoder, read independently of the drive. **Step counting is not a
witness** — a stalled motor counts steps happily.

> **Rewritten 2026-09-13, at Task 9c.** This section used to be three sentences that
> asserted "the witness pulse is emitted on encoder-confirmed completion of a revolution"
> without defining what that meant, and as built through Task 9 it was not even true:
> `DOSE_PULSE` originated at supervisor pin `PB10` and reached the witness multiplexer
> through two `74HCT04` stages, so a supervisor that lowered `PB10` on schedule forged a
> complete, well-formed dose pulse with the rotor stationary. §4.3 is unchanged and was
> never wrong; this section is what makes it true. The mechanism below is the one built,
> on `sequencer.kicad_sch`, and it is stated in enough detail that a builder can check the
> board against it.
>
> **Amended 2026-09-13, at Task 9c fix round 1.** The rewrite above was right about the
> architecture and wrong about two things in the half of it that decides whether a dose is
> *certified*, and the paragraphs below are the corrected ones. The stall detector's reset
> depended on the index's **level**, which the commissioning instruction in this very
> section switches on — so on a correctly commissioned board the detector could never
> latch. And the fall required **one** index crossing, so a 4-revolution dose was certified
> complete after one revolution: up to 75% under-delivery reported as success, at a preset
> §4.2 makes legal with a screwdriver. Both are closed below, by one per-revolution
> watchdog rather than by softening the instruction. The bound this section used to record
> as "not built" is now built, and the under-delivery figure is 0% across §4.2's whole
> range.
>
> **Amended again 2026-09-13, at Task 9c fix round 2, and one instruction is RETRACTED.**
> Round 1's closure held only for a rotor whose rest phase was ~0, and it recorded that as
> a commissioning band (`p < 0.48`) it called self-verifying. It is not. **Outside** the
> band a unit faults visibly; **inside** it, a rotor that stalls two commanded steps after
> its single index crossing gets a full-length, entirely normal-looking pulse — 46.5%
> under-delivery at `N` = 1, 11.6% at `N` = 4, certified. The round-1 sweep could not see
> it because both of its index alignments were `p` ≈ 0, one quadrature count apart: the
> interior of the band it was documenting had no axis running through it. Counting index
> crossings and requiring `K = N` does not fix it either — from an unknown start phase, `K`
> crossings prove only that the rotor turned more than `K − 1` revolutions, which at `N` =
> 1 proves nothing at all. What fixes it is making the **start** position observable:
> `PRIME`/`PURGE` now end with an **index park**, and the completion test now requires the
> dose to have begun at the index. **Commissioning requirement 2 — set the encoder's zero
> to the rotor's rest angle — is retired, not widened**, and the paragraphs below are the
> corrected ones.
>
> **Amended again 2026-09-13, at Task 9c fix round 3, and this time the reason it was
> wrong matters more than the fix.** Round 2 bounded the gap between index crossings from
> *above* (223 commanded steps, the stall trip) and never from below. A stepper that loses
> sync does not stop; it rings against the stator field — and because round 2's own index
> park starts every dose with the rotor sitting *in* the index window, a head that jams as
> a dose begins rings **across** it. Every swing produced a `Z` rising edge, every edge
> reloaded the watchdog, `HOMED` was true because the park really had put the rotor there,
> and all four terms of the completion gate were satisfied at the last commanded step:
> **100% under-delivery, certified, at every dose size, from an oscillation of ±0.135° —
> one thirteenth of one full motor step.** The closure's error is one step wide: "the rotor
> cannot outrun the step train" bounds net *rotation*, and it was used to bound the number
> of *crossings*, which are not monotone in rotation.
>
> No test caught it because the simulation's rotor model advanced the shaft by a
> non-negative amount once per sub-tick — enforcing monotone forward motion, which is
> *stronger* than the premise the closure stated, and which therefore deleted the
> counterexample. That is the fifth time in this task a defect survived because a check
> encoded the same mental model as the claim it was checking. **The rotor model is part of
> the proof.** Every premise the closure rests on is now named in
> `_place_witness()`'s own argument, and every one has a test that violates it.
>
> Three things change below: a **floor** of 192 commanded steps under what counts as a
> revolution mark; a crossing arriving in the band below it during a dose **latches the
> stall** rather than being quietly ignored (ignoring is not enough — a ring simply waits
> for the floor); and the completion test gains a **deadline**, because round 2 froze the
> watchdog at the last commanded step and then waited for its final crossing for ever. What
> is left is stated rather than claimed closed: a ring whose half-period lands where an
> honest revolution's crossing-to-crossing gap lands is still certified, and no choice of
> thresholds can separate the two.

> **Fix round 4, 2026-09-13 — the residual above is closed, and the reason it took four
> rounds is that all three earlier rounds answered the same question.**
>
> Rounds 1–3 each asked *when* the rotor reached the index: a level became an edge, then a
> start position, then a floor and a deadline. **A crossing has no sign.** One index pulse
> per revolution yields crossings, and crossings do not determine rotation without a
> direction — which is why every round's residual had the same shape ("some ring rate
> defeats it") and why round 3 could prove, correctly, that no threshold removes it. The
> sign was on the board the whole time: `A` and `B` are landed and were decoded for their
> *transitions* and never for their *direction*.
>
> **Four `74HC74` units now sample each encoder channel on the other channel's edges** —
> quadrature's one guarantee is that A and B never change together, so this is race-free
> with no comparator and no fast clock — covering all four quadrature boundaries. A
> **backward** transition, while a dose is running or the witness line is HIGH and no index
> park is running, latches the stall. *(The "dose is running" half is Task 9d Step 8f's. Until
> then the samplers armed on the line alone, and the line rises **on** the dose's first
> transition, so that one transition was never sampled: a first count backwards out of the
> window, re-entered late, was certified as a revolution having turned nothing. The samplers
> now arm from `DOSE_ACTIVE` as well, through the witness stage's last spare 74HC32 unit:
> `REV_ARM = AND(OR(DOSE_PULSE, DOSE_ACTIVE), PARK_N)`. Until Task 9d Step 8g they saw nothing
> before the dose started; since then they also arm between doses from the moment the rotor is
> in the index window until channel `B` has moved forward with `Z` LOW: see the closure below.)* The index window is one quadrature count wide, so **both of its edges
> are count boundaries**: a ring that never crosses a count boundary produces no index edge
> and can certify nothing, and one that does crosses a boundary backwards once per cycle.
> There is no rate, amplitude or threshold in that argument, and none in the measurement:
> **1152 ring configurations — PRIME and PURGE × 8 rest offsets × amplitudes from 0.2 to 64
> quadrature counts × half-periods from 96 to 240 commanded steps — none certified.**
>
> **All four samplers are needed, and that is two of the three packages.** Which quadrature
> boundary the index sits on is `idx_start mod 4`, set by the encoder's programmed zero at
> commissioning — a bench operation this board cannot read. Measured by disabling samplers
> in the placed netlist: the one- and two-flip-flop versions certify rings at some zero
> settings and not others. Fewer than four re-creates a commissioning dependence, which is
> exactly what round 2 spent a round retiring for the rest phase.
>
> **Round 3's own statement of the residual was wrong in two places, and both are corrected
> rather than quietly dropped.** "Ten of 2280 configurations" was meaningless: whether a
> ring is blind turns on the rotor's sub-count rest offset and *no axis in that sweep varied
> it* — it moved only because doses ran in sequence. Swept properly the round-3 circuit is
> blind in **38 of 200**, and the blind band does not vanish at other offsets, it *moves*.
> And the "2.2–2.6 Hz" bench figure was the frequency-band claim the same section forbids,
> restated as a bench instruction; it is deleted.
>
> **The price, stated rather than absorbed.** The samplers fire on **one quadrature count**
> of backward shaft motion — **0.45° at the Boxer's 200 PPR** (0.225° at the AMT112S's 400) — so a dose that *did* deliver is refused if the shaft gives a full count back while
> the samplers are armed, and since Task 9d Step 8f that includes the dose's **first**
> transition. A rotor in sync does not: its instantaneous velocity goes negative only
> when its oscillation's peak speed exceeds the commanded speed, measured at **1.07 full
> motor steps of amplitude at 100 Hz** and 2.1 at 50 Hz, against a 1.8° hybrid's two-step
> pull-out angle. *(Those were 1.59 and 3.2 at 1000 steps/s. The threshold is the step rate over 2π times
> the rotor's frequency, so the slower clock of Step 9n brought it down.)* That margin is not comfortable and §12 carries it. **The PPR setting had
> two consequences** — coarser is more forgiving of a twitch and blinder
> to a sub-count ring, finer is the reverse. *(Step 9n: the Boxer's 200 PPR is fixed. There is no setting.)*
>
> ~~**The one genuine residual is a race, not a band.** ... The model resolves it in favour
> of the trip; §12 asks for a scope.~~ **Wrong, and corrected by fix round 5 below: the
> reset wins that race, and the model that "resolved" it could not see a race at all.**
>
> **Cost: three packages, 41 → 44 project-wide** (two `74HC74`, one `74HC00`), plus three
> units that were tied off doing real work. No new part types. §13's cost table is stale by
> more than this round; Task 11 owes it a reconciliation.

> **Fix round 5, 2026-09-13 — the race round 4 flagged resolves *against* the witness, and
> the model that said otherwise had abolished the race rather than resolved it.**
>
> A backward entry into the index window produces the `Z` edge and the `A`/`B` edge that
> reveals it at the same instant. Round 4 called the two paths "five stages each" and said
> the trip was shorter "by roughly one counter-load time". **It is three devices against
> six, and the counter load is on the *reset* side:** `Z` → index latch → `74HC193`
> parallel load → the inverter that makes `IDX_FRESH` is 17 + 25 + 14 = **56 ns**, while
> `A` → channel inverter → sampler → collapse `NAND` → two `OR`s → the inverting `NAND` →
> the stall latch's `~SD` is **82 ns**. The completion gate emits a **26 ns LOW glitch**
> onto the witness latch's `~RD`, whose guaranteed minimum pulse width is 20 ns. The latch
> clears and **the dose is certified having turned 0.0001–0.0006 revolutions**, with the
> fall landing inside `T_fault` so §2.2 scores it as delivered — and the board then reads
> `STALL` latched *and* the line LOW: it counts the phantom dose and faults on the next one.
> At the −40…+85 °C maxima the gap is 84 ns, so the defect is **worse** at temperature.
>
> **Why no test caught it, which is the half worth keeping.** The behavioural model settles
> every gate to a fixed point before any latch reads an asynchronous input. That is a
> correctness fix for what it was written against, and for this it is the wrong tool — not
> because it resolves the race the wrong way but because **it abolishes the race**, so no
> check written against it can see one, whichever way the silicon would go. The check and
> the claim shared the assumption that gate delays do not matter, and they failed together.
> **A delay-annotated event simulator over the same placed netlist is now part of the
> repository** (`tests/timedsim.py`, `tests/test_timed_model.py`) with per-device delays
> cited to the manufacturers' own datasheets, an asserted equivalence against the zero-delay
> model everywhere the two must agree, and the race-ring claim run against **six** delay
> sets: datasheet typ, datasheet max, and a uniform 12 ns, each with and without the
> `74HC74`'s guaranteed 20 ns minimum asynchronous pulse width. *(Since Task 9d Step 8g's fix,
> ruling R-L40: "max" is the per-arc envelope of both vendors' `74HC74` figures, since no MPN
> is fixed — TI's 58 ns asynchronous arc, which moves no result — while the floor stays
> Nexperia's 20 ns. TI's 25 ns floor was run too: every timed test passes, and Step 8e's
> max+tw threshold becomes 28 ns. Until ruling R-L47 the conservative 23 ns was the quoted
> figure. **Ruling R-L47 fixes the part as TI's `SN74HC74` (SOIC: `SN74HC74DR`) at every
> `74HC74` position, U49 included — confirmed by the owner (ruling R-L50; §13)**, so TI's 25 ns
> floor is the fitted part's own, and **Step 8e's max+tw cry-wolf threshold lies between 3 and 28 ns** (re-run at R-L47
> on the committed board: first refusal at 28.0 ns on `Q3` and `Q2` with the 25 ns floor,
> 23.0 ns with 20 ns). Which way the floor runs for that figure (ruling R-L50; the R-L47
> review, M8): Step 8e's threshold is a *cry-wolf* threshold — the `Q3`/`Q2` lateness at which
> a **healthy** N = 1 dose is first refused, through an `EARLY_N` LOW that sets `STALL` — so a
> wider floor, which ignores more of that LOW, raises it. 28 ns is the figure for a part that
> ignores every pulse narrower than TI's guaranteed 25 ns; the model's max+tw keeps Nexperia's
> 20 ns floor, which gives the more pessimistic 23 ns for this figure; and since TI guarantees
> nothing about narrower pulses, a fitted part may answer them and refuse sooner, as far down
> as the transport model's 3 ns.)* The other timed `P-RING`
> checks run at datasheet typ, and the skew guard below at typ, max, and max and uniform
> 12 ns with the filter. Two qualifications, both found in Task 9d: until then the
> pulse-width filter did nothing, so the three filtered sets re-ran the other three; and
> under the uniform 12 ns set without the filter the placed board refuses a *healthy* dose
> as well, so its refusal of the race there is not evidence. Bracketing a part between
> "answers every pulse" and "ignores every pulse under 20 ns" also does not cover the
> parts in between: one that answers some narrow pulses and not others can differ from
> both.
>
> **Shortening the trip path is not the fix.** Moving the reverse term out of the stall
> latch and into the completion gate as a level — the repair this section previously
> pointed at — leaves five devices against three: it wins by 2 ns at datasheet typicals and
> loses by 24 ns under a uniform 12 ns. A race between two combinational paths out of one
> event cannot be closed by counting gates.
>
> **What closes it: the reset leaves the encoder's edge domain.** The completion gate's
> freshness term is now `IDX_FRESH_SYNC`, two `74HC74` stages clocked by `WD_CLK`, so it
> cannot rise until the **second** step-clock edge after the crossing — a millisecond after
> the stall latch has settled in 82 ns. The gate emits no glitch at all rather than a narrow
> one, and the ordering is structural: it holds for every per-device delay whatever.
>
> **Why two stages and not one.** One stage holds the reset until the first `WD_CLK` edge
> after `IDX_FRESH` has risen, plus one clock-to-Q: anywhere from one tCP to a full
> step-clock period, depending on where that edge lands relative to the encoder edge — a
> phase nothing on the board sets, because the encoder knows nothing of the step clock. At
> every phase but one narrow band the held reset reaches the completion gate after the stall
> latch has settled. The phase with the two edges simultaneous is one of these — the edge
> reaches the first stage before the reset path has moved `IDX_FRESH`, so the first edge
> after it is a full period later — and a one-stage board there certifies **0 of the 36**
> race-ring configurations, at datasheet typicals and at maxima. That was the only phase the
> timed model could produce (it applied every input of a sub-tick at one instant), so **the
> suite could not tell one stage from two.** At the worst phase the edge reaches the first
> stage just as `IDX_FRESH` rises and the reset is held for one tCP alone: one stage subtracts
> exactly one `74HC74` clock-to-Q from round 4's head start, 26 − 17 = **9 ns** at typicals
> and 84 − 44 = **40 ns** at maxima. (Until Task 9d this paragraph gave that
> worst-phase figure as though it held at every phase; without a skew axis no test could
> check it either way.) The band of phases that leave any glitch is as wide as that
> residual — the encoder edge leading the clock edge by 38–46 ns at typicals and 83–122 ns at
> maxima — and inside it, at 42 ns and 103 ns, the one-stage board certifies **15 of the
> 36**, the same 15, falling at the same commanded step, that the board with no synchroniser
> certifies. One stage is not enough because that phase exists and its residual still
> clears the latch: 40 ns is twice the 20 ns `~RD` pulse the latch is guaranteed to respond
> to. The second stage takes the first stage's output as it stood *before* each edge, so
> `IDX_FRESH_SYNC` cannot rise at the edge where the first stage first saw `IDX_FRESH` HIGH,
> wherever in the period that edge landed. The placed board refuses all 36 at every skew from
> −60 to +200 ns in 10 ns steps, at typicals and at maxima, and certifies a healthy dose
> unchanged at each; `tests/test_timed_model.py` section 6 is the regression guard. The same
> one-period wait is the standard cure for the metastability the first stage can suffer when
> `IDX_FRESH` moves inside its setup window, which the timed model does not simulate.
>
> **Step 9n: the index gate is on the reset path** and adds its own delay to it, 10 ns typical and
> 25 ns maximum (TI SCLS084E §6.6). The reset's head start falls to 16 ns at typicals, which is less than one
> clock-to-Q, so there a one-stage board no longer certifies a race ring at any skew from 0 to 200 ns. At maxima it
> still does, with the encoder edge 108–130 ns ahead (measured in 1 ns steps). The second stage stays. The nanosecond figures above are
> the board's before the gate.
>
> **Step 9n fix round 1: the encoder's input filter is on both paths** (review I-2, ruling R-L85; §6.1's encoder
> paragraph above). Each channel now passes 1 kΩ, 27 pF and two Schmitt inverters, which delay an edge 9–112 ns plus
> two gates of 11 ns typical and 34 ns at most, and the filter is slower falling than rising. The race's `Z` edge
> rises and its `A`/`B` edge falls, so the filter alone moves the reset ahead: **the head start**, measured as the LOW
> glitch on `DOSE_PULSE_RESET_N` on the board with no synchroniser, **is 31 ns at typicals, 111 ns at maxima and 44 ns
> under a uniform 12 ns** (it was 16 ns typical since the gate). With `Z`'s filter at its fastest and `A`/`B`'s at their
> slowest, the worst spread, it is 119, 170 and 147 ns; the other way round there is none at typicals, and 18 ns at
> maxima, under the 74HC74's 20 ns floor. A one-stage board certifies the race again at typicals, in a window of
> 94–107 ns of skew, and at maxima in 244–310 ns (244–291 with the floor; 61–72 ns under uniform 12 ns with it), the
> windows sitting later by the filter's delay; at the worst spread they widen to 79–180, 185–310, 185–291 and 58–172 ns.
> **The placed two-stage board refuses all 36 race rings at every skew from −60 to +400 ns, with the three filters
> alike and at both ends of the spread, under every model, and certifies a healthy dose unchanged at each**: its margin
> is still one step-clock period, 1.48 ms, against at most 170 ns. `tests/test_timed_model.py` section 6.
>
> **The price.** One package, **44 → 45 project-wide**; the witness stage 17 → 18. **The
> fall is up to two commanded steps late** — 2 ms on a 200 ms pulse then, 3.0 ms on 296 ms since Step 9n, measured at exactly one
> step on every healthy dose — against a `T_fault` budget of 200 ms that round 3's own
> completion deadline already spends 223 ms of in the late-crossing case. **The rise is
> untouched**, so §2.2's ±1 ms rising-edge guarantee stands unchanged. The effective
> freshness threshold becomes 96–98 commanded steps; the closure needs ≤ 131 at N = 4. The
> one number outside this section that moves is the **observed inter-dose LOW at the
> sustained maximum, ~50 ms → ~48 ms**, against the 35 ms config-pulse ceiling of §2.2.1 —
> margin 15 ms → 13 ms, recorded because it moved rather than because it is close.
>
> **And one harness fault that had to be fixed before any of that could be trusted.** The
> behavioural harness drove `DOSE_ACTIVE` for exactly `200N` **wall-clock** commanded steps.
> The board counts `GATED_STEP = STEP_CLK AND ARM AND DOSE_ACTIVE`, so a button press
> **freezes the dose counter** and `DOSE_ACTIVE` stays HIGH (until Step 9p fix round 1; since
> ruling R-L103 the press ends the dose, §6.1) — every mid-dose button case in
> the suite ran on a timeline the board cannot produce. Re-measured on a correct window,
> `REV_ARM`'s `PARK_N` term **survives**: 0 of 8 purge points separate the placed board from
> the board without it on "stall latched / dose certified" (both latch one, and on the
> placed board it is the early-crossing trip doing it, correctly), but 10 of 10 separate
> them on **the park** — with `PARK_N` the purge's index park runs 49–199 steps and ends on
> the index; without it the samplers fire on the purge's own reverse, `STALL` clears `PARK`,
> and the park is aborted 80–720 quadrature counts off the index.

> **Task 9d Step 8g, 2026-11-07 — a rotor could start a dose behind the index with `HOMED`
> true, and now it cannot get there unseen.** "The rotor cannot lead the commanded phase"
> bounds its start phase from above only, and nothing on the board bounded it from below. A
> rotor that settled a few counts back between doses, or that a `PURGE`'s last step left
> behind the window (the step translator samples `DIR` at the step edge, so it finishes that
> step in reverse), and then crept those counts in late, had its first arrival honoured as a
> revolution: certified one revolution short, under every delay model. **Jake's decision
> (2026-11-07): place W′** — two `74HC74` stages, set while `Z` is HIGH and cleared at the
> second rising step-clock edge after `Z` falls, so the samplers stayed armed for one to two
> step-clock periods after the rotor left the window. Its review found two faults: a rotor that
> rested in the gap between `Z`'s lower edge and the `A`/`B` boundary for longer than the hold
> crossed that boundary unarmed and was certified (an arm held by *time*), and a fast stop ring
> at the end of a `PRIME` park lost the next dose at nearly every rest, and a second `PRIME`
> rang the same way. **Ruling R-L43 (Jake had the controller decide after an independent
> review): place NB on the same parts.** NB is the *NEAR latch*: the same `74HC74`'s two stages,
> both set while `Z` is HIGH, each clocked by one edge of channel `B` with `D` chosen so a
> **forward** `B` edge loads 0 and a backward one loads 1, each stage's reset held by the
> other's `Q` — so NEAR is cleared only by the first forward `B` edge taken with `Z` LOW, and
> then locked clear until `Z` is HIGH again. Backward motion and time never clear it
> (`REV_ARM = AND(OR(DOSE_PULSE, DOSE_ACTIVE OR NEAR), PARK_N)`). A rotor resting in the window
> can get behind it only across the window's lower `A`/`B` boundary, backwards, and that
> crossing is sampled however long the rotor dwelt first. Its inverter is a spare unit of the
> interface sheet's input Schmitt package, and its OR a tied-off `74HC00` unit, so the cost is
> **one package, 45 → 46 project-wide**, and its decoupling capacitor — W′'s package, rewired.
> **Its price** (§12 and the price pins in `tests/test_timed_model.py` section 10): nothing beyond
> the board Step 8g started from at an index whose `A`/`B` state has `A = B` (what the AMT11's
> Figure 1 draws); at an `A ≠ B` index, a narrow band of rests — **1.6–2.4 counts past the
> window's start for rings under a count, 2.1–2.9 for slow settles of 0.5–1.5 counts**, at the
> dose's, the `PRIME` park's and a `PURGE`'s-then-`PRIME`'s stops alike; a `PURGE` whose hold passes the
> index usually ends **without its park** (the `PURGE` row below); and with `NEAR` set at
> power-up the stall latches at power-on, which the session's first `PRIME` clears (since Step 9p
> the box is disarmed until then: the stall hold, §4.2). NEAR
> reads `Z` as a level, so it needed **an amendment to the rule below, which Jake made for
> W′**, and which NB passes unchanged. **What NB does not close** is the sub-count residual
> at either index edge, reached by a settle, **by a park alone**, or **by an approach from
> above with NEAR clear** (the closure below; ruling R-L47). **G** would close the three routes
> through `Z` only. **GL closes all four, and is placed** (Step 9n Part 1b, the owner's ruling
> of 2026-12-13, "fix it now"; below): one package more, 47 project-wide.
**Part (Step 9n).** The encoder on the Boxer 9QX's own motor (Boxer D9032.003 p.7). It gives `A`
and `B` at 200 pulses a revolution and `Z` once a revolution, from 3.0–5.5 V at 14 mA at most. High is
at least the supply less 0.5 V and low at most 0.5 V. It is fed from +5 V through the 5-way header `J6`.
**Each channel reaches the logic through a clamp, a filter and two Schmitt inverters** (Step 9n fix round 1,
review I-2, ruling R-L85): at `J6` a TI TPD2E1B06DRLR (0.85 pF a line; `D201` for `A` and `B`, `D202` for `Z`), within
10 mm and before anything else (ES-001), with the 100 kΩ pull-down; then 1 kΩ in series, 27 pF C0G to ground, and two
gates of one TI CD74HC14M96 (`U202`), so every net the witness stage reads keeps its sense. Boxer's levels clear the
CD74HC14's thresholds (SCHS129G §6.5 p.5, at 4.5 V: VT+ 1.7–3.15 V, VT− 0.9–2.2 V): 4.5 V against 3.15 V
(about 3.5 V at 5 V, interpolated), 0.5 V against 0.9 V. HCT would not do: its VT− is 0.5 V at its minimum (TI SCLS225G §6.5 p.5). The
30 cm leads run beside the motor's inside the box, so until now a glitch on `A` or `B` could clock the direction
samplers; the clamp is the one every other off-board signal has. **The values** come from the edge rate and the drive:
at the fastest step rate the counts are 370 µs apart, and τ = 26–49 ns (1 kΩ ± 1 %, 27 pF ± 5 %, the Schmitt's
10 pF and the board's; Boxer's output resistance is not stated and is taken as 0–200 Ω) is a small fraction of that
while it outlasts a few-ns spike by enough for the hysteresis. Boxer states no drive current; 1 kΩ asks at most 4 mA
for the tens of ns the capacitor charges. **What it costs in time:** an encoder edge reaches its Schmitt 9–68 ns
(rising) or 19–112 ns (falling) later, calculated from those thresholds, then two gates, 11 ns typical and 34 ns at
most each (SCHS129G §6.6 p.6), and two channels can differ by up to 103 ns. `tests/timedsim.py` carries both, and §6.1
gives the race margins they move. Seen from
the shaft turning anticlockwise, `A` leads `B`. Until Step 9n the part was the Same Sky AMT112S at
400 PPR (datasheet rev 1.03, p.2), whose index was stated to be one quadrature count wide.

**Boxer does not state how wide `Z` is, or where its edges sit against `A` and `B`.** The logic was
derived for one count, so the width was worked out and then swept (`tests/test_index_width.py`).
One count is now a quarter of a motor step, 0.45°.

| `Z` width | Can a dose that did not happen be reported? | Does a healthy box lose doses? |
|---|---|---|
| 1 count | no | no more than before |
| 2 counts | no | slightly more after a stop ring |
| 3 counts or more, ungated | **no** | **yes: nearly every dose that follows a ring of the rotor** |
| 2, 3 or 4 counts, gated to one | no | as at 1 count |
| over 4 counts, gated | **yes — do not gate** | — |

- **Certifying is safe at any width.** 316,800 runs at each of 0.5, 1, 2, 4, 8, 16, 32, 64 and 400 counts certified
  nothing that had not turned, in both directions and with the rotor parked on `Z`. The reason is in
  the closure below: NEAR is set by `Z`'s level and cleared by position, so a wider `Z` only arms the
  samplers for longer. Without NEAR the same runs do certify.
- **Refusing is what suffers.** A wide window makes an ordinary stop ring cross `Z`'s edge and come back, which is refused.
- **The index gate.** One 74HC11 (`U201`) passes `Z` only while `A` and `B` hold one chosen state, which cuts any
  `Z` of up to four counts to a single count whose edges are `A`/`B` edges. Two 1×3 headers, `J201` and `J202`, choose
  the state, one shunt each: pin 1 is the channel, pin 2 the select, pin 3 the channel's inverse, so a shunt on 1–2
  selects the channel HIGH and on 2–3 LOW, and one shunt cannot make two connections or join a channel to its inverse
  (Step 9n fix round 1, review I-1; until then it was six 0 Ω lands, and a second link fitted beside the first shorted
  an encoder output to +5 V). **It is fitted as a bypass**: each shunt parked on pin 1 alone, so each select is held
  HIGH by its 100 kΩ pull-up and `Z` passes whole; a shunt that is lost leaves the same bypass. What matters is that
  the chosen state occurs **once** in the window: five counts wide, the first count's state recurs at the fifth and
  the sweep, gated on it, certifies 1,568 of 36,864 false doses, while gated on the second count it certifies none
  (`tests/test_index_width.py`); at six and seven counts, likewise, exactly the positions whose state recurs four
  counts later certify. At four counts or fewer every state occurs at most once, so **the shunts move only
  after the width is measured and is four counts or fewer** (§12): that is the rule made simple enough to commission,
  not the limit of what is safe. Before power after any move, an ohmmeter check (§12).
- **Edges off the `A`/`B` edges** leave the rotor able to rest beside a `Z` edge with no boundary
  between (the sub-count residual of P-INDEX, below), which GL refuses; gating removes the condition
  itself, because the gate's edges are `A`/`B` edges. One gate delay remains, 10 ns typical and 25 ns at most.
- **An inference, not a fact to design on:** the encoder IC looks like a MagnTek MT6701, whose index width is
  programmable: 1, 2, 4, 8, 12 or 16 of its counts, or half a turn. If it is wider than four
  counts, the box is safe but hardly usable, and the fix would be a new design or a programmed encoder from Boxer.

**What the index guarantees that a count cannot.** Any scheme that counts `A`/`B` edges rests on
an assumed resolution, and on no edge ever being lost. The index
does not: one pulse per revolution, *whatever* the resolution. That is why completion is
keyed to the index and not to a count.

**The one quantity the circuit measures.** Two cascaded `74HC193` hold `v`, the number of
commanded step pulses since the rotor last crossed the index. They count `STEP` up and are
reloaded to zero by the index's **rising edge** — shaped into a pulse at most one step wide
by a flip-flop, so that the counters' level-sensitive `~LOAD` is never driven by `Z`
itself. Everything else is two thresholds on `v`, read straight off the high counter:

| Threshold | Signal | What it means |
|---|---|---|
| `v ≥ 96` steps | high counter's own `Q3` | **not fresh.** Blocks the fall, and forces the line HIGH if nothing else has. |
| `v ≥ 32` steps | `Q2 OR Q3` | **far enough from the window the park left the rotor in.** Added at fix round 3; it arms the check below. |
| `v ≥ 192` steps | high counter's `Q3·Q2·Q1` | **far enough to be a revolution.** Added at fix round 3. Below it a crossing is not honoured as a revolution mark at all — and a crossing arriving with `32 ≤ v < 192` *during a dose* latches the stall, because merely ignoring it lets a ringing rotor wait for the floor. The arming threshold is 32 and not the 96 the counter's `Q3` gives free, because an oscillation emits **two** rising edges per cycle and at 96 they can *straddle* the band: measured, a 5 Hz ring of ±0.45° puts them at `v` = 83 and `v` = 200 and certifies a dose that turned nothing. |
| `v = 223` steps | high counter's `TCU` | **stalled.** Latches a fault that blocks the fall across the counter's own wrap. |

`v` counts **step-clock periods**, not commanded steps, and the distinction is fix round 3's
third change. The counter is clocked by `STEP OR (STEP_CLK AND DOSE_PULSE)` — during a dose
those are the same signal, and after it the second term keeps the counter running for as
long as the witness line is still HIGH. Round 2 clocked it from `STEP` alone, so `v` froze
at the last commanded step and the completion test then waited for its final index crossing
**for ever**: a rotor that merely wandered into the window at some later time reloaded the
counter and completed the dose. "Late, not absent" is now bounded at 223 steps, 330 ms. An idle box
does not count itself into a stall — with the line LOW and no step train, the clock is
LOW.

…and one question asked once per dose: **was `v` zero when the dose started?** That is the
term round 1 did not have, and without it the two thresholds above describe where the rotor
*stopped* relative to the index, which bounds how far it *turned* only if it also started
there. It costs no arithmetic: the flip-flop that shapes the index edge is set by a crossing
and cleared by the next commanded step, and the step train stops between doses — so that
flip-flop standing HIGH at a dose start *is* `v_start = 0`. It is sampled into `HOMED` on
`DOSE_ACTIVE`'s rising edge and ANDed into the completion gate.

**The three claims the line makes, and how each is obtained.**

| Edge | Claim | Mechanism |
|---|---|---|
| **Rises** | the rotor moved | `A XOR B` changes state at every one of the `4R` quadrature transitions per revolution. Its value is captured into a flip-flop at the instant the sequencer raises `DOSE_ACTIVE` — the rotor is stationary then, so there is no sampling race — and the first subsequent difference sets a latch that sets the pulse. If no transition ever comes — dead drive, open coil, seized head, unplugged encoder — `v` reaching 96 forces the same latch instead, so the line is HIGH within 96 steps, 142 ms, and the failure is never reported as silence. |
| **Falls** | the dose is complete | Four latched levels, ANDed: this dose *started* at the index, every commanded step has been issued, an **honoured** crossing happened within the last 96 step-clock periods, and no stall is latched. Both emphasised words were added at fix round 3 and both are load-bearing: a crossing fewer than 192 steps after the previous one is not honoured, and the counter keeps running after the dose so the wait for a late crossing is bounded. |
| **Holds HIGH** | something is wrong | Any of the four failing. Within a dose the stall latch can only *set*, so a trip anywhere in a dose disqualifies that dose whatever the rotor does afterwards; and `HOMED` is sampled once, at the start, so a dose that began from an unknown position can never talk its way back. |

**Every non-clock path from the index ends at the four direction samplers' arming inputs** —
the rule as amended at Task 9d Step 8g, by Jake's ruling (2026-11-07). Until then it was
stricter: **nothing read the index as a level.** `Z` reached only 74HC74 **clock** inputs — two
of them as of fix round 3, one for the latch that records an *honoured* crossing and one for
the latch that records that a crossing happened at all, which is what lets an unhonoured one
be treated as a fault — so only the rising edge was observed. That was not a stylistic
preference, it was the repair of a defect (below). Step 8g's detector — W′ when the ruling was
made, NB on the same parts since ruling R-L43 — has to know the rotor is *in* the window, so
`Z`'s level now reaches one place, through one Schmitt inverter and NEAR:
`REV_ARM`, whose LOW forces the samplers to "forward". `REV_ARM` HIGH only lets a sampler
record a backward count, and a backward count can only latch the stall, which blocks the fall
and ends a park. It enables nothing, clears nothing and cannot hold the watchdog reset, so the
level can only **add** refusals. The rule below exists to stop a level holding a check *off*,
and that is still forbidden. The test walks the netlist graph to check the amended rule —
through passive parts as well, since Step 8g's fix review found the walk passing the defect
below rebuilt through one series resistor — and its negative controls rebuild the defect
through the new inverter and through a resistor to show the walk refuses both. What the
amendment does not remove is the commissioning dependence the rule was also about: NEAR's
*price* depends on the index's `A`/`B` state and width and on where the rest sits.
**Amended a second time for GL (Step 9n Part 1b).** `Z`'s level also sets L (`U203`'s `~SD`),
and L — through its RC, `U7` and `U201` — reaches one more place: the index latch U33's `D`,
through `IDX_HONOUR`. There too it can only **add** refusals: L set withholds an honour from a
crossing the board would otherwise have honoured, and L clear changes nothing, so the level
cannot hold a check off, enable a fall or clear a fault. **Allowed by the owner on 2026-12-13**
(the first amendment was his ruling of 2026-11-07): `ENCODER_Z`'s level may reach U33's `D`
**only through `U203`'s presets and GL's RC (`R212`/`C207`)**, where it can only withhold an
honour. The walk now ends at the samplers' arming inputs and U33's `D`, and a second walk
enforces the path (Step 9n Part 1b fix round 1): walked again with `U203`'s two `~SD` pins as
terminals, and again with `R212` as one, it must no longer reach U33's `D`. Its negative
controls move `L_N_D` onto the stall latch's reset, and feed `ENC_Z_N` (past L and its RC) and
`L_N` (through L but past its RC) into the spare input of `HONOUR_EN`'s AND3, and the walk
refuses all three.
Through Task 9c's first build the stall latch's reset was `NOR(Z, POR)` — held asserted for
as long as `Z` was HIGH — while this very section told the builder to put the index window
*on* the rotor's rest angle, which leaves `Z` HIGH at rest. On a correctly commissioned
board the stall detector could therefore never latch, and a seized head delivered nothing
while the line read "armed, healthy, idle". The stall latch now clears at power-on, or
while a human holds `PRIME` or `PURGE`, and at no other time. Clearing it on the index was
tried and is also wrong: a rotor turning at three-quarters of the commanded rate trips it
and clears it once per revolution, and lands the clearing crossing on the last commanded
step.

**The index park — how the rotor comes to start at the index.** `PRIME` and `PURGE` are the
only things that move the head uncounted, and they used to stop wherever the button was
released. A latch — set for as long as either button is held, cleared by the next index
crossing — is OR'd into their step bypass, so **the step train keeps running after the
button is released, to the next index crossing, and stops there.** A prime therefore ends
with the rotor on the index from any release phase: at most one extra revolution — 296 ms
and, by §5.2's own head geometry, **50 µL** into a line that is being primed anyway. `ARM` is held LOW for the whole park, so the
witness line reads FAULT throughout exactly as §4.2 requires of a prime, and no dose
can start on top of the park's own step train. If the encoder never answers, the 223-step
stall trip clears the latch instead: at most 330 ms more priming, and a latched stall to say
so, rather than a head running dry.

This is what retires the commissioning requirement. The encoder's zero no longer has to be
put anywhere in particular, because **the rotor is moved to the index rather than the index
to the rotor**, and the board checks the result instead of trusting the bench.

**Why the fall is an AND of levels and not a sequence.** The final index crossing and the
last commanded step land within one index width of each other (0.45° for a one-count `Z`) on every
healthy dose. Any circuit that had to decide which came *first* would race on every
successful delivery. Four latched levels into one gate have no such order. And because the
step train stops when the dose does, `v` freezes at the last commanded step — so a rotor
that reaches its final revolution a few milliseconds *after* the step train ends still
reloads the counter, and the pulse still falls. Late, not absent.

**In time, since Step 9n:** 32, 96, 192 and 223 steps are 47.4, 142.2, 284.4 and 330.4 ms. Every
"ms" in the older text that stands for a step is 1.4815 ms.

**Why 96 and 223 steps, and what they close.** An honest revolution is exactly 200
commanded steps between index crossings: a revolution is 200 steps (§5.2) and the index
fires once per revolution whatever the PPR, so there is no resolution term and no phase
term in that number. A *lost* revolution is 400 steps. The stall trip therefore belongs in
(202, 400), and 223 sits 10% above the honest figure and 44% below a lost one — both
margins in periods of the crystal-derived step clock, neither depending on a component
tolerance. 96 is the companion threshold the high counter's `Q3` gives for free at that
trip.

**The closure, and the two steps it took three rounds to get right.** `HOMED` gives
`v = 0` at the dose start, and the rotor cannot be *ahead* of the commanded phase, so the
rotor starts on the index — **or behind it, which this sentence used to leave out.** "Cannot be
ahead" bounds the start phase from above only. A rotor that settled a few counts back between
doses, or that a `PURGE`'s last step left behind the index window, started the next dose behind
it with `HOMED` true; if it then sat still and crept those few counts in late, its first
arrival landed in the honour band and was counted as a revolution, so the dose was certified
one revolution short (Task 9d Step 8f's region map, every delay model). **Since Task 9d Step
8g the rotor cannot be behind it either**, and the argument is structural:

1. `HOMED` requires `v = 0`: the index-edge latch was set by an honoured crossing and nothing
   has cleared it since. At that crossing the rotor was entering the index window.
2. NEAR is **set** while `Z` is HIGH, and is cleared only by a **forward** transition of
   channel `B` taken while `Z` is LOW: a backward `B` edge loads 1, an edge while `Z` is HIGH is
   ignored (the `74HC74`'s preset overrides its clock), and time never clears it. While NEAR is
   set and no park holds them off, the direction samplers are armed.
3. A rotor that was in the window can get behind it only by crossing the window's lower `A`/`B`
   boundary backwards. Between leaving `Z` and that crossing it makes no `A`/`B` transition —
   it is still inside the window's count — and if `Z`'s lower edge lies below that boundary the
   crossing happens while `Z` is still HIGH. So no forward `B` edge with `Z` LOW can have
   cleared NEAR, **however long the rotor dwells and wherever `Z`'s edge lies**; the crossing is
   sampled and latches the stall, which blocks the fall. If the crossing is a `B` edge it loads
   1 into NEAR, so it races nothing; if it is an `A` edge NEAR is not clocked at all.
4. A rotor that left the window forwards and comes back must re-enter it from above. A rotor
   that re-enters from above **between doses** makes a `Z` edge with `v < 192`, not honoured,
   which clears the latch, so `HOMED` reads false. A **sub-count re-entry during the dose** is
   the residual (below): from a rest beside `Z`'s upper edge in the count that holds it, a
   stalled dose's sag back into `Z` crosses no `A`/`B` boundary and raises `Z` at `v ≥ 192`; on
   every board before GL it was honoured. GL refuses it: L was set when the rotor was last in
   `Z` and nothing has cleared it. *(Ruling R-L47, from the Gd design pass's review: this step said only "a `Z`
   edge with `v < 192`", which is true only between doses.)*
5. So if the line falls, the rotor started the dose on the index, or less than one commanded
   step past it (two on a rotor that lags its step): the park ends on the step in which the
   rotor reaches the window, so it can leave the rotor up to that step past the window's
   start. That is the tolerance of every "0%" below, and the does-not-certify paragraph at
   the end of this section prices it. **And to within the sub-count residual**, below — which
   GL (Step 9n Part 1b) refuses, so with GL the line falls only as above.

Its premises are that the rotor is powered, that `A` and `B` are in quadrature, and P-INDEX —
for the residual only. **There is no step-clock premise and no timing margin in it.** W′ needed
the step clock running between doses, and tolerated a step-clock period of `Z`-to-`A`/`B` skew
in *time* but none in *position*; NEAR is held by position. Its arming is a logical superset of
the board Step 8g started from (`DOSE_PULSE` or `DOSE_ACTIVE` or NEAR), so it can only add
refusals — though not at every instant: the `DOSE_ACTIVE` arm runs through two more gates
(23 ns typ, 53 ns max), which is welfare-neutral.

**The sub-count residual, at both edges of the window, on every board before GL** (GL, placed at
Step 9n Part 1b, refuses it; below). P-INDEX says the index
is one count wide, and the closure uses it in *position*: `Z`'s **lower** edge and `Z`'s
**upper** edge each coincide with an `A`/`B` count boundary. If either sits a fraction of a
count off its boundary, the rotor can come to rest **beside a `Z` edge with `Z` LOW and no
`A`/`B` boundary between it and `Z`**: inside the window's `A`/`B` count — in a gap at either
edge — or within an overlap outside it: the **lower overlap** below it, or, with `Z`'s upper
edge late by `hi > 0`, the **upper overlap**, the band `(1 + hi, 2)` counts past the window's
start, in the count above the window that holds `Z`'s upper edge (ruling R-L47). A stalled dose
that then creeps a fraction of a count into `Z` at `v ≥ 192`, **forward at the lower edge or
backward at the upper edge**, was honoured and **certified having turned under one count**.
**Four routes leave the rotor there, and the creep crosses no count boundary on any of them.**
Three pass through `Z`, and arrive with NEAR still set (NB placement review 1, I2):

- **a settle** between doses, from a rest in `Z` across the `Z` edge;
- **the `PRIME` park alone**: the park stops on the step in which the rotor reaches the window,
  and with `Z`'s upper edge inside the window's count that step can end in the **upper gap** —
  the session's own `PRIME` and a stalled rotor that sags back a fraction of a count are all it
  takes;
- **a `PURGE`'s park alone**: its reverse park can end in the **lower gap**, and a forward creep
  of a fraction of a count re-enters `Z`.

The fourth arrives **from above, with NEAR clear** (the Gd design pass's hunt found it, seed
71746; its review characterised it; ruling R-L47 records it):

- **the approach from above**: a stop — the `PRIME` park's, or any dose's, which leaves the
  rotor at the same rest offset modulo one step — leaves the rotor past channel `B`'s first
  forward edge after `Z` fell, so NEAR is clear and locked clear. Between doses the rotor moves
  back, unarmed by design (NEAR clear, no dose), across `A`/`B` boundaries but not into `Z`,
  and comes to rest beside `Z`'s upper edge — in the upper gap (`hi < 0`) or the upper overlap
  (`hi > 0`). A stalled dose whose rotor then sags back into `Z` by under a count was honoured on
  every board before GL: closure step 4's exception, a re-entry from above *during* the dose.
  GL refuses it.

No sampler can see it, because the creep into `Z` crosses no count boundary: the board Step 8g
started from (its real netlist, `a4ce7c0`), B, W′ and NB (the placed board without GL) certify
the same settle and park runs,
and NB and the board Step 8g started from certify the same approach-from-above runs (B and W′
were not run on that route). Measured, typ: the settle
route on the index-edge offset axis (`tests/test_witness_logic.py`: certified on every board
without GL at
offsets of 0.125 and 0.25 count, at both edges; refused at 0.02, where the settle crosses a
boundary — and, into the upper overlap, at `hi` = +0.125 and +0.25, where the settle crosses the
window's upper boundary forwards while `Z` is still HIGH, certified on NB and on the board Step
8g started from); the park routes at a few rests per alignment at rotor lags of 0–7 sub-ticks,
and not at 8 or 16, where the park issues one more
step — a real rotor lags by 3–29, so lags 3–7 are in range. *(At 400 PPR and 1000 steps/s it was 0–3: the coarser encoder widens this route.)*
(`tests/test_timed_model.py` section 12, which also pins nine of the 19 runs the review's hunt
found by the `PURGE` route). **P-PRIME-AFTER-PURGE covers the `PURGE` route and only that one**
(consequence 3 below): the `PRIME` carries the rotor forward through `Z`. The `PRIME` route, the
settle route and the approach from above were open on every board before GL wherever an edge is
off. **Since Step 9n Part 1b every one of these runs is refused by the placed board, GL, and
the tests named here pin both halves**: GL refuses, and the same board without GL
(`without_gl`) certifies.

**The approach from above, measured** (the Gd pass's review; reproduced on the committed harness
and pinned in `tests/test_witness_logic.py`,
`test_the_approach_from_above_is_refused_by_gl_and_certified_without_it`): wherever it forms, NB
and the board Step 8g started from certify it, at `hi` = +0.125 and −0.125, rotor lags 0 and
16, after a `PRIME` park and after a dose, under zero-delay and typ (pinned under
zero-delay, with a control at `hi` = 0 — the edge on its boundary — where the same procedure
forms the route at 16 points and NB refuses every one; ruling R-L50). **It forms after every stop,
at every rotor lag measured** (0–24 sub-ticks in the review's grid), where the park routes form
at lags 0–7 only. **Its size is one revolution, 50 µL, per event, at every `N`**: at `N` = 1 a
dose that turned nothing is certified; at `N` = 2–4, `N − 1` revolutions are certified as `N`.
**It is an assembly property, not a dice roll per dose**: `hi` (fixed by the encoder), the rest
offset (invariant modulo one step) and the way the head stops decide whether a unit lands in
the band after a stop, and a unit that does lands there after every stop of every session. A
stalled dose then certifies only if the stall leaves the rotor quiet for at least 192 steps (284 ms) and
its sag is under a count, enters `Z` after that, and crosses no `A`/`B` boundary. **It is
unmeasured on hardware**: nothing in this design models or has measured a backward move
between doses — the harness's drift is scripted — and at 0.45° per count the route's 1–4
counts are ¼ step to one step, inside a held stepper's elastic range. Three mechanisms could
produce it: a forward overshoot at the stop and then a settle back (§12 already expects a ring
after every stop); a load that grows after the stop (tube recovery, back pressure); and **loss
of hold** — a driver fault, or a VBAT sag that drops the motor current while the +5 V LDO keeps
the logic up — which leaves the rotor free for the tube to back-drive it, and makes the next
dose a stalled one too. (A brown-out deep enough to reset the logic is safe: power-on clears
`HOMED`.) §12's extended stop-ring capture and its drive-off back-drive capture measure it.

**G closes the routes through `Z` only.** G makes a `Z` rise while NEAR is still set — no
forward progress since `Z` fell — an *unhonoured* crossing; NEAR is still set on the three
through-`Z` routes when the creep raises `Z`. On the approach from above NEAR is clear, so no
NEAR-gated form closes it. NB's fix round 1 simulated G; gated into `IDX_HONOUR`'s `v ≥ 192` term
only (Gd), so that a park's crossing is honoured as before, it refused every residual run that
formed on the three through-`Z` routes — at rotor lag 0 under typ, max+tw and uniform12+tw, and
at lags 1–3 under typ — newly certified nothing against the board Step 8g started from, and
changed no healthy-dose, ring, settle (after the d and p stops) or `PURGE` outcome against NB
under the timed models. Gated on `IDX_HONOUR`'s output instead, it also stops every `PURGE`'s
park from ending at the index. Either form is one 2-input gate and one inverter on
`IDX_HONOUR`'s path; no 2-input gate is spare, so G is a second package (47). Ruling R-L45 sent it
to its own design pass (`task-9d-8g-gd-design-pass-report.md`), which found **bare Gd unbounded**:
its gate input changes about 60 ns after the index latch's clock, through devices none of which
publishes a minimum delay, against the latch's hold time (0 for TI's SN74HC74, 3 ns for
Nexperia's 74HC74) plus up to 392 ns of in-spec threshold skew between U7's Schmitt and U33's
CMOS clock input; under the zero-delay model it refuses every healthy dose. **GdRC** delays NEAR
into its gate through 10 kΩ, 470 pF C0G and the spare Schmitt U7.u4, at least 984 ns from the
parts' tolerances and TI's published VT+ limits. Both close only the through-`Z` routes.

**G stays unplaced. GL is placed instead (Step 9n Part 1b; the owner's ruling of 2026-12-13,
after rulings R-L47 and R-L50 had kept it in reserve).** GL was the Gd pass's review's design
response. It gates the same `v ≥ 192` term on a latch L instead of NEAR:

- **L** is a `74HC74`, `U203`, wired as NB's own two stages **without the lock**: both `~SD`
  on `ENC_Z_N`, both `~RD` on +5 V; unit 1 `D = ENCODER_A_N`, clocked by `ENCODER_B` (`L_R_N`
  on its `~Q`); unit 2 `D = ENCODER_A`, clocked by `ENCODER_B_N` (`L_F_N`). Each holds the
  direction of the last `B` edge of its polarity, and both are set while `Z` is HIGH. Both `Q`
  outputs are unused. `L_N = AND(L_R_N, L_F_N)`, on a spare unit of the index gate's
  `SN74HC11` (`U201` unit 2).
- **Delay and gate** (all on the interface sheet's spare gates, so no gate package is added):
  `L_N` passes through 10 kΩ (`R212`, ERJ-3EKF1002V) into 1 nF C0G (`C207`,
  GCM1885C1H102JA16D) — the node `L_RC` — and the input Schmitt's spare unit `U7` unit 4
  (`SN74HCT14`) to `L_D`, and `U7` unit 5 to `L_N_D`. `U7` unit 3 makes `V_GE_192_G` from
  `V_LT_192`; `HONOUR_EN = AND(V_GE_192_G, L_N_D)` on `U201` unit 3; `U7` unit 6 inverts it to
  `V_LT_OR_L`, which drives `U39`'s input in place of `V_LT_192`. So
  `IDX_HONOUR = PARK OR (v ≥ 192 AND NOT L_D)`: every crossing GL honours, NB honoured too, and
  park crossings are untouched. `EARLY_N` still reads `V_LT_192` directly. U49 keeps its lock,
  so NB's price is NB's.
- **Why it closes the approach from above, by position**: suppose the last `B` event before a
  `Z` rise from above was a forward edge, the one that cleared L. It cannot lie above `Z`'s upper
  edge, because the rotor re-crossed it backwards to get back, which sets L; it cannot lie inside
  `Z`, where the preset holds L set; and one at or below the window's lower boundary is followed
  by a pass up through `Z`, which sets L. So L is set at every `Z` rise from above, at any `hi`,
  dwell or lag. The routes through `Z` close the same way: the rotor left `Z` and came back
  without a forward `B` edge of each polarity in between. Clearing L needs one forward `B`
  edge of each polarity (at most 4 counts) after `Z` falls; a dose passes about 800 forward
  counts before its next index crossing.
- **Power-up.** L has no defined power-up state: the SN74HC74 states none, `U203` has no POR,
  and its `~SD` (`ENC_Z_N`) is released unless the rotor rests in `Z`. `C207` starts
  discharged, so `L_RC` is LOW and `L_D` reads HIGH — the refuse direction — for the clear
  time (at most 6.1 µs), and then follows whatever L holds. Nothing depends on it: `HOMED`
  reads LOW until a park, so no dose is certified before one, whatever L holds; and the
  session's `PRIME` passes `Z`, which **presets** L whatever it held, so from the `PRIME` on
  L's state is the board's own. Whether L is still set when a stop ends depends on where the
  rotor rests, and **L clear after a stop is common**: the Part 1b re-review read L after every
  stop on the placed board (both alignments, 24 rests, 12 `Z` placements, nine lags under typ
  and six under zero-delay; the `PRIME` park, a healthy dose after it, a `PURGE` tap) and found it
  clear after 4 104 of 15 552 typ stops (26 %) and 3 082 of 6 912 zero-delay stops (45 %), never
  after a `PURGE` tap and never with `STALL` latched or `HOMED` LOW. Which stops leave it clear
  depends on the model: ALIGNED_BEFORE, rest 2.0, lag 0 ends clear under zero-delay and set
  under typ (the test pins the zero-delay case). **It is harmless.** L clears only once both
  stages have been clocked by forward `B` edges after `Z` falls, and those edges are two count
  boundaries apart, so every rest with L clear is at least 2 counts above `Z`'s upper edge; any
  return into `Z` crosses the last of those edges backwards, which sets L before `Z` rises. From
  the L-clear rest nearest `Z` in each cell (569 points; typ, zero-delay and max+tw), stalled
  doses into `Z`, sub-count sags, the approach from above and a creep in from below: 8 384
  paired runs, 4 970 of them starting with L clear; GL certified none, and the board without GL
  certified 1 312, every one the approach from above, which sets L on its way back.
  (`test_l_s_power_up_state_changes_nothing` and its control without the preset.)
- **The race, and why the RC is there.** On a healthy crossing L is set by the same `Z` rise
  that clocks U33, so U33 must latch `D` before L's set reaches it. Without the RC GL loses that
  race at 0 ns: it refuses every healthy dose under the zero-delay model, and under the timed
  models it refuses healthy doses once U33's clock is 200 ns (typ) or 392 ns (max) late. With
  the RC, `L_D` cannot rise until `L_RC`, which follows `L_N` down when L sets, falls from HIGH
  to `U7`'s VT−: τ = R·C = 9.4–10.7 µs (1 % and 5 % parts), and at the corners of TI's SCLS225G
  thresholds (VT+ 1.2–2.1 V, VT− 0.5–1.4 V, hysteresis ≥ 0.4 V) the set delay from a settled
  node is at least **12.4 µs**, and at least **2.3 µs** from any node state (a re-set just after
  a clear, when the node has only just risen past VT+, so the hysteresis sets the floor:
  2.37 µs on the 5.5 V row, VT− 1.4 V and VT+ 1.8 V; 2.7 µs on the 4.5 V row),
  against the envelope it must cover: the skew between
  U33's clock and every other reader of `ENCODER_Z`, at most one HC11 transition (19 ns, TI
  SCLS084E), plus U33's hold time (0, TI SN74HC74). The margin is 2.37 µs / 19 ns, about 125 times,
  from any node state, and 12.4 µs / 19 ns, about 650 times, on a healthy crossing (the race test
  moves U33's clock 2.3 µs late, just under the first); against the old 392 ns envelope (U7 against a
  CMOS clock input, before the input Schmitt made every reader CMOS) it is still about 7 times.
  The clear delay is at most 6.1 µs (from a node settled at 0 V) and the set delay at most
  25.7 µs, both under one sub-tick (46.3 µs), so L_D follows L within a step. Measured on the
  timed model by moving U33's clock alone late: a healthy dose and its successor certify at
  2.3 µs late under typ, max, max+tw and uniform12+tw at the short corner (uniform12 without
  the pulse-width filter refuses healthy doses at 0 ns on the board with GL and without it
  alike, as Step 8e found: a property of that delay set, not of GL), and the first refusal
  comes at 13 µs (short), 18 µs (typ) and 30 µs (long).
- **The price on `V_LT_192`'s path.** `IDX_HONOUR`'s `v ≥ 192` term now reaches U39 through
  two HCT14 inverters and an HC11 more: about 50 ns typ, 105 ns max later. Against the step
  period (1.48 ms) that is nothing; the Step 8e lateness search (below) moves `v`'s decode late
  in 0.5 ns steps to 30 ns, at one point, and gives the same answer with and without GL.
- **Cost**: `U203` and its 100 nF (`C206`), `R212` and `C207` — packages 46 → 47, no new BOM
  line (the `74HC74`, 10 kΩ, 1 nF C0G and 100 nF lines each gain one). It needed C1 amended a
  second time (below): `Z`'s level, and `A`/`B` through `U203`, reach U33's `D`.

**GL's design pass (Step 9n Part 1b; `step-9n-part1b-report.md`).** At 200 PPR, with the input
filter and Schmitt in the timed model and the RC in both models. Its closure and cost grids ran
on an in-memory patch of the frozen ba9a1fa graph (`UL1`, `RL1`, `CL1`), which the Part 1b
review compared pin for pin with the placed netlist and found equivalent; with one stall
creep time (`t_re` 215.5); and the timed grids skipped a run whose net, flip-flop and counter
state matched one already run, which ignores pending events and RC voltages (harmless after the
50 ms idles). The review's own grid ran on the placed netlist, with both `t_re` (193.5 and
215.5), `Z` edges off the pass's placements and other lags and delay sets, and agreed: 30 040
paired runs, 5 916 certified without GL, none with it. Fix round 1 re-ran the seed axis and the
cost probe on the placed board.

- **Closure.** Over the sub-count residual's every route — the settle through `Z`, the `PRIME`
  park, the `PURGE` park (taps and holds), the upper-overlap settle and the approach from above —
  at 21 placements of `Z`'s edges (both on their boundaries; each edge alone off by ±0.02,
  ±0.125 and ±0.25 count; both off together by ±0.125 and by ±0.25), both index alignments,
  23 rests, rotor lags 0–29 sub-ticks, the stops after a `PRIME`, a dose, a `PURGE` tap and
  a `PURGE` hold, and twelve moves between doses into and beside `Z` before a stalled dose's
  sub-count creep (124 530 paired runs, zero-delay): the board without GL certified 12 078
  of them, **GL certified none**, and neither lost a healthy dose. Under typ, at lags 0, 3,
  7, 16 and 29, the same: 117 270 paired runs, 12 116 certified without GL, **none with
  it**; and under max with the 74HC74 pulse-width filter at the RC's short corner, at lags 0
  and 16, 91 995 paired runs, 10 408 certified without GL, **none with it**. The board
  without GL certified at every placement with an edge off its boundary except the lower
  edge 0.02 early; with both edges on their boundaries it certified none.
- **Healthy doses.** The full ring, settle and `PURGE` cost grids at every lag 0–29 (1 376
  points a lag, typ; 41 280 runs: rings after a dose's, a `PRIME` park's and a `PURGE`-then-`PRIME`'s
  stops, slow settles after each, `PURGE` holds and taps, and healthy doses): **no outcome
  changed.** GL withheld an honour at 939 points, every one a `PURGE` run (a hold or tap
  whose park crosses the index with the rotor's last pass through `Z` not yet followed by
  forward `B` edges); each was re-run on the board without GL and gave the same outcome. At
  no point did U33 sample within 200 ns of a change on `V_LT_192` with no park running,
  which is where the term's extra 50–105 ns could have mattered. That probe read `L_D`, which
  reaches U39 50–105 ns later (the Part 1b review, M-4), so fix round 1 re-ran the grid on the
  placed board at lags 0, 3, 7, 11, 16, 22 and 29 (9 632 runs) with the probe on the term U39
  itself reads — `V_LT_OR_L` differing from `V_LT_192` at a capture with no park running, and
  any change on `V_LT_192`, `V_LT_OR_L` or `L_D` within 200 ns before one: it flagged the same
  222 points as the old probe at those lags, all `PURGE` runs, none near, and every one gave the
  same outcome without GL. **Not run in the cost grid** (closure grids and the race sweep cover
  some of it; the rest rests on the argument by construction below): the zero-delay, max,
  max+tw, typ+tw and uniform12+tw models; the RC's short and long corners; the input filters'
  spreads; `Z` edges off their boundaries (only the closure grid's healthy dose after each
  `dose` stop, none lost); N ≥ 3; and the index gate selected. By construction: GL changes
  `IDX_HONOUR` only by AND-ing NOT `L_D` into the `v ≥ 192` term, and L is set at a healthy
  honoured crossing only after backward motion into `Z`, which latches `STALL` during a dose.
- **The Step 8e search** (`WD_HI_Q3` or `WD_HI_Q2`, the honour floor's decode, made late in
  0.5 ns steps from 0 to 30 ns, at one bench point: ALIGNED_ON, rest 1.0, N = 1; under typ,
  max, typ+tw, max+tw, uniform12 and uniform12+tw): the same first refusal with and without GL
  in all 12 cases.
- **The power-up seed axis** (redone in fix round 1 on the placed board, the seeds applied
  after the bench's power-on; the design pass applied them before it, so the harness's first
  tick overwrote stage 1 wherever `B` was HIGH): every L seed times every NEAR seed, zero-delay
  and typ, four scenarios (a `PRIME` and a dose; a stalled creep into `Z` and a healthy dose,
  each before any `PRIME`; a `PURGE`, a dose, a `PRIME` and a dose), both alignments, four
  rests, lags 0 and 16 — 2 560 runs. L held its seed at every point except the two rests in
  `Z`, where the preset set it; L's seed changed no outcome, and every outcome matched the
  board without GL's. No dose before the first park was certified on either board.
- **The index gate**: GL reads the gate's output, `ENCODER_Z`, so a gated index is the same to
  it as a one-count `Z` with its edges on its boundaries. `tests/test_index_width.py` runs on
  the placed board, GL included: every width the gate supports (1–4 counts, gated or
  bypassed) behaves as before, and GL now also refuses the one-count index whose edges sit off
  their boundaries, gated or not, and the ungated 3-count index with off edges. **It does not
  make a misused gate safe**: on a 5-count index gated on a state that recurs, and on an
  8-count one, false doses are still certified (692 of 36 864 at 8 counts, against more than
  1 000 without GL), so the gate's "four counts or fewer" limit stands.

Its tests: `test_gl_is_the_v_ge_192_term_and_nothing_else` and its negative control; the
residual pins, each flipped to "refused" with the same board **without GL** (`without_gl`,
`U39`'s input back on `V_LT_192`) as the control that still certifies; GL's race and its control
without the RC (`tests/test_timed_model.py` section 13); and L's power-up seed.

**What the first board's captures now do.** §12's index-edge row no longer decides whether GL
is fitted. Its captures, and the stop-ring and back-drive captures, measure what GL does on this
assembly: which routes the head takes, and whether L is set at each `Z` rise that should be
refused and clear at each that should be honoured. They remain the evidence for any later
decision to remove GL.

So the rotor starts on the index, and if fewer than `N` **honoured** crossings then happened during an
`N`-revolution dose, `v` at the last commanded step is at least `223 − 23N` — 200, 177, 154,
131 and 108 steps for `N` = 1…5 — all above 96, so the fall is blocked. And no *more* than
`N` can happen, because every honoured gap is at least 192 steps and `192(N+1) > 200N` for
every `N` in range. **A dose whose pulse falls therefore turned exactly `N` revolutions:
under-delivery is 0% at every preset §4.2 permits, with one revolution of margin beyond.**
At `N ≥ 6` the argument does not close — anyone widening §4.2's 1–4 bound has to revisit
this paragraph, not just the DIP table.

Round 1 had every line of that except `HOMED`, and substituted for it "a dose is a whole
number of revolutions, so `p` is the same at the start and the end" — true of a *healthy*
dose and therefore useless as a premise in an argument about unhealthy ones. Without the
`v = 0` step the bound is `φ ≥ K − v_start/200`, which at `v_start = 200p` is `N − p`, which
is the 46.5% that circuit certified. **Round 2 fixed that and got the other half wrong**: it
derived "at most `N` crossings" from "the rotor cannot outrun the step train", which is
invalid, because that fact bounds net *rotation* and crossings are not monotone in it. The
192-step floor is what makes "at most `N`" a statement about the thing `N` actually counts.

**The converse is what fix round 4 supplies, and it is the step every earlier round was
missing.** Steps (a)–(f) prove that `N` honoured crossings at legal spacings are *consistent
with* `N` revolutions. They do not prove that only `N` revolutions can produce them — and a
rotor oscillating across the index, one of whose crossings lands in that same 192–223 step
window with none in 32–192, produces exactly the same evidence while turning nothing. **No
threshold choice removes that: the acceptance band *is* the lag budget, so narrowing one
spends the other, step for step.** Fix round 4 therefore adds a step that is not about
timing at all — **(g) no backward quadrature transition happened while the samplers were
armed** — from the dose's start until the line fell, outside a park (until Task 9d Step 8f,
from the line's rise, which left the dose's first transition out), and since Task 9d Step 8g
between doses too, while NEAR is set —
because one would have latched the stall and blocked the fall. With (g) the shaft's
quadrature position is monotone non-decreasing across the whole dose to within one count, so
the `N` crossings are `N` distinct forward passes of the index and the under-delivery bound
is 0% for **every** trajectory, not merely every forward one.

**One thing (g) did not see until Task 9d Step 8f, one until Task 9d Step 8g, and two it
still cannot.** *Until Step 8f this paragraph said the only thing (g) cannot see is a sub-count
reversal. It was wrong.*
The samplers armed on the edge that raises the line, so the dose's **first** transition was
never sampled — and a first count backwards out of the window, followed by a late forward
count back in, was certified as a revolution having turned nothing, under every delay model.
Step 8f arms them from `DOSE_ACTIVE`, so that transition is now sampled. The second was
anything that happens **before** the dose: (g) was about motion during it, and a rotor
already behind the window when the dose starts needs no backward transition during it.
Task 9d Step 8g's NEAR closes that by arming the samplers between doses too, from the moment
the rotor is in the window until it has moved forward out of it (the closure paragraph above).
The first (g) still cannot see is the sub-count residual just above: a rest beside a `Z` edge
that sits off its `A`/`B` boundary, with `Z` LOW and no count boundary between it and `Z`, left
by a settle, by a park alone, or by an approach from above with NEAR clear. The second is a reversal *smaller* than
one quadrature count — and a ring confined inside a single count cannot cross the index
window's edge, because that edge *is* a count boundary (P-INDEX, which the residual is the
violation of), so it produces no index edge and certifies nothing. What round 4 left here
was therefore not a band but a **race**: a backward `Z` edge and the `A`/`B` edge that
reveals it are simultaneous, and it matters only where a ring's *first* backward boundary
crossing of the whole dose is also the crossing that would certify it. Round 4 said the trip
won that race "by roughly one counter-load time". **The counter load is on the reset side
and the reset won it by 26 ns, certifying doses that turned 0.0001 revolutions in 18 of 600
ring configurations. Fix round 5 closes it** — the freshness term now reaches the completion
gate through a two-stage synchroniser clocked by `WD_CLK`, so the blocking term settles a
full step-clock period before the enabling term can rise, and the ordering no longer depends
on any per-device delay. Checked under six delay models — five with a healthy dose
certifying alongside the refusal; under the sixth (uniform 12 ns, no pulse-width filter) the
placed board refuses a healthy dose as well, so that one shows nothing (Task 9d). §12's
scope row stands as a confirmation of a closed property rather than a check on an open one.

**What slip this tolerates, in numbers.** "Zero slip tolerance" and "23 commanded steps of
room between 200 and 223" are both true, and they are the same statement seen from two
sides:

| | Budget | Why |
|---|---|---|
| **Lag, per revolution** | **23 commanded steps — 11.5% of a revolution, 41.4° of shaft, 34 ms** | The gap between consecutive crossings is `200 +` however much the rotor's load angle grew across that revolution. Anything up to 223 passes. |
| **Lag *swing*, within one revolution** | **7 commanded steps, measured** | Fix round 3's floor makes the budget two-sided: the gap may also be *shorter* than 200, by however much the lag collapsed across that revolution, and 193 is the shortest that is honoured. Seven steps is 12.6° of shaft — three times the pull-out angle of a 1.8° hybrid — so a rotor that stayed in sync cannot exceed it, and one that did not, did not deliver. |
| **Lag, across a 4-revolution dose** | 23 steps in *each* of the four — 92 steps, 0.46 revolutions, 166° | The dose still **completes**: the step train stops at the last commanded step and `v` freezes, so the rotor settles its lag out, crosses during the tail, reloads the counter and the pulse falls **late**. The completion test does not require the rotor to be on time; it requires it to arrive. |
| **Permanent lost motion** | **zero** | Lost motion *is* under-delivery — one lost full step is 1.8° of shaft, 0.5% of a one-revolution dose — so a witness that absorbed it would be certifying a short dose by exactly the amount it absorbed. |

**Is that compatible with a head whose torque margin is unmeasured?** §5.1 runs the Boxer motor
at 83% average current with an empty pack (79.5% with the slowest coil), and says
plainly that no load torque has been measured. It is compatible, because a stepper does not
degrade gracefully into "0.2% step loss" — that is a belt or DC-motor failure mode. It
either holds sync, in which case the lag stays inside the pull-out angle (**two full steps**
for a 1.8° hybrid — an *eighth* of the 23-step budget) and every dose completes, possibly
late; or it pulls out, in which case it slips a whole electrical cycle (four full steps,
7.2°, 2% of a revolution) and the dose **really is short**. There is no regime in which this
witness cries wolf on a head that delivered. What §12 should actually measure is therefore
not "does it lose steps" but **how much the lag grows within one revolution at worst-case
charge**, against a budget of 34 ms.

**The knee, if anyone later wants more lag budget.** The closure needs `T_fresh ≤ 200N −
T_trip(N−1)` for every `N` in 1…4, worst at `N` = 4: `T_fresh ≤ 800 − 3·T_trip`. At `T_trip`
= 223 that permits `T_fresh` up to 131 and the build uses 96. `T_trip` = 240 forces
`T_fresh ≤ 80`; 256 forces `≤ 32`; **at `T_trip` ≈ 266 (a 33% lag budget) no threshold pair
keeps 0% under-delivery at `N` = 4 at all.** Reading a single counter bit also pins the pair
to `(16(8−h), 16(16−h))`, which makes 223 the largest trip that closes — so buying budget
costs decode gates *and* eats the margin that lets a late crossing land. 34 ms is already
two orders of magnitude past a stepper's settling time; the knee is recorded so the trade is
visible, not because this build should move toward it.

**The resolution is fixed at 200 PPR, and that is enough.** Onset is detected one quadrature count
after motion begins — `90/R` mechanical degrees. That must be no more than one 1.8° motor step, so that
the first transition falls inside the first commanded step: `90/R ≤ 1.8`, i.e. `R ≥ 50`. At 200 PPR it
is a quarter of a step. Nothing else in the chain uses `R`: the index is once per revolution
regardless.

**There is no commissioning setting (Step 9n).** The AMT112S's resolution was programmed on the bench, and a coarser
one was the lever for false direction faults. The Boxer encoder cannot be programmed here. If such
faults appear, the levers are the index gate above and a softer stop.

> **Requirement 2 is retracted at fix round 2 — do not perform it, and do not reinstate
> it.** It read "zero position set to the rotor's rest angle", with a tolerance of
> `p < 0.48`, and called itself self-verifying because a unit outside the band faults
> visibly. It is not self-verifying: *inside* the band, a rotor that stalls two commanded
> steps after its single index crossing was certified as a complete dose — 46.5% short at
> `N` = 1, 11.6% at `N` = 4. The fault outside the band was visible; the mis-certification
> inside it was not. The index park replaces it: the **rotor is moved to the index** rather
> than the index to the rotor, so the encoder's zero may sit anywhere on the circle and
> cancels out of every statement this section makes.

**Three operational consequences, all real behaviour, all stated rather than left to be
discovered.** (The third was added at Task 9d Step 8g.)

1. **`PRIME` keeps running for up to one more revolution after the button is released** — the
   index park, above. That is at most 296 ms and **50 µL** (§5.2) into a line that is being
   primed anyway, and it is what makes every subsequent dose certifiable from any release
   point. With a dead encoder the 223-step stall trip ends it instead. **A `PURGE` does too
   only if its hold did not carry the rotor back through the index window** (Task 9d Step 8g,
   NB). One that did usually **ends without its park, with the stall latched and the head
   stopped where the button was let go** — a median of about 150 counts from the index, at
   most about half a revolution. Measured from a primed box, datasheet-typical delays: holds of
   at least a revolution end that way in **66 % / 72 % / 78 %** of runs at rotor lags of 0 / 8 /
   16 sub-ticks (0, ¼ and ½ of a step), and 5- or 50-step taps in **0 % / 25 % / 75 %** (66 / 69 / 75 % and
   0 / 13 / 63 % before Step 9n fix round 1's encoder input filter: where the crossing falls on a step-clock
   edge the outcome is the encoder-to-clock phase's, which the filter's delay moved) — a real
   rotor lags its step by its load angle, so on a real head many `PURGE`s, taps included, end
   this way. The mechanism: the honoured crossing while the button holds the park latch set
   puts that latch in the `74HC74`'s both-LOW row, so the samplers' park term reads "no park";
   NEAR, set by `Z`, arms them; the hold's own reverse out of the window latches the stall, in
   *its* both-LOW row (the button holds its reset), which keeps the park latch's reset
   asserted — a loop that lasts until the release, when the stall sets and clears the park. On
   W′ it ended when W′'s hold expired; NEAR has no time term. **What does not change**: the
   stall after the `PURGE` (family c's own refusal), the refusal of anything crept in late
   (none of 450 family-c creeps was certified), and the recovery: the `PRIME` that always
   follows (consequence 3) recovered 960 of 960, with no stall left. What changes is only that
   the head is not walked back to the index after a `PURGE`. Holding either button also clears a latched stall, which remains the intended
   recovery: it is the one action that demonstrates the head turns, and the witness line
   reads FAULT for the whole of it (§4.2, via `ARM`, which the park also holds LOW).
2. **The first dose after a power-on, with no prime, cannot be certified.** The power-on
   reset clears the index-edge latch rather than setting it, so `HOMED` reads LOW: at
   power-up the rotor's phase genuinely is unknown, and the board says so instead of
   guessing. One `PRIME` — the start-of-session operation in any case — parks the head and
   every dose after that is judged normally. Holding either button *during* a dose also
   clears `HOMED`, so a dose whose rotor was moved uncounted mid-flight cannot be certified
   either; round 1 could certify one of those, and could certify it having delivered *more*
   than the commanded volume. **And with NEAR set at power-up, the stall latches at power-on
   itself** (Task 9d Step 8g, NB): a `74HC74` powers up in either state and NEAR has no reset,
   and if it comes up set the direction samplers are armed from the start, so their own
   power-up state can latch the stall before anything has moved. Refuse-only, and the
   `PRIME` clears it — its forward motion clears NEAR — but a `PURGE` as the very first action
   does not, because a `PURGE` only moves backwards. **Since Step 9p a stall latched at power-up
   disarms the box** (the stall hold, §4.2): no configuration frame, no arm, no dose and
   `armed=0 why=gate` until the session's first `PRIME`, which §9's session start already
   requires. Before it, such a box armed and ran doses, each uncertified. The latch is cleared
   during POR (`~RD = RUN_PERMIT = NOR3(PRIME_ACTIVE, PURGE_ACTIVE, POR)`), and **comes up set
   only if a trip (`STALL_S_N`) is still asserted as POR releases**: NEAR set, or a direction
   sampler's own power-up state (both have no POR). So a box may also come up clear; then it
   arms, and its first dose is refused by `HOMED` as above. Set or clear, both are safe. In the
   harness the samplers' seeded state always sets it (Step 9p review 1, M-1). Since Step 9p
   fix round 1 (ruling R-L103) POR also holds the dose latch reset through `DOSE_END_N`
   (`RUN_PERMIT` is a term of the gate), whichever state the stall latch takes.
3. **A `PRIME` always follows a `PURGE`, by procedure, before the next dose that is meant to
   count** — premise **P-PRIME-AFTER-PURGE** in `_place_witness()`'s closure (Jake's decision,
   Task 9d Step 8g). Nothing on the board enforces it. The step translator samples `DIR` at
   the step edge, so a `PURGE`'s park finishes its last step backwards and leaves the rotor
   in the index window at only one rest offset in eight — otherwise one to seven quadrature
   counts *behind* it, with `HOMED` reading true. Since Task 9d Step 8g, **the stall latches
   at the `PURGE`'s own last step** wherever it leaves the rotor behind the window: NEAR, set
   by the park's crossing, arms the samplers as the park ends, and that step leaves the window
   backwards — and a `PURGE` that ends without its park (consequence 1) leaves it latched too. A healthy dose straight after a `PURGE` is therefore **refused** there
   (fail-safe, and the `PRIME` clears the stall), which is why the procedure costs nothing.
   A rotor that sits still after the `PURGE` and creeps those counts in late is refused too.
   Until Step 8g it was **certified, one revolution short**, and the premise was all that
   stood in the way; at whole-count size it no longer carries the certify direction. **At
   sub-count size it still does** (NB placement review 1, I2): with `Z`'s lower edge inside the
   window's count, a `PURGE`'s park can end in the lower gap — `Z` LOW, `STALL` clear, `HOMED`
   true — and a forward creep of a fraction of a count into `Z` was certified having turned under
   one count on every board before GL (the residual's `PURGE` route, above); GL refuses it, so
   since Step 9n Part 1b this premise no longer carries the certify direction at sub-count size
   either. The `PRIME` the premise
   requires ends its park in or past the window, after which the same creep is refused. **It
   does not cover** the residual's other two routes: the `PRIME`'s own park can end in the upper
   gap, and a settle can follow any stop. The pinned rests of the healthy-dose refusal differ by
   model at the two in-window rests: under the zero-delay model a tap from there aborts its
   park, under every timed model its park runs and ends in the window and the next dose is
   certified (review 1, M6). A `PURGE` pressed *during* a
   dose whose hold carries the rotor back through the window also aborts its own park and
   latches a stall (measured, and older than Step 8g); the same `PRIME` recovers it. That
   is not rare: a press at a revolution boundary reaches it at most lags of the rotor behind
   its commanded phase (a few small lags still ran the park), and a real rotor lags by its
   load angle. The rates of these aborts quoted here and in `tests/test_timed_model.py`
   (`PURGE_ABORTED`) are one phase's counts, measured at zero skew: a `PURGE` whose crossing
   falls on a clock edge can go either way on a board, and both ways are safe — it parks at the
   index with `STALL` clear, or it ends without its park with `STALL` latched, the next dose is
   refused and the `PRIME` clears it (Step 9n Part 1 re-review, N3).

**What the line does in each failure case.** Every row below is simulated on every test
run, against a gate-level model built out of the schematic itself rather than out of the
intent (`tests/test_witness_logic.py`), with the rotor modelled as a shaft angle driving
A, B and Z. Every row runs at **both** index alignments, and — the axis fix round 2 added —
after **a prime released at a phase swept across the whole circle**, because the interior of
round 1's documented band is where its defect lived and its sweep had no axis that entered
it. That is not a substitute for the bench — §12's negative controls still have to be run
against real hardware — but it means the table is checked rather than asserted.

| Case | Witness line |
|---|---|
| Normal 1-revolution dose | rises one quadrature count after motion (a quarter of a step at 200 PPR; §2.2 gives the spread), falls on the final index crossing at the last commanded step. Width is the true delivery interval. |
| Normal 2–4 revolution dose | same; the pulse latch is set once, so **one** pulse, not one per revolution |
| Rotor never moves at all, and is perfectly still | no quadrature transition and no index edge → the line is forced HIGH at `v = 96` (142 ms) and the fall is blocked from then on → fault at `T_fault` |
| **Rotor jams at the start of a dose and RINGS about the index** | fault — as of fix round 3. This is the case round 2 certified at **100% under-delivery** from ±0.135° of residual motion, and it is the likeliest mechanical failure there is, because the park starts every dose with the rotor *in* the index window. Every swing produces a `Z` edge; round 2 honoured all of them. Now a crossing fewer than 192 commanded steps after the last honoured one is not a revolution mark, and one arriving with `32 ≤ v < 192` during a dose latches the stall. **And as of fix round 4, no exception**: the ring whose crossings land in the honest 192–223 step window — round 3's `P-RING` residual, which no index-*timing* test at any threshold could separate from a revolution — is refused on **direction**. A ring must cross a quadrature count boundary backwards once per cycle, and four flip-flops now watch all four boundaries (from the dose's start since Task 9d Step 8f; until then from the line's rise, which is the dose's first transition, and a first count backwards re-entered late was certified having turned nothing; a rotor already behind the window when the dose starts needs no backward crossing during the dose, and since Task 9d Step 8g NEAR arms the samplers for the one that put it there). Measured over 1152 ring configurations spanning both priming operations, eight rest offsets, amplitudes from 0.2 to 64 quadrature counts and half-periods from 96 to 240 commanded steps: none certified |
| **Rotor delivers the whole dose but gives ground back mid-flight** | fault, if it gives back **one full quadrature count** (0.45° at 200 PPR) while the samplers are armed — a dose running or the witness line HIGH, and no park — including, since Task 9d Step 8f, on the dose's first transition; a smaller retreat faults only when it straddles a count boundary. This is fix round 4's price and it is in the safe direction — a delivered dose refused, loudly, recoverable with one `PRIME`. A rotor that holds sync does not retreat at all: its instantaneous velocity goes negative only when its oscillation's peak speed exceeds the commanded speed, measured at 1.59 full motor steps of amplitude at 100 Hz |
| Rotor stalls mid-dose | the crossings stop; 96 steps later the fall is blocked, 223 steps later the latch sets → fault, at any dose size and any point in the dose |
| **Rotor stalls at exactly 1.000, 2.000 or 3.000 revolutions of a 2–4 revolution dose** | fault. This is the case that parks the rotor exactly where a healthy dose would end — inside the index window, if the zero is aligned — so no test of `Z` alone can distinguish it. The counter can: either the trip lands before the last step, or `v` at the last step is ≥ 96 |
| Cumulative slip, any dose size | a rotor turning slower than commanded takes more than 200 steps per crossing; above 223 the latch sets, and below it the `N`th crossing lands after the step train has stopped, so `v ≥ 96` holds the fall off |
| Rotor loses steps but still crosses the index | if the crossing has not happened when the last step is issued, the fall waits for it — **with a deadline, as of fix round 3.** The counter keeps running on the raw step clock while the line is HIGH, so a rotor that coasts into the window inside the remaining budget still completes (**late, not absent**) and one that arrives after `v` = 223 trips the stall instead. Round 2 waited indefinitely, which is how a rotor that merely wandered into the window later completed a dose it had not delivered |
| Encoder unplugged, dead, or a broken conductor | all three channels are pulled to GND on the board, so no index edge ever arrives → line HIGH at 96 steps → fault. (128 steps, not 96, whenever the counters were last *cleared* rather than *loaded* — at power-on, and, as of fix round 3, after either panel button is pressed. Clearing gives 0000 instead of the preset an index crossing loads, which puts both thresholds 32 steps further off; that is deliberate, because 255 is exactly the allowance a park needs to reach an index at most 200 steps away whatever the previous fault left `v` at. Any crossing loads the preset and the thresholds are 96/223 from then on.) **Without that threshold this case, and a dead drive, would produce no rising edge at all and §2.2 reads a LOW line as "armed, healthy, idle"** — a commanded dose that delivered nothing, recorded as nothing having happened |
| Back-to-back doses at §3.1's sustained maximum | the final crossing of each dose leaves the counter reloaded and there is no step train in the gap to advance it, so each dose starts with no carried-over debt, reads `HOMED`, and is judged on its own evidence |
| **`PRIME` released anywhere on the circle** | the park runs the head on to the next index crossing, so the rotor rests on the index from any release phase and the next dose completes normally. Round 1 faulted forever above `p = 0.48` and, worse, mis-certified by up to 46.5% below it |
| **A dose still in flight when `PRIME`/`PURGE` is pressed** | `HOMED` is cleared while a button is held and is not re-sampled until the next dose start, so the contaminated dose cannot be certified. **Since Step 9p fix round 1 (ruling R-L103) the press ends the dose at once:** `RUN_PERMIT`, and then `PARK_N`, close `ARM_GATE_X` and so `ARM`, which is a term of the dose latch's reset (`DOSE_END_N = DOSE_DONE_CLK · ARM`), so `DOSE_ACTIVE` falls at the press and the remainder is abandoned, never resumed. The button then does what it always does (`PRIME` parks forward to the next index, `PURGE` backwards), and **one `PRIME` recovers**: a `PRIME` press is itself that `PRIME` (its park ends with the stall clear and the gate open, and the supervisor re-announces and arms); after a `PURGE`, the procedure's `PRIME` (consequence 3) clears the stall the `PURGE`'s own park latches at three rests in four. The witness: one dark from the dose's onset, through the closure (`armed=0 why=gate` within 149.5 ms) and the re-arm's frame lead, so a fault, never a dose; `DOSE_PULSE` is LOW when the gate reopens, so the re-armed line is lit. Swept in `tests/test_stall_hold.py`: a press at every step of every preset (`-m slow`; steps 1 to 200N−1, both buttons) ends the dose at the press, 3992 of 3992, and one `PRIME` recovers; the default suite runs the review's ten points, every 50 steps of each preset and six rests and alignments. Until fix round 1 (3a3347d, `DOSE_END_N = DOSE_DONE_CLK · STALL_N`) the press froze the dose, and where the park's crossing did not latch the stall (`PRIME` at 150 or 350 steps, `PURGE` at 50 or 250) the remainder resumed after the park, unrequested and unwitnessed; before Step 9p it always could. **One residual, M-5's mechanism inside the IWDG bound that excludes M-5 (§4.2; firmware plan F-R13b), so the first gate-closure forgery that bound does not exclude:** M-5 needs a gate unread for 103 ms and the IWDG caps that at 77.97 ms; this one forges at 76.3 ms. **Closed in firmware by the owner's "Shorten the watchdog" (2026-12-19; built by ruling R-L104):** `iwdg.c` programs RL 66 at PR = 3, so the gate is unread for at most 74.71 ms, under 76.3 (§12's watchdog rows). As it stood at RL 69: If no supervisor tick reads the gate closed across the closure, `ARM_SW` stays HIGH and the line goes lit at the reopening, ending one dark that began at the dose's onset. Only a `PURGE` pressed 51.5–52.6 steps into a dose's last revolution, with a 76.3–77.97 ms MCU stall laid over its closure (the IWDG resets a longer one: 77.97 ms at the slowest LSI), makes that dark long enough to count, as one dose of `N` with `N − 1` turned (`test_the_purge_residual_*`). A `PRIME`'s park runs forward, so its long-enough darks are doses the head turned whole |
| **A supervisor disarm in the middle of a dose** (Step 9t: a DIP change, float, battery, air, or an MCU reset) | `ARM_SW` falls, `ARM` with it, and `DOSE_END_N` resets the dose latch: **the dose ends there, is never certified and never resumes.** The rotor is left off its index. Stopped 96 steps or more past its last crossing, the stall latches and the box asks for `PRIME` at once; stopped earlier, the box re-arms lit (`armed=1 why=none`), and **the next dose is given whole but not certified**, its watchdog latches the stall, and the box asks for `PRIME`. One `PRIME` recovers in both. **`PRIME` was needed before Step 9t too:** the dose froze with the witness dark, the watchdog latched the stall during the stop, and the box asked **at once**. But it leaned on the watchdog, which does not run before the witness goes dark or while the rotor rests on the index: stopped there, the whole dose, or the turns that were left, ran late at the re-arm. So `U208` pin 6 stays on `ARM` (ruling R-L108; both wirings simulated with queue and watchdog together, `tests/test_stop_whole_box.py`) |
| **A stall in the middle of a dose** (Step 9p; design-review BL-45) | the stall latch sets (the 223 deadline, `EARLY_N` or a direction sampler); `ARM_GATE_X` closes, and `DOSE_END_N` resets the dose latch, so **the dose ends at the stall and its remainder is abandoned**: the head gave what it pumped before the trip (a jam: up to the jam; a dead encoder: at most 223 steps past the last believed crossing), never certified, and nothing later from that dose. The status line reads `armed=0 why=gate` until `PRIME`; one `PRIME` parks and re-arms, and the next dose is certified. Holding the dose instead (the gate alone) is unsafe: the `PRIME`'s park then crosses the index with `DOSE_ACTIVE` HIGH and re-latches the stall, or the remainder resumes unwitnessed; `tests/test_stall_hold.py` keeps that board as the negative control |
| **First dose after a power-on, with no prime** | `HOMED` reads LOW, so it cannot be certified. Fail-safe, self-announcing, one `PRIME` to recover |
| **A park whose index crossing never arrives** (cable out) | the 255-step stall trip clears the park and latches a stall: at most 255 steps (378 ms) more priming, and the fault is reported rather than the head running dry |
| **`PURGE` released anywhere on the circle** | the park runs the head **backwards**, in the purge's own direction, and `DIR` returns forward only when the park ends. Round 2 ran it forward — up to 200 uncounted steps, 50 µL, into the line the operator had just emptied. **And it does not come to rest on the index** (Task 9d Step 8g): the translator finishes the park's last step backwards, so the rotor rests in the window at one rest offset in four and otherwise one to three counts behind it, and, since Task 9d Step 8g, **the stall latches at the park's own last step** there, so the next dose is refused unless a `PRIME` comes first — which, by procedure, it always does, and which clears the stall (operational consequence 3). A dose that creeps in late from there was certified one revolution short until Step 8g, and is refused. **Where it ends in the window, `PRIME` before the next dose is still the certify-direction rule at sub-count size** (NB placement review 1, I2): with `Z`'s lower edge inside the window's count the park can end in that gap, and a creep of a fraction of a count forward into `Z` was certified on every board before GL; GL refuses it, and the `PRIME` removes it too (§6.1's residual, the `PURGE` route; consequence 3). **And since NB (Task 9d Step 8g, ruling R-L43), a `PURGE` whose hold carried the rotor back through the index window usually does not park at all**: it ends with the stall latched and the head where the button was let go — holds 66 / 72 / 78 % and taps 0 / 25 / 75 % of runs at rotor lags of 0 / ¼ / ½ step (consequence 1; since Step 9n fix round 1's input filter, 66 / 69 / 75 % and 0 / 13 / 63 % before it). These are one phase's counts, at zero skew: a crossing on a clock edge goes either way on a board, and both ways are safe. The same `PRIME` recovers it |
| **`PRIME` *tapped* after a dose that faulted** | recovers the box, at any tap length and any delay after the fault. Pressing either button zeroes the watchdog, so the stale HIGH line drops as the button goes down and the park that follows has its full 255-step allowance. Round 2 could strand the box here — a short tap tripped the stall a few steps into the park, aborted it off the index, and left a state in which no dose could complete, which made round 2's own stated mitigation ("the next completed dose clears it") impossible |
| **A dose after a dose that faulted** | cannot be certified until a `PRIME` parks the head: a fault leaves the index-edge latch clear, so `HOMED` reads LOW. Deliberate, fail-safe, and the same one-`PRIME` recovery as every other fault state. **And since Step 9p it does not start** when the fault was a stall: the stall hold (§4.2) closes `ARM` until `PRIME`, so nothing starts, the waiting requests are thrown away (Step 9t) and the status line reads `armed=0`. (Step 9o fix round 5, C-1, found that it started; ruling R-L99 proposed the hold; design-review BL-45.) A fault that latches no stall (GL refusing, a late fall) leaves `ARM` open, as before: the next dose starts, and is refused by `HOMED` |
| Supervisor hung, wrong, or hostile | it has no pin on any net in this chain, and cannot produce, lengthen or shorten the pulse by any means |

**What this still does not certify, stated rather than left to be discovered.** Not volume.
The claim is that the rotor turned `N` revolutions; §5.2's geometry is what converts that
to microlitres, and a collapsed tube or a dry reservoir turns the rotor exactly as well as
juice does. §6.2's air sensor (when fitted; deferred on the first build, which relies on §12's
priming and daily spot check) and §6.3's float switch cover that, and this does not. Nor
does anything here enforce §4.2's rule that the preset is a whole multiple of 200 steps —
that remains the supervisor's check, and below about 96 steps there is no revolution for
the closure above to certify. **And not a rotor turned by hand with the drive off:** every
bound above rests on the rotor being unable to lead the commanded phase, which the motor's
holding current gives and which no gate on the sheet can — **since Step 9e, 50 % of run current
between doses** (HOLD: 0.348 A per phase from about 0.09–0.35 s after a dose's last step —
the monostable's tail, about 80–92 ms typ at 25 °C with the BAT54 (87.5–99.6 ms without it), then the ramp; earlier when warm, down to a ≥ 30 ms tail
at the hot soak, because the damping diode's leakage shortens it, §14, R-L58). The lower holding torque, and the current
drop itself, are between-dose disturbances at the index; they feed the approach-from-above
route (R-L47), and §12's hold-transition row records them. **HOLD is not promised to stay LOW
through a run by its datasheet:** the 74HC123 extends its pulse only on trigger edges at least
its retrigger time apart (Nexperia Rev 10, Table 7 note [3]: ≈ 12.1 ms at 820 kΩ/270 nF),
and STEP comes every 1 ms, so it retriggers in effect about every 12–13 ms. A HOLD-high
excursion mid-dose would be a **performance risk, not a forgery risk**: 50 % current mid-dose
can miss steps, missed steps lose revolutions, and the witness counts revolutions, so it reads
as a short or faulted dose, never as a dose that was not delivered. §12's hold row tests it. Turning the head past the index by
hand between doses sets the index-edge latch and reads as `HOMED` — though fix round 3's
floor **bounds** what that can hide: a shaft moved more than 4% of a revolution off the index
reaches the index too early in the next dose, the crossing is refused, and the dose faults.
Round 2's version of this hole was unbounded; it is now 4%. **A rotor ringing across the
index is no longer on this list** — fix round 4's direction samplers refuse it, because a
ring crosses a quadrature count boundary backwards once per cycle and all four boundaries
are watched. What takes its place is not a blind spot but a price, in the other direction:
**a dose that did deliver is refused if the shaft gives back one quadrature count** (0.45°
at 200 PPR) while the samplers are armed — since Task 9d Step
8f, from the dose's start, and since Task 9d Step 8g also one given back between doses while
NEAR is set — the rotor in the index window, or above it short of channel `B`'s first forward
edge. **A rotor that starts the
dose behind the index window with `HOMED` true is no longer on this list either.** Until Task
9d Step 8g one could get there by settling back between doses, or after a `PURGE` whose last
step the translator finishes in reverse, and then creep in late and be certified one
revolution short. NEAR arms the samplers for the crossing that puts it there. **Except the
sub-count residual** (the closure above): a rest beside a `Z` edge that sits off its `A`/`B`
boundary, with `Z` LOW and no count boundary between it and `Z` — inside the window's count, or
in the upper overlap — left by a settle, by a `PRIME`'s or a `PURGE`'s park alone, or by an
approach from above with NEAR clear, crosses no count boundary and was certified on every board
before GL, one revolution short; G would have closed the routes through `Z` only, and GL,
placed at Step 9n Part 1b, closes all four. **And not a shortfall
of less than one commanded step** (two on a rotor that lags its step) — older than Task 9d
Step 8g, and found by its fix's review. The index park ends on the step in which the rotor
reaches the window, so the rotor rests up to that step past the window's start, and a dose
that stops that many counts short of its `N` revolutions ends in the window and is certified.
Every "0% under-delivery" in this section is 0% to within that: under 0.5% at `N` = 1 on a
rotor that answers its step promptly, under 1% on one that lags it, and those divided by `N`.
Measured at 200 PPR: at a rest 3.5 counts past the window, a dose 3 counts short (0.38%) is
certified and one 4 short is refused; at a lag of three quarters of a step, up to 6 counts short (0.75%) is
certified.

### 6.2 Air-in-line sensor

> **DEFERRED, 2026-12-05 (Jake's decision). The first boards ship without the ABD05.** They
> are built unfitted (§6.4): a printed dummy block holds the tube path, the bypass link is set
> so the box can arm, and the configuration announcement's capability flag is cleared, so
> every session records **revolutions completed**, not *volume delivered* (§2.2.1, §11.2).
> The slot stays as designed so the sensor can drop in later; the preconditions for fitting it
> are listed in §6.4. Work that serves only the sensor stops. The rest of this section
> describes the sensor as it would be fitted, and is kept for that.
>
> Why, from `.superpowers/sdd/2026-09-12-wl-juicer/research-air-in-reward-lines.md`:
> - **No published NHP or rodent reward system senses air.** That includes two peristaltic NHP
>   systems, one of which ran four units for over a year and reported no air-related fault
>   (note §3, §1).
> - **A threshold bubble is about 1 % of a dose.** The ABD05.56's reliable limit is 0.5 µL
>   (Operating Manual Rev 2.1, Table 1, p.9), which is 1 % of a 50 µL dose; the data sheet's
>   0.3 µL family figure is 0.6 %. The field already works with a 7–22 % CV per dose on a
>   peristaltic NHP rig, and accepts ±15 % on spot checks (note §2).
> - **Labs prime 5–10 mL before each session and weigh doses** (note §3, §4). Those are the
>   checks this build adopts instead (§12).
> - **The sensor sits far upstream of the spout.** A bubble shortens the dose during which it
>   leaves the spout, not the one during which it passes the sensor. On a 2–3 m line that is
>   about 20–30 doses later for a 0.8 mm bore (the note's arithmetic, marked as a calculation),
>   and 80–120 doses on §8's 1.6 mm ID line. Marking the right trial would need the firmware to
>   track line volume from sensor to spout.
>
> And from `.superpowers/sdd/2026-09-12-wl-juicer/research-abd05-74hc74.md`, which read
> SONOTEC's ABD05 Operating Manual Rev 2.1 (archived in that folder's `datasheets/`):
> - **Start-up takes about 1.5 s** (OM §8.1, p.33), and ABD-OUT changes level several times
>   during it (OM Table 7, p.16).
> - **For about the first 1 s after every power-on, ABD-IN is a UART receiver and Boot Mode can
>   be entered** from it, in every interface mode (OM §4.4, p.14; §6.2, p.25).
> - **ABD-IN has a 10 kΩ pull-up to the sensor's own +5 V** (data sheet Rev 4.7, p.4), so
>   driving it high while the sensor is unpowered back-powers the sensor.
>
> The per-dose `QUIET` power cycling below was designed before those three facts were known,
> and each of them costs it something. Fitting the sensor now would have meant resolving them
> first, for a measurement the field does without.

Both juice and plain water are used, so the detector must be fluid-independent. **Optical is
disqualified**: with clear water, refraction dominates and a liquid-filled tube passes
*more* light; with opaque juice, absorption dominates and a liquid-filled tube passes
*less*. A fixed threshold calibrated on juice reads a water-filled line as air. Ultrasonic
detection is insensitive to opacity.

**SONOTEC SONOCHECK ABD05**, from its technical data sheet (Rev 4.7L, 2024-01-30):

| | |
|---|---|
| Detects | bubbles > 0.3 µL |
| Supply | +5.0 V ±0.2 V, **max 100 mV ripple**, ≤ 60 mA |
| Output | TTL logic, serial or PWM (configurable) |
| Response | 0.2–2 ms, typ 1 ms |
| Measuring cycle | **200 µs (5 kHz pulse repetition)** |
| Coupling | dry, no gel; tube clips in |
| Fluids | "saline and water"; "low-viscosity fluids which contain **no or only little filler**" |
| EMC | developed against EN 60601-1-2 |
| Cable | fixed 1 m shielded pigtail, 4 poles + shield; **shield is not connected inside the sensor** |

Cyclic self-test and self-adjustment to ambient are built in.

**Part, resolved against the tube already specified in §8.** The ordering table sizes the
sensor by tube OD, and the specified PE delivery line is 1.6 mm ID × 2.4 mm OD:

> **ABD05.56** — rectangular — channel width 1.8 mm — typical tube OD **2.4 mm** — order
> number **200 02 0057**

An exact match, so no sample-and-wait round trip is needed to size it. The order numbers in
that table run irregularly (`.55`→`0056`, `.56`→`0057`), so confirm the number at quote.
Rectangular is the mountable version (§6.4).

**Output polarity is what makes the whole failure story converge** (default Mode 0):

| Condition | ABD-OUT |
|---|---|
| Liquid | **L** |
| Air / bubble | **H** |
| Internal error, from its own cyclic self-test | **H** |

With a pull-up on our side, **absent, disconnected and broken-cable also read H — while
`+5V_ABD` is up**. Every one of those failure modes — including sensor death mid-session and
"never fitted" — lands on the same unsafe state, and the supervisor's arming rule is one
comparison: ABD-OUT must be LOW. Sensor health arrives free on the same wire.

**An unpowered sensor does not read H on this board. It reads L, "liquid".** *(Corrected at
Task 5d fix round 1; this paragraph said "absent, unpowered, disconnected and broken-cable
also read H".)* The pull-up goes to `+5V_ABD`, the same switched rail that feeds the sensor.
Since Task 5d, the `QUIET` gate below really turns that rail off for every dose plus its
~50 ms guard, and then the pull-up has no supply:
- **Absent:** ABD-OUT, and the MCU's input PA3 behind its divider, sit at 0 V. That reads L.
- **Fitted, with the UART TX (PB6 since firmware plan Task 8; PA8 before) idling high:** ABD-IN's stated 10 kΩ pull-up back-powers
  `+5V_ABD` to about 1.0 V, and PA3 sits near 0.5 V, under its 0.99 V VIL. That reads L.
- **If ABD-IN also clamps to the sensor's own supply,** which SONOTEC does not publish, the
  rail sits near 2.7 V and PA3 near 1.4 V. That is undefined: still not a dependable H.

So during every `QUIET` window the board believes "liquid" with no information, the unsafe
direction. Until the supervisor firmware design's goal 7 lands
(`2026-11-07-wl-juicer-supervisor-firmware-design.md`), the supervisor can read "liquid" from
an unpowered sensor. Goal 7 adds a one-way `QUIET` tap so the firmware holds
the last valid reading through the window and blanks the sensor's start-up, and moves this
pull-up to an always-on rail. The pull-up move alone makes an *absent* sensor read H. It does
not guarantee H for a fitted, unpowered one: that needs a measurement on a real ABD05, which
Task 5d's report and review ask Task 16 to make.

*(2026-12-05: goal 7's `QUIET` tap and the pull-up move are deferred with the sensor. Neither
is needed while the bypass link is set, because the supervisor then ignores `ABD_OUT`
altogether. Both are preconditions (a) and (b) for fitting the sensor, §6.4, and the
measurement is (c).)*

**The 5 kHz repetition rate is in the spike band**, and supply-current modulation is the
coupling path. Handled by the **`QUIET` gate**: the sequencer power-gates the sensor off for
the dose window plus a guard. Air sits in a line for seconds, so sampling between trials
catches it equally well.

**This bounds what the witness can claim, and the claim is worded to match.** With the
sensor gated off during delivery, a dose pulse asserts *"the rotor turned a full revolution,
and the line was liquid at the last sample before this dose"* — not that it was liquid
throughout. A bubble arriving mid-dose is caught on the next sample, one dose late. That is
an accepted limit, not an oversight: closing it would mean running a 5 kHz emitter through
the reward-locked window, which is the one thing this design most wants to avoid.

Two documented cautions, neither fatal here:
- *"Any solution which consists of foam will be detected as air."* Agitating the reservoir
  mid-session can produce false air alarms.
- The sensor version is sized to the specific tube, so **tube selection precedes ordering**
  (§8, §10 decision 9).

Fluid is confirmed clear/filtered juice or water, which is inside spec.

### 6.2.1 Power-up state

**The box powers up in FAULT and stays there until it is explicitly armed** — witness HIGH,
`ARM` de-asserted, no dose possible. Arming requires the supervisor to have seen a liquid
line (or the bypass link set, as it is on the first build, §6.4), a reservoir above the float
switch, a valid dose preset (§4.2) and a healthy battery.
Power-up is therefore indistinguishable in the record from any other fault, which is the
intent: a box that has just been switched on has not yet proved anything.

### 6.3 Reservoir float switch

A low-level switch (~€4) so a session can be stopped cleanly before the line runs dry rather
than after. Redundant with the air sensor by design — it warns earlier.

### 6.4 The air sensor as a drop-in

> **DEFERRED, 2026-12-05 (Jake's decision; the reasons are in §6.2's note).** The first build
> is the **unfitted** configuration this section was designed for:
> - **No ABD05.** A printed dummy block of the sensor's footprint holds the delivery tube on the
>   same path and at the same channel height (the mechanical slot, below).
> - **The bypass link is set,** so the supervisor ignores `ABD_OUT` and the box can arm.
> - **The capability flag in the configuration announcement (§2.2.1) is cleared,** so every
>   session's record says its dose count means **revolutions completed**, not *volume
>   delivered* (degraded mode, below; §11.2).
> - **The slot stays as designed and is not removed from the schematic:** J8, U3's LDO with its
>   0.1 % divider, F1, Q3, and the `QUIET` level shift of Tasks 5c and 5d. Fitting the sensor
>   later is still a drop-in, once the preconditions listed after "Degraded mode" are met.
> - **Sensor-only work stops,** in the hardware and the firmware plans alike.
>
> With J8 empty, `ABD_OUT` is not quiet: its pull-up to `+5V_ABD` reads H (air) between doses,
> and `QUIET` takes that rail down for every dose, so it reads L during each one. The bypass is
> what makes that harmless, and the first build's correctness rests on the supervisor
> ignoring `ABD_OUT` completely while the link is set (§12, "The unfitted, bypassed build").

The ABD05 is the largest and least certain line in the budget (§13), and it is the only part
here whose price is unquoted. **It is therefore designed as populate-or-don't**: the board
and chassis are built for it, the box runs without it, and fitting it later requires no
rework and — critically — **no recalibration**.

**Electrical slot.** A 5-way keyed connector matching the fixed pigtail: +5 V (red), GND
(blue), ABD-IN (yellow), ABD-OUT (white), and shield, which we tie to GND at our end because
the datasheet states it is not connected inside the sensor. Three of its requirements are
obligations rather than options:

- *"There is no fuse in the sensor. The maximum current must be rated to 200 mA! The power
  consumption must be limited in MDEV."* → the feed is current-limited (polyfuse or
  current-limited LDO). This is on us; the sensor will not protect itself.
- *"There is no protection against reverse polarity implemented."* → the connector is keyed.
- *"Protect the lines of power supply against overvoltage!"* → TVS on the feed.

Its own filtered LDO, because ±0.2 V with < 100 mV ripple is tight, power-gated by `QUIET`
(§6.2). **ABD-IN routes to the supervisor's UART** — it is the UART receive line in default
Mode 0 — so interface-mode configuration and commanded self-test remain reachable later
without touching the board.

> **Pins, settled at firmware plan Task 8 (2026-12-06)** against ST DS12991 Rev 6 and RM0454
> Rev 5 (`hardware/part-selection.md` §10; every pad in `hardware/mcu/stm32g030c8_pins.json`):
> - **`ABD_IN` is on PB6 (pad 45), USART1_TX on AF0** (Table 14), 5 V-tolerant FT_f. It was
>   on PA8, which has no USART function at all (Table 13). USART1 rather than USART2 keeps it
>   off the MCU boot loader's USART2 pins (PA2/PA3), because ABD-IN is itself a boot-mode UART
>   for about 1 s after each sensor power-on (item (e) below). In the loader PB6 is I2C1_SCL with
>   a pull-up (AN2606 Rev 71 Table 106): precondition (h) below.
> - **`CFG_PULSE_MCU` is on PB12 (pad 24)** since ruling F-R18 (Task 8 review 1, I-1). On PB11 the
>   boot loader's I2C2_SDA pull-up held it HIGH against its 100 kΩ pull-down, so the witness line
>   read "armed, healthy, idle" with no firmware running. Every MCU output whose idle level is
>   load-bearing (`ARM_SW_MCU` PB0, `CFG_PULSE_MCU` PB12, `QUEUE_OVERFLOW_CLR_N_MCU` PB2,
>   `QUIET_SW_MCU` PB1, `PRESET_CLK`/`PRESET_LOAD` PA11/PA12) is on a pad the loader leaves
>   alone; `tests/test_supervisor_sheet.py` enforces it from the pin JSON.
> - **Reserved for later tasks:** `STATUS_TX_MCU` on PA2 (pad 13, USART2_TX); `STEP_TAP_MCU`
>   on PD2 (pad 40, TIM3_ETR, external clock mode 2); `ARM_GATE_TAP_MCU` on PB14 (pad 26);
>   `TUBE_RESET_N` on PB15 (pad 27). `QUIET_TAP_MCU` waits with item (a); since Step 9t its buffer section carries `REQUEST_TAP`, so it would need a buffer of its own.
>   *(All four are placed: Tasks 9 and 10.)*
> - **`TP_BENCH_MCU` is on PD0 (pad 38)** since Step 9j: a debug toggle for the IWDG timing rows (firmware plan Task 13),
>   through 1 kΩ to test point `TP1` (`TP_BENCH`, a red Keystone 5000), with `TP2` (black 5001)
>   on `GND` beside it. PD0 is FT, has no ADC input and no TIM3, TIM14 or USART function (DS12991
>   Rev 6 Table 12 p.33, Table 16 p.37), is an analog input at reset, and is not in AN2606
>   Table 106. No safety output is on port D (`hardware/part-selection.md` §14).
> - **Pads 33 and 34 are PA11 and PA12 at reset** (`PRESET_CLK`, `PRESET_LOAD`); PA9/PA10
>   need `SYSCFG_CFGR1.PA11_RMP`/`PA12_RMP`, which the firmware does not set.
> - The `ABD_OUT` pull-up's rail (item (b)) is unchanged: deferred with the sensor.

> **Amended 2026-11-07, at Task 5c (Option A, Jake's decision) — where that LDO regulates, and
> the ratings it now needs.** "Tight" was never checked against the LDO's own reference: TI's
> VADJ spread (1.174–1.246 V, full range) plus 1 % resistors does not fit ±0.2 V at any ratio,
> and the polyfuse's drop sat outside the loop. Now:
>
> - **U3's divider senses the sensor's feed**, `+5V_ABD` on the polyfuse's load side, through
>   0.1 % E192 thin-film resistors: 3.36 kΩ top and 1.07 kΩ bottom, ≤ 25 ppm/°C, one series.
> - **The 1 µF feed-forward cap stays at U3's own output pin.** The fast loop therefore closes
>   at the pin, as TI's layout guidance wants, and `R_top·C_ff` = 3.4 ms is a soft start.
> - **Fully stacked window:** 4.853–5.190 V at `+5V_ABD`, which U3 regulates at the connector.
>   At the sensor's own pin, the HIGH corner takes no drop and the LOW corner takes 42.0 mV off:
>   **4.811–5.190 V** against 4.80–5.20 V, +11.2 mV and +10.0 mV inside. That figure assumes
>   the build requirement below.
>   - **BUILD REQUIREMENT (Jake's decisions): the ABD05's pigtail is trimmed to ≤ 0.5 m.** Fix
>     round 2 set 0.65 m, which held the floor by only 0.8 mV; fix round 3 tightened it to
>     0.5 m without contacting SONOTEC.
>     - Cut the fixed 1 m pigtail to **≤ 0.5 m**, re-terminate it into J8's mating JST XH
>       5-way housing, and mount the sensor within 0.5 m of J8. Keep the offcut for §12.
>     - The generator's note is at `gen_juicer_sensors.py` `_place_abd05()` and the sensors
>       sheet's NOTE8.
>   - **For the BOM lock (Task 11): J8's crimp may not fit the pigtail.**
>     - JST XH crimp contacts are rated only down to **AWG 30**: DigiKey lists SXH-002T-P0.6 at
>       AWG 26–30 and SXH-001T-P0.6 at AWG 22–28.
>     - If §12's offcut shows a conductor thinner than AWG 30 (Ω/m well above AWG 30's 0.34;
>       AWG 32 reads about 0.54), **the contact/connector choice must change**, and J8's
>       footprint with it.
>     - J8 is unchanged until the pigtail is measured.
>   - **The 42.0 mV:** a 0.5 m pigtail at AWG 32, both conductors, at a 40 °C conductor, plus
>     the mated J8 contacts and board copper, all at 60 mA. At AWG 30 the same trim costs
>     29.1 mV (4.824 V).
>     - **Temperature basis:** lab ambient 25 ± 15 °C, so conductors and resistors run at up to
>       40 °C.
>     - **The gauge is not published.** SONOTEC's "connecting cable approx. Ø3" (Rev 4.7L p.5)
>       bounds only the thick side: a 3 mm 4-core shielded cable is AWG 30–32 **or thinner**.
>     - Untrimmed at AWG 32, the LOW corner misses by 24 mV. At AWG 34, even 0.5 m misses (by
>       9.4 mV; it needs ≤ 0.415 m), so §12 keeps a resistance check on the offcut.
>     - At 0.5 m no E192 pair beats 1.07k / 3.36k, at any bottom from 0.5 to 2 kΩ, and it is
>       already balanced (+11.2 / +10.0 mV).
>   - Layout must run the divider's top as a Kelvin trace to the connector's +5 V pin.
> - **Ratings that are now requirements for the BOM lock (Task 11).** With the polyfuse tripped,
>   or `+5V_ABD` shorted, the loop drives U3's output to ≈ VBAT (8.4 V). Before this change those
>   parts saw ≤ 5.35 V. So:
>   - U3's output capacitors and the feed-forward cap must be **≥ 16 V X7R**;
>   - the polyfuse must have **Vmax ≥ 15 V**, because tripped it now holds ≈ VBAT, not ≈ 5 V.
>     6 V-rated 1206 PPTCs are excluded;
>   - the polyfuse's resistance is covered from 0.6 to 8.5 Ω (Bourns MF-NSMF Rmin…R1max).
> - **Evidence:** `hardware/spice/abd_rail_loop.cir` and `abd_rail_startup.cir`, run by
>   `tests/test_spice_abd_rail.py`. They use a generic LDO calibrated to TI's Figure 34 as
>   measured (a 43–46 mV dip on a 10.6 µs edge), because TI's own model is encrypted.
>   - The signed phase margin is +65.7 to +88.6° across the polyfuse range, C19 4.7–22 µF, and
>     ×0.5–×2 the calibrated crossover. The literal "divider after the fuse" reads −0.7° to
>     −18.3° at its worst: unstable.
>   - *Task 11 fix round 1 (R-L79):* C17 is now 22 µF 25 V X7R in 1210, because TI's 10 µF
>     minimum must hold after DC bias (`hardware/juicer/design-review.md` BL-35). The same
>     benches now read +79.3 to +90.3°, and the literal control −3.8° to −20.9°
>     (`hardware/spice/README.md`).
>   - There is no overshoot at start-up or at any per-dose `QUIET` restart.
> - **Checks, all in §12:**
>   - the pigtail's length at assembly;
>   - the offcut's resistance;
>   - `+5V_ABD` at the sensor connector on every built board, with a meter accurate to ±2 mV
>     or better at 5.2 V; the limits are guard-banded by that.
>
>   The plan rows for Tasks 14/15/16 are pending (written after this change merges).
> - **Open, two faults deep:** with the polyfuse tripped, a short on U3's output would step its
>   ADJ pin to about −8.4 V, past TI's −7 V.

**Mechanical slot**, from the datasheet's own drawings for the rectangular version:

| | |
|---|---|
| Envelope | **35 × 35 × 30 mm** |
| Mounting | **2 × M4 threaded, depth 8**, on a 27 mm diagonal |
| Tube entry | channel on the top face; tube drops in, so tube changes need no unbolting |
| Cable | approx Ø3, exits the bottom face |

The chassis plate carries that footprint whether or not the sensor is bought. **When
unfitted, a printed dummy block of the same footprint holds the delivery tube at the same
channel height and on the same path.** That is the detail that makes this a genuine drop-in
rather than a rebuild: the fluid path is geometrically identical either way, so §9's dose
calibration and the fluid-latency constant behind decision 4 both survive the upgrade
unchanged. Without the dummy block, fitting the sensor would silently move the tube and
invalidate both.

**Degraded mode, stated honestly.** The bypass is a physical link on the board, never a
software setting. With it set:

- A dose pulse means *"the rotor completed a revolution"* — and no longer *"and the line was
  liquid."* For `wl-expcontroller`, the dose count degrades from **volume delivered** to
  **revolutions completed** (§11.2).
- A dry or air-locked delivery line is undetectable. The reservoir float switch (§6.3) is
  the only remaining fluid check, and it sits upstream of the pump, so it cannot see an
  air-locked delivery line at all.
- The capability flag in the configuration announcement (§2.2.1) is cleared, so **the
  degraded semantics are visible in the recorded data**, not merely on a checklist. This is
  the reason §2.2.1 exists at all.

**Preconditions for fitting the ABD05 later** (added 2026-12-05, with the deferral). The
sensor is not fitted to any box, and the bypass link is not removed, until every item below
is done or decided. Each is a known way for a fitted sensor to report "liquid" when it has
no information, or to be disturbed by the board that powers it.

- **(a) The `QUIET` tap and the rule it enforces.** Firmware design goal 7's one-way `QUIET`
  tap into the MCU (`2026-11-07-wl-juicer-supervisor-firmware-design.md`; firmware plan
  Task 9 builds the tap, Task 3 the hold and blanking). **The firmware must not decide ARM
  from `ABD_OUT` while `QUIET` is high**: the sensor is unpowered then, and on this board an
  unpowered sensor reads L, "liquid" (§6.2). It holds the last valid reading through the
  window and blanks the sensor's start-up after it (item (e)).
- **(b) The `ABD_OUT` fail-safe pull-up moves to an always-on `+5V`** (firmware plan Task 8
  Step 5, reading R8). Today it is on the switched `+5V_ABD`, so it has no supply during
  every `QUIET` window. Moved, it makes an **absent** sensor read H at all times. It does not
  by itself make a fitted, unpowered one read H; that is item (c).
- **(c) A bench measurement on a real ABD05**, because SONOTEC publishes neither (research
  note `research-abd05-74hc74.md` §1(c)):
  - what a **fitted, unpowered** sensor's `ABD_OUT` reads at the MCU, with the pull-up on
    `+5V`. ABD-OUT is push-pull (data sheet p.4), and its driver circuit and rail are
    unpublished, so an always-on pull-up into it can back-feed the unpowered sensor through
    the driver's protection; measure that current too;
  - the **back-power through ABD-IN's 10 kΩ pull-up** to the sensor's own +5 V while the
    board drives `ABD_IN` high (PB6's UART TX idles high): the current, and the voltage
    `+5V_ABD` rises to with `Q3` off.
- **(d) A decision on the burst blind spot.** Doses closer together than the `QUIET` guard
  plus the start-up blanking leave **no valid air sample between them**. At the 2.88/s maximum
  (§3.1) a whole burst runs on the sample taken before it began, so the witness claim of
  §6.2 ("liquid at the last sample before this dose") reaches back to before the burst.
  Decide whether to accept that and word the claim to match, to have the supervisor withdraw
  ARM when no valid sample is fresh enough (which refuses doses inside a burst), or to keep
  the sensor powered (item (e)).
- **(e) The manual's start-up and boot window.** SONOTEC's Operating Manual Rev 2.1 gives a
  start-up of about 1.5 s (§8.1, p.33), during which ABD-OUT changes level several times
  (Table 7, p.16), and makes ABD-IN a UART receiver from which Boot Mode can be entered for
  about the first 1 s after every power-on (§4.4, p.14; §6.2, p.25). Per-dose power cycling
  therefore needs **either a blanking of at least 2 s after each `QUIET` release**, with the
  firmware keeping `ABD_IN` idle-high and silent through every boot window, **or a
  continuously powered sensor**, which reopens §6.2's reason for `QUIET` (the 5 kHz emitter
  inside the reward-locked window). The firmware plan's `ABD_STARTUP_BLANK_MS = 1000` was
  set before the manual was found and is below its figure.
- **(f) The pigtail, already recorded:** the 0.5 m trim (Task 5c build requirement, above;
  §12's length row) and J8's JST XH crimp range, AWG 26–30 (above; §12's offcut row). The
  ABD05.56's conductor gauge is still unpublished. SONOTEC's two sibling cables are 0.14 mm²
  (about AWG 26), inside the range, which is suggestive but unverified for this part
  (research note §1(d)).
- **(g) The `QUIET` guard window, re-checked hot.** The guard's 220 nF timer (U17's guard
  unit, ~50 ms) has a BAT54 power-down damping diode (Step 9e review 1, M-3), whose reverse
  leakage shortens the window as the box warms (§14; ruling R-L58). Before the sensor is
  fitted, measure the guard window at the thermal row's hot soak (§12) and confirm it still
  covers what item (d) and the firmware's blanking assume of it.
- **(h) PB6's pull-up in the MCU's boot loader** (Task 8 review 1, M-1; ruling F-R18). On an
  empty flash, and on every reset after the first programming until a power cycle (RM0454
  §2.5), the STM32's system-memory loader makes PB6 (`ABD_IN`) I2C1_SCL in "open-drain
  pull-up mode" (AN2606 Rev 71 Table 106). DS12991 Table 21 note 2: "For operation with
  voltage higher than VDD +0.3 V, the internal pull-up and pull-down resistors must be
  disabled". A powered ABD05's 10 kΩ ABD-IN pull-up to its own +5 V puts PB6 at about
  4.85–5.19 V, so that limit is broken. The 10 kΩ limits the current to about 0.1–0.2 mA, and ARM is
  unaffected. Before fitting, either accept it with that reason, or fit a series resistor in
  `ABD_IN`. Every other USART TX pin has the same loader pull-up (PA2, PA9), so PB6 stays.
  **The same rule binds firmware plan Task 9/14's `ARM_GATE_TAP_MCU` on PB14:** Task 14's
  internal pull-down is not allowed if Task 9's tap can reach PB14 above VDD + 0.3 V. Task 9
  delivers it at 3.3 V levels, or Task 14 uses an external pull-down. **Settled by Task 9
  (2026-12-06):** the tap is a +3V3 SN74LVC3G34 (TI SCES366L) through 1 kΩ, and the buffer's VCC
  is the MCU's own `+3V3`, so PB14 never exceeds VDD and Task 14 uses the internal pull-down.

**Fallback if the quote is unacceptable.** The decision to revisit is decision 8 (ultrasonic
vs. optical), not the rest of the design. An Introtek equivalent (BD8/BD9 or MABS) drops
into the same slot — same 5 V/TTL interface class, same mounting approach. Substituting an
*optical* sensor means accepting detection that works for juice or for water but not
reliably for both, which is the trade decision 8 was made to avoid.

---

## 7. Power, grounding and shielding

### 7.1 What shielding is and is not for here

**Radiated magnetic coupling from the motor is negligible, and aluminium would not stop it
anyway.** A stepper's stray field is a few gauss at 10 mm; at 1.5 m that is (10/1500)³ ≈
3×10⁻⁶ of it, ~0.1 nT. Into a generous 100 cm² cable loop at 1 kHz: dB/dt ≈ 5.6×10⁻⁷ T/s,
giving **~6 nV**. Orders of magnitude under any relevant noise floor. **No mu-metal.**

The real coupling paths are conducted and capacitive, via the two things that leave the box:
the cables and the fluid.

### 7.2 Scheme

> **Step 9o Part B (2026-12-16): the CHASSIS bond and the insulated mount are built** (design-review BL-39
> closed; `hardware/juicer/floorplan.md` §1.2).
>
> - **The bond is a clamped plated hole.** `H5` is a plated slot on `CHASSIS` with a bare 7.1 × 8.3 mm pad
>   on both outer layers. Its washer and screw clamp it from above and its aluminium standoff (Keystone
>   24431, Iridite) from below, through the plate (bare or Class 3 chromate) and its thread-forming screws
>   to the box's posts. `R13`/`C22` stand beside it.
> - **The single point holds.** `CHASSIS` reaches `R13`, `C22` and `H5` only. `H1`–`H4` and `H6` stay
>   unplated with no net. A rule area round `H5` bars vias and pour on every layer, and the design rules
>   bar any other net's track there. So `GND` meets the box only through 1 MΩ ∥ 10 nF.
> - **The insulated mount** is four Keystone 25534 nylon 6/6 standoffs (M4 × 20, UL94V-2) under the box's
>   floor, an M4 × 10 from each end. The bond joins `CHASSIS` to the box; the mount keeps the box off the
>   booth. §12 checks both.
> - **The ports carry no conductor** (Broadcom's plastic ST port), and their nuts clamp the wall only.

> **Step 9o Part A (2026-12-14): no conductor leaves the box on a signal link.**
>
> - **What is removed.** The two coaxes, their 360° entries, the M8 status cable, its braid rule,
>   the ISO7710 and `GND_ISO` all come off. So do this section's isolation boundary through
>   `U6`/`U9`, its net ties, and the ≤ 5 mm tie-track rule.
> - **What replaces them.** Three glass fibers through threaded ST ports (the "T" option) with
>   the standard plastic port: no conductor.
> - **Kept:**
>   - `R13`/`C22` (1 MΩ ∥ 10 nF), the single point between `GND` and `CHASSIS`;
>   - the four battery-entry feedthroughs `FL1`–`FL4`;
>   - the stainless outlet union, bonded to the enclosure;
>   - the booth-wall union in case A;
>   - the motor bond.
> - **New: the box's mount is insulated** (owner, 2026-12-14). It stands on nylon standoffs or a
>   plastic bracket.
> - **The install check (fix round 1, review I-5).** The filled juice line joins the enclosure,
>   through its bonded union, to the booth's bonded wall union: a few MΩ (§8.1). So the check is
>   made **with the line dry or the box's union disconnected, and no animal present**:
>   - **test voltage:** a DMM's resistance range, or an insulation tester at 50–100 V; never 500 V
>     or more, which would run along any wet line to the spout;
>   - **pass:** over range on the DMM's highest range (≥ 40 MΩ; most DMMs stop at 40–60 MΩ), or
>     > 100 MΩ on the insulation tester (re-review 1, m-2);
>   - **control:** with the line filled, the same meter shows the column's few MΩ.
>   Only then is the box the floating, single-reference object this section describes.
> - **Required: a conductor from `CHASSIS` to the enclosure** (design-review BL-39). The BNC shells
>   were its only one. `H1`–`H6` are unplated with no net, so `R13`/`C22` would otherwise bond
>   `GND` to a net that reaches the enclosure only through the feedthroughs' capacitance. Part B
>   fits a plated, bonded mounting hole on `CHASSIS` through its standoff and the plate, or a lug
>   from a `CHASSIS` pad to a wall screw.
> - **New: light.** The witness transmitter is lit while the box is armed and idle. At 820 nm,
>   near-infrared, a directly viewed open fiber end can look faintly red. With the box outside the
>   booth (case A) and every fiber terminated in its receiver, no light enters the booth. **An
>   unplugged fiber end must be capped**, as this section's no-panel-light rule requires.

- **Die-cast aluminium enclosure is the shield.** Both coax shields bonded **360° at the
  point of entry**, so enclosure + braid + `wl-sync` chassis is one continuous shield. Both
  coaxes run the same route, keeping the loop between them small. *(Step 9n Part 2, 2026-12-13: the box
  is the owner's **Multicomp Pro HQ011EMS**, natural finish, 252 × 151 × 95 mm inside, with its own
  shielded lid gasket (design-review BL-14). The BNCs are **Cinch/Vitelec VBM511-1502**: each zinc-alloy
  flange bears on the wall's bare inner face, and its toothed washer and nut clamp the wall from
  outside. The board is notched under each flange (`hardware/juicer/floorplan.md` §2).)*
- **The status cable enters the way the coaxes do (firmware plan Task 10); shield bonded at
  the box only.** A shielded M8 3-pin receptacle (Amphenol LTW M8S-03PMMR-SF8001) whose metal
  shell and nut clamp the wall at the point of entry, so the cable's braid meets the enclosure
  there as each coax's does. At the computer the braid is cut back and insulated, never put on
  the USB-serial adapter's ground, and the cable runs the coaxes' route. Its three cores carry
  only the isolated side of a one-way digital isolator (TI ISO7710DWR): `STATUS_VCC_ISO` (the
  adapter's VCC), `STATUS_TXD_ISO` and `GND_ISO`, which has no DC path to internal 0 V or to
  chassis. So the computer's ground, often mains earth, never reaches the floating box, and
  internal 0 V still meets chassis only through the single point below.
- **Internal circuitry floats relative to the enclosure** — the input optocoupler and the
  isolated output see to that. **The isolation boundary runs through `U6` and `U9`** (both
  TLP291): everything between a BNC's centre pin and its shell — `J4`/`J5`, `FB1`/`FB2`,
  `R17`, `R18`, `R23`, the clamps `D4`/`D5`, the TVSs `TVS1`/`TVS2`, `U6`'s LED, `U9`'s
  phototransistor — is `CHASSIS`-referenced and touches neither `+5V` nor `GND`; `U6`'s
  phototransistor, `R19`, `U7`, `R22`, `U9`'s LED and `U8` are on `GND`. Each loop returns
  at its **own** shell: `RWD_RTN` meets `CHASSIS` only through the net tie `NT1`, `WIT_RTN`
  only through `NT2` (§4.1, §2.2; `tests/test_isolation_boundary.py`). The ties keep each
  return its own net, which is all DRC can hold; that each lands at its own shell is a
  geometric layout rule — each tie's `CHASSIS` pad tracked ≤ 5 mm to its own BNC's shell
  pad, no `CHASSIS` zone on that pad otherwise — checked by `tests/test_placement.py`
  (plan Task 12). *(Until
  Step 9f, 2026-12-06, both optocouplers' cable sides sat on `GND`, so neither isolated
  anything and in a floating box neither loop had a return but the 1 MΩ; ruling R-L60.)* Internal 0 V is referenced to chassis at a single point
  through 1 MΩ ∥ 10 nF: potential defined, no DC loop. **At RF only (Step 9e), also at the
  battery entry** through the four feedthrough capacitors (4 × 10 nF, case to the wall), with
  no DC path. With the single point's 10 nF that is 50 nF, 5× what the single point alone
  gave: an open EMC question (§14).
- **`GND` conductors that still leave the box** (added 2026-12-06, Step 9f review M-5). Since
  R-L60 earthing `GND` no longer changes either BNC loop (`bnc_loops` case E reads as the
  floating case), but it still bonds `GND` to earth around `R13`, which is a second
  `GND`–`CHASSIS` path through the room. So: **nothing stays on `J11` (SWD) during a
  session**, and **`J8`'s and `J9`'s leads are `GND`-referenced** — they must not touch the
  enclosure or earth anywhere along their run.
- **Stainless barb union on the outlet, inside the box, bonded to the enclosure.** This is
  the triboelectric defence. Silicone and soft PVC generate static charge where a roller
  slides over them, which couples into high-impedance measurements at the roller-passage
  frequency; megohms of series fluid resistance barely attenuate a high-impedance current
  source. Draining the fluid column at the box boundary does.
- **Second stainless union at the booth wall, required in mounting case A** (§7.4), bonded to the
  booth shield — the standard treatment for any conductor penetrating a shield, and §8.1's
  corrected figure needs it. It is in the BOM as a mounting item. Its size stays open until the passthrough is known.
- Motor body bonded to the enclosure; motor leads twisted and short. *(Step 9n: the Boxer motor's leads are 300 mm, 26 AWG, and its encoder leads 30 cm, 28 AWG, both supplied: D9032.003 p.2, p.7. The encoder leads are not shielded, so they are dressed along the wall, away from the motor's.)*
- Tube penetrations are ~6 mm holes, far below λ/20 even at 1 GHz. Not leaks.
- **No viewing window** — a permanent hole in the shield, and the air sensor already reports
  what it would show. The lid is **quick-release** instead, so tube changes and inspection
  take seconds.
- **No continuously-lit panel indicator.** `wl-shook`'s design spec (decision 11) forbids any
  panel light source in front of an animal performing visual psychophysics; indicators here
  are momentary-check only. Liveness is carried by the witness line (§2.2), in the data,
  where it is more useful anyway.

### 7.3 Battery entry

**Changed at Step 9e (R-L55, R-L56): there is no charger, no charge jack and no charge interlock
on the box.** Two NP-F L-series 2S packs sit on two SWIT S-7000F plates outside the shield and
are charged off the box. Each pack conductor enters through its own feedthrough capacitor in the
enclosure wall (CTS Tusonix 4400-093LF, 10 nF, 10 A, case bonded to the wall), lands on a JST VH
connector, passes a 3 A MINI blade fuse (Littelfuse 0297003.WXNV, 1000 A interrupting rating at
32 VDC), and is ORed onto the board rail by a linear ideal-diode controller and P-FET per pack
(ADI LTC4414 since Step 9m, ruling R-L75, the LTC4412HV from Step 9e until then; Vishay SiRA01DP
since Step 9g fix round 1, SiR167DP in round 0, SI4435DDY at Step 9e). A pack can be swapped
while the other runs the box.

**Step 9g (ruling R-L63): the power path is hardened against three defects the power-path
verification found** (the bullets below are the Step 9g design, whose controller was the
LTC4412HV; Step 9m's change of controller follows them) (`hardware/spice/power_path.py` re-runs each, BEFORE and AFTER;
`tests/test_power_path.py` checks the topology by role, `tests/test_spice_power_path.py` the
waveforms):

- **Q1 is soft-started.** SW1 used to drive Q1's gate directly, so every switch-on charged
  VBAT's ~88 µF bulk through Q1 at 63–85 A in the verification with the SI4435DDY (57.7 A in
  this bench; ~118 A estimated for a hard-switched SiR167DP), past the SI4435DDY's 50 A IDM. SW1 now reaches
  Q1's gate (`PWR_GATE`) through 100 kΩ, with 100 nF gate-to-source and 10 nF gate-to-drain
  (both 50 V X7R). The 10 nF Miller capacitor sets the ramp: inrush ≈ C_bulk × I_R / C_gd ≈
  88 µF × ~60 µA / 10 nF ≈ 0.5 A plus the load, **1.25 A peak** simulated, VBAT 90 % in 7.3 ms;
  a pack hot-plugged with SW1 already on gives the same 1.25 A through Q1 (the 8.5 A seen in
  the fuse is the 100 nF PACK_x and VCELL caps). VGS(Q1) stays within −8.3 … 0 V, including
  hot-plug, against the SiRA01DP's +16 / −20 V. A pack seated with SW1 OFF leaves Q1 off
  (VGS(Q1) −1.27 V through C29 for microseconds, 70 mA, VBAT +4 mV; review 1, M-8). **Switch-off
  is slow by design: Q1 is off ~20 ms after SW1 leaves ON** (RC through 110 nF), dissipating
  ≤ 6.0 W peak and 11.4 mJ at dose current.
  *(Since 2026-12-12 `SW1` is on the panel and `PWR_SW` has a 100 kΩ pull-up to `VCELL`: off at
  21.6 ms at hold current, 21.2 ms at dose current, and 37.3 ms if the switch's lead is cut while
  running, 6.4 W peak in Q1, junction 72 °C.)*
  Nothing depends on a fast switch-off: SW1 is the operator's power switch, not an interlock (this spec gives it no other job) —
  arming, the witness line and the step inhibit act through the logic (§2.2, §4.3), and the
  supervisor's floor through firmware.
- **The three FETs are the Vishay SiRA01DP** (fix round 1, ruling R-L67; P-ch, −30 V, VGS
  +16 / −20 V, **IDM −150 A at 100 µs**, ≤ 8.2 mΩ at −4.5 V, Ciss 3490 pF, Crss 70 pF,
  PowerPAK SO-8; 75510, S17-1412-Rev. A). A plate short on the supplying pack feeds VBAT's bulk
  backwards through Q1 and that pack's ideal-diode FET until the LTC4412HV turns it off; the
  first microsecond is set by the lead's inductance and the loop resistance. No linear,
  charge-pump-free P-FET controller of the LTC4412's class (tG(OFF) 13/22 µs at 1 nF) bounds
  that peak — 4412hvfs p.8, "Protection": the part "does not protect shorted supplies but can
  isolate other supplies" — while the N-channel controllers fast enough to are excluded by this
  box's no-charge-pump rule (review 1, M-1). Simulated **peak 96.8 A at 10 nH of lead (the
  floor: at 1 nH, 102 A), 70–78 A at 0.1 µH, 58–68 A at 0.2 µH, 30–42 A at 1 µH, 20–32 A at
  2 µH**, above 1 A for 8–65 µs, against IDM 150 A (held to 100 A, 1.5×, down to 10 nH).
  **The margin that governs is the junction, not IDM** (review 1, I-3): in forward regulation
  the LTC4412HV holds the FET only lightly on (VGS −3.4 to −3.7 V at the peak), so it
  saturates — VDS 2–6 V, up to ~230 W for a few microseconds — and Vishay's SOA charts hold
  only for |VGS| at or above the 4.5 V of the RDS(on) specification. Vishay's own thermal RC
  networks, run from the 66 °C interior, put every FET's junction at ≤ 72 °C (held to 125 °C).
  Those networks assume a uniformly heated die. At the peak Q5 conducts below its
  zero-temperature-coefficient point (about −4 V on Vishay's transfer chart), where a hotter
  cell carries more current, so the real hot-spot temperature can exceed the network's figure
  (Step 9g re-review 1, N-1); the margin to 125 °C is what covers it, and §12's plate-short row
  is the check.
  **Why this FET (ruling R-L67 (3); I-4).** The FET's gate charge, not its RDS(on), sets this
  event: the larger the gate charge, the slower the controller turns it off and the further
  VCELL falls, past the LTC4412HV's 2.5 V operating floor. With the SI4435DDY (Ciss 1.35 nF)
  VCELL stayed at 3.2–3.7 V (review 1's run), but its IDM is 50 A; round 0's SiR167DP (Ciss 4.38 nF, Crss
  460 pF) took it to 1.7–2.0 V at the slow corner and, without the GATE junction, latched (§14).
  Simulated against it, with the 1 kΩ gate resistors below (`power_path.py --compare`, 7 lead
  inductances × 3 corners × 2 cases): where VCELL falls furthest, a short on the supplying
  pack, the SiRA01DP holds it highest at every inductance and corner (equal at 2 µH, fast) —
  **2.0–2.7 V at the slow corner** (1.98 V worst, 0.5 µH), 2.8–3.9 V typ, ≥ 4.2 V fast; with
  the packs sharing, every part stays ≥ 3.5 V — and it recovers in every case without the
  junction; a SiR1309DP (Ciss 3.25 nF, but Crss 375 pF), simulated on a
  labelled proxy because Vishay publishes no model for it, fell to 1.6–1.9 V. **No candidate
  keeps VCELL ≥ 2.5 V at the slow corner**, so that ruling criterion is not met; the SiRA01DP
  is the best achievable among the parts with a maker's model, and §14 records the residual.
  The SiRA01DP's own SOA chart draws no 100 µs line, only an IDM-limited region (IDM being the
  100 µs rating) to 30 V; the operating point is inside it, but the chart does not say so for
  this VGS, which is why the junction temperature, not the chart, is the check.
  **ADI's own LTC4412 model (Step 9g round 2, ruling R-L67 (5)).** ADI's encrypted
  `LTC4412.sub` (LTspice only; LTspice 26 in batch mode, `power_path.py --round2`) reproduces
  its data sheet's gate timing (tG(OFF) 13.2 µs, tG(ON) 116 µs at 1 nF; 13 / 110 µs typical,
  4412hvfs p.3) and runs the plate short on this sheet. It confirms the excursion: **on ADI's
  typical part, VCELL falls to 2.27 V (0.5 µH) — below 2.5 V for up to 5.1 µs at 0.1–1 µH,
  2.61 V at 10 nH and 2.97 V at 2 µH** — deeper than the behavioural model's typical corner
  (2.8–3.9 V) and shallower than its slow one (1.98 V). **It recovers in every case** — the
  reverse feed above 1 A for 21–63 µs, then pack B's current back to zero and pack A
  carrying the box — and so does round 0's SiR167DP, which latched on the behavioural slow
  corner (2.07–2.14 V, then recovers). ADI's model holds the GATE pin at ≥ −1 mV (no
  excursion past −0.3 V), the pin sourcing up to 0.71 mA through the 1 kΩ while it does
  (§14). ADI's model is one typical part. A gate-load stand-in for a slow part (extra
  gate-to-source capacitance that stretches the model's tG(OFF) to the data sheet's 22 µs
  maximum) was run too and **moves the figure the wrong way**: it dilutes the Miller current
  that holds the gate on as the shorted pack's drain collapses, so it gives a higher VCELL
  minimum and a lower peak than the typical part (0.5 µH: 2.29 against 2.27 V) and does not
  bound a slow part (review 1, I-2). **What this does not settle:** below 2.5 V the recovery
  is still a model's behaviour that the data sheet does not document, and ADI's model itself
  stops turning the FET off between 1.8 V (it still does, in 38 µs) and 1.5 V (it does not;
  `characterise()`). On the typical part that leaves 2.27 V against ~1.8 V; **at the slow
  corner the only figure is the behavioural model's 1.98 V, ~0.2 V above where ADI's model
  stops** — the margin that decides, and a thin one. §14 keeps the residual. **The LTC4414
  does not go there:** on the same bench ADI's LTC4414 model turns the shorted pack's FET off
  — current below 0.1 A and VGS above −1.5 V, held to the run's end (`turn_off()`, ruling
  R-L74) — 6–37 µs after the short, with VCELL never below 5.70 V up to that point, ≥ 2.7 V
  inside its 3.0 V minimum (4414fc p.2). That holds in **14 of its 18 plate-short runs**:
  all six inductances (10 nH–2 µH) of the typical part, five of the gate-loaded stand-in,
  and three without R15/R16; the 10 nH stand-in and all three sharing runs never found an
  operating point, so they have no result. The runs claim the turn-off only: each stops
  where pack A's controller starts conducting, before the takeover (§14). The data sheet's
  own reason is its turn-off drive: tG(OFF) ≤ 20 µs into 17 nF (4414fc p.3) against the
  LTC4412HV's ≤ 22 µs into 1 nF. The LTC4416 does the same in 14 of its 15 runs (VCELL
  ≥ 5.89 V); the 15th, channels swapped at 0.1 µH, stopped 4 µs after the short, before the
  turn-off, and does not count. Once the shorted pack's input collapses, both alternatives
  run from VCELL: the
  LTC4414 from the higher of its VIN and SENSE (4414fc p.6), the LTC4416's channel from the
  higher of its own input and VS (4416fa p.6; a healthy other pack on V1 does not power
  channel 2). So each needs VCELL above its own minimum — 3.0 V (4414fc p.2), 3.6 V (4416fa
  p.2, "V1, V2 and/or VS") — and the LTC4416 serves both packs from one MSOP-10. §14 states
  the controller change as a recommendation with its costs; it is not made here. **It was made
  at Step 9m (ruling R-L75), below.**
- **A 1 kΩ in series from each LTC4412HV GATE (`PACK_x_GATE`) to its FET's gate
  (`PACK_x_FET_G`)** (R15, R16; fix round 1, R-L67 (2), review 1 I-5). In the plate short the
  FET's gate charge drags the GATE pin below its −0.3 V absolute minimum while VCELL is below
  the controller's range; the 1 kΩ cuts the pin's current about ten times (slow corner,
  0.2 µH: 1.31 → 0.14 mA) and adds no leakage to GND, so IG(SRC) and §12's < 1 mA figure stand.
  It cannot hold the voltage (the pin still reaches −0.6 V), and it lengthens that slow-corner
  feed from 31 to 41 µs and lowers the slow-corner VCELL minimum from 2.26 to 2.15 V (0.2 µH);
  the typ and fast corners, the peak, hot-plug and dose-end do not move (§14 has the table).
  **Kept at Step 9m** with the LTC4414, which does not need it for that reason (below).
- **A surge Schottky, onsemi MBRS540T3G (40 V, 5 A, IFSM 190 A, SMC; MBRS540T3/D Rev. 13),
  from GND (anode) to each fused PACK_x (cathode).** When the ideal-diode FET turns off, the
  lead's current now has a path; at 2 µH PACK_x rang to −14.5 V (past the LTC4412HV's −14 V
  VIN limit) and now stays above **−0.81 V** at every inductance and corner. **A reversed pack
  now opens its fuse** (review 1, M-6): a plate lead wired backwards forward-biases that pack's
  Schottky, ~55 A for a few ms (inside its 190 A IFSM) until the 3 A fuse opens, where before
  the LTC4412HV's reverse-battery immunity made it harmless. Safe, but the first insertion after
  rewiring a plate is a checklist item (§11.3 and §12's hot-swap row).

Part-level detail, stock and price: `hardware/part-selection.md` §12. The new parts are the
power sheet's R14, C29, C30, D2 and D3, and (fix round 1, ruling R-L67) R15 and R16, the 1 kΩ
gate resistors; so later sheets renumber against 4f3ed4a: interface R14–R20 → R17–R23,
C29–C30 → C31–C32, D2–D3 → D4–D5; sequencer R21–R57 → R24–R60, C31–C79 → C33–C81, D4–D6 →
D6–D8; drive R58–R85 → R61–R88, C80–C90 → C82–C92, D7 → D9; sensors R86–R112 → R89–R115,
C91–C101 → C93–C103, D8–D9 → D10–D11. Other prefixes do not move.

**Step 9m (ruling R-L75, the owner, 2026-12-08): U4 and U5 are ADI LTC4414s, in place of the
LTC4412HVs.** Why: on the Step 9g bench a plate short on the supplying pack takes VCELL below the
LTC4412HV's 2.5 V operating range — 2.27 V on ADI's own model, 1.98 V at the behavioural slow
corner — and drags its GATE pin past its −0.3 V absolute minimum, so the event's outcome rested
on what two models do outside the data sheet (§14). ADI's LTC4414 model turns the shorted pack's
FET off with VCELL ≥ 5.70 V and its GATE pin ≥ +3.9 V in every counted run (above; §14). Every
figure here is from ADI's LTC4414 data sheet, `4414fc` (Rev C), the revision DigiKey's listing
links:

- **The part: LTC4414IMS8#TRPBF** (I grade, −40 to 125 °C; MS8, 8-lead MSOP, no exposed pad;
  4414fc p.2). DigiKey 2026-12-08: Active, 6,057 in stock, US$7.57 at 1 (cut tape
  LTC4414IMS8#TRPBFCT-ND); the E grade (LTC4414EMS8#TRPBF, −40 to 85 °C, 4,780) is the
  fallback. PCBWay's turnkey assembly sources it by this MPN.
- **Symbol and footprint are this project's own** (KiCad's library has the LTC4412 but not the
  LTC4414): `wl-juicer:LTC4414` (`hardware/gen/gen_wl_juicer_lib.py`; pins from p.2's MS8
  pinout, 1 STAT, 2 CTL, 3 GND, 4 NC, 5 NC, 6 SENSE, 7 VIN, 8 GATE, electrical types as KiCad
  types the LTC4412's) on `wl-juicer:MSOP-8_3x3mm_P0.65mm_ADI-MS8`
  (`gen_wl_juicer_footprints.py`), drawn from p.12's recommended solder pad layout (LTC DWG
  05-08-1660): pads 0.89 × 0.42 mm at 0.65 mm pitch, 5.23 mm across their outer ends, 3.45 mm
  between their inner ends.
- **Wired as 4414fc's Figure 5, "Dual Battery Load Sharing" (p.11), one per pack:** VIN = the
  fused pack (`PACK_x`), SENSE = `VCELL`, GATE = `PACK_x_GATE`, GND to GND. **CTL is tied to
  GND**, as Figure 5 ties it: low leaves the part in automatic ideal-diode operation, high would
  force the FET off (p.5); its 3.5 µA internal pull-down would hold an open pin low too (p.8),
  but the sheet does not rely on it. **STAT is left open:** an open-drain output (p.5) that sinks
  only in reverse turn-off or with CTL high; Figure 5 pulls it up only to show which pack
  supplies, which nothing on this board reads, and open it draws nothing (IS(OFF) ±1 µA, p.3).
  **Pins 4 and 5 are NC** (p.2; p.5 gives them no function) and carry no-connect flags. The
  100 nF VIN bypass on each `PACK_x` stays (p.5 and p.7: 0.1–10 µF "if needed").
- **R15/R16 (1 kΩ) are kept.** They were fitted because the LTC4412HV's GATE pin was dragged
  below ground; the LTC4414's is not (≥ +3.9 V with them, ≥ +4.3 V without). They stay because
  every LTC4414 run but three has them — 11 of the 14 counted plate shorts, switch-on, hot-plug
  and the 0.26 V dose-end — so they are the circuit the evidence describes; because in forward
  regulation they drop at most 0.5 V (IG(SNK) ≤ 500 µA) or 25 mV (IG(SRC) ≤ 25 µA, p.3)
  against an 8–9 V clamp; and because removing them would renumber every later sheet's
  resistors by −2 (R17 onward, cited across the firmware and the sibling repositories' notes).
  What they cost, from the three runs without them: a higher reverse peak and a longer feed —
  65.2 against 48.7 A and 5.9 against 4.1 µs above 1 A at 0.1 µH, 33.4 against 19.2 A at
  0.5 µH, 13.9 against 7.4 A at 2 µH — all inside the 100 A held for the SiRA01DP, with Q5's
  junction ≤ 68.3 °C from 66 °C either way, and VCELL 5.80 against 5.82 V. **Where they cost
  the most margin is not shown:** at 10 nH, the bench's floor, the kept circuit peaks at
  93.8 A against §12's 100 A fail line (6 % to spare), and no run without them exists at 10 nH
  (review 1, M-5). Taking them out for the lower peak remains open to the owner (§14), and
  **it needs no renumbering:** fitting 0 Ω (or a solder jumper) in the R15/R16 places removes
  their function with every reference designator unchanged; only deleting the parts would
  shift later resistors by −2.
- **Quiescent current: 31 µA typ / 60 µA max per controller in forward regulation at VIN 3.6 V
  (IQFL), 36 / 61 µA at 36 V (IQFH; 4414fc p.2)**, against the LTC4412HV's 11 / 19 µA
  (4412hvfs p.2). Drawn whenever a pack is seated, box ON or OFF: both controllers sit upstream
  of SW1 and Q1 and run from the higher of VIN and SENSE (p.6), so with both packs seated the
  supplying pack carries up to ~0.12 mA for the two, beside each pack's own 211 µA sense string
  (`gen_juicer_sensors.py`). Against the box's 0.93 A worst-case average (§7.4; 0.88 A until Step 9n) it changes no
  runtime figure; a box stored OFF with packs seated loses ~0.33 mA (~8 mAh a day) from the
  supplying pack, so packs come off the box between sessions, as they must for charging anyway.
- **An empty slot reads higher on `packs=`, so the reader's threshold rose to 3.00 V (fix round
  1, review 1 I-1, ruling R-L76).** With a pack absent (or its fuse open), current flows onto
  `PACK_x` from every part that can source it, at its data sheet maximum, with **no credit for
  anything that sinks it** (the MBRS540T3G's reverse leakage only pulls the node lower, but no
  data sheet guarantees a minimum leakage):
  - the controller's VIN pin: ILEAK −10 µA maximum, −1 typ, with SENSE at 28 V (4414fc p.2; no
    full-range bullet, so a 25 °C figure; the LTC4412HV's was −3 µA). p.4's G04 gives the
    typical curve, about −1.3 µA at 25 °C, −1.45 µA at 66 °C and −1.6 µA at 125 °C (review 1,
    M-1): +12 % to 66 °C. **Hot, it is taken as 2 × the 25 °C maximum, 20 µA** — eight times
    the typical curve's growth to 66 °C, and at 28 V against this box's 8.45 V;
  - the FET's drain: IDSS ≤ 1 µA at 25 °C and **15 µA at TJ 70 °C** (Vishay 75510 p.2, both at
    VDS −30 V), and its gate, IGSS ≤ 100 nA (×10 hot, as nothing hotter is published);
  - the MCU's tap pin: Ilkg ±70 nA (DS12991 Table 48). Table 48's footnote gives the whole
    product's pad leakage as 10 µA + n × Ilkg(max); if all 10 µA appeared at PA1/PA7 it would
    add 0.30 V through the tap's 7.5 kΩ (× 4), and the hot case would be 1.85 V, still 1.15 V
    under the threshold (re-review 1, N-3).

  Into the 40 kΩ string that is 11.1 µA → 0.44 V at 25 °C and 36 µA → **1.44 V at the box's
  66 °C interior rating**. The reading adds its own high-side error (the string's tolerance and
  ratio, an assumed 100 ppm/°C TCR, the VREFINT terms at 66 °C from part-selection §10.6, the
  ADC's TUE and noise): **up to ~0.50 V at 25 °C and ~1.55 V at 66 °C on `packs=`**. The
  Step 9m commit said "up to about 0.6 V": it used the SI4435DDY's IDSS (1–5 µA), not the
  SiRA01DP's (review 1, I-1). That put the hot case on the old 1.00 V threshold with no margin.
  **Ruling R-L76 raised the reader's threshold instead: a pack figure below 3.00 V means no
  pack or a blown fuse** — ≥ 1.45 V above the hot worst case, and ≥ 3.0 V below the lowest
  reading of a live pack in operation. **`packs=` is reporting only, so the threshold need hold
  only across the operating range (ruling R-L77)**, whose documented floors are the design's
  empty pack, **6.4 V** (§5; part-selection §6.1), and the supervisor floor, **6.70 V**
  (`VBAT_OFF_MV`, ruling F-R17); a pack at 6.4 V reads ≥ 6.03 V through the low side of the same
  error budget. A pack below those floors is outside operation, and if one ever read below
  3.00 V and was reported as "no pack", nothing would follow from it: ARM follows `vbat`.
  No pack's own protection cut-off is used, as no NP-F vendor publishes one (§5.4). `packs=`
  carries raw volts and nothing on the board compares against the threshold, so it is the
  reader's, published in
  `docs/wl-xcon-interface-note.md`; `tests/test_power_path.py` computes the hot case from
  these maxima and fails at the old 1.00 V. §12's `packs=` row measures it, hot.
- **What the bench could and could not show** (§14). Simulated with ADI's LTC4414 model:
  the plate short's turn-off; switch-on with both packs seated at 8.4 V, which is **symmetric
  sharing at hold** (both controllers regulating, 0.40 A each, GATE ≥ 5.78 V, 30 ms, complete;
  review 1, M-2); hot-plug with SW1 on; and the 0.26 V dose-end (~18 mA back into the lower
  pack for ~3 µs above 10 mA). **Not simulated:** pack A's takeover after a plate short (the
  model stops where pack A's controller starts to conduct); sharing at dose current and with
  the packs unequal (never run); a plate short while sharing (run, the `share_L*` rows from
  7.4 / 7.4 V, and no operating point found); the
  high-into-low hot-plug and the 0.20 V dose-end (no result); and hot removal, which only the
  Step 9g bench ran, with the LTC4412HV. §12 has rows for the takeover and for sharing, on the
  one assembled board, and the hot-swap row covers the rest. Two of these have a structural
  floor: during a takeover pack A's FET body diode conducts whatever its controller does, so
  VCELL's floor is pack A's 6.0 V less the SiRA01DP's VSD (−1.1 V max at −5 A, Vishay 75510
  p.2) and ~0.15 V of fuse and lead, **about 4.75 V**; after a hot removal the remaining pack's
  body diode bounds VCELL the same way (6.9 V less ~1.25 V in the Step 9g case). Both are far
  above the LTC4414's 3.0 V minimum.
- **No reference designator moves.** U4/U5 keep theirs and R15/R16 stay, so no later sheet
  renumbers. The LTC4414's gate clamp is 8–9 V below the higher of VIN and SENSE (p.3), inside
  the SiRA01DP's −20 V VGS; its reverse-battery protection is "limited" (p.1), which no longer
  matters since a reversed pack opens its fuse through the surge Schottky (above).

Datasheet read for Step 9m: ADI LTC4414 `4414fc.pdf` (Rev C;
https://www.analog.com/media/en/technical-documentation/data-sheets/4414fc.pdf, the same file
DigiKey's listing links), with Vishay 75510 (S17-1412-Rev. A) for the SiRA01DP's VSD and IDSS.

Datasheets read for these parts (Step 9e): ADI `4412hvfs.pdf`, analog.com, downloaded
2026-12-06, no revision letter printed (the owner's condition on the LTC4412HV, R-L56 1; its
text is identical to the RS-hosted copy the design pass read; source
https://www.analog.com/media/en/technical-documentation/data-sheets/4412hvfs.pdf, 181,317 bytes,
SHA-256 `369c086c5cd0d751814c68747f4bea5f6d1e9b64840aac6d5ecf9d91ae23ff7c`); Vishay SI4435DDY, document
68841, S09-0863-Rev. C; Littelfuse MINI 297, REV11042021, and Keystone 3568 (the holder); CTS
4400-093LF, CTS's feedthrough catalogue. For the rest of Step 9e: Nexperia 74HC123/74HCT123
product data sheet Rev. 10 (3 December 2015; the hold timer, its retrigger time and the
power-down damping diode); Nexperia BAT54 series product data sheet Rev. 5 (5 October 2012;
the damping diode); Diodes 2N7002 DS11303 Rev 33-2 and 1N4148W DS30086 Rev 32-2 (the hold
switch); Vishay IRF510 91015 Rev D, Boyd's heatsink catalogue (531002B02500G) and Henkel
Bergquist Sil-Pad 900S (TSP 1600S) (the pass-device heatsink, §5).
Since Step 9e added these parts, later sheets' reference designators are renumbered; the main
plan's Step 9e note gives the old-to-new map.

**The packs must have no USB or other port besides the NP-F terminals (owner, R-L56 4). A ported
pack does not qualify** (§12 row 2). The reason is `wl-shook`'s failure, which its interface note
records precisely: a USB cable left plugged in bonds the reference to mains earth the instant it
mates, **even with charging inhibited**, because the interlock cuts charge current, not the
physical connection. It settled for a checklist line and a bright LED, with no electrical
interlock behind them. A port on a seated pack is the same hazard by another route. The port is
inside the pack, upstream of its terminals, so it bypasses neither the box's fuse nor its ideal
diode, but:

- a cable in it ties the box's 0 V (pack − is GND through the feedthrough) to whatever is on
  the other end — a USB charger, and through it possibly mains earth — silently breaking the
  float §7.4 depends on;
- the pack's own charger, a switcher, then sits on the box rail outside the shield, filtered
  only by the 10 nF feedthroughs;
- a charging pack rises toward its own (unpublished) charge voltage and the OR selects it;
- an output port loaded by a phone is another conductor bonded to box 0 V.

The supervisor can see none of these, and whether a seated pack's port stays live is published
by no vendor found (a B&H customer answer, not maker documentation, says one does). So the rule
makes the failure impossible rather than discouraged, as this section's earlier mechanical
interlock did. If the port-less pool ever shrinks to one vendor, the fallback — no cable in any
pack port while seated, a checklist line, and a bench row recording the bond — is weaker, and
must be stated as such.

#### The panel switches: PRIME, PURGE and power (added 2026-12-12, the owner's decision)

All three operator controls are on the panel. Priming comes before every session (§12), and a switch
inside the lid would open the shield every time. `SW4` and `SW5` stay on the board, in parallel, for
the bench. Parts and data-sheet readings: `hardware/part-selection.md` §17.

| Switch | Part | Header | What is on the board |
|---|---|---|---|
| `SW8` PRIME, `SW9` PURGE | momentary, normally open, gold, sealed IP67, plastic body | `J13`, 2 × 2 | per lead: a TPD2E1B06 channel (`D12`) at the header, 470 Ω, then 1 nF on the existing node (`PRIME_RAW`, `PURGE_RAW`). The 10 kΩ pull-ups and the Schmitt inputs are unchanged |
| `SW10` PURGE, one press (Step 9v; the owner, 2026-12-24) | push-button that stays in and comes out at a second press; gold, sealed IP67, plastic case and actuator, **metal bezel** | none of its own: across `SW9`, at `SW9`'s terminals | nothing: the board does not change |
| `SW1` power | SPDT toggle, gold (contact sequence not stated by the maker; harmless either way, the 10 kΩ limits a bridge to 0.85 mA) | `J14`, 1 × 3 | throws to `GND` (ON) and, through 10 kΩ, to `VCELL` (OFF); common to `PWR_SW`, with 100 kΩ to `VCELL` |

- **One-press PURGE (`SW10`).** The hold buttons stay. One press runs the pump backwards until the 120 s limit stops it or a second press lets the button out.
  It is on `PURGE` only: a `PRIME` left alone could pump 20 mL out of the spout.
  - **Wiring:** two short leads from `SW10`'s lugs to `SW9`'s, inside the same sleeve. `J13` still takes one lead a way, so its contacts (one 20–24 AWG wire each) and plug do not change.
  - **How it shows that it is in:** the actuator stands 2.0 mm above the bezel when out and travels 2.5 ± 0.3 mm, so in, it is level with the bezel or just below. Label it "PURGE 2 min: press on, press off".
  - **`PURGE` wins over `PRIME`.** `DIR` follows `PURGE` alone, so with `SW10` in, pressing `PRIME` still runs the pump backwards. Let `SW10` out first.
  - **With firmware older than Step 9u's, or with the MCU dead, nothing stops it** but a second press or the power switch.
- **Keyed.** The two headers have different shells, and neither plug fits the other or any of
  `J1`–`J12`.
- **Insulated from the panel.** The leads are `GND`-referenced, so no contact or lead may touch the
  enclosure: that would bypass the single `GND`–`CHASSIS` bond (§7.2). The push-buttons' bodies are
  plastic. `SW10`'s case is plastic and its bezel and bushing are painted zinc, 1,000 V RMS from the contacts, so a strike on it goes to the wall. The toggle's bushing is metal and bolts to the wall; its contacts are insulated from it
  (1,000 V RMS). Sleeve every lug.
- **Static at the actuator.** A strike on the toggle's lever goes to the wall. A push-button's is a
  plastic actuator, and whatever couples to its leads is clamped by `D12` at `J13`.
- **Pickup.** With the 10 kΩ pull-up the 1 nF makes a 10 µs filter. 20 pF of coupling from an 8.45 V
  motor edge moves the node by 0.17 V.
- **A slow edge, accepted.** The 1 nF makes `PURGE_RAW` release in about 10 µs, against the 500 ns
  the SN74HC74 recommends for an input transition. That node drives `U38`'s asynchronous set. A set
  that chatters as it releases sets a flip-flop that is already set, and the reset input is inactive
  until the rotor parks.

- **Two separate cables.** A lead of one harness touching a lead of the other can turn the box partly on
  with the switch at OFF (the last rows below), and no part on the board prevents it. The build does:
  - `J13`'s leads and `J14`'s leads are two cables, each in its own sleeve from its plug to its
    switches, tied down separately and never bundled together;
  - every switch lug has heat-shrink over it, and `SW1` is not the neighbour of `SW8`, `SW9` or `SW10`;
  - §12's panel-switch row checks every `J13` way against every `J14` way **on every box, before its first
    power-up, and again after any rework of the panel or its harness** (N-11).

**What each single lead fault does** (`tests/test_panel_leads.py` solves the circuit for each):

| Fault | Result |
|---|---|
| Any one of `J13`'s leads cut | that panel button is dead; the pump does not start |
| **PRIME or PURGE lead shorted to `GND`** | **the same as holding the button: the pump runs until the short clears or the box is switched off.** When a PRIME short clears, the head runs on to the index and then parks. At 675 steps/s and 50 µL a revolution that is about 0.17 mL/s. `RUN_PERMIT` and `ARM` are LOW, so `WITNESS_OUT` shows FAULT and no dose is counted |
| **`SW10` left in, stuck in, or pressed by mistake** | the same as a `PURGE` lead shorted to `GND`: backwards for up to 120 s, about 20 mL, away from the animal. It ends a dose in flight, throws away the waiting requests and disarms the box, which then does not get ready until the button is out and `PRIME` has run. **Left in at switch-on, it purges again** |
| A lead between `SW10` and `SW9` cut | `SW10` is dead; the hold button works |
| PRIME shorted to PURGE | nothing while idle; either button then presses both |
| `GND` or `PWR_SW` power lead cut | the box is OFF |
| `VCELL_SW` power lead cut | no effect; the 100 kΩ still turns the box off |
| `PWR_SW` shorted to `GND` | the box is ON and the switch cannot turn it off; unplug the packs |
| `VCELL_SW` shorted to `GND` | 0.85 mA, no fuse opens; switching to OFF leaves the box ON |
| `PWR_SW` shorted to `VCELL_SW` | no effect |
| **`PWR_SW` touching the PRIME or PURGE lead** | switch ON: that button reads as held, and the pump runs. Switch OFF: **the box turns on or partly on** (below); pressing the button then turns it fully on and runs the pump. Unplug the packs |
| **`VCELL_SW` touching the PRIME or PURGE lead** | switch ON: no effect. Switch OFF: as the row above, because the switch joins `VCELL_SW` to `PWR_SW` |
| `GND` of one harness touching the other | none between the two `GND` leads; to a signal lead, the `GND` rows above |
| Any lead touching `CHASSIS` | no current by itself (the bond is 1 MΩ), but `GND` is then bonded to the wall, or a node is pulled towards it through 1 MΩ; find it by the resistance check at build |

**Partly on, calculated** (`test_q1_can_overheat_partly_on`). With the switch at OFF, `PWR_SW` touching an
idle button lead sits between `VCELL` (through about 9.1 kΩ) and that button's 470 Ω and 10 kΩ to
+5 V. At an 8.45 V pack `Q1`'s V_GS is −3.9 V with +5 V down and −1.6 V with it up. Both are past the
−1.0 V end of the SiRA01DP's −1.0 to −2.2 V threshold range, and short of the −4.5 V it is specified at.
If the button's logic input conducts into +5 V the drive is larger, −2.7 V with +5 V up. The result
depends on the pack and on the part: some combinations leave the box simply ON, and others drop several
volts across `Q1`. At the box's average, 0.88 A when this was worked and 0.93 A since Step 9n, that is up to about 4 W in `Q1`. This is a square-law
estimate, not a measurement, and it is high where the sagged rail cannot supply 0.88 A.

**Accepted risk (owner, 2026-12-13).** A stuck button, or a button lead shorted to `GND`, runs the pump
until the box is switched off, and delivers fluid that no dose counts. The witness line reports it at
once. No hardware time limit is added. The control is the daily
checklist (§11.3): watch the line while priming, and check both buttons when the box is switched on.
**Changed by the owner on 2026-12-24:** the supervisor stops a `PRIME` or `PURGE` after **81 000 steps: 120 s, 20.25 mL**, with the motor cut-off (§4.2). The cut-off
is on the board; **the limit is in Step 9u's firmware (§3.1): without it nothing stops them.** The checklist stays: the limit does not act before its time is up, or with the MCU dead.

### 7.4 Battery and runtime

> **Step 9o Part A (2026-12-14): the fiber links add to the draw** (`hardware/part-selection.md`
> §19.3).
>
> | Part | Draw |
> |---|---|
> | Witness LED (`U206`), lit while armed and idle | 62–87 mA |
> | Reward receiver (`U204`) | 6.3–10 mA |
> | Status LED (`U207`) | ~1 % duty |
>
> - **Removed:** `U9`'s LED (~8 mA while armed) and the ISO7710.
> - **Net: about +60 to +90 mA while armed,** roughly +7–10 % on the 0.93 A average. Runtime falls by
>   about 6–9 % on this section's own basis (2 × 6.6 Ah, 80–90 % usable, 0.93 A): from 11.4–12.8 h
>   to about 10.4–12.0 h. Measured by §12's runtime row. (Fix round 1, M-5: part-selection §19.3
>   had used an older 300 mA basis.)
> - **Heat (fix round 1, review I-4).** At VBAT 8.4 V the links add about **0.8 W** inside the box:
>   U1's extra drop ~0.31 W, R213 ~0.33 W, the witness LED ~0.16 W. The LED's junction is then
>   about 78 K above the interior (θJA 490 K/W, AV02-0176EN's 2023 revision); its rating is
>   TA −40 to +85 °C at IF ≤ 100 mA, which the box's interior stays inside. Its ageing at that
>   duty is not published, so §12 measures launch power hot and after burn-in. **Part B (2026-12-16)**
>   gives each transmitter's anode pins a copper zone on F.Cu and B.Cu under its body, 132 mm² a layer
>   (AV02-0176EN p.10 note 2, which gives no figure), with the 43 R (the hotter part, ~0.33 W) off it
>   (floorplan §2.1; `check_anode_copper`). The draw and heat figures above are unchanged by Part B.
> - **The owner chose case A** (outside the booth, at the passthrough) on 2026-12-14. Case B stays
>   the design's harder case.
> - **The insulated mount (Part B):** in case A the box stands at the passthrough on four Keystone 25534
>   nylon standoffs (§7.2). Their holes through the box's floor are placed with the booth's shelf (the
>   owner's).

Two mounting cases must both work, so the harder one sets the design:

- **Case A** — pump outside the booth wall at a facilities-installed passthrough. Motor EMI
  never enters the shielded volume. Preferred.
- **Case B** — pump inside the booth on the wall, ~1.5 m from the animal, 2–3 m of tubing.
  Strictly harder. **Designed to.** Case A then comes free.

Case B is only defensible battery-powered and floating, so that is the design. *(Step 9n Part 2: in the
HQ011EMS the packs and their plates stay outside the box, beyond the feedthrough wall, and the pump stands in
the box's fluid bay beside the board; `hardware/juicer/floorplan.md` §1, §4.)*

Sizing against the stated worst case (session size is highly variable; training and
recording differ):

| | |
|---|---|
| Worst case assumed | 5000 rewards in 4 h, 2 doses each |
| Motor duty | 10 000 × 296.3 ms / 14 400 s = **20.6 %** (13.9 % at 200 ms). 10 000 doses with their gaps take 58 minutes of the 4 hours |
| Hold between doses (Step 9e) | 50 %: 2 × 0.348 A whenever the box is ON and not dosing |
| Average draw | **3.7 Ah per worst-case 4 h session = 0.93 A** (Step 9n; calculated). 0.83 A of it is the motor: 20.6 % at 1.36 A and the rest at 0.696 A. The other 0.09 A is the hold-current pass's (2026-12-06), plus about 6 mA for the Boxer encoder's 14 mA maximum. It was 3.51 Ah, 0.88 A |
| Status-link isolator (firmware plan Task 10) | ISO7710 box side on +3V3, from the pack through the linear LDO at ~7.4 V (SLLSER9E §5.12): **0.5 mA typ / 1.2 mA max idle, 3.7 / 8.9 mW, 0.06 % / 0.14 % of the 0.88 A average draw**, cable attached or not; 0.74 / 1.46 mA (0.08 % / 0.17 %) at the busiest legal traffic, a 208-byte line every 50 ms at 115200 (computed so; on the target the longest line is 228 bytes and lines come at most every 53.4 ms, slightly less traffic, so these figures stay conservative: firmware plan final review, M-1); 2.4 mA (0.27 %) at most with TX stuck LOW. Inside the 0.88 A's rounding; not added to it. The host side is powered by the adapter |
| Packs | **two NP-F L-series 2S packs, port-less (§7.3), any vendor that passes §12's per-brand rows**; no single pack is named |
| Runtime | **2 × C_usable / 0.93 A**: about 11.4–12.8 h at 6.6 Ah packs, about 13.4–15.1 h at 7.8 Ah (80–90 % usable assumed, unmeasured; §12 row 2 measures it per brand). A pack can be swapped while the other runs the box, so the limit is the number of charged packs, not the session. **Note (ruling F-R17):** these figures assumed usable capacity down to the 6.55 V cutoff. The box now stops at 6.70 V, so it runs shorter, by an amount unknown until §12 row 2 logs Ah to 6.70 V per brand (no NP-F discharge curve is published) |

**A box left ON drains both packs**: about 0.7 A of hold (about 5–6 W) flows whenever the power
switch is ON, armed or not, and the supervisor cannot stop it. This is handled by checklist
(§11.3, owner R-L56 7), with no hardware change.

### 7.5 EMC design rules, and where they come from

**Added 2026-09-12 after running this design against the `kicad-happy:emc` rule set** (44 rule
IDs, 18 categories; `references/pcb-emc-rules.md`). The analyzer itself consumes KiCad analyzer
JSON and cannot run before a schematic exists — the plan runs it at schematic and at layout — but
its thresholds are design inputs now rather than an audit later. Every formula below was
re-derived and checked against the reference's own stated verification values before being used.

The rule set is also honest about its ceiling, and that ceiling matters here: it "cannot account
for enclosure effects (shielding, apertures, seams)" and "cannot guarantee compliance". §14
records what that leaves unmeasured.

**Two findings changed the design.**

**1. The H-bridge gate slew rate now has a number, and it is the cheapest dB on this board.**
§5 said only "slew-limit deliberately". The trapezoidal-spectrum envelope (EE-002; Paul, *Intro
to EMC* Ch. 3 §3.2) gives the corner as `f₂ = 1/(π·t_r)`, above which amplitude falls at
−40 dB/decade instead of −20:

| Gate `t_r` | `f₂` | At 30 MHz |
|---|---|---|
| 10 ns | 31.8 MHz | still on the −20 dB/dec slope |
| 1 µs | 318 kHz | ~**39 dB** further down |

**Specify `t_r ≥ 1 µs`.** A 1 µs transition inside a 1 ms step period costs **0.1 %** of the
period and nothing else — there is no efficiency penalty in a linear drive. This is the single
best return in the design.

**2. Common-mode suppression on each BNC, which this design did not have.** IO-001 wants a
ferrite, CM choke or TVS within 25 mm of an external connector, and the rationale is the part
that matters: common-mode current on attached cables dominates radiated emission at 30–300 MHz,
and the quantity involved is microamps.

> **Corrected 2026-09-12 by Task 6, which found this unimplementable as written.** This section
> originally said "add a common-mode choke at each BNC, inboard of the bond" — as though it were
> a board component. **It is not, and a series part on the centre conductor does not do it.**
> Common-mode current on a coax flows on the **outside of the shield**; a bead in series with
> the centre conductor filters *differential* noise and leaves the CM path untouched. Choking it
> requires the centre and shield to pass through a **common** core — which, for a panel BNC whose
> shield lands on the enclosure at the connector, means a **clip-on ferrite on the cable**, not a
> footprint on the PCB.
>
> So: **CM suppression here is an assembly and BOM item — one clip-on ferrite per coax** — and
> the sheet must say so, or a later reader will believe the board does something it cannot. A
> series bead on the centre conductor may still earn its place for differential noise, but it
> must not be labelled as the CM measure. The reference's worked example — 5 µA on a 1 m cable at
100 MHz gives 46.4 dBµV/m at 3 m, which our own evaluation of
`E = µ₀·f·L·I_CM/r` reproduces exactly — is the anchor.

This design's coax runs 2–3 m *through the recording environment*. The 360° shield bond (§7.2)
addresses the shield's continuity, not the common-mode current flowing on it. **Add a
common-mode choke at each BNC**, inboard of the bond. Cheap, and it attacks the dominant
mechanism rather than a secondary one.

**Three things this design already got right, recorded so they are not undone:** series
resistance and clamps at every panel pin (IO-001: at each BNC, series R, a bead, a BAT54 reverse clamp and a
CDSOD323-T08L TVS, both to that BNC's own shell return, R-L60/R-L62; at the status M8, J12, since firmware Task 10 fix round 1 and ruling F-R20, a 1 kΩ
series resistor on TXD, a bidirectional TPD2E1B06 array from TXD and the cable's VCC to `GND_ISO`,
and a BAT54C into the isolator's VCC2, one diode in series against a reversed cable and the
other clamping VCC2 to `GND_ISO`, with VCC2's capacitor 1 µF so a strike on a bare pin cannot
leave it above its 6 V maximum — all on the isolated
side, never to `GND` or `CHASSIS`), no switching regulator in session (SW-001, SW-002, SW-003
have nothing to flag), and a 4-layer stackup (SU-001). The status cable is a third cable leaving
the box, so IO-001's common-mode question — a clip-on ferrite, as each coax has — applies to it
too; it is the same open assembly item.

**Rules that become placement constraints at layout:**

| Rule | Constraint | Why it applies here |
|---|---|---|
| CK-001/002/003 | Step clock on an **outer layer over unbroken `GND`** (CK-001 amended 2026-12-12, ruling R-L80: both inner layers are `GND` planes 0.19 mm from the outer ones, and an inner-layer clock would cut one; it read "an inner layer"), net **< 100 mm**, and **≥ 10 mm from either BNC** | §4.2's crystal + 74HC4060 chain is a clock. This design treated it purely as timing and never as an emitter |
| ES-001 | Each BNC's clamp and TVS (`D4`+`TVS1` at `J4`, `D5`+`TVS2` at `J5`), the sensor-rail TVS and the status link's TPD2E1B06 (at `J12`) **within 10 mm** of the connector it protects | 8 kV IEC 61000-4-2 is 37.5 GA/s; each nH of path inductance is ~37.5 V of overshoot |
| ES-002 | **BNC clamps and TVSs (amended 2026-12-06, Step 9f):** each anode reaches **its own BNC's shell** through its return net (`RWD_RTN`/`WIT_RTN`) and that loop's net tie, short and wide — **no `GND` via at these parts**. The sensor-rail TVS keeps **≥ 2 ground vias within 3 mm** of its ground pad; the status link's TPD2E1B06 takes its vias to the `GND_ISO` island (ISO-KO), never to `GND` or `CHASSIS` | Two parallel paths halve the inductance; a `GND` via on a BNC clamp would put the strike — and the loop — back on the internal 0 V that R-L60 took them off |
| ISO-KO | **Status-isolator keep-out:** no copper on any layer between the isolator's pin rows; the `GND_ISO` island (the isolator's side 2, its VCC2 capacitor, the BAT54C, the TPD2E1B06, the TXD series resistor, J12 pads 1–3) **≥ 8 mm** from side-1 copper, inner planes cut back under it. (the TPD2E1B06's ES-002 vias go to the `GND_ISO` island, not to a plane) | SLLSER9E §5.6: CLR and CPG 8 mm for DW. The DC isolation and the ≈ 0.4 pF CIO hold on the board only if nothing bridges under the isolator; a GND plane under the island adds tens of pF (2 cm² over 0.2 mm of prepreg ≈ 39 pF) from the computer's earth to the box's 0 V |
| VS-001 | Stitching-via pitch **≤ 12 mm** | λ/20 at the lowest cavity mode of a ~120 × 100 mm board (EE-001: `f₁₀ ≈ 596 MHz`, `f₀₁ ≈ 715 MHz`) |
| BE-002 | Ground pour within 2 mm of **≥ 90 %** of the board perimeter — **`CHASSIS` pour along the panel edge and around the BNCs, `GND` elsewhere** (amended 2026-12-06, Step 9f) | Edge radiation from the plane pair |
| BE-003 | Tighter stitching within a 10 mm radius of both BNCs — **`CHASSIS`-only stitching there** (amended 2026-12-06, Step 9f). The cable-side region (each BNC → `FB` → `R` → clamp/TVS → `U6`/`U9`'s cable-side pins) is referenced to a **`CHASSIS` island on every plane layer**, with `GND` pulled back behind `U6`/`U9`'s copper gap; no `GND` plane under the cable side | External connectors. A solid inner `GND` plane under the cable side would couple the two sides at RF across the gap under the optocouplers, which the boundary (§7.2) exists to prevent |
| TH-001 | Bulk MLCC on `VBAT` rated **≥ 25 V**, or polymer bulk with C0G for HF | `VBAT` runs 6.4–8.4 V; a 16 V X7R at 8.4 V loses most of its capacitance, moving its SRF and opening a hole in the PDN — under a 200 ms, ~1.3 A pulsed load |
| TH-002 | **No ferrite within 10 mm** of the linear pass devices | Since Step 9e they dissipate continuously: 2.2 W each at the 50 % hold and up to 2.9 W each with VREF stuck at full (§5); ferrite permeability falls 30–50 % when hot, so the sensor-rail filter would quietly stop filtering |
| PD-001/003 | Close the PDN target at the drive's load point, not at the LDO | The dose is a ~1.3 A step; `Z_target = V × 5 % / (0.5 × I_transient)` |

**Two rules will fire and should not be "fixed":**

- **GP-005 (multiple ground domains)** — `GND` and `CHASSIS` are deliberately separate, bonded at
  exactly one point through 1 MΩ ∥ 10 nF (§7.2). A second bond is the defect; the finding is not.
  Since Step 9f it will also fire on `RWD_RTN` and `WIT_RTN`, each a domain of its own joined
  to `CHASSIS` only by its net tie at its own shell (§7.2) — also deliberate.
- **SW-001 (switching harmonics)** — since Step 9e there is **no switcher in the box at all**:
  the charger is off the box, and the ideal-diode controllers are linear (§5, §7.3). The one
  switcher that could reach the rail is a ported pack's own charger, which §7.3 excludes by
  requiring port-less packs.

**One tension between two of this design's own decisions, named rather than left implicit.**
Decision 12 chose a **quick-release lid** for serviceability. SH-001 treats an enclosure seam as
a slot antenna at `f = c/2L`: a 150 mm unbroken seam resonates at 1 GHz, a 250 mm one at 600 MHz
— the latter sitting on top of this board's own cavity modes. A quick-release lid buys
serviceability by giving up seam continuity. **Restore it with a conductive gasket** (fingerstock
or conductive elastomer, ~€15). The BNC and tube apertures themselves are not the problem —
9.5 mm and 6 mm slots resonate at 15.8 GHz and 25 GHz, far above anything this board produces.
*(Step 9n Part 2: the HQ011EMS comes with a shielded gasket in its lid groove, and that is the seal; the
Parker line is gone, and §12 measures lid-to-base resistance (design-review BL-14). The BNC cut-out is
12.8 mm with flats 11.2 apart: a 12.8 mm slot is above 10 GHz.)*

---

## 8. Fluid path and mechanics

```
[1 L vented bottle] → inlet → [PERISTALTIC HEAD] → [SONOCHECK] → [SS union ⏚] ─│enclosure│─→ 2–3 m PE line → spout (steel since 2026-12-25; below)
   0.2 µm hydrophobic            1.0 mm ID          1.6 × 2.4 mm    bonded          (case A: 2nd SS union ⏚ at booth wall)
      vent filter                Innovaprene
```

- **`PURGE` pushes the line's fluid into the bottle, and then air.** The 2.5 m line holds 5.0 mL and is empty after about 30 s. The one-press button (`SW10`, §7.3) goes on
  to 120 s: 20.25 mL in all, so about 15 mL of air *(calculated)*. The cap's vent must be fitted and dry, or the bottle's pressure rises. Air that leaves the inlet tube under
  the surface may foam juice: press the button again once the line is empty. If used juice should not go back, put the inlet tube in a waste cup.
  The pump tube runs dry for about 90 s. **Boxer's sheet (D9032.003) gives no limit on dry running,** only a dry suction height of 9.0 m; the wear is not known.
- **The reservoir must be vented.** A sealed bottle pulls vacuum, and the pump then
  cavitates or draws air past the tube — reintroducing the original failure by another
  route. A 0.2 µm hydrophobic filter vents without contaminating.
- **Pump: Boxer 9QX, 9802.740**, four rollers, with its own motor and encoder (D9032.003; the owner's choice,
  2026-12-13). Boxer gives 50 µL a revolution with the 1.0 mm tube. Seen from the front and
  turning anticlockwise, the inlet is on the right. *(Step 9n Part 2: it stands in the HQ011EMS's fluid bay,
  left of the board, on the mounting plate, with 12.5 mm each side of its head for the tube's bends; the
  flip-top opens only with the lid off. The outlet union is in the panel wall in the same bay.
  `hardware/juicer/floorplan.md` §4 and §8; every figure there that comes from the box's walls is
  the manufacturer's drawing's, and the design works at its tolerances (Step 9q, ruling R-L107).)*
- **Pump tube: Innovaprene P60, 1.0 mm ID, 1.0 mm wall** (Boxer 81010.601, 1 m), or **Pharm-a-line**
  (9000.535) if it wears faster than is convenient. It is the only consumable. **Boxer says: "These peristaltic pumps
  are not suitable for in-vivo applications"** (D9032.001 p.5, the 9QX stepper's earlier sheet; also D9031.001
  p.6 and D29012.001 p.7; not in D9032.003 r24). **The owner accepts food-contact tube for this use
  (2026-12-13):** the box delivers drinking juice to the animal's mouth, and nothing is implanted or infused.
  *(Until Step 9n this line named Pharmed BPT.)*
- **Delivery line: PE, 1.6 mm ID × 2.4 mm OD.** Three constraints converge here. (1) The
  SONOCHECK datasheet requires a flexible, smooth-walled tube with wall thickness 10–20 % of
  OD; 0.4/2.4 = 17 %, and PE is on its accepted-materials list. (2) PE is far less compliant
  than silicone, which is what keeps fluid-onset lag small. (3) 1.6 mm ID holds a 2.5 m run
  to **5.0 mL** of standing fluid rather than 17.7 mL at 3 mm ID — less biofilm, faster
  flush. It is also the bore used for the column-resistance figures in §8.1.
- **Spout: stainless steel. Replaces the plastic spout, 2026-12-25.** The owner decided, as wl-xspectator's session
  reports: "2, but this needs to be stainless steel, monkeys break plastic". wl-xspectator designs the spout, its
  holder and the breath sensor's mount as one piece; this project checks it against the pump and weighs the dose
  again (wl-xspectator, `docs/decisions.md`, 2026-12-25, at commit 92cb709).
  - **What this line said until then, and why it still matters:** "Plastic spout (PEEK or PP), not stainless. With no
    lick sensing, a metal spout would be a floating conductor in the animal's mouth for no benefit. A plastic spout
    leaves the bonded union at the box as the fluid column's only drain, which is where it should be." The benefit is
    now that the animal can't break it. **The rest of the reason stands: floating metal at the mouth can bring noise
    into the recordings.**
  - **Our proposal, not decided by the owner:** 316L; insulated from the holder and from everything else, also when wet,
    and tied to nothing; no insulating piece in the juice line; bore at least 2 mm. wl-xspectator has accepted this for
    its design, as its session reports.
  - **To be measured before any animal:** the noise with a dummy in place of the animal; the dose, weighed with the
    finished piece; the insulation, dry and wet.
  - **Electrical safety is judged by a qualified person, not here.** A point of its own for that person: the grounded
    union at the booth wall. With juice in the line there is a path from the animal's mouth to earth through it (§8.1),
    whatever the spout is made of. The finished piece goes to the owner; it is a welfare point.
- **PRIME and PURGE** are momentary panel switches (`SW8`, `SW9` on `J13`; §7.3), with a second `PURGE` button that stays in (`SW10`), running the head continuously forward and
  reverse. **While priming or purging, the witness line is held in the FAULT state**, so the
  record shows "not armed" rather than a flood of phantom doses. Prime and purge can never
  contaminate the welfare count. **Each ends with the index park of §6.1, and as of Task 9c
  fix round 3 that park runs in the direction of the operation that requested it.** Round 2
  derived `DIR` from the button alone, so releasing `PURGE` returned the head to the *dose*
  direction while the park was still running it — up to 200 uncounted commanded steps,
  **50 µL forward into the line the operator had just deliberately emptied**, which made the
  sentence above false in the one direction that matters.
- **Bubbles become a logged event — only when the air sensor is fitted.** Positive
  displacement pushes a bubble through rather than stalling on it, but a dose delivered while
  a bubble passes is short. The air sensor catches exactly that: supervisor de-asserts `ARM`,
  witness goes to FAULT, affected trials are identifiable afterwards. *(2026-12-05: the sensor
  is deferred, §6.2. The first build relies on priming at session start and a daily
  gravimetric spot check instead, §12.)*

### 8.1 The fluid column as a conductor

> **Step 9o Part A (2026-12-14), case A.**
>
> - **The box is outside the booth** (owner, 2026-12-14), and its links are fiber. The fluid
>   column is now the **only** conductor between the box and the booth.
> - **The juice union at the box stays bonded to the enclosure,** and the booth-wall union stays
>   required.
> - **The box's own mount is insulated** (§7.2). So the enclosure is not earthed through its
>   mounting. Charge drained at the union goes to the enclosure and from there to the box's
>   1 MΩ reference **once the `CHASSIS` conductor (BL-39) is fitted**; until then it reaches
>   `GND` only through the feedthroughs' capacitance. It goes not to the room: the insulated
>   mount removes any second earth path (fix round 1, review I-5).
> - **Is the enclosure also bonded to the booth shield** (a single, deliberate bond)? **No** (the controller's ruling R-L95). It would undo the insulated mount, the one
>   thing that keeps the box from a second earth path.

Fruit juice measures 1.3–6.3 mS/cm (Palaniappan & Sastry 1991, *J Food Process Eng* 14(4);
conductivity *falls* with solids content, so diluted juice sits at the high end). For a
column, R = L/(σA), at σ = 0.3 S/m:

| Bore | Resistance |
|---|---|
| 1.6 mm ID | **~1.7 MΩ/m** |
| 0.8 mm ID | **~6.6 MΩ/m** |
| 2.0 mm ID, the least for the fast pump's line and spout *(added 2026-12-25)* | **~1.1 MΩ/m** (0.5 to 2.4 over the 1.3–6.3 mS/cm above) |

A 3 m run is therefore a ~5 MΩ series resistor, not a short. 100 mV of common mode at the
far end drives ~20 nA through it.

**What that does at the electrode (corrected at Step 9n; this section was wrong by a factor of 1000).** It said
"~1 µV across a 50 kΩ electrode — tolerable". 20 nA × 50 kΩ is **1 mV**. That is also an upper bound and not an
estimate, because not all of the current passes through the recording electrode: it divides
between every path from the animal to ground, and the reference, the head post and the chair carry most of it.
How it divides is unknown here. A thousandth of it through the electrode would still be 1 µV. So the column's
resistance is **not** enough on its own, and the current must be taken to ground before it reaches the animal:

- the union at the box (§7.2) does that for anything that comes from the box;
- **in case A the line then runs outside the booth, so the grounded union at the booth wall is required**,
  not optional. It is in the BOM as a mounting item.

§12's noise-floor row is the measurement. What resistance does **not** fix is triboelectric charge injection, which is
why §7.2 terminates the column at the shield boundary rather than relying on its resistance.

---

## 9. Calibration and maintenance

**Volume = dose count × µL/dose.**

- **Procedure:** gravimetric. Run 100 doses into a tared vessel, weigh, divide. Minutes.
- **Record:** µL/dose, date, fluid, tube batch, DIP settings. Into the session snapshot, as
  `wl-expcontroller` S6 §4 already requires of pump calibration identity.
- **Per fluid.** Water and juice differ; dose depends on viscosity and back-pressure.
- **Schedule driven by use, not calendar.** Peristaltic tube fatigues and the dose creeps
  down. The supervisor counts **total revolutions since tube change**, giving an objective
  recalibrate/replace trigger.
- **Cleaning:** the path is flushable end to end by running cleaning solution through it.
  Tube is replaceable. Documented daily flush.
- **Battery reading against a meter, at each tube change** (Task 8 review 1, I-2; ruling F-R18).
  With the box on and resting, compare the status line's `vbat=` against a meter on VBAT. Log
  both, with the date and the box's powered hours. The 6.70 V cutoff's budget
  (`hardware/part-selection.md` §10.6) assumes VREFINT's long-term drift for the first 1000
  powered hours only (DS12991 Table 24; ST publishes nothing beyond that), and the string's life
  drift is unbudgeted. This check measures that drift instead of assuming it. A reading HIGH by
  more than O-1's 141 mV line (firmware plan Task 16) takes the box out of service. That line is
  conservative here: it also reserves the 6.7 mV long-term term, which this check now measures.
  A drift that the check shows eating into that term goes to the owner, with `VBAT_OFF_MV`. The tube-change trigger is the revolution count above, so the
  check follows use.
- **The session start, and a stall** (Step 9p; the stall hold, §4.2). Every session starts with a
  `PRIME` (as before), and **a box that reads `armed=0` before it is a box whose stall latch came up
  set: the `PRIME` clears it.** A `PURGE` alone does not, so after a `PURGE` the `PRIME` is still
  required (P-PRIME-AFTER-PURGE, §6.1). **A jam or a dead encoder disarms the box** (`armed=0`, the
  witness dark): clear the cause, then `PRIME`. **The rewards that were waiting, and any earned while the box is
  stopped, are thrown away and never given (Step 9t): staff make them up by hand.** So nothing is left
  from one animal's session for the next, provided the box is stopped between them (a `PRIME` does it).
  **A `PRIME` or `PURGE` pressed
  during a dose ends that dose at the press** (and since Step 9t so does every other stop), and the rest of it is never given (ruling R-L103,
  §6.1): after a `PRIME` press the box re-arms by itself once the park ends; after a `PURGE`, the
  `PRIME` that always follows it re-arms it. The
  status line reads `why=stall` for a jam or a dead encoder and `why=gate` for a button and its park (Step 9u; a stall found inside a button's own motion
  still reads `gate`).
- **`why=limit`: the box has given, or tried to give, a dose nobody asked for** (Step 9u, §3.1). It is a hardware fault. Switch the box off **for at least 10 s** (a quick flick may not clear the stop), take the
  animal's spout away, and do not use the box until it has been repaired. Switching it on again gives it another try, not a repair.
  *(For the owner to confirm: design-review, "Changes since sign-off, Step 9p".)*
- **The one-press PURGE at the end of a session** (`SW10`, Step 9v; the owner, 2026-12-24). Take the spout away from the animal first: a purge sucks at it.
  Press the button; it stays in. The line is empty after about 30 s: press again to stop, or leave it, and the box stops the pump at 120 s.
  **Then press it again so that it comes out.** Left in, the box does not get ready, and it purges again at the next switch-on. After any `PURGE`, one `PRIME` before the next session, with the button out.
  - **`why=prime` in the status line then means that the 120 s limit has stopped the pump. After the one-press purge that is normal, not a fault:** let the button out. It is a fault only if
    both panel buttons are up, `SW10` is out and nobody holds a bench button: then a button or its lead is stuck, and the box goes out of use.
- **Doses held when a session ends: no longer possible on this board** (Step 9t). Step 9r's rule was: if a
  session ends with the box disarmed, switch it off for at least 10 s before the next `PRIME`, or the held
  doses are given in the next session (the owner, 2026-12-23, as wl-xcon relayed it: "Clear by off/on, with
  a warning"). The owner's later answer the same day, "Throw them away when stopped", removes the cause: every stop
  empties the queue (§3.1), so nothing is held and no off/on is needed. One fault brings it back unseen,
  `QUEUE_CLR` stuck LOW (design-review BL-46), so §12's check on every new board sends a request to a
  stopped box. `docs/fiber-interface-draft.md` §6 still gives Step 9r's rule and the host's three-part check,
  until its next round.
- **Port nuts' torque stripes, at each tube change** (Step 9o Part B; ruling R-L97). Each of the three ST
  port nuts carries a paint stripe across nut, thread and wall. Look at all three; a broken stripe means
  the nut has turned: re-torque to ≤ 0.8 N·m, re-mark, and log it with the date. No thread retainer and no
  adhesive on the ports (§12).
- **The CHASSIS bond and the insulated mount, at each tube change** (Step 9o Part B, review 1 m-4; §12's
  rows). With the lid off, beside the stripes: `H5`'s pad to a bare spot on the box, **< 0.5 Ω** (a loose H5
  screw or a corroded washer opens the only path from `CHASSIS` to the box); and the box to the booth's
  shelf, **over range** (a dropped tool or a bent M4 tip can bridge a Keystone 25534). Log both readings with
  the date; either failing takes the box out of service until it is fixed and re-read.

---

## 10. Decisions register

| # | Decision | Rationale |
|---|---|---|
| 1 | Peristaltic, positive displacement | Bubble immunity and no wetted valve — the two stated failures of the Crist system |
| 2 | Fixed metered dose per edge; volume is doses | A peristaltic pump's mL-per-ms is non-linear at short pulses; honouring "volume is time" would silently corrupt welfare accounting (§3) |
| 3 | Larger reward = burst of N pulses | Makes delivered volume a count rather than an estimate; `wl-sync` already records every edge |
| 4 | ±1 ms binds the **witness**, not fluid arrival | Fluid-arrival jitter is dominated by tubing compliance and priming; a fixed latency is harmless, unmeasured jitter is not. Same reasoning as `wl-shook`'s pedestal |
| 5 | Hardware-timed dose; MCU can only inhibit | Welfare property by construction, not by code review |
| 6 | Linear motor drive, no switching regulator anywhere | Recording spans Neuropixels, Intan, EEG and ECoG; 7–14 % duty makes linear drive affordable (§5) |
| 7 | Battery, floating, die-cast aluminium enclosure | Mounting case B (inside the booth, 1.5 m from the animal) is only defensible this way, and it makes case A free |
| 8 | Ultrasonic air sensor, not optical | Optical inverts sign between clear water and opaque juice; both are used (§6.2) |
| 9 | Tube selection precedes sensor ordering | The sensor version is sized to the specific tube. **Resolved:** §8's 2.4 mm OD tube selects ABD05.56 |
| 14 | Air sensor is a populate-or-don't drop-in | It is the only unquoted part and the largest cost risk; the slot costs a connector, an LDO and a chassis footprint. A printed dummy block keeps the fluid path identical so fitting it later needs no recalibration (§6.4). **2026-12-05 (Jake): deferred.** The first boards ship unfitted, with the bypass set; the slot stays; fitting waits on §6.4's preconditions (§6.2 gives the reasons) |
| 17 | Current loop dominant-pole compensated: R_fb 10k, C_c 220 pF, R_gate 100R | SPICE says the uncompensated topology in SS5 oscillates at ~209 kHz with an ordinary op-amp (PM -33 deg). Compensated it runs 12.4 kHz / 68 deg, settling 242 us inside a 1 ms step, and is insensitive to battery state (SS5.3) |
| 16 | Gate slew-limited to >= 1 us; CM choke at each BNC; conductive lid gasket | From the kicad-happy:emc rule set (SS7.5). The slew figure is ~39 dB at 30 MHz for 0.1% of the step period; the CM choke attacks the dominant radiated mechanism, which the shield bond alone does not; the gasket pays back what decision 12's quick-release lid gave up |
| 15 | Box announces its own configuration on the witness line | Delivered volume and `T_fault` both depend on numbers that otherwise reach the session snapshot only via a human reading DIP switches. Opposite polarity, baseline, width and arm state from dose pulses, and a hardware multiplexer means the supervisor still cannot forge a dose while armed (§2.2.1, §4.3). While disarmed, the decoder's minimum dose width refuses a forged HIGH only when it is shorter than `min_dose`, no HIGH before the record's first LOW longer than 35 ms counts, and nor does a HIGH broken by short LOWs (§2.2; corrected 2026-11-07, Task 9e item 1 and its fix rounds 1-3) |
| 10 | Three-state witness on one line, idle LOW | `wl-sync` has one spare front-panel port, so witness and fault must share it. Idle-LOW keeps dose pulses active-HIGH per house convention and lets a bias pull-up — **which §2.3 asks `wl-sync` to add**, because its inbound channels have none — make a dead or unplugged box read as FAULT. Corrected 2026-09-12: this spec originally claimed such pull-ups already existed |
| 11 | Mechanical charge interlock, not a checklist line — **superseded at Step 9e** by no charger on the box and port-less packs only (§7.3) | `wl-shook` documented the failure and accepted a checklist; this closes it for near-zero cost. Step 9e closes it the same way, by making the bond impossible rather than discouraged |
| 12 | No window, quick-release lid | Shield integrity without making tube changes a chore |
| 13 | Plastic spout — **replaced 2026-12-25 by stainless steel** (the owner, as wl-xspectator's session reports; §8) | *Until then:* no lick sensing planned, so a metal spout is a floating conductor at the animal for no benefit. *Now:* monkeys break plastic. The noise is measured with a dummy before any animal |

---

## 11. What this owes other repositories

### 11.1 `wl-sync` interface note — the early deliverable

Written here and handed over as-is, following `wl-shook/docs/interface-note.md`. Contents:

- Claims `J5B`; specifies the three-state encoding (§2.2)
- Confirms we present ~4.9 kΩ to `J6`, so `R203`'s premise holds (§4.1)
- **Asks for two things on `J5B`** (both accepted 2026-12-07, §2.3) — an inbound channel, *and* a bias pull-up on it, because
  the standard front end has none and without one an unplugged cable floats rather than
  reading FAULT. A board change, needed before `wl-sync` lays out its PCB (§2.3)
- **Asks that the manual reward one-shot emit a burst**, default 4 pulses = 200 µL, since
  one 199 ms one-shot is one edge is one 50 µL dose, which is too small for a hand reward —
  with **≥ 5 ms LOW between its pulses** (§3.1, §4.1: the input's turn-off is ~2 ms)
- Raises the `RWD_DLVR` naming ambiguity (§2.4) without presuming to fix it

### 11.2 `wl-expcontroller` interface note

Its S6 §4 "Volume is time" is superseded by "volume is doses"; open item #4 closes with the
§9 procedure. Tasks must emit N pulses for N doses, and the note states the minimum
inter-pulse interval accepted (§3.1): **≥ 5 ms LOW between pulses** at the input (§4.1's
turn-off). The kiosk (`wl-touchtrain`), which drives the same input, is owed the same figure.

It must also state the **degraded semantics**: with the air sensor unfitted (§6.4), a dose
count is *revolutions completed*, not *volume delivered*. The capability flag in the
configuration announcement (§2.2.1) is what tells a reader which of the two a given session
recorded, so the note specifies that encoding as part of the contract rather than leaving it
an internal detail.

**The first build records "revolutions completed" (2026-12-05).** The ABD05 is deferred
(§6.2, §6.4), so every box of the first build runs with the bypass link set and announces
the capability flag cleared. Every session it records is a count of **revolutions
completed**, not of *volume delivered*. The note must say so plainly. Volume for such a
session is revolutions × µL/dose from §9's calibration, supported by that day's gravimetric
spot check (§12), not proved per dose. A session recorded after a sensor is fitted announces the flag set, and the
same decoder tells the two apart.

### 11.3 `wl-works` checklist lines

In the challenge-response form its checklist design §2.1 requires:

```
wl-juicer … ARMED, witness LOW
wl-juicer packs … TWO SEATED, NO USB PORT
wl-juicer line … PRIMED
wl-juicer calibration … CURRENT
wl-juicer air sensor … FITTED
```

*(2026-12-05: on the first build the sensor is deferred, §6.4, so its last line reads
`wl-juicer air sensor … BYPASSED, dummy block` until a sensor is fitted. Priming already has
its line; the daily spot check of §12 needs one, `wl-juicer spot check … WITHIN TOLERANCE`,
for `wl-works` to adopt.)*

*(Step 9e: the charge port is gone, so its line becomes the packs line above — two packs seated,
neither with a USB or other port (§7.3). And one end-of-session line for `wl-works` to adopt,
because the box drains both packs at the 50 % hold whenever it is left ON (§7.4; owner R-L56 7):
`wl-juicer power … OFF`.)*

*(Step 9g fix round 1, review 1 M-6: a pack seated backwards on a rewired plate now opens its
3 A fuse through its surge Schottky (§7.3). A line for the first insertion after any plate is
rewired, for `wl-works` to adopt: `wl-juicer plate wiring … POLARITY CHECKED`.)*

*(2026-12-13, the owner's decision: nothing on the board stops a stuck or shorted PRIME or PURGE, so
the daily checklist carries it (§7.3). Since 2026-12-24 a software limit of 120 s stops a press (Step 9u); the lines stay. The first also covers `SW10`: it must be out at switch-on. Two lines for `wl-works` to adopt. At
switch-on: `wl-juicer prime and purge buttons … BOTH CHECKED, PUMP STILL WHEN RELEASED`. While
priming: `wl-juicer line … WATCHED, STOPS ON RELEASE`.)*

*(Step 9n: these lines do not change. The dose is 300 ms, so a witness HIGH longer than **500 ms** at
one revolution is now the fault to look for, not 400 ms.)*

### 11.4 This repo's `wl.yaml`

Per `CLAUDE.md`: `lifecycle` off `scaffolded`; `builds_on: [dws]`; `runs_on: []` (a board —
nothing it produces runs on a lab host, same as `wl-shook`); `third_party` gaining `kicad`
(schematic and board generated from Python) and `python >=3.11`. **No `requires` edge** —
the file's existing comment already called this correctly: the BNC line "is an electrical
contract, not a software artifact, and belongs in an interface note." Then `wl-check`.

---

## 12. Test plan, with negative controls

> **Step 9o Part A (2026-12-14).** The rows below that drive or read a BNC, or use the M8, the
> ISO7710 or the braid, describe hardware that is retired. They are superseded by the **fiber link
> check** that follows, and are kept as the record:
> - "Both BNC interfaces work in a floating box";
> - "Per-board input threshold";
> - "Witness CTR, temperature and ageing";
> - "Released witness leakage at `J5`";
> - the status-cable rows from "No DC path from the computer's ground" to "The status link's
>   host side".
>
> | Fiber link check (Step 9o) | Negative control |
> |---|---|
> | **Reward link:** from a bench HFBR-1414TZ at 60 mA through 2 m of 50/125 µm, a 1 ms lit pulse gives exactly one dose; 20 pulses 5 ms apart queue 15 (the guard), and `ovf` counts the rest | the same pulses with the fiber pulled: no dose, nothing queued |
> | **Reward link, optical floor:** with an inline attenuator, reduce the received power until a 1 ms command fails; record the margin above it at the installed length | below −40 dBm (guaranteed dark) no command, 100 power cycles |
> | **Receiver power-up (unpublished in AV02-0176EN):** cycle the box's power 100 times, reward port capped; no dose is delivered at the next ARM. **Fix round 1 (review I-3):** measure POR's width on the same captures (calculated about 27–58 ms) | **positive control:** a 1 ms flash once armed gives exactly one dose (shows the row can see a dose). **And (Step 9t):** a 1 ms flash ≥ 200 ms after +5V reaches 4.75 V, before `ARM`, gives none (it gave one at `ARM` until Step 9t); log `REWARD_IN` to show the flash arrived |
> | **Lit-width filter (fix round 1, review I-2):** a 50 µs lit pulse from the bench transmitter, 100 times while armed: nothing queued, no dose | a 1 ms lit pulse: exactly one dose each time. Record REWARD_IN's delay from the light (55–238 µs by the model) |
> | **Ambient light (fix round 1, review I-1):** first, **the cap seats and stays on `U204`'s threaded port** through 10 fittings and a tug on its lanyard (L-com's drawing was not readable; the fallback is DSTCP-RSTADPTS, stainless). Then a torch held at the reward port **with its metal cap fitted**, and the lab's lighting, 10 s each, while disarmed and then armed: no dose, and since Step 9t none can come from light while disarmed | the same with the cap off, and at the open far end of a reward fiber still plugged into the box: **record** what queues (shows what the cap guards against). A result of nothing there does not show the cap is needed or not; the receiver's −40 to −24 dBm band is unspecified |
> | **Witness link:** at the far receiver with its chosen pull-up, the states of §2.2 (idle, a dose, `T_fault`, a configuration frame) read as at the box, within 1 µs | the box off and the fiber pulled: the far input reads HIGH (fault), never LOW |
> | **Status link:** 1000 lines at 115200 8N1 through the PC receiver with no framing error; resync after a power cycle within one line | the receiver's pull-up removed: the adapter reads a continuous break (shows that the pull-up is load-bearing) |
> | **Insulated mount (fix round 1, review I-5):** **with the juice line dry, or the box's union disconnected, and no animal present**, enclosure to the booth's earth reads over range on a DMM's highest resistance range (≥ 40 MΩ), or > 100 MΩ on an insulation tester at 50–100 V (never ≥ 500 V: on a wet line it would run along the juice to the spout) | a deliberate bond wire: reads closed. And, still with no animal present, the line filled: the column's few MΩ (shows the meter sees the juice path) |
> | **Lengths (fix round 1, review I-4):** received power at each link's installed length **≥ −22.5 dBm** (the −24 dBm floor plus the 1.5 dB ageing allowance) and ≤ −10 dBm | the same with an extra 3 dB attenuator: below −22.5 dBm, fails (shows the criterion bites) |
> | **Witness transmitter, hot and aged (fix round 1, review I-4):** launched power out of 1 m of 50/125 µm at the thermal row's hot soak and at lab ambient, then again after a 500 h lit burn-in (or each quarter in service); ≥ −19.8 dBm (p.21's minimum at 60 mA) | the meter on a known source at the same set-up (shows the meter's reading is the LED's) |
> | **Draw:** +5V current armed-idle with and without the witness fiber; ≤ 100 mA added | — |
>
> **Step 9o Part B (2026-12-16): the ports in the wall, the bond and the mount** (`hardware/juicer/floorplan.md`
> §1.2, §2).
>
> | Check | Negative control |
> |---|---|
> | ~~**M12**~~ **Dropped** (Step 9p, ruling R-L102; the owner's "Keep Broadcom's 8.0", design-review BL-44 closed): no scrap test hole and no loose port. The cut-outs are cut at 8.0; a port whose lugs stop at its flats at the first fit has both flats of that cut-out filed to 8.8 (floorplan §2.4: 14.8–15.9° of play, the nut's bearing unchanged, no new part), recorded with the box | — |
> | **M11, an assembly step (Step 9q; floorplan §2.5 step 0a): the cut-outs are marked from the stack.** With the plate centred on its posts, the six standoffs and a spare bare board on them, scribe on the panel wall each port's vertical and the height board top + 5.1; SF1's wall plate, clamped on those marks, is the drilling and filing template | a 0.5 mm feeler under one standoff: the reading moves by it (shows the gauge reads the stack) |
> | **The seating fixture SF1, as received (Step 9p; BL-43; floorplan §2.2):** the three keyed cut-outs' centres at x 114 / 136 / 158 from the base's datum standoffs and 18.71 above its underside, ± 0.05; the end face square to the base; the H3 and H5 standoffs 0.96 behind the board's slot centres. Then **at PCBWay, before soldering** (`pcbway-assembly-remarks.txt`): each face on the wall plate, nut snug, a 0.05 mm feeler must not enter at any face; if it enters, PCBWay stops and asks | a 0.10 mm shim under one face: the feeler enters there (shows the gate finds a face off the plate) |
> | **Port seating (floorplan §2.2):** board pushed to the wall, each port's face to the wall with a 0.05 mm feeler gauge: 0 at all three, or ≤ 0.30 and then shimmed at a wall ≤ 2.50 mm, and above that the build stops and the owner is asked (floorplan §2.5 step 3; R-L96, no spot-face); a gap > 0.30 stops the build. No board screw bears on its slot's end: with the ports soldered on SF1 the common offset is ± 0.653 at the box drawing's ± 0.3, of the slots' ± 0.9 (Step 9q) | the 0.05 blade does not pass where a face touches (shows the gauge finds contact) |
> | **CHASSIS bond (BL-39):** with the board screwed in, `H5`'s pad (or `C22`'s `CHASSIS` pad) to a bare spot on the box: **< 0.5 Ω** on a 4-wire milliohm meter or a DMM's lowest range with leads nulled | `H5`'s screw and washer removed and a piece of Kapton tape over `H5`'s B.Cu pad, the board resting on its other five screws: **open** (review 1 m-2; a paper washer under a backed-off screw still leaves the metal standoff touching the pad, so it could not read open) |
> | **Single point:** `GND` (TP2) to the box with every external lead off: **1 MΩ ± 5 %** (`R13`), and no other path | `R13` lifted on the bench board: over range (shows nothing else joins `GND` to the box) |
> | **Insulated mount** (with the Part A row above): the four Keystone 25534 fitted, box to the booth's shelf and earth over range, as that row says | one M4 tip bridged to the shelf with a wire: reads closed |
> | **Torque stripe, inspected at every maintenance (§9) and before each session block:** each port nut's stripe unbroken across nut, thread and wall; a broken stripe: re-torque to ≤ 0.8 N·m, re-mark, record | a nut deliberately turned 10° on the bench box: the stripe shows the break (shows the stripe is readable) |
> | **No adhesive near the optics (R-L97):** at assembly and at each maintenance, no thread retainer or adhesive on the ports, nuts or cut-outs | — |
>
> **Step 9p (2026-12-19): the stall hold** (`U208`; §4.2, §6.1; design-review BL-45). Simulated in
> `tests/test_stall_hold.py`; these rows are the board's.
>
> | Check | Negative control |
> |---|---|
> | **Jam the head** (the owner's bench row): armed and idle, a dose preset of 4, hold the rotor by hand (or clamp the tube) and command one dose, then three more 0.5 s apart. Log `GATED_STEP`, `STALL_N`, `ARM`, `DOSE_ACTIVE`, the witness and the status line. Pass: the stall latches, **`DOSE_ACTIVE` falls with it, no further `GATED_STEP` edge**, `armed=0` within 149.5 ms, `why=stall` (since Step 9u; its first line may say `gate`), and the three later requests do not start. Release the rotor, press **`PRIME`**: the park runs, the box re-arms (frame, then lit), **and none of the three is given (Step 9t; watch for 10 s)**; then one more commanded dose is witnessed | the same with `U208` pin 2 (`STALL_N` into the ARM gate) lifted and tied to +5 V on the bench board (the old gate): the later requests each start and step into the jam, with `armed=1` (shows the log can see a dose start behind a stall) |
> | **Dead encoder mid-dose:** during a 4-revolution dose, unplug the encoder's 5-way connector; the dose ends at most 223 steps after the last crossing (log `GATED_STEP` count), `armed=0`, `why=stall` (since Step 9u); replug, `PRIME`: re-armed, the next dose witnessed | the encoder unplugged between doses, then a dose: it starts, ends 128 steps in (a cleared watchdog), and disarms the same way |
> | **Power-up:** 20 power cycles with the reward port capped; record `armed` before any button. Each `armed=0 why=stall` (`gate` before Step 9u) is cleared by one `PRIME`; each `armed=1` box refuses its first dose (`HOMED`) until the `PRIME`. Record the split | — (both outcomes are allowed; the row records which the board takes) |
> | **A button during a dose** (ruling R-L103): log `GATED_STEP`, `DOSE_ACTIVE`, `ARM_GATE_X`, the witness and the status line. During a 4-revolution dose press `PRIME` at 150 steps, then on further runs at 350 steps, and `PURGE` at 50 and 250 steps (the presses that resumed at 3a3347d). Pass: **`DOSE_ACTIVE` falls at the press, and no `GATED_STEP` edge follows it** (the button's own park steps are `PRIME_BYPASS_STEP`, not `GATED_STEP`); `armed=0 why=gate` within 149.5 ms; the witness dark from the dose's onset until the re-arm's frame. After a `PRIME` press the box re-arms with no further button; after a `PURGE`, one `PRIME` re-arms it (§9). Then a dose is witnessed | on the bench board, `U208` pin 6 lifted and jumpered to pin 2 (`STALL_N`: 3a3347d's wiring): at least one of the four presses lets `GATED_STEP` run again after the park (shows the log can see a remainder resume) |
>
> **Step 9r (2026-12-23), first row changed by Step 9t: a stop empties the queue, and the sync box's edges** (from the peers' reviews;
> `docs/fiber-interface-draft.md` §2.2, §6).
>
> | Check | Negative control |
> |---|---|
> | **A stop empties the queue, at the bench** (replaces Step 9r's "off time that empties the queue": Step 9t clears the queue at every stop, so no off time is needed and none is measured): armed, dose preset 1, close the gate (hold `PURGE`), send three commands and release, then `PRIME`; five runs. Then five runs with the box switched off for 1 s before the `PRIME`. Log `seq`, `QUEUE_CLR` (`U54.12`) and the witness. **Pass: none of the three is delivered in any run,** and `QUEUE_CLR` is HIGH for as long as `ARM` is LOW | **positive control:** the same three commands sent while armed: exactly three doses |
> | **A dip of the sync box's supply during a command** (with wl-sync's rev B board): the juicer armed, hold the command HIGH and drop the sync box's `+5V_FIB` below the reward enable's trip for 1, 10 and 100 ms; count the witness's doses. Before the lockout is built: at most one extra dose per dip, recorded. With it: none | the same command with no dip: exactly one dose |
> | **An unpowered far receiver reads HIGH** (each far end's own board; its unpowered leakage is unpublished): the receiver's +5 V off, its pull-up's rail on, the witness and the status input each read HIGH, and the pull-up's drop gives a leakage ≤ 250 µA | the receiver powered with its fiber lit: the input reads LOW (shows that the reading follows the receiver) |

`wl-shook`'s first lesson is that a check which cannot fail is the default rather than the
exception — it accumulated nineteen. Every check below therefore has an explicit negative
control.

| Check | Negative control |
|---|---|
| Dose repeatability, gravimetric, 100 doses | run with a deliberately worn/loose tube; confirm CV degrades |
| Witness **rising**-edge jitter ≤ ±1 ms vs. input edge | stall the rotor by hand; confirm **no** witness pulse at all |
| Witness **falling** edge marks true completion | stall the rotor *mid-dose*; confirm the pulse never falls and the line decays into FAULT at 500 ms |
| **A stall on an exact revolution boundary is not a complete dose** | set 4 revolutions, stall the rotor after exactly one; confirm the pulse never falls. This parks the rotor precisely where a healthy dose ends, so it is the case that looks most like success — and the one the first build of §6.1 certified as success |
| **Both asynchronous inputs of the `DOSE_PULSE` and `MOVED` flip-flops are momentarily asserted on every dose** | scope `~SD`/`~RD` of each at the falling edge. They are driven from the same `DOSE_ACTIVE` edge about one gate delay apart; §6.1 argues the outcome converges to the safe value from either order, and this is the measurement that checks the argument rather than trusting it |
| **The index park lands the rotor on the index from any release phase** | prime and release the button at a dozen different points around one revolution; after each, confirm the head runs on and stops, and that the next dose completes. Then run one with the encoder unplugged and confirm the park ends on the 223-step trip rather than running the head dry. This replaces the round-1 line "confirm the rotor's rest phase is inside the commissioning band", which was checking a band that no longer exists |
| **A dose that did not start at the index is never certified** | with the head jogged to an arbitrary phase and no prime, command a dose and stall the rotor two steps after its single index crossing; confirm the pulse never falls. This is the round-1 defect: that build emitted a full-length pulse here after 0.535 revolutions |
| **A jammed rotor that RINGS about the index is not a complete dose** | jam the head deliberately, with the drive energised, while the rotor is parked on the index — the state every dose starts in — and confirm the pulse never falls. Round 2 certified 100% under-delivery here from ±0.135° of residual motion, and round 3 still did for a ring whose crossings landed in the honest 192–223 step window. Fix round 4 refuses it on **direction** rather than timing, so the bench version no longer needs a ring frequency: jam the head at several amplitudes and rates and confirm the pulse never falls at any of them. Also jam it with the rotor parked **just past the index window's far edge**, which is the one case the fix leaves as a race (below) |
| **The completion gate emits no glitch when a backward `Z` edge and its `A`/`B` edge arrive together** | the index window's edges *are* quadrature count boundaries, so those two edges are simultaneous. The reset path (`Z` → index latch → counter reload → `Q3` → `IDX_FRESH`) is **three** devices and the trip path (`A`/`B` → channel inverter → sampler → collapse gates → `STALL` `~SD` → `STALL_N`) is **six** — round 4 had this the wrong way round, and the reset beat the trip by 26 ns, clearing the witness latch and certifying a dose that turned 0.0001 revolutions. Fix round 5 puts the freshness term through a two-stage synchroniser clocked by `WD_CLK`, so it cannot rise until the second step-clock edge. **Scope `DOSE_PULSE` and `STALL` together** while a jammed rotor rings with its turning point just past the index window's far edge, at N = 1: the line must stay HIGH and must show **no runt LOW pulse at all**, not merely no full fall. A single-shot trigger armed below 50 ns on `DOSE_PULSE` is the measurement; any ring that crosses a second count boundary is caught a half-period earlier with no race to see |
| **The direction samplers do not cry wolf on a head that delivered** | the price of fix round 4: the samplers fire on **one quadrature count** of backward shaft motion — 0.45° at 200 PPR. A rotor in sync does not reverse at all (its instantaneous velocity goes negative only when its oscillation's peak speed exceeds the commanded speed, measured at 1.07 full motor steps of amplitude at 100 Hz, against a two-step pull-out angle; it was 1.59 at 1000 steps/s. `hardware/spice/motor_start.py` shows no backward motion in any dose that keeps step, but its motor torque is inferred and the pump head's inertia is assumed). **Measure the rotor's velocity ripple at worst-case charge** — the same scope capture as the lag-growth row below — and confirm 100 consecutive doses all complete. **The old lever, a coarser PPR setting, is gone** (Step 9n: the Boxer encoder is fixed at 200). If nuisance faults appear, look at the index width first (the row below): a `Z` of 2 to 4 counts is brought back to one by the index gate. After that the lever is more current (§5.1); GL (§6.1) only withholds honours, so it cannot relieve a nuisance fault |
| **Pre-order gate (Task 9d Step 8g): the stop ring, in quadrature counts** | Jake's decisions: it cannot be measured before a board exists, so it becomes a pre-order gate (2026-11-06); and **the first assembled board gates the rest** (2026-11-07) — this row and the next are measured on it, before another board is ordered. With the tubing loaded and primed, run N = 1 doses at the full-step 675 Hz rate and log `A`, `B`, `Z`, `STEP_CLK` and `DOSE_ACTIVE` on a logic analyser **from the `Z` rise before the stop through the whole interval to the next dose** — the session's longest inter-dose interval, and at least 10 s — and **record the `A`/`B`/`Z` state at the next dose's `DOSE_ACTIVE` rise** (ruling R-L50; the R-L47 review, M4): a load that grows after the stop and a slow settle can take seconds, the rest that matters is the one the rotor holds when the next dose starts, and on a lagging rotor the forward pass past the clearing `B` edge can begin before the last `STEP` edge. At a dozen rest offsets (turn the motor by whole steps against the index between runs: `PRIME` and stop; the encoder's zero cannot be reprogrammed) record the largest excursion *behind* the final rest count, the number of count boundaries crossed backwards, and when each falls relative to the witness line's fall. **Take the same capture after the stop at the end of a `PRIME` park, as well as a dose's** (Step 8g fix review 1, I1: W′, placed until ruling R-L43, lost the next dose to a fast one-count ring there at nearly every rest). **This number sets NEAR's cry-wolf cost** (Task 9d Step 8g, NB): NEAR keeps the direction samplers armed between doses from the moment the rotor is in the window until channel `B` has moved forward with `Z` LOW, so a stop ring or a slow settle that crosses a count boundary backwards *within NEAR's reach* refuses the next dose. At an index whose `A`/`B` state has `A = B` that reach is the window and the count above it, and any backward crossing from there re-enters the window, which every board refuses — no extra cost. At an `A ≠ B` index it is a count longer, and **rings under a count at rests 1.6–2.4 counts past the window's start, and settles of 0.5–1.5 counts at rests 2.1–2.9 past it**, cost a dose (`tests/test_timed_model.py` section 10 pins both, at three stops, against rotor lag). So record, per rest, the rest's position in counts past the window's start, and which backward crossings land before channel `B`'s first forward edge after the stop. **Also record, after the `PRIME` park's stop and after a dose's, whether the rotor first passes channel `B`'s first forward edge after `Z` falls and then comes to rest in the count that holds `Z`'s upper edge, with `Z` LOW** (ruling R-L47; ruling R-L50 narrows the band to that count, the R-L47 review's M3) — the window's own count when `hi < 0`, the count above it when `hi > 0`. The capture cannot place the rotor within a count, but it can tell which count it is in and `Z`'s level; a rest in a count beyond that one is not in the band, because the sag from there crosses an `A`/`B` boundary the samplers see. That is the approach from above of §6.1's sub-count residual — NEAR cleared by the forward pass, the return unarmed — and the final rest against `Z`'s upper edge, after a forward overshoot, is what this row did not record until then. GL is fitted (Step 9n Part 1b); this record says which routes this head takes and so how often GL's refusal will be seen as a FAULT. The choice was made on the swept model, without a measured bound; this row is where the bound comes from. Negative control: after a stop, turn the shaft back one count by hand and confirm the capture and its decode report exactly one backward crossing, so that a ring measured as zero is a zero and not a blind capture |
| **Pre-order gate (Task 9d Step 8f's price, measured with the row above)** | From the same captures over 100 doses from rest: count how often a dose's **first** quadrature transition is backwards. Step 8f's arm refuses every such dose, even one that then delivers in full, and nothing has measured how often a stepper commanded forwards from rest moves backwards first. Then, with the rotor powered and still for 10 s at a rest offset that leaves it exactly on a count boundary and at one that leaves it mid-count, count `A`/`B` edges with no commanded step: an encoder that chatters at a boundary produces backward transitions with no shaft motion, which every arming option counts. Negative control: jog one count forward and then back by hand and confirm both transitions are seen, each with the right sign |
| **The index's edges against `A`/`B`, at both ends of the window (Task 9d Step 8g, NB; the NB review's conditions 1 and 6)** | On the first board, drive off, turn the shaft **slowly by hand** through the index window **in both directions**, several times, and scope `Z` against `A` and `B` (and `ENC_Z_N`, U7 pin 4, against them). Record: **the index's `A`/`B` state** (which of 00/10/11/01 `Z` is HIGH in; `A = B` is NB's zero-extra-cost half, and `A ≠ B` means NA — the same parts watching channel `A` — is the cheaper wiring, a rework of U49's four inputs); **`Z`'s width in counts** (wider than one widens NEAR's cost at every state); **where `Z`'s lower edge and `Z`'s upper edge each sit against the nearest `A`/`B` transition**, in fractions of a count, going forward and going backward; **the `Z`-to-`B` skew at the window's upper edge**, in ns, at full speed (it decides whether the `A ≠ B` cost band exists at all: it does only if `Z` falls no more than a few ns before `B`); and **the narrowest `Z` pulse** seen at full speed (NEAR needs `Z` HIGH for about 20–60 ns to set). **What GL does (Step 9n Part 1b: GL is fitted; until then this row decided whether to fit it, rulings R-L47 and R-L50).** If either `Z` edge sits off its `A`/`B` boundary by more than the scope's resolution, the sub-count residual of §6.1 is real on this assembly and GL is what refuses it; if both are on their boundaries, it has nothing to refuse. Either way, measure GL: probe `L_D` (`U7` pin 8) and `L_RC` (`U7` pin 9) with the three encoder lines. Turning forward through `Z`, `L_D` must go HIGH when `Z` rises, about 12–26 µs after it at speed (at once, to the eye, by hand), and LOW again after the next forward `B` edge of each polarity past `Z`'s fall; turning back into `Z` from above, `L_D` must already be HIGH before `Z` rises. At full speed, check on a healthy dose that `IDX_TICK` (U33 pin 5) sets at the `Z` rise although `L_D` follows it: the margin is the RC's set time, at least 12.4 µs at its short corner. The routes the residual can take are: through `Z`, a settle; the `PRIME` park alone (upper edge inside the window's count); a `PURGE`'s park alone (lower edge inside it); the upper-overlap settle (upper edge late); and from above, with the upper edge off (`hi ≠ 0`), the approach from above with NEAR clear. GL refuses each in simulation. **The stop-ring, park-position and drive-off back-drive captures** record which routes this assembly's head actually takes — a rest, after a pass past channel `B`'s first forward edge, in the count that holds `Z`'s upper edge with `Z` LOW; a park ending in a gap; a back-drive into the band — and so how often GL's refusal will be seen as a FAULT on a head that delivered nothing short; they are the evidence for any later decision to remove GL. Also record, after a dozen `PRIME`s and a dozen `PURGE` taps, where the park left the rotor against `Z`'s edges, so the park routes are measured as well as the edges | Turn the shaft a quarter turn away and confirm that `Z` stays LOW while `A` and `B` go on, so the capture is shown to read the encoder and not a fixed pattern. For `L_D`: hold the shaft in `Z` and confirm `L_D` reads HIGH, then turn it a count forward past `Z` and confirm it reads LOW, so a probe that reads `L_D` stuck is shown to be able to read both levels |
| **Panel switches: insulation and lead faults** (added 2026-12-12; §7.3) | On the first board, unpowered: every `J13` and `J14` lead reads `R13`'s 1 MΩ or more to the enclosure, in both positions of `SW1`. With both plugs out and the buttons released, every way of `J13`'s plug reads open to every way of `J14`'s, in both positions of `SW1` (§7.3). `J13` way 3 to way 4 reads open with `SW10` out and closed with it in. **The plug-to-plug check is done on every box, not only the first, and again after any rework of the panel or its harness** (N-11). Powered: unplug `J13`, and the pump stays still; unplug `J14`, and the box turns OFF | Touch one lug to the enclosure and confirm the reading falls below 1 MΩ; bridge a PRIME lug to `SW1`'s common, still unpowered, and confirm that the plug-to-plug check finds it; short PRIME to its `GND` at the plug and confirm that the pump runs and the witness line shows FAULT |
| **The box: lid bond, panel fit and the board's place in it** (Step 9n Part 2, 2026-12-13; design-review BL-14, BL-31) | **Nothing is measured before the order** (Step 9q, ruling R-L107): the board, plate and fixture work at the box drawing's full tolerances (`hardware/juicer/floorplan.md` §1.1, M1–M11), and what the drawing cannot settle is fitted at assembly (floorplan §2.5, which replaces the BNC-era order in the rest of this row). Assembly (fix round 2, I-5; fix round 4): PCBWay solders J4, J5 and J12, so the board goes in with them soldered: tilted until the bayonets and J12's nose are in their cut-outs, then level on the standoff tops and slid in straight; the slots take up the error the three share; with J12's nut tight, each BNC's gap to the wall is read with a feeler gauge; **the board comes out for shimming**, each BNC's shim stack goes over its bayonet onto its thread, and the board goes in again, because a nut alone would pull on the solder joints. **the room behind the board for that insertion is the board's 138 mm depth** (re-review 2, I-6, the owner's answer of 2026-12-13; fix round 5): the 2 mm come off the feedthrough edge, which leaves at least 0.975 mm behind the board and 0.875 at the panel edge at every tolerance corner (floorplan §2); the board's screws are tightened next, lightly; **FL1–FL4 are fitted last** (re-review 3, I-8; fix round 6): the entry's tilt of about 20° sweeps the feedthrough wall from about 16 to 71 mm above the floor, which leaves no place for them on the 77.5 mm base wall, so each feedthrough is screwed into its tapped hole from outside after the board is in, its inner lead wired to J1 or J3 from above, and no part on that wall is fitted before the board (floorplan §2). **J12 seats first** (the owner's option (a), 2026-12-13; fix round 3): its land stands 1.2 mm nearer the wall than the BNCs' (`enclosure.json`, `j12_lead`), so at every tolerance corner its flange reaches the wall first, its O-ring seals and its grip is the wall alone (2.2–2.8 of Rev D's 2.0–4.0, Amphenol LTW 2025-06-19); each BNC then stands off 0 to 2.4 mm, filled with bare stainless shims rounded down to 0.1 mm (2.4 + wall 2.8 + lock washer 1.0 + nut 2.6 = 8.8 of its 9.8 mm thread). With the lid on and its six screws tight, lid to base reads ≤ 10 mΩ (this draft's limit: no source gives one; the owner may set another) through the supplied shielded gasket (four-wire, on bare metal at opposite corners), on arrival and after ten openings (M9). With the board fitted: J12's flange seats flat on the wall's inner face and each BNC flange flat on its shims, with their nuts tight, the board flat on its standoffs, and no flange touching the board in its notch; each BNC shell reads ≤ 10 mΩ to the box (also this draft's limit, as above) | Lift one corner of the lid gasket with a 0.1 mm shim and confirm the reading rises; back one BNC nut off a turn and confirm its shell-to-box reading rises |
| **`Z`'s width and edges, before any index-gate shunt moves (Step 9n; selects since fix round 1)** | Boxer does not state either. On the first board, with the index gate as fitted (bypassed: the shunts on `J201` and `J202` parked on pin 1 alone, each with its free socket in line beyond pin 1, away from pin 2. On the draft placement neither in-line site is clear (`J201`'s is beside `R20`, `J202`'s over `U201`'s pins 11–12); Part 2's placement keeps both clear, re-review N2), drive off, turn the shaft slowly by hand through the index both ways and log `A`, `B` and `ENCODER_Z_RAW`. Count `Z`'s width in `A`/`B` counts and note the `A`/`B` state at each edge. **One count with both edges on `A`/`B` edges: leave the shunts. Two to four counts: choose a count that `Z` covers from end to end in both directions, move the two shunts to that count's `A`/`B` state (`J201` 1–2 for `A` HIGH, 2–3 for `A` LOW; `J202` likewise for `B`), and repeat the capture on `ENCODER_Z`, which must now be one count. That also removes any offset of `Z`'s own edges. One count with an edge off its `A`/`B` edge: the gate does not help, because `Z` covers no count completely; leave the shunts. GL (fitted since Step 9n Part 1b) refuses the sub-count residual this leaves; the row above measures it. More than four counts: do not move the shunts** — the gate could then pass the index twice and a false dose could be certified (§6.1). The box stays safe, but loses most doses that follow a ring; take it to the owner. Do this before the row above measures GL: a gated index has no edge off its boundary. **Before power, after fitting or moving a shunt (fix round 1, review I-1), on the unpowered board with an ohmmeter, for `J201`: pin 2 (`IDX_SEL_A`) to +5 V reads not 0 Ω, in either polarity (the 100 kΩ pull-up has input clamp diodes across it in circuit, so its value is not a reliable reading); pin 2 reads 0 Ω to exactly one of pins 1 and 3 when a shunt is set, and to neither when it is parked; pin 1 to pin 3 reads well above 1 kΩ (0 Ω would be `A` tied to its inverse); and no pin reads 0 Ω to +5 V or to GND. The same on `J202` for `B`.** | Move one shunt to a state that the window does not have: no index, so a `PRIME` ends on the stall trip and every dose reads FAULT. For the ohmmeter step: try a second shunt on `J201` 2–3 beside one on 1–2 (it does not fit: both need pin 2), then with one shunt on 1–2 confirm the meter reads 0 Ω from pin 2 to pin 1 and not to pin 3 |
| **The step clock starts and is 675 Hz (Step 9n)** | `STEP_CLK` at 675.0 Hz ± 0.1 Hz from 20 power-ups, with the box cold and again after the thermal row. §4.2's margin is calculated, from a transconductance that Nexperia gives only as a curve | Put 220 Ω in series with the crystal: it must still start, since the calculated margin is at least 240 Ω. Then 4.7 kΩ: it must not, so the test is shown to be able to fail |
| **The pump turns the right way (Step 9n)** | `PRIME` moves water from the bottle to the spout, and the status line reports no stall. `A` must lead or lag `B` as the sequencer expects when the pump runs forward: a wrong order reads as motion backwards, and every dose is refused | Exchange pins 3 and 4 of `J7` (one motor phase): the pump must run backwards and the next dose must read FAULT |
| **The motor starts and keeps step (Step 9n)** | There is no bench test before this board (owner, 2026-12-13). With the tube fitted, primed and the delivery line attached, at VBAT 6.4 V from a bench supply: 1000 single doses, then 100 bursts of 15. Every one completes, and the 100-dose weight agrees with the count. Repeat from a rotor that was stalled by hand, and after an hour at rest with the tube closed by a roller. If doses fail, use §5.1's fallbacks | Lower VREF until doses fail, and record the current at which they do: the margin is 0.68 A over that |
| **The rising edge's offset and spread (Step 9n)** | One count is a quarter of a step, so the witness can rise up to 1.48 ms after the first commanded step (§2.2). Over 100 doses, record the time from the dose's first `STEP` to the witness's rise at `J5`. The spread must be within ±1 ms of the mean. Publish the mean as the fixed offset | Hold the rotor: the rise then comes at 142 ms, from the 96-step limit |
| **Drive-off back-drive, and the approach from above (ruling R-L47; the Gd design pass's review)** | On the first board, with the tubing loaded and primed and the logic powered, run a `PRIME` and let it park; then **cut the motor current with the logic still up** — pull `VREF` to ground at its 100 nF bypass on the drive sheet, which takes both current sources to zero; or unplug the 4-way motor connector, which leaves the encoder powered on its own 5-way connector (the board has no phase fuse and no driver enable; ruling R-L50, the R-L47 review's M5) — and log `A`, `B` and `Z` for a few seconds. Record how far, and which way, the tube back-drives the free rotor, and where it comes to rest against `Z`'s upper edge and channel `B`'s first forward edge above it. This is **loss of hold**, one of the three mechanisms §6.1 names for the residual's approach from above: a driver fault, or a VBAT sag that drops the motor current while the +5 V LDO keeps the logic up, leaves the rotor free, and the next dose a stalled one. (A brown-out deep enough to reset the logic is safe: power-on clears `HOMED`.) The other two — a forward overshoot at the stop and then a settle back, and a load that grows after the stop — are what the stop-ring row's extended record looks for. GL is fitted (Step 9n Part 1b) and refuses this route in simulation. This capture records whether loss of hold takes this head into the band — a rest in the count that holds `Z`'s upper edge, with `Z` LOW — and so whether GL's refusal will be seen there; if it does, the next dose must read FAULT (GL refusing), which is the check that GL works on this head. | Before cutting the current, with the logic powered and the drive energised, turn the shaft back two counts by hand against the hold and confirm the log records two backward transitions with the right sign, so a capture that reads no back-drive is shown to be able to read one |
| **Cable noise does not cry wolf between doses (Task 9d Step 8g, NB; the NB review, M3)** | NB keeps the direction samplers armed **indefinitely** between doses while the rotor rests in the index window or just above it — which is where every dose and every `PRIME` park ends — so a glitch on `A` or `B` from the encoder cable there latches the stall and refuses the next dose. The board Step 8g started from was disarmed between doses. **Soak**: with the drive energised and the head parked by a `PRIME`, at a rest in the window and at one a count or two above it, leave the box armed and idle for at least 4 h next to the rig's normal noise sources (pump, rig motors, the sync line's own traffic), then probe `STALL` (U34 pin 9) and run a dose. Count spurious stalls per hour; the target is none | Inject a deliberate glitch — a 1 µs pulse coupled onto `B` at the connector — with the head parked in the window, and confirm `STALL` latches, so a soak that reads zero is shown to be able to read one |
| **The Step 8g detector is alive on this assembly** (Task 16 Step 5c; for whichever detector closes Step 8g) | With the board powered, after a `PRIME` has parked the head, and with the head stopped between doses, turn the shaft **backwards by hand through the index window**: in across its upper edge and out across its lower edge, so the rotor ends behind the window. Do it at **the assembly's own rest position** — change nothing on the pump first — because whether a detector is exercised can depend on where the rest sits relative to the window. **Probe the fault latch the placed detector sets, directly** (on the board as placed now, NB: `STALL`, the stall latch's Q, U34 pin 9; and NEAR itself, `NEAR_N` at U49 pin 6, which must read LOW — NEAR set — while the rotor is in the window and still LOW after it is turned out backwards), not only the witness line: the line cannot tell a latched fault from a cleared `HOMED`, and both refuse the next dose. The latch must be set. This is the check that a detector which never arms fails — a dead or unpowered gate, an open trace, a stage stuck in its disarmed state — and nothing else on the bench catches that, because a dead detector refuses nothing more and silently certifies the dose that starts behind the window again. Negative control: `PRIME`, confirm the latch clears and the next healthy dose completes, so the probe is shown to read a latch that moves both ways |
| **One PRIME, however brief, always recovers a faulted box** | fault a dose (jam the head), then TAP `PRIME` for well under a second, at several different delays after the fault; confirm the witness line drops as the button goes down, the head parks on the index, and the next dose completes. Round 2 could strand the box here: a short tap tripped the stall watchdog a few steps into the park, aborted it off the index, and left a state no dose could clear |
| **The watchdog's gated clock produces no extra edges** | `WD_CLK = STEP OR (STEP_CLK AND DOSE_PULSE)` gates one clock with a signal derived from that clock's own consumer. §6.1 argues it can only ever *extend* a HIGH phase, never insert one, because `DOSE_PULSE` can rise only while `DOSE_ACTIVE` is asserted and the step train is therefore already running. Scope `STEP_CLK`, `STEP` and `WD_CLK` together across a dose boundary and a witness rise and confirm the edge count matches the commanded step count; a gated clock is exactly the kind of argument that should be measured rather than trusted |
| **A `PURGE` moves fluid only backwards** | purge with the outlet over a scale, release the button anywhere in a revolution, and confirm nothing is delivered forward while the park finishes. Round 2 delivered up to 50 µL forward here |
| **Lag growth within one revolution, at worst-case charge** | the number §6.1's 23-step budget is actually spent against, and the one Task 16 owes: scope `STEP` against the index and measure how far the crossing drifts from 200 commanded steps across a dose, at the bottom of the battery envelope. §5.1's torque margin is still unmeasured, and this is the measurement that closes it for the witness. **The budget is now two-sided**: fix round 3's 192-step floor means the crossing may also arrive up to 7 commanded steps EARLY relative to the previous one, and no earlier |
| Consecutive doses at 2.88/s stay separable | confirm that the LOW gap survives in the sync record at the sustained maximum, at 46 ms or more |
| **The longest lit gap with doses queued (Step 9o fix round 2; re-review 1, I-7):** queue 15 doses while armed and record every lit interval between them at the far receiver, over 100 doses; the longest must be ≤ 54.2 ms (the inhibit plus the onset), under the 60 ms "ready" rule. **A request that meets a dose start (Step 9t fix round 2):** armed, with 3 doses waiting, send one request at each of 200 delays from 100 µs before to 50 µs after a dose start (trigger on the previous dose's end plus the inhibit), 20 of them within ±2 µs of it: the doses given equal the requests sent, every time, and `ovf` stays silent. Scope `U11` pins 4 and 5: never LOW together. Record WAIT (`U20.12` LOW, 19.3–34.6 µs), BUSY (`U16.13` HIGH, 40.2–75.4 µs) and LOAD (`U16.12` LOW, 9.1–16.0 µs), each on this one board; WAIT must outlast LOAD, and BUSY outlast WAIT. **On every new board, the silent single faults (Step 9t fix rounds 3 and 4, BL-46), about fifteen minutes of a person's time (items 4 to 6 are from fix round 4, item 7 from fix round 5, item 8 from Step 9v; items 7 and 8 wait out the 120 s limit, so allow five minutes more):** (1) armed and idle, send 3 requests 1 s apart: exactly one dose each, each starting at once (dark within 5 ms), then lit, **the pump still**, with no dose for 10 s. (2) Scope one request: `U20.12` goes LOW for 19.3–34.6 µs, and `U25.4` goes LOW with it for 40.2–75.4 µs. `U25.6` goes LOW within 1 µs of the request, not 20 µs later. No LOW at `U25.4`, a late one at `U25.6`, or a `U20.12` pulse under 19 µs, is a fault that ordinary doses do not show. (3) The same request shows one pulse at U56 pad 28 (`REQUEST_TAP_MCU`). (4) **Stop, request, re-arm, expect no dose:** hold `PRIME` (the pump turns, and `armed=0 why=gate` within 149.5 ms), send one request, release (the head runs on to the index and stops), send a second request within 2 s, before the re-arm. The box re-arms, then no dose for 10 s. A dose means that a stop does not empty the queue, or does not stop doses. (5) Preset 1, send 15 requests within 50 ms: exactly 15 doses, each lit gap between 45 and 54.2 ms, no `ovf`. Then 19 the same way: exactly 16 doses, and `ovf`. (6) **Unplug the encoder and send one request: the line goes dark and stays dark, and `armed=0 why=gate`.** If it lights again by itself, `STALL_N` does not act, and on that board a jammed dose would read as a good one. Replug, `PRIME`. (7) **The motor cut-off (§4.2): hold `PRIME`; the pump turns. Assert the cut: the pump must stop while `PRIME` is still held.** With Step 9u's firmware, keep holding until its 120 s limit asserts the cut (into a cup: 20 mL): this also tests PB5 and the gate's track. Without that firmware, touch `R223`'s gate end to +3V3 through 1 kΩ, which tests `Q203` only. Release both, `PRIME` once, then one request gives one full dose, so the cut lets go again. A pump that runs on means the cut-off is dead, and nothing else would show it. (8) **The one-press `PURGE` (`SW10`, Step 9v), with Step 9u's firmware:** press it: it stays in and the pump runs backwards. At 120 s the pump stops, and the line reads `why=prime`. Press again: it comes out, and the pump stays still. `PRIME`: the box gets ready. **Stalled start:** with the rotor held (the motor's coupling clamped) and doses queued, record the lit interval before the forced fall at v = 96: ≤ 194.9 ms, under the 350 ms resync rule (200 ms until fix round 5, I-9); then the dose shows a fault, and **the hold must hold** (Step 9p; review 1, I-2): after the stall, `armed=0 why=gate` within 149.5 ms, **no further `GATED_STEP` edge, and the queued doses do not start** while the rotor stays held; release it and press **one `PRIME`**: the box re-arms, **and none of the queued doses runs (Step 9t)**. Until Step 9p the next queued dose started here (C-1). **A stop discards (Step 9t), for each of `PRIME`, `PURGE` and a DIP change:** queue 5 doses, stop the box during the first, send 5 more while stopped, let it re-arm: no dose for 10 s, then one request gives exactly one. **"Ready" never comes before `ARM` (Step 9t):** log `ARM` and the witness over 20 re-arms: `ARM` rises ≤ 52.5 ms after the line goes lit. **A request into an idle box (fix round 3):** with the rotor held, send one request 150 ms into a lit, idle box: the line goes dark ≤ 144.0 ms after the request (≤ 3.3 ms with the rotor free) | with the queue empty, the line stays lit past 350 ms (the resync rule fires; shows the row sees the end of the queue). A reader set to the 60 ms "ready" rule shows "ready" during the stalled start (shows why "ready" never zeroes the count). **For the hold:** with `U208` pin 2 lifted and tied to +5 V on the bench board (the old gate), the next queued dose starts after the fault with `armed=1` (shows the row can see the queue not holding) |
| **+5V at the reward receiver (Step 9q)** — `U204` (HFBR-2412TZ) is specified from 4.75 V and `U1`'s low corner is 4.788 V, so the board's copper may lose 38 mV. Calculated: 4.77 V at worst, 20 mV over. With both fiber LEDs lit (box armed and idle, `ready` lit) and the motor stepping, measure `U204` pin 2 to pin 3 and `U1`'s output (`C7`) to its GND, by DMM at the pads: `U204` ≥ 4.75 V, and the difference between the two ≤ 38 mV | add a 1 Ω resistor from +5V to `U204`'s feed in series on the bench board, or load +5V at `U204` with 0.5 A more: the difference exceeds 38 mV (shows the reading is taken at the receiver, not at the regulator) |
| Fluid-arrival latency (measured once; becomes the fixed offset) | drain the line; confirm latency changes, and, only when the ABD05 is fitted, that the air sensor fires |
| *(Only when the ABD05 is fitted; deferred 2026-12-05, §6.4.)* Air sensor on water **and** juice | inject a deliberate bubble in each |
| *(Only when the ABD05 is fitted; deferred 2026-12-05, §6.4.)* **The ABD05 pigtail is trimmed to ≤ 0.5 m, at assembly (Task 5c build requirement, §6.4)** — measure the installed pigtail from the sensor body to the back of J8's mating housing. It must be ≤ 0.5 m, and the sensor must be mounted within reach without stretching it. The window at the sensor's pin was sized for exactly this: at AWG 32 and a 40 °C conductor the full 1 m misses the 4.80 V floor by 24 mV, fix round 2's 0.65 m holds by only 0.8 mV, and 0.5 m holds by 11.2 mV | measure an untrimmed 1 m pigtail, and one cut to 0.65 m, the same way and confirm both fail. A length check that passes the factory length, or the superseded 0.65 m trim, is not checking this trim. This row is what rejects 0.65 m: the offcut row below would pass it |
| *(Only when the ABD05 is fitted; deferred 2026-12-05, §6.4.)* **The trim's offcut, once per sensor batch (Task 5c)** — the trim leaves the pigtail's spare length, so the conductor can be measured directly; the loop cannot be closed at the sensor end, where it is moulded in. Measure the red conductor's resistance 4-wire on the offcut (≥ 0.25 m for a milliohm meter), at 20–25 °C, and convert to Ω/m. The loop is red + blue, so this assumes the blue is the same gauge, as it is in an ordinary 4-core cable; if the two look different, measure the blue too and use installed length × (red + blue Ω/m) in place of 2 × installed length × Ω/m below. Then **2 × installed length × Ω/m must be ≤ 0.71 Ω**; at the 0.5 m maximum that is **Ω/m ≤ 0.71**. The 0.71 Ω is set by the divider, not by the trim: it is the 1.07 kΩ / 3.36 kΩ divider's whole low-side budget at 60 mA (0.887 Ω), less 0.12 Ω for the mated J8 contacts and board copper, divided by 1.0786 for a 40 °C conductor (lab ambient 25 ± 15 °C). AWG 32 at 0.5 m is 0.54 Ω (passes, 76 % of the budget); AWG 34 at 0.5 m is 0.86 Ω (fails; it would need ≤ 0.415 m). 0.65 m of AWG 32 is 0.70 Ω and would pass, which is why the length row exists. A batch that fails needs a decision before any sensor from it is fitted: a shorter trim, or a different divider. **The same Ω/m decides J8's crimp (§6.4, for Task 11):** JST XH contacts are rated only down to AWG 30, so a conductor thinner than AWG 30 (Ω/m well above AWG 30's 0.34; AWG 32 reads about 0.54) means the contact/connector choice must change before any sensor from the batch is terminated | measure a known length of AWG 34 the same way and confirm the computed value fails. A method that cannot tell 0.54 Ω/m from 0.86 Ω/m is not measuring the conductor |
| *(Only when the ABD05 is fitted; deferred 2026-12-05, §6.4.)* **`+5V_ABD` at the sensor connector, on every built board (Task 5c)** — with the trimmed pigtail mated and the sensor running, measure `+5V_ABD` between J8 pins 1 and 2 on the board side. **The meter must be accurate to ±2 mV or better at 5.2 V, every term included** (% of reading, counts, and its calibration state at the bench's temperature). For example, ±(0.025 % + 2 counts) with 0.1 mV counts is ±1.5 mV and qualifies; ±(0.05 % + 2 counts) on a 6.000 V range with 1 mV counts is ±4.6 mV and does not. The limits below are already tightened by that ±2 mV. **Copper basis, the design allowance's own (§6.4):** 0.04 Ω for the mated J8 contact pair, and the allowance's whole 0.08 Ω of board copper taken as the GND return from J8 pin 2 to U3's GND, because the `+5V_ABD` side is inside U3's loop (R9 is Kelvin-tapped at J8 pin 1). No separate layout limit is needed beyond the 0.08 Ω the allowance already assumes. **LOW:** the reading less **60 mA × (the installed loop resistance from the row above × 1.08 for a 40 °C conductor + 0.12 Ω)** must be ≥ **4.802 V**. Use the ABD05's maximum 60 mA, not its measured draw, because the window was sized at the maximum. A reading at J8 sees neither the mated contacts nor the pigtail, and sees the GND return only at the sensor's actual current, which is why all of it is subtracted at 60 mA (conservative by at most 4.8 mV). For 0.5 m of AWG 32 (a 0.538 Ω loop) the subtraction is 42.1 mV, so J8 must read ≥ **4.845 V**. **HIGH:** the reading itself, with nothing subtracted, must be ≤ **5.193 V**. That is 5.200 V, less 4.8 mV for the GND return an idle sensor's pin sits above the reading (60 mA × 0.08 Ω), less the meter's 2 mV, rounded down. The window takes its high corner with no drop because the sensor may draw almost nothing; subtracting the drop on this side too would pass a board that overdrives an idle sensor. **A board at the worst-case design corner passes both limits even with the meter 2 mV against it.** At the LOW corner U3 regulates 4.8532 V; with 60 mA through the full 0.08 Ω return the reading is 4.8484 V, and at most 2 mV low that is 4.8464 V against 4.845 V (+1.4 mV). At the HIGH corner U3 regulates 5.1900 V; the reading is at most that, and at most 2 mV high that is 5.19205 V against 5.193 V (+0.95 mV). **The tightest meter that can work is about ±2.5 mV:** the HIGH corner leaves only 5.15 mV between 5.1900 V and the unguarded 5.1952 V, and a guard band spends its accuracy twice, once in the limit and once in the reading. ±2 mV is the requirement so that the rounded limits still pass | before measuring, read a calibrated reference, itself good to ±1 mV, set 4 mV outside each limit: 5.197 V, and 4 mV under the board's J8 LOW threshold (4.841 V for 0.5 m of AWG 32). Confirm both read as failing. A meter that cannot fail a value 4 mV outside the limits cannot enforce this row |
| Disconnection recorded as FAULT | unplug the BNC; confirm FAULT appears in the sync record |
| **Both BNC interfaces work in a floating box (Step 9f, ruling R-L60)** — on the battery only: **nothing on `J11`** (SWD) or any other earthed cable, observed with a **battery-powered or differential scope** only. First confirm the box floats: `GND`–`CHASSIS` reads **1 MΩ** (`R13`) on an ohmmeter with the packs out and both BNCs unplugged. Then, with both coaxes to `wl-sync` (its pull-up on `J5B` at 10 kΩ) and the box armed: a 199 ms manual command puts **~1.0 mA** through `U6`'s LED for the whole command (≈ 103 mV across `R17`), `REWARD_IN` goes HIGH for the whole command, a dose follows, and the witness at `wl-sync` stays LOW until the rotor moves; `GND` against `CHASSIS` stays within millivolts throughout. Repeat with the reward cable unplugged: the witness stays LOW, `GND` stays put. **Witness LOW — requirement: ≤ 0.65 V** (`wl-sync`'s 0.8 V V_IL less the 0.15 V guard band, §2.3; worst case at Toshiba's limits 0.40 V at 10 kΩ at 25 °C, 0.46 V at the 66 °C interior limit, 0.51 V aged ten years at 66 °C; 10 kΩ is the floor, a requirement, ruling R-L65). **Screen: ≤ 0.30 V** at 10 kΩ — a typical board reads ~0.22 V; a board between the screen and the requirement is inside Toshiba's limits and passes, and is recorded as atypical for the ageing row. (`hardware/spice/bnc_loops.py` predicts 1.01 mA, 0.22 V typical, 0 V.) | earth `GND` to `CHASSIS` through a 0.1 Ω link (as an SWD probe or scope ground does) and repeat: **every reading must be unchanged** — the fixed loops do not use `GND`. Then show that the measurement can see which return a loop uses: drive `J4`'s centre from a bench supply whose return is clipped to **board `GND`**, not to `J4`'s shell, and confirm **I_LED ≈ 0** (≈ 0 V across `R17`) — the LED's only return is its own shell, so a `GND`-referenced source lights nothing. *(This replaces "float a pre-Step-9f board", which no build will have; review M-3.)* |
| **Per-board input threshold (Step 9f; ruling R-L61; §4.1's CTR argument)** — on every board, drive `J4`'s centre from a bench supply **returned to `J4`'s shell (`CHASSIS`)**, through a series resistor stepped so the LED current rises from 0 in 0.05 mA steps (read across `R17`); record the current at which `REWARD_IN` goes HIGH. **Requirement: it switches at ≤ 0.5 mA**, at lab ambient **and again at the thermal row's hot soak** (CTR falls with temperature: Toshiba p.7, IC–Ta). Rank GB is **guaranteed** at the input's operating point (p.4: saturated CTR ≥ 30 % at IF = 1 mA, 6× the 4.9 % needed at 1.03 mA); this row **confirms** that the guarantee extends to the kiosk's bounded 0.613 mA (74AHCT1G126 VOH 3.8 V, VF at its maximum, `R17`/`R18` at +1 %; 8.2 % needed), with a 1.23× margin (ruling R-L66). A supply returned to board `GND` lights nothing — correct behaviour (the LED returns only to its own shell), not a failure. **Then a pulsed step (Step 9h review 1, M-1),** at lab ambient and at the hot soak: with the series resistor set for the measured switching current, send single 1 ms pulses (edges ≤ 1 µs) and scope the drive and `REWARD_IN`. **Requirement: each 1 ms command raises `REWARD_IN`** (§3.1's accepted minimum; turn-on at this current is only estimated, ~15–50 µs). Record ton (drive rising to `REWARD_IN` rising) and toff (drive falling to `REWARD_IN` falling, `U6` turning off into `R19`'s 100 kΩ); repeat toff at the deepest drive the board will see, 5.0 V through 100 Ω (`wl-sync`'s, ~1 mA), where saturation is deepest. **Requirement: toff ≤ 2.5 ms**, so §3.1's ≥ 5 ms LOW keeps 2× margin. §4.1's ≈ 2 ms is a typical curve at IF = 16 mA, and a part at Rank GB's 600 % maximum (`hardware/part-selection.md` §13.2) saturates deeper; only this measures it | with the LED current set to 0.3 × the measured switching current, confirm `REWARD_IN` stays LOW: a threshold that is not monotonic in current is not a threshold |
| **Witness CTR, temperature and ageing (Step 9f, ruling R-L60)** — `U9`'s LED is lit for hours (LOW is the armed idle state), and a phototransistor coupler's CTR falls with LED current-hours and with temperature. On the first board, at the thermal row's hot soak and at lab ambient, with a **10 kΩ** pull-up (the §2.3 floor, a requirement, ruling R-L65; until R-L65 this row used 4.7 kΩ) at `wl-sync`, measure the witness LOW at `wl-sync`'s pin. **Requirement: ≤ 0.65 V**, at lab ambient and at the hot soak (V_IL 0.8 V less the 0.15 V guard band; worst case at Toshiba's limits 0.399 V at 25 °C and 0.458 V scaled to the 66 °C interior limit, §2.3 — so a hot-soak reading above ~0.46 V is past even the scaled worst case and calls for the headroom measurement below before the board is accepted; aged ten years at Dt 0.5 the worst case is 0.511 V). **Screen: ≤ 0.30 V** at ambient (a typical board reads ~0.22 V); between the screen and the requirement the board passes and is flagged for the ageing re-measure. **Headroom, measured by `wl-sync`'s decoder, not a meter:** reduce `U9`'s LED drive (a series resistor added to `R22`) in steps until `wl-sync`'s decoder no longer reads a valid armed-idle LOW; the LED current at the last step it did, against the nominal 8.1 mA, is the board's CTR headroom. **Record it, and record the date: re-measure after 1000 h armed** to see how much of the headroom ageing has spent | at the first reduced drive the decoder rejected, confirm `wl-sync`'s record shows that state as **FAULT** (HIGH beyond `T_fault`, or the HIGH-with-short-LOWs event), not as an armed idle — a decoder that keeps reporting armed-idle on a line it cannot read as LOW would hide exactly the ageing this row exists to see |
| **Released witness leakage at `J5`, hot (Step 9h; rulings R-L66, R-L69, R-L71)** — the released HIGH is the receiver's pull-up less what leaks into `WITNESS_DRV`: `U9`'s dark current, `D5`'s (BAT54) reverse current and `TVS2`'s leakage. **No data-sheet row bounds their sum at the 66 °C interior** (`hardware/part-selection.md` §13.3: `U9`'s only hot row is ≤ 50 µA at 85 °C, alone over budget; `D5` and `TVS2` are stated at 25 °C only; scaled along the vendors' reference curves the sum is ≈ 18 µA), so it is measured, **on every board**. At the thermal row's hot soak and again at lab ambient, with the box disarmed and the line steady released (`U9`'s LED off, between announcements), feed `J5`'s centre from a 5.00 V bench supply through **10 kΩ, a 0.1 % part** (its tolerance then moves the 43 µA limit by ≤ 0.05 µA; Step 9i review 1, M-4) returned to `J5`'s shell, and read `J5`'s centre against the shell with a ≥ 10 MΩ meter; the leakage is (supply − reading) / 10 kΩ, with the supply read on the same meter rather than taken as 5.00 V. Record the interior temperature beside the reading; **if it is below 66 °C, carry the hot-soak leakage to 66 °C at Fig. 11.9's slope**, × 10^(0.0435 × (66 − T)) (×2 per 7 K, steeper than the BAT54's), and hold that figure to the requirement. **Requirement: ≤ 43 µA at 66 °C, i.e. ≥ 4.57 V on this fixture** — inside the kiosk's budget for this side (`wl-touchtrain` `hardware/part-selection.md` §15.4, `main` at 3e11dcf; its rulings R38(c), R39 and R71: its pull-up `R34` from +3V3 at the rail's low end, 3.2505 V, must hold the node above its SN74LVC1G17's VT+ max of 2.74 V, of which it keeps 7 µA for its own parts. Since its R71, `R34` is 10 kΩ 0.1 %, YAGEO RT0603BRB0710KL (its `hardware/carrier/carrier-bom.csv`), and §15.4 takes it at its +0.1 % end, 10.01 kΩ: **51.00 µA in all, 44.00 µA ours**, 43.95 µA once its ESD321's ≤ 50 nA is counted. Our 43 µA leaves it **about 0.95 µA, about 9.5 mV** at its node, and its R71 calls 43 µA a hard ceiling. Until Step 9k this row derived 43.5 µA from the 1 % part `R34` was before R71). Measuring at 5 V is conservative for a 3.3 V receiver: dark current rises with VCE (Fig. 11.9) and the BAT54's and TVS's leakage with reverse voltage. *Reported beside it, not the requirement:* `wl-sync`'s own bound is looser, ≈ 260 µA at nominal 10 kΩ — (4.75 − 2.15) V / 10 kΩ, its LVC541A's V_IH 2.0 V (`wl-sync` `hardware/datasheet-params.toml` `[sn74lvc541a]`, TI SCAS298O, VCC 2.7–3.6 V) plus the LOW's 0.15 V guard, at the 10 kΩ floor on a +5 V rail 5 % low (assumed: its witness input is not drawn yet). It shrinks with the pull-up, which is why the ask names the rail (§2.3, rulings R-L70, R-L70a): **10–47 kΩ to +5V** (43 µA leaves 2.73 V at 47 kΩ) and **10–18 kΩ to +3V3** (2.36 V at 18 kΩ), each over V_IH + guard, the floor 10 kΩ nominal with ±1 % allowed (R-L71). **A fail means the kiosk cannot see the released HIGH when the box is hot:** its Schmitt input keeps the LOW it had, so a dose in progress, a FAULT or a dead box reads there as armed-idle (`wl-touchtrain` notices only when 15 unwitnessed acks stop dosing). **Send every board's measured leakage and its soak temperature to `wl-touchtrain`**, passing or failing (they have no verified fallback receiver yet and decide on these figures, §14), and tell them before a failing board goes to them. **Each board's record carries, at the hot soak and at lab ambient** (their ask, `wl-touchtrain` `docs/wl-juicer-counterpart-note.md` r2 §3 at 3e11dcf, their ruling R71): the supply and `J5` readings as the meter shows them, **unrounded**; the meter's **model**, the range used and its input-resistance setting; its **resolution, which must be 1 mV or finer** on that range (1 mV is 0.1 µA on 10 kΩ); its stated accuracy on that range; the interior temperature; and the leakage computed from them, carried to 66 °C where it applies. *The fixture's own uncertainty (Step 9k), so a reading near 43 µA can be judged:* the leakage is the difference of the two readings over 10 kΩ, 0.1 µA per mV. (a) The 0.1 % resistor: ±0.043 µA at 43 µA. (b) The meter: each reading carries its own error e on that range (every term of its data sheet's accuracy: % of reading, counts, calibration state); taking the two as independent, the difference carries up to 2e, ±0.2 µA per mV of e, so **±0.40 µA** for a meter good to ±2 mV at 5 V (the class the `+5V_ABD` row above already asks for) and ±0.20 µA at ±1 mV. (c) The meter's input resistance draws `J5`/R_in through the 10 kΩ, which the formula counts as leakage: +0.46 µA at 10 MΩ and 4.57 V, one-sided and conservative, nil on a > 10 GΩ setting. **Soaked at or above 66 °C, (a) + (b) is ±0.45 µA** with a ±2 mV meter (±0.25 µA at ±1 mV), inside the 0.95 µA the kiosk's budget leaves over 43 µA: a reading of 43 µA is at most 43.45 µA, under its 43.95 µA. (d) Below 66 °C the carry multiplies the reading and (a)–(c) by its factor, and the interior temperature's own error adds ln 10 × 0.0435 ≈ 10 % of the carried figure per kelvin: **±4.3 µA at 43 µA for ±1 K**, more than four times the kiosk's headroom. So soak at 66 °C or above wherever the thermal row allows; a carried figure that close to 43 µA cannot be judged from the fixture and is sent with its uncertainty. **Pass rule (ruling R-L72):** a board passes only when its leakage at 66 °C *plus* the fixture's stated uncertainty is ≤ 43 µA — ±0.45 µA when soaked at 66 °C or above (±2 mV meter), and the carried uncertainty, temperature term included, when soaked below; a board that misses this on a cooler soak is re-soaked at 66 °C before it is failed, never passed on the carried figure alone. The design estimate, ≈ 18 µA, is the expected reading; ruling R-L65's earlier ~4.2 V (about 80 µA) would fail | with the box armed and idle (`U9` on), the same fixture must read a LOW (≤ 0.65 V): a fixture that reads high either way is not measuring `U9`. Then unplug the fixture from `J5` (supply, 10 kΩ and meter alone) and confirm 5.00 V within the meter's own error, so the leakage figure is the board's and not the fixture's |
| Prime/purge produce no phantom doses | prime for 30 s; confirm zero dose pulses recorded |
| **Priming at session start (added 2026-12-05, with the sensor deferred)** — before every session, prime **5–10 mL** through the line with `PRIME`: about one to two volumes of §8's delivery line (a 2.5 m run holds 5.0 mL), and the same 5–10 mL that published lab protocols run to clear air before calibration and before each session (`.superpowers/sdd/2026-09-12-wl-juicer/research-air-in-reward-lines.md` §1, §4). Stop only once fluid leaves the spout with no air visible in the translucent line. Bring refrigerated juice to room temperature first, since cold fluid outgasses as it warms (same note, §1) | start a session with the line deliberately purged to air and not primed, and weigh its first doses (singly, or in groups of five): they must come out **short**, because the first line volume's worth of doses fills the line instead of reaching the spout. A weighed check that cannot see an air-filled line cannot vouch for a primed one |
| **Gravimetric spot check, at the start of each day (added 2026-12-05)** — after priming, run **N = 20** doses into a tared vessel and weigh them (1.0 g at 50 µL/dose, so a 0.01 g balance resolves 1 %). Divide by N, convert by the fluid's density, and compare with §9's recorded µL/dose for that fluid and tube batch. **Tolerance: the dose CV measured by this table's first row** ("Dose repeatability, gravimetric, 100 doses"), the same dose CV the "Dummy block preserves calibration" row below uses, for the same fluid and tube batch. A day that fails recalibrates (§9) before any session and records the failure. Log every result: the research note's judgement is that the sensor is worth revisiting only if logged spot checks show unexplained per-dose shortfalls | run the spot check once with a deliberately worn or loosened tube, as the first row's control does, and confirm it **fails**. A spot check that passes a pump known to be short is not checking the dose |
| *(Only when the ABD05 is fitted; deferred 2026-12-05, §6.4.)* Unplugging the air sensor refuses arming | with the bypass link set, confirm it *does* arm and the capability flag clears — a bypass that changes nothing observable is not a bypass |
| **The unfitted, bypassed build (the first build, §6.4)** — J8 empty, dummy block fitted, bypass link set. Confirm the box arms, the announcement decodes with the air-sensor flag cleared (`air_sensor_fitted` false), and 100 doses at the sustained 2.88/s maximum all complete with `ARM` never withdrawn, while a scope on PA3 (`ABD_OUT` at the MCU) shows it swinging between H between doses and L in each `QUIET` window. That swing is what the bypass must ignore | remove the bypass link and confirm the box **refuses** to arm, the witness line stays FAULT, and the status line reports `why=air`. A build that arms with no sensor and no link is reading `ABD_OUT` as liquid |
| Configuration announcement decodes | change one DIP and confirm the decoded revolutions-per-dose changes with it |
| Supervisor cannot forge a dose | drive the announcement output continuously while armed; confirm **no** pulse reaches the witness line |
| **The witness reads FAULT while the MCU runs its boot loader (Task 8 review 1, I-1; ruling F-R18)** — the STM32's system-memory loader runs on an empty flash, and on every reset after the first programming until a power cycle (RM0454 §2.5); it puts pull-ups on PA2/PA3, PA9/PA10, PB6/PB7 and PB10/PB11 (AN2606 Rev 71 Table 106). On the first board, **with the flash empty**, power up and confirm the witness line reads FAULT (HIGH), `ARM_SW` LOW, and `QUEUE_OVERFLOW_CLR_N` HIGH. Then program the flash over SWD and **reset without a power cycle** (NRST or the debugger): confirm FAULT again for as long as the loader runs. On PB11 (`CFG_PULSE_MCU` before F-R18) the loader's I2C2_SDA pull-up drove the line LOW, "armed, healthy, idle" | temporarily strap `CFG_PULSE_MCU` to +3V3 through 33 kΩ (inside the loader pull-up's 25–55 kΩ range, typical 40 kΩ; the lower half, so the strap errs toward showing the failure) with the flash empty; the line must read LOW, which shows the check can see the failure |
| **The limit on doses (Step 9u, §3.1)** — a fluid catch under the spout, `GATED_STEP`, `REWARD_IN`, `ARM_SW` and the status line logged. Armed, then on a bench board force `QUEUE_NOT_EMPTY` HIGH, `REWARD_EDGE_P` HIGH (then send one request), `DOSE_START_POS` HIGH and `DOSE_END_N` HIGH, each on its own through 100 Ω. Pass: `ARM_SW` falls within 10 steps of the first step past the doses asked for, `why=limit`, and `PRIME`, `PURGE` and a DIP change do not clear it. Then a healthy box: 1000 doses, singly, in bursts of 15 and of 20, with a persist among them: never `limit` | the same with a generation 2 image: the doses go on |
| **TIM1 counts requests through a flash write (Step 9u)** — a debug image, disarmed: hold an erase in progress and send 20 pulses of 100 µs at 1 kHz into the reward port. Pass: `TIM1->CNT`, read over SWD, has gone up by 20 | the same pulses with the fiber out: 0 |
| **The ARM-gate tap follows the gate (firmware plan Task 9)** — `ARM_GATE_X` reaches PB14 through one unit of the +3V3 SN74LVC3G34 on the sequencer sheet and 1 kΩ (`ARM_GATE_TAP_MCU`). Armed, press `PRIME`: within 50 ms the status line shows `armed=0 why=gate`. On release, the witness record decodes Fault, then ConfigAnnouncement, before the box re-arms | short `ARM_GATE_TAP_MCU` to GND at the MCU pin (the 1 kΩ limits the buffer to 3.3 mA): the box never arms and reports `why=gate`. A capture in which the status line never shows `why=gate` is not reading the tap |
| **The STEP tap counts commanded motion (firmware plan Task 9)** — `STEP` reaches PD2 (TIM3_ETR) through the same buffer and 1 kΩ (`STEP_TAP_MCU`). 100 one-revolution doses raise `revs` by exactly 100. Then 10 s of `PURGE` raises it by 50 (±1; 10 000 steps at the 1 kHz `STEP_CLK`, plus the park's part revolution) | hold `STEP_TAP_MCU` LOW at the MCU pin, or lift the buffer's 1A pin and hold it at GND: `revs` must not move across 10 doses. A count that moves anyway is counting something other than `STEP` |
| **The bench timing test point is reachable and toggles (Step 9j)** — the IWDG rows (gate-sample-to-kick, kick-to-kick, the deliberate hang; firmware plan Task 13) are timed on `TP1` (`TP_BENCH`, red), PD0 through 1 kΩ (`R116`), with the analyser's ground on `TP2` (black, `GND`) beside it. On the assembled board, clip a grabber to each with the lid open. In a debug build that toggles PD0 at the gate's sample and at the kick, the analyser shows two edges in every pass, with a pass about every 1 ms. Firmware plan Task 14 decides which builds toggle it. A mains-powered analyser's ground earths `GND`, as an SWD probe does: not during the floating-box row | with the debug build running, short `TP1` to `TP2` through a 0 Ω jumper for 1 s: the pass keeps running (the status line continues), `TP_BENCH` reads 0 V, and removing the short restores the toggle, which shows that the 1 kΩ, not the pin, takes a slipped probe (≤ 3.5 mA, under DS12991 Table 19's 15 mA) |
| **No DC path from the computer's ground to the box (firmware plan Task 10)** — with the status cable attached and the USB-serial adapter plugged into the task computer, and the **coaxes disconnected (or wl-sync unplugged from mains)** for this measurement, so the building's earth cannot close a path through them (a false fail), measure the adapter's GND, and its USB shell, to the box's chassis and to internal 0 V. Both must read open: OL on a DMM whose top range is ≥ 40 MΩ. Internal 0 V ↔ chassis is itself 1 MΩ ∥ 10 nF (R13), so a meter that cannot see 1 MΩ cannot enforce this row | bridge 1 MΩ from the adapter's GND to chassis; the reading must show it |
| **The floating box stays floating with a mains-earthed laptop on the status cable (firmware plan Task 10, with Step 9f)** — box on batteries, isolated from everything else, a mains-powered laptop on the status cable: GND-to-CHASSIS still reads 1 MΩ (R13), and both BNCs still work (witness record decodes; the sync input is seen). **The pass reading means something only once the control has shown, on this rig, that laptop earth reaches chassis**: if nothing on the rig joins them (an unearthed wl-sync, the braid cut back), GND → GND_ISO → laptop earth leads nowhere and a broken isolation still reads 1 MΩ | tie the braid's far end to the adapter's GND, so laptop earth is on chassis, and bridge `GND_ISO` to the box's GND through 100 kΩ (at the isolator's VCC2 capacitor's GND_ISO end, C102 as generated today): GND-to-CHASSIS must fall to ≈ 91 kΩ (1 MΩ ∥ 100 kΩ). Then remove both |
| **The box behaves the same with the status cable attached or absent (firmware plan Task 10)** — deliver 20 doses with the cable absent, attached with the adapter unpowered, and attached and powered. The three witness records decode identically | with the bypass link fitted in one run, the capability flag must differ |
| **The status line is silent while the boot loader runs (firmware plan Task 10)** — on an empty flash, or after a reset before a power cycle, the isolated line idles HIGH and the host logs no line: it counts only lines that start `JUICER` with a valid CRC-8, and calls 2500 ms of silence unplugged or dead (AN2606 Rev 71 Table 106, Fig. 63: the loader sends nothing until 0x7F arrives on PA3). PA3 (`ABD_OUT_MCU`) idles HIGH and drops LOW in each QUIET window, which PRIME and PURGE can cause even in the loader; no plausible QUIET pattern forms 0x7F, and anything the loader sends is non-`JUICER` bytes | from a **5 V TTL** bench UART at 115200 8E1, its **GND on J8 pin 2** (the box's 0 V) and its TX on J8 pin 4 (`ABD_OUT`; the 33k/47k down-shift carries it to PA3 — a 3.3 V UART's HIGH would land at 1.94 V, under DS12991's 0.7 × VDDIO1 = 2.31 V), and not during PRIME or PURGE (QUIET kills the pull-up's rail), send 0x7F: the loader's ACK (0x79) must appear on the isolated line, proving the line is live — a host reading 8N1 sees it as one `y` — and the host must still log no status line. Safe: 5 V into a 10 kΩ pull-up to 5 V |
| **Pad ↔ contact on the status M8, before the cable's far end is wired (firmware plan Task 10)** — bench confirmation of the drawing (pad 1 = contact 1 brown VCC, pad 2 = contact 4 black TXD, pad 3 = contact 3 blue GND_ISO; part-selection §11.3): beep each core of the cut end to J12's pads 1, 2, 3 and the shell; the braid beeps to the box chassis through the coupling nut. Wire VCC, TXD and GND at the adapter from that | **unmate** the cable: braid-to-chassis must read open (a loosened nut still touches on its threads, so loosening proves nothing) |
| **The status link's host side, and a reversed cable (firmware plan Task 10 fix round 1, ruling F-R20; re-review 1)** — VCC2 (the isolator's pin 14, after the BAT54C) reads ≥ 2.62 V with the adapter's VCC at 2.97 V (part-selection §11.4), and the line's HIGH at the adapter's RX reads ≥ 0.7 × the adapter's VCC; lines decode. Then, with a current-limited bench supply in place of the adapter, reverse VCC and GND at the cut end for 10 s, **first at 3.3 V and then at 5.25 V** (the stressful case: −5.25 V on the array's VCC channel against its ±5.5 V, and the BAT54C's largest reverse bias): the supply's current stays at the BAT54C's leakage (µA), and VCC2 reads no lower than ≈ −0.2 V against `GND_ISO` (its clamp diode); with the cable restored the link works | (a) short the BAT54C's series diode (pin 1 to pin 3) with a clip: VCC2 must rise by its forward drop, ≈ 0.2–0.35 V, so the meter sees the diode. (b) Before reversing, at each voltage, put 10 kΩ across the supply's leads: the current meter must read ≈ 0.33 mA at 3.3 V and ≈ 0.53 mA at 5.25 V, so a µA reading is not a dead range |
| **The tube reset (firmware plan Task 10)** — a 1.5 s press does not reset; a 2.5 s press shows `revs=0` in the next line. The count survives a power cycle and a release-mode reflash | a 10 s press resets once |
| **The watchdog resets a hung supervisor to disarmed (firmware plan Task 13)** — armed, halt the core through OpenOCD (`halt`). OpenOCD's G0 configuration sets `DBG_IWDG_STOP` (bit 12 of `DBG_APB_FZ1` at 0x4001 5808, RM0454 Rev 5 §29.10.3), which freezes the IWDG while the core is halted; clear it (`mww 0x40015808 0`, or clear bit 12 alone). Within the IWDG timeout (**63.0–72.7 ms** (RL 66 at PR = 3: the owner's "Shorten the watchdog", 2026-12-19, built by ruling R-L104); 65.8–76.0 ms at RL 69) `ARM` must fall and the witness go HIGH. After the reset the witness record shows a re-announcement before any dose. The bit is reset only by a power-on reset, not by the IWDG's system reset, so power-cycle before the next row. The firmware never sets it (`tests/test_firmware_build.py`) | with the freeze bit left set, halt the armed core: no reset occurs and `ARM` stays HIGH for as long as it is halted, which shows the row can tell. **End the control with a reset (power-cycle), never `resume`** (Task 13 review 1, M-2): time.c's 2 µs base wraps every 131.072 ms and cannot count wraps it missed, so a core resumed after a longer halt reads the gap short, and the core's `long_gap` could miss a gap in which the gate went unread |
| **The motor's cut and the limit on `PRIME` and `PURGE` (Step 9u, §3.1)** — the spout in a measuring cylinder, `STEP`, `VREF`, `MOTOR_CUT_MCU` and the status line logged. (1) Force `PRIME_OR_PURGE_OR_PARK` HIGH through 100 Ω: `why=limit`, the pump still within 20 steps while `STEP` runs on, and `PRIME` pumps nothing. (2) With that stop standing, reset the MCU 20 times by `NRST` and 5 times by `wlj_debug_hang`: `VREF` never comes back for more than 1.5 ms, and the box never arms. Read the two kept words over SWD before and after (the RAM keeps them over a reset). Then switch off for 10 s and on: the stop is gone. (3) Hold `PRIME`: the pump runs for 120 s and about 20 mL, then stops, `why=prime`. Let go for a second: `VREF` back. Press again: it pumps, parks on the index and the box arms. The same with `PURGE`, then `PRIME`. (4) A healthy box over a day of doses, presses, DIP changes, resets and a `flash.py` update: `MOTOR_CUT_MCU` never rises | (2) with the kept words overwritten over SWD just before the reset: the stop is released, and found again in 14 steps. (3) with a generation 2 image: the pump runs on past 130 s |
| **The gate is never unread for 103 ms, and the watchdog never bites a working loop (firmware plan Task 13; ruling F-R13b)** — a debug build toggles PD0 (pad 38, `TP_BENCH_MCU`), on TP1 with ground on TP2, at the gate's sample in the read and again at the IWDG kick. **The analyser earths the box:** a mains-powered analyser grounded on TP2 ties the box's `GND` to earth, so this row is not run with the box floating (§12's floating-box row is separate). With a logic analyser, over **at least 10 000 passes**, persists (the counter log's page erase) and status lines included, in **every state, armed included**, record the longest **gate-sample-to-kick** and the longest **kick-to-kick**. Rule 1 (RL 66 at PR = 3: the owner's "Shorten the watchdog", 2026-12-19, built by ruling R-L104): gate-sample-to-kick + 72.71 ms (the timeout at the slowest LSI, 29.5 kHz, plus one period) < **76.3 ms**, the `PURGE` residual's floor (§6.1), so it must stay **under 3.59 ms** (the pass budget holds 2.0 ms: read 1.0, tick 0.5, write 0.5), which also keeps M-5's 103 ms far off; at RL 69 the bound was 103 ms and the limit 27.0 ms. Rule 2: every kick-to-kick **under 63.03 ms** (the timeout at the fastest LSI, 34 kHz, less one period; 65.85 ms at RL 69; the image's 43.65 ms leaves 1.44×); the persist pass, 40.625 ms at DS12991 Table 41's maxima (one erase and five programs; firmware plan Task 15 re-review 1, N-1), is its worst case (Task 4 review 1, H-1): record its figure and its margin to 63.03 ms (65.85 ms at RL 69) | in a `WLJ_DEBUG=1` build, write 5 to `wlj_debug_stall_ms` over SWD: the next pass busy-waits 5 ms between the read and the tick, and its gate-sample-to-kick must read 5 ms longer than the passes around it, which shows the toggles see a stall where rule 1 counts it |
| **The configured IWDG timeout took effect: the deliberate hang (firmware plan Task 13; re-review 3, M3-2)** — a `WLJ_DEBUG=1` build, armed. Write 1 to `wlj_debug_hang` over SWD (with `DBG_IWDG_STOP` clear, as in the watchdog row); the next pass hangs right after its kick, with no further kick and no tick. On the analyser, time the last gate sample (the toggle at the read, on PD0 (pad 38, `TP_BENCH_MCU`), on TP1 with ground on TP2) to the reset (`ARM` falling). **The analyser earths the box:** a mains-powered analyser grounded on TP2 ties the box's `GND` to earth, so this row is not run with the box floating (§12's floating-box row is separate). **Expect under 74.8 ms (74.71 ms at the slowest LSI) and over about 63.0 ms (the fastest)** (RL 66 at PR = 3: the owner's "Shorten the watchdog", 2026-12-19, built by ruling R-L104); at RL 69 it was under 78 ms (77.97) and over about 65.8 ms. Repeat it **10 times** and record each figure. A mis-programmed IWDG passes every other row; this is the one that catches it | a `WLJ_DEBUG=1 WLJ_DEBUG_IWDG_NO_UNLOCK=1` build writes PR and RLR without the 0x5555 key, so they keep their reset values (PR /4, RL 0xFFF: about 482–555 ms): `iwdg.c`'s read-back must refuse to start, so `ARM` never rises, no status line is sent, and the box resets about every half second. That control tests the read-back, not this row's timing, so there is a second (Task 13 review 1, M-5): a `WLJ_DEBUG=1 WLJ_DEBUG_IWDG_LONG=1` build programs RL 92, which the read-back accepts (a timeout of 87.5–100.9 ms), so it arms; ten deliberate hangs must each read **over 78 ms** on the analyser. A setup that reads them under 78 ms cannot tell a wrong timeout from the shipped one |
| **Ticks stay punctual while a frame plays (firmware plan Task 13; Task 12 review 1, M-3)** — a tick 2 ms or more after the one before (`FRAME_LATE_TICK_MS`) abandons the frame, so a box whose ticks are late in every lead never arms. Over **at least 100 frames**, read `wlj_pass_stats` over SWD: `late_in_frame` against `frame_ticks` must be **fewer than 1 in 100 000** (a lead plus two frames, about 8000 ticks, then passes with none 92 % of the time; at 1 in 10 000 only 45 %). Record the rate. Show also that the worst-case pass (read, tick, write, report) plus interrupt latency stays under 1 ms while a frame plays, on the toggles of the row above. If the count is ever nonzero, propose an abandon count on the status line through Task 17's interface note: the line's format is a strict interface, not a diagnostic | in a `WLJ_DEBUG=1` build, write 3 to `wlj_debug_stall_ms` while a frame plays: `late_in_frame` must rise by one, and the witness record must show the frame abandoned and the lead replayed |
| **CFG_PULSE's edges keep their widths (firmware plan Task 13; Task 7 review 1, I-3)** — the decoder accepts a field gap within 2.5 ms of 100 ms; HSI16's error over 0–85 °C (DS12991 Table 38: −1.85/+1.55 %) uses 1.885 ms of it, which leaves **J_edge + r_rec ≤ 0.615 ms** (about 0.1 ms for J_edge with an integer-millisecond recorder). The firmware writes the outputs at a fixed phase of each millisecond (`WLJ_WRITE_PHASE_US`, `main.c`), so J_edge should be microseconds. On the first board at lab ambient and at the thermal row's hot soak: scope `CFG_PULSE_MCU` against the millisecond (the toggle at the poll) over 100 frames and record J_edge, the spread of an edge's lag within one frame; read `wlj_pass_stats.late_writes_in_frame`, which must stay 0 (the static bounds from `firmware/tools/wcet.py` are its guarantee, rulings F-R24 and F-R25: at least 1.5× margin on each side of the write phase, read and policy half at most 500 µs before the 750 µs phase and the pass after the write at most 167 µs, with the peripheral waits Task 14 adds from citations or measurement; the bound includes no interrupt latency, so this count is the check on the board); measure the lead (≥ 1420.9 ms, the 1450 ms lead at HSI16's fastest over −40–85 °C) and the field gaps at the recorder. The operating range is 0–85 °C: over −40–85 °C the clock alone (2.93 ms) overruns the tolerance, and a colder box loses its announcements, failing safe | the recorder's own timestamp error, r_rec: feed it a 100.0 ms gap from a signal generator and record what it reads; a recorder that reads that gap wrong by more than 0.615 ms − J_edge cannot pass this row whatever the firmware does |
| **The pass's timing on the board, and the APB bridge (firmware plan Task 14; ruling F-R26)** — F-R25's 1.5× guarantee is **provisional until this row passes**: its static bound adds a per-access APB bridge cost (`APB_WAIT_CYCLES = 4`, `tests/test_firmware_build.py`) that is assumed, not sourced. With a `WLJ_DEBUG=1` image: (1) over at least 10⁵ passes, with frames playing and status lines streaming, read `wlj_pass_stats` over SWD; it passes if `max_ready_us` ≤ 500 (the read and the policy half, 1.5× to the 750 µs phase) and `max_tail_end_us` − 750 ≤ 166.7 (the tail, 1.5× to the next millisecond; µs from the start of the tick's millisecond, 2 µs counts), with `TP_BENCH_MCU` (PD0) on the analyser alongside, and `late_writes_in_frame` stays 0; (2) on TIM16 at PSC 0, time 1000 back-to-back `TIM3->CNT` reads, 1000 USART2 register writes and 1000 RAM loads: the per-access bridge cost is the peripheral loop's cycles less the RAM loop's, per access (the debug hook that runs these loops does not exist yet; bring-up owns it, `firmware/README.md` open items); (3) write the measured figure into `APB_WAIT_CYCLES`, citing this row, and the three 1.5× tests must still pass. Break-even is about 16 cycles an access before the write and about 8 after; above 8 calls for F-R25's levers. The static bound covers the release image only, so the debug image's timing is the `max_*_us` statistics (M-5) | with **no frame playing** (a 2 ms tick gap is `FRAME_LATE_TICK_MS` and abandons a frame), write 1 to `wlj_debug_stall_ms`: the next pass busy-waits 1 ms between the read and the tick, and `max_ready_us` must exceed 1000, which shows the statistic sees a long pass. The maxima are sticky: run this control last, or zero `max_ready_us` and `max_tail_end_us` over SWD after it and before (1) |
| **A persist while armed, mid-dose (firmware plan Task 15; ruling F-R28 (1), M-6)** — with a `WLJ_DEBUG=1` image, force a persist while armed and mid-dose (cross a 100-revolution boundary during a dose). On the analyser (PD0), the gate-sample-to-next-gate-sample interval across it must be **under 103 ms**; expected about 44 ms (kick-to-kick is bounded at 43.65 ms by `test_a_persist_pass_keeps_kick_to_kick_inside_the_iwdg_window`, plus a read; Task 15 re-review 1, N-1). Read `wlj_pass_stats` for the pass after it (`max_ready_us`, `max_tail_end_us`), zeroed over SWD before the persist; it counts in `late`, not in `late_writes_in_frame` | write 20 to `wlj_debug_stall_ms` on a pass with no persist: the interval must read about 20 ms longer than its neighbours, which shows the analyser sees a long pass. Then zero the `max_*_us` maxima over SWD before the persist is forced, or the control's stall is what the row reads |
| **One counter-log rollover, timed (firmware plan Task 15; ruling F-R28 (2), M-6)** — fill a page, or start from a dump near its end, and time the persist that rolls over, PD0 to PD0. As a boot's first append it is a guard pad then the rollover: **one page erase and five double-word programs, at most 40.625 ms** against DS12991 Rev 6 Table 41's 40.0 ms erase and 125 µs program maxima (Task 15 re-review 1, N-1); later in a boot, one erase and four programs | time an ordinary persist that does not roll over: it must read well under 1 ms, which shows the measurement separates an erase |
| **ECC errors in the counter log's mount (firmware plan Task 15; ruling F-R28 (3), I-1)** — inject a single-bit error and then a double-bit error into two slots of the current page (RM0454 Rev 5 §3.3.8 allows a second program of a written double word only with zero data; a program cut by a power loss is the other way). The box must mount and run, with the count from the last valid R record, and must not reset in a loop. This also settles ADDR_ECC's encoding (§3.7.6's 14-bit double-word offset, which `flash.c` uses, against §3.3.3's `[16:0]`) | put the double-bit error in the slot holding the last R record: the count must fall back to the R record before it, which shows the injection reached the mount |
| **The counter log's recovery, and its symptom (firmware plan Task 15; ruling F-R28 (4), M-3)** — a log whose mount resets the MCU in a loop shows as no status line, and wl-xcon reports the box **dead**; a reflash with `firmware/tools/flash.py` does not clear it, because it writes only the program region and never erases pages 30–31. The recovery is the explicit SWD erase of 0x0800 F000–0x0800 FFFF in `firmware/README.md`, outside `flash.py`, which **resets the revolution count to 0**. **The fault:** F-R28's ECC fix is meant to make a looping mount unreachable, so this row runs the symptom only if the ECC row above, or any log, produces one; otherwise it runs on a healthy log. **The run:** with a count of at least 100 revolutions on the status line, reflash with `flash.py`; it must report "counter log unchanged" with that count (both dumps whole, so the row cannot pass on a failed dump), and the next status line must show the same `revs=`. Then run the README's erase line: the next status line must read `revs=0` | the count surviving the reflash and falling to 0 only at the erase is the control: a reflash that erased the log, or an erase that missed it, fails one half. A `flash.py` that stopped at a failed dump does not count as a run |
| **What the witness shows for a dose in flight when ARM is withdrawn (firmware plan Task 4 re-review N-1; main-plan Task 9e item 4)** — during a 4-revolution dose, withdraw ARM mid-dose by each route (a DIP change while armed, the float, the battery on a bench supply) and record the witness line, `DOSE_ACTIVE` and `GATED_STEP`: **answered by the circuit since Step 9t: the dose aborts.** Pass: `DOSE_ACTIVE` falls with `ARM`, no `GATED_STEP` edge follows until a new request, and no second or partial dose appears at the re-arm; then the box asks for one `PRIME`, at once or after one whole, uncertified dose (§6.1). **Timing the battery route:** ARM falls on the battery only when a 1 s VBAT window closes (`VBAT_WINDOW_MS`) with at least 100 rested samples (`VBAT_MIN_SAMPLES`) averaging below 6.70 V, and a dose leaves no rested tick (none within 100 ms of a STEP edge, `VBAT_REST_MS`), so the samples are those taken before the dose. Drop the bench supply from 7.0 V to 6.50 V, command the longest dose the preset allows 0.5–0.9 s later, and repeat; an attempt counts only when `why=battery` arrives while the witness line is HIGH, and attempts where ARM fell before the dose are discarded. `tests/test_stop_discard.py` simulates it on the netlist; the board model (`tests/supervisor_board.py`) refuses the shape, having no encoder | the same DIP change while disarmed between doses: no witness pulse, and the frame re-announced |
| *(Only when the ABD05 is fitted; deferred 2026-12-05, §6.4.)* **Dummy block preserves calibration** | calibrate with the dummy block, fit the sensor, recalibrate; confirm the two agree inside the dose CV — this is the claim §6.4 rests on |
| **Hold transition, measured (Step 9e; a MEASUREMENT row, owner)** — capture phase current at full and at hold, the monostable tail after the last step, the hold ramp, VBAT around both transitions, and the current on a dose's first step (hardware/spice/hold_ramp.cir predicts 0.680 / 0.349 A, the ramp 90 % done 30–82 ms after HOLD rises, and VREF back within 5 % of full 0.56–0.71 ms after a dose starts). **What the tail must do (ruling R-L58):** (i) keep HOLD LOW through any operation, so it must exceed the ≈ 12 ms retrigger time plus the longest STEP pause inside an operation; (ii) never exceed about 100 ms (`VBAT_REST_MS`, and heat). A shorter tail harms neither. **Pass criteria (review 1, I-1 and M-4; R-L58):** measured **cold (about 25 °C)**, the tail lies in **65–100 ms**: about 80–92 ms typ with the BAT54 (87.5–99.6 ms without it, note [3]'s retrigger time; the leakage shortens it, §14), and the window is wide for the tolerance stack (270 nF X7R at −10 %, the last step's phase against the retrigger time, the diode's 25 °C leakage), against requirements of only > ~13 ms and ≤ 100 ms (re-review 1, N-2; R-L59). **A cold tail under 65 ms:** check R_EXT/C_EXT against their tolerance and D7/D8's leakage first, before anything is changed. Measured again **at the thermal row's hot soak** (interior at its limit), the tail is **≥ 30 ms** (left at 30 ms: a healthy board with −10 % C and a maximum-leakage diode can read ≈ 27–33 ms, but a false fail costs only the fallback diode, and the requirement is still met twice over), and scoping HOLD (U17 pin 4) **at that temperature** through a 4-revolution dose and through a PRIME of at least 10 s, **HOLD stays LOW throughout** (cold as well); and **no missed first step** after a hold, at 6.4 V with the tightest tube occlusion (§5.1's torque row). A HOLD rising mid-run is an owner question (a divide-down retrigger or a counter-based tail); a hot tail under 30 ms takes the fallback, a lower-leakage damping diode (§14). **Also probe `Q12`'s and `Q19`'s gates at full current for ringing on each step edge (Step 9n fix round 1, review minor 3): `R_gate` is 470 Ω, short of the 650–700 Ω Microchip's Fig. 4-4 reads for this load; a gate that rings more than one cycle takes `R_gate` to 680 Ω and the reversal share back to the owner** | jumper HOLD_G to GND; the current must stay at 0.68 A between doses |
| **Per-brand NP-F qualification, two samples per brand (Step 9e, row 2)** — usable Ah down to **6.70 V** (the cutoff since ruling F-R17; 6.55 V before) at 0.9 A, logged per pack brand. This prices F-R17's runtime cost, which is otherwise unpriced: no NP-F vendor publishes a discharge curve; ΔV across a 0.7 → 1.4 A step (settles §5.4's assumed 100 mΩ); off-charger voltage ≤ 8.45 V; the pack's own cut-off, recorded only; **and no USB or other port besides the NP-F terminals: a ported pack does not qualify (§7.3)** | a known 50 mΩ series resistor must read as +50 mΩ |
| **The dose increment at VBAT, per pack brand (Step 9e review 1, I-2; a MEASUREMENT row)** — on each qualified brand, scope VBAT across a dose, hold to full current, with one pack supplying; record the increment against §5.4's 135 mV (a 25 °C, cold-fuse figure on an assumed 100 mΩ). An increment above 135 mV eats the 16 mV left after the reading's 143.9 mV worst case (at an interior ≤ 40 °C and ≤ 1000 h of VREFINT drift) (`hardware/part-selection.md` §10.6; ruling F-R17) and goes to the owner with `VBAT_OFF_MV` | a known 50 mΩ added in the pack lead must raise it by ≈ 33 mV (0.664 A × 50 mΩ) |
| **SWIT S-7000F plate (Step 9e)** — contact and lead resistance at 1.5 A, measured wire gauge, insertion cycles, temperature rise | a shunt of known resistance in place of the plate |
| **OR hot-swap under a dose (Step 9e)** — pull and reseat each pack during doses: VBAT dip, no reset, and steady reverse current into the lower pack < 1 mA (shunt in each lead). **"< 1 mA" is the steady figure: averaged over ≥ 100 ms, taken ≥ 100 ms after the last transient** (Step 9g, R-L63 (d)). A scope on the shunts will also show transients, all expected. **The figures below are the Step 9g bench's, with the behavioural LTC4412HV** (`hardware/spice/power_path.py`), kept as an order of magnitude; with the LTC4414 (Step 9m) ADI's model gives the 0.26 V dose-end only (~18 mA for ~3 µs), and the high-into-low seat, the 0.20 V dose-end and hot removal are unsimulated (§7.3), so this row is their first measurement — record each transient's peak and duration: **seating a full pack into a box running on a low one**, ~5–6 A back into the low pack for 10–40 µs (its ideal diode's reverse turn-off; 10–20 µs with the SiRA01DP), while the new pack charges VBAT's bulk up to its own voltage through its lead and Q1 at ~16 A peak (Q1 is already fully on; the soft-start acts only at switch-on; fuse I²t 0.005 A²s against 9.4); **at a dose's end**, when the packs differ by ~0.17–0.28 V, up to ~170 mA into the lower pack for up to ~2–3.5 ms while its controller's gate slews (none outside that band); **a hot removal**, no reverse current into the remaining pack (the removed pack's own lead rings to ~1 A as its contact opens). None of these is the < 1 mA figure. **After a plate is rewired, check its polarity before the first insertion** (Step 9g fix round 1, M-6): a reversed pack now opens its fuse through the surge Schottky | jumper one ideal-diode FET's D–S; reverse current must appear |
| **Plate short with the other pack powering (Step 9e; controller LTC4414 since Step 9m, R-L75)** — the ideal diode's gate turn-off time, the VBAT dip, neither fuse opens; record whether logic resets (LTC4414 tG(OFF) ≤ 20 µs into 17 nF, 4414fc p.3; the SiRA01DP's Ciss is 3.49 nF). **Run it last, or on a hand-assembled spare** (review 1, M-7): it drives up to ~94 A back through the FETs, and under the lab's fab standard (5 boards, 1 assembled) the first board is the only assembled one. **With the LTC4414 (ADI's model, 1 kΩ gate resistors, Step 9g round 2): reverse peak ≤ 94 A at 10 nH, 65 A at 0.1 µH, 52 A at 0.2 µH, 33 A at 0.5 µH, 14 A at 2 µH; above 1 A for 4–32 µs; VCELL ≥ 5.7 V through the turn-off; GATE ≥ +3.9 V; then pack A takes over — unsimulated, the next row.** Fail, in addition to the three below: VCELL below 3.0 V (the LTC4414's minimum, 4414fc p.2). **The procedure (Step 9g, R-L63 (d); updated at Step 9m fix round 1, review 1 M-3):** scope the shorted pack's ideal-diode FET current with a current probe rated ≥ 150 A peak and ≥ 10 MHz on that pack's lead, plus PACK_x (≥ −0.81 V on the bench), VCELL, that FET's drain–source voltage and its controller's GATE pin (U5's pin side of R16); record the peak, **VDS(Q5) at the peak**, the width above 1 A, VCELL's minimum, GATE's lowest value (≥ +3.9 V on ADI's LTC4414 model), and **the lead's measured inductance** — the bench's figures hold for ≥ 10 nH, its floor (a shorter loop is not physically available through a plate, a JST VH contact and a fuse, but the measurement is what says so; at 10 nH the kept 1 kΩ circuit peaks at 93.8 A, 6 % under the fail line). *The record, not the procedure: the LTC4412HV this row was first written for (behavioural bench: 58–68 A at 0.2 µH, 70–78 A at 0.1 µH, 97 A at 10 nH, 20–32 A at 2 µH, VDS 2–6 V at VGS −3.4 to −3.7 V, 8–65 µs, VCELL ≥ 2.0 V and GATE near −0.6 V at the slow corner; ADI's LTC4412 model 2.27 V) is §14's, and is not this board's prediction.* **Fail: a peak above 100 A (the SiRA01DP's 150 A IDM / 1.5), PACK_x below −2 V, or a fuse that opens** (a fuse that opens means the event latched instead of recovering, §14) | none safe for this row; record the dip only |
| **Thermal, lid closed (Step 9e)** — VREF forced full (HOLD_G to GND) for 2 h at lab ambient; the pass devices' tab temperature must give Tj ≤ 125 °C (§5), and the enclosure's interior rise is recorded. **Measure the air at the motor too (Step 9n, ruling R-L81): it must stay at 50 °C or less**, the motor's stated ambient maximum (D9032.003 p.2), in this run, in a 2 h run at hold, and in a 2 h run of doses at §7.4's worst-case rate. Place the probe in free air 10 mm from the motor body, and log the case temperature as well. If it is over 50 °C, the box is outside its design whatever the pass devices read. **The interior temperature at the MCU and the VBAT string feeds back into the VBAT budget** (Task 8 review 1, I-2; ruling F-R18): `hardware/part-selection.md` §10.6 holds at ≤ 40 °C. If the measured interior exceeds 40 °C, recompute §10.6's temperature terms (VREFINT tempco, the string's TCR, the warm FETs and fuse) at the measured figure and take the result to the owner with `VBAT_OFF_MV` (the review's re-run: E = 152.3 mV at 60 °C, 155.8 mV at 66 °C, before the FETs' own growth above 40 °C). The MCU's supported range is **0–85 °C** (§4.3): a measured interior outside it is outside the design, whatever this row's other figures say. **At the end of the 2 h run of doses, hot, probe `Q12`'s and `Q19`'s gates for ringing on each step edge** (Step 9n Part 1 re-review, old minor 3), as the "Hold transition, measured" row does cold: the MCP6002 driving the gate through 470 Ω (`R71`, `R82`) is a compromise against Microchip's 650–700 Ω (§5.1); if the gate rings hot, fit 680 Ω and take the reversal share to the owner | a hold run must come out about 1.7 W × 17.3 K/W, 30 K, cooler at the pass devices' junctions |
| **Pack A's takeover after a plate short, LTC4414 (Step 9m, R-L75)** — run with the plate-short row, on the one assembled board: pack A at ~6.0 V, pack B supplying at 8.45 V, short pack B's plate, and scope VCELL, VBAT, pack A's lead current (shunt) and U4's GATE (pin side of R15) from the short until pack A carries the box. ADI's LTC4414 model stops where pack A's controller starts to conduct, so this is unsimulated. **Expected: VCELL ≥ ~4.75 V** — pack A's 6.0 V less its SiRA01DP's body diode (VSD ≤ 1.1 V at −5 A, Vishay 75510 p.2) and ~0.15 V of fuse and lead — then rising to pack A's voltage as U4 enhances Q2; record VCELL's minimum, the time to steady state and whether logic resets. **Fail: VCELL below 3.0 V (the LTC4414's minimum, 4414fc p.2) or a fuse that opens.** A minimum between 3.0 V and 4.75 V is not the body-diode floor: record it and take it to the owner | short pack B's plate with pack A unseated: VCELL must collapse (no supply), so the measurement can see a takeover that does not happen |
| **Two packs sharing, LTC4414 (Step 9m, R-L75)** — both packs seated within ~20 mV of each other, at hold and at dose current: record each lead's current (shunts), VCELL, and both GATE pins for ≥ 1 s at each load. Both controllers regulate (4414fc Figure 5, p.11), so the load should split by the two leads' resistance, with no oscillation on GATE or VCELL. ADI's LTC4414 model simulated symmetric sharing at hold only (switch-on, both packs at 8.4 V: 0.40 A each, no oscillation); **sharing at dose current and sharing with the packs unequal were never run**; a plate short while sharing was run (the `share_L*` rows, from 7.4 / 7.4 V) and found no operating point. All three are unsimulated (review 1, M-2; re-review 1, N-1). **Fail: a sustained oscillation on either GATE pin or on VCELL, or either lead's current reversing (into a pack) by more than the < 1 mA steady figure of the hot-swap row** | pull one pack mid-dose: its lead current must fall to zero and the other's carry the whole load |
| **`packs=` against a meter (Step 9e)** — three voltages per channel; within the VBAT string's own tolerance. Below **3.00 V** means no pack or a blown fuse (1.00 V until Step 9m fix round 1, ruling R-L76); an empty slot reads up to ~0.50 V at 25 °C and ~1.55 V at 66 °C from data sheet maxima (§7.3; 0.3 V with the LTC4412HV). Record an empty slot's figure cold and after the thermal row's hot soak; **an empty slot ≥ 2.00 V at the hot soak goes to the owner** (the threshold's margin is then under 1 V) | pull pack B; it must read < 3.00 |
| **Runtime, two packs, worst-case profile (Step 9e)** — §7.4's 2 × C_usable / 0.93 A | — the measured Ah of row 2 must predict it |
| **Rig noise floor, pump cycling vs. idle** | — see §14 |

> **Removed at Step 9n:** the requirement to set the AMT112S encoder to 400 PPR before the first dose.
> The Boxer encoder has a fixed 200 PPR, and §6.1 is re-derived for it.

Board-level order of operations follows `wl-shook/docs/lessons-for-future-projects.md` §11:
spec and decisions register; part selection from primary sources; footprint sanity
(courtyard-encloses-pads, borrowing its `tests/test_placement.py`); schematic, ERC and
netlist contract tests on topology *and* absolute values; placement then geometry tests;
routing with preferred layer directions; pour checks that the fill is one region, then DRC
from the board; procurement check with real part numbers; bring-up checks that name what has
never been measured.

**One footprint warning inherited and already paid for:**
`wl-shook/docs/wl-sync-bnc-warning.md` records that
`Connector_Coaxial:BNC_PanelMountable_Vertical` has a 15.24 mm annular pad around a 9.65 mm
drill sitting 12.7 mm off-centre, **outside its own courtyard** — on `wl-shook` it landed a
hole through two op-amps and no courtyard-based check caught it. Use a PCB-mount part: **Amphenol
RF 112487**, a right-angle bulkhead BNC, on this repository's own land
`wl-juicer:BNC_Amphenol_112487_RightAngle_Bulkhead`. *(Changed 2026-12-12 by the owner. It was the
vertical Amphenol RF 112404 on `BNC_TEConnectivity_1478204_Vertical`, whose axis cannot pass through
the wall that `J12` uses. The nut now clamps the shell to the wall, which is §7.2's 360° bond.)*
**Since 2026-12-13 (the owner; Step 9n Part 2): Cinch/Vitelec VBM511-1502** on
`wl-juicer:BNC_Cinch_VBM511-1502_RightAngle_Bulkhead`, because its drawing prints the seat (8.42 mm from the
centre pin) and the 112487's did not (design-review BL-31). The 112487's land is gone.

---

## 13. Cost

> **Step 9o Part A (2026-12-14), accepted by the owner on 2026-12-16 (€732.20; €629.79 after R-L96).** DigiKey BE, at 1, excluding VAT.
>
> - **Added: €216.87.**
>   - The three HFBR parts: €87.31.
>   - The HFBR-4411Z nut-and-washer kit: €126.62. It is a pack of 100; three are used.
>   - The FETs, 43 Ω resistors, 0.1 % divider, 74HC14 and passives: €2.94.
> - **Removed: €63.33.**
>   - The two VBM511-1502: €29.14.
>   - The M8 receptacle and cordset: €22.12.
>   - The ferrites: €4.90.
>   - The TLP291s, ISO7710, TVSs, clamps, beads and resistors: €7.17.
> - **Net: +€153.54, to €696.61 priced.** Without the nut kit, if an equivalent 3/8-32 nut is
>   accepted, it is +€26.92.
> - **Still unpriced:** the dust caps, the fiber cables and the insulated mount. The BNC shims are
>   gone.
> - **Each peer's own fiber parts are theirs:** a transmitter and a receiver at wl-sync, a
>   receiver at the PC.
> - **Fix round 1 (review 1; ruling R-L94): +€57.55, to €754.16 priced.** Fix round 2 changes
>   nothing priced.
> - **Accepted by the owner on 2026-12-16** (design-review, "Owner's answers since the sign-off,
>   2026-12-16"), through the controller's question dialog: "accept, but look for a different nut or alternative port first, that seems excessively expensive (unless it includes nuts for more than one device)". **€732.20 priced
>   is accepted** (the nut kit from Farnell). The nut stayed open for a cheaper nut or another
>   port.
> - **Ruling R-L96 (the controller, 2026-12-16), the nut:** €629.79 priced: the accepted €732.20 less the HFBR-4411Z kit (€104.66) plus three C&K 472706201 nuts (€2.25). This reduces the figure the owner accepted on 2026-12-16 by €102.41. Broadcom
>   AV02-3593EN allows wall + nut + washer ≤ 5.1 mm, so three C&K 472706201 (2.29 mm), fitted
>   without the washer at ≤ 0.8 N·m with a torque stripe, fit any wall ≤ 2.81 mm (M4's pass; the drawing's
>   thickest is 2.80). The kit is bought only for a wall above that; the spot-face option is dropped.
>   - The lit-width filter: `R218` 10 kΩ (+€0.09) and `C214` 10 nF C0G (+€0.18).
>   - The caps, now chosen: L-com DSTCP-RSTADPTN, metal, on the reward port (+€51.84) and two
>     Essentra EFA02-43-002 on the transmitter ports (+€5.44).
>   - **The nut (ruling R-L96, superseding R-L95's measurement rule):** three C&K 472706201, no
>     washer; the HFBR-4411Z kit only for a wall above 2.81 mm (the drawing's thickest is 2.80). See below.
> - **Step 9o Part B (2026-12-16): +€40.00, to €669.79 priced, for the owner to accept**
>   (`hardware/procurement-check.md` §12; design-review, "Changes since sign-off, Step 9o Part B").
>   - The insulated mount, chosen: 4 × Keystone 25534 nylon 6/6 standoffs (M4 × 20, DigiKey
>     36-25534-ND, €1.04 each): +€4.16.
>   - 8 × M4 × 10 A2 pan head (TR Fastenings, Farnell 1420039, a pack of 100): +€6.52.
>   - The reward cap's lanyard screw and washer, and H5's bond: from packs already bought, €0.00.
>   - One loose HFBR-1414TZ for M12 (DigiKey 516-2039-ND, €29.32; re-review 1, R2-m2): +€29.32.
>   - **Still unpriced:** the fiber cables (the site's), the plate and bracket, the M3 × 4
>     countersunk, and any port shim (floorplan §2.2).
> - **Step 9p (2026-12-19): €641.50 priced** (`hardware/procurement-check.md` §13; design-review,
>   "Changes since sign-off, Step 9p").
>   - Ruling R-L102 drops M12 and its loose HFBR-1414TZ: −€29.32, to **€640.47**.
>   - The stall hold: `U208` SN74LVC2G08IDCTRQ1 (DigiKey 296-36980-1-ND, €0.85) and `C215` 100 nF
>     (€0.18): +€1.03.
>   - **Unpriced:** the seating fixture SF1 (made by PCBWay's CNC service from `fixture.step`, or by
>     the lab; PCBWay quotes CNC by hand). No port shim is planned with it.
> - **Step 9t (2026-12-24): +€1.19, to €642.69 priced** (computed, `tests/test_bom.py`)
>   (`hardware/procurement-check.md` §14): `U209` SN74LVC1G08DBVR and seven 0603 parts (§3.1), +€0.68; the motor cut-off, `Q203` and `R223` (§4.2), +€0.52.
>   The owner approved the cut-off on 2026-12-24, on a question that gave this total.
> - **Step 9v (2026-12-24): +€15.81, to €658.50 priced** (computed, `tests/test_bom.py`): the one-press `PURGE` button `SW10`, APEM IPR1SAD2.
>   The owner chose the button on a question that did not name a price; the controller's estimate was roughly €10.

The stated budget is "no more than a few hundred euros". Estimated by class, not quoted:

| | € |
|---|---|
| OEM stepper peristaltic head + low-inductance NEMA-11 motor | 60–120 |
| Linear drive (2 × op-amp, sense, pass MOSFETs, H-bridges) | ~25 |
| Pass-device heatsinks (Step 9e): 2 × Boyd 531002B02500G (US$6.63) + 2 × Sil-Pad 900S (US$0.68) | ~US$15 |
| Rotor encoder, reservoir float switch | ~10 |
| Air-sensor slot: keyed connector, filtered LDO, polyfuse, TVS, printed dummy block | ~8 |
| Dose sequencer (74HC logic, crystal, DIP) + supervisor MCU | ~12 — **stale; see below** |
| ~~Input optocoupler, isolated output, clamps~~ **Step 9o: fiber links, 2 × HFBR-1414TZ + HFBR-2412TZ (€87.31 at 1), FETs, 43 Ω, 74HC14, HFBR-4411Z nut kit (€126.62)** | ~~about 8~~ **~216** |
| 2 × NP-F L-series 2S packs, port-less, any qualified vendor (third-party US$23–62 each, battery pass 4) + an off-box NP-F charger (price unresolved) | ~50–125 + charger |
| 2 × SWIT S-7000F NP-F plate (~US$28 each, retailer listing) | ~55 |
| Battery entry: 4 × feedthrough (US$12.76), 2 × fuse + holder (US$1.51), 2 × LTC4412HV (US$7.11), 2 × SI4435DDY (US$1.21); DigiKey, 2026-12-06. **Step 9m:** the controllers are now 2 × LTC4414IMS8#TRPBF (US$7.57 each at 1, DigiKey 2026-12-08). **Step 9g:** the three FETs are now SiRA01DP (US$2.46 each, DigiKey 2026-12-07; round 0's SiR167DP was US$1.91), plus 2 × MBRS540T3G (US$1.06), Q1's soft-start (100 kΩ, 100 nF, 10 nF; ~US$0.42) and 2 × 1 kΩ gate resistors (US$0.10); qty 1 (`hardware/part-selection.md` §12) | ~US$71 (Step 9e) + ~US$8 (Step 9g), + ≤ ~US$8 (Step 9m) |
| LDOs, passives, misc | ~30 |
| 2 × BNC (Cinch VBM511-1502 since 2026-12-13, €29.14 the pair; the Amphenol RF 112487 from 2026-12-12, €19.08), panel parts, 2 × SS union, tubing | ~55 |
| Panel switches SW1, SW8, SW9 and their leads (added 2026-12-12): €27.41, with the headers €30.34; SW10 (Step 9v) €15.81 | ~46 |
| 4-layer PCB, 5 off (175 × 138 mm since Step 9n Part 2 fix round 5) | ~30 |
| Die-cast aluminium enclosure + quick-release lid (since 2026-12-13 priced: Multicomp Pro HQ011EMS, €54.57, with its gaskets) | 35–55 |
| **Base build, sensor slot fitted but empty** | **~320–420 before Step 9e; not re-totalled** (the Step 9e rows above are US$ quotes in a € table, and the pack and charger lines are ranges; Task 11 totals it) |
| **+ SONOCHECK ABD05.56, dropped in later or at build** | **+150–350, quote required** |
| **Total, fully populated** | **~470–770** |

> **The `~€12` sequencer line is stale and has been since Task 9c's fix rounds began, and
> it is recorded here rather than quietly adjusted.** It was estimated against a sequencer
> and witness stage of **34** 74xx packages. Fix round 3 took the project to 41, fix round 4
> to 44, fix round 5 to 45 (one `74HC74`, the freshness synchroniser) and Task 9d Step 8g to
> **46** (one `74HC74`, NEAR — placed as W′'s index hold and rewired as NB under ruling R-L43,
> with no part added; its inverter and OR are spare units). Counted off the
> regenerated schematic at Step 8g: 46 `74xx` packages and 60 100 nF capacitors. (This note
> used to say "plus 77 decoupling capacitors"; at Step 8g's base the schematic held 59 of
> 100 nF, and nothing found by that count reproduces 77.) At jellybean 74HC/74LS prices a package
> is roughly €0.20–0.50 in ones, so the logic alone is now nearer €15–25 than €12 — not a
> budget gate against a "few hundred euros" ceiling, but the line no longer means what it
> says, and the growth arrived a few packages at a time with nobody adding them up.
> **Task 11 owes this table a reconciliation against the actual BOM**, not just a price for
> the parts it happens to list.
>
> **One part number is fixed ahead of Task 11, and confirmed (ruling R-L47; the owner's
> confirmation, ruling R-L50): every `74HC74` is TI's `SN74HC74`, SOIC `SN74HC74DR`** — all nine placed positions
> (U32, U33, U34, U35, U38, U45, U46, U48 and NEAR's U49), and any added later. The reason is
> timing, not price: TI publishes th = 0 (SCLS094F §6.7, at 2, 4.5 and 6 V, 25 °C and
> −40..85 °C), which bounds the hold paths into IDX_TICK that U33's own clock launches (the
> reload and `PARK` paths) by causality; Nexperia's 74HC74 needs 3 ns, which no published
> minimum delay covers. The timed model already runs TI's envelope (ruling R-L40), and its
> 25 ns pulse-width floor puts Step 8e's max+tw cry-wolf figure at 3–28 ns, not at 28 ns (§6.1). **Source: Newark,
> part 33AH4877** — 857 in stock on 2026-12-06, US$0.403 each at 10 (the owner's choice; the
> element14 API the same day reports the same 857 and price, and its warehouse breakdown shows
> Newark's US warehouse at 0 with a 343-day lead and the UK warehouse at 13 357, so the parts
> are not on a US shelf). DigiKey the same day: `SN74HC74DR` Active, normally stocking,
> but 0 on hand with a 26-week manufacturer lead time; the tube `SN74HC74D` is Obsolete. **No
> alternates are listed**: `SN74HC74QDRQ1` keeps th = 0 but its −40..125 °C figures
> (PRE/CLR → Q 69 ns, CLK → Q 50, tW 30 ns) lie outside the timed model's envelope, and TI's
> `CD74HC74` needs th = 3 ns, the hold the part was fixed to avoid. The schematic's symbols
> carry the value `74HC74` only, as every other part's do; the MPN is the BOM's.
> **Since Step 9n Part 1b there are ten** (GL's `U203`). **Supply:** the line has been PCBWay turnkey under
> NO SUBSTITUTION since the 2026-12-08 sign-off (BL-22); the owner's answer of 2026-12-13, given the stock,
> keeps the tenth part on the same footing, and a shortage, or any substitute PCBWay proposes, goes back to him. Stock that day: Newark 442, DigiKey 0; ten per board
> (`hardware/procurement-check.md` §9).

> **Task 11 (BOM lock, 2026-12-08): the reconciliation, presented for the signer and not
> absorbed.** The full figures are in `hardware/procurement-check.md` §5. The BOM is
> `hardware/juicer/juicer-bom.csv`. All prices are DigiKey DE, € excluding VAT, at one board's
> quantity.
>
> - **What could be priced comes to €382.17** (US$429.97 at DigiKey US; €378.78 before fix
>   round 1, R-L79):
>   - parts PCBWay assembles, €129.76;
>   - the four feedthroughs, €45.32;
>   - hand-fit parts, €19.07 (since fix round 1 the pass devices and heatsinks are hand-fit);
>   - harness, €52.95;
>   - motor, ferrites and gasket, €135.07;
>   - plus 9 × SN74HC74DR at Newark, US$3.63.
> - **Add this table's own figures for the lines still unpriced** (packs €50–125, plates ~€55,
>   PCB ~€30, enclosure €35–55, float switch ~€4). That puts **the base build at about
>   €556–651 or more**, still before:
>   - the pump head;
>   - the charger;
>   - tubing and unions;
>   - PCBWay's assembly charge, which this table never carried.
> - **On these figures the base build is above the ~€320–420 written here.** Whether it is
>   still "no more than a few hundred euros" is the owner's call at sign-off (design-review
>   BL-23).
> - **The largest single difference is the motor.** NEMA11-13-01D-AMT112S is €125.66 alone,
>   against €60–120 for head and motor together.
> - **The counts, taken off the sheets at Task 11, replace Step 8g's:**
>   - **47** 74-series packages (46 74HC/HCT and one SN74LVC3G34) on four sheets;
>   - **103** capacitors, **73** of them 100 nF;
>   - the logic costs €17.25 at DigiKey plus US$3.63 at Newark.
> - The rows above are left as they were written, so the gap stays visible.
>
> **Owner decision, 2026-12-08 (Task 11 sign-off, design-review BL-23): the higher base
> build cost is accepted.** The figures above stand as the budget; the witness logic that
> drove most of the growth stays.
>
> **Since then (2026-12-12):** right-angle bulkhead BNCs and the panel switches, both the owner's
> decisions, add €42.11. €424.37 is priced, and the base build is at least about €598–693
> (design-review, "Changes since sign-off").
>
> **Step 9n (2026-12-13):** the pump, with its motor and encoder, is **€180.99**, and 1 m of tube €4.94. They replace
> the €125.66 motor and its €40.49 encoder cable, and they include the **pump head, which no total above
> did**. With the new drive parts, crystal and index gate the priced BOM rises by **€13.12, to €437.49**
> (design-review, "Changes since sign-off"), and with Step 9n fix round 1's select headers and encoder input
> protection (three shunts, two headers, a CD74HC14M96, two TPD2E1B06, three 1 kΩ, four capacitors) by €3.19 more,
> **to €440.68**. The base build is then at least about €614–709, excluding VAT and Boxer's shipping.
> Step 9n Part 1b's GL adds €0.27 of passives, **to €440.95**, and one more `SN74HC74DR` (US$0.42, priced
> outside the € total as the other nine are). **The owner accepted the cost on 2026-12-13**: +€3.19 (encoder
> ESD, filters and shunt headers) and +€0.27 (GL's passives), a total of €440.95 plus the extra `SN74HC74DR`.
>
> **Step 9n Part 2 (2026-12-13), for the owner to accept:** the VBM511-1502 BNCs (+€10.06 against the
> 112487), the HQ011EMS enclosure as a priced line (+€54.57; §13's €35–55 estimate retires) and the Parker
> gasket removed (−€4.51, the box has its own), **to €501.07 plus the extra `SN74HC74DR`**: **accepted by the owner on
> 2026-12-13**. Fix round 2 adds the owner's mounting (option A: plate, pump bracket, standoffs and their
> screws), **+€44.48** for the priced hardware, the plate and bracket cut to drawing and unpriced [A]: **€545.55
> plus the extra `SN74HC74DR`**, **accepted by the owner on 2026-12-13**; the plate and bracket stay unpriced until
> quoted. Fix round 3 adds the BNCs' stainless shim rings (12, unpriced [A]: no distributor lists them) and changes
> nothing priced. **Fix round 4:** the standoffs' screws shortened so the two in each
> never meet (M3 × 4 pan, M3 × 5 countersunk) and the posts' ST3.5 replaced by M3.5 thread-forming screws,
> **+€5.37, to €550.92 plus the extra `SN74HC74DR`**: **accepted by the owner on 2026-12-13**. Fix round 5's
> 138 mm board (the owner's answer to I-6) changes nothing priced; the 4-layer PCB stays ~€30 for 5. Fix round 6
> shortens the countersunk standoff screw to M3 × 4 (Keystone prints no standoff tolerance; at ± 0.1 [A] the M3 × 5
> could meet the pan head), a line no distributor checked lists, so unpriced [A]: **€543.07** priced (−€7.85). The base build is about **€684–759** with the mounting hardware, the plate, bracket and shims to
> add when quoted (design-review, "Changes since sign-off, Step 9n Part 2", fix rounds 2 and 3).

**The air sensor is the single largest and least certain line** — and the only unquoted one.
Decision 14 makes that a schedule problem rather than a budget gate: the base build stands
on its own at ~€320–420, and the sensor drops into a slot that costs ~€8 to reserve, with no
rework and no recalibration when it arrives (§6.4). *(2026-12-05: the sensor is deferred, so
the first build is the base build, slot fitted but empty. The quote no longer gates
anything; §6.4's preconditions do.)*

If the quote comes back unacceptable, the thing to revisit is decision 8 (ultrasonic vs.
optical), not the rest of the design — and revisiting it means accepting air detection that
works for juice or for water but not reliably for both.

---

## 14. What this design does not know

- **Step 9o Part A (2026-12-14), the fiber links.**
  - **The receiver's start-up glitch is unpublished.** So is its maximum propagation delay and
    pulse-width distortion; 1 µs is assumed.
  - **No light level has been measured** at any length.
  - **The response to ambient light at an open port is unmeasured.**
  - **The dust caps' opacity at 820 nm is unpublished.** The reward port's cap is solid metal,
    opaque by its material; §12's ambient-light row tests it with a torch.
  - ~~**`CHASSIS` needs a conductor to the enclosure**~~ **Fitted in Part B** (§7.2: H5, a clamped
    plated hole; BL-39 closed). Its resistance is unmeasured; §12's bond row measures it.
  - **The draw added by the witness LED is calculated, not measured.** So are the ~0.8 W it adds
    to the box's heat (§7.4) and the LED's junction temperature (about 78 K over the interior).
    Its ageing at that duty is unpublished; §12 measures it hot and after burn-in.
  - **POR's width (about 27–58 ms) is calculated** from R54 × C60 and the HCT14's VT+; §12
    measures it.
  - **The lit-width filter's corners are a timed model**, not a measurement; §12's filter row
    measures them. It rejects an isolated short pulse, not chatter.
  - **The witness's onset after the first commanded step is a bound, not a measurement** (up to
    one step for a rotor in step, §2.2). The "ready" (60 ms) and resync (350 ms; 200 ms until fix round 5) rules rest on it;
    §12's "longest lit gap" row measures it.
  - **The HQ011EMS's wall at the ports is taken from the drawing** (Step 9q, R-L107): 2.80 mm at most, and
    the C&K nut without a washer fits ≤ 2.81 (ruling R-L96), 0.01 to spare. A wall out of the drawing's
    tolerance would need the HFBR-4411Z kit.
- **Step 9o Part B (2026-12-16), the ports in the wall.**
  - **The three ports' seat on the wall at every tolerance corner is not shown** for three ports
    soldered rigidly to one board (floorplan §2.2): a middle port can stand 1.23 mm off the wall
    soldered by hand, 0.30 against a seating bar. It holds only with the bar, M7 measured, and M4
    ≤ 2.50 mm at the cut-outs (a ≤ 0.30 shim). The body's pin-to-face tolerance (± 0.25) is assumed:
    Broadcom prints none. **Step 9p: the owner chose "PCBWay, with our fixture"** (BL-43): the
    fixture SF1 gives ± 0.653 at the box drawing's ± 0.3, inside the slots' ± 0.9 (Step 9q; they gave
    ± 0.6 before, and a measured M7 was required), and its
    0.05 feeler check at PCBWay is the gate, because whether every port reaches the plate inside its
    pins' ± 0.19 float at every tolerance corner is not shown (floorplan §2.2).
  - **The insertion is calculated** from the drawings (138 and 140 mm both insert); the dry fit checks it.
  - **Whether the nose's bayonet lugs pass the keyed cut-out is not shown** (review 1, I-1; BL-44).
    AV02-3593EN draws them 8.4 across, in line with the thread's flats, against the cut-out's 8.0 flats;
    read literally they interfere by 0.2 mm a side, and the drawing (not to scale, no lug tolerance)
    does not show whether the part does. **Step 9p (ruling R-L102): the owner keeps Broadcom's 8.0**
    (BL-44 closed) and M12 is dropped; if a port's lugs stop at the first fit, that cut-out's flats
    are filed to 8.8 (floorplan §2.4), with no new part.
  - **The anode copper's area (132 mm² a layer) has no published target**; §12's hot-soak row measures
    the LED's launched power.
- **Settled by the controller, not the owner (ruling R-L95, 2026-12-14, on review 1's triage).**
  Keep the ≥ 5 ms command gap; 50/125 µm fiber (wl-xcon to agree); "ready" is the witness level
  (A), with the status line's `armed` / `why` as the reason channel (B); three fibers; against
  ambient light the metal cap and unplugging at the box first, no further guard; the receiver's
  start-up is accepted on §12's bench row; the runtime (6–9 % less) and heat (~0.8 W) are
  accepted; the insulated mount's part is chosen in Part B; the earth check takes §7.2's form;
  `CHASSIS` is bonded to the enclosure (required); and the enclosure is **not** bonded to the
  booth shield, which would undo the insulated mount. The owner accepted the cost on 2026-12-16
  (§13), with the nut still open; left to the owner: the welfare review's signature.

Included because a spec that lists only its strengths is itself a check that cannot fail.

- **Nothing has been fabricated, assembled or measured.** Every figure here is derived or
  from a datasheet. Not one is a measurement.
- **The EMI claim is unmeasured.** §7.1's magnetic-coupling estimate is arithmetic on a
  plausible field. The only test that counts — recording the rig's noise floor with the pump
  cycling versus idle — requires hardware that does not exist.
- ~~**No pump head or motor has been selected.**~~ **Closed 2026-09-12 by Task 1.** Motor:
  NEMA11-13-01D-AMT112S (§5.1). *(Replaced at Step 9n: the Boxer 9QX, pump, motor and encoder in one,
  €180.99 and available.)* Pump head: a currently-sold pumphead states 0.05 mL/rev at
  1.0 mm ID in its own documentation, so §5.2's geometry is satisfiable off the shelf. The
  fear this entry recorded — that the two constraints could not both be met — turned out to
  rest on §5.1 being mis-stated rather than on the market; see §5.1's correction block.
  **What remains open:** three vendors' stepper-head catalogues could not be read from this
  environment (JS-rendered), so the head is shortlisted rather than locked, and one
  alternative motor's figures are unverified because the vendor site refused connections.
- **The SONOCHECK is not priced or quoted.** Its version is now resolved (ABD05.56, from the
  ordering table against §8's 2.4 mm OD tube), but cost is still estimated from class. This
  is the reason for decision 14 rather than an argument against the part.
- **The pump has not been run (Step 9n).** There is no bench test first: the first assembled board is the test
  (owner, 2026-12-13). What Boxer does not state, and what this design assumes or infers:
  - **The torque the head needs.** The motor runs at 0.68 A against its rated 1.0 A, with an average current
    of 83 % of that at an empty pack by §5.1's formula (79.5 % with the slowest coil). Its holding torque is known only by the **inference** that it is a SOYO
    SY35ST36-1004A. The failure is detected and not silent (§2.2), and §5.1's two fallbacks can be soldered in.
  - **The width of `Z` and where its edges sit.** The logic is safe at any width. It loses doses after a ring if
    `Z` is three counts or wider and ungated, and the gate helps only up to four (§6.1, §12).
  - **How hot the motor runs in the closed box.** Boxer gives 80 °C as its largest rise and +50 °C as its highest ambient.
  - **The tube's life** at this speed and occlusion. The revolution counter and the daily spot check watch it.
- **The drive's stability and headroom are simulated, with the makers' limits and not with the makers' models
  of every part** (§5.3, `hardware/spice/phase_drive.py`). §12 measures the current and its step response.
- **The step clock's oscillator is calculated** (§4.2): Nexperia does not state the inverter's output resistance, so it was swept.

- **The EMC rule set does not cover the enclosure.** `kicad-happy:emc` states plainly that it
  "cannot account for enclosure effects (shielding, apertures, seams)" and catches ~70% of
  common board-level mistakes. So SS7.2's whole shielding and bonding scheme, SS7.5's lid
  gasket, and the stainless unions are outside anything the analyzer will check. The bring-up
  test with the lid off and the union bond lifted is the only evidence they do anything.
- **Step 9e's battery (two NP-F packs, R-L55/R-L56) rests on things no maker publishes.**
  - **Supply: Sony's own NP-F970 is out of production.** Sony Japan's NP-F970 compatibility
    page (sony.jp/handycam/products/NP-F970/compatible.html, read 2026-12-06) marks it
    "生産完了" (production ended) and "現在 ソニーストアでの取り扱いのない商品です" (not now
    carried by the Sony Store); the controller's source for the same finding is
    store.sony.com.au. So the design is to the NP-F L-series **format**, and names no pack
    (§7.4, §13): any vendor that passes §12's per-brand rows.
  - **Port-less availability per brand is unconfirmed.** The owner requires packs with no
    USB or other port (§7.3). Retailer listings (B&H, Adorama, 2026-12-06) show SmallRig 4073
    and 3823 7.8 Ah NP-F packs without USB, alongside USB-C variants (SmallRig 4469, 4576,
    4577) that do not qualify; no maker document was read for any. Confirm per brand at
    procurement. If the pool shrinks to one vendor, §7.3's weaker fallback applies.
  - **NP-F pack protection is vendor-claimed only**: no vendor publishes thresholds. The
    supervisor floor and the per-pack fuse are the documented protection (§5.4).
  - **No NP-F vendor publishes a charge voltage** (8.45 V is assumed), **an internal
    resistance** (§5.4's 100 mΩ is assumed), **usable capacity** (§7.4's 80–90 % is assumed)
    **or a short-circuit current** (bounded at ≤ ~250 A by the fuse's own 33.75 mΩ cold
    resistance, under its 1000 A interrupting rating).
  - **The SWIT S-7000F plate has no maker datasheet** for its contact rating or wire gauge;
    retail listings conflict on dimensions. §12 measures it.
  - **The sealed enclosure's interior temperature is unknown**, and the limit is 50 °C at the
    motor (§5). The pass devices allow 51 °C at 4.26 W continuous.
  - **The battery-entry feedthroughs put 4 × 10 nF from 0 V to chassis** at RF, 50 nF with
    the single-point reference's 10 nF, 5× what it alone gave (§7.2): an open EMC question for the layout review.
  - **A plate short with the other pack powering** (Step 9m: the controller is now the LTC4414,
    ruling R-L75; the text from here to the recommendation below is the Step 9g record, for the
    LTC4412HV, and why it was replaced) is fed for the LTC4412HV's reverse turn-off
    (13/22 µs at 1 nF; not specified at the SiRA01DP's 3.49 nF): VBAT may dip and reset the
    logic, in the safe direction (ARM withdrawn). §12 records it. **Step 9g (R-L63, and fix
    round 1, R-L67):** the reverse peak (≤ 97 A simulated at 10 nH of lead) is inside the
    SiRA01DP's 150 A IDM, its junction stays ≤ 72 °C from 66 °C by Vishay's own RC networks,
    and the Schottky holds PACK_x above −1 V. What remains that the documents do not settle:
    - **The FET choice is a trade, stated (review 1, I-4).** The plate short's depth is set by
      the FET's gate charge: the slower the controller turns the FET off, the further VCELL
      falls. The SI4435DDY (Ciss 1.35 nF) kept VCELL at 3.2–3.7 V but has a 50 A IDM; round 0's
      SiR167DP (4.38 nF, Crss 460 pF) took it to 1.7–2.0 V and latched without the GATE
      junction; the SiRA01DP (3.49 nF, Crss 70 pF), chosen for this, takes it to 2.0–2.7 V at
      the controller's slow corner (2.8–3.9 V typ, ≥ 4.2 V fast) and recovers in every case.
      **No candidate with a maker's model keeps VCELL ≥ 2.5 V at the slow corner**, so for
      microseconds the LTC4412HV is below its documented 2.5 V operating range, and what it
      does there is the behavioural model's assumption (`hardware/spice/ltc4412hv_behavioural.lib`)
      — and, since round 2, ADI's own model's, which also goes below 2.5 V and also recovers.
      In its favour, the GATE pin's current is far lower than with the SI4435DDY (2–6 mA at
      every corner) or the SiR167DP (4.1 mA).
    - **The LTC4412HV's GATE pin is pulled below its −0.3 V absolute minimum, at the slow
      corner.** While VCELL is below the controller's range the FET's Cgs drags GATE below GND:
      **slow corner down to −0.61 V at ≤ 0.14 mA through the 1 kΩ (−0.68 V and 1.3 mA without
      it); typ corner ≥ +0.3 V, no current; fast corner never below GND**, for microseconds, in the bench's
      model of the pin's substrate junction (GCL, which ADI does not document; without it the
      pin floats to −0.77 to −0.84 V with no current). **ADI's own model (round 2) differs:** it
      holds the pin at ≥ −1 mV — no voltage excursion — but the pin then sources up to
      0.71 mA through the same 1 kΩ (0.83 mA with the SiR167DP), about 5× the behavioural
      slow corner's 0.14 mA. The Step 9e sheet did the same at 2–6 mA. 4412hvfs
      rates neither the current nor the duration: its "Protection" paragraph (p.8) covers pins
      shorted within their absolute-maximum limits, and only VIN and SENSE are protected from
      negative voltages. **The 1 kΩ series resistors (R15, R16; review 1, I-5)** limit the
      current, not the voltage — no value holds the pin above −0.3 V:

      | Series R (SiRA01DP, slow corner) | GATE current, 0.2 / 0.1 / 2 µH | GATE minimum | VCELL minimum, 0.2 / 0.1 / 2 µH | Feed above 1 A, 0.2 / 0.1 / 2 µH |
      |---|---|---|---|---|
      | none | 1.31 mA / < 1 µA / 0 | −0.68 / −0.47 / −0.10 V | 2.26 / 2.38 / 2.73 V | 31 / 40 / 64 µs |
      | **1 kΩ (the sheet)** | **0.14 mA / < 1 µA / 0** | −0.61 / −0.46 / +0.16 V | 2.15 / 2.38 / 2.73 V | 41 / 40 / 64 µs |

      Typ and fast corners, the peak, hot-plug and both dose-end cases are unchanged by it.
      With the SiR167DP review 1 measured 4.1 → 0.40 mA, VCELL 2.21 → 1.85 V and 38 → 51 µs at
      0.2 µH; 4.7 kΩ and 10 kΩ lengthened the feed 4–6× for little more. An external clamp was
      rejected: every Schottky low enough to hold −0.3 V leaks more than IG(SRC)'s 1 µA minimum
      when warm, which the data sheet says holds the gate at its clamp and so voids the
      reverse-current guarantee. §12's plate-short row records GATE.
    - **The latch, and whether a fuse ends it within the FET's rating (review 1, I-2).** Without
      that junction, round 0's SiR167DP latched at the slow corner (0.1–1 µH): the controller,
      below its operating range, left the FET on and the healthy pack fed 20–23 A through both
      fuses (660–770 % of rating). Neither FET is enhanced in that state: Q2 dissipated
      **17.9 W** (VGS ≈ −1.6 V, VDS 0.78 V at 22.9 A) and Q5 **13.1 W** at 0.2 µH (23.2 W at
      1 µH), not the ~10 W round 0 wrote. Littelfuse's MINI 297 opens within 0.1 s at 600 %
      (REV11042021) — typically at its melting I²t, 9.4 A²s / 23² ≈ 18 ms. Vishay's RC networks
      for the SiR167DP, from the 66 °C interior, put Q2 at 141 °C after 18 ms but **198 °C after
      0.1 s**, past the 150 °C maximum (Q5 at 23 W: 163 °C after 18 ms). **So a latch is inside
      the FET's single-pulse rating only at the fuse's typical time; at its maximum, in a hot
      box, it can cost the FET as well as the fuse.** That was one reason the SiR167DP was
      replaced. **The SiRA01DP does not latch** in any case the bench runs, with or without the
      junction — but were it to latch at the same dissipation it would fare no better (186 °C
      after 0.1 s at 17.9 W), and the evidence that it does not is a behavioural model below
      the controller's documented range. Each **feedthrough (10 A rated, CTS 4400-093LF) would
      carry ~23 A for up to 0.1 s in a latch, and CTS publishes no pulse rating.** ADI's own
      LTC4412 model (round 2, below) does not latch either, with the SiRA01DP or the SiR167DP —
      below the range, that too is a model's behaviour.
    - **Step 9g round 2 (ruling R-L67 (5)): ADI's own models, and the residual stays.** ADI's
      encrypted LTC4412, LTC4414 and LTC4416 models run in LTspice through `power_path.py`'s
      `CONTROLLERS` (`--round2`; `tests/test_ltspice_power_path.py`, which skips without
      LTspice 26's CrossOver bottle and fails instead under `WLJ_REQUIRE_TOOLCHAINS=1`); each
      first reproduces its own data sheet's tG(OFF)/tG(ON) at that sheet's test load. On this
      sheet ADI's LTC4412 **takes VCELL below 2.5 V too — 2.27 V on its typical part (0.5 µH),
      below 2.5 V for up to 5.1 µs — and recovers in every case** (§7.3 has the figures). ADI's
      model is one typical part; its gate-load stand-in for a slow part raised the minimum
      (2.29 V) and lowered the peak, so it bounds nothing (review 1, I-2). **At the slow corner
      the only figure remains the behavioural 1.98 V, ~0.2 V above the ~1.8 V where ADI's model
      stops turning the FET off.** So the excursion is in the maker's model, not only in ours,
      and the recovery is in both; but below 2.5 V both are models of what 4412hvfs does not
      document. **The residual does not close on a document; it stays, with §12's plate-short
      row, run last on the one assembled board (M-7).**
    - **Recommended at Step 9g round 2; made at Step 9m (ruling R-L75): the LTC4414 for U4 and
      U5.** On the same bench ADI's LTC4414
      turns the shorted pack's FET off 6–37 µs after the short with VCELL never below 5.70 V
      to that point — ≥ 2.7 V inside its 3.0 V minimum — in 14 of its 18 plate-short runs
      (every inductance of the typical part, 0.1–2 µH of the gate-loaded stand-in, three
      without R15/R16) — because it can: its tG(OFF) is ≤ 20 µs into 17 nF (4414fc p.3), the
      LTC4412HV's ≤ 22 µs into 1 nF (4412hvfs p.3). In those runs the reverse peak is no
      higher (≤ 94 A at 10 nH, 33 A at 0.5 µH against 54 A) and the feed shorter (4–32 µs
      above 1 A against 21–63 µs). ADI's two models agree on switch-on (T90 7.16 ms, Q1
      1.30 A, both).
      **What the bench could not show.** Every LTC4414 run stops where pack A's controller
      starts conducting (VCELL falling through ~6 V, 15–140 µs after the short), so
      a counted run claims the turn-off only: under `turn_off()` (ruling R-L74) the shorted
      FET's current is below 0.1 A and its VGS above −1.5 V, held ≥ 5 µs before the run
      stopped, and VCELL's figure is its minimum over the whole window to that point — the
      last simulated point, not the event's minimum. Pack A's takeover is not simulated; its
      FET's body diode conducts whatever its controller does, so VCELL should then sit no more
      than one body-diode drop below pack A's 6.0 V, less ~0.15 V in its fuse and lead — an
      estimate, not a run, and still far above 3.0 V (review 1, M-5). Two LTC4414s sharing
      through a plate short (the `share_L*` rows, from 7.4 / 7.4 V) find no operating point
      (Gmin stepping, 600 s); so do the 10 nH stand-in run and the 0.20 V dose-end run, and the
      high-into-low hot-plug stalled 13 µs after the seat: those three rows, like the three
      sharing rows, have no result. Symmetric sharing at hold did run, at switch-on (Step 9m
      review 1, M-2); sharing at dose current and with the packs unequal were never run
      (re-review 1, N-1). What it costs: an MSOP-8 (LTC4414IMS8, I grade, −40 to
      125 °C, 4414fc p.2) in place of each TSOT-23-6 — a new symbol, since KiCad's library has the
      LTC4412 but not the LTC4414, a new footprint and pinout (1 STAT, 2 CTL, 3 GND, 4/5 NC,
      6 SENSE, 7 VIN, 8 GATE; 4414fc p.2), and Task 12's placement; the generator,
      `tests/test_power_path.py`, §7.3, part-selection §12 and the BOM; quiescent current
      31 µA typ / 60 µA max per controller against 11 / 19 µA (4414fc p.2, 4412hvfs p.2),
      drawn from each pack even with the box OFF; a GATE clamp of 8–9 V against 7 V (inside
      the SiRA01DP's −20 V); and "limited" reverse-battery protection (4414fc p.1), which no
      longer matters since a reversed pack opens its fuse (M-6). U4/U5 keep their refdes;
      R15/R16 become optional (with the LTC4414 the GATE pin never falls below +3.9 V, and the
      counted runs without them reach VCELL 5.82 V). The owner rules on the change before
      Task 12's placement freeze; until then the LTC4412HV and this residual stand.
      **The owner ruled it on 2026-12-08 (R-L75) and Step 9m made it** (§7.3): U4/U5 are
      LTC4414IMS8#TRPBF on this project's own symbol and MS8 land, wired as 4414fc's Figure 5;
      R15/R16 are kept (§7.3 gives the evidence); no reference designator moved. That retires
      the LTC4412HV residual above — VCELL below the controller's range, its GATE pin past
      −0.3 V, and the latch question — as a property of this sheet; it stays as the record.
    - **Step 9m's own residuals (ruling R-L75).** (1) **Pack A's takeover after a plate short
      and two packs sharing are unsimulated** with the LTC4414 (above); the takeover's expected
      floor is ~4.75 V on pack A's body diode. §12 has a row for each, on the one assembled
      board. (2) **An empty slot reads up to ~0.50 V at 25 °C and ~1.55 V at 66 °C on `packs=`**
      (ILEAK, IDSS and IGSS into the 40 kΩ string at data sheet maxima, no credit for the
      Schottky; §7.3). Fix round 1 (review 1, I-1) found the commit's "~0.6 V, ~0.4 V to
      spare" used the previous FET's IDSS, which put the hot case on the 1.00 V threshold;
      **ruling R-L76 raised the reader's threshold to 3.00 V**, an interface change wl-xcon
      must adopt. 4414fc's ILEAK maximum is a 25 °C figure; the hot one is extrapolated as
      2× it against p.4 G04's typical +12 %, and §12's `packs=` row measures it hot. (3)
      **The controllers draw up to ~0.12 mA together whenever a pack is seated, box OFF
      included** (31/60 µA each, against 11/19 µA): packs come off the box between sessions.
      (4) **R15/R16 cost reverse peak** with the LTC4414 (65 against 49 A at 0.1 µH; at 10 nH
      the kept circuit peaks at 93.8 A, 6 % under §12's 100 A fail line, and no run without
      them exists there; §7.3). The owner may remove their function by fitting 0 Ω in the same
      places, with no renumbering (review 1, M-5).
  - **Whether an NP-F pack's charge-overcurrent protection trips on a hot-plug's reverse
    pulse is unknown** (Step 9g, R-L63 (e)): seating a full pack into a box running on a low
    one drives ~5–6 A back into the low pack for ~20–64 µs (bench 20–40 µs; the verification
    ~64 µs). No NP-F vendor publishes its protection thresholds or delays (§5.4). If it trips,
    the low pack drops out and the new one carries the box — safe, but §12's hot-swap row
    should note any pack that goes silent after a reseat.
  - **A box left ON drains both packs** at the 50 % hold (~0.7 A). Checklist only (§11.3).
  - **The hold timer's tail depends on temperature through its damping diode.** Nexperia's
    74HC123 sheet (Rev 10 §12.3, Fig 15) recommends a Schottky across R_EXT for a large C_EXT,
    so both large timers (270 nF hold, 220 nF guard) have a BAT54 (review 1, M-3; R-L57). Its
    reverse leakage adds to R_EXT's few-µA charging current: Nexperia's BAT54 sheet (Rev. 5,
    Fig 2) shows ~0.3–0.5 µA typical at 25 °C and tens of µA at 85 °C (Table 7 max 2 µA at
    25 V, 25 °C). On a simple charging model the hold tail is ~10 % short at 25 °C, ~20 % at
    40 °C, and could fall toward the ~12 ms retrigger time at 85 °C; the guard's 50 ms shortens
    the same way. **Accepted (ruling R-L58):** the BAT54 stays, as Nexperia's §12.3 asks; a
    shorter tail harms neither of its two jobs (HOLD LOW through an operation; no more than
    about 100 ms). §12's hold row measures the tail cold (65–100 ms) and at the hot soak
    (≥ 30 ms, HOLD LOW through a dose and a PRIME). **Fallback, if the hot row fails:** a
    lower-leakage damping diode. The guard's hot window is §6.4's precondition (g).
  - **The hold timer's retrigger is not per step** (§6.1): 74HC123 note [3]'s ≈ 12.1 ms
    retrigger time against STEP's 1 ms. Expected benign (HOLD LOW through a run), unverified.
- **The BNC loops' panel-ESD protection rests on a rating, not a residual (Step 9f; fix
  round 1, ruling R-L62).** R-L60 replaced the BAT54S clamps to `+5V`/`GND` with single
  BAT54s to each loop's own shell. §7.5 ES-001 states the threat (8 kV IEC 61000-4-2), and a
  positive strike on a centre pin meets the BAT54 reverse-biased at **VR 30 V** (Nexperia
  Table 5; no avalanche or ESD rating) — on the input through `R17`'s 100 Ω, on the witness
  across `U9` (below its 80 V VCEO). Without a TVS that 30 V was the binding positive rating
  on both lines. *(An earlier version of this item said no source states a threat; §7.5
  does.)* So each line now carries a Bourns **CDSOD323-T08L** beside its BAT54, cathode on the
  line, anode on the loop's return (§4.1's table: VWM 8 V, ±8 kV contact, ≤ 2 µA, 1 pF typ,
  VC ≤ 13.4 V at 1 A). **What remains unknown:** the data sheet gives no clamping voltage
  under the IEC waveform itself (~30 A first peak at 8 kV), only 18.3 V typical at 15 A
  (8/20 µs), so whether the BAT54 stays under 30 V for the first nanosecond depends on the
  TVS's placement (ES-001: within 10 mm, short to its own shell) and is not documented. `R17`
  and `R23` (0603, 100 Ω) also see the strike's voltage across them; their pulse rating is
  the EMC review's to check. Task 16's ESD test is the evidence.
- **The input's CTR is guaranteed at 1 mA, not at the kiosk's 0.613 mA (Step 9f; ruling
  R-L61; bounded figure Step 9h, R-L66).** `U6` is Rank GB: saturated CTR ≥ 30 % at IF = 1 mA,
  VCE = 0.4 V, and VCE(sat) ≤ 0.3 V at IC = 0.2 mA (Toshiba p.4) — 6× the 4.9 % the input
  needs at 1.03 mA. The kiosk's bounded worst case, 0.613 mA (§4.1), needs 8.2 % and sits
  below the guaranteed point; §12's per-board row confirms it on every board, at ambient and
  at the hot soak, and 0.613 mA is 1.23× that row's 0.5 mA. *(Until fix round 1 this item
  said no rank is guaranteed at ~1 mA; that is true of Rank Y, which has no row below 5 mA,
  and false of GB.)* The fallback, if a board fails the row, is a logic-output coupler.
- **OPEN CROSS-REPO RISK: the released witness HIGH at 66 °C is not covered by any
  data-sheet guarantee (Step 9h fix round 1; ruling R-L69).** `wl-touchtrain`'s kiosk allows
  this side **44.00 µA** of leakage into its pull-up `R34` at 66 °C, 43.95 µA once its own
  ESD321 is counted (its `hardware/part-selection.md` §15.4, `main` at 3e11dcf:
  VT+ max 2.74 V at a 3.2505 V rail, 7 µA its own, `R34` taken at 10.01 kΩ, the +0.1 % end of
  the 10 kΩ 0.1 % YAGEO RT0603BRB0710KL its ruling R71 fits). This side promises **43 µA**
  (ruling R-L71), which leaves the kiosk **about 0.95 µA, about 9.5 mV**; its R71 makes 43 µA
  a hard ceiling, and §12's fixture uncertainty (±0.45 µA soaked at 66 °C) fits inside that.
  *(Until Step 9k this item derived 43.5 µA from the 1 % part `R34` was before R71.)* On `J5`'s released
  line, `U9`'s dark current is guaranteed only at 85 °C, **≤ 50 µA — alone over the 43 µA**;
  `D5`'s BAT54 (≤ 2 µA) and `TVS2` (≤ 2 µA) are guaranteed only at 25 °C, so by guarantee the
  sum at 66 °C has no bound at all. Scaled along the vendors' own reference curves it is
  **≈ 18 µA** (`U9` 7.5, `D5` 8.3, `TVS2` 2 assumed; `hardware/part-selection.md` §13.3),
  25 µA inside the budget — the basis `wl-touchtrain`'s ruling R39 designs to; the unscaled
  rows, 82 µA, would put its node at 2.35 V, below 2.74 V. **What this side can promise is a
  per-board measurement:** §12's hot-soak row, ≤ 43 µA carried to 66 °C (≥ 4.57 V on the
  5 V / 10 kΩ fixture). A failing board does not go to the kiosk without telling
  `wl-touchtrain`. If boards fail, the levers are a lower-leakage clamp than the BAT54 (its
  scaled 8.3 µA is the largest term) and a lower-leakage TVS — a redesign, not made here.
  **Each side's action if boards leak more than expected:** ours is the redesign above, and
  `wl-touchtrain`'s is a receiver with a lower guaranteed V_IH, but **it has no verified
  fallback receiver yet** (its ruling R72; its `hardware/part-selection.md` §15.4 and
  `docs/wl-juicer-counterpart-note.md` r2 §3, at 3e11dcf): the SN74LVC1G34 is withdrawn
  (SCES519O's 10 ns/V input-edge limit against `U9`'s ~150 µs release), the SN74LVC1G14
  gains nothing, and the **SN74AUP1G17 is under evaluation**, with three items open (no
  VT+ row at 3.3 V, so its threshold at their rail is unbounded; its input-edge requirement;
  its drive into what their `WITNESS` feeds). They decide on our per-board figures, before or
  at their bring-up, which §12 feeds with every board's raw readings, meter and soak
  temperature. `wl-sync`'s bound is held by asking for the pull-up
  by rail (rulings R-L70, R-L70a, R-L71; §2.3): **10–47 kΩ to +5V, 10–18 kΩ to +3V3**, under
  the 60.5 kΩ and 22.9 kΩ at which a 43 µA leak would spend its margin (≈ 260 µA and
  ≈ 99 µA at nominal 10 kΩ). A receiver with a higher threshold computes its own ceiling;
  `wl-touchtrain`'s sits at its 10 kΩ.
- **The TLP291's orderable has moved on, and the cited data sheet is marked "Not
  Recommended for New Design" (Step 9f; review M-7).** The schematic value is
  `TLP291(GB,E)`, after the 2014-09-22 data sheet this spec cites — whose pages carry a
  "Not Recommended for New Design" watermark (visible on p.7). DigiKey (2026-12-06) lists
  the single-channel part as the `(SE` series; for Rank GB, **`TLP291(GB,SE`** and
  **`TLP291(GB-TP,SE`** (tape and reel) are both **Active**. **Step 9h read Toshiba's current
  `TLP291(SE` data sheet, 2026-09-30 Rev.3.0** (the "Sep 2026" document on Toshiba's product
  page; DigiKey still links the 2019-07-08 one). Every figure §2.3 and §4.1 rely on is
  unchanged: Rank GB CTR ≥ 100 % at IF = 5 mA; saturated CTR ≥ 30 % at IF = 1 mA, VCE 0.4 V;
  VCE(sat) ≤ 0.3 V at IC = 0.2 mA, IF = 1 mA and at IC = 2.4 mA, IF = 8 mA; VF ≤ 1.4 V at
  10 mA; VR 5 V; IF 50 mA; −55 to 110 °C; dark current ≤ 50 µA at 85 °C. It publishes no
  ageing figure, so Dt = 0.5 still comes from the application note (§2.3). What differs is
  recorded, not acted on, in `hardware/part-selection.md` §13.2: Rank GB's CTR maximum is
  600 % (was 400 %), and the reference curves give faster switching (turn-off ≈ 1 ms at
  RL = 100 kΩ, against the ≈ 2 ms §4.1 cites). Task 11 (BOM lock) still re-reads it before
  the part number is locked.
- **The dummy block's tube-path equivalence is asserted, not measured.** §6.4's whole claim —
  that fitting the sensor later needs no recalibration — rests on it, and the test plan's
  last row is the only thing that would establish it.
- **`wl-sync` channel availability for `J5B` was unconfirmed; now answered** (§2.3, 2026-12-07):
  `wl-sync` took an `U7` channel and no buffer channel, in rev B, which is not yet built, so the
  answer rests on their documents at a local, unpushed commit until it merges.
- **Fluid-arrival latency is asserted to be a stable fixed offset.** That is the premise
  decision 4 rests on, and it is untested. If it drifts with priming state or reservoir
  level, the reward-locked analysis it is meant to enable is weakened.
