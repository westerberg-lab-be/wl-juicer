# wl-juicer fiber interface: the contract both ends must fit

> **DRAFT. It awaits peer review (wl-sync, wl-xcon, wl-touchtrain) and the owner's welfare review
> (`docs/fiber-welfare-review.md`).** Nothing here is agreed until both have happened. This document
> is the only place wl-juicer tells its peers about the fiber change (Step 9o Part A).
>
> **Changelog**
> - 2026-12-14, Step 9o Part A: first draft, written after the owner's decisions of the same day.

## 0. What changed, and why

The owner decided the following on 2026-12-14.

- **Mounting case A.** The box sits outside the booth, at the juice passthrough.
- **All three signals go on fiber.** These are the reward command in, the witness out, and the
  status serial out.
- **One interface everywhere.** wl-sync, the Touchtrain kiosk and the task computer all use fiber.
- **The copper links come off, with no BNC variant.** The two BNCs (J4, J5), the M8 status connector
  (J12) and its ISO7710 isolator (U57) are removed.
- **The box's mount is insulated.** An install check confirms that the box reads open circuit to
  earth.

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
| Status | out of the box | HFBR-1414TZ (`U207`), 43 Ω 1 % 1 W, AO3400A (`Q202`), 74HCT04 (`U55` unit 6) | HFBR-2412TZ receiver into a USB-serial adapter | a space (0 bit) | a mark, idle, or off |

- **Fiber.** Every link uses glass multimode **50/125 µm (OM2, OM3 or OM4)**, ST at both ends, at
  most **100 m** with at most **2 inline matings**.
- **Ports.** All three ports are Broadcom's **threaded ST**: a 3/8-32 thread through the wall, held by
  the HFBR-4411Z nut.

## 2. What each end must fit, at the pins

### 2.1 A transmitter (the far end's reward; the box's witness and status)

| HFBR-1414TZ pin | Connect to |
|---|---|
| 2, 6, 7 (anode) | +5 V through **43 Ω 1 %, ≥ 1 W** (YAGEO RC2512FK-0743RL here) |
| 3 (cathode) | the drain of a low-side N-MOSFET (AOS AO3400A here), source to GND |
| 1, 4, 5, 8 | NC |

- **Current.** From a 5 V ±5 % rail this gives 61–89 mA. That is inside the 60–100 mA the
  data sheet's launched-power rows span, and under the 100 mA dc absolute maximum. The box's own
  rail (4.788–5.184 V) gives 62.1–87.0 mA.
- **A logic pin cannot drive the LED directly.** Drive the FET's gate from 5 V CMOS logic (the box
  uses a 74HC14 or 74HCT04 output), and pull the gate to GND with ≤ 100 kΩ. An unpowered or
  unseated driver then leaves the LED dark.
- **"About 60 mA" nominal is not enough.** The worst case must stay at or above 60 mA, or the
  optical budget rests on no published row. Size for ~75 mA nominal with a 1 % resistor.
- **Bypass.** 10 µF and 100 nF from +5 V to GND at the resistor. The LED switches up to ~90 mA
  in about 100 ns.

### 2.2 A receiver (the far end's witness and status; the box's reward)

| HFBR-2412TZ pin | Connect to |
|---|---|
| 2 (VCC) | +5 V, **4.75–5.25 V** (every characteristic is stated over that range), with **100 nF to pin 3, leads ≤ 20 mm** |
| 3, 7 (COMMON) | GND |
| 6 (DATA) | the logic input, with a **pull-up** (below) |
| 1, 4, 5, 8 | NC |

- **There is no internal pull-up.** DATA is an open collector. **Lit:** it sinks, VOL ≤ 0.5 V at
  8 mA. **Dark:** it leaks up to **250 µA** (IOH, PR < −40 dBm).
- **The pull-up rule.**
  - **R ≤ (V_pu,min − V_IH − 0.15 V) / 250 µA.** A dark fiber must still read HIGH with the full
    leakage.
  - **R ≥ V_pu,max / 8 mA.** A lit fiber must reach the stated VOL.

| Pull-up rail, input | Allowed | A good value |
|---|---|---|
| 3.3 V ±5 %, LVC541 (V_IH 2.0 V) | 433 Ω – 3.94 kΩ | 2.2 kΩ 1 % (dark ≥ 2.58 V) |
| 5 V ±5 %, an input with V_IH 2.0 V (5 V LVC, HCT) | 656 Ω – 10.4 kΩ | 4.7 kΩ 1 % |
| 3.3 V ±5 %, an input whose V_IH is 2.74 V | 433 Ω – 980 Ω | 680 Ω 1 % |

A 5 V HC input (V_IH 0.7 × VCC) needs its own figure from the same rule; it is not one of the peers' inputs.

**The failure the rule prevents:** a dark receiver reading LOW. On the witness, LOW is "armed, healthy,
idle". A pull-up that is too large makes a cut fiber or an unpowered box look healthy.
`tests/test_fiber_links.py` refuses 15 kΩ and 10 kΩ for exactly this reason.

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
  in light, and lasts at least `min_dose` (152.6 ms at one revolution) and less than `T_fault`
  (500 ms).
- **A dark interval of `T_fault` or more is a fault, never a dose.** That covers the box off, a cut
  fiber, priming, and a dose that failed. The configuration frame's lead and tail (1450 ms) are
  faults on their own.
- **A lit pulse of 35 ms or less inside dark never ends the dark interval.** That is the
  announcement: its 20 ms pulses are not dose boundaries.
- **A dark interval shorter than `min_dose` is not a dose.** It is recorded as an event of its own.
- **At a restart,** the dark before the record's first lit interval longer than 35 ms is not
  counted.
- **Not every HIGH is one dose.** The queue answers in §6 list the exceptions: configuration HIGHs,
  PRIME or PURGE fluid while a fault shows, bridged doses, and a dose that reaches `T_fault`.

## 4. Fail-safe, case by case

| Case | Reward (into the box) | Witness (out) | Status (out) |
|---|---|---|---|
| The box powers up | `U204` and R19 rise with +5V. Any glitch inside POR (~75–80 ms; POR clears the 74HC193 queue asynchronously) is cleared. **The receiver's start-up time is not published:** a §12 bench row | dark until armed, then lit | dark (idle). A few-ms break while +5V is up and +3V3 is not; a stray byte is resynced (`docs/wl-xcon-interface-note.md` §1) |
| The box powers down | nothing is queued; the box is off | dark: a fault after `T_fault` | dark, then silence: the 2500 ms rule |
| The far end powers up or down | **any flash of the far LED is a command.** A command after POR is **queued and delivered when ARM returns** (§6): the ARM gate does not discard it. The far end must hold its LED dark through its own power edges (gate pull-down; drive from a signal that is LOW through its reset) | the far receiver's reading while it is unpowered is the far end's to define. The box is unaffected | the same |
| The fiber is pulled or cut, or the port is empty | dark: no command | dark: a fault at `T_fault` | dark: idle, then silence: the 2500 ms rule |
| The far LED or its switch is stuck on | **one** rising edge, so **one** dose, then nothing: the input is edge-triggered | — | — |
| The box's LED switch (`Q201`) is stuck on | — | always lit, "armed, idle": **masks doses and faults.** Pacing still fails safe: the kiosk stops at 15 outstanding with no witness falls | — |
| The box's LED switch is stuck off, or the LED is open | — | always dark: reads as a fault | silence |
| **Ambient light into an open reward port** | **A residual hazard.** The receiver reads LOW from 4 µW peak at 820 nm. A lamp or sunlight into an empty port, or into the open far end of an unplugged fiber, could cross that, and a flickering source could do it repeatedly. Each crossing is a command; up to 15 queue, and they are delivered at ARM | an open witness port at the far end reads room light as "armed, idle": cap it | an open receiver at the PC reads light as a break: cap it |

**What this asks.**

- **Every ST port with no fiber in it carries an opaque cap, always.** The box's reward port, and
  every unplugged fiber end, are the welfare-relevant ones.
- The caps are on the BOM as "not chosen". Their opacity at 820 nm has to be confirmed.
- A §12 row tests an open, uncapped port under the lab's lighting and a torch: it must queue nothing.

**Corrections to wl-xcon's survey** (`.superpowers/pc-specs/booth-fiber.md` in wl-xcon, read
2026-12-14):

1. It quoted the HFBR-14**x2**Z launched-power rows. Those are for the 200 µm-optimised part. The
   part for 50 or 62.5 µm is the 14**x4**Z (AV02-0176EN p.21).
2. It reasoned that the ARM gate discards a spurious reward. The controller's queue answers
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

- **The ≥ 5 ms LOW between commands is unchanged here, and it is an open question.** Spec §3.1 asks
  for it because `U6` took ~2 ms to turn off into a 100 kΩ pull-up.
- The fiber receiver turns off in about 0.1 µs into 2.2 kΩ, so the input itself would now separate
  commands tens of microseconds apart.
- Whether the sequencer's edge path and the protocol figure should follow is the owner's to decide.
  The figure stays 5 ms until then.

## 6. Witness pacing (the controller's queue answers, as this draft states them)

- **The queue is a 74HC193, up to 15 doses, cleared only at POR** (its CLR pin is tied to POR). An
  MCU reset does not clear it.
- **Fault, disarm, PRIME and PURGE hold the queue;** requests are delivered when ARM returns.
- A dose in flight when ARM falls is unmeasured. It is a spec §12 row.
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
  - bridged doses;
  - a dose that reaches `T_fault`.
- **GL only ever turns a dose into a fault.**
- **Resync.** An armed lit interval longer than about 52 ms (the inter-dose gap is 49.6–51.1 ms)
  means the queue is empty.

## 7. The fiber, the cable and the lengths

- **Fiber: 50/125 µm multimode, OM2, OM3 or OM4.** The lab's OM4 stock is 50 µm and fits.
- **Budget.**
  - The weakest new transmitter, less 1.5 dB for ageing, leaves **2.7 dB** to the receiver's floor.
  - The brightest stays 0.8 dB under the ceiling at zero length.
  - The cable figures are assumptions (ANSI/TIA-568 limits: 3.5 dB/km, 0.75 dB a mated pair). On
    them, **each link supports about 343 m with two inline matings**, 557 m with one, and 771 m
    with none.
  - **The contract asks ≤ 100 m and ≤ 2 inline matings.** The rest is margin for a dirty ferrule
    or a tight bend.
- **Not 62.5/125 µm (OM1).** A short OM1 link can exceed the receiver's −10 dBm ceiling by up to
  3.0 dB.
- **Not 200 µm PCS.** It overdrives by up to 10.5 dB and is outside the receiver's fiber range.
- **Cabling.** The fibers can travel together, with an ST on each fiber:
  - **one duplex ST–ST cord** for the reward and witness (one in, one out, to the same peer);
  - plus **one simplex ST–ST cord** for the status (to the task computer);
  - or a 4-fiber breakout cable with one fiber spare.

  Label each ST by link. A swapped pair is a dead link, not a dangerous one: a receiver into a
  receiver is dark, and so is a transmitter into a transmitter.

## 8. Why this many fibers

The owner asked on 2026-12-14: "Why 4 fiber lines. Surely 1 is enough." **It is three, not four.**

- **A fourth fiber for "ready" is not proposed.** It is rejected in §9, which uses what is already
  there.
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

  That weakens the welfare monitoring, not the delivery record. **The evidence says three; the
  owner may weigh two** against losing `ovf` and the battery report.

## 9. The "ready" indication (options for wl-touchtrain)

| Option | Latency from ARM changing | Fail-safe sense | Cost | Contract change |
|---|---|---|---|---|
| **A. The witness level** | ready: **lit for > 35 ms** (35 ms after ARM rises, < 1 µs of fiber). Not ready: dark with nothing outstanding at once; otherwise dark for `T_fault` (500 ms) | dark (off, cut, fault, disarmed) is "not ready" | none: the fiber is already there | none: a reading rule on the existing witness |
| B. Status serial `armed` / `why` | ≤ 149.5 ms after ARM changes; heartbeat ~1000 ms; silence for 2500 ms means dead | silence is "not ready" | none, if the kiosk has the status fiber; otherwise a fiber and a receiver | none: a reader of the existing line. Firmware-made |
| C. A 4th fiber from `ARM_GATE_TAP_MCU` / PB14 | ~µs | dark | a transmitter, a fiber and a receiver per box | a new link. **Rejected:** A gives the same answer in hardware with no new part |

**The recommendation is A: lit for more than 35 ms means armed and ready.**

- It needs no firmware, and it is on the fiber the kiosk already reads.
- Lit can only mean ARM is asserted and the line is idle.
- Configuration pulses are lit for 20 ms, and only while disarmed, so they never pass the 35 ms
  rule.
- B adds the reason when the box is not ready.

The choice is the owner's (§12).

## 10. Touchtrain's six questions, at the part pins

1. **The witness: its sense, its output type, and whether "LOW = armed/idle at an open-collector
   output" can be kept.**
   - **Yes, exactly.** The kiosk fits an HFBR-2412TZ. Its pin 6, DATA, is an open collector that is
     LOW when lit, and lit is armed and idle.
   - Its output replaces the kiosk's optocoupler. Its pull-up, though, must meet §2.2's rule.
   - **10 kΩ to 3.3 V fails it.** Dark, the receiver's 250 µA leakage pulls the line to about
     0.6–0.8 V, which reads "armed, idle" when the box is off.
   - If the kiosk's input needs 2.74 V, the window at 3.3 V is 433–980 Ω (680 Ω 1 % fits). At
     V_IH 2.0 V it is up to 3.94 kΩ.
2. **The reward: drive, current, minimum pulse.**
   - The kiosk drives an HFBR-1414TZ at 60–100 mA, through 43 Ω 1 % from its 5 V and a low-side
     N-FET (§2.1). Its 5 V-through-100 Ω logic drive is no longer the interface: it drives the
     FET's gate.
   - **Lit is a command.** The minimum command is still ≥ 1 ms lit, and the gap between commands
     still ≥ 5 ms dark (§5, open).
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
   - The **host powers its receiver** from USB 5 V; the box powers only its transmitter.
6. **Exact parts and connectors.**
   - Transmitter: **Broadcom HFBR-1414TZ**. Receiver: **HFBR-2412TZ**.
   - Both are **threaded ST**, the "T" option, with the standard plastic port (not the conductive C or
     metal M option). The panel nut is the HFBR-4411Z.
   - Fiber: **50/125 µm multimode, ST–ST**.
   - Data sheet: Broadcom AV02-0176EN.

## 11. The PC end (wl-xcon), from published parts

- **Receiver.** An HFBR-2412TZ (AV02-0176EN):
  - pin 2 to the adapter's 5 V (USB VBUS, 4.75–5.25 V by the USB 2.0 specification), with 100 nF to
    pin 3 at the pins;
  - pins 3 and 7 to the adapter's GND;
  - pin 6 to the adapter's RX, with **2.2 kΩ 1 % to the adapter's 3.3 V I/O supply** (§2.2).
- **The adapter.** Any USB-serial adapter with 3.3 V I/O that brings out 5 V, GND and RX. FTDI's
  TTL-232R-3V3 cable is one example. **Its pin colours and its 5 V current were not read in this
  step:** check them against FTDI's data sheet before wiring.
- **Draw.** The receiver takes ≤ 10 mA.
- **No inversion is set** (`docs/wl-xcon-interface-note.md` §1).
- **Construction.** The receiver needs a carrier: a small board, or the ST part on perfboard with
  the 100 nF at its pins. Who builds it is a question for wl-xcon and the owner.

## 12. Open questions

**For the owner**

1. The ≥ 5 ms command gap: keep it, or let it follow the fiber (§5)?
2. The fiber type: 50/125 µm (this draft) against wl-xcon's OM1 (§7).
3. The +5V divider change. It is made here, to keep the receiver inside its supply range:
   12.4k/4.02k at 0.1 %; one part has a 55-week lead time when out of stock.
4. Ambient light into an open reward port. Mandatory opaque caps, the cap part, and whether to add
   a hardware guard (§4).
5. The ready indication: A (the witness level) or B (status `armed`) (§9).
6. The receiver's power-up time is unpublished. Accept a §12 bench row in its place?
7. The HFBR-4411Z kit (€105–127 for three nuts used) against an equivalent 3/8-32 nut.
8. About 8–10 % less runtime from the witness LED.
9. Three fibers or two (§8).
10. The insulated mount's part.
11. **CHASSIS now has no conductor to the box.** The BNC shells were its only one, so R13/C22 bond
    GND to a net with no path to the enclosure. Options: a plated mounting slot bonded through its
    standoff, or a lug to a wall screw. Or accept a board whose only reference to the box is the
    feedthroughs' capacitance.

**For wl-sync**

1. **The pull-up on `RWD_WIT`.** 15 kΩ to +3V3 fails §2.2; use ≤ 3.94 kΩ (2.2 kΩ recommended).
2. Fiber type (§7).
3. Size the reward transmitter for **≥ 60 mA worst case**, not 60 mA nominal (§2.1).
4. Show that `RWD_DLVR`, and the LED it drives, stay dark through the sync box's power edges (§4).
5. What its witness input reads while its receiver is unpowered.
6. For the status receiver on the sync board: the same pull-up rule.

**For wl-xcon**

1. Correct the 14x2Z figures and the ARM-gate inference (§4).
2. Agree 50/125 µm (§7).
3. Who builds the PC receiver (§11).

**For wl-touchtrain**

1. The pull-up rule: 10 kΩ fails (§10.1).
2. The ready indication (§9).
3. Pacing at 15 outstanding stays the guard against silent drops (§6).
4. The LED dark through power edges (§4).
