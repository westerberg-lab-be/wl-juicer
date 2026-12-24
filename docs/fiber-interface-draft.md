# wl-xreward fiber interface: the contract both ends must fit

> **AGREED ON PAPER, 2026-12-23, by each peer for the parts that bind it.** Nothing here has been measured, and
> no board is built. **A later change to a peer's part goes back to that peer.** (The file keeps its name.)
> - **wl-xcon: agreed at `02098ba`,** for its interface note and this draft's §6, §9 and §12 "For wl-xcon",
>   read as text (as a diff from `ae89d43`, which it had agreed). It did not re-check the other sections or
>   the figures.
> - **wl-sync: agreed at `02098ba`,** this draft and `docs/wl-sync-interface-note.md`, in the parts that bind
>   it, against its netlist `921608c`. Its software is not written, and its button gate, dose dial and lockout are
>   still being designed: it will say if the design cannot meet what is written here. It did not check the
>   box's firmware timing, the welfare review or the kiosk's parts. **Still to come from it:** the button
>   timers' limits, how often it reports, how long a gap is a loss, and the message format.
> - **wl-touchtrain: agreed at `ae89d43`,** for the parts that concern it: §2.1, §2.2, §3.1, §7's swapped
>   cords, §9, §10 items 4–6, §11's receiver, its §12 entries, and the kiosk and write-off parts of §6,
>   against its main `1980829`. It did not review the chair-rig text (§6; §9 rule 4's rig part), §0 or §8. Its
>   parts have not changed in substance since.
>
> The first reviews, at `d0b9144`, which Step 9r answers:
>
> | Peer | Reviewed at `d0b9144`, read against | Result |
> |---|---|---|
> | wl-touchtrain | §1–§7, §9–§11 and its own §12 entries, against its main `00c4ca5` (§0 and §8 not reviewed; the rest of §12 skimmed) | 13 findings |
> | wl-sync | the sections it was asked to read, and `docs/wl-sync-interface-note.md`, against its netlist at `921608c` | **not agreed**: 1 blocks, 5 wrong text, 3 minor |
> | wl-xcon | this draft and `docs/wl-xcon-interface-note.md`, against its main `a8a8b89f` | 5 important, 1 medium, 3 minor |
>
> The owner's welfare review
> (`docs/fiber-welfare-review.md`) **was signed by the PI on 2026-12-19** ("Sign as written", on the text at
> `9e935a2`); **Step 9p's changes to it were re-confirmed by him the same day** ("Confirm"). **Step 9r's changes to it were re-confirmed by him on
> 2026-12-23** ("Confirm", on the text at `02098ba`). This document
> is the only place wl-xreward tells its peers about the fiber change (Step 9o Part A).
>
> **Names.** wl-juicer is now wl-xreward, and wl-touchtrain is now wl-xarcade. Dated records below (the
> agreements, the reviews, the changelog and what is cited at a commit) keep the names they were written under.
>
> **Changelog**
> - 2026-12-23, Step 9r (the three peer reviews of `d0b9144`; the owner's answers of 2026-12-23). No
>   hardware or firmware of the box changes:
>   - **the chair rig: time pacing is not enough on its own** (Step 9p said it was). No valid status
>     line for 2500 ms, or loss of the sync box's report, means **not armed: warn and pause** (the owner,
>     "Warn and pause rewards"). Layer B now fires when the status line is lost, and has a **third
>     report**: a commanded dose that no dark follows. The pacing clock stops while `armed=0`, and a
>     rise in `ovf` is a dropped dose (§6, §12);
>   - **each cause of a pause has its own end** (§6): a dead reward link is not cleared by a line that
>     reads `armed=1`;
>   - **uncertain doses on the rig** have a source: every dose sent and not yet due to have finished
>     when the box disarmed, taken at the earliest it can have; a dose is "not given" only if it
>     cannot have started (§9);
>   - **doses held when a session ends:** only a power cycle clears them, before the next `PRIME`, and a
>     `seq` restart alone does not prove one (§6);
>   - **`cfg=<N>rev` is checked** against the session's calibration (§6);
>   - **the sync box's manual button and its power dips** are stated as they are today, with the two
>     hardware changes decided 2026-12-23 and not built; once the button is built, one press gives N
>     doses, 1 to 8, shipped at 4 (§5, §6);
>   - **reader rules:** a bridged dark is not a dose; a restarted reader's count is unknown until a
>     resync; a session reset clears the stop, not the count (§3.1, §9);
>   - **parts:** the gate pull-down is sized by leakage; a V_IL condition for lit; pins 1, 4, 5 and 8 are
>     NC or GND; the swapped witness and status pair (§2, §7);
>   - `T_fault` is given by preset throughout, and the peers' entries are brought up to date (§11, §12).
> - 2026-12-19, ruling R-L106 (the scoped review's I-1, M-1, M-2): the planned `stall` rule is revised
>   to name `stall` only for a closure silent **since it began** (a `PURGE`'s own latched stall stays
>   `gate`), with a three-tick reopening; its case table and failure modes are in §12 item 8. Ruling
>   R-L105 (the 1.44× watchdog cushion, accepted) is recorded (§6, §12). The quote approval and the
>   rule's 10 ms are marked as process and implementation, not the owner's words.
> - 2026-12-19, ruling R-L104: the watchdog change is built (`iwdg.c`, RL 66), so the `PURGE`
>   residual is closed in firmware, not pending (§6, §12). No contract change.
> - 2026-12-19, the owner's four answers (relayed by the controller):
>   - **"Confirm"**: Step 9p's changes to the welfare review, the changed button behaviour among them,
>     are re-confirmed (banner, §12);
>   - **"Shorten the watchdog"**: firmware plan Task 13 rule 1 becomes RL 66 at PR = 3, so the gate is
>     never unread for more than 74.71 ms (63.03 ms timeout at the fastest LSI). The `PURGE` residual
>     is **closed by it: built in the firmware (`iwdg.c`, ruling R-L104)** (§6, §12);
>   - **"PCBWay machines it"**: the seating fixture SF1 is PCBWay's CNC work on the same order (§12);
>   - **"Firmware inference (i)"**: **a status-line contract change, planned:** a new reason, `stall`,
>     inferred by the firmware from a `STEP_TAP` silent since the gate closed (revised, R-L106); no hardware change;
>     a policy-generation bump (§6, §12 item 8; `docs/wl-xcon-interface-note.md` §6).
> - 2026-12-19, Step 9p fix round 1, re-review 1 (N-1): the `PURGE` residual is no longer filed as
>   "the supervisor's accepted M-5": M-5 is excluded by the IWDG (F-R13b), and this residual lies
>   inside that bound, the first gate-closure forgery it does not exclude (§6). A new owner item
>   gives the remedy's cost: Task 13's RL 69 → 66, feasible (§12).
> - 2026-12-19, Step 9p fix round 1 (review 1; ruling R-L103; the controller's relay of wl-sync's status
>   path):
>   - **any closure of the ARM gate ends the dose in flight:** the hold's second gate is now
>     `DOSE_END_N = DOSE_DONE_CLK · ARM_GATE_X` (it read `STALL_N` in the entry below), so a stall,
>     `PRIME`, `PURGE` or the park abandons the dose at once, and **one `PRIME` recovers** (§4, §6, §12).
>     A `PRIME` or `PURGE` pressed mid-dose had "usually" ended it and needed a second `PRIME`, and at
>     some press points the remainder resumed unwitnessed. An `ARM_SW` disarm still freezes and
>     resumes. One residual is stated (§6): M-5's mechanism, inside the IWDG bound that excludes M-5
>     (F-R13b), so the first gate-closure forgery that bound does not exclude (owner item, §12);
>   - **layer B's terms**, as the controller gave them to wl-sync: `T_fault` by preset from the
>     announcement (else 1400 ms), dark timed across lit pulses ≤ 35 ms, counted only while `armed=1`,
>     so B is a cross-check that fires only if the hold fails or the status line is lost (§6, §12);
>   - **wl-sync's status path, final** (wl-sync's review closed, 2026-12-19; their commit local, as
>     the controller relayed it): `U97` → `R321` 2.2 kΩ 1 % to +3V3 (§2.2's LVC541 row) → `U7`
>     SN74LVC541A on +3V3 → CM5 GPIO19 (`J7` pin 35), a PIO UART; dark reads ≥ 2.58 V at this draft's
>     corner and ≥ 2.67 V at wl-sync's board corner, both tested by wl-sync; `U99` (the MCP2221A)
>     removed; an unpowered receiver reads HIGH (§2.2, §11, §12). §2.2's MCP2221A example stays: wl-touchtrain uses it;
>   - the stall latch's power-up is stated exactly: cleared by POR, set only by a trip still asserted
>     as POR releases (§4); "cannot distinguish" a stall becomes "cannot read it directly" (§12).
> - 2026-12-19, Step 9p (design-review BL-45, the owner's "Design the hold"; the owner's rulings of
>   2026-12-19 as wl-xcon relayed them; wl-sync's and wl-touchtrain's owners' decisions of the same day):
>   - **The stall hold is built** (`U208`, an SN74LVC2G08): `ARM_GATE_X = RUN_PERMIT · PARK_N ·
>     STALL_N`, so **a latched stall holds the queue** until `PRIME`, the status line reads `armed=0`,
>     and the witness reads disarmed. Its second gate, `DOSE_END_N = DOSE_DONE_CLK · STALL_N`, ends
>     the dose in flight: **a stalled dose's remainder is abandoned, never resumed** (§4, §6). "A dose
>     fault does not hold the queue" (fix round 5, C-1) was true until this step, and is corrected
>     throughout;
>   - **the status line cannot tell a stall from `PRIME`, `PURGE` or the index park:** all four read
>     `armed=0 why=gate` (§6; wl-sync's question, §12);
>   - **power-up:** a stall latched at power-up holds the box disarmed, announcing nothing, until the
>     first `PRIME` (§4);
>   - **rule 3 stands, with a new reason:** a request into a dark witness is now held, not stepped into
>     a jam, and is delivered after the `PRIME`'s re-arm (§9);
>   - **the chair rig:** time pacing, with wl-xcon's pause on `armed=0`, is enough on its own; the
>     CM5's report of a dark witness is a cross-check *(wrong: corrected in Step 9r, above)*. Both layers are the owner's decision ("Both A
>     and B", 2026-12-19) (§6);
>   - **uncertain doses:** the owner's "Show apart, err to safety" (2026-12-19), beside rule 4 (§9);
>   - **the status fiber ends on the sync box's CM5** (wl-sync's owner, 2026-12-19), a GPIO19 PIO
>     UART behind an SN74LVC541A with 2.2 kΩ to +3V3 (§2.2's LVC541 row; final in fix round 1); §2.2's bound depends on the reader's V_IH (§2.2, §11, §12);
>   - wl-touchtrain's R77 and R78 are recorded under its entry (§12);
>   - ruling R-L102: M12 and its loose port are dropped (the owner keeps Broadcom's 8.0); the cost
>     is €641.50 priced (§12);
>   - **the welfare review is signed** (the PI, 2026-12-19, on `9e935a2`); Step 9p's changes to it are
>     marked there (re-confirmed the same day: see the newest entry);
>   - **a far end's witness receiver is capped, opaque, whenever its fiber is out** (the controller,
>     raised from wl-touchtrain's carrier): uncapped, room light can read "armed, idle" (§2.2, §4,
>     §12);
>   - **§2.1 states the transmitter's requirement, not one resistor:** 60–100 mA at the far end's own
>     rail corners, a 1 % resistor of adequate wattage; 43 Ω stays the value for a 5 V ±5 % rail. A
>     launch near −10.8 dBm leaves 0.8 dB under the receiver's −10 dBm ceiling: never on OM1.
>     wl-sync's Task 6 figures (39 Ω) are recorded under its entry (§12).
> - 2026-12-16, Step 9o Part A fix round 5, minors (the peer-fix re-review): wl-touchtrain's bridge
>   as built refuses after a fixed 1.45 s dark, not at `T_fault` (§6, §12); the CM5 layer's
>   threshold is `T_fault`; the R-L95 "Ready" row leads with 350 ms; the welfare review's "with the
>   hold" column is the intent, pending the design's analysis.
> - 2026-12-16, Step 9o Part A fix round 5 (the peer-fix review of `5882c9b`; ruling R-L99):
>   - **C-1: a dose fault does not hold the queue.** The start gate has no stall term, so after a
>     stall the box goes on starting every queued and every new request, one per about 347 ms,
>     with the witness held dark until `PRIME`; `armed` stays 1 and `ovf` never rises. Fix round
>     4 and §6 said the queue held; corrected in §6, rule 4's fault row, the chair-rig analysis,
>     the welfare review and the owner's question. This draft's earlier answer to the peers
>     ("held through fault") was wrong for a stall;
>   - **rule 3:** a reader that sees the witness sends nothing while it has been dark for
>     `T_fault` or longer; **rule 4:** a write-off is "unwitnessed: delivered or not", never "lost";
>   - **the chair rig:** time pacing alone is not enough today. Two layers, neither decided: a
>     **proposed hardware stall hold** (primary, recommended, to be designed after Part B) and the
>     sync box's CM5 reporting a long witness dark to wl-xcon, which pauses (a check alongside it,
>     wl-sync's and wl-xcon's). Refusing at the sync box, fix round 4's (b), is withdrawn: wl-sync
>     keeps firmware out of the dose path;
>   - **I-9: "queue empty" is lit > 350 ms**, not 200 ms. A re-arm with doses held is lit from the
>     frame's terminator, 243.7–319.7 ms before a stalled first dose goes dark (§6, §9);
>   - "ready" shows during the frame's terminator (§9); the reset, IWDG and boot loader are
>     disarms; a dead reward link stops the reader (§6).
> - 2026-12-16, Step 9o Part A fix round 4 (the peers' reviews of this draft at `1274040`):
>   - **rule 4 stops the reader on a silent loss** (wl-touchtrain, I-1). A stuck-on `Q201` kept
>     the witness lit, and fix round 3's resync zeroed the count 200 ms after every request, so
>     pacing never stopped the kiosk. A resync now writes off only a loss a dark interval explains;
>     any other stops the reader until the session is reset (§6, §9; the §4 row corrected);
>   - "the last request sent" is the leading (lit) edge of the command at the transmitter (§9);
>   - a buffered adapter at the kiosk's witness input (§10.1);
>   - **who paces the chair rig**: wl-xcon by time, 0.052 + 0.300 n s, with the sync box's count
>     as a cross-check (wl-xcon, F1; §6, §12);
>   - the status receiver on the sync board or the kiosk's carrier (§11); wl-sync's acceptance of
>     the six asks (§12); the arm on the witness record (`docs/wl-xcon-interface-note.md` §7);
>   - the spec, `hardware/juicer/design-review.md` and `hardware/part-selection.md` take the
>     matching text in Step 9o Part B's merge, not here.
> - 2026-12-16, ruling R-L96: the nut is three C&K 472706201, no washer, under Broadcom AV02-3593EN's
>   5.1 mm rule; the cost falls to €629.79 (§12).
> - 2026-12-16, Step 9o Part A fix round 3 (re-review 2, I-8): the resync timer starts at the later
>   of the last dark and the last request sent (§6, §9); the owner accepted the cost, the nut stays
>   open (§12).
> - 2026-12-14, Step 9o Part A fix round 2 (re-review 1; ruling R-L95):
>   - "ready" is lit > **60 ms** and "queue empty" is lit > **200 ms**; a stalled start reads
>     "ready" while doses are owed, so "ready" never zeroes a count (§6, §9);
>   - the filter's claim is for an isolated pulse (§2.3);
>   - the earth check's DMM reading (§0);
>   - one statement of the nut, decided by the wall's measurement (§12);
>   - the controller's settled rulings recorded (§12); only the cost and the welfare-review
>     signature stay open for the owner.
> - 2026-12-14, Step 9o Part A fix round 1 (review 1; ruling R-L94):
>   - the receiver's dark threshold is 0.1 µW, not 4 µW (§4); a metal cap on the reward port;
>   - a lit-width filter on the box's reward input (§2.3);
>   - POR is about 27–58 ms (§4);
>   - an install pass of −22.5 dBm, and the margin at the contract corner in place of a length
>     (§7);
>   - the earth check's conditions (§0);
>   - the pull-up rule's conditions (§2.2);
>   - the PC end's supply (§11);
>   - the ready rule raised to lit > 55 ms, the same threshold as the resync rule (§9); superseded
>     by fix round 2.
> - 2026-12-14, Step 9o Part A: first draft, written after the owner's decisions of the same day.

## 0. What changed, and why

The owner decided the following on 2026-12-14.

- **Mounting case A.** The box sits outside the booth, at the juice passthrough.
- **All three signals go on fiber.** These are the reward command in, the witness out, and the
  status serial out.
- **One interface everywhere.** wl-sync, the Touchtrain kiosk and the task computer all use fiber.
- **The copper links come off, with no BNC variant.** The two BNCs (J4, J5), the M8 status connector
  (J12) and its ISO7710 isolator (U57) are removed.
- **The box's mount is insulated.** The owner asked for an install check that the box reads open
  circuit to earth.
  - As installed, a filled juice line joins the enclosure (through the bonded box union) to the booth
    (through the bonded wall union). It is a few MΩ, so "open circuit" cannot hold then.
  - A high test voltage would also run along the column to where the animal drinks.
  - So the check is made **with the line dry or the box's union disconnected, and no animal
    present** (spec §12).
  - **Pass:** over range on a DMM's highest resistance range (≥ 40 MΩ; most stop at 40–60 MΩ), or
    > 100 MΩ on an insulation tester at 50–100 V. Never 500 V or more.
  - **Control:** a second reading with the line filled, which should show the column's few MΩ.
  - This form is the controller's ruling (R-L95, §12).

What this fixes: the cables were the only conductors between the floating box and anything earthed.
The ground-loop and forged-dose history in spec §2.2 and §7.2 all came through them. Glass carries
no current, so none of that history applies to the links any more.

What it does **not** change:

- the witness protocol: its states, widths, `T_fault`, `min_dose`, the configuration frame, and the
  queue;
- the status line's content;
- the reward's edge-triggered meaning.

Each link carries the same logic levels it carried before; only the medium changes.

The arithmetic behind every figure is in `hardware/gen/fiber_links.py`; `tests/test_fiber_links.py`
checks it. The data sheet is Broadcom **AV02-0176EN** (June 23, 2025). `hardware/part-selection.md`
§19 records the parts.

## 1. The three links at a glance

| Link | Direction | The box's part | The far end fits | Light means | Dark means |
|---|---|---|---|---|---|
| Reward | into the box | HFBR-2412TZ receiver (`U204`), R19 2.2 kΩ to +5V, 74HC14 (`U205`) | HFBR-1414TZ transmitter driven at 60–100 mA | a command, the old HIGH | no command, the old LOW |
| Witness | out of the box | HFBR-1414TZ (`U206`), 43 Ω 1 % 1 W, AO3400A (`Q201`), 74HC14 (`U205`) | HFBR-2412TZ receiver with a pull-up inside §4's window | armed and idle, the old LOW | dose, fault, disarmed, off, or no fiber: the old HIGH |
| Status | out of the box | HFBR-1414TZ (`U207`), 43 Ω 1 % 1 W, AO3400A (`Q202`), 74HCT04 (`U55` unit 6) | HFBR-2412TZ receiver: on the rig, through an LVC541 to the sync box's CM5 (GPIO19); at the kiosk, into an MCP2221A USB-serial bridge (§11) | a space (0 bit) | a mark, idle, or off |

- **Fiber.** Every link uses glass multimode **50/125 µm (OM2, OM3 or OM4)**, ST at both ends, at
  most **100 m** with at most **2 inline matings**.
- **Ports.** All three ports are Broadcom's **threaded ST**: a 3/8-32 thread through the wall, held by
  a C&K 472706201 3/8-32 UNEF-2B nut, no washer (§12, "The nut"). The reward port wears an opaque metal cap whenever no fiber is in it (§4).

## 2. What each end must fit, at the pins

### 2.1 A transmitter (the far end's reward; the box's witness and status)

| HFBR-1414TZ pin | Connect to |
|---|---|
| 2, 6, 7 (anode) | the far end's rail through **a 1 % resistor sized to the requirement below** (43 Ω 1 %, ≥ 1 W, YAGEO RC2512FK-0743RL, for a 5 V ±5 % rail and on the box) |
| 3 (cathode) | the drain of a low-side N-MOSFET (AOS AO3400A here), source to GND |
| 1, 4, 5, 8 | NC or GND (the box leaves them NC; wl-sync ties them to GND) |

- **The requirement (Step 9p): the LED current stays within 60–100 mA at every corner of the far
  end's own rail** (its lowest and highest valid levels, hot and cold, the LED's V_F spread and the
  resistor's 1 %), set by a **1 % resistor rated for its dissipation at the top corner.** That is the
  span the data sheet's launched-power rows cover, and 100 mA is the dc absolute maximum. The
  resistor's value follows from the rail; none is mandated.
- **For a 5 V ±5 % rail, 43 Ω 1 %** gives 61–89 mA. The box's own rail (4.788–5.184 V) gives
  62.1–87.0 mA. wl-sync's 39 Ω on its own rail is in §12.
- **Overdrive.** A transmitter driven near the top of the span launches up to about **−10.8 dBm**
  into 50/125 µm (wl-sync's figure), **0.8 dB under the receiver's −10 dBm ceiling with no link loss
  counted.** On 50/125 µm (§7) that is inside the window. **Never pair such a transmitter with OM1**
  (62.5/125 µm), which couples more light and can exceed the ceiling (§7).
- **A logic pin cannot drive the LED directly.** Drive the FET's gate from 5 V CMOS logic (the box
  uses a 74HC14 or 74HCT04 output), and pull the gate to GND. An unpowered or unseated driver then
  leaves the LED dark.
- **Size the gate pull-down by leakage** (Step 9r; until then this said "≤ 100 kΩ", which is not safe
  for every driver). **All the leakage that can flow into the gate node, times R, must stay under the
  FET's minimum threshold with margin** (AO3400A: 0.65 V at 25 °C, and lower when hot). Count the
  driver's off-state leakage, any other input on the node and the FET's own gate.
  - wl-xarcade: 7.6 µA. Into 100 kΩ that is 0.76 V, over the threshold: the LED could light. It
    fits **47 kΩ** (0.36 V; its R81).
  - wl-sync: 2.5 µA into 100 kΩ, 0.25 V.
  - The box: a CMOS output, ≤ 1 µA, 0.1 V on 100 kΩ.
- **"About 60 mA" nominal is not enough.** The worst case must stay at or above 60 mA, or the
  optical budget rests on no published row. Size for ~75 mA nominal with a 1 % resistor.
- **Bypass.** 10 µF and 100 nF from +5 V to GND at the resistor. The LED switches up to ~90 mA
  in about 100 ns. **If a load switch feeds the resistor, put the bypass on the switch's input,** as
  wl-sync does on purpose: after the switch it would hold the LED lit for 0.4–0.5 ms once the switch
  opens, which is long enough to be a command (§2.3).

### 2.2 A receiver (the far end's witness and status; the box's reward)

| HFBR-2412TZ pin | Connect to |
|---|---|
| 2 (VCC) | +5 V, **4.75–5.25 V** (every characteristic is stated over that range), with **100 nF to pin 3, leads ≤ 20 mm** |
| 3, 7 (COMMON) | GND |
| 6 (DATA) | the logic input, with a **pull-up** (below) |
| 1, 4, 5, 8 | NC or GND |

- **There is no internal pull-up.** DATA is an open collector.
  - **Lit:** it sinks, VOL ≤ 0.5 V at 8 mA.
  - **Dark:** it leaks up to **250 µA**. That is the guaranteed maximum, at VO = 18 V and
    PR < −40 dBm; the typical figure is 5 µA.
- **The rule below holds only:**
  - with the receiver's VCC inside 4.75–5.25 V;
  - with the far end's own input and clamp leakage added to the 250 µA. wl-sync's witness node
    totals 257 µA (an LVC541 input and a BAT54S), its status node 255 µA, and wl-xarcade's witness
    node 260 µA (an LVC1G17's 10 µA).
- **The pull-up rule.**
  - **R ≤ (V_pu,min − V_IH − 0.15 V) / 250 µA.** A dark fiber must still read HIGH with the full
    leakage.
  - **R ≥ V_pu,max / 8 mA.** A lit fiber must reach the stated VOL.
  - **VOL ≤ V_IL − 0.15 V** (Step 9r). A lit fiber must read LOW, and the only VOL the data sheet
    gives is 0.5 V, at 8 mA. No pull-up fixes an input that fails this: it needs another input or
    a higher rail.
    - An LVC541 (V_IL 0.8 V) has 0.30 V.
    - An MCP2221A (V_IL 0.2 × VDD) at 3.135 V has 0.627 V, only **0.127 V over VOL: short of the
      guard.** On wl-xarcade's 3.2505 V rail minimum it has 0.150 V, 0.1 mV inside: a bench item
      (its row 12c).

| Pull-up rail, input | Allowed | A good value |
|---|---|---|
| 3.3 V ±5 %, LVC541 (V_IH 2.0 V) | 433 Ω – 3.94 kΩ | 2.2 kΩ 1 % (dark ≥ 2.58 V) |
| 5 V ±5 %, an input with V_IH 2.0 V (5 V LVC, HCT) | 656 Ω – 10.4 kΩ | 4.7 kΩ 1 % |
| 3.3 V ±5 %, an input whose V_IH is 2.74 V | 433 Ω – 980 Ω | 680 Ω 1 % |

The table counts the receiver's 250 µA alone. With a peer's own leakage added, the same rows end at
**3.83 kΩ** for wl-sync's witness (257 µA) and 942 Ω for wl-xarcade's (260 µA). Both fitted values
sit inside.

A 5 V HC input (V_IH 0.7 × VCC) needs its own figure from the same rule; it is not one of the peers' inputs.

**The bound depends on the reader's V_IH** (Step 9p), so each reader sizes its own pull-up from its
own input's data sheet. Worked example, an MCP2221A's UART RX powered from the pull-up's own 3.3 V
rail (V_IH 0.8 × VDD, 2.51 V at 3.135 V): R ≤ (3.135 − 2.508 − 0.15) / 250 µA = **1.91 kΩ**, which 1.8 kΩ 1 % fits
(wl-xarcade's status reader is that part, §11). The rig's status reader is now the sync box's CM5
behind an SN74LVC541A on +3V3, with **R321 2.2 kΩ 1 % to +3V3: the table's LVC541 row** (§11;
read in wl-sync's netlist at `921608c`). With `U7`'s 5 µA counted, dark is ≥ 2.568 V at this draft's 3.135 V
corner and ≥ 2.668 V at wl-sync's 3.235 V board corner; its witness node reads ≥ 2.564 V and ≥ 2.664 V. All
four are calculated, not measured. (The table's 2.58 V leaves `U7`'s leakage out.)

**An unpowered receiver is taken to read HIGH, and that is an assumption** (Step 9r). It holds if the
receiver leaks no more unpowered than the 250 µA it is guaranteed powered. Broadcom does not publish the
unpowered figure, so each far end measures it (spec §12).

**Cap the far end's witness receiver whenever its fiber is out** (Step 9p). An **opaque** cap,
metal or black, **never clear**, goes on the witness receiver's port at the far end (wl-sync's,
wl-xarcade's) whenever no fiber is plugged into it, and the status receiver's the same way. The
receiver is guaranteed dark only below **0.1 µW (−40 dBm)**, and room light into an open port can
exceed that (§4). On the witness, lit is **"armed, idle"**, so an uncapped port can read a box that is
off, cut off or faulted as ready, and the reader sends requests that nothing receives. §9's rule 4
stops that reader within **15** requests, but only after the fact, and the animal gets nothing for
them. The cap is what keeps it from starting.

**The failure the rule prevents:** a dark receiver that may read LOW at the guaranteed leakage. On the witness, LOW is "armed, healthy,
idle". A pull-up that is too large makes a cut fiber or an unpowered box look healthy.
`tests/test_fiber_links.py` refuses 15 kΩ and 10 kΩ for exactly this reason.

### 2.3 The box's own reward input: a lit-width filter (fix round 1)

`U204` DATA → `R19` 2.2 kΩ to +5V → **`R218` 10 kΩ 1 % → `REWARD_IN_FILT`, `C214` 10 nF C0G to
GND** → `U205` (74HC14) → `REWARD_IN`.

- **Why it is there.** The receiver answers in about 0.1 µs, and between −40 and −24 dBm its output
  is not specified, so it may chatter. The box's edge monostable counts any input over about 10 µs.
- **What it rejects.** Any **isolated** lit pulse **shorter than 54.9 µs at every corner** (about
  85 µs typically). That covers the receiver's own start-up transient and the microsecond flashes
  a far end's reset or gate can make.
- **What it passes.** A **1 ms command at every corner, within 238 µs**: 4.2× margin. It releases
  within 0.21 ms, far inside the 5 ms gap.
- **The cost to timing.** The command-to-dose delay grows by 55–238 µs, inside the witness's ±1 ms
  budget.
- **What it does not stop:**
  - slow light (lamp flicker, daylight), or a far LED lit for milliseconds at a power edge;
  - **chatter**: a train of short pulses, as the receiver may give in its unspecified −40 to
    −24 dBm band. The RC integrates it; a train lit more than about half the time walks `C214`
    down through VT− however short each pulse is.
  - Against sustained light at the threshold the guard is the cap, the unplug-first rule and the
    link budget, not the filter. The peers' dark power edges stay mandatory.
- The timed model is `hardware/gen/fiber_links.py`. Its corners are tested in
  `tests/test_fiber_links.py`, with the unfiltered board and a 1 nF capacitor as negative controls.

## 3. The senses, and every witness state as light

The witness keeps spec §2.2's encoding. Each line level maps to light as follows: **LOW is lit,
HIGH is dark.** At a receiver wired as in §2.2, lit makes DATA LOW and dark makes it HIGH. The
far end's logic input therefore reads exactly the levels the copper line had.

| Witness state (spec §2.2) | Line | At the far receiver |
|---|---|---|
| Armed, healthy, idle | LOW | **lit**, DATA LOW |
| One dose (296.3 ms at the board's clock, about 300 ms) | HIGH pulse | **dark** for the dose, DATA HIGH |
| Fault, inhibited, priming or purging, a dose that did not complete | HIGH > `T_fault` (500 ms at one revolution) | **dark**, longer than `T_fault` |
| **The box off, its +5V gone, the fiber pulled or cut, the far receiver's port empty** | none (no light) | **dark**: reads as a fault once it passes `T_fault` |
| Configuration announcement (disarmed only) | 20 ms LOW pulses in a HIGH | 20 ms **lit** pulses inside dark |
| Configuration frame | a 1450 ms HIGH lead, four fields of 20 ms LOW pulses, a 1450 ms HIGH tail | dark 1450 ms, the fields' 20 ms lit pulses, dark 1450 ms |
| Restart (power cycle) | HIGH through the restart | dark. Power-up is disarmed (dark); arming lights it |

- **What changes between the boxes and the far ends: nothing a decoder sees.** The fiber moves each
  edge by the link's delay: typically ~0.1 µs, plus 5 ns per metre. No maximum is published, and
  `fiber_links.py` assumes 1 µs.
- **The two edges move by almost the same amount.** The difference between them, the pulse-width
  distortion, is typically 26 ns (Figure 7: 25–55 ns).
- **So every width keeps its meaning.** Against the 152.6 ms `min_dose`, the 46 ms minimum LOW, the
  35 ms rule for a broken HIGH, the 20 ms configuration pulses and the ±2.5 ms field-gap tolerance,
  the change is below 0.01 % of the shortest, even at the assumed 1 µs.

### 3.1 How a reader counts doses

These are the counting rules after PWD, unchanged from spec §2.2.

- **A dose** is a dark interval (DATA HIGH) that begins after a lit interval longer than 35 ms, ends
  in light, lasts at least `min_dose` (152.6 ms at one revolution) and less than `T_fault`
  (500 ms), **and has no lit pulse of 35 ms or less inside it** (Step 9r: a bridged dark is not a dose,
  as §6's table already says).
- **A dark interval of `T_fault` or more is a fault, never a dose.** That covers the box off, a cut
  fiber, priming, and a dose that failed. The configuration frame's lead and tail (1450 ms) are
  faults on their own.
- **A lit pulse of 35 ms or less inside dark never ends the dark interval.** That is the
  announcement: its 20 ms pulses are not dose boundaries.
- **A dark interval shorter than `min_dose` is not a dose.** It is recorded as an event of its own.
- **At a restart,** the dark before the record's first lit interval longer than 35 ms is not
  counted.
- **Not every HIGH is one dose.** The queue answers in §6 list the exceptions: configuration HIGHs,
  PRIME or PURGE fluid while a fault shows, doses started after a dose fault (which, until Step 9p,
  did not hold the queue), bridged doses, and a dose that reaches `T_fault`.

## 4. Fail-safe, case by case

| Case | Reward (into the box) | Witness (out) | Status (out) |
|---|---|---|---|
| The box powers up | `U204` and R19 rise with +5V. Any glitch inside POR, **about 27–58 ms** (calculated from R54 × C60 into an HCT14's VT+; §12 measures it), is cleared: POR clears the 74HC193 queue asynchronously. A lit interval under 55 µs never reaches the queue (§2.3). **The receiver's start-up time is not published:** a §12 bench row | dark until armed, then lit. **If the stall latch comes up set** (Step 9p; POR clears it, but it comes up set when a trip is still asserted as POR releases: NEAR, or a direction sampler's power-up state, neither of which has a POR), the ARM gate stays closed: no configuration frame, no arm, dark **until the first `PRIME`** (spec §9's session start) | dark (idle). A few-ms break while +5V is up and +3V3 is not; a stray byte is resynced (`docs/wl-xcon-interface-note.md` §1). Then `armed=0 why=gate` until the first `PRIME` if the stall latch came up set |
| The box powers down | nothing is queued; the box is off | dark: a fault after `T_fault` | dark, then silence: the 2500 ms rule |
| The far end powers up or down | **any flash of the far LED is a command.** A command after POR is **queued and delivered when ARM returns** (§6): the ARM gate does not discard it. The far end must hold its LED dark through its own power edges (gate pull-down; drive from a signal that is LOW through its reset). **A command line that is already HIGH when the far end's LED supply returns is a command too** (§6, the sync box's power dip) | the far receiver's reading while it is unpowered is the far end's to define. The box is unaffected | the same |
| The fiber is pulled or cut, or the port is empty | dark: no command | dark: a fault at `T_fault` | dark: idle, then silence: the 2500 ms rule |
| **The reward link is dead while the box is healthy** (the reward fiber out, a dead far transmitter; Step 9r) | dark: no command arrives, and nothing is queued | **lit, "armed, idle",** with no dark after a command | `armed=1`, `ovf` unchanged: **the status line cannot show it** (§6, layer B) |
| The far LED or its switch is stuck on | **one** rising edge, so **one** dose, then nothing: the input is edge-triggered | — | — |
| The box's LED switch (`Q201`) is stuck on | — | always lit, "armed, idle": **masks doses and faults.** The rewards themselves still run. A reader under §9's rule stops sending at its first resync with a request unwitnessed: after **at most 15** requests sent from the failure, and after the first if its requests are more than 350 ms apart (`run_reader` in `fiber_links.py`). **The chair rig has no such reader:** the sync box's third report is what stops it (§6, layer B) | — |
| The box's LED switch is stuck off, or the LED is open | — | always dark: reads as a fault | silence |
| **A jam or a dead encoder** (the stall latch sets; Step 9p) | **held:** the ARM gate closes, so nothing queued or new starts until `PRIME`; past 15, dropped (`ovf`). The dose in flight ends at the stall, its remainder abandoned (§6) | dark from the faulted dose's onset through `PRIME`, its park and the configuration frame; lit at the re-arm | `armed=0 why=gate` within 149.5 ms, the same reason as `PRIME`, `PURGE` and the park |
| **Ambient light into an open reward port** | **A residual hazard.** The receiver is guaranteed dark only below **0.1 µW (−40 dBm)** and guaranteed lit only above 4 µW (−24 dBm). Between the two its output is not specified, and it may chatter. An open port sees roughly 20 nW (−47 dBm) in office light: only ~7 dB under the undefined band (review 1's estimate). A lamp or window in view, a torch, or the open far end of a reward fiber still plugged into the box can enter it. A flicker lasting tens of microseconds is filtered out (§2.3); one lasting milliseconds is a command. Up to 15 queue, and they are delivered at ARM | an open witness port at the far end reads room light as "armed, idle": cap it | an open receiver at the PC reads light as a break: cap it |

**What this asks.**

- **The cap must hold the port below 0.1 µW at 820 nm,** under the worst lighting in view of it,
  including a torch held at the port.
- **The box's reward port: L-com DSTCP-RSTADPTN,** a rigid nickel-plated brass ST cap on a lanyard.
  - No maker publishes an 820 nm opacity for any ST cap found. A solid metal cap is opaque by its
    material; leakage around its skirt is what §12's torch row checks.
  - The lanyard keeps it on the box.
  - L-com's drawing could not be read, so its seat on the HFBR threaded port is shown by category
    only ("ST adapter"). §12's row checks that it seats and stays on `U204`'s port.
  - **Fallback:** L-com DSTCP-RSTADPTS, the same cap in stainless steel (€56.12). DigiKey held 5 of
    the brass cap and 1 of the stainless on 2026-12-14.
- **Broadcom's protective plug, shipped on each part, is not the cap.** AV02-0176EN's handling notes
  say it is "not meant to remain on the part".
- **Unplug the reward fiber at the box first, and cap the port.** If the fiber stays in the box and
  is unplugged at the far end, its open end carries room light to the receiver.
- **The far ends' receiver ports** (witness, status) are also capped when empty, with an opaque cap
  (metal or black, never clear; §2.2): open, they read light as "armed, idle" or as a break.
- **The §12 "Ambient light" row passes only if nothing is queued.** It is run with a torch held at
  the uncapped port, at the capped port, and at the open far end of a reward fiber still plugged
  into the box.

**Corrections to wl-xcon's survey** (`.superpowers/pc-specs/booth-fiber.md` in wl-xcon, read
2026-12-14):

1. It quoted the HFBR-14**x2**Z launched-power rows. Those are for the 200 µm-optimised part. The
   part for 50 or 62.5 µm is the 14**x4**Z (AV02-0176EN p.21).
2. It reasoned that the ARM gate discards a spurious reward (its line 339). The controller's queue answers
   (§6) say otherwise: a request made while disarmed is held and delivered when ARM returns. A
   spurious command after POR is therefore a dose, and the far end's power edges must be dark.
3. It recommended OM1 (62.5/125 µm). On OM1 a short link can overdrive the receiver by up to
   3.0 dB. 50/125 µm keeps every length inside the receiver's window with no attenuator.

## 5. Timing

| What | Figure | Against |
|---|---|---|
| Link delay | ~0.1 µs typical + 5 ns/m; **1 µs assumed** (unpublished) | 1 ms minimum command: < 0.3 % even at 300 m |
| Pulse-width distortion | 26 ns typical, 25–55 ns (Fig. 7); ≤ 1 µs assumed | 46 ms minimum LOW, 35 ms configuration ceiling: negligible |
| Status bit | 8.68 µs at 115200 baud | the assumed 1 µs is 0.115 bit; the typical 26 ns is 0.003 bit; a 16× UART tolerates ~0.25–0.4 bit |

- **The ≥ 5 ms LOW between commands is kept** (the controller's ruling R-L95). Spec §3.1 asked
  for it because `U6` took ~2 ms to turn off into a 100 kΩ pull-up.
  - The TLP291 turned *on* in about 2 µs (spec §4.1). The old input was hard to trigger because it
    needed about 1 mA into an LED, not because it was slow.
- **The box's input now releases within 0.21 ms** (§2.3), so it would separate commands well under
  a millisecond apart.
- The figure stays 5 ms all the same: no peer needs less (the kiosk sends 10 ms), and keeping it
  costs nothing.
- **A press of the sync box's manual button will be several commands** (Step 9r; decided 2026-12-23, not
  built; §6): N edges, each one dose, one at a time. Today it is one ~199 ms pulse, one dose.

## 6. Witness pacing (the controller's queue answers, as this draft states them)

**Every juicer runs its step clock at 675 Hz** (ruling R-L100). The 10 MHz fallback crystal (spec §4) would
need a revision of this draft and a firmware version that identifies it; until both exist, every juicer runs
at 675 Hz.

- **The queue is a 74HC193, up to 15 doses, cleared only at POR** (its CLR pin is tied to POR). An
  MCU reset does not clear it.
- **Disarm, PRIME and PURGE hold the queue;** requests are delivered when ARM returns. `ARM`
  gates every dose's start.
- **A dose fault holds the queue** (Step 9p, the stall hold; design-review BL-45). Fix round 5
  (C-1) found that it did not: the start gate had no stall term. Now `ARM_GATE_X = RUN_PERMIT ·
  PARK_N · STALL_N` (`U208`), so a latched stall closes the ARM gate and `DOSE_START_POS =
  QUEUE_NOT_EMPTY · RATE_LIMIT_READY · ARM · DOSE_ACTIVE_BAR` cannot fire until `PRIME` clears the
  latch. The supervisor reads the gate through `ARM_GATE_TAP` as before, so the status line reads
  `armed=0` within 149.5 ms, and the witness reads disarmed (dark). Requests go on queueing; past 15
  they are dropped and latch `ovf`.
- **A stall in the middle of a dose** (Step 9p; `tests/test_stall_hold.py`). The hold's second gate,
  `DOSE_END_N = DOSE_DONE_CLK · ARM_GATE_X` (ruling R-L103; `· STALL_N` at 3a3347d), resets the dose
  latch when the gate closes, here at the stall:
  - **the animal gets what was pumped before the stall, and no more.** A jam: the volume up to the
    jam. A dead encoder with the motor turning: the dose up to the watchdog's trip, at most 223 steps
    (1.12 revolutions) after the last believed index crossing. **The rest of that dose is abandoned,
    not resumed:** it is never delivered, and it is not witnessed either way, so a reader counts it
    "unwitnessed: delivered or not" (rule 4) and a host shows it as uncertain (§9);
  - **the witness** is dark from the dose's onset (it never completes) through the stall, `PRIME`,
    its park and the configuration frame, and lit at the re-arm; one fault, never a dose;
  - **the status line** reads `armed=0 why=gate` from the next line after the stall until the
    re-arm. It cannot tell a stall from `PRIME`, `PURGE` or the park (§12, wl-sync). **Planned**
    (the owner, 2026-12-19, "Firmware inference (i)"): it will read `why=stall` once the gate has
    been closed for 10 ms with no step since it closed (§12 item 8 gives the rule and its failure modes);
  - **requests queued at the stall are held, and run after the `PRIME`'s re-arm,** one per
    dose cycle, as after any disarm. Only POR clears the queue, **so doses held when a session ends are
    given in the next one** unless the box is switched off and on first ("Doses held when a session
    ends", below);
  - **why the dose is ended and not held:** with the gate alone, the stalled dose keeps
    `DOSE_ACTIVE` HIGH; the `PRIME` meant to clear the latch then re-latches it on its own park's
    index crossing (the early-crossing trip: `DOSE_ACTIVE` HIGH, the watchdog past 32), leaving the
    box disarmed, or, at a short park, reopens the gate on the dose's remainder, which runs with the
    witness held at fault. Both were found in the analysis; `tests/test_stall_hold.py` holds them as
    negative controls.
- **A `PRIME` or `PURGE` pressed during a dose ends it at the press, every time** (Step 9p fix round
  1, ruling R-L103): the button closes the ARM gate, which is a term of the dose latch's reset, so the
  remainder is abandoned, never resumed, and never witnessed ("unwitnessed: delivered or not"). The
  button then does what it always does (`PRIME` pumps forward to the next index, `PURGE` back). **One
  `PRIME` recovers:** a `PRIME` press is itself that `PRIME`; after a `PURGE`, the `PRIME` that
  always follows it. **The witness** is dark from the dose's onset through the closure and the
  re-arm's frame lead: one fault, never a dose. **The status line** reads `armed=0 why=gate`.
  Swept at every step of every preset: 3992 of 3992 presses end the dose at the press. At 3a3347d the press froze the dose and, where its park did
  not latch the stall, the remainder resumed after the park, unrequested and unwitnessed; before the
  hold it always could. One residual, with M-5's mechanism but inside the IWDG bound that excludes
  M-5 (firmware plan F-R13b: M-5 needs an unread gate of 103 ms, and the IWDG caps it at 77.97 ms):
  this one forges at 76.3 ms, so it is the first gate-closure forgery that bound does not exclude.
  **Decided 2026-12-19 ("Shorten the watchdog"): RL 66 keeps the gate unread for at most 74.71 ms,
  so the residual is closed: the firmware programs RL 66 (`iwdg.c`, ruling R-L104; §12).** Its
  cost is the working loop's cushion against the watchdog, 1.44× at the fastest LSI instead of 1.5×;
  ruling R-L105 accepts that (a loop that broke it would only reset the MCU, disarmed and safe). As it
  stood at RL 69: if one MCU stall of 76.3–77.97 ms (the IWDG resets a longer one) covers the whole closure of a `PURGE` pressed
  51.5–52.6 steps into a dose's last revolution, `ARM_SW` stays up and a reader can count that dark as
  one dose with one revolution less turned (spec §6.1).
- **A disarm through `ARM_SW`** (the supervisor: a DIP change, the float, the battery, the air
  sensor) does not close the ARM gate, so a dose in flight then freezes and resumes at the re-arm,
  as before Step 9p. Its witness is a spec §12 row.
- **Requests queue whenever they arrive,** including while the witness is dark. Only the queue-full
  guard suppresses them.
- **A request past 15 is dropped.** It sets the latched `QUEUE_OVERFLOW`, which the status line
  reports as `ovf`, and it **leaves no witness trace.**
  - A reader of the witness alone cannot see a dropped request.
  - The kiosk's refusal at 15 outstanding ("protocol 2") is what keeps it from happening.
- **Configuration frames run only while disarmed,** and they can run with doses queued. The first
  queued dose can bridge onto the frame's last HIGH. A reader then sees `BridgedHigh` or a fault.
- **One dose gives one HIGH (dark interval), except:**
  - configuration HIGHs while disarmed;
  - PRIME or PURGE fluid delivered while a fault shows;
  - a dose ended by a stall, whose dark runs on through the `PRIME` (Step 9p; until then, doses
    started after a dose fault, under its one dark);
  - bridged doses;
  - a dose that reaches `T_fault`.
- **GL only ever turns a dose into a fault.**
- **How long the line stays lit while doses are still owed** (fix round 2; re-review 1, I-7;
  `fiber_links.longest_lit_gap_in_step`, `longest_lit_gap_stalled`). The line goes lit at a dose's
  completion and dark again at the next dose's first quadrature transition. Between them:
  - the re-trigger inhibit, **33.5–34.5 steps (49.6–51.1 ms)**, counted from `DOSE_ACTIVE`'s fall,
    which the witness's fall never precedes;
  - up to **one step (1.48 ms)** from `DOSE_ACTIVE` rising, at any phase of the step clock, to the
    first commanded step;
  - up to **one step (1.48 ms)** from that step to the first quadrature transition, for a rotor in
    step (spec §2.2);
  - the crystal's 50 ppm adds 3 µs; the gates and the fiber add under 1 µs.
  - **Rotor in step: at most 54.1 ms.** §12 measures it.
  - **A stalled start: at most 194.8 ms.** A rotor that does not move keeps the line lit until it is
    forced dark at commanded edge 97 (v = 96), 96 steps after the first (spec §6.1). A rotor that
    starts late, anywhere before that, lies between the two bounds. Then the dose ends in a fault.
  - **A re-arm with doses held** (fix round 5, I-9; `fiber_links.longest_lit_after_rearm_held`).
    When ARM returns with doses queued the first starts at once (spec §2.2): 3.0 ms in step,
    143.7 ms stalled. But the lit run starts at the frame's 100 ms terminator, not at ARM, and a
    stalled tick can stretch the terminator to about 176 ms short of an IWDG reset. So the run is
    **up to 103.0 ms in step, and 243.7–319.7 ms stalled.** Fix round 2 said "at most 3.0 ms in
    step, or 143.7 ms stalled: inside both bounds"; it left out the terminator, and the stalled
    case is outside both.
- **Ready: lit for more than 60 ms.** That is 5.9 ms over the in-step bound, 4.9 ms after a reader's
  1 ms timestamps. It is not proof that the queue is empty: **during a stalled start the line reads
  "ready" for up to about 140 ms while doses are owed.**
- **A request sent into a box that is already lit and idle** starts a dose the box did not owe at
  the last dark, so its bound is counted from the request (fix round 3; re-review 2, I-8;
  `fiber_links.longest_lit_after_request`): the filter's detection (≤ 0.24 ms), the edge path to
  `DOSE_ACTIVE` (≤ 0.1 ms, assumed), up to a step to the first commanded edge, then up to a step to
  onset in step, or 96 steps to the forced rise stalled. **At most 3.3 ms in step, 144.0 ms
  stalled.** A request into a box still counting its inhibit, or with doses queued, goes dark no
  later than the bound from the last dark.
- **Queue empty (resync): lit for more than 350 ms since the later of the end of the last dark and
  the last request sent** (its leading, lit edge at the transmitter, §9). Counted that way, the
  longest the line stays lit while the box owes a dose is **319.7 ms** (the re-arm with doses held
  and a stalled first dose behind a stretched terminator), so 350 ms holds: 30.3 ms over it,
  **29.3 ms** after a reader's timestamps. It was 200 ms until fix round 5 (I-9), which wrote off
  held doses at such a re-arm; the cost of 350 ms is only the resync's latency. **Counted from the
  last dark alone it does not hold:** a request at 348 ms into an idle box goes dark up to 3.3 ms
  later, after the 350 ms mark, and a request at 250 ms with a stalled start goes dark at about
  394 ms.
- **"Ready" must never be used alone to zero an outstanding count.** A peer that zeroes its count on
  "ready" can over-send after a stalled start; requests past 15 are dropped, latch `ovf`, and leave
  no witness trace.
- **What a count left at a resync can mean** (fix round 4; wl-touchtrain's review, I-1). At a
  resync the queue is empty, so a count above zero is requests the box started unwitnessed, never
  completed or never queued. The witness cannot say which: **"unwitnessed: delivered or not"**.
  A box leaves a request unwitnessed only behind a **dark interval of at least `min_dose` that is
  not counted as a dose**, and only a request sent before that dark ended:

  | Explanation | What the reader sees on the witness |
  |---|---|
  | A fault: a stall at the start or mid-dose, a dose GL refuses, a dose that does not complete. **A stall holds the queue** (Step 9p): the faulted dose ends at the stall, and queued and new requests wait for `PRIME` and the re-arm | dark for `T_fault` or more, from the dose's onset (or 144 ms after the request, stalled) until `PRIME` and the re-arm |
  | A disarm: a DIP change, the float, the battery, the air sensor, `PRIME`, `PURGE`, the index park, and an MCU reset, the IWDG or the boot loader (`ARM_SW` reads disarmed while the MCU is in reset). A dose in flight is ended at a `PRIME`, `PURGE` or park (ruling R-L103) and frozen at an `ARM_SW` disarm, which is unmeasured; the queue holds | dark for `T_fault` or more, through the configuration frame's 1450 ms lead and tail; its 20 ms lit pulses do not end it (§3.1) |
  | The box off, or a power-up: POR clears the queue, and a request while the box is off or inside POR (about 27–58 ms) is never queued | dark from the loss through the first frame, which plays twice (ruling F-R14): two dark runs of `T_fault` or more, split by its 100 ms lit terminator |
  | A queued dose bridged onto a gate closure's dark (`BridgedHigh`), or two doses bridged by a late fall at one revolution | one dark run of at least `min_dose` and under `T_fault`, with a lit pulse of 35 ms or less inside it: not a dose |
  | The dark the record began in (`PartialAtRecordStart`), with a request sent during it | a dark with no observed start |

  Every one of them leaves the count at least as high as the requests it left unwitnessed until the
  resync, since such a request is never witnessed later. So **what a resync may write off, as
  unwitnessed, is at most the lowest the count has been since the end of the last such dark.**
  These are **not** explanations, and a count they leave stops the reader:
  - **`Q201` stuck on**, or a far end that reads lit when it should not (a pull-up over §2.2's
    limit with the box off, an uncapped far receiver in room light): no dark at all;
  - **a drop at the full queue**: no witness trace (it latches `ovf`). A reader that keeps rule 3
    never fills the queue itself, so one shows that something else queued requests;
  - **a dead reward link** (a cut or unplugged reward fiber, a dead far transmitter): requests go
    out and no dark comes;
  - a dark shorter than `min_dose` (`ShortHigh`): no dose the box makes is that short;
  - a command that breaks §5 (under 1 ms, or under 5 ms after the last): the reader's own fault. On the
    sync box a command that overlaps the manual button's pulse is one (below).

  `fiber_links.run_reader` is the rule as a reader runs it; `tests/test_fiber_links.py` runs each
  explanation (none stops), the stuck-lit witness at seven paces and after a fault (each stops
  within 15 requests), rule 3's dark stop and the 350 ms re-arm, and five negative controls: fix
  round 3's rule never stops a stuck-lit witness, a rule with no explanations stops on every one,
  an allowance that is never lowered lets 20 requests through, a reader without the dark stop sends
  15 into a fault, and 200 ms writes off three held doses at a stalled re-arm.
- **For the chair rig: who paces** (fix round 4, wl-xcon's review, F1; corrected in fix round 5,
  C-1 and ruling R-L99). On the rig wl-xcon commands doses through the sync box and does not see
  the witness live. wl-sync and wl-xcon have agreed that **wl-xcon paces by time** and the sync box
  only records.

  **The per-dose bound** (`fiber_links.dose_cycle_max`). A healthy, armed box can start the next
  dose at most this long after a request reaches it idle, or after the previous dose's
  `DOSE_ACTIVE` falls with doses queued: the filter and the edge path (0.34 ms), up to a step to
  the first commanded edge, the 200 N commanded steps, then the 34.5-step inhibit. That is
  **52.9 ms + 296.3 ms × N** (about half a step over the truth, so conservative). It counts
  commanded steps, not rotor motion:
  - **the stalled start** (194.8 ms lit) delays the witness inside `DOSE_ACTIVE` and adds nothing.
    The stall then latches a fault, which holds the queue (Step 9p, above);
  - **the first dose after a disarm or re-arm** starts at once when ARM returns, inside the same
    bound; the held doses then drain one per bound.

  | Preset | Bound | wl-xcon's 0.052 + 0.300 N s | Margin |
  |---|---|---|---|
  | 1 revolution | 349.2 ms | 352 ms | 2.8 ms |
  | 2 revolutions | 645.6 ms | 652 ms | 6.4 ms |
  | 3 revolutions | 941.9 ms | 952 ms | 10.1 ms |
  | 4 revolutions | 1238.2 ms | 1252 ms | 13.8 ms |

  **0.052 + 0.300 N s holds at every preset,** on this board's 675 Hz clock. The fallback 10 MHz
  crystal (327.7 ms a revolution; spec §4) would break it. The margin is thin at one revolution
  (0.8 %), and harmless: a request early by jitter only queues, and only the average rate matters.

  The pace holds only for a pump that is running, so (Step 9r; wl-xcon's review, 6):
  - **send one dose per bound,** not a reward's doses in one burst;
  - **stop the pacing clock while the box is not armed.** Nothing drains then. A clock that runs on
    believes the queue is empty at the re-arm, and sends more onto the doses still held;
  - **after a re-arm, allow one bound for each dose that may still be held** (§9's uncertain doses),
    before sending the next;
  - **a rise in `ovf` means a request was dropped:** stop, and mark one dose for each count as
    **uncertain**, never as "not given". The dropped request may have been a manual command or a power
    dip's edge, not wl-xcon's, and the sync box's record cannot rule that out: a dip's edge does not show
    on its reward line. `ovf` can undercount, and it restarts at 0 with the MCU, so a fall is a
    reset, not a repair.

  **Time pacing is not enough on its own** (Step 9r, correcting Step 9p; wl-sync's and wl-xcon's
  reviews). Time pacing with a pause on `armed=0` covers a disarm, a jam and a dead encoder: since the
  stall hold, a dose fault closes the ARM gate the supervisor reads, so the line reads `armed=0`. It
  works only while that line arrives, and it does not cover:
  - **a lost status line** (the box off, a flat battery, the status fiber out) or a lost link from the
    sync box to wl-xcon. No `armed=0` arrives, and a box that is off gives nothing;
  - **a dead reward link** (§4). The box stays `armed=1` and lit, `ovf` stays 0, and every dose sent is
    counted and not given;
  - **a witness stuck lit** (`Q201`). The doses are given, and nothing records them.

  **So the rig is "not armed" whenever any of these holds, and wl-xcon warns staff and pauses rewards**
  (the owner, 2026-12-23, "Warn and pause rewards"):
  1. the last valid status line reads `armed=0`;
  2. **no valid status line for 2500 ms;**
  3. **the sync box's report to wl-xcon has stopped.** Both layers below reach wl-xcon over that one
     link, so its loss is itself the alarm. How often the sync box reports, and how long a gap is a
     loss, is wl-sync's and wl-xcon's to set; no figure exists yet.

  **What ends a pause depends on its cause** (Step 9r fix round 1). Several faults leave the box reading
  `armed=1`, so that line alone must not end every pause. **Rewards resume only when no cause is left:**

  | Cause of the pause | What ends it |
  |---|---|
  | `armed=0`; no valid line for 2500 ms; the sync box's report lost | a valid line reads `armed=1`, with the report alive |
  | layer B: the witness dark for `T_fault` or more | the dark has ended **and** a valid line reads `armed=1` |
  | layer B: the sync board cannot send rewards | the sync box reports that it can |
  | layer B: a commanded dose that no dark follows, or a difference in the counts | **staff acknowledge it after checking the box. `armed=1` never clears it** |
  | a rise in `ovf` | **staff acknowledge it. `armed=1` never clears it,** nor does `ovf` restarting at 0 |
  | `cfg` differs from the calibration (below) | a valid line whose `cfg` matches |
  | a gap in the sync box's event numbers, or a restart of the sync box (wl-xcon's rule, below) | **staff acknowledge it** |

  **Who holds the pause** (Step 9r fix round 3). **The sync box reports each fault as a numbered event and
  restarts its comparison. wl-xcon latches the pause and holds the staff acknowledgement,** for a commanded
  dose without a dark, a difference in the counts and a rise in `ovf`. It keeps the latch across its own
  restart, and needs no acknowledgement sent back. wl-xcon agreed its half on 2026-12-23, on one condition,
  which **wl-sync accepted the same day:** every report carries the latest event number, and an id that changes
  when the sync box's recorder restarts. wl-xcon treats a gap in the
  numbers, or a restart, as a cause that staff acknowledge.

  **How late the pause is.** `armed=0` has finished arriving at the sync box's CM5 within 149.5 ms. The
  relay from there to wl-xcon comes on top and is **unmeasured**. After a loss it is 2500 ms and the relay: at one
  revolution and wl-xcon's pace, up to 8 doses can be sent in that time. They are uncertain (§9).

  **Two layers, both the owner's decision** ("Both A and B", 2026-12-19, as wl-xcon's dialog records
  it; §12; `docs/fiber-welfare-review.md`):
  1. **A: the hardware stall hold** (ruling R-L99; built in Step 9p, `U208`). A latched stall closes
     the ARM gate and ends the dose in flight; the queue holds until `PRIME`; `ARM_GATE_TAP` reports
     `armed=0` with no new MCU pin; the witness reads disarmed.
  2. **B: the sync box reports to wl-xcon**, over its existing link, and wl-xcon warns and pauses.
     Software only, and outside the dose path; **wl-sync's and wl-xcon's to build, not built.** Three
     reports (§12, wl-sync item 7):
     - **the witness dark for `T_fault` or more:** 500 / 800 / 1100 / 1400 ms by preset from the
       configuration announcement, else 1400; timed across lit pulses of 35 ms or less. **The dark is
       counted while the last valid status line reads `armed=1`, and also once the line has been silent
       for 2500 ms.** While the line is alive this fires only if the hold itself fails, a cross-check.
       When the line is lost it fires on any long dark, and so tells a box that is off or disarmed from a
       status fiber that is out;
     - **a sync board that cannot send rewards;**
     - **a commanded dose that no dark follows** (new, Step 9r). The sync box records both the command
       line and the witness, so it alone on the rig can see a dead reward link or a stuck-lit witness.
       **A command after which the witness is still lit 350 ms later, with no dark in between, was
       not taken or not witnessed.** With a dose owed the line stays lit at most 319.7 ms (above), so
       350 ms does not fire on a healthy box (wl-sync worked it out again and agrees), and each command has
       its own 350 ms. A dose reported this
       way is **uncertain** (§9): the report cannot say which of the two causes it was.
       **What it misses:** a dead link, if an unrelated dark falls inside the 350 ms; and a command lost
       close behind another dose. Only the count at the next resync can catch those.
     - **the third report's second form: commands against doses.** A command lost behind an earlier
       dose's dark does not show as above, so the sync box also compares wl-xcon's own commands plus
       each manual command (one press will be up to 8) with the doses witnessed (§3.1). Counting the edges on
       the reward line alone would miss a merge: a wl-xcon command that overlaps the button's pulse leaves
       one edge and one dose, and must show as one dose short. It compares by §9 rule 4 (Step 9r fix round 1):
       - **Compare only at a resync:** lit for more than 350 ms since the later of the last dark and the
         last command. At any other time doses may be running or held, and a difference means nothing.
       - **A difference that a dark explains** (a jam, `PRIME`, `PURGE`, a disarm, a power cycle) is
         written off as **uncertain**, is not a fault, and **the comparison restarts from zero.**
         Without this, one jam would leave the report on for good.
       - **Report only what no dark explains,** and any dose witnessed beyond the commands.
       - **Equal totals do not prove that no dose was lost or added:** one of each cancels. So the sync box
         reports the raw counts and every write-off, not only a difference. A power dip's extra edge never
         shows on the reward line (`RWD_DLVR` is ahead of the enable), only as a dose too many.
       - After the sync box itself restarts, the count is unknown until its first resync (rule 6).

  Until Step 9r the first report was counted only while `armed=1` and yet was said to fire if the status
  line was lost, which contradicts itself (wl-sync's blocking finding).

  **Doses held when a session ends** (Step 9r; wl-xcon's review, 4). A session that ends with the box
  disarmed can leave doses held. They would be given at the next session's `PRIME`, perhaps to another
  animal. **The owner's decision, as wl-xcon relayed it on 2026-12-23: "Clear by off/on, with a
  warning".** No hardware changes.
  - **Only a power cycle clears the queue, and it must come before the next `PRIME`.** A `PRIME`, a
    `PURGE`, a DIP change and an MCU reset all leave the doses held.
  - The host warns at the session's end, and again at the next start until it is done. Once the power
    cycle is confirmed, the first animal's count marks as not given **only the doses that cannot have
    started** (§9). The others stay uncertain.
  - **A `seq` that restarts at 0 is not proof on its own.** A watchdog or fault reset of the MCU restarts
    `seq` too, and leaves the queue (a 74HC193, cleared only by the power-on reset) as it was. The host
    keeps warning until **all three** hold:
    1. the status line was silent for more than 2500 ms **while the sync box's report stayed alive**;
    2. `seq` then restarted, lower than the last and near 0;
    3. staff confirm that they switched the box off and on.
  - **Leave it off for at least 10 s. That figure is cautious and unmeasured.** A shorter time may not
    let +5V fall far enough for the power-on reset to act. Spec §12 has the row that measures it.

  **The dose size** (Step 9r; wl-xcon's review, 5). One command is one dose of N revolutions, and N is
  set on the box. **wl-xcon compares the status line's `cfg=<N>rev` with the session's calibration
  before the first reward and on every line, and sends nothing while they differ.** A box set to 4 when
  the calibration says 1 gives four times the water charged, and takes 1238.2 ms a dose, not 349.2 ms, so the
  queue fills as well.

  **What the sync box can send that wl-xcon did not** (Step 9r; wl-sync's review, 2 and 3; read at wl-sync
  `921608c`). Its command line is an OR of wl-xcon's command and a hardware one-shot behind a manual
  button (`U69`, about 199 ms, into `U12`), and a load switch that feeds the reward LED drops out when a
  supply dips.
  - **The manual button, today's limit:**
    - wl-xcon's pause does not stop it, and wl-xcon does not count it;
    - a press while the box is disarmed is queued, and is given at the re-arm;
    - a press that overlaps a command merges with it into one edge, so one of the two doses is lost
      with no `ovf`, and not always visibly (below);
    - nothing on the board enforces §5's widths and gaps.
  - **The button, decided 2026-12-23, not built** (the owner; relayed by wl-sync). All in hardware, in the
    button's path only, ahead of the OR, and it works with the CM5 down.
    - **The gate.** A press counts only after the witness has been lit; otherwise it is ignored, not
      queued, and holding the button never fires later.
    - **The lit time.** wl-sync adopted this requirement of ours for its button: lit without a break for a time whose **shortest corner is at least 200 ms**. Any dark
      restarts it, and an announcement's 20 ms pulses do not add up. It must exceed 176 ms because a
      disarmed box can be lit that long: the frame's 100 ms terminator, stretched
      (`fiber_links.disarmed_lit_max`). wl-sync aims for over 350 ms if that needs no extra chip, which
      would also exclude a box with held doses about to run.
    - **N doses a press** (the owner: "programmable, four doses as base"). A dial on the sync box sets N
      from **1 to 8, shipped at 4**. At one revolution a press is about 200 µL, at four about 800 µL; the
      largest setting, 8 doses of four revolutions, is about 1.6 mL.
    - **One dose at a time.** The next command goes only after the last dose was seen: the witness went
      dark, came back, and stayed lit for the timer. So a dead reward link or a stuck-lit witness ends the
      sequence after one command. A dark longer than any good dose, or a drop of the reward enable, drops
      the rest, and they are never sent later. A second press during the sequence is ignored.
    - **The dark limit.** Also adopted by wl-sync: its **shortest corner is over 1400 ms and its longest
      under 3 s**, and a lit run of 35 ms or less neither ends nor restarts that dark. Over 1400 ms, no good
      dose is cut off (`T_fault` at four revolutions). Under 3 s, a disarm and re-arm always ends the
      sequence, since every re-arm plays a whole frame first: 3460 ms or more, broken only by 20 ms pulses.
    - **With wl-xcon's commands** (wl-sync's plan, relayed 2026-12-23; not built): a press never gives more
      than N doses, and wl-xcon's command is never delayed or blocked **by the button** (the reward enable and
      the planned lockout can block it). wl-sync aims to cut the button's pulse from ~199 ms to a few ms, so
      that few commands overlap it. When they do, one dose is given for two commands:
      - a command that arrives during a button pulse shows as one dose short;
      - **a button pulse wholly inside a command does not show at all.** The sync box knows a manual command
        only by an edge on `RWD_DLVR` with none on `RWD_CMD`, and here there is none. The one dose is given and
        counted as wl-xcon's; the manual one is lost. So a press can give fewer than N doses, unseen.
    - **Manual doses and the animal's intake** (Step 9r fix round 2). wl-sync plans to report each manual
      command to wl-xcon as its own event; that software is not written. **Until it is, manual doses are
      missing from wl-xcon's total, and staff must add them.** Once reported and witnessed, they count
      toward the upper limit like any other dose.
    - **These are agreed requirements, not designed values.** The timers' real corners follow when wl-sync
      has designed them.
    - **It keeps working while wl-xcon has paused rewards: decided** (the owner, 2026-12-23, "Yes, keep it
      working"). Staff are responsible for the animal's limit when they press it, and add the doses
      themselves until the software counts them.
    - **What it will not stop:**
      - **a press during a pause while the box is armed and lit.** The gate tests the witness, not
        wl-xcon's pause: a silent status line, a lost sync-box report, a `cfg` mismatch, a rise in `ovf`
        or a session limit does not block the button;
      - **a press at a re-arm with doses held,** if the lit time is under 319.7 ms: the line is lit that
        long before the first held dose shows;
      - a press in the window between a request and its dark (up to 3.3 ms, or 144.0 ms stalled);
      - a witness stuck lit, or an uncapped witness receiver in room light (§2.2): one command a press.
  - **A power dip, today's limit: one possible extra dose per dip.** The enable holds the LED dark below
    its trip (4.584–4.717 V on `+5V_FIB`), but it ignores the command line. If the line is HIGH when the
    enable returns, the LED lights: a new edge, and so a command. A dip during a command can therefore
    send a second. As a supply collapses, a lit LED can stay lit up to 5.5 µs below 4.57 V, which the box's
    filter rejects (§2.3). Rewards are certain to be available only above 4.717 V.
  - **The dip, decided 2026-12-23, not built** (the owner; relayed by wl-sync): a hardware lockout. After
    any drop of the reward enable the LED lights again only on a **new** command edge. A dip may then cut a
    command short, but must not send a second one.
  - **Also planned, as a cross-check:** the sync box's comparison of doses commanded with doses witnessed.
    That software does not exist yet.

  **Withdrawn: fix round 4's (b),** the sync box refusing past 15 outstanding. wl-sync keeps
  firmware out of the dose path, and the C-1 premise it rested on (a fault fills the queue) was
  false.

  **The kiosk** (wl-touchtrain main `00c4ca5`, protocol 2, built; Step 9r). Its bridge is a reader of
  the witness and keeps §9's rules: it stops at `T_fault` by the session's preset (a fixed 1.45 s only
  before the first open after a reset), discards the pulses it has not started, and accepts one reward
  at a time. So at most the last reward's doses (1–15) can be left in the box (§12).

## 7. The fiber, the cable and the lengths

- **Fiber: 50/125 µm multimode, OM2, OM3 or OM4.** The lab's OM4 stock is 50 µm and fits.
- **Budget.**
  - The weakest new transmitter, less 1.5 dB for ageing, leaves **2.7 dB** to the receiver's floor.
  - The brightest stays 0.8 dB under the ceiling at zero length.
  - The cable figures are assumptions (ANSI/TIA-568 limits: 3.5 dB/km, 0.75 dB a mated pair).
  - **The contract asks ≤ 100 m and ≤ 2 inline matings.** At that corner the budget leaves
    **0.85 dB beyond ageing**: the margin for a dirty ferrule or a tight bend. This draft publishes
    that margin, not a maximum length.
  - **Install pass: ≥ −22.5 dBm received** at each link's installed length. That is the floor plus
    the 1.5 dB ageing allowance; a link that passes at −23.9 dBm on day one has nothing left for
    ageing.
  - **The witness transmitter runs lit for most of a session,** at up to 87 mA, inside a box of up
    to 66 °C. That is within the part's ratings (TA −40 to +85 °C, IF dc ≤ 100 mA). Its ageing at
    that duty is unpublished, so spec §12 measures launched power hot and after burn-in.
- **Not 62.5/125 µm (OM1).** A short OM1 link can exceed the receiver's −10 dBm ceiling by up to
  3.0 dB.
- **Not 200 µm PCS.** It overdrives by up to 10.5 dB and is outside the receiver's fiber range.
- **Cabling.** The fibers can travel together, with an ST on each fiber:
  - **one duplex ST–ST cord** for the reward and witness (one in, one out, to the same peer);
  - plus **one simplex ST–ST cord** for the status (to the same peer: the sync box, or the kiosk's
    carrier);
  - or a 4-fiber breakout cable with one fiber spare.

  Label each ST by link. A swapped pair is a dead link, not a dangerous one:
  - **the reward with either other fiber:** a receiver into a receiver is dark, and so is a transmitter
    into a transmitter;
  - **the witness and the status, at either end** (Step 9r). Both carry light, but neither can be
    mistaken for the other:
    - **the status light in the witness receiver** is dark between lines, and never lit for longer than
      nine bits (78 µs) inside one, or a few milliseconds at a power edge. It never reaches "ready"
      (60 ms), and no dose is counted, since a dose must follow more than 35 ms of light. It reads as a
      fault;
    - **the witness light in the status receiver** is a break while lit, and gives no line with a valid
      CRC-8. It reads as silence: not armed after 2500 ms.

## 8. Why this many fibers

On 2026-12-14 the owner's remark, as the controller relayed it, was "Why 4 fiber lines. Surely 1 is
enough." That remark is the reason a fourth fiber was rejected (recorded in `hardware/juicer/design-review.md`,
"Owner's answers since the sign-off, 2026-12-14"). **It is three, not four.**

- **A fourth fiber for "ready" is not proposed.** It is rejected in §9: the witness already carries
  "ready".
- **One fiber per direction is the minimum with these parts.** Each HFBR part is simplex: one LED or
  one receiver per port. The reward comes in and the witness goes out, so even one peer needs two
  fibers.
- **No published single-fiber bidirectional part was found** in the data sheets read for this step
  (AV02-0176EN covers transmitters and receivers only). Bidirectional single-fiber transceivers
  exist in the telecom SFP class, but none was read here. They are data-coded, not DC-coupled,
  which a level-and-edge protocol like the witness needs. Using one would be a redesign, not a
  part swap.
- **The witness stays separate from the status serial,** and that is a welfare property, not a
  convenience:
  - the witness is made in hardware from the rotor encoder, with no firmware in its path
    (spec §4.3, §6.1);
  - its edges are the delivery record's timestamps, ±1 ms about a fixed offset;
  - the status line is formatted by the supervisor's firmware, a line at a time.
  Putting both on one fiber means one of two things. Either the firmware carries the witness,
  which removes the property spec §4.3 exists to keep: the supervisor "can only ever subtract",
  and it cannot forge a dose on the witness. Or a hardware multiplexer interleaves them, which
  changes the witness's timing and its decoder.
- **Two fibers would do the job only by dropping the status serial.** "Ready" would then come from
  the witness (§9), and the cost is real:
  - the reasons (`why`), the battery, `revs`, and **`ovf`, the only trace of a request dropped at
    the full queue**, would no longer reach any host;
  - the dose record itself (the witness) would be untouched.

  That weakens the welfare monitoring, not the delivery record. **Three, by the controller's ruling R-L95** (§12): two would lose `ovf` and the battery report.

## 9. The "ready" indication (options for wl-xarcade)

| Option | Latency from ARM changing | Fail-safe sense | Cost | Contract change |
|---|---|---|---|---|
| **A. The witness level** | ready: **lit for > 60 ms**. The lit run starts at the frame's terminator, 100 ms before ARM (up to 176 ms stretched), so at an arm "ready" shows 40–116 ms **before** ARM rises (rule 2). Not ready: any dark (at once). Queue empty: lit for > 350 ms | dark (off, cut, fault, disarmed, dosing) is "not ready" | none: the fiber is already there | none: a reading rule on the existing witness |
| B. Status serial `armed` / `why` | ≤ 149.5 ms after ARM changes; heartbeat ~1000 ms; silence for 2500 ms means dead | silence is "not ready" | none, if the kiosk has the status fiber; otherwise a fiber and a receiver | none: a reader of the existing line. Firmware-made |
| C. A 4th fiber from `ARM_GATE_TAP_MCU` / PB14 | ~µs | dark | a transmitter, a fiber and a receiver per box | a new link. **Rejected:** A gives the same answer in hardware with no new part |

**The ruling is A, with B as the reason channel** (the controller's ruling R-L95). A needs no
firmware, and it is on the fiber the kiosk already reads. B adds why the box is not ready.

**The rule a peer implements.**

1. **Count outstanding requests as requests sent less completed doses witnessed.** A completed dose
   is a dark interval counted by §3.1: dark for at least `min_dose` and less than `T_fault`, after a
   lit interval longer than 35 ms, and with no lit pulse of 35 ms or less inside it.
2. **Ready** = lit, and more than **60 ms** since the last dark. **Not ready** = dark, at once. Ready
   says the box is armed and idle **now**, with one exception: the frame's lit terminator (100 ms,
   up to about 176 ms stretched) also reads "ready" for its last 40–116 ms, while the box is
   still disarmed and may never arm. That is harmless: a request then is held, and delivered at
   the arm or the next one. "Ready" may also still owe doses: after a stalled start the line is
   lit for up to about 195 ms with a dose commanded, and at a re-arm with doses held for up to
   about 320 ms (§6).
3. **Never zero, or lower, the count on "ready".** Keep sending only while the count is under 15,
   **and send nothing while the witness has been dark for `T_fault` or longer** (fix round 5,
   C-1). Since Step 9p a stall holds the queue, so a request then is no longer stepped into a jam:
   it is held, and delivered after the `PRIME`'s re-arm, unpaced by the reader. The rule stands for
   that reason. A dark is timed across lit pulses of 35 ms or less, so a frame's fields do not
   restart it.
4. **Resync** only on **lit for more than 350 ms since the later of the end of the last dark and
   the last request sent** (200 ms until fix round 5). Restart the timer at every request. **"The last request sent" is the
   leading (lit) edge of the last command at the transmitter,** not the moment the peer's
   software decided to send it: a bridge that queues requests internally times them as they
   leave. A resync means armed with the queue empty.
   - **Count zero:** nothing to do.
   - **Count above zero, and no higher than the lowest it has been since the end of the last dark
     interval that was not a dose and is at least `min_dose` long** (a fault, a disarm, a bridged
     run, or the dark the record began in; §6 lists what each is): the difference is requests
     that dark explains. Set the count to zero and **log the difference as "unwitnessed:
     delivered or not"**, never as doses and never as "lost": behind a fault they may have been
     delivered.
   - **Otherwise** (above zero with no such dark since the last resync, or above that lowest
     count): **the witness has lost doses silently** (a stuck-lit witness, a far end that reads lit,
     a dead reward link, a drop at the full queue). **Stop sending until the session is reset,** and log it.
     **A session reset clears the stop, not the count** (Step 9r). Nobody has accounted for those
     requests, so the count stays as it is, and a reader that sends on it stops again at the next
     resync. It comes down only when the doses are witnessed, when a later dark explains them (the
     box disarmed and re-armed, or power-cycled) and a resync writes them off, or when the reader
     itself restarts (rule 6). wl-xarcade's bridge does this, and also sends nothing until the
     count is zero.

   A stuck-on `Q201` then stops the reader after at most **15** requests sent from the failure,
   and after the first if its requests are more than 350 ms apart (§4).

   **Uncertain doses: show apart, err to safety** (the owner, 2026-12-19, as wl-xcon's dialog
   records it). A request a reader writes off as "unwitnessed: delivered or not" is an **uncertain
   dose**. A host:
   - shows uncertain doses as a **separate "uncertain" amount**, never added to the doses given or
     to the doses withheld;
   - **counts them as given** when it checks any **upper** limit (a session's or a day's maximum);
   - **counts them as not given** when it checks the **minimum** (the animal's required intake);
   - leaves them for staff to **settle with the reservoir reading in mL**.

   A stall's abandoned remainder (§6) is one: the witness cannot say how much of the dose was
   pumped.

   **On the chair rig nothing writes a request off,** since wl-xcon does not see the witness (Step 9r;
   wl-xcon's review, 3). `armed=0` says that the box stopped. It does not say whether a dose was in
   flight, which one, or how many are held. So, until the sync box reports the witnessed count, **every
   dose sent and not yet due to have finished when the box disarmed is uncertain.** A dose is due
   0.052 + 0.300 N s after it could start (§6). Each manual command (one press will be up to 8) and
   any other command ahead of it in the queue makes it later: allow one bound for **each command**, not each
   press, that the sync box reports. Until the lockout is built, a power dip's extra dose (§6) makes it later
   too, and no command report shows it.
   - **The clock** (Step 9r fix round 3; wl-sync accepts it as a requirement): the sync box relays every valid
     line with its arrival time at the CM5, on the clock that stamps `rwd_cmd`. **Take the bounds below from
     that stamp, so that the relay's delay drops out.** If wl-xcon uses its own arrival time instead, it must
     also subtract the longest relay delay, once that is measured.
   - **Take the earliest moment the box can have disarmed: the arrival of the last valid `armed=1` line at the
     CM5, less 149.5 ms** (Step 9r fix round 1). A line shows the state from before it was
     sent, so its arrival alone is too late. This holds after a silence, a lost line and an MCU reset alike.
     A tighter bound, 149.5 ms before `armed=0` arrived there, is allowed **only if that
     line's `seq` follows the last `armed=1` line's directly:** no line lost, no restart.
   - Doses sent after that moment, before the pause took hold, are uncertain too.
   - **Held doses may be delivered late,** after the `PRIME`'s re-arm. They stay uncertain until the
     witness record settles them.
   - **After a confirmed power cycle** (§6) **a dose is "not given" only if it cannot have started** by the
     **latest** moment the box can have disarmed, and the box has not armed since. Every other dose stays
     uncertain: several may have been given in full before the box stopped, and booking them as not given
     would understate the intake against the upper limit ("err to safety").
     - After an `armed=0` line, the latest moment is that line's arrival at the sync box. A dose sent
       later cannot have started. One sent earlier may have.
     - After a silence with no `armed=0`, the box may have run on until it was switched off, so nothing
       sent before that is "not given" without the witness record.
   - The witness record settles all of them offline.
5. A dark interval of `T_fault` or more is a fault (§3.1). It never counts as a dose.
6. **After a reader restarts, its count is unknown, and it sends nothing until a resync** (Step 9r). The
   box may still hold what the reader sent before. Rule 4's timer starts at the restart if the reader has
   seen no dark and sent nothing since. That first resync sets the count to zero and known. It cannot say
   what became of the doses owed before the restart: they are uncertain, and the witness record settles
   them.

**Why 60 ms and 350 ms, and not 35, 55 or 200.**

- While a queue drains, the line is lit for up to 54.1 ms between doses. A 35 ms or 55 ms rule would
  call those gaps "ready" (the 55 ms of fix round 1 left no margin once a reader's 1 ms timestamps
  are counted).
- A stalled start is lit for up to 194.8 ms, and a re-arm with doses held for up to 319.7 ms, so no
  "ready" threshold short enough to be useful can also mean "queue empty". The two thresholds are therefore separate, and the resync timer
  restarts at every request, because a request into an idle box starts a new dose.
- Configuration pulses are lit for 20 ms and only while disarmed, so they pass neither. The frame's
  terminator (100–176 ms) passes "ready" but never "queue empty" (rule 2).

The witness is the record; the count is reconciled against it, never against "ready", and a count
the record cannot explain stops the sender.

## 10. Touchtrain's six questions, at the part pins

1. **The witness: its sense, its output type, and whether "LOW = armed/idle at an open-collector
   output" can be kept.**
   - **Yes, exactly.** The kiosk fits an HFBR-2412TZ. Its pin 6, DATA, is an open collector that is
     LOW when lit, and lit is armed and idle.
   - Its output replaces the kiosk's optocoupler. Its pull-up, though, must meet §2.2's rule.
   - **10 kΩ to 3.3 V fails it.** Dark, the receiver may leak up to its guaranteed 250 µA (typically
     5 µA). At that leakage the line sits at about 0.6–0.8 V, which reads "armed, idle" when the
     box is off.
   - If the kiosk's input needs 2.74 V, the window at 3.3 V is 433–980 Ω (680 Ω 1 % fits). At
     V_IH 2.0 V it is up to 3.94 kΩ. (wl-xarcade now fits 680 Ω 1 %, §12.)
   - **A buffered adapter is allowed** (fix round 4, m-2). The rule binds the node the receiver's
     DATA drives. If the kiosk reads the witness through an adapter whose receiver meets §2.2's
     rule at its own DATA node, and whose output reads **HIGH (fault, not ready) when the adapter
     is unpowered, unplugged, or its fiber dark**, the kiosk's own 10 kΩ behind that output is not
     a defect: the adapter's output, not a receiver's leakage, sets the level there. The adapter's
     maker or builder shows both, and the second is a bench row: unpowered, pulled and dark, each
     must read "not ready".
2. **The reward: drive, current, minimum pulse.**
   - The kiosk drives an HFBR-1414TZ at 60–100 mA, through 43 Ω 1 % from its 5 V and a low-side
     N-FET (§2.1). Its 5 V-through-100 Ω logic drive is no longer the interface: it drives the
     FET's gate.
   - **Lit is a command.** The minimum command is still ≥ 1 ms lit, and the gap between commands
     still ≥ 5 ms dark (§5).
   - The LED must stay dark through the kiosk's own power-up and power-down (§4).
3. **A dark fiber on each link.**
   - Reward: no command.
   - Witness: dark, so a fault once it passes `T_fault`, and never "ready".
   - Status: idle, then silence.
4. **Timing against the 46 ms minimum LOW and the 35 ms configuration ceiling.** The link moves
   each edge by about 0.1 µs (1 µs assumed) and changes widths by about 26 ns. Both figures keep
   their meaning (§5).
5. **The status: baud, sense, and who powers the PC receiver.**
   - 115200 baud, 8N1.
   - Mark (idle) is dark, and space is lit, so DATA reads as a normal UART with no inversion.
   - **The board that carries the receiver powers it** from a regulated 5 V (§11), not the PC:
     wl-xarcade's carrier makes its own `+5V_FIB` from 12 V, and wl-sync's board has its own. The box
     powers only its transmitter.
6. **Exact parts and connectors.**
   - Transmitter: **Broadcom HFBR-1414TZ**. Receiver: **HFBR-2412TZ**.
   - Both are **threaded ST**, the "T" option, with the standard plastic port (not the conductive C or
     metal M option). The panel nut is a C&K 472706201, no washer (§12, "The nut").
   - The reward port's cap is L-com DSTCP-RSTADPTN, metal (§4).
   - Fiber: **50/125 µm multimode, ST–ST**.
   - Data sheet: Broadcom AV02-0176EN.

## 11. The status line's far end, from published parts

**Where the status receiver sits** (fix round 4; wl-xcon's F3, settled with wl-sync):
- **the rig: on the sync box, ending on its CM5** (wl-sync's owner, 2026-12-19). Read in wl-sync's
  netlist at `921608c` (`origin/breakout-rev-b`; not merged to its `main`, not built):
  **`U97` HFBR-2412TZ → `U7` SN74LVC541A on +3V3 → the CM5's GPIO19 (`J7` pin 35), read by a PIO
  UART**, with **`R321` 2.2 kΩ 1 % to +3V3**, §2.2's LVC541 row (433 Ω – 3.94 kΩ). Dark reads
  **≥ 2.568 V at this draft's corner and ≥ 2.668 V at wl-sync's board corner** (calculated, `U7`'s
  5 µA included). `U99`, the MCP2221A the sync board carried for this line, is removed.
  The pull-up's +3V3 stays up while the receiver's `+5V_FIB` is
  off, so **an unpowered receiver should read HIGH (mark)**, the UART's idle, and send no characters
  (an assumption about its leakage, §2.2). The
  CM5 also relays the line to wl-xcon and makes layer B's three reports (§6). None of that software
  is written;
- **the kiosk: on wl-xarcade's carrier** (its owner's choice, 2026-12-19; R77 in §12): its second
  HFBR-2412TZ (the third fiber part) into an MCP2221A with its own USB-C to the kiosk PC, its pull-up sized from the
  MCP2221A's V_IH (§2.2's worked example: ≤ 1.91 kΩ at 3.3 V): it fits 1.8 kΩ 1 % to +3V3.

Either way the rules below hold at the receiver. A host that stamps each line on arrival keeps the
±250 ms alignment of `docs/wl-xcon-interface-note.md` §7.

- **Receiver.** An HFBR-2412TZ (AV02-0176EN):
  - pin 2 to a **regulated 5 V inside 4.75–5.25 V**, with 100 nF to pin 3 at the pins;
    - both boards make this rail themselves (`+5V_FIB`);
    - a USB VBUS is a poor source: a hub and a long cable can bring it below 4.75 V, outside the
      range the receiver is characterised over;
  - pins 3 and 7 to the adapter's GND;
  - pin 6 to the reader's RX (the rig CM5's LVC541, or the kiosk's MCP2221A), with a **pull-up to that reader's
    3.3 V I/O supply sized by §2.2 from its own V_IH**: 2.2 kΩ 1 % for the LVC541 (V_IH 2.0 V); the
    MCP2221A's 0.8 × VDD does not allow it (≤ 1.91 kΩ; 1.8 kΩ fits).
- **The reader.** Its maker's data sheet sets the RX input's V_IH, and the pull-up follows §2.2.
- **Draw.** The receiver takes ≤ 10 mA.
- **No inversion is set** (`docs/wl-xcon-interface-note.md` §1).
- **Construction.** Settled: wl-sync's breakout rev B carries the rig's receiver, and wl-xarcade's
  carrier the kiosk's.

## 12. Open questions and settled items

**For the owner:**

- ~~sign or return `docs/fiber-welfare-review.md`~~ **signed 2026-12-19** ("Sign as written", on
  `9e935a2`); ~~re-confirm Step 9p's changes to it~~ **re-confirmed 2026-12-19** ("Confirm"), the
  list under its signature;
- **the stall hold: decided and built** (the owner, 2026-12-19: "Design the hold"; Step 9p, `U208`;
  §6). **Confirmed 2026-12-19** ("Confirm"): that a stalled dose's remainder is abandoned, not resumed (the only safe
  form the analysis found, §6); that a `PRIME` or `PURGE` pressed mid-dose now ends that dose at the
  press, every time, and one `PRIME` recovers (ruling R-L103, Step 9p fix round 1; the first Step 9p
  build usually needed a second `PRIME`); and that a box whose stall latch comes up set
  stays disarmed until the session's first `PRIME` (§4; spec §9);
- **the two layers: decided** (the owner, 2026-12-19, "Both A and B"): A, the hold, built; B, the
  sync box's reports, wl-sync's and wl-xcon's to build (§6);
- **the chair rig's losses: decided 2026-12-23** (Step 9r, §6):
  - a silent status line or a lost sync-box report: **"Warn and pause rewards"**;
  - doses held when a session ends: **"Clear by off/on, with a warning"** (as wl-xcon relayed it);
  - the sync box's manual button: **"Block it when not armed"**; wl-sync relayed the hardware form he
    then chose in its session (§6). Doses a press: **"programmable, four doses as base"**. While
    wl-xcon has paused rewards: **"Yes, keep it working"**. Decided, not built;
  - the sync box's power dip: a hardware lockout, as wl-sync relayed it. Decided, not built. It
    replaces his earlier answer of the same day, "Accept and record it"; until it is built, one
    possible extra dose per dip stands as the limit;
- **Step 9r's changes to `docs/fiber-welfare-review.md`: re-confirmed** (2026-12-23, "Confirm", on the text at
  `02098ba`; its last list);
- **uncertain doses: decided** (the owner, 2026-12-19, "Show apart, err to safety"; §9);
- **the `PURGE` residual** (Step 9p fix round 1, §6): **decided 2026-12-19, "Shorten the watchdog":
  RL 66, built in `firmware/platform/g030/iwdg.c` (ruling R-L104); the residual is closed in
  firmware.** Rule 2's cushion at the fastest LSI is 1.44× (43.71 ms to 63.03 ms; ruling R-L105 accepts it: breaking rule 2 only resets the MCU (outputs safe, disarmed), no PR/RL reaches 1.5× with rule 1 under 76.3 ms, and 19.3 ms are spare). The options were: accept it,
  or remove it by shortening the IWDG. The remedy changes firmware plan Task 13's rule 1: RL 69 → 66 at PR = 3 puts the
  longest unread gate at 74.71 ms (2.0 + 72.68 + one LSI period, at 29.5 kHz), 1.6 ms under the
  residual's 76.3 ms floor (RL 67 leaves 75.80 ms, only 0.5 ms under it). At the fastest LSI
  (34 kHz) the timeout falls from 65.85 ms to 63.03 ms. **That is feasible:** the longest
  legitimate kick-to-kick is 43.71 ms on the image (45.625 ms on the hand budget), and RL 66 sits
  inside the window RL 48–92 that budget allows. It is a firmware change, and Task 13's bench row
  and the spec §12 rows that quote 65.8–76.0 ms and 77.97 ms move with it;
- **whether the status line should tell a stall apart** (wl-sync's question, below): **decided
  2026-12-19, "Firmware inference (i)"**: a `stall` reason, planned, no hardware change; a contract
  change for all three peers (item 8 below).

**The seating fixture SF1: decided 2026-12-19, "PCBWay machines it":** PCBWay's CNC service makes it
from `fixture.step` on the same order as the boards and returns it with them. It is unpriced until
quoted; the owner sees the quote before the order is paid (a process step, not his words: the route as the controller's question put it, "You'll see the quote before paying").

**The cost since Step 9p: €641.50 priced** plus the extra SN74HC74DR: ruling R-L102 drops M12's
loose HFBR-1414TZ (−€29.32) from Step 9o Part B's €669.79, giving €640.47, and the stall hold adds
U208 (€0.85) and C215 (€0.18). The seating fixture is unpriced until PCBWay quotes its CNC by hand (the owner sees the quote before paying: a process step, not his words: the route as the controller's question put it, "You'll see the quote before paying").

**The cost: accepted by the owner on 2026-12-16**, through the controller's question dialog:
"accept, but look for a different nut or alternative port first, that seems excessively expensive (unless it includes nuts for more than one device)". So **€732.20 priced**, on the Farnell kit basis (€754.16 at DigiKey's
€126.62 for the kit), is accepted. **The nut stays open:** a separate task is looking for a cheaper
nut or another port. **That came the same day as the controller's ruling R-L96, below: €629.79 priced: the accepted €732.20 less the HFBR-4411Z kit (€104.66) plus three C&K 472706201 nuts (€2.25). This **reduces** the figure the owner accepted on 2026-12-16 by €102.41.**

**Settled by the controller (ruling R-L95, 2026-12-14, on review 1's triage).** These are the
controller's rulings, not the owner's.

| Item | Ruling |
|---|---|
| The command gap | **Keep ≥ 5 ms** (§5) |
| Fiber | **50/125 µm, OM2–OM4** (§7). wl-xcon to agree |
| "Ready" | **A, the witness level** (lit > 60 ms; queue empty at lit > **350 ms** since the later of the last dark and the last request; 200 ms as ruled, raised in fix round 5, I-9), with **B, status `armed` / `why`, as the reason channel** (§6, §9). *Fix round 4:* a resync that finds a count no dark explains stops the reader (§9 rule 4). *Fix round 5:* queue empty is lit > **350 ms** (I-9), and no request while dark ≥ `T_fault` (rule 3) |
| How many fibers | **Three** (§8) |
| Ambient light | **The metal cap and unplugging the reward fiber at the box first.** No further guard (§4) |
| The receiver's start-up | **Accept the §12 bench row** in place of the unpublished behaviour |
| Runtime and heat | **Accept** about 6–9 % less runtime and about 0.8 W more heat |
| The insulated mount's part | **Chosen in Part B** (nylon standoffs or a plastic bracket) |
| The earth check | **The form in §0** |
| `CHASSIS` | **Bonded to the enclosure: required** (design-review BL-39) |
| The enclosure and the booth shield | **No bond.** It would undo the insulated mount |
| The +5V divider's lead time | Information only: both parts are stocked |

**The nut: ruling R-L96 (the controller, 2026-12-16).**

- **The ≤ 1.65 mm limit was wrong.** Broadcom AV02-3593EN (the threaded ST port option, 2017-06-14)
  prints 5.1 mm of 3/8-32 UNEF-2A thread on the port, and the rule: "Any standard size nut and
  washer will work, provided the total thickness of the wall, nut, and washer does not exceed 0.2
  inch (5.1 mm)". Torque: not over 0.8 N·m.
- **Three C&K 472706201 nuts (2.29 mm), fitted without the washer**, at ≤ 0.8 N·m, with a
  torque-stripe witness mark. No thread retainer: none was sourced as safe on the port's plastic.
- **They fit any wall ≤ 2.81 mm** (5.1 − 2.29). M4 measures the wall at the ports; only above
  2.81 mm is Broadcom's HFBR-4411Z kit bought. There is no spot-face option.
- **The cut-out is Broadcom's keyed hole:** Ø 9.80 mm with two flats 8.0 mm apart (AV02-3593EN
  Fig. 2).
- **Each housing seats directly on the wall**, at every tolerance corner: the thread leaves no room
  for shims.
- **The cost:** €629.79 priced: the accepted €732.20 less the HFBR-4411Z kit (€104.66) plus three C&K 472706201 nuts (€2.25). This **reduces** the figure the owner accepted on 2026-12-16 by €102.41.

**For wl-sync.** **All six accepted** (as relayed by the controller, 2026-12-16), and read in wl-sync's own
netlist and `hardware/datasheet-params.toml` at `921608c` on `origin/breakout-rev-b` (2026-12-23; not
merged to its `main`, not built). Goal 6 of its fiber design document says 15 kΩ at that commit; wl-sync has
corrected it to 2.2 kΩ at `dc1e7c3` (2026-12-23, local, not pushed). **wl-sync agreed
this draft at `02098ba`,** in the parts that bind it (the banner).

1. **The pull-up on `RWD_WIT`.** 15 kΩ to +3V3 fails §2.2. **Accepted: 2.2 kΩ to +3V3** (`R265`, 1 %; at
   most 3.83 kΩ with its own leakage, §2.2).
2. Fiber type (§7). **Accepted: 50/125 µm.**
3. Size the reward transmitter for **≥ 60 mA worst case**, not 60 mA nominal (§2.1). **Accepted:
   the AO3400A driver at ≥ 60 mA.**
4. Show that `RWD_DLVR`, and the LED it drives, stay dark through the sync box's power edges (§4).
   **Accepted: an enable that holds it dark through power edges** (item 10). **It does not cover a
   command line that is HIGH as the enable returns** (Step 9r; §6, the power dip): the lockout is decided
   2026-12-23, not built.
5. What its witness input reads while its receiver is unpowered. **Accepted: HIGH (a fault).**
   Calculated on the assumption that it leaks no more than 250 µA unpowered, which Broadcom does not
   publish: **a bench item** (§2.2; spec §12).
6. For the status receiver on the sync board: the same pull-up rule. ~~Accepted: the status
   receiver on an MCP2221A on the sync board~~. **Changed by wl-sync's owner, 2026-12-19:** the
   status fiber ends on the CM5. **Its path,** as wl-sync's netlist has it at `921608c`: `R321` 2.2 kΩ 1 % to +3V3, §2.2's
   LVC541 row → `U7` SN74LVC541A on +3V3 → CM5 GPIO19 (`J7` pin 35), a PIO UART, fed by `U97`
   HFBR-2412TZ; dark reads ≥ 2.568 V at this draft's corner and ≥ 2.668 V at wl-sync's board corner,
   calculated; `U99` (the MCP2221A) is removed; the pull-up's rail
   stays up while `+5V_FIB` is off, so an unpowered receiver should read HIGH (mark) (§2.2, §11).
7. **Layer B of §6** (fix round 5; decided 2026-12-19, the owner's "Both A and B"; **terms rewritten in
   Step 9r** from your blocking finding and the owner's answer of 2026-12-23). Software only, outside
   the dose path; yours and wl-xcon's to build. (Fix round 4's (b), refusing at the sync box, is
   withdrawn.)
   - **Relay the status line, or its content, to wl-xcon,** `armed`, `why`, `cfg`, `ovf` and `seq` included,
     and say when no valid line has come for 2500 ms. That alone means not armed, whatever the witness
     shows. **Relay every valid line with its arrival time at the CM5, on the clock that stamps `rwd_cmd`**
     (§9; accepted, 2026-12-23).
   - **Report the witness dark for `T_fault` or more.** `T_fault` is **500 / 800 / 1100 / 1400 ms** by
     preset (1–4 revolutions), taken from the configuration announcement, **else 1400 ms**. The dark is
     timed **across lit pulses of 35 ms or less**. It is counted **while the last valid line reads
     `armed=1`, and also once the line has been silent for 2500 ms.** So it stays quiet on a disarm the
     line has reported, and fires if the hold fails or the line is lost.
   - **Report a sync board that cannot send rewards.**
   - **Report a commanded dose that no dark follows** (new): the witness still lit 350 ms after a
     command with no dark in between. (Accepted; §6 says what it misses.)
   - **Report a difference between commands and doses witnessed, but compare only at a resync** (lit for more
     than 350 ms since the later of the last dark and the last command). Write off as uncertain what a dark
     explains, and restart the comparison; report only what none explains (§6; §9 rule 4). **Report the raw
     counts and every write-off too:** equal totals do not prove that no dose was lost or added. Compare
     wl-xcon's own commands as well as the reward line's edges, so that a merge shows. A button pulse wholly inside a
     command shows on neither pin: that manual dose is lost, unseen (§6). **Report each manual
     command (one press will be up to 8) to wl-xcon as its own event.** You plan both (relayed 2026-12-23;
     not written).
   - **Give each report a cause wl-xcon can tell apart,** because each ends differently (§6's table).
     **Report each as a numbered event and restart your comparison; wl-xcon latches the pause and holds the
     acknowledgement** (wl-xcon agreed its half, 2026-12-23). **You accepted
     wl-xcon's condition** (2026-12-23): the latest event number in every report, and an id that changes when
     your recorder restarts.
   - **Agree with wl-xcon how often you report and how long a gap is a loss.** wl-xcon pauses when your
     report stops. These and the message format come with your software design.
8. **New, Step 9p: telling a stall from `PRIME` and the other disarms. Decided 2026-12-19 (the
   owner, "Firmware inference (i)"): a `stall` reason, inferred by the firmware. Planned, not
   built; no hardware change; a status-line contract change for all three peers.**
   *Until the firmware has it* (and in every build before it), a stall reads **`armed=0 why=gate`**,
   from the first line after the stall (within 149.5 ms) until the re-arm after `PRIME`, the same
   as `PRIME`, `PURGE`, the index park and a stall latched at power-up. The firmware cannot read the
   stall directly: its one input on the gate is `ARM_GATE_TAP`, the gate's output, and it has no pin
   on `STALL` (the rejected option (ii) was a `STALL_N` read-back: one buffer unit, one MCU pin).
   - **The rule** (the planned implementation of the owner's option (i), revised by ruling R-L106;
     the 10 ms and the rest are the implementer's design, not his words). A **closure** begins on
     the first tick that reads the gate tap closed, and ends only when the gate reads open on
     **three consecutive ticks**; a shorter opening (the board makes one, 0.37 ms, between a
     `PURGE` park's end and the stall that park latches) continues it. On each tick of a closure
     the firmware names **`stall` in place of `gate`** when `STEP_TAP` (TIM3's count of `STEP`'s
     rising edges, read after the gate in the same tick) **has not changed since the closure's first
     tick**, and that tick is at least **10 ms** past; otherwise it names `gate`. The two are never
     named for the same tick. 10 ms is 6.75 periods of the 675 Hz step clock, against the
     supervisor's HSI16 error of under 2 %.
   - **Why it separates them.** The gate closes for `PRIME`, `PURGE`, the park, POR or a latched
     stall (`ARM_GATE_X = RUN_PERMIT · PARK_N · STALL_N`). For the first three, `PRIME_BYPASS_STEP =
     STEP_CLK · (PRIME_OR_PURGE OR PARK)` puts out a `STEP` edge every 1.48 ms from the press, so
     their closure has steps in it from its start, and it stays `gate` to its end, **including a
     stall that a `PURGE`'s own park latches** (consequence 1 of spec §6.1: three rest offsets in
     four, and most holds through the window), which the first form of this rule (silent for the
     last 10 ms only) would have named `stall` about 10 ms after the park (Step 9p review, I-1). A
     jam closes the gate as its steps stop: `ARM` falls with `STALL`, so no `GATED_STEP` follows,
     and `STALL` holds `PARK` clear, so no bypass either. Its closure is silent from its start.
   - **Checked on the simulated board** (`Bench`, the firmware's tick emulated at ten phases of the
     millisecond; probe in the Step 9p report, R-L106):

     | Case | Names |
     |---|---|
     | a jam mid-dose | `gate` for 10 ms, then `stall` until the `PRIME` |
     | a jam at a dose's start | `gate` for 10 ms, then `stall` |
     | power-up with the stall latch set | `gate` for 10 ms, then `stall` |
     | `PRIME` pressed mid-dose, and its park | `gate` |
     | `PURGE` pressed mid-dose, held, or tapped 5 or 50 steps, at 8 rest offsets and rotor lags of 0, ¼ and ½ step, whether its park latched the stall or not (120 button runs with the `PRIME` mid-dose row; none named `stall` at any tick phase) | `gate`, to the `PRIME` |
     | a standalone `PRIME` and its park to the index | `gate` |
     | a jam, then `PRIME` | `stall`, then `gate` from the press (the latch is reset) |
     | a jam, then `PURGE` | `stall`, then `gate` from the press to the `PRIME`, even if the `PURGE`'s park latches the stall again |
     | a stall inside a `PRIME`'s own motion (a dead encoder found in its park) | `gate` (failure mode 1) |

   - **Its failure modes,** each a misreading, never a change to what arms:
     1. **A stall latched inside a closure that began with motion reads `gate`:** a dead encoder or
        a jam found during a `PRIME`'s or `PURGE`'s own hold or park. The box stays disarmed until
        the next `PRIME`, as for a `PURGE`-latched stall; a `gate` that outlasts that `PRIME` is the sign.
     2. **The sequencer's POR reads `stall`** while it is asserted with the MCU already running
        (about 27–58 ms at power-up, §4; a brown-out re-POR the same), since it closes the gate
        with no bypass.
     3. **A fault that silences `STEP` or its tap** (the step clock, the bypass gating, the tap
        buffer, PD2 or TIM3) makes every closure read `stall` after 10 ms, a held `PRIME` included,
        which is how such a fault shows itself.
     4. **An MCU reset inside a silent stretch of a closure that began with motion** (an IWDG reset
        while a `PURGE`'s latched stall holds the gate, for instance) loses the closure's start: the
        firmware starts a new closure, silent, and names `stall` 10 ms later.
     5. **A jam's first 10 ms** (plus up to one tick) read `gate`; a line sent in them names `gate`, and
        the next `stall`, or `gate,stall` if both fall in its interval (wl-xcon note §5).
     6. **A gate opening of three ticks or more inside what is physically one stop** would split the
        closure. None was found on the board; the one short opening seen is the 0.37 ms above.
   - **What it changes.** A new reason, `stall`, in `WHY_NAMES` and its bit (next free, 64) in
     `supervisor.py` first, then mirrored in `firmware/core` (`wlj_arm.c`'s reasons); `WHY_NAMES` is
     held byte for byte by the policy vectors, so **the policy generation goes from 1 to 2**, with
     its `policy_generations.json` entry. The arming policy itself does not change: the gate already
     withholds ARM, and `stall` only names why. The status-line contract changes for all three
     peers (`docs/wl-xcon-interface-note.md` §6, §8, §10). The reference parser refuses a reason it
     does not know, so a host on generation 1's parser would treat every `stall` line as lost and,
     after 2500 ms, the box as "unplugged or dead": wrong, and safe only because silence pauses rewards
     (§6; Step 9r). **The peers update their parser
     before a generation-2 firmware is fitted.** The longest `why` grows by up to six bytes
     (`gate,stall` on one line), so `LONGEST_LINE_LEN` and the line's 53.4 ms send time (ruling
     F-R24) are re-derived in that firmware change.
   Until the firmware has it, a host that wants the difference reads it from what the operator did:
   a `PRIME` or `PURGE` is a button somebody pressed.
9. **New, Step 9p: cap your witness receiver whenever its fiber is out** (and the status
   receiver), opaque, metal or black, never clear (§2.2). Uncapped, room light can read "armed,
   idle" and the sync box would forward requests to a box that cannot take them.
10. **Recorded, wl-sync's Task 6 design** (relayed 2026-12-19; read in wl-sync's
    `hardware/datasheet-params.toml` at `921608c`, 2026-12-23):
    - **the reward transmitter's resistor `R324` is 39 Ω 1 %** (YAGEO AC2010FK-0739RL): **62.1 mA** at
      `+5V_FIB`'s lowest valid level (4.57 V, hot, high V_F, high R) to **98.7 mA** at 5.25 V,
      inside §2.1's 60–100 mA; launch **−19.8 to −10.8 dBm** into 50/125 µm over −40 to 85 °C, so
      **0.8 dB under the receiver's −10 dBm ceiling** at the top corner with no link loss: 50/125 µm
      only, never OM1 (§2.1, §7);
    - **its input** is 4.90–5.10 V, with foldback;
    - **its reward enable holds the LED dark below its trip** (4.584–4.717 V on `+5V_FIB`), except that a
      lit LED can stay lit up to 5.5 µs below 4.57 V as the rail collapses, under §2.3's 54.9 µs.
      Rewards are certain to be available only above 4.717 V. The enable ignores the command line (item 4).
11. **New, Step 9r: the manual button and the power dip** (§6). Both hardware changes are recorded as
    decided 2026-12-23, not built. Your final button design is in §6 as you relayed it: N doses a press, 1 to 8 by a
    dial, shipped at 4, one at a time, each after the last was seen. Send both timers' real corners once
    designed. The requirements you adopted: lit, shortest corner at least 200 ms; dark, shortest over
    1400 ms and longest under 3 s, with lit runs of 35 ms or less ignored.

**For wl-xcon**

1. Correct the 14x2Z figures and the ARM-gate inference (§4).
2. Agree 50/125 µm (§7).
3. Who builds the rig's status receiver (§11). **Settled:** it is on the sync board.
4. **New, fix round 4:** pace the chair rig by time at 0.052 + 0.300 N s, pause on `armed=0` and
   stop on a rise in `ovf` (§6, "For the chair rig"). **Fix round 5:** that is not enough today,
   since a dose fault leaves `armed=1` and the queue draining; pause also on the CM5's report of
   a witness dark ≥ `T_fault` (your proposal), and see the proposed hardware hold. **Step 9p:**
   the hold is built, so a fault reads `armed=0` and your pause covers it. **Step 9r: time pacing is
   not enough on its own** (your findings 1, 2 and 6). Also pause on 2500 ms without a valid line, on the
   loss of the sync box's report, and on each of layer B's three reports; stop the pacing clock while the
   box is not armed (§6). **Each cause has its own end:** `armed=1` alone never clears a commanded dose
   without a dark, a difference in the counts, or a rise in `ovf`; staff acknowledge those (§6's table).
   **You latch these pauses and hold the acknowledgement,** across your own restart too (agreed 2026-12-23).
5. **New, fix round 4:** the arm can be read on the witness record, on the lab clock
   (`docs/wl-xcon-interface-note.md` §7).
6. **New, Step 9p:** show uncertain doses apart and err to safety (§9; the owner's ruling as your
   dialog recorded it): a separate "uncertain" amount, counted as given for every upper limit and
   as not given for the minimum, settled by staff with the reservoir reading in mL.
7. **Rewritten, Step 9r** (your finding 3): `armed=0` shows you that rewards stopped, not which dose was
   affected. Until the sync box reports the witnessed count, take as uncertain every dose sent and not
   yet due to have finished when the box disarmed, at the earliest it can have (§9). Agree the witnessed
   count's form with wl-sync, with each manual command (one press will be up to 8) as its own event. Those
   doses belong in the animal's total (§6). You have filed that, and a place for staff to enter them until the
   events exist, as your XC-902.
8. **New, Step 9r:** doses held when a session ends: warn, and check the power cycle three ways (§6).
9. **New, Step 9r:** check `cfg=<N>rev` against the session's calibration before the first reward and on
   every line (§6).

**For wl-xarcade**

1. The pull-up rule: 10 kΩ fails (§10.1).
2. Read "ready" from the witness (lit > 60 ms), and implement §9's rule: count requests sent
   less doses witnessed; **never zero the count on "ready"**; send nothing while the witness has
   been dark ≥ `T_fault` (500 / 800 / 1100 / 1400 ms by preset). **Built** in your protocol 2 (main
   `00c4ca5`), with a fixed 1.45 s only before the first open after a reset; resync only on
   lit > **350 ms** since the later of the last dark and the last request's leading edge at the
   transmitter; **at a resync, write off only what a dark explains, as "unwitnessed: delivered
   or not", and otherwise stop sending until the session is reset.** Fix round 3's rule zeroed
   every count, so it never stopped a stuck-lit witness (your I-1).
3. Pacing at 15 outstanding stays the guard against filling the queue, and rule 4's stop is the
   guard against silent losses (§6). **Since Step 9p a stall holds the queue:** requests
   already sent when a fault begins are held, and delivered after the `PRIME`'s re-arm, not stepped
   into the jam. Since your R106 those are at most the last reward's doses.
4. The LED dark through power edges (§4), with the gate pull-down sized by leakage (§2.1; your R81).
5. **Your status receiver** sits on your carrier (§11; your owner's choice).
6. **New, Step 9p: cap the carrier's witness receiver whenever its fiber is out** (and your status
   receiver), opaque, metal or black, never clear (§2.2). Uncapped, room light can read "ready"
   (lit > 60 ms) and the bridge would send to a box that cannot take them; rule 4 stops it after the
   fact, within the one reward in progress (your R106).
7. **New, Step 9r:** a restarted reader's count, and what a session reset does to it (§9 rules 4 and 6),
   are written as your bridge does them. Read and agreed at `ae89d43`.

**wl-touchtrain's decisions** (its owner, 2026-12-19, wl-touchtrain `feab07b`, as the controller
relayed them; recorded here, not decided here):
- **R77: the fiber parts go on wl-touchtrain's carrier, not a wall adapter:** an HFBR-1414TZ for
  the reward, an HFBR-2412TZ for the witness, and the status receiver.
  - **The witness pull-up is 680 Ω to 3.3 V** for a Schmitt input with V_IH 2.74 V: §2.2's
    433–980 Ω row. Their Schmitt buffer (an SN74LVC1G17) adds 10 µA to the receiver's 250 µA, **260 µA in
    all**; the BAT54S clamp is gone. That bounds it at 942 Ω on this draft's rail and 1.386 kΩ on
    theirs. Lit, the receiver sinks about 4.9 mA (inside its 8 mA).
  - §10.1's adapter allowance stays, unused by them.
  - **Their status path:** a second HFBR-2412TZ (the third fiber part) into an MCP2221A with its own
    USB-C to the kiosk PC (their owner's choice), with a 1.8 kΩ 1 % pull-up to +3V3 (§2.2).
- **R78: protocol 2 uses strict acceptance:** the bridge accepts a reward only while the witness has
  been lit for more than 60 ms, §9's "ready".
- **R99: at a witness fault the bridge discards every pulse it has not started,** and sends nothing more.
- **R106 (its owner, 2026-12-20): one reward at a time.** A reward is accepted only with the witness lit
  for more than 60 ms, the count known, nothing owed or queued, and no anomaly. So **at most the last
  reward's doses (1–15) can be left in the box** by a fault.

R99 and R106 were read in wl-touchtrain's `docs/rulings.md` at `00c4ca5` (2026-12-23), where protocol 2 is
built.
