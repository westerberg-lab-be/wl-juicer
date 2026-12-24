# wl-juicer supervisor firmware: design

**Status:** design, awaiting Jake's approval (2026-11-07).
**Parent:** `docs/superpowers/specs/2026-09-12-wl-juicer-design.md` (the main spec), and plan
Tasks 9b and 9e.
**Who decided what:** each decision is marked **(Jake)**, with the date he made it, or
**(controller's call)**. Anything marked "left to the builder" is the builder's.

> **Amended 2026-12-05: the ABD05 air sensor is deferred (Jake).** The first boards ship
> without it: a printed dummy block holds the tube path, the bypass link is set so the box
> arms, and the announcement's capability flag records "revolutions completed" (main spec
> §6.2, §6.4, §11.2). The slot stays on the schematic so the sensor can drop in later. For this
> design:
> - **Goal 7's `QUIET` tap, the hold and blanking it feeds, and the `ABD_OUT` pull-up move are
>   deferred with the sensor.** They are the main spec §6.4's preconditions (a) and (b) for
>   fitting it. The `STEP` and ARM-gate taps stay, and are built.
> - **The unfitted, bypassed build is what ships first, so it must be correct and tested:**
>   with the bypass link set, the policy ignores `ABD_OUT` whatever it reads, and the
>   announcement's air-sensor flag is cleared (plan Task 6).
> - Two statements in goal 7 are corrected in place, below: the pull-up move guarantees "air"
>   only for an **absent** sensor, and the ABD05's start-up time is published after all.
> - The reasons are in the main spec §6.2's note, from
>   `.superpowers/sdd/2026-09-12-wl-juicer/research-air-in-reward-lines.md` and
>   `research-abd05-74hc74.md`.

## 1. What this is, and why

The supervisor is the box's STM32G030C8 (64 KB flash, 8 KB SRAM). It is already placed on the
sensors sheet. Its whole authority over a dose is **withholding ARM**: the hardware sequencer
makes every dose, and the witness line has no MCU pin in its path (spec §4.3). It reads the
arming inputs (air sensor, float switch, DIP preset, bypass link, battery) and asserts `ARM_SW`
only when all of them are good. Before arming, it announces the configuration on the witness
line (spec §2.2.1).

The policy already exists in Python. `wl_juicer/supervisor.py` holds it, host-tested, with
every raw level's meaning written as a cited function (Task 9b, three review rounds). The
placed MCU cannot run MicroPython (Task 9b review P-1). So:

- **The firmware is C on the placed STM32G030 (Jake, 2026-11-07).** `supervisor.py` stays as
  the reference model and test oracle.
- **The box also reports its state to the experiment computer** over a new link (Jake,
  2026-11-07), so that an operator and the task software can see *why* a box will not arm,
  how many revolutions the tube has done, and the battery level, without decoding the witness
  line by hand.

## 2. Goals

1. **C firmware that is the Python policy, provably.** The C policy core must produce the same
   outputs as `supervisor.py` on every test vector, and the vectors come from the Python.
2. **Fail-safe by construction.** At any reset, fault, hang or watchdog trip, ARM is de-asserted
   and `CFG_PULSE` returns to its disarmed idle level. After any reset the box re-announces
   before it arms.
3. **Firmware identity in the record (Jake, two rounds).** The configuration announcement
   carries a short **policy generation** number, sent as a pulse count of 0–7.
   - It is bumped whenever arming policy changes.
   - **Generation 0 means an untagged development build**, so a record armed by bring-up firmware
     is flagged as such.
   - The full semantic version plus git hash goes on the status link and into the flash log.
     It is not on the witness line, where a pulse-counted hash would add seconds to every re-arm.
   - **Also adopt option (A) now (Jake):** the frame's tail becomes at least the largest legal
     fault threshold. That removes the decoder's "config pulses recorded at ≤ 35 ms" premise
     (Task 9e item 1). The cost is about 1 s more per re-arm.
4. **A guarded flash (Jake).** One command does all of this:
   - builds from a clean, tagged commit, and refuses a dirty tree. An explicit, separate
     development mode flashes untagged builds as generation 0 for bring-up;
   - **never mass-erases**: it writes only the program region, so the stored revolution count
     survives a reflash (controller's call, from the builder check);
   - embeds the version;
   - flashes;
   - reads back and verifies.
5. **A one-way, isolated status link to the experiment computer (Jake):**
   - **One-way, report only (Jake).** The box has no receive path. Nothing the host sends can
     reach the MCU.
   - **Isolated serial (Jake).** A UART through a digital isolator. The box stays floating; the
     host side is powered from the host's USB-serial adapter.
   - **Reports (Jake):**
     - arm state, and which input withheld ARM: air, float, battery, preset, or prime/purge.
       `armed` means the **hardware gate's** output, read through the ARM-gate tap below, not
       merely the MCU's own `ARM_SW`. The gate tap is also what makes "prime/purge" visible;
     - the reward-queue overflow, with a running count (see goal 7);
     - revolutions since the last tube change;
     - battery voltage;
     - firmware version and configuration.
   - **Format (Jake): text lines with a sequence number and a checksum.** For example:
     `JUICER seq=1042 armed=0 why=air vbat=7.41 revs=12873 fw=1.0.0+abc1234 cfg=2rev,air,float *5A`.
     115200 baud.
     *(Step 9u, 2026-12-24: two more reasons, `stall` and `limit`, and the limit on doses behind the second, ruling
     R-L113: parent spec §3.1. Policy generation 3.)*
   - **When (Jake):** immediately on any change of arm state, reason or configuration, plus a
     heartbeat every 1 s, so the host can tell "quiet" from "unplugged or dead".
6. **Revolutions since tube change, with a source on the board:**
   - **The count (controller's call):** taken from `STEP` through a one-way buffer into an MCU
     timer input, divided by 200 commanded steps per revolution (P-GEOMETRY). Two reasons:
     - it counts all head motion that wears the tube, including PRIME and PURGE, which the
       dose pulse does not;
     - it does not touch `ENCODER_Z`, so the index rule (C1: nothing reads Z as a level) is
       untouched.

     Jake chose "a one-way buffered tap". Task 9c removed the supervisor's old taps because they
     could back-drive the witness path. A one-way buffer whose output feeds only the MCU cannot.
   - **Reset (Jake): a recessed button inside the lid.** It is reachable only with the lid open,
     which a tube change needs anyway. Hold it for about 2 s to reset. The count persists in
     flash, wear-levelled, and the next report shows `revs=0`.

7. **Three one-way buffered taps into the MCU (Jake), plus STEP's:** *(2026-12-05: the `QUIET`
   tap is deferred with the ABD05; the ARM-gate and `STEP` taps are built.)*
   - **The ARM gate's output** (`ARM = RUN_PERMIT AND PARK_N AND ARM_SW`; `AND STALL_N` since
     the main spec's Step 9p, so a latched stall reads as a closed gate). The firmware
     announces and asserts `ARM_SW` only while the gate is open, and it aborts and re-announces
     if the gate closes mid-frame. **This closes N-2**, the decoder's last known forgery path
     (Task 9e item 2). The Python model (`loop_step`) changes first, then the C core, then the
     vectors. N-2's strict xfail must turn into a passing test.
   - **QUIET** *(deferred with the ABD05, 2026-12-05)*. While QUIET has the air sensor
     unpowered, the firmware holds the last valid air reading. After QUIET releases, it ignores
     the sensor through the sensor's start-up time before trusting it again. ~~The ABD05's
     start-up time is unpublished, so it becomes a §12 bench measurement, with a conservative
     blanking value until then.~~ *Corrected 2026-12-05:* SONOTEC's Operating Manual Rev 2.1
     publishes it: about 1.5 s (§8.1, p.33), with ABD-OUT changing level during it, and ABD-IN
     open to Boot Mode for about the first 1 s after every power-on (§4.4, p.14). The blanking
     must be at least 2 s, or the sensor kept powered (main spec §6.4, precondition (e)). The
     §12 bench measurement stays, to confirm it.
     - Paired with this: the ABD_OUT fail-safe pull-up moves from the switched `+5V_ABD` to an
       always-on rail, so that an ~~unpowered or~~ absent sensor reads **air**, not liquid
       (Jake). *Corrected 2026-12-05: only an **absent** sensor is guaranteed to read air.* A
       fitted, unpowered sensor still loads `ABD_OUT` through an output stage SONOTEC does not
       publish, and ABD-IN's 10 kΩ pull-up to the sensor's own +5 V back-powers it from the
       board's `ABD_IN`, so what it reads is a bench measurement (main spec §6.4, precondition
       (c)), not a property of the pull-up.
     - Check the current into an unpowered sensor's output, and any back-powering. Task 5d's
       report covers it.
8. **Battery (Jake):** withhold ARM below **6.70 V**, and re-arm at **6.90 V** (ruling F-R17,
   2026-12-06; 6.55 V and 6.75 V before).
   - The figure is rested pack voltage, filtered over 1 s, with the ADC calibrated against the
     MCU's internal reference (VREFINT) to remove the rail's ~5 % error.
   - That keeps the loaded voltage at or above the 6.4 V floor where the torque margin was
     analysed (spec §5.1). It allows for the 135 mV dose increment over the hold baseline
     (spec §5.4, Step 9e; ~134 mV before), ~5 mV for warm FETs and fuse, and the reading's own
     error: 114.8 mV worst case, linear, or 141.3 mV with the inferred error of ST's own
     calibration acquisition (plan Task 8 Step 6, `hardware/part-selection.md` §10.6). That
     needs about 6690 mV; 6700 is the owner's choice. At 6.55 V the error did not fit.
   - The cost is runtime, unpriced until main spec §12's per-brand row logs Ah to 6.70 V.
   - The policy goes into `supervisor.py` first. Today `MIN_VBAT_MV` is `None`, so the board
     never arms.
9. **Reward-queue overflow (Jake):** report it on the status link with a running count, then
   clear the latch (`QUEUE_OVERFLOW_CLR_N`), so that later overflows are seen too. **Never
   withhold ARM for it**: it is a task-timing event, not a delivery fault. The policy lives in
   `supervisor.py`.

## 3. Non-goals

- Commands from the host, of any kind.
- Firmware updates over the link (OTA). Flashing is by SWD probe only.
- Any firmware part in making, timing or certifying a dose.
- MicroPython. The RP2040 and G0B1 options are closed.
- Host-side software. The reader in **wl-xcon** (the lab's task controller, which runs on the
  rig's task computer) is that repository's work. This repository writes the interface note it
  reads.

## 4. Anti-goals: these would make it a failure even if it "works"

- Anything on the status link being treated as evidence that a reward was delivered. The
  witness line stays the only evidence, and the interface note must say so in its first lines.
- Any path, electrical or logical, by which the host can influence ARM.
- A box that behaves differently with the cable attached or absent. The firmware never waits on
  the link, and the link never blocks the loop.
- A conductive path that bonds the box's internal 0 V to the host's ground. That is spec §7.3's
  wl-shook lesson: a ground loop near the animal.
- A continuously lit indicator (spec §7.2).
- Policy in the platform layer. Every decision lives in the C policy core, mirrored from
  `supervisor.py`.

## 5. Constraints

- **MCU:** STM32G030C8, 64 KB flash and 8 KB SRAM, already placed. Its pin map is in
  `gen_juicer_sensors.py`'s `_MCU_PIN_MAP`. *(Settled at plan Task 8, 2026-12-06, against
  DS12991 Rev 6 and RM0454 Rev 5; `hardware/part-selection.md` §10.)* PA8 has no USART
  function, so ABD-IN moved to PB6, USART1_TX. Pads 33 and 34 are PA11/PA12 at reset, the
  sheet's annotation now says so, and the firmware sets no remap. `CFG_PULSE_MCU` is on PB12
  (ruling F-R18). The system-memory boot loader, which runs on an empty flash and after a
  reset that follows the first programming, puts pull-ups on PA2/PA3, PA9/PA10, PB6/PB7 and
  PB10/PB11 (AN2606 Rev 71 Table 106). No output whose idle level is load-bearing may sit on
  one of those pins, so the witness reads FAULT while the loader runs.
- **Welfare boundary (spec §4.3):** the supervisor withholds ARM, nothing more.
- **Isolation and EMC (spec §7):**
  - The die-cast enclosure is the shield, and the internal circuitry floats.
  - The status cable must enter the enclosure the way the coaxes do (shield bonded at entry),
    with the isolator's barrier between the cable and the board.
  - **The shield is bonded at the box end only (controller's call).** It must NOT be bonded to
    the USB adapter's ground at the computer. Otherwise the enclosure becomes a path between
    the task computer's earth and wl-sync's chassis, which the coax braids already bond. In
    mounting case B that loop sits about 1.5 m from the animal.
  - Route the cable with the coaxes. Add a §12 bench row: with the cable attached, there must
    be no DC continuity between the computer's ground and the box's chassis or internal 0 V.
  - Functional isolation is enough. No safety-rated barrier is required. Leave the barrier
    rating to the builder, stated.
- **Power:** the box is battery-powered. The isolator's box side draws from `+3V3` or `+5V`;
  state its current against the battery budget (spec §7.4), as Task 5b did.
- **Parts:** this design adds parts. At minimum:
  - one single-channel digital isolator;
  - a connector;
  - one-way buffers for `STEP`, the ARM gate and QUIET, with 5 V-to-3.3 V level shifting
    (spare units where they exist); *QUIET's deferred, 2026-12-05;*
  - a tactile switch with its pull-up;
  - the moved ABD_OUT pull-up *(deferred with the ABD05, 2026-12-05)*.

  Each goes through the usual discipline: the kicad-happy datasheets and DigiKey tools, ERC 0/0,
  a blast-radius proof, and kicad-happy before and after.

## 6. The firmware's shape (controller's call; details left to the builder)

- **Two layers:**
  - a **policy core** in portable C. It has no hardware access. It is a pure step function over
    an inputs struct, mirroring `loop_step()`, `should_arm()`, `config_frame()` and the
    level-meaning functions;
  - a **platform layer**, which does pins, timers, the UART, flash, and the watchdog.
- **The oracle test:**
  - The policy core compiles for the host (`cc`) into a shared library.
  - pytest drives it through `ctypes` with vectors generated from `supervisor.py`. Where the
    space is small, the vectors are exhaustive, e.g. every one of the 65 536 DIP words. Every
    loop scenario Task 9b's tests already cover is included.
  - **The C and the Python must agree on every vector.** A divergence fails the suite.
- **Toolchain (controller's call; Jake: "you pick"):**
  - `arm-none-eabi-gcc` (installed on this dws), `make`, the ST CMSIS device headers, and no HAL
    or RTOS. The builder decides between the LL drivers and direct registers, and records the
    vendored licences.
  - Flashing uses an **ST-Link V3 Mini** with OpenOCD or `st-flash`.
  - `wl.yaml`'s `builds_on`/`third_party` gain these tools, each with its `why`.
- **Watchdog:** the IWDG is on. The loop kicks it only when it completes a pass. ARM's pin
  default after any reset must be de-asserted. Check that in hardware: is there a pull on
  `ARM_SW`? Firmware alone cannot guarantee the reset state.
- **Who flashes (Jake): mixed.** Jake does bring-up, and others reflash later. So the flash
  command and `firmware/README.md` must be safe for someone who doesn't know embedded tooling:
  - one command;
  - plain errors;
  - it verifies by default.

## 7. The announcement change (welfare-adjacent; reviewed like the decoder)

Adding the firmware version to the configuration frame changes spec §2.2.1's format,
`supervisor.py`'s `config_frame()`, and `wl_juicer/witness.py`'s decoder. Requirements:

- Old records must still decode.
- The new field must not lengthen the frame past what the decoder's terminator and min-width
  rules assume (Task 9e item 1).
- The 0 µL record-start sweep must pass on the new frame.
- The witness interface note to wl-sync changes only if the frame's timing envelope does.

## 8. Left to the builder

- The pin assignments. The G030 has USART1 and USART2: USART1_TX on PB6 is ABD-IN's, and USART2_TX on PA2 is reserved for the status link (plan Task 8). PD0 (pad 38, `TP_BENCH_MCU`) is the bench timing toggle, brought out through 1 kΩ to test point TP1 since hardware Step 9j (`hardware/part-selection.md` §14).
- The isolator part, connector and cable.
- The buffer for `STEP`.
- The switch and its debounce.
- Flash wear-levelling.
- The report's exact field names, and the checksum (say, XOR or CRC-8).
- The heartbeat's jitter tolerance.
- The C module layout.
- The test-vector file format.

## 9. Decided after the builder check (2026-11-07)

The builder check asked six questions. The controller settled two of them: the cable shield
(§5) and not mass-erasing (goal 4). Jake answered the rest:
- the witness frame's version encoding and option (A) (goal 3);
- the ARM-gate and QUIET taps, with the pull-up move (goal 7); *the QUIET tap and the pull-up
  move were deferred with the ABD05 on 2026-12-05;*
- the battery thresholds (goal 8);
- the overflow policy (goal 9).

**Nothing remains open for Jake. The builder settles everything in §8.**
