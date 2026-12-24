# wl-xreward → wl-sync interface note

> **AGREED ON PAPER by wl-sync at `02098ba`, 2026-12-23,** this note and the fiber draft, in the parts that bind it,
> against its netlist `921608c`. Nothing is measured, its software is not written, and its button gate, dial and
> lockout are still being designed. A later change to these parts goes back to wl-sync. (It first reviewed both
> at `d0b9144`; Step 9r applies its findings.) The owner's welfare review was signed on 2026-12-19, and Step
> 9r's changes to it were re-confirmed on 2026-12-23.
>
> **What changed.**
> - On 2026-12-14 the owner decided that every link between `wl-juicer` and the rest of the rig is
>   optical fiber, with no BNC variant. The reward comes in on a fiber, and the witness goes out on
>   one.
> - The witness's states, widths and timing (the table in §2) are unchanged. Only the medium and
>   the input stage change.
> - **The fiber contract replaces §1's electrical contract and Ask 1's input stage and bias
>   resistor.** It is `docs/fiber-interface-draft.md`, and that is where to read the parts, the pins
>   and the pull-up rule.
>
> **For `wl-sync` in particular.**
> - **`RWD_WIT`'s pull-up is 2.2 kΩ 1 % to +3V3** (your `R265`). With your LVC541 and BAT54S leakage
>   added to the receiver's 250 µA (257 µA in all) the limit is **3.83 kΩ**. The 15 kΩ you first planned
>   failed the rule: a dark fiber could read LOW, "armed, idle".
> - **The reward transmitter runs at 62.1–98.7 mA** through 39 Ω 1 % (your `R324`), inside the 60–100 mA
>   the draft asks for.
> - Keep `RWD_DLVR`'s LED dark through your power edges: a flash is a command, and a command
>   made while the juicer is disarmed is delivered when it arms. **Your enable does this, but it ignores
>   the command line:** if `RWD_DLVR` is HIGH when the enable returns, that is a command, so a dip during a
>   command can give a second dose. The lockout is decided 2026-12-23, not built (the draft's §6).
> - **The manual button** (`U69`, through `U12`) still gives a dose during wl-xcon's pause, and a press while
>   the juicer is disarmed is delivered at the re-arm. **Decided 2026-12-23, not built** (the draft's §6): a
>   press counts only after the witness has been lit without a break for a time whose shortest corner is at
>   least 200 ms, and it gives N doses, one at a time (§3 below). The gate tests the witness, not wl-xcon's
>   pause: a press during a pause with the juicer armed still gives its doses.
> - **What the sync box must report to wl-xcon** is the draft's §12, "For wl-sync", item 7: rewritten
>   from your blocking finding, with a third report, a commanded dose that no dark follows.
> - The bias-resistor range in Ask 1 below (10–47 kΩ to +5V, 10–18 kΩ to +3V3) was for the
>   copper coupler and **no longer applies**.
>
> **What of the copper text below is gone,** read in your netlist at `921608c` on `origin/breakout-rev-b`
> (2026-12-23; not merged to your `main`, not built):
> - `J6` (its reward port), `R203`, `R264` and the net `RWD_WIT_BNC` do not exist. `J5B` is an unconnected
>   spare again, not our witness input;
> - the witness is `U96` (HFBR-2412TZ) → `RWD_WIT_CLAMP` (`R265` 2.2 kΩ, `D49`) → `U7` → `J7` pin 12, GPIO18;
> - `RWD_DLVR` feeds an NI optocoupler and **no Intan one**.
>
> **Changelog.**
> - 2026-12-23, Step 9r: this banner, from wl-sync's review of `d0b9144`; the sections below are marked
>   where the fiber replaced them. The witness's states and timing are unchanged.
> - 2026-12-14, Step 9o Part A: this banner. §1's table and Ask 1's input stage are marked
>   superseded by the fiber draft; the witness's states and timing are unchanged.
> - 2026-12-13: Boxer 9QX, 300 ms dose (the "Changed on 2026-12-13" paragraph in §2).
> - 2026-12-07: Ask 1 answered yes.
> - 2026-09-12: first version.

*(The text from here on was written for the copper links. The banner says what has replaced it.)*

**Written 2026-09-12.** `wl-xreward` (then `wl-juicer`) is a new metered-dose peristaltic reward device for the
primate rig. It is driven by a BNC from `wl-sync`'s `J6` ("Reward driver out") and reports back
on a second BNC. This note states two asks against `wl-sync`'s board.

**Answered, 2026-12-07: Ask 1 is a yes.** `wl-sync`'s own documents, at `8a0cdeb` on `wl-sync`'s
branch `breakout-rev-b` (local to `wl-sync`, not pushed, not merged to `main`; the hash may move if they
rebase before merging), record `J5B` as our reward-witness input, in rev B of the breakout and not
rev A: `docs/superpowers/plans/2026-11-22-breakout-routing-rulings.md` ruling 93,
`docs/superpowers/specs/2026-12-07-breakout-rev-b-design.md` (the addendum, line 206 on), and
`hardware/breakout/netlist-contract.json` (nets `RWD_WIT_BNC`, `RWD_WIT_CLAMP`, `RWD_WIT_PI`). The
answer is in the Answer block under Ask 1 (§2). Ask 2 (§3) and the naming question (§4) had not
been sent then; Ask 2 was sent and answered on 2026-12-23, and the naming question is still unsent. The rest of this opening, from "Why now" to the end of its paragraph, is
what we wrote on 2026-09-12 and is kept as written.

**Why now (2026-09-12, kept as written; stale):** `wl-sync`'s breakout board has no `.kicad_pcb` yet.
`wl-shook/docs/wl-sync-bnc-warning.md` records it plainly: "`wl-sync`'s breakout board has
**no `.kicad_pcb` yet**, so it has not been bitten." Independently, `wl-sync/hardware/breakout/`
contains no `.kicad_pcb` of its own — the only `.kicad_pcb` anywhere in the `wl-sync` tree is
`hardware/mule/mule.kicad_pcb`, a different board entirely. Both asks below are a one-line
change today and a board respin once layout starts.

Full derivation for everything here lives in `wl-xreward`'s own design spec —
`docs/superpowers/specs/2026-09-12-wl-juicer-design.md`, §2.1–§2.4 — which is the binding
version if anything below looks abridged. This note restates only the parts that are
`wl-sync`'s business.

---

## 1. The contract we already depend on

> **Superseded on 2026-12-14 (Step 9o).** `J6`'s BNC no longer reaches `wl-xreward`. The reward is
> a lit fiber, from an HFBR-1414TZ that `RWD_DLVR` switches (`docs/fiber-interface-draft.md` §2.1).
> The table below is kept as the record of the copper contract.

Read from `wl-sync/hardware/gen/gen_breakout_taskpc_digital.py` (`_place_reward_or()`, and its
`FINDING M3, 2026-08-16` comment block):

| Property | Value |
|---|---|
| Source | 74HCT32 OR-gate output (`RWD_DLVR`), +5 V logic |
| Polarity | Active-HIGH, idle LOW, pulses HIGH |
| Series impedance | 100 Ω (`R203`), between the gate and `J6`'s centre pin |
| Shell | `DGND` |
| Manual-button path (`J4`) | fixed ~199 ms one-shot (`U69`, Nexperia 74HCT123D) |
| Task-PC path | `RWD_CMD`, pulse width set by the controller |

`R203`'s own comment states its reason — "this pin's problem is FAULT CURRENT, not
transmission-line matching" — and justifies the value because "into a solenoid driver's own
high-impedance logic input it costs nothing."

**`wl-xreward` isn't the solenoid driver that comment was written against, but it presents the
same class of load, and honours that premise.** Our input stage draws ~1 mA of optocoupler LED
current through that same 100 Ω — an equivalent DC load of ~4.9 kΩ — so the 100 Ω costs us
103 mV, not a logic-level problem (full derivation in our own spec §4.1). We are also
edge-triggered: pulse width carries no information to us, so `RWD_CMD`'s controller-set width
and the manual path's fixed ~199 ms both simply mean "one dose." *(Step 9r: true of today's button. Once
the change in §3 is built, a press is N edges, N doses.)*

`wl-sync/hardware/README.md` also records that "MonkeyLogic's `RewardPolarity` setting must be
`HIGH` to match this board" — unaffected by anything in this note; we don't touch that side of
the contract.

---

## 2. Ask 1 — wire `J5B` to an inbound channel for our witness line

> **Step 9o (2026-12-14).** The witness now arrives on a fiber, not at `J5B`'s BNC.
> - What still holds: the line states and timing below, and the need for an inbound channel.
> - What changes: the input stage is an HFBR-2412TZ receiver with a pull-up, as the fiber draft's
>   §2.2 states.
> - In the states below, **LOW is lit and HIGH is dark**. A cut fiber or an unpowered box is dark,
>   so it reads HIGH (fault). The pull-up must still hold that HIGH, now against the receiver's
>   leakage.

`wl-sync/hardware/gen/bnc_dual.py`'s `spare_port` docstring gives the board's spare-port count
as "1 front, 2 back" and names the front one: "The FRONT spare is J5B, the second port of
taskpc-digital's own reward-remote body." It exists as a connector today; nothing is wired
behind it.

`wl-xreward` reports every dose it actually delivers on a second BNC of its own — our witness
line — and we'd like it to land on `J5B`. It's already physically on the reward connector body,
which is the right place for a reward-delivery return signal to live.

**The ask has two parts.**

**1. One inbound channel** — the same front end every other `wl-sync` input already has:
100 Ω series + BAT54S clamp + one LVC541 channel + one buffer channel.

**Channel availability needs to be confirmed, not assumed.** `wl-sync/hardware/README.md`
records that `U10` "spent its last 5 spare channels"; `U11` and `U15` spent 2 each. We can't
tell from here whether a buffer channel is actually free for this. **If none is,** we'll route
our witness to a spare Intan or NI input instead, which costs co-location with the reward
connector and nothing electrically.

**The signal itself**, so the input stage is designed against what it will actually carry
(idle is LOW — we actively sink the line):

| Line state | Meaning |
|---|---|
| **LOW** | armed, healthy, idle (`wl-xreward` actively sinks) |
| **HIGH pulse, ~300 ms** | one dose (296.3 ms at the board's clock). Rising edge = encoder-confirmed rotor onset (within ±1 ms of its own mean; it can trail the first motion by up to one motor step, 1.5 ms). Falling edge = encoder-confirmed completion of the revolution. Pulse width is the true delivery interval |
| **HIGH for > `T_fault`** | fault, inhibited, priming/purging, powered off, cable unplugged, or a dose that started and failed to complete. `T_fault` = nominal dose duration + 200 ms = 500 ms at the nominal one-revolution dose (800, 1100 and 1400 ms at two, three and four) |
| **Short 20 ms LOW-going pulses**, line otherwise HIGH | a configuration announcement, emitted only while disarmed |

Minimum 46 ms LOW between consecutive dose pulses, hardware-enforced (max sustained rate is
2.9 doses/s) — so consecutive doses can never merge into something that reads as a stuck-HIGH
fault.

*Changed on 2026-12-13:* the pump is now a Boxer 9QX with its own motor, and the owner lengthened
the dose from 200 to 300 ms. A dose was ~200 ms, `T_fault` 400 ms, the minimum LOW 50 ms and the
rate 4 doses/s. Nothing electrical changed. A recorder that uses `T_fault` should take the
published 500 ms and not work it out from the 296.3 ms: the 300 ms is rounded up so that a healthy
dose is never called a fault.

**2. A bias resistor on that channel, pulling toward HIGH.** We checked rather than assumed:
`_place_inbound()` gives each of your 19 existing inbound channels 100 Ω and a BAT54S clamp and
nothing else, and `bidirectional_clamp()` places only the diode pair — no bias resistor, on any
of them. Without one, an unplugged cable on this channel floats into the clamp and an LVC541
input rather than settling anywhere, which is indeterminate on your side and unreadable as
FAULT on ours.

We're stating the requirement, not the topology, in the same spirit as ask 2 below: the
resistor needs to hold the line HIGH whenever nothing on our end is driving it, because our
idle state is LOW (we actively sink it) and every fault condition — including disconnection —
is HIGH on this line. The direction matters: a bias toward LOW would be worse than none at all,
since it would make an unplugged cable read as a healthy, armed line instead of a fault,
silently defeating the one property this ask exists to buy. Placement is yours to choose, and
so is the value, **as long as it is in the range for the rail you pull up to — a requirement:
10 kΩ to 47 kΩ to +5V, or 10 kΩ to 18 kΩ to +3V3**, the 10 kΩ floor nominal with ±1 % allowed
(≥ 9.90 kΩ actual) — your 10 kΩ on `RWD_BTN` would do on either. (Raised from 3.3 kΩ to 4.7 kΩ, 10 kΩ recommended, on 2026-12-06, and to a
10 kΩ requirement in Step 9h, once our coupler's ageing was counted; the 47 kΩ ceiling was
added in Step 9h's fix round, 2026-12-07, and made rail-specific the same day. Both are
explained below.)

*Why the ceiling (added 2026-12-07).* When our box releases the line — a dose in progress, a
fault, the box off — your pull-up has to hold it above your LVC541's V_IH of 2.0 V against
whatever leaks into our side of the line: our coupler's dark current, a reverse clamp and a
TVS, all of which grow when the box is hot. The one receiver already built, `wl-touchtrain`'s,
budgets us 44.00 µA of that at our 66 °C interior limit (43.95 µA with its own ESD part),
taking its pull-up, a 10 kΩ 0.1 % part, at its +0.1 % end, 10.01 kΩ (`wl-touchtrain`
`hardware/part-selection.md` §15.4, `main` at 3e11dcf, its ruling R71). We promise
**43 µA**, which leaves it about 0.95 µA, and hold every board to it.
Against your threshold — your LVC541's V_IH of 2.0 V, with the same 0.15 V guard band as the
LOW — the ceiling depends on the rail the pull-up goes to, so the requirement names both:

| Pull-up rail (5 % low, assumed) | 43 µA allows | Ceiling | HIGH at the ceiling, 43 µA leaking |
|---|---|---|---|
| +5V, 4.75 V | (4.75 − 2.15) V / 43 µA ≈ 60.5 kΩ | **47 kΩ** | 2.73 V (56 kΩ would leave 0.19 V over V_IH + guard) |
| +3V3, 3.135 V | (3.135 − 2.15) V / 43 µA ≈ 22.9 kΩ | **18 kΩ** | 2.36 V (22 kΩ would leave 39 mV over V_IH + guard) |

Your inbound clamp's high side is +5V and your LVC541 runs on +3V3 (an LD1117S33 from +5V,
`gen_breakout_power.py`), so either rail is a natural choice; 47 kΩ to +3V3 would leave 1.11 V,
below V_IH. At nominal 10 kΩ the same margin would take ≈ 260 µA (+5V) or ≈ 99 µA (+3V3) of leakage
to use up, so the floor is set by our LOW and the ceiling by our released HIGH. (We take your
rails 5 % low. For +3V3 that is conservative: ST's LD1117 datasheet, DocID2572 Rev 38,
Table 6, gives LD1117#33 at least 3.235 V for IO 0–800 mA and Vin 4.75–10 V — and Table 12's
C grade at least 3.16 V — both above our 3.135 V, provided your +5V stays at or above 4.75 V.)

These ceilings are computed against **your** receiver. A receiver with a higher threshold computes
its own: `wl-touchtrain`'s Schmitt input (VT+ max 2.74 V) on +3V3 needs its pull-up at about
10 kΩ, and fits 10 kΩ 0.1 % (at most 10.01 kΩ).

*Why the floor (added 2026-12-06; worst case added the same day, after review).* Our LOW is
an optocoupler's phototransistor sinking your pull-up through two 100 Ω resistors in
series — your inbound 100 Ω and ours — and returning to your DGND through the coax shield
(our sink is referenced to the BNC shell, not to anything inside our box). So the LOW at your
LVC541's pin is the phototransistor's saturation voltage plus the line current through
200 Ω, and **the threshold it has to stay under is your LVC541's V_IL max of 0.8 V** — the
figure your own `gen_breakout_taskpc_digital.py` note cites. We hold it to **≤ 0.65 V**, a
0.15 V guard band below that.

| Your pull-up | Worst case, 25 °C | Worst case, 66 °C | Aged ten years, 66 °C | Typical, 25 °C |
|---|---|---|---|---|
| **10 kΩ (the floor, nominal; ±1 % allowed)** | 0.40 V | 0.46 V | 0.51 V | 0.22 V |
| 4.7 kΩ (below the floor) | 0.505 V | 0.564 V | 1.9 V — **not a LOW** | 0.32 V |
| 3.3 kΩ (below the floor) | 0.59 V | 0.645 V | — | 0.40 V |
| 1 kΩ | 1.14 V — **not a LOW** | — | — | 0.94 V |

At the 10 kΩ floor the aged, hot worst case is 139 mV inside our 0.65 V requirement and 289 mV
under your 0.8 V threshold. The aged column is why the floor is 10 kΩ: our coupler's LED is on
whenever the box is armed and idle, its current transfer ratio falls with use, and Toshiba's
one published ageing figure (CTR halved over ten years, application note AKX00788 p.12, from
a life test at 20 mA and 25 °C) leaves it able to sink about 0.71 mA when hot. That is a
design figure, not a guarantee: Toshiba's saturated-CTR guarantee (30 % at VCE 0.4 V, at 1 mA
for Rank GB and at 8 mA for every rank) × the application note's generic ageing factor × a
reference temperature curve. 10 kΩ asks at most 0.485 mA of that at nominal (1.46×), and 0.490 mA (1.45×) at 9.90 kΩ, the
floor's −1 % end; 4.7 kΩ asks 1.0 mA,
more than that figure, so its LOW is no longer covered. (At 3.3 kΩ even the unaged hot case
cleared 0.65 V by only 5 mV, which is why the floor first rose to 4.7 kΩ.)

The worst case takes the coupler's saturation voltage at its data-sheet guarantee (0.3 V,
Toshiba TLP291, Rank GB), our weakest LED drive and your pull-up rail 5 % high; it assumes
your pull-up sits on the LVC541 side of your 100 Ω, the conservative placement. Toshiba states
that guarantee at 25 °C; the 66 °C column — our box's interior limit — scales it by
Toshiba's temperature reference curves, and the aged column adds the ageing above. At 1 kΩ the
two 100 Ω alone would drop ~0.84 V. An earlier version of this note offered your 1 kΩ
frame-time input as a reference point; **that suggestion is withdrawn** — it was never an
input convention, and at that value our LOW is not reliably a LOW.


> *(Superseded by the fiber, Step 9o: `921608c` has no `RWD_WIT_BNC`, no `R264`, and `R265` at 2.2 kΩ. Still
> true: the channel is `U7` to GPIO18, with no NI or Intan copy, and its software is not written.)*
>
> **Answer to Ask 1 (read 2026-12-07 from `wl-sync`'s documents at `8a0cdeb` on `wl-sync`'s branch
> `breakout-rev-b`, local and not yet pushed, so the hash may move).** Yes, with this wiring
> (ruling 93; spec addendum lines 213-215; `netlist-contract.json` lines 3155-3168):
> `J5` pad 3 → `RWD_WIT_BNC` → `R264` 100 Ω → `RWD_WIT_CLAMP` (`D49` BAT54S, high side +5V, low
> side `DGND`) → `U7` (SN74LVC541) A3 → Y3 → `RWD_WIT_PI` → `J7` pin 12, the Pi's GPIO18.
> `R265`, 15 kΩ 1 %, pulls `RWD_WIT_CLAMP` up to +3V3, and there is no pull-down. That is inside
> the 10-18 kΩ we required for +3V3 (`hardware/datasheet-params.toml` `[reward_witness_pullup]`,
> line 1527).
> - **There is no AHCT541 leg and no NI optocoupler copy**, because all 24 NI optocoupler channels
>   are in use (ruling 93). The sync box alone records the witness, and it reaches NI and Intan time
>   through the box's barcode alignment. Our ruling R-L73 accepts the answer including that.
> - **It is rev B, not rev A**, and it is not built: rev B is an approved design (spec status line),
>   not a fabricated board. The silkscreen reads "J5B RWD WITNESS" (ruling 93;
>   `hardware/breakout/panel-elevations.md` line 574). `J5B` is no longer a spare.
> - **The timestamp resolution: not yet in `wl-sync`'s repository, a statement from `wl-sync`'s
>   session, not a document.** The resolution is about 1 µs, by design, from the PIO `tick_us`. `wl-sync`'s
>   spec addendum says its software does not capture GPIO18 yet ("a separate change", line 223),
>   and that change has not been written.
> - **The pull-up's margin: in `wl-sync`'s repository** (`hardware/datasheet-params.toml`,
>   `[reward_witness_pullup]`): worst case 15.15 kΩ (15 kΩ + 1 %), our 43 µA, and 2.15 V needed
>   (V_IH 2.0 V plus our 0.15 V guard). With our 43 µA alone, 3.135 − 0.651 = 2.484 V (our
>   recomputation; `wl-sync`'s session quoted 2.48 V). Their own entry counts their LVC541 and BAT54S leakage too (7 µA more, 50 µA in all)
>   and gets 2.38 V, still 0.23 V over.
> - **Our two requirements on the recorder.** A HIGH bias: met (the 15 kΩ pull-up to +3V3).
>   J_edge + r_rec ≤ 0.6 ms: met by design on the ~1 µs resolution, to be confirmed when GPIO18
>   logging lands and at bench bring-up on the real recorder.


**Addendum, sent to `wl-sync` on 2026-12-07: the recorder's timing requirement.** (Sent as a
message from wl-juicer's session to `wl-sync`'s, after the note at `7736344`, which `wl-sync`'s
`[reward_witness_pullup]` cites and which lacks it; `wl-sync`'s reply answered its question
with the ~1 µs figure above. Nothing in `wl-sync`'s repository records it yet.) Whatever records
the witness (`J5B`'s channel, or the Intan or NI input had Ask 1 fallen back) must timestamp it
finely enough that **J_edge + r_rec ≤ 0.6 ms on a 100 ms field gap**. The exact figure is
0.615 ms, from the parent spec's §12 row "CFG_PULSE's edges keep their widths". J_edge is the
box's own edge jitter (firmware plan Task 13); r_rec is the recorder's resolution on a measured
duration. A recorder that floors both edges to a 1 ms tick fails it: r_rec is then up to 1 ms on
a duration, and a correct frame reads unreadable. We asked for `J5B`'s resolution. **`wl-sync`'s
answer, a statement from `wl-sync`'s session (their repository does not state it for GPIO18):**
about 1 µs, by design, from the PIO `tick_us`. To be confirmed when GPIO18 logging lands and at
bench bring-up.

---

## 3. Ask 2 — make the manual reward one-shot emit a burst

> **Sent and answered, 2026-12-23: yes, in a different form. Decided, not built.** The owner's words:
> "programmable, four doses as base". Your design, as you relayed it:
> - **N doses a press, set by a dial on the sync box, 1 to 8, shipped at 4.** That is about 200 µL a press
>   at one revolution and 800 µL at four; the largest setting is about 1.6 mL.
> - **One dose at a time, not a burst:** the next command goes only after the last dose was seen (the
>   witness went dark, came back, and stayed lit for the timer). A dead reward fiber ends the sequence after one command.
> - A dark longer than any good dose, or a drop of the reward enable, drops the rest, and they are never
>   sent later. A second press during the sequence is ignored.
> - **The limits you adopted:** lit, shortest corner at least 200 ms; dark, shortest corner over 1400 ms and
>   longest under 3 s, with lit runs of 35 ms or less ignored. These are agreed requirements, not designed
>   values.
>
> **Overlap and reporting, as you plan them; not built:** never more than N doses from one press; the task PC's
> command never delayed or blocked by the button (your enable and the lockout can block it); the button's pulse
> cut from ~199 ms to a few ms; a command that arrives during that pulse shows as one dose short, but a button
> pulse wholly inside a command shows on neither pin, and that manual dose is lost; and each manual command (one press will be up to 8) reported to wl-xcon as its own event.
>
> **Once it is built, one press is no longer one dose.** Until then one press is one ~199 ms pulse, one dose.
> The 5 ms gap below is met with room to spare, since the witness is dark and then lit between commands.
> `RWD_DLVR`'s Intan optocoupler is gone, so the paragraph on recording below holds for NI alone. The
> text below is the ask as written.

One press of `J4` currently fires `U69` once — one ~199 ms pulse, one edge. On our side, one
edge is one 50 µL dose, which is too small for a hand-delivered reward.

**The ask:** have the manual path emit N edges instead of one, default N = 4 (= 200 µL), with
N configurable on your board, **and at least 5 ms LOW between the burst's pulses**: our input
optocoupler takes about 2 ms to turn off, so two pulses closer than that reach our sequencer
as one edge and one dose is lost. We're stating the requirement, not a design for meeting it — the
button, its debounce network, and the 74HCT123 one-shot are your circuit, and it isn't ours to
say how one edge becomes several inside it.

One thing in favour of making the change: `RWD_DLVR` already feeds both your NI and Intan
optocouplers, so once the manual path emits a 4-pulse burst, it is recorded as 4 reward events
on both systems — which is exactly what 4 doses should look like in the data. Nothing else
changes on either side.

---

## 4. A naming question we're raising, not answering

Today, `RWD_DLVR` means reward *delivered* to everything reading it. Once `wl-xreward` exists,
that stops being quite true: `RWD_DLVR` — including bursts from the manual path — becomes
reward *commanded*, and our witness line on `J5B` becomes the first signal anywhere in this
system that means reward actually *delivered*.

We think that distinction is worth having separate names for, but the nets and what they're
called are `wl-sync`'s call, not ours. We're raising it here so it isn't rediscovered later by
someone reading two similarly-named signals and guessing which is which.

---

## Summary

> **As of 2026-12-23:** Ask 1 is met by the fiber receiver in the banner, not by `J5B`. **Ask 2 is sent and
> answered** (§3): N doses a press, 1 to 8, shipped at 4; decided, not built. The naming question is unsent.

1. **Wire `J5B` to an inbound channel** — 100 Ω + BAT54S clamp + LVC541 + buffer, same as any
   other `wl-sync` input, plus **a bias resistor (a requirement: 10–47 kΩ to +5V, or 10–18 kΩ to +3V3; 10 kΩ nominal, ±1 % allowed) pulling that channel
   HIGH**, which no standard input currently has — for our witness line. If no channel is free, we'll use a spare
   Intan/NI input instead, at the cost of co-location only.
2. **Make the manual reward one-shot emit a configurable burst**, default 4 edges, with at
   least 5 ms LOW between them.

We wanted a yes/no on ask 1 before we lay out our own board, since the answer decides which
connector our witness line lands on — a "no" wouldn't have touched anything else in this note.
**Answered 2026-12-07: yes** (the Answer block under Ask 1, §2). Ask 2 was answered on 2026-12-23 (§3).
The naming question is still unsent.

---

**Status (2026-12-07, before the fiber; kept as written. The BNCs are gone since Step 9o).** `wl-juicer`'s schematic exists: its interface sheet
(`hardware/juicer/sheets/interface.kicad_sch`) carries both BNCs, and since 2026-12-06 both
loops are referenced to the BNC shell — our input LED returns to `J4`'s shell, our witness
sink to `J5`'s — so neither depends on anything inside our box to close. It has no board
layout yet, so the same "cheap now, a respin later" applies on our side too. The SPICE bench
behind the table above is `hardware/spice/bnc_loops.py`. Every `wl-sync` fact in this note
was read from the file cited beside it, not assumed or carried over from an earlier draft.
