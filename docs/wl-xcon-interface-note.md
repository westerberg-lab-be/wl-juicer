# wl-xreward → wl-xcon interface note: the status link

> **CHANGED ON 2026-12-24 (Steps 9t and 9u), AND NOT AGREED WITH ANY OTHER PROJECT.** The changes belong to a parked
> design: the owner has chosen a faster juicer with another pump, and this board and its firmware are kept as the
> fallback, not built. **Do not build a reader to them.** The version that was agreed is this file at `02098ba`. If this design is ever built, the
> changes go to wl-xcon, wl-sync and wl-xarcade first, and the welfare review is confirmed again. They are:
> - three new reasons, `stall`, `limit` and `prime`, with policy generation 3 (§6). A parser that does not know them refuses the line;
> - the longest line is 234 bytes, was 216 (§3);
> - the frame's lit terminator is 50 ms, was 100 (generation 2), and so the attribution window and its margins (§7).

> **AGREED ON PAPER by wl-xcon at `02098ba`, 2026-12-23:** this note and the fiber draft's §6, §9 and §12 "For
> wl-xcon", read as text; it did not re-check the draft's other sections or the figures. Nothing is measured. A
> later change to these parts goes back to wl-xcon. (It first reviewed both at `d0b9144`; Step 9r applies its
> findings.) The owner's welfare review was signed on 2026-12-19, and Step 9r's changes to it were re-confirmed
> on 2026-12-23. The
> owner decided on 2026-12-14 that every link leaves the box on fiber. This note's physical layer
> (§1) and cable (§2) are rewritten for it. The line's format (§3) is unchanged; Step 9r adds what a host
> must do with it (§3, §4, §9). The contract
> both ends must fit is `docs/fiber-interface-draft.md`.
>
> **Changelog.**
> - 2026-12-24, Steps 9t and 9u: the three changes in the box at the top. Not agreed.
> - 2026-12-23, Step 9r (wl-xcon's review of `d0b9144`). No field, reason or framing changes:
>   - 2500 ms without a valid line means **not armed: warn and pause rewards** (§4, §9);
>   - check `cfg` against the session's calibration (§3, §9);
>   - a `seq` restart is an MCU reset, and **not proof that the box was switched off** (§3, §4);
>   - a rise in `ovf` is a dropped dose, and `ovf` restarts at 0 with the MCU (§3);
>   - the line ends on the sync box or the kiosk's carrier, not at the task PC (opening, §1); the
>     witness's record is read at wl-sync `921608c`, and wl-xcon's own documents at `36dcfe41` (§7).
> - 2026-12-19, ruling R-L106: the planned `stall` rule is revised so that a `PURGE` is never named a
>   stall: `stall` only for a closure silent since it began (§6). Still planned, generation 2.
> - 2026-12-19, the owner's answer "Firmware inference (i)": **a planned contract change.** A new
>   reason, `stall`, inferred by the firmware from a silent `STEP` tap while the gate is closed (§6),
>   with policy generation 2 (§8). **Not built:** every firmware so far is generation 1 and names a
>   stall `gate`. The reference parser refuses an unknown reason, so hosts update it before a
>   generation-2 firmware is fitted (§10).
> - 2026-12-19, Step 9p fix round 1: the `gate` reason's row names a latched stall (review 1, M-5);
>   a `PRIME` or `PURGE` pressed mid-dose now ends that dose (ruling R-L103), which the line shows as
>   it showed the press, `armed=0 why=gate`; §7 no longer says the rig's status fiber reaches the
>   task PC through an MCP2221A (it ends on the sync box's CM5, the fiber draft's §11). No field,
>   reason or framing changes.
> - 2026-12-19, Step 9p: the stall hold is built (design-review BL-45), so **a stall reads
>   `armed=0 why=gate`**, the same as `PRIME`, `PURGE` and the index park; the line cannot tell
>   them apart (§6; the draft's §12 gives what telling them apart would cost). No field, reason
>   or framing changes.
> - 2026-12-16, Step 9o Part A fix round 5 (the peer-fix review; ruling R-L99): §7's arm time
>   can be late by up to about 76 ms (m-c); its 200 ms is the witness route's own threshold, not
>   the draft's resync (now 350 ms). A dose fault leaves `armed=1` and does not hold the queue:
>   the chair rig's pacing is corrected in the draft's §6, with a proposed hardware stall hold that
>   would make a stall read `armed=0` with `gate`.
> - 2026-12-16, Step 9o Part A fix round 4 (wl-xcon's review of the draft at `1274040`):
>   - "Where the witness is recorded, today" describes the fiber path; rev B's copper `J5B` path is
>     marked superseded (F2);
>   - §7: the arm edge may be timed on either clock, and the ±250 ms binds only a host that
>     stamps the line itself (F3); the arm on the witness record, on the lab clock (F5);
>   - who paces the chair rig is the draft's §6, "For the chair rig" (F1).
> - 2026-12-14, Step 9o Part A: §1 and §2 rewritten for the status fiber.
>   - Box side: an HFBR-1414TZ transmitter, threaded ST.
>   - Host side: an HFBR-2412TZ receiver into a USB-serial adapter.
>   - Mark (idle) is dark.
>   - The ISO7710, the M8, its cordset, `GND_ISO`, the braid rule and the pinout are gone.
>   - The opening's "isolated" now says "optical".
> - 2026-12-07: first version (firmware plan Task 17).

**The status link is not evidence that a reward was delivered, and nothing on it is.** It
reports what the box is: armed or not, why not, its battery, its count and its firmware. The
only evidence of delivery is the witness line, recorded by the sync box where Ask 1 of
`docs/wl-sync-interface-note.md` (§2) landed it. That was first wl-sync's copper `J5B`, which
wl-sync accepted in rev B of its breakout; since Step 9o it is **a fiber receiver on the same
`RWD_WIT` net, and `J5B` is removed** (not yet built or merged; see "Where the witness is recorded,
today"). The spare Intan or NI input the ask named as a fallback was not taken. A host that counts rewards from this link,
or treats a quiet link as "nothing was delivered", has misread it.

**Written 2026-12-07.** `wl-xreward` (then `wl-juicer`) is the lab's metered-dose peristaltic reward box. Its
supervisor MCU sends one text line at a time on an optical (since Step 9o), one-way serial link. On the
chair rig it ends on the sync box, which relays it to `wl-xcon`; at the kiosk it ends on
wl-xarcade's carrier, whose USB-serial bridge gives it to the kiosk's computer. (`wlo show wl-xcon`:
aliases `wl-expcontroller`, runs on `rig/task`.) This note is what `wl-xcon` needs to read it.

**Where the witness is recorded, today.** At wl-sync commit `921608c` on its branch
`breakout-rev-b` (read 2026-12-23; not merged to `main`; the hash may move if they rebase before
merging), wl-sync's rev B fiber design (`docs/superpowers/specs/2026-12-14-breakout-rev-b-fiber-design.md`
item 6, approved 2026-12-14) puts the witness on **an ST receiver onto rev B's existing `RWD_WIT`
net**: a pull-up to +3V3, a BAT54S, the LVC541 and GPIO18. "Light = healthy idle; dark, unpowered or
pulled reads HIGH, a fault." **`J5B`'s witness input is removed, and there is no electrical
fallback.** Its netlist (`hardware/breakout/netlist-contract.json`) has `U96` onto `RWD_WIT_CLAMP`, `D49`, `U7`
and `J7` pin 12, GPIO18, with `R265` at **2.2 kΩ**. (That design document's text says 15 kΩ at this commit, and is corrected at `dc1e7c3`, local and not pushed; wl-sync
accepted 2.2 kΩ, and its netlist carries it.) The receiver and its pull-up are the draft's §2.2. Nothing is
recorded until rev B is built and the sync box's software logs GPIO18. There is no NI or Intan
copy (all 24 NI channels are used); the record is the sync box's, aligned to NI and Intan time by
the box's barcode. Below, "the witness record" means that record. *Superseded by Step 9o:* rev B's
copper path at wl-sync `8a0cdeb` (ruling 93; `netlist-contract.json`, nets `RWD_WIT_BNC`,
`RWD_WIT_CLAMP`, `RWD_WIT_PI`) took `J5` pad 3 through 100 Ω, the BAT54S and a 15 kΩ pull-up to
`U7` and on to `J7` pin 12, GPIO18, under the silkscreen "J5B RWD WITNESS".

**Why now:** the firmware that sends the line is written and host-tested (plan
`docs/superpowers/plans/2026-11-07-wl-juicer-supervisor-firmware.md`, Tasks 1–16), the board's
connector and cable are chosen (`hardware/part-selection.md` §11; fiber since Step 9o, §19), and nothing in `wl-xcon` reads
the line yet. `wlo dependents wl-juicer` (2026-12-07) reports that nothing in the workspace
declares a dependency on `wl-juicer`.

**The binding source** is `wl_xreward/status_link.py`, the reference parser (last section). If
anything below disagrees with it, the code is right and this note is stale. The design is the
firmware spec, `docs/superpowers/specs/2026-11-07-wl-juicer-supervisor-firmware-design.md` §2
goal 5, and the attribution rule is the parent spec,
`docs/superpowers/specs/2026-09-12-wl-juicer-design.md` §2.2 (ruling F-R16b).
`tests/test_interface_note.py` holds this note's figures to the code they come from.

---

## 1. The physical layer

| Property | Value | Source |
|---|---|---|
| Direction | One-way, box to host. The box has no receiver on this fiber. | firmware spec §2 goal 5; `hardware/part-selection.md` §19 |
| Medium | Light at 820 nm on glass multimode fiber, 50/125 µm (OM2, OM3 or OM4), ≤ 100 m, ≤ 2 inline matings. No conductor joins the box and the host. | part-selection §19.2 |
| Box's transmitter | Broadcom HFBR-1414TZ, threaded ST | part-selection §19.1 |
| Framing | 115200 baud, 8N1, ASCII lines | `firmware/platform/g030/uart.c` |
| Sense | Mark (idle, a 1 bit) is DARK; space (a 0 bit, the start bit) is LIT. | part-selection §19.2 |
| Idle when off | DARK. A box that is off, in reset, or whose MCU pin is not yet driven reads as an idle line, and so does a pulled or cut fiber; none reads as a break. | part-selection §19.2 |
| Host-side receiver | Broadcom HFBR-2412TZ, threaded ST, VCC 4.75–5.25 V from the regulated 5 V of the board that carries it, its open-collector DATA pulled up into the reader's input: on the rig the sync box's LVC541, then its CM5's GPIO19; at the kiosk the carrier's MCP2221A | part-selection §19.1; `docs/fiber-interface-draft.md` |

**The host's receiver** (AV02-0176EN pp.25–26, as part-selection §19.1 records it). "The adapter" below is
whatever reads DATA: the two boards above, or a bench USB-serial adapter:

| Pin | Name | Wire to |
|---|---|---|
| 2 | VCC | a regulated 5 V inside 4.75–5.25 V (both boards have their own; on a bench a host's own USB port may do, not a bus-powered hub), with 100 nF to pin 3 at the pins |
| 3 | COMMON | the adapter's GND |
| 7 | COMMON | the adapter's GND |
| 6 | DATA | the adapter's RX, with a pull-up to the adapter's I/O supply |

- **The pull-up is not optional, and its value matters.**
  - A dark receiver leaks up to 250 µA (the guaranteed maximum; typically 5 µA), so too large a
    pull-up may read a dark fiber as LOW, a continuous break.
  - To a 3.3 V I/O supply it must be 433 Ω to 3.94 kΩ: 2.2 kΩ 1 % is the recommendation. To 5 V it
    must be 656 Ω to 10.4 kΩ (part-selection §19.2). Those limits are for an input with V_IH 2.0 V; the
    kiosk's MCP2221A needs 1.8 kΩ (the draft's §2.2).
- **No inversion is needed.**
  - Dark leaves DATA HIGH, a UART's idle. Lit pulls it LOW, a space.
  - An ordinary 3.3 V or 5 V USB-serial adapter reads the line as sent. Its own signal-inversion
    setting stays off.
- **A line can be lost at the box's power-up or power-down.** While +5V is up and +3V3 is not yet,
  `STATUS_TX_MCU` reads LOW and the LED is lit, a break of a few milliseconds. A stray byte or a
  framing error can then precede the next line, which fails the match. Resync on `JUICER` and count
  the gap by `seq` (§3).
- **While the MCU's boot loader runs** (an empty flash, or after a reset until the next power cycle)
  the line idles dark and sends nothing unless 0x7F arrives on the MCU's PA3 (AN2606 Rev 71 Table
  106, Fig. 63; part-selection §11.2).
  - PA3 idles HIGH and drops LOW in each QUIET window, which PRIME and PURGE can cause. No plausible
    QUIET pattern forms 0x7F.
  - Anything the loader sends is 8E1 ACK bytes, never a `JUICER` line.
  - Count only lines that start `JUICER` and carry a valid CRC-8. The loader then reads as silence,
    which the 2500 ms rule (§4) reports as unplugged or dead.

## 2. The fiber

- **Use a simplex ST-to-ST patch cord, 50/125 µm multimode, at most 100 m with at most two inline
  matings.**
  - Do not use 62.5/125 µm (OM1): a short OM1 link can overdrive the receiver by up to 3 dB.
  - Do not use 200 µm PCS (part-selection §19.2).
  - The status fiber can be one fiber of a duplex or multi-fiber cable that also carries the reward
    and witness fibers, with an ST connector on each (`docs/fiber-interface-draft.md`).
- **There is nothing to bond.** The fiber is glass and the ports are plastic, so the computer's
  ground, often mains earth, cannot reach the floating box this way. The old braid and `GND_ISO`
  rules are gone with the copper.
- **Cap an unused port.** An open receiver port on the host can read room light as a lit fiber, a
  break. The box's status port is a transmitter and has no such risk.
- **The box behaves the same with the fiber attached, attached to an unpowered receiver, or absent**
  (parent spec §12).

## 3. The line

One line, ASCII, fields in this order, single spaces between them, ending `\r\n`:

```
JUICER seq=<u32> armed=<0|1> why=<none|names> vbat=<V.VV|none> packs=<A>,<B> revs=<u32>[,unsaved] ovf=<u32>[,stuck] gen=<0-7> fw=<version> cfg=<text> *HH
```

| Field | Meaning |
|---|---|
| `seq` | 0 on the first line after power-up or any MCU reset, +1 for each line, wrapping at 2^32. A gap is a lost line; a restart at 0 is an MCU reset, **not proof that the box was switched off** (§4). |
| `armed` | the hardware ARM (§6): `1` when the box can deliver a commanded dose. |
| `why` | every reason that withheld ARM since the previous line (§6), or `none`. |
| `vbat` | the battery figure the box decides on, truncated to 10 mV, or `none`. **It can be stale** (below). |
| `packs` | pack A's then pack B's voltage, each `V.VV` or `none`. **Reporting only** (below). |
| `revs` | head revolutions since the last tube reset, kept across resets; `,unsaved` (below). |
| `ovf` | reward-queue overflow latch sets this session, from 0 at every reset; `,stuck` (below). **A rise means a commanded dose was dropped** (below). |
| `gen` | the policy generation, 0–7 (§7). |
| `fw` | the firmware's full version and git hash, 1–32 of `[0-9A-Za-z.+_-]` (§7). |
| `cfg` | the configuration the DIP word and the bypass link give now: `<N>rev,<air\|noair>,<float\|nofloat>`, N from 1 to 4, or `bad:<steps>` for an illegal preset. **Check N against the session's calibration** (below). |

**The checksum.** `HH` is CRC-8 over every byte before ` *`, as two upper-case hex digits:
polynomial 0x07, initial value 0x00, no reflection, no final XOR. Its known answer:
`crc8(b"123456789") == 0xF4`.

**Length.** The longest line the box makes is 234 bytes; a reader's buffer should hold 256, the
cap the firmware's own buffers are sized to (`REPORT_MAX_LEN`, with room for fields to come).

**An example**, which `tests/test_interface_note.py` parses with the reference parser:

```
JUICER seq=1043 armed=1 why=none vbat=7.41 packs=7.42,7.39 revs=12873 ovf=2 gen=1 fw=1.0.0+abc1234 cfg=2rev,noair,float *39
```

and one from a box that is withholding ARM on its battery, with pack B's fuse blown and the last
write of the count to flash failed:

```
JUICER seq=1042 armed=0 why=battery vbat=6.68 packs=6.71,0.21 revs=12873,unsaved ovf=0 gen=1 fw=1.0.0+abc1234 cfg=2rev,noair,float *D9
```

**The fields in more detail** (from `wl_xreward/status_link.py`'s docstring, which is fuller):

- **`vbat` can be stale.** It is the mean of the rested readings in the last 1 s window that had
  enough of them, held unchanged through windows that did not: a sustained burst of doses leaves
  no rested tick at all. During a session it may be many seconds old, and under a dose the pack
  is lower than it says. It is `none` before the first full window after a reset, and after a
  window whose rested ticks were mostly unread.
- **`packs` is reporting only** (Step 9e, ruling R-L56 8; added after the line's first
  definition, so it is an interface change this note carries). Each pack is read at its fused
  node, upstream of the ideal-diode OR, and filtered exactly as `vbat` is. Nothing decides ARM on
  them: `battery` and ARM follow `vbat`, the ORed rail. **A pack figure below 3.00 V means no
  pack or a blown fuse** (raised from 1.00 V at main plan Step 9m fix round 1, ruling R-L76 --
  an interface change). An empty slot is not 0.00: leakage from the board's ideal-diode
  controller and FET into the pack's sense string reads up to about 0.5 V at 25 °C and about
  1.55 V at the box's 66 °C interior rating, from data-sheet maxima; a pack in operation (6.4 V
  or above, the design's empty pack) reads at least about 6.0 V. A pack run below that is
  outside operation, and reading it as "no pack" changes nothing, since ARM follows `vbat`. So
  test the threshold, never
  `== 0.00`. The pack not supplying reads its open-circuit voltage, the one
  supplying reads loaded.
- **`revs`** counts every revolution the head is commanded to make, PRIME and PURGE included
  (it is taken from `STEP`, 200 steps a revolution). It is tube wear, not a dose count. A tube
  reset (the recessed button inside the lid, held 2000 ms) sets it to 0.
- **`,unsaved`** (firmware plan Task 15) means the box's last write of the count to its flash log
  failed, so **the count a reset would resume from is behind the one shown** (the last count
  saved, or 0). It clears when a later write succeeds: the next is at most 100 revolutions later,
  or at a tube reset. A mark that stays through several hundred revolutions is a flash fault.
- **`,stuck`** means the overflow latch still read set when its clear ended: a hardware fault,
  not further overflows. `ovf` can undercount a burst (a blocked reward edge within about 5 ms of
  a counted one merges into it); it never overcounts. **When it rises, a commanded dose was dropped and
  will not be given:** stop sending until staff acknowledge it, and mark one dose for each count as
  **uncertain**. On the chair rig the dropped request may have been a manual command at the sync box
  or a power dip's edge, and the sync box's record cannot rule out a dip, so never book your own dose as
  not given on this alone. It restarts at 0
  with the MCU, so compare it only with lines since the last `seq` restart; a restart does not clear the
  stop.
- **`cfg`'s `<N>rev` sets the size of every dose, and its pace.** One command is one dose of N
  revolutions. Compare N with the session's calibration **before the first reward and on every line**, and
  send nothing while they differ, or while it reads `bad:<steps>`. A box set to 4 when the calibration says 1
  gives four times the water charged.
- `,unsaved` and `,stuck` are reported, never reasons to withhold ARM, and a change of either
  alone does not send a line: it is on the next one, within the heartbeat.

**The format is strict.** The reference parser refuses anything that is not exactly the line
above: a bad checksum, a field out of order, a reason repeated or out of order, a value out of
range, or a non-canonical number. Treat a refused line as a lost one. A new field is an interface
change, and comes with a new version of this note.

## 4. When a line goes out, and silence

- **On a change, at once:** a change of `armed`, of the reasons, or of `cfg` sends a line on the
  tick it happens (a reason that comes and goes is a change), **but never less than 50 ms after
  the last line began, and never before the last line has finished, whichever is later.** The
  box formats a line a few bytes a millisecond while the UART sends it, up to 53.4 ms for the
  longest (ruling F-R24), and one flash write of the count can stall it 42.6 ms more (ruling
  F-R28). So a change goes out up to about 96 ms after the last line began, on the first tick
  that may send one, carrying that tick's state.
- **A heartbeat about every 1000 ms,** by the box's own clock (HSI16; parent spec §4.3 gives
  its error). On the box it is at most 1000 ms plus the time to send a line plus one flash
  write, **about 1096 ms**, from the end of one line to the end of the next. A gap that long is
  not a fault; the next rule is.
- **2500 ms with no valid line means the box is unplugged or dead.** That covers a cable off, a
  box switched off, a flat pack, an MCU that resets before it sends a line (parent spec §12's
  counter-log recovery row), and the boot loader (§1). **It means not armed: warn staff, and send no
  reward until a valid line reads `armed=1`** (the owner, 2026-12-23, "Warn and pause rewards"). That line
  ends a pause for silence, not one for another cause: the draft's §6 lists what ends each. On the
  chair rig the same holds when the sync box's own report to wl-xcon stops, since the line comes
  through it (the draft's §6).
- **Gaps:** a `seq` that skips is a lost line (a power edge, a stray byte, a corrupted line). A
  `seq` that restarts at 0 is an MCU reset; the box re-announces its configuration on the witness
  line before it arms again.
- **A `seq` restart is not proof of a power cycle** (Step 9r). A watchdog or fault reset of the MCU
  restarts it too, and leaves the reward queue as it was: only the power-on reset clears that. It
  matters when doses held at a session's end must be cleared before the next `PRIME`. Take the box as
  switched off and on only when **all three** hold: the line was silent for more than 2500 ms while the sync
  box's report stayed alive; `seq` then restarted, lower than the last and near 0; and staff confirm it. Off for at least
  10 s is the cautious figure, unmeasured (parent spec §12; the draft's §6).

## 5. Coalescing

The line is a summary of the time since the last line, not a sample of one instant:

- `why` lists **every reason that withheld ARM on any tick since the previous line**: the ones
  that hold now and any that held and cleared in between, so a reason that lasted one
  millisecond still reaches the line. A reason can therefore be reported up to 50 ms after it
  cleared, and on the box up to about 96 ms (§4).
- `why` is `none` only while armed, and never names a reason while armed. A reason that held
  only since the last line before an arm (50 ms or more, §4), and was not on that line, is on
  no line.
- Every other field is the state on the tick that sent the line.

## 6. `armed` and the reasons

**`armed`** is the hardware ARM (firmware plan reading R1): the box's ARM gate open
(`RUN_PERMIT AND PARK_N AND STALL_N`; `STALL_N` since Step 9p) **and** the supervisor's `ARM_SW`
asserted, as the box read and drove them on the tick that sent the line. It is read through a
one-way tap of the gate's own output, so PRIME, PURGE, the index park and a latched stall, which
close the gate in hardware, show as `armed=0`. In generations 1 and 2 all four give the same reason,
`why=gate`: the line cannot tell a stall from a PRIME (fiber draft §6).

**Since generation 3 (Step 9u): `stall`** (the owner's "Firmware inference (i)", 2026-12-19). The rule
below implements that option, revised by ruling R-L106; its 10 ms and its
details are the implementer's, not the owner's words. The step count is read just before the gate in the same tick, and a
single edge on the closure's second tick is not counted as motion. A closure begins on the first tick that reads the gate
closed and ends only when the gate reads open on three consecutive ticks. On a tick of a closure the box
names `stall` in place of `gate` when the `STEP` tap has shown **no rising edge since the closure began**
and the closure is at least 10 ms old; otherwise `gate`. `PRIME`, `PURGE` and the index park step the
head through the bypass every 1.48 ms from the press, so their closures are `gate` to the end, **including
a stall a `PURGE`'s own park latches** (which most `PURGE`s do, the parent spec's §6.1), held until the
`PRIME`. A jam stops the steps as it closes the gate, so it reads `stall` from 10 ms (plus one tick) after
the closure began. A line sent inside those 10 ms names `gate`, and the next `stall` (or `gate,stall`,
§5). It misreads in these cases, each a label, never a change to what arms: a stall latched inside a
closure that began with motion (a dead encoder found in a `PRIME`'s park) reads `gate`; the sequencer's
power-on reset while the MCU is already running (up to about 58 ms) reads `stall`; a fault that silences
`STEP` or its tap makes every closure read `stall`, a held `PRIME` included; and an MCU reset inside the
silent part of a `PURGE`'s closure reads `stall`. The fiber draft's §12 item 8 gives the rule, its case
table and its failure modes in full.

**The reasons**, in the order the line names them:

| Name | Withholds ARM because |
|---|---|
| `air` | the air sensor's output reads HIGH (air, a sensor error, or no sensor) and the bypass link is not set |
| `float` | the reservoir's float switch reads open: the reservoir is low, or its wire is broken |
| `battery` | the battery check is not passed: no figure yet since a reset, a window whose readings were mostly unread, or `vbat` below 6.70 V and not yet back to 6.90 V |
| `preset` | the DIP word is no legal preset (not a whole number of 200-step revolutions from 1 to 4); `cfg` reads `bad:<steps>` |
| `gate` | the hardware ARM gate is closed: PRIME or PURGE held, the index park running, or power-on, or a latched stall (Step 9p; from generation 3, a jam's stall only for its first 10 ms, and a stall inside a button's closure throughout) |
| `announcing` | a configuration frame is playing on the witness line, or an arm or announcement is due on the next tick |
| `stall` | in place of `gate`: the gate is closed, and the `STEP` tap has been silent since the closure began and for at least 10 ms: a jam, or a dead encoder found in a dose. Held until `PRIME`. A stall a `PURGE`'s own park latches stays `gate`, as above |
| `limit` | the box stopped itself, because its doses and the requests it received did not match: a dose nobody asked for, one that did not end, a request that gave no dose, or a pump turning while disarmed |
| `prime` | `PRIME` or `PURGE` has run for 81 000 steps (120 s, 20.25 mL), and the box has stopped the pump until the button is let go |

`announcing` is the arming sequence's, not an input's: the box announces on the witness line
before every arm.

**`limit` is a fault in the box: send no more requests,** and tell staff to take the spout away and switch the box off.
`PRIME`, `PURGE` and the DIP do not clear it, and while it stands they pump nothing. Only switching off for at least 10 s does (an
internal reset does not), and that repairs nothing. Up to one whole dose nobody asked for may have been given (up to
16 after a burst of light flicker), so mark the animal's total as uncertain. **It can be a false alarm, rarely:** a request sent while a
button's whole press falls inside one flash write reads as a request that gave no dose (parent spec §3.1, open item R1).

**`prime` after a one-press purge is normal.** It clears when the button is let go or let out, and the box then reads `gate` or
`stall` until the next `PRIME`. If nobody is pressing and no button is in, a button or its lead is stuck: a fault in the box.

## 7. Attributing an arm

The witness record (the sync box's, through its fiber receiver; see the top of this note) carries
the configuration announcement; this link carries the arm, and so, read as below, does the witness
record itself. Joining them is the consumer's job, by this rule (ruling F-R16b; parent spec §2.2):

- **The rule.** Attribute an arm to the last `ConfigAnnouncement` decoded within one frame,
  **3930 ms** (the longest frame_ms: 4 revolutions, air and float fitted, generation 7), before
  the arm's ARM edge. If there is none in that window, the arm is **unannounced**. Never fall
  back to an older announcement, which may be from another session or another DIP setting.
- **The ARM edge** is the first `JUICER` line reading `armed=1` after one reading `armed=0`, or
  the first line after `seq` restarts at 0 that reads `armed=1`, timed on the clock of whatever
  stamps the line: **wl-xcon's**, when the task PC stamps each line it reads, or **the lab clock**,
  if a recorder on the lab clock stamps it. On the rig the status fiber now ends on the sync box's
  CM5 (GPIO19, a PIO UART behind an SN74LVC541A; the fiber draft's §11, read in wl-sync's netlist at
  `921608c`), not on an MCP2221A to the task PC as before that day; which clock stamps
  the line there is wl-sync's and wl-xcon's to state.
  The witness line has no edge at an arm (below, "The arm on the witness record").
- **How late the edge is.** The line that shows an arm has finished on the wire at most
  **149.5 ms** after the box armed. That is the box's figure, not only the wire's: a line is due
  at once but never less than 50 ms after the last, the core formats a line a few bytes a
  millisecond while the UART sends it (ruling F-R24), the line before may still be going out,
  and one flash write of the count can stall the pass (ruling F-R28; `STATUS_EDGE_LAG_MAX_MS`
  in `tests/test_supervisor_abandon.py`). Whatever wl-xcon adds between the last byte and its
  timestamp (on the rig the sync box's relay, unmeasured; the operating system) comes on top, and comes out of the
  978 ms margin below.
- **A late or missing edge.** If the line that should carry the edge is lost (`seq` skips
  just before the first `armed=1`), the next `armed=1` line is the edge, up to a heartbeat
  (about 1000 ms, §4) later, which exceeds the 978 ms margin below: that arm may read unannounced. It is
  never attributed wrongly, since older announcements only move further out of the window. A
  host that starts reading while the box is already armed sees no edge for that arm at all.
- **The announcement's time** is `ConfigAnnouncement.t_ms`, the start of its first preamble
  pulse, on the witness record's clock, whichever system records it.
- **Alignment.** A host that stamps the line itself must align its clock with the witness
  record's within **±250 ms** (or carry the edge into the record itself; open item 2). An edge
  stamped on the lab clock needs no alignment, and its window margin grows by the 250 ms.
- **Why the window is one frame.** The arming attempt's own announcement starts 1960–2480 ms
  before the box arms. With the box's clock at its slow corner, the 149.5 ms above and the
  250 ms alignment, it is at most 2952 ms before the edge, 978 ms inside the window. Any older
  announcement starts at least one more frame before it: 5012 ms or more before the edge, with
  the clock at its fast corner and the alignment, outside the window. So the window holds
  exactly one announcement, the arming attempt's own. F-R15a's residual (a reset at the wrong
  instant that can announce the previous generation once) announces the wrong generation
  several frames before the arm, outside the window. An arm whose own announcement was
  unreadable stays unannounced, which a consumer can detect, instead of inheriting an older one.
- **Pinned** on every board scenario and on F-R15a's cases, under three decoders, with the edge
  moved ±250 ms (`test_f_r16b_*` in `tests/test_supervisor_abandon.py`). There is no
  consumer-side code in `wl-xreward`; the rule is wl-xcon's to implement.

### The arm on the witness record (Step 9o fix round 4; wl-xcon's F5)

The fiber kept the witness's sense: lit is LOW, armed and idle, as the copper line's LOW was. So
the witness has **no edge at an arm**, before or after Step 9o. Every frame ends in a **50 ms lit
terminator** (100 ms until generation 2), and the arm, on the first supervisor tick after it, continues that lit with no seam
(`DOSE_PULSE` idles LOW; `config_frame` in `wl_xreward/supervisor.py`). The dark-to-lit edge nearest
an arm is the terminator's start, 50 ms before the arm, and it is there whether or not the box
arms:

- **Not armed:** the arming attempt is cancelled or, the first after a power-up or reset, played
  again (ruling F-R14). The line goes dark again at the terminator's end.
- **Armed with the queue empty:** the line stays lit.
- **Armed into a non-empty queue:** the first held dose starts at once, so the line goes dark
  about 3 ms after the terminator ends (up to 144 ms with a stalled start).

So **the first lit edge after the announcement is no arm.** Counted from `ConfigAnnouncement.t_ms`
it is the announcement's own second preamble pulse, 40 ms later (every announcement pulse is a
20 ms lit pulse); counted from the end of the frame's tail it is the terminator, which an attempt
that does not arm shows too. The width after the terminator does not separate the two either:
the cancelled attempt's dark and the held dose's dark both start within a few milliseconds of the
terminator's end.

**What the witness record does show, on the lab clock.** The box armed at the end of a frame if
**the lit run that starts at its terminator lasts more than 200 ms (this route's own threshold, not
the draft's 350 ms resync), or the next dark is a counted
dose.** Nothing lit lasts more than about 126 ms while the box is disarmed: the 50 ms terminator,
or an abandoned attempt's 50 ms LOW, stretched by a stalled tick of at most about 66–76 ms before
the watchdog resets the core and the line goes dark (parent spec §2.2.1). The arm is then the
terminator's start + 50 ms, late by the supervisor's tick: normally about 1 ms, but up to
about 76 ms when a stalled tick stretches the terminator short of an IWDG reset. Read that way,
the announcement and the arm are on one record and one clock, and **the arm is attributed to the
frame whose terminator it follows**: no ±250 ms, no 149.5 ms, no window. An unreadable frame
leaves its arm unannounced, as above. **What it cannot see:** an arm into a queue whose first dose
faults (the dark after the terminator is then a fault, as after a cancelled attempt), and an arm
withdrawn within 200 ms with no dose. Both are missed arms, never wrongly attributed ones; the
status line still shows them. A supervisor that held the line lit while disarmed would defeat it,
the same firmware-discipline residual the parent spec §2.2 records for any disarmed HIGH.
`tests/test_fiber_links.py` checks it on frames built by `config_frame` (the arm has no edge, the
witness route tells an arm from none, and wl-xcon's first-lit-edge reading as the negative
control). **Open item 5, for wl-xcon:** use the witness route, the status edge, or both (the
witness route for attribution, the status line for the reasons).

### What wl-xcon's own documents say, and the open items

First read 2026-12-07 at wl-xcon `bce6aa1a`. Read again 2026-12-23 at its local `main` `36dcfe41`, four
commits ahead of its `origin/main` `7163b597`: its backlog now files most of what this note asks, and
none of it is built for the chair rig.


- **No passage says how wl-xcon timestamps a line from a serial device**, this one or any
  other. Its code now names this box and drives a serial port: `wl_xcon/bridge.py`, the kiosk's USB bridge
  to wl-touchtrain, which is not this line. **Open item 1, for wl-xcon** (its XC-750): read this link, and
  stamp each line with its receive time on a stated clock. On the rig the sync box receives it, so
  which clock is open with wl-sync's message shape.
- **No passage says how wl-xcon aligns its clock with the witness record.** What its documents
  do say bears on how:
  - "our log is not the timing record", and "It carries *meaning*"; the sync box records every
    event word wl-xcon strobes, as `W` records (S3 §1,
    `docs/superpowers/specs/2026-08-31-S3-sync-integration-design.md`);
  - "We read event codes back only through analysis, never in the loop" (S3 §4 item 2);
  - "Anything scientifically meaningful becomes an edge or word in a recorded stream;
    hardware timestamps are for analysis, software ones for control" (REC-01's heading,
    `docs/references/decisions.md`);
  - S3 §5, quoting wl-preproc: an experiment controller's log "carries no barcode and needs
    no alignment", so "**Our alignment comes entirely from the codes we strobe**";
  - the host's NTP-disciplined wall clock "serves bookkeeping time only, never experimental
    time" (ADR-0009, `docs/design/decisions/ADR-0009-ntp-time-synchronization.md`).

  So the NTP clock is not the route. Two routes fit what wl-xcon's documents already hold:
  **strobe an event word when it reads the ARM edge**, which puts the edge on the sync box's
  own tick as a `W` record, so the ±250 ms then bounds only wl-xcon's time from reading the
  line to strobing the word; or align its log through the record, for example its own time of
  each word it strobes against the `W` record of it. **Open item 2, for wl-xcon:** state which,
  and where the attribution is computed. The witness record is on the sync box's clock
  (Ask 1 was accepted; had it fallen back to an Intan or NI input, the record would have been
  on that system's clock, aligned to the sync box's offline).
- **Open item 3, for wl-xcon** (its XC-750): after 2500 ms of silence, take the box as not armed, warn, and
  pause rewards (§4), and report an arm with no announcement in its window as unannounced (§7).
- **Also filed there:** the pause on `armed=0` and the sync box's reports (XC-747), commanded against
  witnessed doses (XC-890), doses held at a session's end (XC-891), and the `cfg`, `ovf` and pacing-clock
  checks (XC-892).
- **Open item 4, for wl-xcon:** if it imports `wl_xreward.status_link` rather than copying it,
  that is a `requires` edge on `wl-xreward` in wl-xcon's `wl.yaml`; none exists today, and by its review
  its backlog does not hold this item.

## 8. `gen` and `fw`

- **`gen` 0 means a development build**, never a release: an untagged build, or a bench (debug)
  image. A record armed under generation 0 was armed by bring-up firmware, and should be read as
  such. Releases carry the policy generation, 1 to 7, bumped whenever the arming policy changes;
  the same number is announced on the witness line.
- **`fw`** is `<M>.<m>.<p>+<hash7>` for a release, built only from a clean commit with one
  `fw-v<M>.<m>.<p>` tag; `0.0.0-dev+<hash7>`, with `.dirty` for uncommitted changes, for a
  development build; and a development version with `.debug` appended for a bench image
  (`firmware/tools/flash.py`).

## 9. What a host must not do

- **Count deliveries from this link.** Only the witness record does that (first paragraph).
- **Send anything, or wait for an answer.** There is no receive path: nothing the host sends, or
  fails to send, reaches the box. No command, acknowledgement, flow control or handshake exists.
- **Send a reward after 2500 ms without a valid line,** or, on the chair rig, once the sync box's report has
  stopped. Both mean not armed, until a line reads `armed=1` (§4).
- **Send a reward while `cfg`'s `<N>rev` differs from the session's calibration** (§3).
- **Take a `seq` restart as proof that the box was switched off and its queue emptied** (§4).
- **Read silence as anything but "unplugged or dead".** Silence never means "idle and fine";
  the heartbeat comes about every 1000 ms, and at most about 1096 ms apart (§4).
- **Take `vbat` or `packs` as the pack's level under load**, or test a pack `== 0.00`.
- **Take `revs` as a dose count.** It includes PRIME and PURGE.
- **Attribute an arm to an announcement older than one frame** (§7).
- **Accept a line without its CRC-8**, or one that does not start `JUICER`.
- **Fit the host's receiver without its pull-up, or with one above the limits in §1.** A dark
  fiber then reads as a break, not an idle line.

## 10. The reference parser

`wl_xreward/status_link.py` is the reference: `parse_status_line(line: bytes) -> StatusReport`
(raises `ValueError` on anything that is not exactly the line), `format_status_line`, `crc8`,
and the constants `STATUS_PREFIX`, `REPORT_MAX_LEN`, `LONGEST_LINE_LEN`, `WHY_NAMES` and
`FW_VERSION_MAX_LEN`. The C core (`firmware/core/wlj_report.c`) formats byte for byte what it
formats, on every vector `tests/test_c_core_pure.py` and `tests/test_c_core_tick.py` give it.
Its module docstring is the fullest statement of each field's meaning.
