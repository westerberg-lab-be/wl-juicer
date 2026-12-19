# wl-juicer supervisor firmware Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** C firmware on the placed STM32G030C8 that provably is `wl_juicer/supervisor.py`'s
policy, plus the hardware it needs: two one-way taps (`STEP` and the ARM gate), an isolated
one-way status link to the experiment computer, a tube-reset button, and one guarded command that
flashes it. *(Amended 2026-12-05: the third tap, `QUIET`, is deferred with the ABD05 air sensor;
see "ABD05 deferral" below.)*

**Architecture:** The Python policy grows into a pure 1 ms tick (`supervisor_tick`), which stays
the reference model and test oracle. A portable C core mirrors it function for function. It is
compiled for the host into a shared library, and pytest drives it through `ctypes` with vectors
generated from the Python. A thin platform layer on the G030 reads pins and calls the core every
millisecond. It holds no policy. The hardware tasks add buffers, an isolator, a connector and a
switch under the house discipline.

**Tech Stack:** Python ≥ 3.11 and pytest (oracle, vectors, ctypes harness); portable C11 for the
core (`cc` on the host, `arm-none-eabi-gcc` 15.3 on the target); ST's CMSIS device headers with
direct register access (no HAL, LL or RTOS); `make`; OpenOCD with an ST-Link V3 Mini; the KiCad
10 generators in `hardware/gen` with the kicad-happy skills.

**Spec:** [`../specs/2026-11-07-wl-juicer-supervisor-firmware-design.md`](../specs/2026-11-07-wl-juicer-supervisor-firmware-design.md),
approved by Jake 2026-11-07. Its parent is
[`../specs/2026-09-12-wl-juicer-design.md`](../specs/2026-09-12-wl-juicer-design.md), whose
§2.2, §2.2.1, §4.3, §5.4, §6.2, §6.4, §7 and §12 this plan edits. Firmware-spec sections are
written `§n`; parent-spec sections are written `parent §n`.

**Sequencing (hardware after two open items).**
- Task 5d (QUIET's gate drive, on the power sheet) is being implemented in a worktree now.
- Task 9d Step 8g's final detector may change the sequencer sheet; a design pass is running.
- **Tasks 8–10 (hardware) start only after both have merged.** Task 9 taps a net in the
  sequencer's control row, which 8g may touch, so it re-reads that sheet first.
- Tasks 1–7 and 11–12 depend on no hardware and may run before 8–10.
- Tasks 13–16 need Task 8's pin map. Task 14 also needs the nets Tasks 9 and 10 add.

## ABD05 deferral (Jake, 2026-12-05)

The SONOTEC ABD05 is deferred. The first boards ship unfitted: a printed dummy block holds the
tube path, the bypass link is set so the box arms, and the announcement's capability flag
records "revolutions completed" (parent §6.2, §6.4, §11.2). The slot stays on the schematic.
For this plan that means:
- **Task 3 (the `QUIET` hold and blanking) is DEFERRED**, with its body kept for later. It is
  parent §6.4's precondition (a) for fitting the sensor.
- **Task 8 Step 5 (the `ABD_OUT` pull-up move) is DEFERRED.** It is precondition (b).
- **Task 9 builds two taps, `STEP` and the ARM gate.** The `QUIET` tap is deferred.
- **Task 6 gains a step:** the unfitted, bypassed build must be correct and tested. With the
  bypass set, `ABD_OUT` is ignored and the capability flag is cleared.
- Sensor-only work stops. Nothing here removes a part from the schematic.

## Global Constraints

Exact values, copied from the spec. Every task's requirements implicitly include this section.

- **MCU:** STM32G030C8, **64 KB flash, 8 KB SRAM**, already placed (`gen_juicer_sensors.py`,
  `_place_mcu`, `_MCU_PIN_MAP`).
- **The supervisor's whole authority over a dose is withholding ARM.** It has no path to `STEP`,
  `DIR`, `DOSE_PULSE` or `WITNESS_OUT`. `tests/test_netlist.py`'s reachability walk stays green
  after every task.
- **Fail-safe by construction:** at any reset, fault, hang or watchdog trip, ARM is de-asserted
  and `CFG_PULSE` returns to its disarmed idle level (net HIGH). After any reset the box
  re-announces before it arms.
- **Policy generation:** 0–7, sent as a pulse count, **bumped whenever arming policy changes**.
  **Generation 0 means an untagged development build.**
- **The full semantic version plus git hash** goes on the status link and into the flash log,
  **not on the witness line**.
- **Option (A):** the frame's tail is at least the largest legal fault threshold
  (`MAX_T_FAULT_MS` = 1400 ms).
- **Flash, one command:** builds from a clean, tagged commit and refuses a dirty tree. A
  separate development mode flashes untagged builds as generation 0. It **never mass-erases**,
  writing only the program region, so the stored revolution count survives a reflash. It embeds
  the version, flashes, reads back and verifies. It uses an **ST-Link V3 Mini**, with OpenOCD
  or `st-flash`. It is safe for someone who doesn't know embedded tooling: plain errors, and it
  verifies by default.
- **Status link:** one-way, report only, with **no receive path**. Isolated serial: a UART
  through a digital isolator, with the box floating and the host side powered from the host's
  USB-serial adapter.
  - **Format:** text lines with a sequence number and a checksum, at **115200 baud**.
  - **When:** immediately on any change of arm state, reason or configuration, plus a
    **heartbeat about every 1 s** (at most about 1096 ms apart; the wl-xcon note §4).
  - **Reports:** arm state, and which input withheld ARM (air, float, battery, preset, or
    prime/purge); the overflow with a running count; revolutions since the last tube change;
    battery voltage; firmware version and configuration.
  - **`armed` means the hardware gate's output**, not merely the MCU's own `ARM_SW`.
- **Revolutions:** counted from `STEP` through a one-way buffer into an MCU timer input,
  **divided by 200**. Nothing reads `ENCODER_Z`. A recessed button inside the lid resets the
  count when **held about 2 s**. The count persists in flash, wear-levelled, and the next
  report shows `revs=0`.
- **Taps:** two one-way buffered taps into the MCU, for `STEP` and the ARM gate. Each is
  level-shifted 5 V → 3.3 V, using spare units where they exist. *(A third, for `QUIET`, is
  deferred with the ABD05, 2026-12-05.)*
- **QUIET (DEFERRED with the ABD05, 2026-12-05; Task 3):** while QUIET has the air sensor
  unpowered, hold the last valid air reading. After it releases, ignore the sensor through its
  start-up time. When taken up, the blanking must be at least 2 s: SONOTEC's Operating Manual
  Rev 2.1 gives about 1.5 s (parent §6.4, precondition (e)).
- **ABD_OUT's fail-safe pull-up moves to an always-on rail (DEFERRED with the ABD05,
  2026-12-05; Task 8 Step 5),** so an **absent** sensor reads **air**. A fitted, unpowered one
  is not guaranteed to; that needs a bench measurement (parent §6.4, precondition (c)).
- **The unfitted, bypassed build is the first build:** with the bypass link set, `ABD_OUT` is
  ignored whatever it reads, and the announcement's air-sensor flag is cleared (Task 6).
- **Battery:** withhold ARM **below 6.70 V**; re-arm **at 6.90 V** (ruling F-R17, 2026-12-06;
  6.55 V and 6.75 V before). The figure is rested pack
  voltage, filtered over **1 s**, with the ADC calibrated against **VREFINT**.
- **Overflow:** report it with a running count, then clear the latch (`QUEUE_OVERFLOW_CLR_N`).
  **Never withhold ARM for it.**
- **Anti-goals:**
  - nothing on the link is evidence of delivery;
  - no path, electrical or logical, from the host to ARM;
  - no behaviour that differs with the cable attached or absent;
  - no conductive path from the box's 0 V to the host's ground;
  - no continuously lit indicator;
  - no policy in the platform layer.
- **Shield bonded at the box end only**, never to the USB adapter's ground. Route the status
  cable with the coaxes. Functional isolation is enough; state the barrier rating.
- **Toolchain:** `arm-none-eabi-gcc`, `make`, the ST CMSIS device headers, no HAL or RTOS. The
  IWDG is on, and the loop kicks it once per pass, after the pass has written its outputs.
- **Non-goals:** host commands of any kind, OTA, any firmware part in a dose, MicroPython, and
  host-side software (the reader is wl-xcon's work).
- **The announcement change:**
  - old records still decode;
  - the 0 µL record-start sweep passes on the new frame;
  - the wl-sync note changes only if the frame's timing envelope does.
- **Hardware discipline:**
  - every task starts with a failing test;
  - the kicad-happy `datasheets` and `digikey` skills supply part figures and stock;
  - ERC 0/0;
  - a mechanical blast-radius proof;
  - the kicad-happy analyzers before and after;
  - regenerate in build order (`gen_juicer.py`, power, interface, sequencer, drive, sensors);
  - the default suite (`python3 -m pytest -q -n auto`, about 4 min) at each task's end.

## Review Focus

The five inputs this spec implies but no task would otherwise exercise, most likely first. Each
line's test is added to the task named.

1. **The 32-bit millisecond clock and the 16-bit STEP counter wrapping.** A box left on 49.7
   days wraps `now_ms`, and the STEP counter wraps every 65 s at 1 kHz. Frames, windows,
   holds and blanking must measure by modular difference, no step may be lost, and C must agree
   with Python. Tests: Task 1 `test_a_frame_across_the_uint32_ms_wrap_plays_unchanged`, Task 4
   `test_the_16_bit_step_counter_wraps_without_losing_steps`, and Task 12's vectors that start at
   2³² − 5000 ms.
2. **Late or uneven ticks** (a flash write, an interrupt, a slow pass). Durations come from
   `now_ms`, so a missed tick never stretches a window. A frame segment is timed from the tick
   that ended the one before it (Task 7 fix round 1, ruling F-R10), and a tick 2 ms or more
   after the one before it abandons the frame and replays it after a LOW and a fresh lead
   (Task 7 fix round 1b, ruling F-R11a), except in the tail, which it only lengthens (fix
   round 2, ruling F-R11c); and an attempt that may be unannounced, one in which any gap
   between ticks exceeds 103 ms or the first after a power-up or reset, never arms, but plays
   the frame again (fix round 2b, ruling F-R12a; fix round 3, ruling F-R14). Task 13's IWDG
   keeps every gap under 103 ms on the box (ruling F-R13b). Tests: Task 1
   `test_tick_measures_durations_from_now_ms_not_tick_count`, `tests/test_supervisor_abandon.py`,
   and Task 12's jittered vectors.
3. **Inputs chattering at the tick rate** (a bouncing float switch, a marginal DIP contact). The
   link is not flooded. Lines stay at least 50 ms apart, each carries the latest armed/vbat/revs/ovf
   state and, while disarmed, every reason seen since the previous line (F-R7), and seq stays
   contiguous. Test: Task 6 `test_chatter_at_tick_rate_is_coalesced_with_contiguous_seq`.
4. **Power-up in an awkward state** (POR or a held PRIME closing the gate, QUIET asserted, the
   overflow latch set, the button held, no battery reading yet).
   - No frame until the gate opens.
   - Air until the blank expires. *(Deferred with Task 3, 2026-12-05.)*
   - The battery is not OK until a full rested window.
   - The latch is counted once and cleared.
   - The button resets only after a full 2 s held from the first tick.

   Tests:
   - Task 2 `test_power_up_with_the_gate_closed_announces_only_after_it_opens`;
   - Task 3 `test_power_up_reads_air_until_the_blanking_time_has_passed` (deferred with
     Task 3);
   - Task 4 `test_a_latch_found_set_at_power_up_is_counted_and_cleared` and
     `test_a_button_held_at_power_up_resets_after_2_s_of_ticks`;
   - Task 5 `test_battery_is_not_ok_until_a_full_rested_window`.
5. **A flash erase requested during a frame.** The counter can cross a persist boundary
   mid-announcement. The erase waits until the frame ends, because a 20–40 ms erase stall would
   stretch a 20 ms config pulse past the decoder's 35 ms ceiling. Tests: Task 4
   `test_persist_is_never_requested_while_a_frame_is_playing`, and Task 15
   `test_the_platform_erases_flash_only_through_the_log`.

## Decisions and readings this plan makes

**§8 items, decided here (the spec leaves them to the builder):**
- **C module layout:** `firmware/core/` holds the policy, portable and hardware-free.
  `firmware/store/` holds the wear-levelled log, portable and host-tested.
  `firmware/platform/g030/` holds the target. `firmware/vendor/` holds CMSIS.
- **Test-vector format:** vectors are generated in-process by `tests/policy_vectors.py` from the
  Python model and its scenario registry, and fed straight to the C library; no vector file is
  committed. `python3 -m tests.policy_vectors --dump PATH` writes them as JSON Lines, one
  scenario per line, with inputs and outputs stored as change lists `[[tick_index, {field:
  value}], ...]`. The arming-policy projection of that dump is fingerprinted (Task 12) so that
  a policy change cannot ship without a generation bump.
- **Report field names and checksum.** One line:
  `JUICER seq=<u32> armed=<0|1> why=<none|names> vbat=<V.VV|none> packs=<V.VV|none>,<V.VV|none> revs=<u32> ovf=<u32> gen=<0-7> fw=<version> cfg=<text> *HH\r\n`.
  - **`packs=` (Step 9e, ruling R-L56 8; added after Task 6 was complete):** pack A's then pack
    B's fused-node voltage, each formatted as `vbat` is and filtered by the same rested 1 s
    window. Reporting only: battery-OK and ARM follow `vbat` (the ORed rail) alone (R-L56 9).
    An interface change: Task 17's note lists it (see Task 17).
  - `HH` is **CRC-8 (poly 0x07, init 0x00, no reflection, no final XOR)** over every byte before
    ` *`. Its known answer is `crc8(b"123456789") == 0xF4`.
  - `why` is the comma-joined subset of `air,float,battery,preset,gate,announcing`, in that order.
    On a disarmed line it names every reason that held on any tick since the previous line, not
    only those holding now (F-R7, Task 6 fix round 1), so a reason can appear up to 50 ms after it
    cleared. An armed line names none (F-R8).
  - `cfg` is `<N>rev,<air|noair>,<float|nofloat>`, or `bad:<steps>` for an illegal preset.
  - The longest line is at most 208 bytes (exactly 208 with `ovf=<n>,stuck` and both packs
    read, F-R5; 192 before Step 9e's 16-byte `packs=`); Task 15's `revs=<n>,unsaved` raises the
    limit to 256.
- **Heartbeat.** A line is sent at least every 1000 ms by the core's clock, and lines are at
  least 50 ms apart. A change inside the 50 ms coalesces into the next line, which carries every
  reason seen in between. The interface note
  tells hosts to treat 2500 ms of silence as unplugged or dead.
- **Switch and debounce.** 10 kΩ pull-up to `+3V3`, 100 nF to GND, pressed reads LOW. The firmware
  resets on 2000 ms of continuous press, once per press.
- **Flash wear-levelling.** The last two 2 KB pages of flash hold a log of 8-byte records. Each
  page's header record is written last, so a page torn during rollover is ignored. A record is
  appended every 100 revolutions, at a tube reset, and when a different build first boots.
- **Pins, isolator, connector, cable, and the STEP buffer:** chosen in Tasks 8–10, by the rules
  written there.

**Readings of the spec that a task depends on (flagged for Jake in the hand-off):**
- **R1. The "ARM-gate tap" reads `ARM_GATE_X` = `RUN_PERMIT AND PARK_N`, not `ARM`.**
  - `ARM = ARM_GATE_X AND ARM_SW` reads LOW whenever `ARM_SW` is LOW, so a tap on `ARM` cannot
    show whether the gate is open before the firmware arms.
  - The spec requires the firmware to "announce and assert `ARM_SW` only while the gate is
    open", and to see a closure mid-frame. Only the gate's hardware half shows either.
  - So `armed` is reported as `gate open AND ARM_SW asserted`.
  - If Jake wants `ARM` itself read too, Task 9 adds a fourth channel and Task 6's `armed` reads
    it directly; nothing else changes.
- **R2. "Aborts and re-announces if the gate closes mid-frame" aborts the arming attempt, never
  the frame on the line.**
  - A frame cut short decodes as a confident **wrong configuration** on the current decoder. In
    a scratch run, a 2 rev / no-air / float frame cut after its preamble, held HIGH, then
    followed by the next frame, decoded as **3 rev, air fitted, float not fitted**. A cut
    followed by a terminator decodes wrong flags too.
  - So the frame always completes. A closure seen at any tick of it cancels the pending arm, and
    the box re-announces when the gate opens. Task 2 pins the hazard in a test.
  - **A reset mid-frame makes the same shape,** and no firmware rule can prevent that. So Task 7
    also makes the decoder reject any announcement of more than 4 fields. That turns every such
    merge into a Fault. It is a plan decision, stated in Task 7 with its cost.
- **R3. "Into the flash log" means the on-chip wear-levelled log.** It records the firmware
  identity (semver and git hash) when a different build first boots. The image also carries
  the version at a fixed symbol, which the flash script reads back.
- **R4. Direct register access, not LL.** The platform touches eight peripherals in simple
  ways. LL would add a third vendored package (BSD-3) for none of them, so the vendored set
  stays the two Apache-2.0 CMSIS packages.
- **R5. OpenOCD, not `st-flash`.** Its `program <elf> verify` erases only the sectors the ELF
  covers, it dumps memory for the readback checks, and the project uses one tool. Neither tool
  is installed on this dws yet (checked 2026-11-07); Task 16 installs it.
- **R6. A 1 ms tick replaces the 50 ms pass, and every duration is measured from `now_ms`.**
  This is what lets the gate be sampled during a frame and the heartbeat continue through one.
- **R7. The generation field carries generation + 1 pulses (1–8).** A zero-pulse field cannot
  exist on the line; the flags field already uses the same +1.
- **R8. The always-on rail for ABD_OUT's pull-up is `+5V`, not `+3V3`.** Through `down_shift()`'s
  0.5875 ratio, a 3.3 V pull-up lands near 1.94 V at the MCU, under its 2.42 V V_IH, and an
  absent sensor would read liquid. *(The move itself is deferred with the ABD05, 2026-12-05;
  this reading stands for when it is taken up.)*
- **R9. The status link's isolator and connector go on the sensors sheet,** beside the MCU, so
  no contract net is added for it. The connector's shell goes on `CHASSIS`, as the BNC shells do.

## File structure

| Path | Responsibility |
|---|---|
| `wl_juicer/supervisor.py` | Policy oracle: level meanings, arming, announcement, the 1 ms tick and its monitors |
| `wl_juicer/status_link.py` | The status line's codec: format, parse, CRC-8. The reference wl-xcon reads |
| `wl_juicer/witness.py` | Decoder: gains the generation field (Task 7) |
| `tests/supervisor_board.py` | Board model (mux, inverters, gate, QUIET, STEP, doses) and the scenario registry |
| `tests/policy_vectors.py`, `tests/ccore.py` | Vector generation from the Python; ctypes binding and build of the C core |
| `firmware/core/*.c,*.h` | The policy core in portable C, a mirror of `supervisor.py` |
| `firmware/core/policy_generations.json` | Policy generation → fingerprint of the arming policy |
| `firmware/store/counter_log.c,h` | The wear-levelled log, over an abstract flash interface |
| `firmware/platform/g030/` | Startup, linker script, clock, time base, IWDG, pins, DIP read, STEP timer, ADC, UART, flash |
| `firmware/vendor/` | CMSIS-Core (Arm) and cmsis_device_g0 (ST), with licences and a sha256 manifest |
| `firmware/Makefile` | `host` (shared library), `target` (ELF), `size`, `clean` |
| `firmware/tools/flash.py`, `firmware/tools/counter_log.py` | The guarded flash command; a Python reader of the log region |
| `firmware/README.md` | Build, test, flash, wiring, plain-error table |
| `hardware/mcu/stm32g030c8_pins.json` | Pad → port pin → alternate functions, transcribed from DS12991 (Task 8) |
| `docs/wl-xcon-interface-note.md` | The status link's contract, handed to wl-xcon |

---

## Track F-1: the Python policy, the oracle the C must match

### Task 1: The 1 ms tick, behaviour-preserving **[agent]**

**Files:**
- Modify: `wl_juicer/supervisor.py`. Add the tick, and repoint the module docstring's
  MicroPython caveat at `firmware/core/`.
- Create: `tests/supervisor_board.py`, `tests/test_supervisor_tick.py`
- Modify: `tests/test_supervisor.py`. Every `firmware`-fixture test moves to the board model;
  the pass-level `loop_step` tests are unchanged.
- Delete: `firmware/main.py`
- Modify: `firmware/README.md`, one line: `main.py` is removed and the C firmware replaces it
  (the full rewrite is Task 16).

**Interfaces:**
- Consumes: `loop_step`, `LoopState`, `config_frame`, `ArmInputs`, `preset_from_serial`,
  `cfg_pulse_mcu_level`, `arm_sw_mcu_level`, all unchanged.
- Produces in `wl_juicer/supervisor.py`:
  - `elapsed_ms(now_ms: int, since_ms: int) -> int`, which is `(now_ms - since_ms) & 0xFFFF_FFFF`.
    Every duration in the core is measured with it, and nothing counts ticks.
  - `preset_from_samples(samples: int) -> int`, where sample k is bit k of a uint16. It equals
    `preset_from_serial` of the unpacked list.
  - `BuildInfo(policy_generation: int, fw_version: str)`, frozen.
  - `RawInputs`, frozen, all ints: `abd_out, float_sw, bypass, preset_samples, battery_ok`.
    `battery_ok` is an interim bool until Task 5 replaces it.
  - `TickOutputs(arm_sw_mcu: int, cfg_pulse_mcu: int)`, frozen.
  - `FramePlayer(segments: tuple[tuple[int, int], ...], start_ms: int, then: tuple, gate_closed_seen: bool = False)`.
  - `SupervisorState(loop: LoopState, player: FramePlayer | None, arm_sw: bool, cfg_net: int)`,
    frozen, with `SupervisorState.at_power_up(now_ms: int) -> SupervisorState`.
  - `supervisor_tick(s: SupervisorState, raw: RawInputs, now_ms: int, build: BuildInfo) -> tuple[SupervisorState, TickOutputs]`.
- Produces in `tests/supervisor_board.py`:
  - `BoardModel(script, *, start_ms=0, tick_ms=1, build=BuildInfo(0, "0.0.0-test"))`, with
    `.env`, `.t`, `.run(until_ms)`, `.tr` (witness `Transition`s), `.arm_net`, `.state` (the
    latest `SupervisorState`), `.events(decode_config)` and `.reset_mcu()`.
  - `.arm_writes: list[tuple[int, int]]`, holding every change of the ARM_SW MCU level as
    `(ms, level)`.
  - `.at(t_ms: float, **env_changes)`, which schedules an environment change at any time,
    including between ticks. Witness transitions are recorded at the exact time.
  - `cascade_read(word) -> list[int]`, moved here from `test_supervisor.py`.
  - `pack_samples(bits) -> int`.
  - `SCENARIOS: dict[str, Callable[[], BoardModel]]`, filled by a decorator `scenario(name)`.
- Later tasks add fields to `RawInputs`, `TickOutputs` and `SupervisorState`, and parameters to
  `at_power_up`. Each says so in its own Interfaces block.

**Approach.**
- **The board model** reproduces the old Rig's electrical model. It has the DIP cascade, ONE
  inverter on `CFG_PULSE`, a non-inverting `ARM_SW`, and `WITNESS = (ARM_SW AND gate) ?
  DOSE_PULSE : CFG_PULSE`, with `DOSE_PULSE` idling LOW. It calls `supervisor_tick` every
  `tick_ms`.
- **The tick does this, in order:**
  1. Raw levels become `ArmInputs` through the existing level-meaning functions.
  2. If a frame is playing, output the level of the segment that contains
     `elapsed_ms(now, start_ms)`.
  3. On the first tick at or after the frame's end, run its deferred actions, then fall
     through to step 4.
  4. Otherwise call `loop_step` and execute its actions:
     - `arm` sets `ARM_SW`;
     - `cfg_idle` sets the CFG net HIGH;
     - `emit` starts a `FramePlayer` at `now`, deferring the actions after it.
- **`loop_step` is unchanged.** Its old "next pass after the frame" is now "the first tick
  after the frame".
- **Each ported Rig scenario** becomes a named function in `SCENARIOS`, so Task 12 can turn every
  one into a vector. The `test_supervisor.py` test that ran it now calls it from the registry.

- [x] **Step 1: Write the failing tick tests** in `tests/test_supervisor_tick.py`

`cfg`, `kinds_of`, `DEC`, `DEC_MAX`, `OWN_1KHZ` and `GOOD` are the existing helpers in
`tests/test_supervisor.py`. Any other lower-case name in an assertion, in this task or a later
one, is a helper local to that test file.

```python
def test_tick_plays_the_frame_segment_by_segment_from_now_ms():
    # good inputs from t=0; record the CFG net every ms until the frame ends
    assert cfg_net_by_ms == [lvl for lvl, d in config_frame(cfg(1)) for _ in range(int(d))]

def test_arm_rises_on_the_first_tick_after_the_terminator_and_never_during_the_frame():
    frame_ms = sum(int(d) for _, d in config_frame(cfg(1)))
    assert next(t for t, lvl in board.arm_writes if lvl == 1) == frame_ms

def test_tick_measures_durations_from_now_ms_not_tick_count():          # Review Focus 2
    # ticks at seeded-random spacing of 1-3 ms
    assert all(0 <= seen - edge < 3 for edge, seen in boundaries)

def test_a_frame_across_the_uint32_ms_wrap_plays_unchanged():          # Review Focus 1
    assert levels(start_ms=2**32 - 1000) == levels(start_ms=0)

def test_a_reset_mid_terminator_leaves_the_line_at_disarmed_idle_and_reannounces():
    # 50 ms into the 100 ms terminator: board.reset_mcu() floats the outputs (the board's pulls
    # give ARM_SW 0 and CFG net 1), and the state becomes at_power_up
    assert witness_level_at(board, reset_ms + 1) == 1
    assert kinds_of(board.events(DEC_MAX)) == [
        "Fault", "ConfigAnnouncement", "Fault", "ConfigAnnouncement"]
    assert volume_ul(board.events(DEC_MAX), DEC_MAX) == 0.0
```

- [x] **Step 2: Run, and see them fail**

Run: `python3 -m pytest tests/test_supervisor_tick.py -q`
Expected: FAIL, `ImportError: cannot import name 'supervisor_tick'`.

- [x] **Step 3: Implement** the Interfaces above in `wl_juicer/supervisor.py` and
  `tests/supervisor_board.py`.

- [x] **Step 4: Port every Rig test in `tests/test_supervisor.py` to the board model**
  - Keep each name and each assertion. Move scripts keyed to `rig.iteration` onto times that
    preserve each scenario's intent (for example, the reservoir drops after the first arm and
    recovers before the run ends).
  - The ported tests: `test_power_up_into_a_good_state_announces_before_it_arms`,
    `test_disarm_then_rearm_announces_again`,
    `test_a_change_while_disarmed_and_the_rearm_are_both_announced`,
    `test_the_announcement_reflects_the_bypass_link_and_the_dip`,
    `test_a_default_board_with_air_never_arms_and_never_forges_a_dose`,
    `test_a_revolution_reduction_while_armed_forges_no_dose_under_the_old_snapshot`,
    `test_a_reduction_while_disarmed_then_a_prompt_rearm_forges_no_dose`,
    `test_air_appearing_during_the_frame_means_arm_never_rises`,
    `test_a_gate_held_closed_longer_than_t_fault_reads_as_a_fault_not_a_dose`, and the three
    N-2 tests with the `gate_rising_after_arm` helper.
  - `test_no_battery_threshold_means_it_never_arms` becomes
    `test_a_battery_not_ok_means_it_never_arms`.
  - The N-2 tests keep today's outcomes, ShortHigh and the strict xfail, because this task
    changes no policy.
    - The old helper's HIGH lasted `delay_ms` + one 50 ms pass, and the tick has no 50 ms pass.
      So measure the delay from the arm write itself, and set each delay so the HIGH has the
      width the test asserts. Those widths, 50 ms and 200 ms, stay exactly as they are.
  - **Delete** `test_arm_is_withdrawn_when_the_loop_raises` and
    `test_an_exception_mid_terminator_leaves_arm_low_and_the_line_at_disarmed_idle`. They tested
    `main.py`'s `finally`, which does not survive. Their property now rests on three things:
    - the board's pulls, pinned by Task 8's netlist test;
    - `test_a_reset_mid_terminator_...` above;
    - the IWDG bench row (Task 13).

- [x] **Step 5: Run the supervisor and witness tests**

Run: `python3 -m pytest tests/test_supervisor.py tests/test_supervisor_tick.py tests/test_witness.py -q -n auto`
Expected: all pass; `test_a_gate_rising_after_the_minimum_but_within_t_fault_forges_no_dose`
still XFAIL (2 cases).

- [x] **Step 6: Commit**

```bash
git add wl_juicer/supervisor.py tests/supervisor_board.py tests/test_supervisor_tick.py tests/test_supervisor.py firmware/README.md
git rm firmware/main.py
git commit -m "supervisor: a 1 ms tick that plays the frame from now_ms; Rig ported to a board model; main.py retired"
```

**Done (Task 1).** `supervisor_tick` and its types are in `supervisor.py`. `tests/supervisor_board.py`
holds `BoardModel`, `cascade_read`, `pack_samples`, `frame_ms` and 12 `SCENARIOS`, and
`firmware/main.py` is gone.

- **Ported tests.** Every ported test keeps its name and assertions. The two `finally` tests are
  deleted, and the battery test is renamed.
- **Checked against the old firmware.** Run through `main.py` at f0b3bb2, all 12 scenarios decode
  to the same events, announcements, volumes and ARM outcomes.
- **Only latency moved.** A terminator before a refused or gate-held arm is 100 ms, not 150. The
  HIGH from a disarm to the next frame's first pulse is 1450/1451 ms, not 1500, which still clears
  DEC_MAX's 1400 ms T_fault by `CONFIG_LEAD_MARGIN_MS`.
- **Reading.** `cfg(1)` is no-air, so the tick tests fit the bypass link.
- **Added.**
  - `BoardModel.ticks`, the per-tick log Task 12's vectors need.
  - `RawInputs` refuses non-int or out-of-range levels.

Default suite: 1152 passed, 2 xfailed.

---

### Task 2: The ARM-gate input: announce and arm only while the gate is open (closes N-2) **[agent]**

**Files:**
- Modify: `wl_juicer/supervisor.py`
- Modify: `tests/supervisor_board.py` (the gate is driven by the scenario, as PRIME/PURGE/park/POR do)
- Create: `tests/test_supervisor_gate.py`
- Modify: `tests/test_supervisor.py` (`OTHER_REFUSALS`, the unknown-input test, the N-2 tests)

**Interfaces:**
- Consumes: Task 1's `supervisor_tick`, `FramePlayer`, `RawInputs`, `BoardModel`.
- Produces:
  - `ArmInputs.gate_open: bool` replaces `priming_or_purging`, which never had an MCU input. It
    is `True` when `ARM_GATE_X` (`RUN_PERMIT AND PARK_N`) is HIGH (R1).
  - `gate_open_from_level(level: int) -> bool`, which is `level == 1`. This states the requirement
    Task 9 builds: a non-inverting tap, reading LOW (closed) when its source is unpowered or
    broken.
  - `RawInputs.gate: int`.
  - `arm_inputs_from_levels(abd_out, bypass, float_sw, preset_steps, battery_ok, gate)`. The
    `vbat_adc_mv`, `min_vbat_mv` and `priming_or_purging` parameters go. `battery_ok` is passed
    in, from `RawInputs.battery_ok` now and from Task 5's monitor later, and `abd_out` is the
    effective level after Task 3's hold. `battery_ok_from_adc` stays, unused, until Task 5
    deletes it.

**Policy:**
- `should_arm` refuses while `not gate_open`.
- `loop_step`'s disarmed-change announcement also requires `gate_open`.
- **In the tick:**
  - `FramePlayer.gate_closed_seen` latches if any tick of the frame reads the gate closed.
  - At the frame's end, a latched closure cancels a pending arm. CFG goes to idle HIGH and
    `pending_arm` clears.
  - The box then re-announces on the next rising edge of `should_arm`, which needs the gate
    open (R2).
  - A closure while armed makes `should_arm` false, so `loop_step` withdraws `ARM_SW` on that
    tick.

- [x] **Step 1: Write the failing tests** in `tests/test_supervisor_gate.py`

```python
def test_should_arm_refuses_while_the_gate_is_closed():
    assert should_arm(replace(GOOD, gate_open=False)) is False
    assert should_arm(replace(GOOD, gate_open=False, air_sensor_bypassed=True)) is False

def test_nothing_is_announced_while_the_gate_is_closed():
    # gate closed, every other input good; then a DIP change while disarmed
    assert board.tr == [Transition(0.0, 1)]

def test_power_up_with_the_gate_closed_announces_only_after_it_opens():   # Review Focus 4
    assert first_pulse_ms >= open_ms + CONFIG_LEAD_MS

def test_a_gate_closing_mid_frame_completes_the_frame_then_refuses_and_reannounces():
    ev = board.events(OWN_1KHZ)
    assert kinds_of(ev) == ["Fault", "ConfigAnnouncement", "Fault", "ConfigAnnouncement"]
    assert volume_ul(ev, OWN_1KHZ) == 0.0 and board.arm_net == 1

@pytest.mark.parametrize("closed_ms", [1, 10, 50, 103, 200, 297, 400, 999, 1500])
@pytest.mark.parametrize("dec", [DEC_MAX, DEC, OWN_1KHZ])
def test_a_gate_closing_while_armed_withdraws_arm_sw_and_reannounces_before_rearming(closed_ms, dec):
    t, lvl = next((t, l) for t, l in board.arm_writes if t >= close_ms)
    assert lvl == 0 and t - close_ms <= 1                              # withdrawn within a tick
    assert not [e for e in board.events(dec) if isinstance(e, Dose)]
    assert volume_ul(board.events(dec), dec) == 0.0

def test_a_frame_cut_short_and_followed_by_the_next_decodes_a_wrong_configuration():
    """Why R2 never truncates a frame on the line. cfg(2, air=False, flt=True), cut after its
    preamble, 5 ms HIGH, then the whole next frame. Task 7 rewrites this test when its field-count
    rule turns the same shape into a Fault."""
    ann = [e for e in events if isinstance(e, ConfigAnnouncement)][0]
    assert (ann.revolutions_per_dose, ann.air_sensor_fitted, ann.float_switch_fitted) == (3, True, False)
```

- [x] **Step 2: Rewrite the N-2 tests in `tests/test_supervisor.py`**
  - **`test_a_gate_rising_after_the_minimum_but_within_t_fault_forges_no_dose`:** remove its
    `xfail(strict=True)`. Its new shape is the race: the gate closes 0.5 ms after the tick that
    asserts `ARM_SW`, then opens again after delays of 0, 50, 103, 150, 297, 400 and 999 ms.
    Across DEC and own-1kHz, assert volume first, then no Dose, then that the box re-announced
    and ended armed. **This is N-2's strict xfail turning into a passing test.**
  - **`test_n2_gate_high_under_a_four_revolution_snapshot_is_a_short_high`** (renamed in Task 2 fix round 1 to `test_n2_race_closed_200_ms_under_a_four_revolution_snapshot_faults_and_reannounces`) and
    **`test_a_gate_rising_within_the_minimum_after_arm_is_refused_under_any_snapshot`:** their
    old shape cannot occur any more. The helper opened the gate only after an arm write, and the
    firmware now never writes one into a closed gate.
    - Rewrite both on the race shape above, with the gate reopening 200 ms and 50 ms after it
      closed. Keep their history in the docstrings.
    - Assert the new outcome: Fault then ConfigAnnouncement, no ShortHigh, 0 µL.
    - Delete the `gate_rising_after_arm` helper once nothing uses it.
  - **`OTHER_REFUSALS`:** `"priming_or_purging"` becomes `"gate_closed": dict(gate_open=False)`.
  - **`test_an_unknown_input_never_arms`:** its field list swaps `priming_or_purging` for
    `gate_open`.
  - **`test_battery_with_no_threshold_or_no_reading_is_not_ok`:** its battery cases move to
    Task 5. Delete it here, with a one-line pointer.

- [x] **Step 3: Run, and see them fail**

Run: `python3 -m pytest tests/test_supervisor_gate.py tests/test_supervisor.py -q -n auto`
Expected: FAIL. `ArmInputs` has no `gate_open`, and the rewritten N-2 cases count a Dose.

- [x] **Step 4: Implement** the policy above.

- [x] **Step 5: Run the same command.** Expected: all pass. **No XFAIL remains in
  `tests/test_supervisor.py`.**

- [x] **Step 6: Commit**

```bash
git add wl_juicer/supervisor.py tests/supervisor_board.py tests/test_supervisor_gate.py tests/test_supervisor.py
git commit -m "supervisor: announce and arm only while the ARM gate is open; a closure cancels the arm and re-announces (N-2 closed in the model)"
```

**Done (Task 2).** `ArmInputs.gate_open`, `gate_open_from_level`, `RawInputs.gate` and the new
`arm_inputs_from_levels` are in `supervisor.py`; `should_arm`, the disarmed-change announcement
and the tick follow the policy above. `tests/test_supervisor_gate.py` holds the brief's tests and
four more; `SCENARIOS` goes from 12 to 20 (10 added, 2 removed), and Task 1's sweeps pass on
every one.

- **N-2 closed in the model.** Its strict xfail is now a passing test on the race shape (the gate
  closes 0.5 ms after the arm tick): 14 cases, no Dose and 0 µL in each, each re-announced and
  re-armed. With the interfaces in and no policy, 7 of those cases forged 50 µL.
- **N-2's two other tests** run the race at 50 and 200 ms: Fault, then a re-announcement, no
  ShortHigh. `gate_rising_after_arm` and its two scenarios are gone.
- **Reading.** The sweep's "reopens after 0 ms" is taken from the first tick that reads the gate
  closed, so its closure is `delay + 1` ms; a 0 ms closure from the close is not a closure.
- **Mutations.** Seven, all caught: the gate ignored by `should_arm` or by the disarmed-change
  path, the latch never set or never read, the cancel without `cfg_idle`, the tap inverted, and
  the cancel skipping the same-tick re-announcement.

---

### Task 3: The QUIET hold and blanking **[DEFERRED with the ABD05, 2026-12-05]**

> **DEFERRED (Jake, 2026-12-05), with the air sensor.** The first boards ship without the
> ABD05, with the bypass link set, so the supervisor ignores `ABD_OUT` and nothing on them needs
> a held or blanked air reading (parent §6.2, §6.4). The body below is kept unchanged for the
> day a sensor is fitted. **This task becomes parent §6.4's precondition (a):** the `QUIET` tap
> (Task 9's deferred third channel) and the rule that the firmware never decides ARM from
> `ABD_OUT` while `QUIET` is high. Two things to settle when it is taken up:
> - **`ABD_STARTUP_BLANK_MS = 1000` is too short.** SONOTEC's Operating Manual Rev 2.1, found
>   after this task was written, gives a start-up of about 1.5 s, during which ABD-OUT changes
>   level several times, and a boot-mode window on ABD-IN for about the first 1 s after every
>   power-on (`.superpowers/sdd/2026-09-12-wl-juicer/research-abd05-74hc74.md` §1(b)). Use at
>   least 2 s, or power the sensor continuously (parent §6.4, preconditions (d) and (e)).
> - **What moves to Task 4 meanwhile.** Task 4 consumed this task's tick and
>   `BoardModel.request_dose`. With this task deferred, Task 4 consumes Task 2's tick and adds
>   `request_dose` itself, without the hold: it raises `DOSE_PULSE` for 200N ms and asserts
>   `QUIET` from the dose's start to 50 ms after its end, and boards that dose set the bypass
>   link, as the first build does. The board model's `RawInputs` gains no `quiet` field, and
>   `SupervisorState` no `air`.

**Files:**
- Modify: `wl_juicer/supervisor.py`, `tests/supervisor_board.py`
- Create: `tests/test_supervisor_quiet.py`

**Interfaces:**
- Consumes: Task 2's tick.
- Produces:
  - `ABD_STARTUP_BLANK_MS = 1000`. This is the plan's conservative value; the parent §12 row
    Task 9 adds measures the real one.
  - `quiet_asserted_from_level(level: int) -> bool`, which is `level == 1`. `QUIET` is
    `OR(QUIET_PARTIAL, QUIET_SW)`, HIGH = sensor unpowered (`gen_juicer_sequencer.py`
    `_place_control_logic`). Task 9 builds the tap non-inverting, and a broken one reads LOW.
  - `AirHold(held_high: bool, blank_until_ms: int, quiet_was: bool)`, with
    `AirHold.at_power_up(now_ms) -> AirHold`. That is held air, blanked until
    `now + ABD_STARTUP_BLANK_MS`.
  - `air_hold_step(h: AirHold, abd_out_high_raw: bool, quiet_asserted: bool, now_ms: int) -> tuple[AirHold, bool]`.
    It returns the effective `abd_out_high` that the tick passes into `ArmInputs`.
  - `RawInputs.quiet: int`, and `SupervisorState.air: AirHold`.
  - `BoardModel.request_dose(at_ms, revolutions)`. If ARM is high then, the model raises
    `DOSE_PULSE` for 200N ms, asserts QUIET from the dose's start to 50 ms after it ends, and
    reads the sensor's raw output as air while it is unpowered, as an always-on pull-up makes it
    (R8).

**Rules:**
- While QUIET is asserted, return the held value.
- When QUIET releases, set `blank_until = now + ABD_STARTUP_BLANK_MS`.
- Before `blank_until`, return the held value.
- After it, `held = raw` and return it.
- A QUIET re-assertion during the blank holds, and its release restarts the blank.
- **Task 4 review 1, H-6:** build on `BoardModel.request_dose` as Task 4 fix round 1 left it.
  On the board a paused dose keeps QUIET (DOSE_ACTIVE) asserted, which the air hold must see.
- **Task 6 review 1:** start from the board model's OR of the dose windows for QUIET. On the
  real board the 50 ms guard and the 50 ms rate gap are both RC-timed, so at 4/s ABD_OUT may
  read air (blip H) for about 1 ms between doses. The air hold must cover it.

- [ ] **Step 1: Write the failing tests**

```python
def test_quiet_holds_the_last_trusted_reading():
    assert effective(raw_air=True, during_quiet=True, held_before=False) is False
def test_air_before_quiet_stays_air_through_it():
    assert effective(raw_air=False, during_quiet=True, held_before=True) is True
def test_after_quiet_releases_the_sensor_is_ignored_for_the_blanking_time():
    assert eff_at(release + 999) is False and eff_at(release + 1000) is True   # raw air throughout
def test_a_quiet_reasserted_during_the_blank_holds_and_restarts_it():
    assert eff_at(second_release + 999) is False and eff_at(second_release + 1000) is True
def test_power_up_reads_air_until_the_blanking_time_has_passed():         # Review Focus 4
    assert eff_at(999) is True and eff_at(1000) is False                     # raw liquid from t=0
def test_doses_do_not_withdraw_arm_while_the_unpowered_sensor_reads_air():
    # armed at armed_ms; 20 doses at 4/s; raw air during each QUIET window
    assert all(lvl == 1 for t, lvl in board.arm_writes if t >= armed_ms)
    assert volume_ul(ev, OWN_1KHZ) == 20 * 50.0
def test_air_after_the_blank_withdraws_arm():
    # raw air persists after the last dose's QUIET releases at release_ms
    assert next(t for t, lvl in board.arm_writes if lvl == 0) == release_ms + ABD_STARTUP_BLANK_MS
```

- [ ] **Step 2: Run, and see them fail.**
  `python3 -m pytest tests/test_supervisor_quiet.py -q`. Expected: ImportError on `AirHold`.
- [ ] **Step 3: Implement**, and wire `air_hold_step` into the tick ahead of `ArmInputs`.
- [ ] **Step 4: Run** `python3 -m pytest tests/test_supervisor_quiet.py tests/test_supervisor*.py -q -n auto`.
  Expected: all pass.
- [ ] **Step 5: Commit** with `-m "supervisor: hold the air reading through QUIET and blank the sensor's start-up"`.

---

### Task 4: The two counters: overflow, and revolutions from STEP **[agent]**

**Files:**
- Modify: `wl_juicer/supervisor.py` (remove `RevolutionCounter`), `tests/supervisor_board.py`
- Create: `tests/test_supervisor_counters.py`

**Interfaces:**
- Consumes: Task 3's tick and `BoardModel.request_dose`. *(2026-12-05: Task 3 is deferred, so
  this task consumes Task 2's tick and adds `request_dose` itself, as Task 3's deferral note
  describes: no air hold, and the dosing boards set the bypass link.)*
- Produces, for the overflow:
  - `queue_overflow_from_level(level: int) -> bool`, which is `level == 1`. The latch output
    `QUEUE_OVERFLOW = NAND(OVERFLOW_EVENT_N, QUEUE_OVERFLOW_BAR)` is HIGH when set
    (`gen_juicer_sequencer.py` `_place_queue_guard`), down-shifted non-inverting to PB13.
  - `overflow_clr_mcu_level(clear: bool) -> int`, which is `1 if clear else 0`, through ONE
    inverter to the active-low `QUEUE_OVERFLOW_CLR_N`.
  - `OVERFLOW_CLR_MS = 5`.
  - `OverflowMonitor(count: int, prev_latched: bool, clr_until_ms: int | None)`, and
    `overflow_step(o, latched: bool, now_ms: int) -> tuple[OverflowMonitor, bool]`, whose second
    value is "assert the clear".
- Produces, for the revolutions:
  - `tube_reset_pressed_from_level(level: int) -> bool`, which is `level == 0`. Task 10 builds
    a pull-up with the switch to GND.
  - `TUBE_RESET_HOLD_MS = 2000` and `REVS_PERSIST_EVERY = 100`.
  - `RevolutionMonitor(steps: int, hw_last: int, last_step_ms: int | None, press_since_ms: int | None, reset_done: bool, saved_revs: int)`
    with `.revs` = `steps // STEPS_PER_REVOLUTION`.
  - `revolution_step(r, step_count_hw: int, reset_pressed: bool, now_ms: int) -> RevolutionMonitor`.
    The delta is `(step_count_hw - hw_last) & 0xFFFF`.
- Produces in the tick and board model:
  - `RawInputs` gains `step_count`, `tube_button` and `queue_overflow`.
  - `TickOutputs` gains `overflow_clr_mcu: int` and `persist_revs: int | None`.
  - `SupervisorState` gains `overflow: OverflowMonitor` and `revs: RevolutionMonitor`;
    `SupervisorState.at_power_up(now_ms, stored_revs: int = 0)`.
  - `BoardModel.persists: list[tuple[int, int]]`, holding every requested persist as
    `(ms, revs)`.
  - The board model counts 200N STEP edges per dose, and 1000 a second while a scripted
    PRIME or PURGE holds the gate closed.
- `STEPS_PER_REVOLUTION` is the commanded full-step count, which is what `STEP` carries, so
  the constant's warning about encoder counts does not apply. The docstring says so.

**Rules:**
- **Overflow.** Count each low-to-high change of the latch. Assert the clear for
  `OVERFLOW_CLR_MS` after each one. A latch found set on the first tick counts as a change.
  Never withhold ARM.
- **Tube reset.** Reset once per press, after `TUBE_RESET_HOLD_MS` of continuous press measured
  from the first pressed tick; a release restarts the hold. A reset sets `steps = 0` and
  requests a persist.
- **Persist.** Request a persist when `revs - saved_revs >= REVS_PERSIST_EVERY` or after a reset.
  **Never request one while a frame is playing**; a due persist waits for the frame's end.

- [x] **Step 1: Write the failing tests**

```python
def test_overflow_is_counted_once_per_latch_and_cleared():
    assert counts == [1, 2] and clr_ms == [5, 5]
def test_overflow_never_withholds_arm():
    assert all(lvl == 1 for t, lvl in board.arm_writes if t >= armed_ms)
    assert board.state.overflow.count == 3
def test_a_latch_found_set_at_power_up_is_counted_and_cleared():        # Review Focus 4
    assert mon.count == 1 and clear_on_first_tick is True
def test_a_stuck_latch_is_counted_once():
    assert mon.count == 1   # latch never clears for 10 s
def test_revolutions_are_commanded_steps_over_200_including_purge():
    assert board.state.revs.revs == 20 * 1 + 50   # 20 one-rev doses + 10 s of PURGE at 1 kHz
def test_the_16_bit_step_counter_wraps_without_losing_steps():          # Review Focus 1
    assert mon.steps == 70_000              # hw counter started at 65_000
def test_holding_the_button_2_s_resets_once():
    assert revs_at(press + 1999) == 37 and revs_at(press + 2000) == 0 and resets_in_10_s == 1
def test_a_bouncing_press_does_not_reset():
    assert resets == 0                       # 1500 ms, 1 ms release, 1500 ms
def test_a_button_held_at_power_up_resets_after_2_s_of_ticks():         # Review Focus 4
    assert reset_ms == 2000
def test_the_count_resumes_from_the_stored_value():
    assert at_power_up(0, stored_revs=12_873).revs.revs == 12_873
def test_persist_is_requested_every_100_revs_and_at_a_reset():
    assert [revs for _, revs in board.persists] == [100, 200, 0]
def test_persist_is_never_requested_while_a_frame_is_playing():         # Review Focus 5
    assert all(not playing_at(t) for t, _ in board.persists) and board.persists
```

- [x] **Step 2: Run, and see them fail.** `python3 -m pytest tests/test_supervisor_counters.py -q`
- [x] **Step 3: Implement**, wiring both monitors into the tick. Delete `RevolutionCounter`.
  Grep shows only `firmware/main.py` used it, and Task 1 deleted that.
- [x] **Step 4: Run** `python3 -m pytest tests/test_supervisor*.py -q -n auto`. Expected: all pass.
- [x] **Step 5: Commit** with `-m "supervisor: count and clear queue overflows; revolutions from STEP/200 with a 2 s tube reset; persist outside frames"`.

**Done (Task 4).** The overflow monitor, the revolution counter and the persist rule are in
`supervisor.py`, with the brief's names; `RevolutionCounter` is deleted. The tick steps both
counters on every tick, frame or not, after the arming policy. `BoardModel` gains
`request_dose` (no air hold; QUIET is modelled as `board.quiet`, which no MCU input reads),
`prime_or_purge`, `overflow_at`, the latch with its one-inverter clear, a 16-bit STEP timer that
restarts with the MCU, `persists`, and a flash count that `reset_mcu()` resumes from
(`McuReset` gains `stored_revs`). `tests/test_supervisor_counters.py` holds the brief's 12 tests
and more. `SCENARIOS` goes from 22 to 29; the seven new ones are on the bypass board, and Tasks
1-2's sweeps pass on all 29.
- **Overflow never changes ARM, shown on every scenario:** each is replayed with the latch
  never set, always set, set every other tick and at random, and every tick's ARM_SW, CFG and
  persist match the log.
- **Reading.** "Persist after a reset" is `revs < saved_revs`, which needs no extra field: a reset
  that leaves the count where the log already has it (0) writes nothing.
- **Reading.** "While a frame is playing" includes the tick that starts one, since the write
  follows that tick. A due persist carries the count at the tick it is written.
- **The 103 ms bound holds.** At most one persist per tick; due points are 20 s apart at 1 kHz
  or once per 2 s press, and a deferral collapses them into one. Each is one append, at most
  one page erase (Task 15), under the bound.
- **Mutations.** 21, all caught, among them overflow withholding ARM (always, or only during
  the clear), the hold one ms long or short, and STEP/200 rounded to nearest or up.
- **Fix round 1 (review 1): the board model now follows the sequencer sheet.**
  - `request_dose` refuses what the board would queue: a request while ARM is LOW, during a
    dose, or inside the 50 ms rate gap. It also refuses ARM falling during a dose, which the
    board pauses; the witness line's shape when the dose resumes is unresolved.
  - STEP runs on one clock. Overlapping holds merge into one run, and PRIME/PURGE end with
    the index park, gate closed.
  - `a_100_rev_boundary_crossed_during_a_frame` is replaced by a PURGE during the frame:
    crossing at 20 600, persist at 24 640 carrying 104.
  - `tube_button_held_through_a_purge` pins the reset's timing and its discarded step.
  - Every scenario decodes exactly the volume the board delivered. 28 mutations caught; 2 are
    equivalent.

Default suite: 1513 passed.

---

### Task 5: The battery: VREFINT-calibrated, rested, 1 s filter, 6.70/6.90 V **[agent]**

> **Ruling F-R17 (owner, 2026-12-06), from Task 8 Step 6:** the thresholds are now
> `VBAT_OFF_MV = 6700` and `VBAT_ON_MV = 6900` (6550 and 6750 when this task was built), with no
> hardware change. The measurement's own error did not fit in the 15 mV that 6.55 V left. The
> text below is updated to the new values; the test names and expectations that moved carry a
> `CHANGED (F-R17)` note, and the commit message in Step 6 is the one this task was committed with.

**Files:**
- Modify: `wl_juicer/supervisor.py` (remove `battery_ok_from_adc`), `tests/supervisor_board.py`
- Create: `tests/test_supervisor_battery.py`
- Modify: `tests/test_supervisor.py`. `test_a_battery_not_ok_means_it_never_arms` moves to the
  ADC-based board model, as `test_a_board_with_no_rested_battery_reading_never_arms`.

**Interfaces:**
- Consumes: Task 4's `RevolutionMonitor.last_step_ms`.
- Produces the constants `VBAT_OFF_MV = 6700`, `VBAT_ON_MV = 6900` (F-R17; 6550 and 6750 as
  built), `VBAT_WINDOW_MS = 1000`,
  `VBAT_REST_MS = 100`, `VBAT_MIN_SAMPLES = 100`, `VREFINT_CAL_VDDA_MV = 3000` (confirmed in
  Step 1) and `ADC_FULL_SCALE = 4095`.
- Produces `vbat_mv_from_adc(vbat_raw: int, vrefint_raw: int, vrefint_cal: int) -> int | None`:
  - `None` if `vrefint_raw == 0`;
  - otherwise exactly
    `(VBAT_ADC_DIVIDER * VREFINT_CAL_VDDA_MV * vrefint_cal * vbat_raw) // (vrefint_raw * ADC_FULL_SCALE)`,
    in integer arithmetic, so that C can match it bit for bit.
- Produces the monitor:
  - `BatteryMonitor(filtered_mv: int | None, ok: bool, window_start_ms: int, window_sum: int, window_n: int)`;
  - `battery_step(b, vbat_mv: int | None, rested: bool, now_ms: int) -> BatteryMonitor`.
- Changes the tick and inputs:
  - `RawInputs.battery_ok` is replaced by `vbat_raw` and `vrefint_raw`;
  - `SupervisorState` gains `battery: BatteryMonitor` and `vrefint_cal: int`;
    `SupervisorState.at_power_up(now_ms, stored_revs=0, vrefint_cal: int = 0)`;
  - the tick's `rested` is: no STEP edge on this tick, and none within `VBAT_REST_MS`.

**Rules:**
- **Rested samples only.** Average the rested samples over consecutive `VBAT_WINDOW_MS` windows
  (`sum // n`). A window with fewer than `VBAT_MIN_SAMPLES` keeps the previous `filtered_mv`.
- **Hysteresis.** `ok` turns on at `filtered_mv >= VBAT_ON_MV` and off at
  `filtered_mv < VBAT_OFF_MV`.
- **Fail-safe start.** `ok` is False until the first full window.
- **The arithmetic behind the thresholds**, for the docstring: 6.55 V − 134 mV (parent §5.4's
  dose sag) = 6.416 V, at or above the 6.4 V floor where the torque margin was analysed (parent
  §5.1). Task 8 checks whether the measurement's own error leaves that true. *(Step 9e: the
  increment is now 135 mV — 0.664 A from the 50 % hold through ~204 mΩ, fuse, ideal-diode FET
  and Q1 included — so 6.415 V; `VBAT_OFF_MV` stands. The docstring says so.)* *(Ruling F-R17:
  Task 8 found it did not. The reading's own error is 114.8 mV worst case, linear, or 141.3 mV
  with the inferred error of ST's own `VREFINT_CAL` acquisition. 6400 + 135 + 5 + 141.3 needs
  about 6690 mV; the owner chose 6700, so 6.70 V − 0.135 V = 6.565 V. The 135 mV assumes 100 mΩ
  for pack, plate and wiring (unmeasured), a cold fuse at 33.75 mΩ and both FETs at their 25 °C
  maximum of 35 mΩ. The docstring says so.)*
- **`VBAT_REST_MS` stays 100 (Step 9e, ruling R-L56 5).** HOLD drops the phase current about
  0.09–0.35 s after a dose's last STEP (U17's tail, about 80–92 ms typ at 25 °C with the BAT54, 87.5–99.6 ms without it; then the ramp, 90 % done 30–82 ms
  later; `hardware/spice/hold_ramp.cir`), earlier when warm (the tail may be as short as 30 ms at
  the hot soak, ruling R-L58), which only makes a 100 ms sample likelier to be at hold. So a "rested" sample 100 ms after a dose can be taken
  at full rather than hold current. It then reads lower than a settled rested sample would,
  which can only withhold ARM early, never arm a weak pack: the conservative direction. Raising
  it to 150 ms was considered and not taken. Task 8's error budget counts this as a one-sided
  term.

- [x] **Step 1: Confirm `VREFINT_CAL`'s address and its VDDA from DS12991.** *(Fix round 1:
  read from DS12991 Rev 6, archived at `.superpowers/sdd/2026-09-12-wl-juicer/datasheets/`:
  Table 6, p.22, 0x1FFF 75AA–75AB at VDDA = 3.0 V ± 10 mV. Read from the PDF; the skill's
  extraction pipeline was not run.)*
  - Invoke **kicad-happy:datasheets** through the Skill tool.
  - Record the revision, table and page in the constant's comment.
  - If the extraction cannot run, state the error and stop. Do not write a remembered figure.
- [x] **Step 2: Write the failing tests**

```python
def test_vbat_mv_from_adc_cancels_the_rail():
    # one VBAT of 7000 mV read at VDDA 3.0, 3.3 and 3.465 V (raw values computed by hand)
    assert {vbat_mv_from_adc(*r) for r in reads} <= {6999, 7000}
def test_a_zero_vrefint_reading_is_discarded():
    assert vbat_mv_from_adc(1800, 0, 1655) is None
def test_battery_is_not_ok_until_a_full_rested_window():                 # Review Focus 4
    assert ok_at(999) is False and ok_at(1000) is True                     # 7.4 V from t=0
def test_hysteresis_turns_off_below_6700_and_on_at_6900():           # F-R17; 6550/6750 as built
    assert ok_after(6899) is False and ok_after(6900) is True
    assert ok_after(6700) is True and ok_after(6699) is False
def test_samples_taken_while_stepping_are_not_rested():
    assert mon.filtered_mv == 6748     # 6750 mV as read (F-R17; 6600 as built); loaded samples ignored
def test_a_window_with_too_few_rested_samples_holds_the_last_value():
    assert mon.filtered_mv == 7000     # a sustained 4/s burst
def test_a_flat_battery_withdraws_arm_and_the_line_reads_fault():
    assert board.arm_net == 0 and kinds_of(ev)[-1] == "Fault"
```

- [x] **Step 3: Run, and see them fail.** `python3 -m pytest tests/test_supervisor_battery.py -q`
- [x] **Step 4: Implement**; the board model's `env["vbat_mv"]` becomes ADC raw values at a
  scripted VDDA.
- [x] **Step 5: Run** `python3 -m pytest tests/test_supervisor*.py -q -n auto`. Expected: all pass.
- [x] **Step 6: Commit** with `-m "supervisor: battery off below 6.55 V, on at 6.75 V, rested, 1 s filter, VREFINT-calibrated"`.

**Done (Task 5).** `vbat_mv_from_adc`, `BatteryMonitor`, `battery_step` and `rested_at` are in
`supervisor.py`; `battery_ok_from_adc` is gone. `RawInputs` carries `vbat_raw` and
`vrefint_raw`. The board model converts `env["vbat_mv"]` at `env["vdda_mv"]` through the
sheet's 1/4 divider, and sags the pack 134 mV while the motor steps.
- **Fix round 1 (review 1, ruling F-R4):** `vbat_reading` treats a calibration word outside
  [1608, 1687] (DS12991 Tables 6 and 24) as no calibration. It treats a pair implying VDDA
  outside 3.1–3.6 V as no reading. A window whose rested ticks were mostly unread closes not
  OK. `VREFINT_CAL` is cited to DS12991 Rev 6, Table 6, p.22. Fix round 2 (re-review 1, N-1): a
  figure above 9000 mV is no reading, so an open R91 (VBAT conversion saturated) never arms.
- **Every scenario's first arm moves 1000 ms later:** the box announces only once the first
  full rested window has read the battery OK. Scenarios and pins moved with it; the report lists
  each.
- **The STEP count now reaches ARM, through `rested` alone.** Task 4's independence sweep now
  holds each tick's rest fixed.
- **For Jake (report, concern 1):** the drive sheet has no enable, so both phases hold current
  between doses. A "rested" reading then carries the holding load too, so 6.416 V is a lower
  bound and the margin is about 150 mV. *(Answered at Step 9e, ruling R-L55: still no enable,
  but HOLD drops the phases to 50 % between doses, so the rested reading is taken at
  2 × 0.348 A and a dose adds 0.664 A, 135 mV. The board model's sag is 135 mV.)*

The suites and the mutation results are in `task-5-report.md`.

---

### Task 6: Reasons, `armed`, and the status line **[agent]**

**Files:**
- Modify: `wl_juicer/supervisor.py`
- Create: `wl_juicer/status_link.py`, `tests/test_status_link.py`, `tests/test_supervisor_reports.py`

**Interfaces:**
- Consumes: every monitor from Tasks 3–5, and `BuildInfo`. *(2026-12-05: Task 3's is deferred;
  Tasks 4–5's.)*
- Produces in `supervisor.py`:
  - the reason bits `REASON_AIR = 1`, `REASON_FLOAT = 2`, `REASON_BATTERY = 4`,
    `REASON_PRESET = 8`, `REASON_GATE = 16`, `REASON_ANNOUNCING = 32`;
  - `REASON_NAMES = ("air", "float", "battery", "preset", "gate", "announcing")`;
  - `withheld_by(i: ArmInputs) -> int`. It sets `REASON_AIR` only for `abd_out_high and not
    air_sensor_bypassed`, and never sets `REASON_ANNOUNCING`;
  - `should_arm` is rewritten as `withheld_by(i) == 0`;
  - `REPORT_HEARTBEAT_MS = 1000` and `REPORT_MIN_SPACING_MS = 50`;
  - `TickOutputs.report: bytes | None`;
  - `SupervisorState` gains `report_seq: int`, `last_report_ms: int | None` and
    `last_report_key: tuple | None`;
  - `BoardModel.lines: list[tuple[int, bytes]]`, holding every report as `(ms, line)`.
- Produces in `status_link.py`:
  - `STATUS_PREFIX = "JUICER"`, `REPORT_MAX_LEN = 192` (208 since Step 9e), `FW_VERSION_MAX_LEN = 32`;
  - `crc8(data: bytes) -> int`;
  - `StatusReport(seq: int, armed: bool, why: int, vbat_mv: int | None, revs: int, ovf: int, gen: int, fw: str, cfg: str)`;
  - `config_text(config: JuicerConfig | None, preset_steps: int) -> str`;
  - `format_status_line(r: StatusReport) -> bytes`, in the format under "Decisions" above. `vbat`
    is `f"{mv // 1000}.{(mv % 1000) // 10:02d}"`, truncated, or `none`;
  - `parse_status_line(line: bytes) -> StatusReport`, which raises `ValueError` on a bad CRC or
    format.

**Rules:**
- **`armed`** = `loop.armed and inputs.gate_open` (R1).
- **The mask** is `withheld_by(inputs)`, OR `REASON_ANNOUNCING` while a frame plays or an arm is
  pending, and 0 while armed.
- **The change key** is `(armed, mask, cfg)`.
- **When a line is sent:**
  - when the key changes and `REPORT_MIN_SPACING_MS` has passed since the last line;
  - or when `REPORT_HEARTBEAT_MS` has passed since the last line.
- **`seq`** starts at 0 at power-up, increments by exactly 1 for each line generated, and wraps
  at 2³².
- **Task 4 review 1, H-4:** a latch still set on the tick after its clear ends is a hardware
  fault (`OVERFLOW_EVENT_N` stuck LOW, or PB13 stuck HIGH); report it, not one more overflow.
- **Task 4 review 1, H-6:** the 20-dose scenario uses `request_dose` as fix round 1 left it,
  which refuses a request the board would queue and ARM falling during a dose.
- **Task 4 review 1, (a):** say that `ovf` counts latch sets; blocked edges within ~5 ms of a
  counted one, or inside a flash stall that stretches its clear, merge into it.
- **Task 5 review 1, H-5:** `vbat=` reports `filtered_mv`, which holds through bursts and thin
  windows; the interface note must say it can be stale. It is `none` after an unread window.

> **Task 4 re-review N-2 (carry in Step 1):** `board.quiet`'s timing is unpinned in the board model. A
> mutation ending QUIET with `DOSE_PULSE` (50 ms early) survives every test. Before this task drives
> `ABD_OUT` from it, add one assertion that QUIET is held from each dose's start to 50 ms after its end.

- [x] **Step 1: Write the failing tests**

```python
# tests/test_status_link.py
def test_crc8_known_answer():
    assert crc8(b"123456789") == 0xF4
def test_a_line_has_the_spec_fields_in_order_and_a_crc():
    assert line.startswith(b"JUICER seq=1042 armed=0 why=air vbat=7.41 revs=12873 ovf=0 gen=1 fw=1.0.0+abc1234 cfg=2rev,air,float *")
    assert line.endswith(b"\r\n") and int(line[-4:-2], 16) == crc8(line[:line.index(b" *")])
@pytest.mark.parametrize("mask", range(64))
def test_parse_round_trips_every_reason_combination(mask):
    assert parse_status_line(format_status_line(r(why=mask))) == r(why=mask)
def test_a_corrupted_byte_fails_the_checksum():
    for i in range(len(line) - 2):
        with pytest.raises(ValueError): parse_status_line(flip(line, i))
def test_the_longest_possible_line_fits():
    assert len(format_status_line(longest)) <= REPORT_MAX_LEN
def test_vbat_is_truncated_to_centivolts_and_none_without_a_reading():
    assert b"vbat=7.41 " in fmt(7419) and b"vbat=none " in fmt(None)

# tests/test_supervisor_reports.py
def test_should_arm_is_exactly_nothing_withheld():
    assert all(should_arm(i) == (withheld_by(i) == 0) for i in every_arm_input())
def test_armed_reads_the_gate_not_just_arm_sw():
    r = parse_status_line(first_line_after(board.lines, prime_ms))   # PRIME pressed while armed
    assert r.armed is False and r.why == REASON_GATE and first_line_time - prime_ms <= 50
def test_announcing_is_a_reason_while_a_frame_plays():
    assert parse(line_during_frame).why == REASON_ANNOUNCING
def test_a_change_is_reported_at_once_and_the_heartbeat_every_second():
    assert line_times[:3] == [0, change_ms, change_ms + 1000]
def test_chatter_at_tick_rate_is_coalesced_with_contiguous_seq():       # Review Focus 3
    assert min(diff(line_times)) >= 50 and seqs == list(range(len(seqs)))
    assert parse(last_line).why == expected_latest_mask
```

- [x] **Step 1b: The unfitted, bypassed build is the first build: make it correct and tested**
  (added 2026-12-05, with the ABD05 deferred; parent §6.4, §12 "The unfitted, bypassed build")

  On the first boards J8 is empty and the bypass link is set. `ABD_OUT` is then **not** a
  steady level: its pull-up to `+5V_ABD` reads H (air) between doses, and `QUIET` drops that
  rail for every dose, so it reads L during each one. The box is correct only if, with the link
  set, the supervisor ignores `ABD_OUT` completely and announces the capability flag cleared.
  This task owns the reasons and the status line, so it owns the check.

  **What the suite already covers** (checked against `tests/` at `82c9406`):
  - `tests/test_supervisor.py::test_bypass_link_arms_despite_air`: `should_arm` arms on air
    with the link set (pure function).
  - `test_bypass_is_the_only_thing_that_can_override_air_and_overrides_nothing_else`: the link
    overrides air and no other refusal (pure function).
  - `test_announced_config_comes_from_the_dip_and_the_bypass`: `announced_config` clears
    `air_sensor_fitted` when the link is set (pure function).
  - `test_the_announcement_reflects_the_bypass_link_and_the_dip`: on the board model, the
    scenario `bypass_link_and_dip_announced` (link set, air from t = 0) decodes one
    announcement with `air_sensor_fitted` false.
  - `test_supervisor_tick.py`'s boards all set the link, but always with liquid on `ABD_OUT`
    (`GOOD_RAW`, `abd_out=0`).

  **What is missing, and this step adds** (tests first, in `tests/test_supervisor_reports.py`
  unless noted; no new policy is expected, so they should pass once Step 3's reasons exist,
  and each must be shown to fail under a mutation):
  - **A board-level scenario of the first build,** registered in `tests/supervisor_board.py`
    so Task 1's invariant sweeps and Task 12's C vectors pick it up: link set, and `ABD_OUT`
    driven the way an empty J8 drives it, H between doses and L from each dose's start to
    50 ms after its end, through Task 4's `request_dose`, for 20 doses at 4/s. Assert that the
    box arms, that `ARM_SW` is never withdrawn once armed, that exactly one announcement
    decodes, with `air_sensor_fitted` false, and that 20 `Dose` events decode (20 × 50 µL). The
    existing scenario never asserts that it arms, and none toggles `ABD_OUT` while armed.
  - **`ABD_OUT` changing at awkward moments is ignored:** with the link set, toggle it during
    the lead, mid-frame and on the arming tick. No re-announcement, no Fault, and the arm lands
    on the same tick as with `ABD_OUT` held L.
  - **The status line under the link:** every line's `why` lacks `air` whatever `ABD_OUT`
    reads, and `cfg` reads `<N>rev,noair,...`. With the link removed on the same board, the
    first line after the gate opens reports `why=air` and the box never arms. That is the
    negative control, and it is parent §12's bench control in miniature.
  - **Mutations to show they can fail:** `withheld_by` ignoring `air_sensor_bypassed`;
    `announced_config` ignoring it; the tick reading `ABD_OUT` before the bypass is applied.

- [x] **Step 2: Run, and see them fail.** `python3 -m pytest tests/test_status_link.py tests/test_supervisor_reports.py -q`
- [x] **Step 3: Implement.**
- [x] **Step 4: Run** `python3 -m pytest tests/test_status_link.py tests/test_supervisor*.py -q -n auto`. Expected: all pass.
- [x] **Step 5: Commit** with `-m "supervisor + status_link: reason codes, armed from the gate, the status line with seq, CRC-8 and a 1 s heartbeat"`.

**Done (Task 6).** `withheld_by` and the `REASON_*` bits are in `supervisor.py`; `should_arm` is
`withheld_by(i) == 0`. The tick's step 7 sends the status line (`status_link.py`, whose
docstring is the interface note's source) on the first tick, on a change of (armed, why, cfg)
50 ms apart at closest, and every 1000 ms. `why` adds `announcing` while a frame plays, an arm is
pending, or nothing else withholds ARM, so a disarmed line always says why.
- **One-way, by test:** every scenario replayed with the line's bookkeeping scrambled and every
  line replaced by noise drives the same ARM, CFG, clear and persist. Every tick of every
  scenario reports exactly the reasons that hold, and none while ARM is on.
- **H-4:** a latch still set on the tick its clear ends is `ovf=<n>,stuck`, never counted again.
  This adds `,stuck` to the plan's `ovf=<u32>`; the longest line is then exactly 192 bytes.
- **H-5:** `vbat=` is `filtered_mv`, `none` before the first window and after an unread one; the
  module docstring says it can be stale.
- **Step 1b and N-2:** the board model's QUIET is now the sheet's OR (gen_juicer_sequencer.py
  :1156). It had been one flag that the previous dose's hold cleared at the next dose's start, so
  at 4/s QUIET dropped for good after the first dose. At 4/s the hold fills the rate gap and
  ABD_OUT reads L through the burst; a 1/s first-build scenario toggles it between doses.
- Seven scenarios added. 30 mutations: 28 caught (L3, the checksum skipped, after one added
  test); A2 (`armed` without the gate) and L2 (lower-case hex accepted) are equivalent.
- **Fix round 1 (review 1):** I-1, ruling F-R7: while disarmed, a line's `why` is every reason
  that held on any tick since the last line (`report_seen`, cleared when a line is sent), so a
  reason that lasted 1 ms reaches the next line; a reason can be reported up to 50 ms after it
  cleared. A reason that comes and goes is a change. Pinned on every tick of every scenario, and
  on the reviewer's 1 ms gate closure and 2 ms float bounce; an arm no line reported does not
  clear the collection. M-1: tests hold `VBAT_MAX_MV`, `DIP_WORD_BITS` and the revolution range
  inside the line's limits. M-2: `armed` is the driven ARM_SW AND the gate. 40 mutations: 37
  caught; A2, L2 and M2 (`armed` from `loop.armed`, which ARM_SW equals in Python) equivalent.
  Hand-ons added under Tasks 3, 11, 14 and 15.

The suites and the mutation results are in `task-6-report.md`.

- **Post-Task-6 interface change (Step 9e, ruling R-L56 8), ledgered:** the line gains
  `packs=<A>,<B>` after `vbat=`. `StatusReport` gains `pack_a_mv` and `pack_b_mv` (`int | None`,
  default None, range-checked as `vbat_mv` is); `REPORT_MAX_LEN` 192 → 208; the parser's CRC group
  moves from 11 to 13. `RawInputs` gains `pack_a_raw` and `pack_b_raw` (PA1, PA7; default 0) and
  `SupervisorState` gains `packs`, two `BatteryMonitor`s stepped on the same rested ticks as
  `battery`; nothing that decides ARM reads them (R-L56 9). The board model feeds them
  (`env["pack_a_mv"]`, `env["pack_b_mv"]`). F-R16b's status-line lag grows by 1.4 ms (2921 →
  2922 ms, 1058 ms inside the 3980 ms window); tests/test_supervisor_abandon.py pins it. Task 11's
  C core carries the two extra fields; Task 17's note lists them.

---

### Task 7: The announcement change: generation field and option (A) **[agent; welfare-adjacent]**

**Files:**
- Modify: `wl_juicer/supervisor.py` (`config_frame`, `CONFIG_FRAME_TAIL_MS`, the tick passes the generation)
- Modify: `wl_juicer/witness.py` (`ConfigAnnouncement`, `_config_frames`, the module docstring, the
  min-width comment's premise paragraph)
- Modify: `tests/test_supervisor.py`, `tests/test_witness.py`
- Modify: `docs/superpowers/specs/2026-09-12-wl-juicer-design.md`, in three places:
  - §2.2.1, the format;
  - §2.2, the min-width text's "A premise" bullet;
  - §4.3, the paragraph that calls option (A) "the owner's decision".

**Interfaces:**
- Consumes: `BuildInfo.policy_generation`.
- Produces in `supervisor.py`:
  - `POLICY_GENERATION_MAX = 7`.
  - `config_frame(config: JuicerConfig, policy_generation: int = 0) -> list[tuple[int, float]]`.
    Its fields are `[3, revolutions, flags + 1, policy_generation + 1]` (R7). It raises
    `ValueError` outside 0–7.
  - `CONFIG_FRAME_TAIL_MS = CONFIG_LEAD_MS` (1450 ms, ≥ `MAX_T_FAULT_MS` = 1400).
- Produces in `witness.py`: `ConfigAnnouncement.policy_generation: int | None = None`.
  - Exactly 3 fields decode as before, with `None` (old records).
  - Exactly 4 fields, the 4th of 1–8 pulses, decode with `fields[3] - 1`.
  - **Any other preamble-anchored attempt is rejected (Fault).** That covers more than 4 fields,
    and a 4th field over 8.
    - Today, fields past the third are ignored.
    - The stricter rule is this plan's decision. It closes a hazard the firmware itself can
      cause: **a reset mid-frame** leaves a cut frame, and the post-reset frame follows it
      across one HIGH. The decoder merges the two, and accepted them as a wrong announcement
      (R2's evidence).
    - Under the rule, any such merge has at least 5 fields and decodes as a Fault. A scratch run
      checked cuts after 3, 5, 7, 8, 10 and 11 pulses.
    - **The cost:** a post-reset announcement merged that way is lost. The record shows a Fault
      and then arming with no announcement. The decoder still gives volume from the session
      snapshot, so no welfare number moves.
- **The decoder has no frame-length or gap-length bound** (`_config_frames` accepts a HIGH gap of
  any length), so the longer frame breaks none of the terminator or min-width rules (Task 9e
  item 1). The record-start sweep at generations 0 and 7 is the evidence.
- The longest frame becomes **3980 ms** (it was 2530).

- [x] **Step 1: Write the new tests, and rewrite the tests that change.** A scratch run of this
  exact change failed ten cases in five tests, and nothing else in `test_supervisor.py` or
  `test_witness.py`. Those runs covered the 4-field frame, the 1450 ms tail and the field-count
  rule. **Every forgery case in `tests/test_witness.py` and the record-start sweep stayed
  green, unchanged.** So:
  - **`test_config_frame_round_trips_through_the_decoder`** and
    **`test_power_up_into_a_good_state_announces_before_it_arms`**: the expected
    `ConfigAnnouncement` gains `policy_generation=0`.
  - **`test_config_pulses_must_be_recorded_at_35_ms_or_less`** becomes
    `test_option_a_counts_nothing_however_long_the_last_pulse_is_recorded`. Use last-pulse widths
    35.0, 35.5, 50 and 100 ms over the same five configurations, and assert 0 µL for every one.
  - **`test_a_correct_frame_recorded_from_inside_its_pulses_counts_nothing`** expects `["Fault"]`.
    The bridged run now reaches T_fault through the tail.
  - **`test_a_record_that_starts_in_the_last_config_pulse_sees_the_tail_before_the_baseline`**
    expects a `Fault` ending at the terminator, because the tail is ≥ T_fault. Keep its history
    in the docstring.
  - **Task 2's `test_a_frame_cut_short_and_followed_by_the_next_decodes_a_wrong_configuration`**
    becomes `test_a_frame_cut_short_and_followed_by_the_next_decodes_as_a_fault` below.
    - Its docstring keeps the old wrong decode, (3, True, False), as the reason for both R2 and
      the field-count rule.

```python
def test_round_trip_holds_for_every_legal_configuration_and_generation():
    for rev, air, flt, gen in product((1, 2, 3, 4), (False, True), (False, True), range(8)):
        assert decoded(rev, air, flt, gen) == (rev, air, flt, gen)       # 128 frames
def test_a_three_field_frame_from_an_old_record_still_decodes_with_no_generation():
    assert ann == ConfigAnnouncement(t, 2, True, False, policy_generation=None)   # 400 ms tail
def test_a_generation_field_over_eight_pulses_is_rejected():
    assert [type(e) for e in ev] == [Fault] and volume_ul(ev, CFG) == 0.0
def test_a_frame_with_five_fields_is_rejected():
    assert not [e for e in ev if isinstance(e, ConfigAnnouncement)] and volume_ul(ev, CFG) == 0.0
@pytest.mark.parametrize("cut_after_pulses", [3, 5, 7, 8, 10, 11])
def test_a_frame_cut_short_and_followed_by_the_next_decodes_as_a_fault(cut_after_pulses):
    # cfg(2, air=False, flt=True) at generation 3, cut (a reset), 5 ms HIGH, the whole next frame
    assert [type(e) for e in ev] == [Fault] and volume_ul(ev, OWN_1KHZ) == 0.0
def test_config_frame_refuses_a_generation_outside_0_to_7():
    with pytest.raises(ValueError): config_frame(cfg(1), 8)
def test_the_tail_is_at_least_the_largest_legal_t_fault():
    assert CONFIG_FRAME_TAIL_MS >= DEC_MAX.t_fault_ms == 1400.0
def test_the_longest_frame_lasts_3980_ms():
    assert sum(d for _, d in config_frame(cfg(4, True, True), 7)) == 3980.0
@pytest.mark.parametrize("gen", [0, 7])
@pytest.mark.parametrize("period", [200.0, 300.0])
def test_a_correct_frame_recorded_from_any_instant_counts_nothing_at_every_generation(period, gen):
    assert not forged_start_offsets(period, gen)

# Jake, 2026-11-07 (plan review): REJECT OUT-OF-SPEC FRAMES. A frame is accepted only if
# every config pulse and every gap in it is within its specified width (20 ms pulses,
# CONFIG_PULSE_TOLERANCE_MS stated in witness.py and spec 2.2.1). Otherwise decode() reports
# an AnnouncementUnreadable event and takes NO configuration from it. Never a confident wrong one.
@pytest.mark.parametrize("field", ["preamble", "revolutions", "flags", "generation"])
@pytest.mark.parametrize("stretch_ms", [5.0, 15.5, 30.0])
def test_a_stretched_config_pulse_is_unreadable_never_a_wrong_announcement(field, stretch_ms):
    assert not [a for a in anns if isinstance(a, ConfigAnnouncement)
                and (a.revolutions_per_dose, a.air_sensor_fitted, a.float_switch_fitted,
                     a.policy_generation) != truth]
    assert any(isinstance(e, AnnouncementUnreadable) for e in events)
    assert volume_ul(events, cfg) == 0.0

def test_a_correct_frame_at_the_tolerance_edges_still_decodes():
    edge = 20.0 + CONFIG_PULSE_TOLERANCE_MS
    assert announcement(frame_with_every_pulse_ms(edge)) == truth
    assert announcement(frame_with_every_pulse_ms(20.0 - CONFIG_PULSE_TOLERANCE_MS)) == truth
    assert isinstance(only_event(frame_with_one_pulse_ms(edge + 0.5)), AnnouncementUnreadable)
```

Update `forged_start_offsets` to take the generation.

- [x] **Step 2: Run, and see the new tests fail.**
  `python3 -m pytest tests/test_supervisor.py tests/test_witness.py -q -n auto`
  Expected: FAIL on the new tests and the rewrites, including the stretched-pulse tests.

- [x] **Step 3: Implement** `config_frame`, `CONFIG_FRAME_TAIL_MS`, the decoder's 4th field and
  field-count rule, and the tick passing `build.policy_generation` through
  `loop_step(..., policy_generation=...)`. Also add the **pulse-width check (Jake)**:
  - add `CONFIG_PULSE_TOLERANCE_MS` and a new `AnnouncementUnreadable(start_ms, end_ms,
    reason)` event, never counted;
  - choose the tolerance from the decoder's existing 35 ms ceiling and the recorder's
    resolution, and state why;
  - check that it doesn't break the 0 µL record-start sweep.
  - In `witness.py`'s min-width comment, replace "Removing the premise is option (A) … That is
    the owner's decision" with:
    - option (A) is adopted;
    - the volume premise is gone;
    - a frame with any out-of-spec pulse or gap is `AnnouncementUnreadable` (Jake), so no
      announcement-correctness residual remains.

- [x] **Step 4: Run the suite and re-read every welfare-number test**
  - Run: `python3 -m pytest -q -n auto`. Expected: all pass; XFAIL only on whatever was XFAIL
    before this plan.
  - Then grep `tests/` for `volume_ul(` and `ConfigAnnouncement(`, and read each hit against the
    new frame. Say in the report that this was done, and list any test that needed a change
    beyond Step 1.

- [x] **Step 5: Prove the round trip can fail.** Set `PREAMBLE_PULSES` to 2 and run the two
  round-trip tests; expected: both FAIL. Revert. (Task 9b Step 6's check, kept.)

- [x] **Step 6: Update the parent spec and check the wl-sync note**
  - **§2.2.1:** the frame is preamble, revolutions, flags + 1, then generation + 1.
    - Generation 0 is a development build.
    - The tail is at least the largest legal T_fault: 1450 ms.
    - The longest frame is 3980 ms.
    - A 3-field frame is a pre-generation record and decodes with no generation.
  - **§2.2, the "A premise" bullet:** option (A) is adopted, so a stretched last pulse can no
    longer count volume. A stretched pulse anywhere in the frame makes it
    `AnnouncementUnreadable` (Jake), so the ≤ 35 ms premise is gone.
  - **§2.2.1, the field-count rule:** say that it was added, why (a reset mid-frame), and its
    cost (a merged announcement is lost).
  - **§4.3:** the matching sentence.
  - **The wl-sync note:** `docs/wl-sync-interface-note.md` states only "short 20 ms LOW-going
    pulses, line otherwise HIGH … emitted only while disarmed", with no frame length or field
    count. The timing envelope it gives is unchanged, so per §7 it stays as it is. Say so in the
    commit message.

- [x] **Step 7: Commit**

```bash
git add wl_juicer/ tests/test_supervisor.py tests/test_witness.py docs/superpowers/specs/2026-09-12-wl-juicer-design.md
git commit -m "witness + supervisor + spec: the frame carries the policy generation; option (A) tail of 1450 ms; only 3- or 4-field frames decode; old records decode (wl-sync note unchanged: envelope unchanged)"
```

**Done (Task 7).** `config_frame(config, policy_generation=0)` emits `[3, revolutions, flags + 1,
generation + 1]` with a tail of `CONFIG_FRAME_TAIL_MS = CONFIG_LEAD_MS` (1450 ms), and the tick
passes `build.policy_generation`, the status line's `gen`. The decoder reads a 4th field into
`ConfigAnnouncement.policy_generation` (`None` for 3 fields), rejects any other field count as a
Fault, and reports `AnnouncementUnreadable` for a frame with a pulse or gap more than
`CONFIG_PULSE_TOLERANCE_MS` = 2.5 ms out of spec (Jake). Report: `task-7-report.md`.

- **Beyond the brief, to make Jake's rule hold.** A LOW of 35-97.5 ms with config traffic after it
  is read as a stretched pulse, so the frame stays one attempt. A frame's last field must be
  closed by a HIGH longer than 102.5 ms (a tail, not a field gap). A three-field frame's tail
  must last from 300 ms to under 1400 ms, and a frame's preamble must follow a lead of at least
  1400 ms unless the record starts inside it (fix round 1). A four-field frame's tail must be
  at least 1400 ms.
- **Old records.** Every in-spec old record decodes as before: a differential of d237942's
  decoder against this one over every 0.5 ms record start and end of all 16 three-field frames
  at both periods (314 912 records) found no decode difference. An old frame with an
  out-of-spec pulse or gap, a coarse recorder or a cold clock is now unreadable (Jake's rule):
  review 1's extended differential found 825 694 of 8.58 M such records differ, every one a lost
  announcement, none a changed volume or announcement. Two `test_witness.py` fixtures with
  100 ms tails, which no box emitted, now use the old 400 ms tail.
- **Expectation changes beyond Step 1:** two fixtures above; scenario times keyed to the old frame
  length in `supervisor_board.py` and four other test files (battery events kept at the same
  phase of their 1 s window, two windows later). The report lists each one.
- **The `witness.py` min-width comment** held no "owner's decision" text to replace; the premise
  paragraph was added there, and the text the brief quotes was in `tests/test_supervisor.py`'s
  rewritten test and the spec.
- **Fix round 1 (review 1).**
  - C-1: Task 7 had refused a three-field frame with a tail of 1400 ms or more only after a HIGH
    of at most 102.5 ms. After a longer one, the rest of a 3-revolution frame announced a wrong
    configuration, and a wide third preamble pulse with a 103 ms gap after it forged a 50 uL
    Dose. It is now refused after any HIGH.
  - I-1, ruling F-R10: `FramePlayer` re-anchors. Each segment is timed from the tick that ended
    the one before it (`segment`, `start_ms`; `frame_advance` replaces `frame_level_at`), so a
    stall lengthens the segment it ends and the frame, never a later segment. Timed from the
    frame's start, a stall in the last pulse shortened the tail and forged 200 uL under DEC_MAX
    from 51 ms (22 ms at HSI16's fast corner). This changes Task 1's
    `test_tick_measures_durations_from_now_ms_not_tick_count` and Review Focus 2: a late tick now
    stretches the segment it ends. The lead and the terminator can only grow, so Task 1's lead
    margin holds; ARM rises on the tick that ends the terminator, as before.
  - I-2: a three-field frame's tail must be at least 300 ms (old boxes emitted 400), or a
    generation-0 frame with a wide generation pulse announced no generation. Review 1 proposed
    200 ms; since re-anchoring, one late tick within Task 13's 103 ms makes a field gap 203 ms.
  - Fix round 1's own hunt (every segment of all 128 frames widened, alone and in pairs and
    threes): two late ticks cut a frame with a widened pulse and split a field with a gap
    widened to 100 ms, and the rest announced a wrong configuration; a third, widening the
    field gap before that rest, made it a 50 uL Dose. A frame's preamble must now follow an
    observed HIGH of at least 1400 ms (every lead is 1450 ms). A different three-tick shape,
    a gap of 103 ms or more between two pulses widened past 35 ms, is a lone HIGH a decoder
    cannot tell from a dose; it predates Task 7 (d237942 decodes it the same) and is open for a
    ruling (task-7-report.md, fix round 1).
  - I-3: the tolerance stays 2.5 ms; Task 13 checks its budget. M-1, M-2: the old-record claim
    and the battery scenario's phase wording corrected.
- **Fix round 1b (ruling F-R11a): a late tick abandons the frame.**
  - A tick `FRAME_LATE_TICK_MS` (2) ms or more after the one before it, while a frame plays,
    abandons it (`abandon_frame`; `SupervisorState.last_tick_ms`). The 2 ms: a tick g ms
    late writes its edge g - 1 ms late, and I-3 leaves 0.6 ms for edge jitter. In the lead,
    the lead restarts. After it, LOW for 100 ms in all (counting a LOW already playing), then
    a fresh lead and the whole frame; the deferred actions, and so the arm, wait for the
    replay's end. A LOW already 100 ms long, and a field or intra-field gap (not the tail)
    that has run `ABANDONED_GAP_TO_LEAD_MS`, go straight to the lead.
  - F-R11 as first ruled (straight back to the lead) lost the replay's announcement after any
    abandon past the lead: the decoder read partial, lead and replay as one scan of five or
    more fields, a Fault, and the box armed with no announcement on the record (73 % of the
    probe's decodes). F-R11a adds the LOW.
  - The gap rule is 250 ms, not the ruling's 300: on the supervisor's clock a 299 ms gap read
    as 304.6 ms at the slow 0-85 C corner, a three-field frame from before Task 7, a wrong
    announcement. 250 ms is above every in-bound gap (203 ms) and under 300 / 1.0293.
  - Proof: the wire grid (all 128 frames, every segment, every ms inside and 1-300 ms past its
    end, 5 corners, 3 decoders): 22.6 M decodes, 0 doses, 0 wrong; the replay unannounced
    only at the -40 C slow corner (I-3) and after the 250 ms rule. 2 M in-bound triples: 0.
    M20 (re-anchoring removed) is now equivalent; re-anchoring stays as defence in depth.
- **Fix round 2 (re-review 1; rulings F-R11b, F-R11c).** F-R11b ratifies the 250 ms gap rule.
  - N-1, F-R11c: a late tick in the tail does not abandon (`in_the_tail`). Abandoned there, the
    partial ended in a 300-1400 ms tail closed by the abandon's LOW, and a record that started
    in the gap three fields from the frame's end read [rev field, flags+1, gen+1] as a frame
    from before Task 7: (3,F,F,0) read as (1,F,F,None). Re-anchoring can only lengthen the
    tail, so it is no longer inert (M20 is killed again).
  - The missing grid: a record that starts in the lead or any gap, crossed with a late tick
    in every later segment, tail included, at every ms inside it and 1-300 ms past its end,
    5 corners, 3 decoders: 154.5 M decodes, 0 doses, 0 uL, 0 wrong. The whole-frame grid
    (22.6 M) and 2 M in-bound triples, re-run under F-R11c: 0, 0, 0.
  - Known and pinned for a ruling: past Task 13's bound, a gap sent to the lead by the 250 ms
    rule loses its attempt's announcement, and that attempt can now arm, because a later
    stall in its tail no longer abandons it (the storm scenario; a strict xfail on
    `test_every_scenario_has_an_announcement_or_never_arms`). A storm within the bound
    (`a_stall_storm_within_the_bound`) arms announced.
  - N-2 is a Task 13 line; N-3 rewords the Task 17 recorder hand-on.
- **Fix round 2b (ruling F-R12a): never arm after a gap past the bound.**
  - An attempt in which any gap between ticks exceeds `TICK_GAP_BOUND_MS` (103 ms), the gap of
    the tick an abandon starts it on included, never arms (CORRECTED AT FIX ROUND 3, re-review
    2, M2-1: this said "the tick that started it"; the tick that emits a frame has no player
    before it, and its gap is not read): after its terminator the whole frame plays
    again from a fresh lead (`long_gap`, `replay_after_a_long_gap`). This closes the strict
    xfail above: every scenario that arms has an announcement again, the 300 ms storm and
    `one_stall_past_the_bound_in_a_field_gap` included.
  - Deviation: the ruling held the line HIGH from the tail into the fresh lead, with no
    terminator. The decoder reads that as one scan of eight or more fields, a Fault, so
    neither the attempt nor the replay is announced (`test_the_replay_after_a_long_gap_keeps_
    the_terminator`). With the terminator kept, the shape is two back-to-back frames (R2),
    and both read as the truth.
  - WITHDRAWN AT FIX ROUND 3 (re-review 2, N2-1; ruling F-R13): this said Task 13's M-5 line
    records the core-side option and the IWDG's 200 ms stands. F-R12a is not M-5's remedy: a
    gate closure inside one armed stall over 103 ms forges a Dose that no core rule can undo.
    Task 13 now carries the platform's two IWDG rules (F-R13b).
  - Proof, each run twice, every late tick after the shortest gap it can follow and after
    the longest (to 300 ms): the whole-frame grid (22.6 M decodes each), the inside-record grid
    (154.5 M each) and 2 M triples (10 M each): 0 doses, 0 uL, 0 wrong, and the attempt that
    arms announced everywhere but I-3's slow -40 C corner. The model holds to supervisor_tick
    on 2000 frames, a quarter of their late ticks after gaps of up to 300 ms.
- **Fix round 3 (re-review 2; rulings F-R13b, F-R14, F-R15 option (i), F-R15a).**
  - F-R14: the first frame after power-up or a reset never arms. It plays whole, then plays
    again back to back, and only the replay arms (`SupervisorState.framed_since_power_up`).
    A reset in any part of the first frame now arms only after an announced replay. Every
    scenario's first arm moved one frame later (`first_armed_ms`). The expectations that
    moved with it are listed, old and new, in task-7-report.md, fix round 3.
  - F-R15 option (i): in a marked attempt, a late tick in the first preamble pulse ends the
    pulse and restarts the lead, with no abandon LOW. A stall after a reset or loss of power
    that holds that pulse LOW for more than 35 ms (on the box it may itself end in a second
    reset) is still read as a terminator. F-R15a accepts the one
    announcement of generation k-1 this can make (spec §2.2, §4.3). It is pinned at its
    measured edge: a 35 ms LOW gives nothing wrong, and a 36 ms LOW gives generation 0, then
    the truth, and the arm only after the truth.
  - F-R13b: M-5 is closed only by the platform. Task 13 now carries the IWDG's two rules
    (PR = 3, RL = 69) and Task 14 the pass order: read, tick, write, kick, report, persist.
    The M-5 tests pin the hazard at the m5probe boundary: a 103 ms gap forges nothing, and a
    104 ms gap forges a Dose.
  - Proof:
    - The whole-frame grid in three modes (default, every gap long, every attempt marked),
      22.6 M decodes each: 0 doses, 0 uL, 0 wrong.
    - The inside-record grid in the same three modes, 154.5 M decodes each: 0, 0, 0.
    - 2 M triples in each of the three modes: 0, 0, 0.
    - The arming attempt is announced everywhere but I-3's slow -40 C corner.
    - A post-reset grid (every frame cut in every segment, with a hang of 0 or 102 ms, then a
      marked attempt with one late tick or stall of 103 ms or less), 103.6 M decodes: 0 doses.
      Its only wrong announcements are F-R15a's residual.
    - The storms: F-R15a's shape, reached by a gap of 250 ms or more inside the gen field,
      which on the box is an IWDG reset.
      - With unmarked starts, one wrong wire, down from two.
      - With marked starts (re-review 3, `stormcls3.py`, 400 seeds × 300 wires), which is how
        the box's first frame after power-up starts, four wrong wires. All four are in
        F-R15a's class, and in each the truth follows and is the last announcement before
        ARM.
    - Re-review 3's post-reset hunt (41.95 M decodes): 0 doses. Its only wrong announcements
      are F-R15a's class, and the last announcement before ARM is never anything but the
      truth.
    - Model identity on 2000 frames still holds.
- **Fix round 4 (re-review 3; ruling F-R16b).**
  - M3-1: rule 1 counts from the gate's sample in the read step, not the tick
    (`sample_to_kick_ms`). That gives 2.0 + 75.97 = 77.97 ms; the window and RL 69 are
    unchanged. The bench row measures from the gate sample.
  - M3-2: Task 13's `iwdg.c` waits for the update flags, reads PR and RLR back, and refuses
    to start on a mismatch: safe outputs, then a halt that the IWDG resets. A new bench row
    times a deliberate armed hang from the last gate sample to the reset: under 78 ms.
  - F-R16b: an arm is attributed to the last announcement within 3980 ms (the longest
    frame_ms) before its status-line ARM edge, or to none, never an older one. The clocks
    must be aligned within ±250 ms. This is written in spec §2.2 and in Task 17's note.
    `test_f_r16b_*` pins the wire fact the rule relies on: the window holds exactly the
    arming announcement, with the configuration the arm's line reports. It covers all 53
    scenarios (54 edges), the F-R15a cases and a second reset, under three decoders, with
    the edge moved ±250 ms.
  - F-R15a's wording: "a reset or loss of power", and the stall may itself end in a second
    reset.

---

## Track F-2: hardware. Starts only after Task 5d and Step 8g have merged.

Every hardware task follows this discipline, which is not repeated in each task:
- **Datasheets:** invoke the kicad-happy skills through the Skill tool. Use
  **kicad-happy:datasheets** for every part figure, **kicad-happy:digikey** for stock and
  datasheets (credentials are set), and **kicad-happy:kicad** for the analyzers
  (`analyze_schematic.py` before and after, then `diff_analysis.py`).
- **If a tool cannot run,** state the exact error in the report. Never substitute a remembered
  figure.
- **Regenerate in build order:**
  `cd hardware/gen && python3 gen_juicer.py && python3 gen_juicer_power.py && python3 gen_juicer_interface.py && python3 gen_juicer_sequencer.py && python3 gen_juicer_drive.py && python3 gen_juicer_sensors.py`
- **ERC:** `kicad-cli sch erc --exit-code-violations hardware/juicer/juicer.kicad_sch` must
  report 0 errors and 0 warnings.
- **Blast radius:** use Tasks 5b/5c's mechanical proof. Diff the symbol and global-label sets per
  sheet before and after, and diff `tests/test_netlist.build_graph()`'s pin→net map. The only
  differences may be the ones the task intends.
- **Suite:** `python3 -m pytest -q -n auto` at the end of each task.

### Task 8: MCU pins against DS12991, ARM's reset state, ABD_OUT's pull-up, the VBAT budget **[agent; escalates one item to Jake]**

> **2026-12-05: the `ABD_OUT` pull-up move is DEFERRED with the ABD05** (Jake). Step 5, the two
> pull-up tests in Step 2, the pull-up's line in Step 7's blast radius and Step 8's parent
> §6.4 edit wait for the sensor; they are parent §6.4's preconditions (b) and, for the
> back-powering, (c). On the first build the bypass link is set and `ABD_OUT` is ignored, so
> the switched pull-up does no harm. The rest of the task (pins, ARM's reset state, the VBAT
> budget) proceeds. Reserving a pin for `QUIET_TAP_MCU` is deferred with Task 9's `QUIET` tap.

**Files:**
- Create: `hardware/mcu/stm32g030c8_pins.json`, `tests/test_supervisor_sheet.py`
- Modify: `hardware/gen/gen_juicer_sensors.py` (`_MCU_PIN_MAP` and its annotations,
  `_place_abd05`, `_place_mcu`'s docstring, NOTE7), `hardware/part-selection.md`
- Modify: parent spec §6.4 (ABD_OUT's pull-up rail)

**Skills (Skill tool):**
- **kicad-happy:datasheets:** DS12991 and RM0454, and SONOTEC's ABD05 sheet.
- **kicad-happy:digikey:** to fetch the PDFs, and for 0.1 % stock for the VBAT string (Jake decided 0.1 %, Step 6)
  that way.
- **kicad-happy:kicad:** the analyzers.

If any cannot run, state its error in the report.

**Interfaces:**
- Produces:
  - `hardware/mcu/stm32g030c8_pins.json`: for every LQFP48 pad, `{"pad", "names",
    "alternate_functions": {"AF0": ..., ...}, "five_volt_tolerant"}`, plus `"source"` (the
    DS12991 revision, table and page). Tasks 9, 10 and 14 read it.
  - The final pin for `ABD_IN`, and pins reserved in `hardware/part-selection.md` for
    `STEP_TAP_MCU`, `ARM_GATE_TAP_MCU`, `QUIET_TAP_MCU`, `STATUS_TX_MCU` and `TUBE_RESET_N`.
- **Task 5 review 1, H-3:** pin the VBAT string's tolerance, which no sheet states: 0.1 % keeps
  the 15 mV budget (Step 9e; 16 mV before); 1 % only if the owner accepts the hold-current slack.
  Budget against that answer. **Answered:** Jake chose 0.1 % (2026-11-07), and Step 6 found that
  even at 0.1 % the 15 mV budget fails (114.8 mV). Ruling F-R17 raised `VBAT_OFF_MV` to 6700, which
  leaves 6700 − 135 − 5 − 6400 = 160 mV for the error. The worst case at 6.70 V is 143.9 mV with
  the inferred calibration term, at an interior ≤ 40 °C and ≤ 1000 h of VREFINT drift. The pack-sense strings stay 1 % (F-R17: reporting only).
- **Task 5 review 1, H-4 (owner):** both phases hold ~1.36 A between doses. Is that intended?
  The runtime (parent §7.4, `gen_juicer_power.py:1037-1042`) and the pass-device heatsink
  (`gen_juicer_drive.py:824-831`) depend on the answer. **Answered at Step 9e (rulings R-L55,
  R-L56):** HOLD drops the phases to 50 % (2 × 0.348 A) between doses, for runtime; the
  heatsinks are sized for 2.9 W per device continuous, stuck-at-full; runtime is now two NP-F
  packs at 0.88 A average (parent §7.4). Budget H-3 against the 135 mV increment.

> **Task 5 re-review 2, O-2:** with R91 open, PA0 sees 5–8.4 V; DS12991 Rev 6 Table 18 note 3 (p.40)
> caps an FT_a pin used by the ADC at 4 V, and nothing clamps VBAT_ADC to VDD. `VBAT_MAX_MV`'s
> open-R91 refusal assumes the conversion reads full scale. Fit a clamp (series R plus Schottky to +3V3,
> or equivalent) or record the acceptance with its reason. Also: `VBAT_MAX_MV = 9000` assumes a BMS
> overcharge cut ≤ 4.30 V/cell (8.6 V reads ≤ 8911 mV at 1 %); a 4.35 V/cell pack reads ~9105 mV and
> would never arm. Carry this into the charger/BMS choice.
> **Step 9e extends O-2 to PA1 and PA7** (`PACK_A_ADC`, `PACK_B_ADC`, the same 20k/10k string from
> each pack's 10k tap): an open bottom resistor puts up to 8.45 V through 30k on those pins too.
> The same clamp-or-accept decision covers all three. PA1 is FT_ea: its analog-switch booster
> must stay off (`gen_juicer_sensors.py` NOTE at `_MCU_PIN_MAP`). And there is no BMS or charger
> on the box now: packs are charged off it, and no NP-F vendor publishes a charge voltage; the
> 9000 mV ceiling is argued at 8.45 V (`supervisor.py`'s `VBAT_MAX_MV` comment).

- [x] **Step 1: Extract DS12991's pinout and alternate-function tables**
  - Use **kicad-happy:datasheets**; fetch the PDF with **kicad-happy:digikey** if needed.
  - Pull, for the LQFP48: the pinout, the AF0–AF7 table, the FT column, `VREFINT` (value,
    `VREFINT_CAL`'s conditions, temperature drift), the ADC's total unadjusted error, the flash
    page size, page-erase time and endurance, and LSI's range.
  - Write the JSON, and summarise in `hardware/part-selection.md` with page citations.
  - If no first-party ST copy can be fetched, use a mirror and say which, as Task 9's fix
    round 2 did.

- [x] **Step 2: Write the failing tests** in `tests/test_supervisor_sheet.py`

```python
def test_every_uart_tx_net_sits_on_a_pin_with_a_usart_tx_function():
    assert all(usart_tx_af(pad) for pad in mcu_pads_of({"ABD_IN"}))   # PA8 fails today if it has none
def test_pads_33_and_34_are_annotated_as_what_they_are_at_reset():
    assert annotation(33) == truth_from_json(33) and annotation(34) == truth_from_json(34)
def test_abd_out_fail_safe_pull_up_is_on_plus_5v():                     # DEFERRED (ABD05, 2026-12-05)
    assert pull_up_rail("ABD_OUT") == "+5V"                              # +5V_ABD today
def test_an_unpowered_sensor_reads_air_at_the_mcu():                     # DEFERRED (ABD05, 2026-12-05)
    # rail low corners from down_shift()'s docstring (Task 5b/5c): +5V 4.81, +5V_ABD 4.853, +3V3 3.17;
    # V_IH = 0.7 x +3V3's 3.50 V high corner. With "+3V3" here it would fail (R8).
    assert RAIL_LOW_V[pull_up_rail("ABD_OUT")] * divider_ratio("ABD_OUT", "ABD_OUT_MCU") >= 0.7 * 3.50
def test_arm_sw_reads_disarmed_with_the_mcu_pin_floating():
    # passes today; pins the reset state the firmware relies on: 100k ARM_SW_MCU->GND, two
    # inverter stages, and the sequencer's own pull-down on ARM_SW
    assert resistor_between("ARM_SW_MCU", "GND") and stages("ARM_SW_MCU", "ARM_SW") == 2
    assert resistor_between("ARM_SW", "GND")
def test_cfg_pulse_and_overflow_clear_idle_safe_with_the_mcu_pin_floating():
    assert stages("CFG_PULSE_MCU", "CFG_PULSE") == 1 and resistor_between("CFG_PULSE_MCU", "GND")
    assert stages("QUEUE_OVERFLOW_CLR_N_MCU", "QUEUE_OVERFLOW_CLR_N") == 1
```

Run: `python3 -m pytest tests/test_supervisor_sheet.py -q`
Expected: the USART test fails if PA8 has no USART TX; the pad-annotation test and the pull-up
test fail. *(The two pull-up tests are written only when Step 5 is taken up; deferred
2026-12-05.)* The ARM_SW and CFG tests pass already: they pin, they do not drive. **`ARM_SW` has a
hardware pull, so no part is added for it.**

- [x] **Step 3: Settle pads 33 and 34**
  - Read DS12991 and RM0454 (`SYSCFG_CFGR1`, `PA11_RMP`/`PA12_RMP`) for what each pad is at
    reset.
  - Correct the annotation in `_MCU_PIN_MAP` and `_place_mcu`'s docstring.
  - Record whether the firmware uses the remap. Prefer no remap.

- [x] **Step 4: Choose the pins, by these rules**
  - **Two different USARTs**, one TX for `ABD_IN` and one for `STATUS_TX_MCU`. The G030 has
    USART1 and USART2; confirm both, and the TX pins of each.
  - **For `STEP_TAP_MCU`:** a TIM1 or TIM3 input that can clock the counter externally (ETR, or
    TI1/TI2 in external clock mode 1). TIM14/16/17 have no slave mode; confirm.
  - **No SWD pins.** PA14 is also BOOT0, so check its boot behaviour too.
  - **No pin that needs the remap,** if a free one serves.
  - **Plain GPIO** for the gate, QUIET and button inputs.
  - **Candidates to confirm, not findings:** PA2 for USART2_TX (freed by Task 9c), PB6 for
    USART1_TX, and PB4/PB5/PD2 for TIM3.
  - **PA1 and PA7 are taken** (Step 9e: `PACK_A_ADC`, `PACK_B_ADC`, analog inputs, reporting
    only). Do not reassign them.
  - Move `ABD_IN` now. Record the reserved pins and their AFs in `part-selection.md`.

- [ ] **Step 5: Move ABD_OUT's pull-up to `+5V`** — **DEFERRED with the ABD05 (2026-12-05);
  parent §6.4 precondition (b).** When taken up, the measurement below is precondition (c), and
  must also cover the second back-power path the manual implies: ABD-IN's 10 kΩ pull-up to
  the sensor's own +5 V, with `ABD_IN` idling high (research note
  `research-abd05-74hc74.md` §1(c)).
  - Change `down_shift(..., fail_safe_pullup_net="+5V")` and update `_place_abd05`'s FAIL-SAFE
    text and NOTE8 with R8's reason.
  - **The current into an unpowered sensor, and any back-powering:** read Task 5d's report
    (`.superpowers/sdd/2026-09-12-wl-juicer/task-5d-report.md`) for what it established.
    - With QUIET off, +5V flows through 10 kΩ into ABD_OUT, and from there through the sensor's
      output structure into `+5V_ABD` and U3's divider.
    - State the current and the voltage `+5V_ABD` rises to.
    - Read SONOTEC's ABD05 sheet for the output stage. If it is unpublished, say so, and add
      the measurement to the parent §12 start-up row (Task 9).

- [ ] **Step 6: The VBAT measurement's error budget**
  - Compute the worst-case error at 6.55 V of the reading `vbat_mv_from_adc` produces. The
    terms are:
    - the three-resistor string (10 kΩ power sheet + 20 kΩ + 10 kΩ), at the tolerance the
      sheet's values carry (the sheet states none; take the 1 % the project uses for E96
      parts, and say so);
    - the ADC's TUE;
    - `VREFINT_CAL`'s accuracy and VREFINT's temperature drift over lab ambient (25 ± 15 °C);
    - the 1 s filter's quantisation.
  - **Requirement:** threshold − error − 135 mV ≥ 6.4 V (134 mV before Step 9e; the increment
    over the 50 % hold through the fuse, ideal-diode FET and Q1, parent §5.4). That leaves
    **15 mV** for the error, and 135 mV is itself a 25 °C, cold-fuse figure on an assumed
    100 mΩ for pack, plate and wiring (parent §5.4; §12 measures it per brand).
  - *(Ruled: F-R17 raised the cutoff to 6.70 V; see the outcome below.)*
  - **Expected outcome (Step 9e review 1, I-2): the 15 mV budget fails** on the ±15 mV VREFINT
    calibration error alone, before the string, TUE or quantisation. So the stop-and-escalate
    below is expected to apply; escalate with the computed budget rather than trimming terms
    to fit. `VBAT_OFF_MV` stays 6550 until the owner rules (R-L57).
  - **Jake decided (2026-11-07): the VBAT divider string becomes 0.1 % parts,** as Task 5c did
    for U3. Use kicad-happy:digikey to find stocked 0.1 % parts in the board's package.
  - Recompute the budget with them and the VREFINT calibration (expected ~±15 mV). If the
    requirement still fails, stop and escalate.
  - Put the budget in `part-selection.md`, and record the three resistors' new Value strings in
    the blast radius.

- [x] **Step 7: Regenerate, check and verify**
  - Regenerate in build order.
  - ERC 0/0.
  - Blast radius. Expected: one label (`ABD_IN`'s pin) and the three VBAT string resistors'
    Value strings (now 0.1 %, Jake), plus note text; nothing else. *(The pull-up's rail on
    sensors is no longer expected to change: Step 5 is deferred.)*
  - kicad-happy analyzers before and after.
  - `python3 -m pytest tests/test_supervisor_sheet.py tests/test_netlist.py -q`, then the suite.

- [x] **Step 8: Update parent §6.4** (the pull-up rail and why), then **commit**. *(With Step 5
  deferred, parent §6.4 needs no pull-up edit now; record the pins only. Drop "ABD_OUT pulled
  up to +5V" from the commit message.)*

```bash
git add hardware/ tests/test_supervisor_sheet.py docs/superpowers/specs/2026-09-12-wl-juicer-design.md
git commit -m "hardware: MCU pins checked against DS12991, ABD_IN on a USART TX, ABD_OUT pulled up to +5V; ARM_SW's reset state pinned"
```

**Done (Task 8, 2026-12-06).** Steps 1–4, 7 and 8 are done; Step 5 is deferred with the ABD05;
Step 6 was escalated and the owner ruled (F-R17).
- **Pins:** `ABD_IN` moved from PA8 (no USART function, DS12991 Rev 6 Table 13) to PB6,
  USART1_TX. Pads 33/34 are annotated PA11/PA12, their reset functions, with no remap.
  Reserved: PA2 `STATUS_TX_MCU` (USART2_TX), PD2 `STEP_TAP_MCU` (TIM3_ETR), PB14
  `ARM_GATE_TAP_MCU`, PB15 `TUBE_RESET_N`. `QUIET_TAP_MCU` is deferred. RM0454 Rev 5 was fetched
  from st.com. Everything is in `hardware/part-selection.md` §10 and
  `hardware/mcu/stm32g030c8_pins.json`.
- **ARM's reset state:** PB0 is an analog input with no pull from reset (RM0454 GPIOx_MODER and
  GPIOx_PUPDR), so `ARM_SW` idles LOW through the 100k and two stages. The test pins it.
- **Step 6 (escalated):** R12/R90/R91 are now 0.1 % (ERA-3AEB). The worst case at 6.55 V is
  114.8 mV linear (46.7 mV RSS) against ~10 mV left after §5.4's warm-FET and fuse terms. The
  `VREFINT_CAL` term alone is 21.8 mV, not the ±15 mV expected. `part-selection.md` §10.6 has the
  table and three options.
- **Step 6 outcome, ruling F-R17 (owner, 2026-12-06): option 1, with no hardware change.**
  - `VBAT_OFF_MV` 6550 → 6700 and `VBAT_ON_MV` 6750 → 6900, keeping the 200 mV band.
  - The budget is 114.8 mV linear, or 141.3 mV with the inferred ST calibration-acquisition term.
    So 6400 + 135 + 5 + 141.3 needs about 6690 mV, and 6700 is the owner's choice. At 6.70 V the
    error is 143.9 mV, and 6700 − 135 − 5 − 143.9 = 6416 mV ≥ 6400 mV. That holds for the MCU and
    the string at an interior temperature of 40 °C or less, and for 1000 h or less of VREFINT
    drift (ruling F-R18; parent §12's thermal row and §9's meter check test both conditions).
  - The runtime cost is unpriced, because no NP-F discharge curve is published. Parent §12 row 2
    now logs Ah to 6.70 V per brand, and §7.4 carries the note.
  - The pack-sense strings stay 1 %: they are reporting only and carry no authority.
- **Blast radius:** `ABD_IN`'s pad (28 → 45) and three Value strings, plus note text. ERC 0/0.
- **Fix round 1, ruling F-R18 (Task 8 review 1).**
  - **I-1:** `CFG_PULSE_MCU` moved from PB11 (pad 23) to PB12 (pad 24). In the system-memory
    boot loader PB11 is I2C2_SDA with a pull-up (AN2606 Rev 71 Table 106), which drove the
    witness LOW, "armed, healthy, idle". The pin JSON now marks the eight loader pads and states
    the rule: no output whose idle level is load-bearing sits on one. PB0 and PB2 were checked
    and are clear. `tests/test_supervisor_sheet.py` enforces it. Parent §12 has a new bring-up
    row for an empty-flash boot and for a reset after first programming. Net diff: that one pin.
  - **I-2:** "6416 ≥ 6400" is stated with its conditions everywhere it appears: an interior
    of 40 °C or less, and 1000 h or less of VREFINT drift. Parent §12's thermal row feeds the
    measured interior back into the budget. Parent §9 compares `vbat=` against a meter at each
    tube change. O-1's line is 141 mV.
  - **M-1:** PB6's loader pull-up against a powered ABD05 is parent §6.4 precondition (h).
    Task 14's PB14 pull-down carries the same clause.
  - **M-2:** the test asserts R94. **M-3:** three stale references are fixed. **M-4:** the
    budget is computed from its terms (`vbat_error_terms_mv`).

---

### Task 9: The one-way taps: STEP and the ARM gate (QUIET deferred) **[agent]**

> **2026-12-05: the `QUIET` tap is DEFERRED with the ABD05** (Jake). This task builds two taps,
> `STEP` and the ARM gate; both serve the first build and stay. `QUIET_TAP` is parent §6.4's
> precondition (a), with Task 3. Everything below that names `QUIET_TAP`, `QUIET_TAP_MCU` or
> `quiet_asserted_from_level`, and the two `QUIET`/ABD05 §12 rows in Step 5, waits for the
> sensor. The counts change with it: the sequencer's `CONTRACT_NETS` goes 14 → 16, the sensors
> sheet's `CONSUMES` goes **10** → 12 (it has been 10, with `QUIET`, since Task 5d's `fdf6b68`;
> the "9" below predates that), and the main plan's contract-net count goes 23 → 25.

**Files:**
- Modify: `hardware/gen/gen_juicer_sequencer.py` (the buffers, and `CONTRACT_NETS` gains
  `STEP_TAP`, `ARM_GATE_TAP` and `QUIET_TAP` as produced; `QUIET_TAP` deferred),
  `hardware/gen/gen_juicer_sensors.py` (`CONSUMES` gains them; `_MCU_PIN_MAP`; a down-shift if
  they are 5 V)
- Modify: `tests/test_netlist.py`, `tests/test_supervisor_sheet.py`
- Modify: `wl_juicer/supervisor.py`. The docstrings of `gate_open_from_level` and
  `quiet_asserted_from_level` cite the built circuit.
- Modify: the main plan's net-naming section (23 → 26 contract nets; 25 while `QUIET_TAP` is deferred); parent §12 (new rows)
- Modify: the generators' own count assertions. The sequencer's
  `assert len(CONTRACT_NETS) == 14` becomes 17, and the sensors sheet's `assert len(CONSUMES) == 9`
  becomes 12. *(2026-12-05: with `QUIET_TAP` deferred, 14 → 16 and 10 → 12; see the note at
  the top of this task.)*

**Skills (Skill tool):**
- **kicad-happy:datasheets:** the buffer's input tolerance, pin types and propagation, and the
  74HC165 if it is touched.
- **kicad-happy:digikey:** stock, only if a new part is needed.
- **kicad-happy:kicad:** the analyzers.

If any cannot run, state its error in the report.

**Interfaces:**
- Consumes:
  - Task 8's JSON and reserved pins;
  - Task 2's `gate_open_from_level` (non-inverting; a broken tap reads LOW);
  - Task 3's `quiet_asserted_from_level` (likewise; deferred with Task 3).
- Produces: contract nets `STEP_TAP`, `ARM_GATE_TAP` and `QUIET_TAP` (deferred), made on the sequencer
  sheet. The sensors sheet consumes them as `STEP_TAP_MCU`, `ARM_GATE_TAP_MCU` and
  `QUIET_TAP_MCU` on the pins Task 8 reserved.

**Rules:**
- **Placement.** Each buffer goes on the sequencer sheet, beside the net it taps, because
  `STEP` is in the sensors sheet's `FORBIDDEN_NETS` and must stay there. Its output feeds only
  the MCU.
- **The ARM-gate tap reads `ARM_GATE_X`** (R1). Re-read `_place_control_logic` after Step 8g
  first, because the net may have moved or been renamed.
- **Choosing the buffer:**
  - First survey spare units on the sequencer and interface sheets as built after 8g, and use
    them.
  - A spare 5 V unit then needs `down_shift()` on the sensors sheet.
  - An inverting unit is used in pairs, so the tap stays non-inverting.
  - With fewer than two spares (three, once `QUIET` is taken up), add one 3-channel buffer at `+3V3` with 5.5 V-tolerant inputs
    (candidate: SN74LVC3G34). It must have an installed KiCad symbol. Confirm its tolerance with
    kicad-happy:datasheets and its stock with kicad-happy:digikey.
  - **The part's symbol pins must be typed input and output, never bidirectional.** The
    reachability walk's one-wayness rests on that.
- **Loads.** State the load each tap adds to its source, and confirm it is negligible against
  that source's fan-out.
- **The gate-level simulator.** `tests/test_witness_logic.py` builds its model from the same
  graph and checks `EXPECTED_PARTS`. A tap device must stay out of the model, because nothing
  in the witness path reads its output. If the device selection changes, update it deliberately
  and say why.

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_netlist.py
@pytest.mark.parametrize("tap,source,target", [
    ("STEP_TAP", "STEP", "STEP"), ("ARM_GATE_TAP", "ARM_GATE_X", "STEP")])
def test_a_resistor_in_place_of_a_tap_buffer_would_reach_the_step_path(graph, supervisor, tap, source, target):
    seen, _ = reachable(graph, supervisor[1], extra_edges=passive_between(tap, source))
    assert target in seen
def test_each_tap_is_driven_by_one_buffer_output_and_read_only_by_the_mcu(graph):
    assert all(drivers(t) == 1 and readers(t) <= mcu_side(t) for t in TAPS)
# test_the_supervisor_still_reaches_what_it_is_supposed_to: add the three *_TAP nets
# tests/test_supervisor_sheet.py
def test_the_taps_sit_on_the_pins_task_8_reserved():
    assert mcu_pin_of("STEP_TAP_MCU") in timer_external_clock_pins()
def test_the_taps_are_non_inverting():
    assert all(inversions(t) % 2 == 0 for t in TAPS)
```

Run: `python3 -m pytest tests/test_netlist.py tests/test_supervisor_sheet.py -q`
Expected: FAIL, because the tap nets do not exist.

- [ ] **Step 2: Survey spares, choose the buffer, place it.** Regenerate in build order, then
  ERC 0/0.
- [ ] **Step 3: Run the netlist, sheet, witness-logic and timed-model tests.**
  `python3 -m pytest tests/test_netlist.py tests/test_supervisor_sheet.py tests/test_witness_logic.py tests/test_timed_model.py -q -n auto`.
  Expected: all pass. The welfare walk stays green, and every negative control reaches its
  target.
- [ ] **Step 4: Check the change.**
  - Blast radius: sequencer and sensors only; on the other sheets, nothing but refdes churn,
    stated.
  - kicad-happy analyzers before and after.
  - Update the main plan's "23 contract nets" line to 26, giving the reason. *(25 while the
    `QUIET` tap is deferred.)*
- [ ] **Step 5: Add the parent §12 rows**, each with its negative control:
  - **The ARM-gate tap follows the gate.** Armed, press PRIME. Within 50 ms the status line
    shows `armed=0 why=gate`. On release, the witness record decodes Fault then
    ConfigAnnouncement before the box re-arms.
    *Negative control:* short `ARM_GATE_TAP_MCU` to GND; the box never arms and reports
    `why=gate`.
  - **The STEP tap counts commanded motion.** 100 one-revolution doses raise `revs` by exactly
    100. Then 10 s of PURGE raises it by 50 (±1).
    *Negative control:* lift the buffer's input (or hold the timer's pin LOW); `revs` must not
    move across 10 doses.
  - *(Deferred with the ABD05, 2026-12-05.)* **The QUIET tap follows QUIET.** Scope `QUIET` and `QUIET_TAP_MCU` across a dose; they
    agree within 1 µs.
    *Negative control:* force `QUIET_SW` high; the tap reads HIGH with no dose.
  - *(Deferred with the ABD05, 2026-12-05; parent §6.4 preconditions (c) and (e) record what
    it must measure, including the manual's ~1.5 s start-up.)* **The ABD05's start-up time,
    which sets `ABD_STARTUP_BLANK_MS`.**
    - Sensor fitted, liquid-filled channel: scope `+5V_ABD` and `ABD_OUT` across a QUIET
      release.
    - Record the time from `+5V_ABD` reaching 4.80 V to `ABD_OUT` settling, and what it does
      before then.
    - Repeat with air in the channel.
    - Set `ABD_STARTUP_BLANK_MS` to at least twice the worst settling time measured, and never
      below a time at which the output is still moving.
    - Also record Task 8's back-powering measurement here.

    *Negative control:* with air, the output must settle HIGH. A capture that settles LOW for
    both is not measuring the sensor.
- [ ] **Step 6: Run the suite, then commit**

```bash
git add hardware/ tests/ wl_juicer/supervisor.py docs/
git commit -m "hardware: one-way taps of STEP and ARM_GATE_X into the supervisor; reachability negative controls; parent 12 rows"
```

**Done (Task 9, 2026-12-06).** Steps 1–6 are done for `STEP` and the ARM gate; the `QUIET` tap
and its two §12 rows wait for the ABD05.
- **Survey of spares (after 8g).** The sequencer sheet has one spare unit, a 74HC123 monostable.
  The interface sheet has four spare SN74HCT14D inverters (units 3–6 of its input Schmitt). Those
  would make two non-inverting taps, but they are off the sequencer sheet. Their package is
  already in `test_witness_logic.py`'s model through NEAR's `ENC_Z_N`. They run from +5 V, and a
  33k/47k down-shift's ~19 kΩ source against PB14's 25–55 kΩ internal pull-down (DS12991 Rev 6
  Table 48) would pull a HIGH to ~1.5 V. So none was usable, and the fallback was taken.
- **The buffer:** one TI SN74LVC3G34DCTR (SCES366L, Oct 2015; SM8, `SSOP-8_2.95x2.8mm_P0.65mm`)
  at +3V3 on the sequencer sheet, beside the control row. Unit 1 takes `STEP` → `STEP_TAP`;
  the 2A/2Y unit takes `ARM_GATE_X` → `ARM_GATE_TAP`. The 3A/3Y unit is kept for `QUIET_TAP`,
  with its input at GND. The datasheet gives inputs to 5.5 V at any VCC (§6.3), Ioff (§6.5) and
  tpd ≤ 4.1 ns (§6.6). The installed `74xGxx:74LVC3G34` symbol types every pin input or output.
  DigiKey 296-13285-1-ND: Active, 11 639 in stock, $0.91 at 1 (2026-12-06).
  - On the sensors sheet, 1 kΩ in series feeds each MCU pin: PD2 (TIM3_ETR) and PB14. The MCU
    sees +3V3 levels, so Task 14's internal pull-down on PB14 is allowed.
  - A 100 kΩ from `ARM_GATE_X` to GND makes a tap open at the buffer's input read closed.
  - `74xGxx` is now registered in `hardware/juicer/sym-lib-table`.
- **Counts:** the sequencer's `CONTRACT_NETS` 15 → 17 (it was 15 since Step 9e's `HOLD`, not the
  14 above). The sensors sheet's `CONSUMES` 12 → 14 (12 since Step 9e's pack taps). The main
  plan's count is 23 → 25.
- **Net diff (refdes masked):** `STEP`, `ARM_GATE_X`, `STEP_TAP`, `ARM_GATE_TAP`,
  `STEP_TAP_MCU`, `ARM_GATE_TAP_MCU`, `+3V3` and `GND`, and nothing else. ERC 0/0.
- **Refdes churn:** none on power, interface, or the sequencer's existing parts. The new parts are
  U50, C79 and R57 (sequencer) and R108/R109 (sensors). Everything on drive and sensors moves up
  one:
  - drive: U50–U52 → U51–U53, C79–C89 → C80–C90, R57–R84 → R58–R85;
  - sensors: U53–U55 → U54–U56 (the MCU is now **U56**; the QUIET inverter is U55 unit 5),
    C90–C97 → C91–C98, R85–R106 → R86–R107 (VBAT_ADC's 10k is now R92, its 20k R91;
    `CFG_PULSE_MCU`'s pull-down R97; `QUEUE_OVERFLOW_CLR_N_MCU`'s R95).
  - Live citations in code, tests, the SPICE bench and `part-selection.md` were updated. Earlier
    review records in this plan keep the numbers they were written with.

---

### Task 10: The isolated status link, and the tube-reset button **[agent]**

**Files:**
- Modify: `hardware/gen/gen_juicer_sensors.py` (the isolator, the connector, the switch, two
  pins), `hardware/gen/gen_wl_juicer_lib.py` / `gen_wl_juicer_footprints.py` (only if no
  installed symbol or footprint fits)
- Modify: `tests/test_supervisor_sheet.py`, `tests/test_netlist.py`
- Modify: `hardware/part-selection.md`; parent spec §7.2 (the status cable's entry), §7.4 (the
  isolator's current) and §12 (new rows)

**Skills (Skill tool):**
- **kicad-happy:datasheets:** the isolator, the connector and the switch.
- **kicad-happy:digikey:** stock and price for all three, and the cable.
- **kicad-happy:kicad:** the analyzers.

If any cannot run, state its error in the report.

**Interfaces:**
- Consumes: Task 8's reserved `STATUS_TX_MCU` and `TUBE_RESET_N` pins.
- Produces nets:
  - `STATUS_TX_MCU` (MCU → isolator input);
  - the isolated domain `STATUS_TXD_ISO`, `STATUS_VCC_ISO` and `GND_ISO`;
  - `TUBE_RESET_N` (pull-up, switch to GND, pressed = LOW, matching Task 4's
    `tube_reset_pressed_from_level`).

**Rules:**
- **The isolator:**
  - single-channel and unidirectional, box → host;
  - box side on `+3V3`;
  - host side accepting both 3.3 V and 5 V (an adapter's VCC pin can be either);
  - its output defaults HIGH (UART idle) when the box side is unpowered;
  - functional isolation, with the barrier rating stated.
- **The connector:** pins `STATUS_VCC_ISO`, `STATUS_TXD_ISO`, `GND_ISO`; a shielded part whose
  shell lands on `CHASSIS` as the BNC shells do (`gen_juicer_interface.py`).
- **The cable:** three cores plus an overall shield. The shield is bonded at the box end only;
  at the computer it is cut back and insulated, never on the adapter's ground. Routed with the
  coaxes.
- **No receive path:** no pin of the connector may reach an MCU pin.
- **The switch:** a tactile switch, `TUBE_RESET_N` with 10 kΩ to `+3V3` and 100 nF to GND
  (as built, review 1 M-9: those three on `TUBE_RESET_SW`, which reaches the pin through 1 kΩ).
  Recessed inside the lid, it needs a note for the main plan's Task 12 (floorplan) and
  Task 14 (chassis); Task 17 adds it.
- **Battery cost:** state the isolator's box-side current, quiescent and at 115200 baud, against
  parent §7.4's budget, in the form Task 5b used (mA, mW, % of the average draw).

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_supervisor_sheet.py
def test_the_isolated_side_has_no_dc_path_to_gnd_or_chassis():
    assert not passive_reach({"STATUS_VCC_ISO", "STATUS_TXD_ISO", "GND_ISO"}) & {"GND", "CHASSIS", "+3V3"}
def test_the_status_connector_shell_is_on_chassis_and_nothing_else_is():
    assert shell_net(status_conn) == "CHASSIS"
def test_the_tube_reset_button_reads_low_when_pressed():
    assert resistor_between("TUBE_RESET_N", "+3V3") and switch_between("TUBE_RESET_N", "GND")
# and Task 8's test_every_uart_tx_net_sits_on_a_pin_with_a_usart_tx_function now covers
# {"ABD_IN", "STATUS_TX_MCU"}, on two different USARTs
# tests/test_netlist.py
def test_nothing_on_the_status_connector_reaches_the_mcu(graph, supervisor):
    seen, _ = reachable(graph, ["STATUS_TXD_ISO", "STATUS_VCC_ISO", "GND_ISO"], rails=RAILS | {"GND_ISO"})
    assert not seen & set(supervisor[1])
```

Run: `python3 -m pytest tests/test_supervisor_sheet.py tests/test_netlist.py -q`. Expected:
FAIL, because the nets do not exist.

- [ ] **Step 2: Choose the parts.** Use **kicad-happy:datasheets** for the isolator's channel
  direction, default output, supply ranges, current and barrier rating, and
  **kicad-happy:digikey** for stock and price of the isolator, connector, switch and cable.
  Record the choices and their citations in `part-selection.md`.
- [ ] **Step 3: Place, regenerate, check.**
  - Place the parts; regenerate in build order; ERC 0/0.
  - Blast radius: sensors only.
  - kicad-happy analyzers before and after.
  - Run the two test files, then the suite.
- [ ] **Step 4: Update the parent spec**
  - §7.2: "the status cable enters the way the coaxes do; shield bonded at the box only".
  - §7.4: the isolator's current.
  - **§12 rows**, with negative controls:
    - **No DC path from the computer's ground to the box.** With the cable attached and the
      adapter plugged into the task computer, measure the adapter's GND (and its USB shell) to
      the box's chassis, and to internal 0 V. Both must read open (OL on a DMM whose top range
      is ≥ 40 MΩ).
      *Negative control:* bridge 1 MΩ from the adapter's GND to chassis; the reading must show
      it. (Internal 0 V ↔ chassis is itself 1 MΩ ∥ 10 nF, so a meter that cannot see 1 MΩ
      cannot enforce this row.)
    - **The box behaves the same with the cable attached or absent.** Deliver 20 doses with the
      cable absent, attached with the adapter unpowered, and attached and powered. The three
      witness records decode identically.
      *Negative control:* with the bypass link fitted in one run, the capability flag must
      differ, which shows the comparison can see a difference.
    - **The tube reset.**
      - A 1.5 s press does not reset.
      - A 2.5 s press shows `revs=0` in the next line.
      - The count survives a power cycle and a release-mode reflash.

      *Negative control:* a press of 10 s resets once.
- [ ] **Step 5: Commit** with `-m "hardware: isolated one-way status UART (shield at the box only), tube-reset button; parent 7 and 12"`.

---

## Track F-3: the C policy core

### Task 11: The C core's pure functions, a host library, and exhaustive vectors **[agent]**

**Files:**
- Create: `firmware/Makefile`, `firmware/core/wlj_core.h`, `firmware/core/wlj_levels.c`,
  `firmware/core/wlj_arm.c`, `firmware/core/wlj_frame.c`, `firmware/core/wlj_report.c`
- Create: `tests/ccore.py`, `tests/policy_vectors.py`, `tests/test_c_core_pure.py`
- Modify: `.gitignore` (`firmware/build/`)

**Interfaces:**
- Consumes: every pure function in `wl_juicer/supervisor.py` and `wl_juicer/status_link.py`
  (Tasks 1–7).
- **Produces in C** (`wlj_core.h`, C11, no libc beyond `<stdint.h>`, `<stdbool.h>`, `<stddef.h>`,
  and compiled with `-ffreestanding` too):
  - types: `wlj_config_t {uint8_t revs; bool air_fitted, float_fitted;}`, `wlj_segment_t
    {uint8_t level; uint16_t ms;}`, and `wlj_arm_inputs_t` mirroring `ArmInputs`, with
    `dip_preset_steps` as `uint16_t`;
  - `uint16_t wlj_preset_from_samples(uint16_t)`, `bool wlj_preset_is_legal(uint16_t)`;
  - `uint8_t wlj_withheld_by(const wlj_arm_inputs_t *)`, `bool wlj_should_arm(const wlj_arm_inputs_t *)`;
  - `int wlj_config_frame(const wlj_config_t *, uint8_t gen, wlj_segment_t *out, int cap)`,
    which returns the count, or −1 for an illegal generation;
  - `int32_t wlj_vbat_mv_from_adc(uint16_t vbat_raw, uint16_t vrefint_raw, uint16_t cal)`, which
    returns −1 for None and uses `uint64_t` intermediates;
  - `uint8_t wlj_crc8(const uint8_t *, size_t)`;
  - `wlj_report_t {uint32_t seq; bool armed; uint8_t why; int32_t vbat_mv; uint32_t revs; uint32_t ovf; uint8_t gen; char cfg[19];}`,
    mirroring `StatusReport`, with `vbat_mv` −1 for none;
  - `size_t wlj_config_text(const wlj_config_t *config_or_null, uint16_t preset_steps, char *buf, size_t cap)`;
  - `size_t wlj_format_report(const wlj_report_t *, const char *fw, char *buf, size_t cap)`,
    with hand-written integer formatting and no `printf`;
  - the level-meaning and MCU-level functions, one each, with the Python's names prefixed `wlj_`;
  - `void wlj_constants(wlj_constants_t *)`, which exports every shared constant.
- **Produces in Python:**
  - `tests/ccore.py`: `load_core() -> ctypes.CDLL`, which runs `make -C firmware host` once per
    session, plus ctypes `Structure` mirrors. Each one is checked against an exported
    `wlj_sizeof_*()`.
  - `tests/policy_vectors.py`: `preset_vectors()`, `arm_input_vectors()`, `frame_vectors()`,
    `vbat_vectors()`, `crc_vectors()` and `report_vectors()`.
- **`make -C firmware host`** builds `firmware/build/host/libwlj_core.{so,dylib}` with
  `cc -std=c11 -Wall -Wextra -Wconversion -Werror -O2 -fPIC -shared`.
- **Task 4 review 1, H-2:** `steps` is a uint32 (21.47 M revolutions), `stored_revs * 200` must
  fit, and `count` must be bounded: saturate or wrap, the same in Python and C; mount clamps.
- **Task 6 review 1:** add `bool ovf_stuck` to `wlj_report_t`; size `cfg` for the longest text,
  `1rev,noair,nofloat`, 18 bytes plus the terminator (`char cfg[19]` at least); saturate the
  32-bit `revs` and `ovf` as `_status_line` does; copy `report_why` exactly, its `why == 0` →
  `announcing` clause included, and the reasons collected since the last line (`report_seen`
  in `wlj_state_t`, cleared on a sent line, never read by the arming); check the `fw` version string against `[0-9A-Za-z.+_-]{1,32}` at build time; and write
  the pins (`arm`, `cfg`, `clr`) before formatting the line; a format that does not fit gives
  `report_len = 0` and touches nothing else.

- [ ] **Step 1: Write the failing tests** in `tests/test_c_core_pure.py`

```python
def test_every_shared_constant_has_the_same_value_in_c_and_python(core):
    assert c_constants(core) == python_constants()   # lead, tail, terminator, thresholds, blanks...
def test_every_one_of_the_65536_dip_words_decodes_identically(core):
    assert all(core.wlj_preset_from_samples(pack_samples(cascade_read(w))) == w for w in range(1 << 16))
def test_preset_legality_agrees_on_every_uint16(core):
    assert all(bool(core.wlj_preset_is_legal(s)) == preset_is_legal(s) for s in range(1 << 16))
def test_withheld_by_agrees_on_every_arm_input_combination(core):
    assert all(c_withheld(core, i) == withheld_by(i) for i in arm_input_vectors())
def test_every_frame_agrees_segment_for_segment(core):          # 16 configs x 8 generations
    assert all(c_frame(core, c, g) == [(l, int(d)) for l, d in config_frame(c, g)] for c, g in frame_vectors())
def test_vbat_conversion_agrees_bit_for_bit(core):
    assert all(c_vbat(core, *v) == (-1 if (p := vbat_mv_from_adc(*v)) is None else p) for v in vbat_vectors())
def test_crc8_and_report_lines_agree_byte_for_byte(core):
    assert all(c_format(core, r) == format_status_line(r) for r in report_vectors())
def test_the_core_compiles_freestanding_for_cortex_m0plus():
    assert run(["arm-none-eabi-gcc", "-mcpu=cortex-m0plus", "-mthumb", "-ffreestanding", "-std=c11",
                "-Wall", "-Wextra", "-Werror", "-c", *CORE_SOURCES]).returncode == 0
```

Run: `python3 -m pytest tests/test_c_core_pure.py -q`. Expected: FAIL, because `firmware/Makefile`
does not exist.

- [ ] **Step 2: Implement the C** to make them pass, writing the functions in the order the tests
  name them.
- [ ] **Step 3: Run.** `python3 -m pytest tests/test_c_core_pure.py -q -n auto`. Expected: all
  pass. Note the run time.
- [ ] **Step 4: Prove a divergence fails.** Change `WLJ_VBAT_OFF_MV` to 6699 (one under 6700, ruling F-R17), and change one
  segment of the generation field. Each must fail its test, with a message that names the first
  differing vector. Revert.
- [ ] **Step 5: Commit** with `-m "firmware/core: the pure policy functions in C, agreeing with the Python on every vector (all 65536 DIP words)"`.

---

### Task 12: The C tick, scenario vectors, and the policy fingerprint **[agent]**

**Files:**
- Create: `firmware/core/wlj_monitors.c`, `firmware/core/wlj_tick.c`,
  `firmware/core/policy_generations.json`, `tests/test_c_core_tick.py`
- Modify: `firmware/core/wlj_core.h`, `tests/ccore.py`, `tests/policy_vectors.py`,
  `wl_juicer/supervisor.py` (`POLICY_GENERATION = 1`)

**Interfaces:**
- Consumes:
  - Task 11's functions;
  - `supervisor_tick`, `SupervisorState.at_power_up`, `RawInputs`, `TickOutputs` and
    `BuildInfo` (Tasks 1–7);
  - `SCENARIOS` (Tasks 1–7).
- **Produces in C:**
  - `wlj_build_t {uint8_t policy_generation; const char *fw_version;}`;
  - `wlj_raw_t`, mirroring `RawInputs` field for field;
  - `wlj_out_t`, mirroring `TickOutputs`, with `report[WLJ_REPORT_MAX_LEN]`, `report_len`,
    `persist` and `persist_revs`;
  - a fixed-size `wlj_state_t`;
  - `void wlj_init(wlj_state_t *, uint32_t now_ms, uint32_t stored_revs, uint16_t vrefint_cal)`;
  - `void wlj_tick(wlj_state_t *, const wlj_raw_t *, uint32_t now_ms, const wlj_build_t *, wlj_out_t *)`.
    **Amended by Task 13 fix round 2 (ruling F-R24):** `wlj_tick` is the host's tick, the one
    every vector and the fingerprint run: the policy half and then the whole status line
    formatted at once into `out->report`. The platform calls the two halves instead:
    `void wlj_tick_policy(wlj_state_t *, const wlj_raw_t *, uint32_t now_ms, const wlj_build_t *, wlj_out_t *, wlj_line_t *)`
    (pins, arming, monitors, persist; it snapshots the `wlj_report_t` of a due line into an
    idle `wlj_line_t`, and formats none of it) and
    `void wlj_report_step(wlj_line_t *, size_t sent)` (after the kick: `WLJ_REPORT_CHUNK`
    bytes of the line a pass, then frees the line once `sent` reaches its length). A line due
    while the line is busy waits, its reasons kept in `report_seen`;
  - `uint8_t wlj_policy_generation_release(void)`.
- **Produces in Python:**
  - `policy_vectors.scenario_vector(name: str) -> Vector`, and `scenario_vectors()` over every
    name. Each is one vector per `SCENARIOS` entry, recording the raw inputs the board model fed
    and the outputs it got, tick by tick.
    - `Vector(name, start_ms, stored_revs, vrefint_cal, build, ticks: list[tuple[int, RawInputs]], expected: list[TickOutputs])`;
    - `BoardModel.ticks` holds an `McuReset(now_ms)` wherever `reset_mcu()` ran (Task 1 review 1,
      M-1). `scenario_vector` must run `wlj_init` again there, or refuse the scenario; it must never
      replay past one as if it were a tick;
  - `tests/ccore.py: first_divergence(core, v: Vector) -> str | None`. It runs `wlj_init`, then
    `wlj_tick` per tick, and names the first tick, field and both values that differ;
  - `random_vectors(seed: int, n: int, ms: int, generation: int | None = 0)`, from seeded
    random inputs, ticks spaced 1–3 ms (with punctual and rarely-late spacings mixed in, since
    uniform 1–3 ms spacing never gets past a lead: review 1, M-3), and some vectors starting at
    2³² − 5000 ms;
  - `policy_fingerprint() -> str`: sha256 of canonical JSON (`sort_keys=True,
    separators=(",", ":")`). It covers the `withheld_by` table, the legal presets, all 16 frames
    at generation 0, and the `arm_sw_mcu`/`cfg_pulse_mcu` change lists that `supervisor_tick`
    gives, open loop at generation 0, on the **frozen** inputs of
    `tests/policy_fingerprint_inputs.jsonl.gz` (Task 12 review 1, I-1; ruling F-R22):
    - those inputs are every scenario vector, every edge vector and
      `random_vectors(seed=1, n=20, ms=20_000)`, one `--dump` record each without its outputs.
      20 s, because since F-R14 a good box first arms at the replay's end, 8160 ms; the
      original 5000 ms vectors never armed, and the fingerprint moved for 5 of 20 policy
      mutants;
    - they are recorded only by `python3 -m tests.policy_vectors
      --record-fingerprint-inputs`, and committed. A generator, scenario or board-model edit
      therefore cannot move the fingerprint: only a change to what `supervisor_tick` does with
      the same inputs can. Recording again is a deliberate step, visible in the diff with the
      new hash;
    - a test replays them and requires that most runs arm;
  - `python3 -m tests.policy_vectors --dump PATH`, which writes JSON Lines in the format under
    "Decisions" above.

**Approach:** mirror `supervisor_tick` function for function and in the same order; the Python
is the specification. State is plain fields; the frame is regenerated from the config and a
segment index, not stored as a list. A divergence fails with the scenario name, the tick, the
field and both values.

- **Task 5 review 1, H-2:** `McuReset` does not carry `vrefint_cal`; take it from the board, as
  `replay` does. Cover the calibration boundaries and the three implausible-reading scenarios.
  `vbat_mv_from_adc` needs a uint64 numerator.
- **Task 7 review 1, I-1 (ruling F-R10):** mirror `frame_advance`. The frame is played from a
  segment index and the tick that segment started on, and a segment ends on the first tick
  at least its width after that tick, so a stall lengthens the segment it ends and never
  shortens a later one. Include vectors with a stall of 1-103 ms inside the last config pulse,
  and inside the lead, a field gap and the terminator.
- **Task 7 fix round 1b (ruling F-R11a):** mirror `abandon_frame` and `last_tick_ms`,
  including the LOW counted from the tick its LOW run began and the 250 ms gap rule. Add the
  two abandon scenarios' vectors and stalls past 250 ms in a field gap and the tail.
- **Task 7 fix round 2 (ruling F-R11c):** mirror `in_the_tail`: a late tick in the tail
  returns the player unchanged. Include vectors with a late tick inside the tail (2, 725 and
  1449 ms in) and past its end by 1-300 ms.
- **Task 7 fix round 2b (ruling F-R12a):** mirror `TICK_GAP_BOUND_MS`, `long_gap` and
  `replay_after_a_long_gap`: the mark is set before the abandon, on any gap over 103 ms while
  a frame plays, carries through abandons, and turns the attempt's end into a replay from
  the lead. Vectors: a gap of exactly 103 and 104 ms in the tail, a 300 ms stall in a field
  gap (`one_stall_past_the_bound_in_a_field_gap`), and both storm scenarios.
- **Task 7 fix round 3 (rulings F-R14, F-R15):** mirror `framed_since_power_up`: the first
  frame `loop_step` emits after `wlj_init` starts with `long_gap` set, and the gap of the tick
  that emits a frame is not read. In `abandon_frame`, a late tick in a marked attempt's first
  preamble pulse restarts the lead without the LOW. Vectors: `a_reset_in_the_first_frames_
  gen_field` and the eight reset points of `test_a_reset_anywhere_in_the_first_frame_*`, and
  a late tick 4 ms into a marked attempt's first pulse.
- **Task 4 review 1, H-2 (Python first):** bound `RevolutionMonitor.steps` (uint32; 21.47 M
  revolutions) and `OverflowMonitor.count`, saturating or wrapping, the same in Python and C.
  `at_power_up` and `wlj_init` clamp a `stored_revs` whose `* STEPS_PER_REVOLUTION` would not
  fit. Add a vector at the bound. (Handed on from Task 11, whose files did not include
  `supervisor.py`; Task 11 review 1, I-1.)
- **Task 6 review 1** (handed on from Task 11, which had no state or tick; Task 11 review 1,
  I-1):
  - saturate `revs` and `ovf` into `wlj_report_t` as `_status_line` does;
  - `report_seen` in `wlj_state_t`, cleared on a sent line and never read by the arming;
  - write `arm`, `cfg` and `clr` into `wlj_out_t` before formatting;
  - a `wlj_format_report` of 0 gives `report_len = 0`, does not advance `seq` or clear
    `report_seen`, and is a test failure in every vector, because the oracle cannot produce it.
- **Task 11 review 1, M-4: the core's sentinels, where the tick consumes them.**
  - The -1 from `wlj_vbat_reading` is None. It must never meet an unsigned threshold
    (`WLJ_VBAT_ON_MV` is `6900u`) in a comparison, where -1 promotes to 4 294 967 295 and reads
    as a full battery, nor be stored into an unsigned first (-Wsign-compare catches only the
    direct comparison).
  - A -1 or false from `wlj_frame_len`, `wlj_frame_segment` or `wlj_config_frame` is a
    fail-safe stop (ARM off, CFG idle HIGH), never cast to unsigned as a length.
  - A 0 from `wlj_config_text` or `wlj_format_report` is a divergence the vectors must flag.
  - The core narrows the oracle's domain only where the oracle's legal inputs never reach:
    revs outside 1..4 (frame and cfg text) and `vbat_raw` over 4095 (`wlj_vbat_mv_from_adc`).

- [ ] **Step 1: Write the failing tests**

```python
@pytest.mark.parametrize("name", sorted(SCENARIOS))
def test_every_scenario_agrees_tick_by_tick(core, name):
    assert first_divergence(core, scenario_vector(name)) is None
def test_random_input_sequences_agree(core):                      # includes wrap and jitter vectors
    assert [first_divergence(core, v) for v in random_vectors(seed=7, n=50, ms=10_000)] == [None] * 50
def test_the_state_fits_in_256_bytes(core):
    assert core.wlj_sizeof_state() <= 256
def test_release_generation_is_the_same_in_c_and_python(core):
    assert core.wlj_policy_generation_release() == POLICY_GENERATION and 1 <= POLICY_GENERATION <= 7
def test_the_policy_fingerprint_matches_the_recorded_generation():
    recorded = json.loads(Path("firmware/core/policy_generations.json").read_text())
    assert recorded[str(POLICY_GENERATION)] == policy_fingerprint(), (
        "arming policy changed: bump POLICY_GENERATION in wl_juicer/supervisor.py and "
        "firmware/core/wlj_core.h, and record the new fingerprint")
```

**Review 1 (ruling F-R22).** The fingerprint is defined above (I-1). The edge vectors add a gap
of 104 and 150 ms into the first preamble pulse of the unmarked replay (F-R12a's order: the mark
before the abandon) and windows of exactly 99, 100 and 101 rested samples (I-2); a 2.6 s tube
press across 2³², and the overflow latch set 3 and 1 ms before it (M-5). The coverage guard
requires a gate closed on a playing frame, an abandon past the lead, a frame across the wrap,
an overflow clear and a tube reset (M-5). The core's release generation is
`WLJ_POLICY_GENERATION_RELEASE`, apart from the build's (M-4).

Run: `python3 -m pytest tests/test_c_core_tick.py -q`. Expected: FAIL, because `wlj_tick` is not
defined.

- [ ] **Step 2: Implement the tick** in C, and record generation 1's fingerprint in
  `policy_generations.json`.
- [ ] **Step 3: Run.** `python3 -m pytest tests/test_c_core_pure.py tests/test_c_core_tick.py -q -n auto`.
  Expected: all pass.
- [ ] **Step 4: Prove each guard fails.**
  - Change `VBAT_ON_MV` to 6901 in Python only (one millivolt past 6900, ruling F-R17; 6751 before, Task 8 review 1 M-3): the edge vector at exactly 6900 mV, the
    random tests and the fingerprint fail (no scenario reads exactly 6900 mV).
  - Change it in both languages: only the fingerprint fails, with its bump message.
  - Revert.
- [ ] **Step 5: Commit** with `-m "firmware/core: the 1 ms tick in C, agreeing with supervisor_tick on every scenario and random vector; policy generation 1 fingerprinted"`.

---

## Track F-4: the platform layer, after Task 8 (and 9–10 for Task 14)

### Task 13: Toolchain, vendored CMSIS, startup, time base, IWDG, safe outputs, size check **[agent]**

**Files:**
- Create: `firmware/vendor/cmsis_core/` (Arm CMSIS_5 `CMSIS/Core/Include`, Apache-2.0, at a release
  tag), `firmware/vendor/cmsis_device_g0/` (ST `cmsis_device_g0`: `stm32g0xx.h`, `stm32g030xx.h`,
  `system_stm32g0xx.h/.c`, the GCC `startup_stm32g030xx.s`, Apache-2.0, at a release tag),
  `firmware/vendor/README.md` (source URL, tag, commit, SPDX, why each file is here),
  `firmware/vendor/MANIFEST.sha256`, plus the upstream `LICENSE` files
- Create: `firmware/platform/g030/juicer.ld`, `main.c`, `safe.c/.h`, `clock.c`, `time.c`, `iwdg.c`,
  `fault.c`; `tests/test_firmware_build.py`
- Modify: `firmware/Makefile` (targets `target` and `size`)

**Interfaces:**
- Consumes: `wlj_init`, and the tick's two halves, `wlj_tick_policy` and `wlj_report_step`
  (Task 12, as amended by ruling F-R24).
- **Produces:**
  - `firmware/build/target/juicer.elf`;
  - the symbol `wlj_fw_id` in section `.fw_id`, `"WLJFW1:" WLJ_FW_VERSION`, at a fixed address
    that the flash script reads from the ELF's symbol table;
  - linker symbols `__counter_log_start`/`__counter_log_end` for the last two flash pages
    (0x0800F000–0x0800FFFF, if Step 1 confirms 2 KB pages);
  - `make target WLJ_FW_VERSION=... WLJ_BUILD_GENERATION=...`, which defaults to
    `0.0.0-dev+<hash>` and 0. `WLJ_BUILD_GENERATION` is the generation this build announces
    (`wlj_build_t.policy_generation`); the core's `WLJ_POLICY_GENERATION_RELEASE` is the
    release's. They are named apart so that a `-D` of one never redefines, or silently becomes,
    the other (Task 12 review 1, M-4). `target` depends on Task 11's `check-fw`, which reads the same
    `WLJ_FW_VERSION` that `wlj_fw_id` embeds (Task 11 review 1, M-2), so a version the status
    line cannot carry stops the build;
  - `void wlj_safe_outputs(void)`: ARM_SW_MCU 0, CFG_PULSE_MCU 0 (net HIGH), QUIET_SW_MCU 0,
    overflow clear 0, PRESET_CLK/LOAD 0;
  - `uint32_t wlj_now_ms(void)`, a hardware timer at 1 kHz extended to 32 bits, so a flash stall
    cannot slow the clock. It uses TIM14, TIM16 or TIM17, never the timer Task 8 reserved for
    STEP.
  - **A platform obligation (Task 12 review 1, M-2):** `wlj_tick`'s precondition, and
    `wlj_tick_policy`'s (the half the platform calls, ruling F-R24), is that
    `now_ms` advances by at least 1 between calls. The loop waits for `wlj_now_ms()` to change
    before it calls `wlj_tick_policy`, and never calls it twice at one `now_ms`. Ticks repeated at
    one `now_ms` sum the battery window without bound and wrap its `uint32_t` (480 000 rested
    9000 mV ticks close as 52 mV, not OK, where the Python reads 9000 mV). The core does not
    guard against it: the guard would be policy the oracle lacks.

**Decisions:**
- **Clock:** HSI16 with no PLL. 115200 baud is BRR 139, 0.08 % error.
- **The lead's margin:** cite DS12991's HSI16 accuracy over the operating temperature range,
  and show that `CONFIG_LEAD_MARGIN_MS / CONFIG_LEAD_MS` (50/1450, 3.4 %) exceeds it. The 50 ms
  is pinned by `test_the_lead_margin_over_the_largest_t_fault_is_at_least_50_ms` in
  `tests/test_supervisor_tick.py` (Task 1 review 1, I-2).
- **The config-pulse tolerance's budget (Task 7 review 1, I-3).** DS12991 Rev 6 Table 38
  (p.55): fHSI16 15.88-16.08 MHz at 30 C and 3.0 V (-0.75/+0.5 %), drift over temperature
  -1/+1 % (0-85 C) or -2/+1.5 % (-40-85 C), over VDD -0.1/+0.05 %: -1.85/+1.55 % in a lab. A
  100 ms field gap then lasts 98.5-101.9 ms, so a correct frame reads correctly only if
  edge jitter plus recorder error stays within 0.6 ms on a 100 ms field gap:
  `100 ms x 1.885 % + J_edge + r_rec <= CONFIG_PULSE_TOLERANCE_MS` (2.5 ms). J_edge is the
  spread of CFG_PULSE's edge latency within one frame (write it first in the tick, or by timer
  output compare); r_rec is the recorder's timestamp error. Show it, or re-derive the
  tolerance. The tolerance must stay under 3 ms, so that a field gap at its top stays under the
  103 ms shortest certified dose. Missing it fails safe (a correct frame reads unreadable),
  but every announcement is then lost. State the operating range.
- **The gate must never go unread for more than 103 ms, in any state, armed included** (Task 2
  review 1, M-5; Task 7 re-review 2, N2-1; ruling F-R13b). While the box is armed, a gate
  closure that opens and closes inside one stall between ticks is never read, and leaves a
  HIGH of its own width on the witness line: a Dose, complete before any tick runs, which no
  core rule can undo. In the board model a gap of 104 ms between ticks forges 50 µL with a
  103.8 ms closure, and a gap of 103 ms cannot (its widest closure, 102.8 ms, is a
  `ShortHigh`); stalls of 150 and 200 ms forge with closures of 110, 140 and 180 ms
  (`test_m5_hazard_*` in `tests/test_supervisor_abandon.py`, pinned as hazards that this
  MUST excludes, not as safety claims). M-5 is closed by the platform alone, by the two
  rules of the IWDG line below. F-R12a (`TICK_GAP_BOUND_MS`, `long_gap`) closes a different
  hole: the core never arms on an attempt that may be unannounced, one with a gap over
  103 ms in it or the first after a power-up or reset (rulings F-R12a, F-R14). Show on the
  bench, in every state including armed, that every blocking path (flash erase, ADC, the
  UART) plus the loop's worst-case pass meets both rules. Measure, with a GPIO toggle and a
  logic analyser over at least 10 000 passes, persists and status lines included:
  - gate-sample-to-kick, from the gate's GPIO sample in the read step (or the start of the
    pass) to the kick, not from the tick (re-review 3, M3-1);
  - kick-to-kick.

  Then the one row that shows the configured timeout took effect (re-review 3, M3-2): in a
  debug build, while armed, hang the loop deliberately (a `while (1)` with no kick, entered
  from a debug-only trigger). Time on the analyser from the last gate sample (the GPIO toggle
  at the read) to the reset (ARM falling). Expect under 74.8 ms (74.71 ms at the slowest LSI)
  and over about 63.0 ms (the fastest) at RL 66, the owner's requirement of 2026-12-19 (under
  78 ms, 77.97, and over about 65.8 ms at RL 69, as built). Repeat it 10 times, and record each figure. A
  mis-programmed IWDG passes every other row; this row is the one that catches it.
- **While a frame plays, no tick is `FRAME_LATE_TICK_MS` (2 ms) or more after the one before
  it** (Task 7 re-review 1, N-2). Such a tick abandons the frame (rulings F-R11a, F-R11c), so
  tick punctuality is a liveness requirement: a periodic delay that lands in every lead
  restarts the lead forever, and the box shows `announcing` and never arms. It fails safe (no
  Dose, no wrong announcement), but the box is unusable. Show the worst-case main-loop pass
  (read, `wlj_tick_policy`, write, the report step) plus interrupt latency under 1 ms while a frame plays; the
  persist rule (no persist while a frame plays) and the UART by TXE interrupt or DMA remove
  the two known blockers. On the bench, count late ticks while frames play over at least 100
  frames (a debug counter is enough).
  **The figure (Task 12 review 1, M-3):** a late tick (gap ≥ 2 ms) in the lead restarts it, so
  a good box arms only if a lead plus two frames, about 8 s from power-up, usually passes with
  none. In `supervisor_tick` 1 ms ticks with a 2 ms gap on 1 % of them never arm in 60 s, and
  ticks 1–3 ms apart or every 2 ms never drive CFG LOW
  (`test_a_box_whose_ticks_are_not_punctual_never_arms`); at 0.1 % the first arm came at
  13.9 s. So: **fewer than 1 late tick in 100 000 while a frame plays**. A lead plus two
  frames is about 8000 ticks, so at that rate it passes with none 92 % of the time
  ((1 − 10⁻⁵)^8000); at 1 in 10 000 it would be only 45 %. Measure the pass-length budget
  against it, and record the bench count as a rate against it. An abandon count on the status line was considered and
  not added: the line's format is a strict, ordered interface (`status_link._LINE`, read by
  wl-xcon through Task 17's note), so a new field is an interface change, not a diagnostic;
  propose it there if the bench count is ever nonzero.
- **Direct register access** (R4).
- **Startup order:** `wlj_safe_outputs()` first, then clocks, the time base, and the IWDG.
- **IWDG (ruling F-R13b): two rules, both MUST, from DS12991 Rev 6.** The gate goes unread from
  its last sample, in the read step before the tick, until the reset a hang ends in, and the
  timeout runs from the last kick, so:
  1. **the longest gate-sample-to-kick, plus the IWDG timeout at the slowest LSI, plus one
     LSI period, stays under 103 ms** (counted from the gate's sample, not the tick: re-review
     3, M3-1);
  2. **every kick-to-kick stays under the IWDG timeout at the fastest LSI.**

  The figures:
  - **LSI** (Table 39): 29.5-34 kHz at VDD(min)-3.6 V, -40-85 °C.
  - **Flash** (Table 41): page erase `tERASE` 40.0 ms max (22.0 typical); a 64-bit program
    `tprog` 125 µs max. The persist pass (one `wlj_log_append`, possibly a rollover: one
    erase and up to five programs: the first append after a mount pads its guard slot, then
    rolls over) blocks for at most 40.625 ms (Task 15 re-review 1, N-1: kick-to-kick 43.71 ms;
    the old order's gap 119.68 ms on the image's figures, 121.6 ms on the hand budget's).
  - **IWDG** (Table 63): timeout = 4 × 2^PR × (RL + 1) / f_LSI, uncertain by one LSI period.

  **AS BUILT SINCE RULING R-L104: RL = 66 at PR = 3** (the owner's "Shorten the watchdog",
  2026-12-19; parent spec §6.1's `PURGE` residual, main plan Step 9p fix round 1). 72.68 ms at 29.5 kHz (72.71 ms with
  the extra period) and 63.06 ms at 34 kHz (63.03 ms less the period). Rule 1 then bounds the gate
  unread at 2.0 + 72.68 + 0.034 = **74.71 ms**, under the residual's 76.3 ms floor, so
  gate-sample-to-kick must stay **under 3.59 ms** (budget 2.0); rule 2's limit becomes 63.03 ms,
  against the 43.71 ms longest kick-to-kick (45.625 ms on the hand budget), and RL 66 is inside the
  window, now RL 48–67 against the 76.3 ms floor. **Built** in `firmware/platform/g030/iwdg.c`
  (`WLJ_IWDG_RL 66u`), with its host tests. The image's static bound on gate-sample-to-kick is
  0.91 ms on every path wcet.py walks, inside both 2.0 and 3.59 ms
  (`test_the_hand_pass_budget_covers_the_image`). **Rule 2's cushion drops to 1.44×** (43.71 ms to
  63.03 ms; 1.507× at RL 69): the 1.5× the image test held cannot be kept at any PR and RL that keeps
  rule 1 under 76.3 ms, because the LSI's spread ties the fastest timeout to the slowest. That is an
  ruling R-L105 accepts it: breaking rule 2 only resets the MCU (outputs safe, disarmed), no PR/RL reaches 1.5× with rule 1 under 76.3 ms, and 19.3 ms are spare; the test pins 1.44×, and the mount at boot keeps 1.5×. The bench rows below
  expect RL 66's figures.

  **History, RL = 69 at PR = 3 (/32), until ruling R-L104:** 75.93 ms at
  29.5 kHz (75.97 ms with the extra period) and 65.88 ms at 34 kHz (65.85 ms less the period).
  - **Rule 1.** With the kick right after the outputs are written (the loop line below),
    gate-sample-to-kick is the read, the tick and the write: 2.0 ms on the budgets the test
    holds (read 1.0, tick 0.5, write 0.5). So the gate is unread for at most
    2.0 + 75.932 + 0.034 = **77.97 ms** (re-review 3 rounded it to 77.96), about 25 ms under
    103.
  - **Rule 2.** Kick-to-kick is at most the persist's 40.625 ms plus the rest of one pass, so
    rule 2 holds while the rest stays under 25.2 ms (bounded at 43.71 ms in all; N-1).
  - **The window.** RL 48-92 at /32 for the 45.625 ms pass, the budget
    `test_the_iwdg_keeps_the_gate_read_within_the_m5_bound` holds; the low end rises as the
    pass grows. 69 sits in its middle. (Corrected by the final whole-branch review, M-1 and M-5:
    this said 46-92 for a 43.5 ms pass; the image's pass is 43.71 ms, and the hand budget now
    counts the append's 2.0 ms of CPU in its persist step, 45.625 ms in all, which
    `tests/test_firmware_build.py` holds to the image.)
  - **Do not move the kick.** A kick after the persist puts the persist between the sample
    and the kick: 43.71 + 75.97 = 119.68 ms with RL 69 on the image's figures (121.6 ms on
    the hand budget's; this said 43.6 + 75.97 = 119.6 before the final review, M-1). That leaves a window only while the
    persist pass stays under about 47.8 ms (103 / (1 + 34 / 29.5)).

  **`iwdg.c` checks that its configuration took effect, before the first tick** (re-review 3,
  M3-2). A PR or RLR write that did not take, such as one without the 0x5555 key, leaves the
  reset values. RM0454 gives those (to confirm in Step 1) as PR 0 (/4) and RL 0xFFF, about
  555 ms at 29.5 kHz, which would reopen M-5 silently. The design:
  1. Write KR = 0xCCCC (start), then KR = 0x5555 (unlock), PR = 3 and RLR = 69.
  2. Wait for SR.PVU and SR.RVU to clear, bounded at 50 ms on the time base (the update takes
     a few LSI periods; confirm in Step 1).
  3. Kick (KR = 0xAAAA), then read PR and RLR back.
  4. **On a timeout or a mismatch, refuse to start.** Call `wlj_safe_outputs()`, then halt in
     a loop that never kicks and never ticks.
     - The IWDG, once started, cannot be stopped, so it resets the MCU at whatever timeout it
       holds, and the start-up tries again.
     - The box stays disarmed and sends no status line, so wl-xcon sees silence past 2500 ms
       and reports the box dead.
     - It never arms on an unchecked watchdog.

  Started before the first tick. Step 1 confirms the three tables and RM0454's IWDG reset
  values and update-flag timing; cite them in `iwdg.c`.
- **The loop:** the IWDG is kicked once per pass, after the pass has called `wlj_tick_policy`
  and written its outputs, and before the status line and the persist: read, tick (the policy
  half), write, kick, report (`wlj_report_step`), persist (ruling F-R13b; Task 14's pass order;
  ruling F-R24).
- **HardFault:** call `wlj_safe_outputs()`, then `NVIC_SystemReset()`.
- **`DBG_IWDG_STOP` is not set** by the firmware.
- **Task 4 review 1, H-1:** the persist pass (one `wlj_log_append`, possibly a guard pad and a
  rollover: one erase and up to five programs, 40.625 ms at Table 41's maxima; Task 15
  re-review 1, N-1: kick-to-kick 43.71 ms, the old order's gap 119.68 ms on the image's figures, 121.6 ms on the hand budget's) is rule 2's worst
  case; show it on the bench, and the margin to 65.85 ms.
- **Task 5 review 1, H-1:** pass `VREFINT_CAL` to `wlj_init` unfiltered: the core judges it.
  Task 14, which writes the ADC driver, reads the word and sets up the conversions; see its line.
  *(Step 9e: four conversions per tick now — VBAT_ADC (PA0), PACK_A_ADC (PA1), PACK_B_ADC (PA7)
  and VREFINT — so rule 2's pass budget includes the two extra conversions.)*

- [ ] **Step 1: Confirm the target figures with kicad-happy:datasheets** (DS12991 and RM0454):
  flash page size, page-erase time and endurance, LSI range, IWDG prescalers, the GPIO reset
  state (analog/Hi-Z), and PA14/BOOT0's boot behaviour. Cite them in `juicer.ld`'s and `iwdg.c`'s
  comments. If the tool cannot run, state the error and stop.
- [ ] **Step 2: Write the failing tests** in `tests/test_firmware_build.py`. They skip only if
  `arm-none-eabi-gcc` is absent, with the reason naming `wl.yaml`'s `third_party`.

```python
def test_the_target_image_builds_with_no_warnings(): assert make("target").returncode == 0 and "warning" not in out
def test_the_image_fits_below_the_counter_log_and_in_sram_with_a_1k_stack():
    assert text + data <= 0x0800F000 - 0x08000000 and data + bss + 1024 <= 8 * 1024
def test_no_loadable_section_touches_the_counter_log(): assert all(not overlaps(s, LOG) for s in load_sections())
def test_the_version_is_embedded_at_its_symbol(): assert read_symbol("wlj_fw_id").startswith(b"WLJFW1:0.0.0-dev+")
def test_vendored_files_match_their_manifest(): assert sha256_all("firmware/vendor") == manifest()
```

- [ ] **Step 3: Implement**; `make -C firmware target size`.
- [ ] **Step 4: Run.** `python3 -m pytest tests/test_firmware_build.py -q`. Expected: all pass.
  Record flash and SRAM use in the commit message.
- [ ] **Step 5: Add the parent §12 row "the watchdog resets a hung supervisor to disarmed".**
  - Armed, halt the core through OpenOCD (`halt`).
  - Clear the IWDG debug-freeze bit OpenOCD's G0 config sets (`DBG_IWDG_STOP` in
    `DBGMCU_APB1FZR`; Step 1 confirms the address).
  - Within the timeout, ARM must fall and the witness go HIGH. After the reset the record shows
    a re-announcement before any dose.
  - *Negative control:* with the freeze bit left set, no reset occurs, which shows the row can
    tell.
- [ ] **Step 6: Commit** with `-m "firmware: G030 skeleton, safe outputs first, IWDG, CMSIS vendored (Apache-2.0); image fits"`.

---

### Task 14: Pins and peripherals: DIP, STEP timer, ADC with VREFINT, one-way UART **[agent]**

**Files:**
- Create: `firmware/platform/g030/pins.h`, `io.c`, `dip.c`, `step.c`, `adc.c`, `uart.c`;
  `tests/test_firmware_platform.py`
- Modify: `firmware/platform/g030/main.c`

**Interfaces:**
- Consumes:
  - `hardware/mcu/stm32g030c8_pins.json` and `_MCU_PIN_MAP` after Tasks 8–10;
  - `wlj_raw_t`/`wlj_out_t` (Task 12);
  - Task 13's skeleton.
- **Produces:**
  - `pins.h`: one entry per net `{net, port, pin, mode, af, pull}`, and `WLJ_PA11_PA12_REMAP` as
    Task 8 decided;
  - `void wlj_read_raw(wlj_raw_t *)` and `void wlj_write_out(const wlj_out_t *)`;
  - the UART's side of the line (ruling F-R24): it sends `line.buf[0..line.len - 1]` as the
    report step writes them (those bytes are final once written), by TXE interrupt or DMA, and
    says how many it has sent, which the pass gives `wlj_report_step` as `sent`; the step frees
    the line when every byte is formatted and sent. It never waits, and the policy half takes
    no new line while one is busy, so nothing overwrites a line being sent.

**Decisions:**
- **Gate and QUIET inputs** get the internal pull-down, so an open trace reads closed/not-quiet.
  *(The QUIET input is deferred with the ABD05, 2026-12-05; only the gate input exists until
  Tasks 3 and 9's `QUIET` tap are taken up.)* **Only if the input stays at or below VDD + 0.3 V**
  (Task 8 review 1, M-1; ruling F-R18): DS12991 Table 21 note 2 says "For operation with voltage
  higher than VDD +0.3 V, the internal pull-up and pull-down resistors must be disabled". So
  Task 9 delivers `ARM_GATE_TAP_MCU` (PB14) at 3.3 V levels, or this task uses an external
  pull-down instead. This is the same clause as parent spec §6.4 precondition (h), which covers
  PB6's boot-loader pull-up against a powered ABD05. **Settled by Task 9 (2026-12-06):** the tap
  is a +3V3 SN74LVC3G34 through 1 kΩ, on the MCU's own `+3V3`, so PB14 never exceeds VDD and the
  internal pull-down is used. Against 1 kΩ an RPD of 25–55 kΩ holds a HIGH at
  ≥ 0.96 × (VDD − 0.1 V), above VIH = 0.7 VDD (DS12991 Rev 6 Table 48).
- **The DIP read:** `PRESET_LOAD` 1 then 0, then 16 rounds of sample, CLK 1, CLK 0. Each phase is
  at least 1 µs, sized against the 74HC165's timing through the HCT04 stages (cite it).
- **STEP:** a 16-bit timer in external clock mode on Task 8's pin; its `CNT` is read each tick.
- **The ADC:** VBAT_ADC and VREFINT converted each tick (`ADC_CCR.VREFEN`), with a sampling time
  for the string's ~6.7 kΩ source from DS12991's R_AIN table. `VREFINT_CAL` is read once, at
  Task 5's confirmed address. The ADC stays right-aligned 12-bit with the hardware oversampler
  off: the core's battery figure assumes 0..4095 conversions, and any other format reads None
  forever, so the box never arms, safe but silent (Task 11 review 1, M-4).
- **The UART:** TX only (the receiver is never enabled, and no RX pin is configured), 115200
  8N1, with one line buffer sent by TXE interrupt or DMA.
- **Task 4 review 1, H-1 and H-3:** pin the pass order "read, tick, write, report, persist" with
  a test, and start the STEP timer from CNT = 0 (ARR 0xFFFF, never re-zeroed) before the mount.
- **Task 5 review 1, H-1, and re-review 1, N-2:** read `VREFINT_CAL` as the halfword at 0x1FFF
  75AA (DS12991 Table 6). Run the ADC self-calibration, set VREFEN and wait at least 12 µs, and
  sample VREFINT for at least 4 µs (Table 24). On any tick whose conversions did not complete
  fresh (EOC not seen, or OVR set), pass `vrefint_raw = 0`, so the core counts no reading.
- **Step 9e: four conversions, not two.** One sequence per tick: PA0 (`VBAT_ADC`), PA1
  (`PACK_A_ADC`), PA7 (`PACK_B_ADC`) and VREFINT, all ratiometric to the same VDDA. The two pack
  readings fill `pack_a_raw` and `pack_b_raw`; a pack conversion that did not complete passes 0.
  An absent pack does not read 0: below 3.00 V means no pack or a blown fuse (1.00 V until main
  plan Step 9m fix round 1, ruling R-L76); up to about 1.55 V at 66 °C from LTC4414/FET leakage
  is expected (0.3 V with the LTC4412HV until main plan Step 9m). PA1 is FT_ea: leave its booster disabled.
- **Task 6 review 1:** a full-length line (216 bytes, the longest the core makes since
  `packs=` and `,unsaved`, about 18.8 ms at 115200 8N1; 208 when this was written) must finish
  sending in under 50 ms, the line spacing. Since ruling F-R24 the line is formatted
  `WLJ_REPORT_CHUNK` (5) bytes a pass, 44 passes for 216 bytes, and the UART (about 11 bytes a
  millisecond) sends each byte soon after it is formatted, so the line is free again about
  45 ms after its tick, inside the 50 ms (`LINE_MS` in `tests/test_supervisor_abandon.py` is
  computed from the 256-byte cap, 53 passes, for the status lag; final review M-1); `tests/test_c_core_tick.py`'s
  `test_at_the_shipped_chunk_no_line_waits_while_ticks_come_every_millisecond` holds that with a
  UART that keeps up. A UART that sends only once the line is whole would take 42 + 18 ms and
  hold lines back.
- **Task 13 review 1 (carried here by ruling F-R23):**
  - **M-1, the first interrupt.** When this task enables its first IRQ (the UART's TXE, or its
    DMA), give SVC, PendSV, SysTick and every IRQ it does not use a strong handler in `fault.c`
    that puts the outputs safe and then resets, as HardFault and NMI do. Until then the
    vendored `Default_Handler` spins with the outputs as they were until the IWDG ends it, up
    to 76 ms; that is accepted only while no IRQ is enabled.
  - **M-3, J_edge and interrupts.** Mask interrupts (`__disable_irq`) from the last phase poll
    in `wlj_wait_for_phase` through the one `BSRR` store, a few cycles, and re-enable them
    after. Otherwise an interrupt there delays the edge and is not counted in
    `wlj_pass_stats.late_writes`.
  - **M-4, the kick before the report.** Extend `tests/test_firmware_build.py`'s
    `test_the_pass_ticks_once_a_new_millisecond_and_kicks_after_the_write` (or Step 2's test
    below) so that `wlj_iwdg_kick` must come before the UART send.
  - **The bench toggle, `TP_BENCH_MCU` on PD0.** `pins.h` gains `TP_BENCH_MCU`: port D, pin 0
    (LQFP48 pad 38), a push-pull output with no pull, driven 0 by `wlj_safe_outputs` and
    toggled only in `WLJ_DEBUG` builds, at the gate's sample in the read and at the IWDG kick.
    The hardware is main-plan Step 9j (commit 0749d9e, branch step9j): net `TP_BENCH_MCU`
    through R116 1 kΩ to `TP_BENCH` on TP1, probe ground on TP2. DS12991 Rev 6 Table 12 (p.33):
    an FT I/O with no ADC; Table 16 (p.37): AF EVENTOUT/SPI2_NSS/TIM16_CH1, none used; it
    resets to analog, and the boot loader does not use it. The pins.h-matches-the-sheet test
    (Step 1) must include this entry. Parent §12's rows "the gate is never unread for 103 ms",
    "the deliberate hang" and "CFG_PULSE's edges" cannot be run without it. Do not touch
    `hardware/` here.
  - **I-2, the read's cycles.** The read must be its own function the linker keeps (not
    inlined into `main`; Task 13's stub `read_inputs` is `noinline` for this), and
    `firmware/tools/wcet.py` must bound it with the policy half. The tool counts no peripheral
    wait: add the APB bridge's cycles for every register access the read makes, the DIP read's
    48 or more 1 µs phases, and the ADC's conversion waits, cited from RM0454 and DS12991, or
    measured on the bench, into `PERIPHERAL_WAIT_CYCLES` in `tests/test_firmware_build.py`, each
    with its source. Whatever the UART adds after the write goes in `after_the_write`, and its
    waits into the same table.
  - **The margin on each side of the write phase (ruling F-R25, restating F-R24).** The
    requirement is that `wlj_pass_stats.late_writes_in_frame` stays 0; the static bounds are
    its guarantee. Each side of the phase must keep **at least 1.5×**, the static bound plus
    the peripheral waits:
    - read + `wlj_tick_policy` ≤ `WLJ_WRITE_PHASE_US` / 1.5
      (`test_the_read_and_the_policy_half_leave_1_5x_margin_to_the_write_phase`);
    - `after_the_write` ≤ (1000 − `WLJ_WRITE_PHASE_US`) / 1.5
      (`test_the_pass_after_the_write_leaves_1_5x_margin_to_the_next_millisecond`).

    Both tests read `WLJ_WRITE_PHASE_US` from `main.c`. **Task 13 leaves, at the 750 µs phase:**
    before the write, the read stub (26 cycles) and the policy half (5649 cycles) are 354.7 µs
    of 500 µs (2.11×), so the read may cost about 145 µs, waits included; after the write,
    1845 cycles are 115.3 µs of 166.7 µs (2.17×), so the UART and the persist hook may add
    about 51 µs.

    **The 2× assert F-R24 first set (375 µs before the write) will fail as specified once the
    real read is in.** The DIP read alone is at least 50 µs of 1 µs phases (2 + 16 × 3), the
    four conversions and the APB accesses come on top, and 2·(read + 352) + 2·115 ≤ 1000 µs
    allows a read of 32 µs (Task 13 re-review 1, RM-3). That is why F-R25 restates it at 1.5×,
    which Task 13's tests already hold. **If either 1.5× test fails, do not loosen it.** Apply
    the levers in this order, re-running both tests after each, until both pass:
    - **(a) The ADC by DMA, started in the previous pass.** The tail starts the four-conversion
      sequence (VBAT, PACK_A, PACK_B, VREFINT) into a RAM buffer, so the read only loads the
      results. A sequence that has not completed (EOC not seen, or OVR) still passes
      `vrefint_raw = 0`, as Task 5 review 1, H-1 requires. The readings are then one pass old;
      say so in `adc.c`.
    - **(b) The DIP shift-in moved to the tail after the kick.** The policy half uses the DIP
      word the previous pass shifted in: one pass of latency, documented in `dip.c` and here.
      The core still sees one word per tick, and the preset is read on every tick as before.
    - **(c) The phase anywhere in 750–850 µs.** Move `WLJ_WRITE_PHASE_US`; both tests and the
      bench row follow it. Moving it trades margin from one side to the other.
    - **(d) A cheaper policy half.** The largest parts left are the three VBAT readings,
      `wlj_announced_config`, `wlj_should_arm` and `execute_actions`; remove the remaining
      divides first. Any change to `firmware/core/` keeps the oracle and the fingerprint as
      they are.

    Report which levers were used and the bounds after each. **If all four still leave a side
    under 1.5×, stop and report to the coordinator** with the figures; do not move the phase
    past 850 µs or lower the margin. Cost if it is wrong: a box that announces less punctually,
    which fails safe.

- [ ] **Step 1: Write the failing tests**

```python
def test_every_mcu_net_in_pins_h_matches_the_sheet_and_the_pinout():
    assert pins_h() == {net: json_port_pin(pad) for pad, net in signal_pads(_MCU_PIN_MAP)}
def test_the_uart_and_timer_pins_use_alternate_functions_the_pin_has():
    assert all(af in json_afs(pad) for pad, af in uses_af(pins_h()))
def test_no_receiver_is_enabled():
    assert not re.search(r"USART_CR1_RE\b", read("firmware/platform/g030/uart.c").replace("~USART_CR1_RE", ""))
def test_the_platform_calls_only_init_and_tick_from_the_core():
    # core symbols = every function declared in firmware/core/*.h; the tick is its two halves
    # (ruling F-R24): the policy half before the write, the report step after the kick
    assert core_symbols_called_in("firmware/platform/g030") <= {
        "wlj_init", "wlj_tick_policy", "wlj_report_step"}
def test_the_target_still_fits(): assert fits()
```

The "no policy in the platform" check is mechanical. The platform may call no function the core
declares except `wlj_init`, `wlj_tick_policy` and `wlj_report_step` (ruling F-R24: never
`wlj_tick`, the host's, which formats the whole line inside the tick), so no level meaning,
threshold or decision can be re-made there. It may read `wlj_line_t`'s `buf` and `len`, which
the UART sends.

- [ ] **Step 2: Implement** pins, the DIP read, STEP, the ADC and the UART. Wire them in
  `main.c`. **One** pass is: read, `wlj_tick_policy`, write, kick the IWDG, `wlj_report_step`
  (the next chunk of the line; the UART sends what is formatted), then persist if asked (Task
  15). The kick comes before the report and the persist (ruling
  F-R13b, Task 13's IWDG line), so the gate is never unread for longer than the IWDG timeout
  plus the read, the tick and the write (the gate is sampled in the read; re-review 3, M3-1).
  Add `test_the_pass_kicks_after_the_write_and_before_the_report_
  and_the_persist` to `tests/test_firmware_platform.py`: in `main.c`'s pass, the IWDG reload
  write comes after the output writes and before the UART send and `wlj_log_append`. Until
  then `PASS_ORDER` in `tests/test_supervisor_abandon.py` holds the order and its arithmetic.
- [ ] **Step 3: Run.** `python3 -m pytest tests/test_firmware_platform.py tests/test_firmware_build.py -q`.
  Expected: all pass.
- [ ] **Step 4: Name what is unverifiable without a board.** On-target behaviour (DIP timing,
  ADC readings, the line on the wire) is a bring-up check. Add it to the main plan's Task 16 in
  one line, pointing at the parent §12 rows from Tasks 9, 10 and 13. Say so in the report.
- [ ] **Step 5: Commit** with `-m "firmware: pins from the sheet, DIP read, STEP timer, ADC with VREFINT, TX-only UART that never waits"`.

---

### Task 15: The wear-levelled counter log **[agent]**

**Files:**
- Create: `firmware/store/counter_log.c`, `firmware/store/counter_log.h`,
  `firmware/platform/g030/flash.c`, `firmware/tools/counter_log.py`, `tests/test_counter_log.py`
- Modify: `firmware/Makefile` (`host` also builds `store/`), `firmware/platform/g030/main.c`

**Interfaces:**
- Consumes: Task 13's `__counter_log_start/_end`, and `wlj_out_t.persist`/`persist_revs`.
- **Produces in C:**
  - `wlj_flash_ops_t {int (*erase_page)(void *, uint32_t addr); int (*program64)(void *, uint32_t addr, uint64_t v); const uint8_t *base; uint32_t page_size; void *ctx;}`;
  - `int wlj_log_mount(wlj_log_t *, const wlj_flash_ops_t *, wlj_log_contents_t *out)`, where the
    contents are `{uint32_t revs; uint32_t fw_semver; uint32_t fw_git; bool fw_known;}`;
  - `int wlj_log_append(wlj_log_t *, uint8_t type, uint32_t value)`;
  - in `platform/g030/flash.c`: `int wlj_flash_erase_page(void *ctx, uint32_t addr)` and
    `int wlj_flash_program64(void *ctx, uint32_t addr, uint64_t v)`. These are the target's
    `wlj_flash_ops_t`.
- **Produces in Python** (`firmware/tools/counter_log.py`):
  - `decode_counter_log(region: bytes, page_size: int = 2048) -> LogContents`;
  - `FLASH_ENDURANCE_CYCLES = 1000`, DS12991 Rev 6 Table 42 (NEND, 1 kcycle a page over the
    operating temperature range), which Task 13 Step 1 confirmed. **The margin is thin (Task 13
    review 1):** at `REVS_PERSIST_EVERY` = 100 and the endurance test's load (3650 sessions of
    10 000 revolutions) the log takes about 365 000 `R` appends; at 254 `R` slots a page that is
    about 1437 erases over the two pages, about 720 a page, 72 % of 1000. The endurance test
    must count the header and the `S`/`G` records each rollover rewrites as well, not only the
    `R` slots.

**Format (decided here):**
- **The record:** 8 bytes, little-endian: `value u32`, `type u8` (`'H'` header, `'R'` revs, `'S'`
  semver packed `major<<16 | minor<<8 | patch`, `'G'` 28-bit git hash), `seq u8`, and `check u16`
  (CRC-16/CCITT-FALSE over the first 6 bytes).
- **The page:** slot 0 is the header (value = the page's rollover generation).
- **Mount:**
  - Pick the valid-header page with the highest generation.
  - Scan the slots. Skip a non-erased slot whose check fails (a torn write); stop at the first
    erased slot.
  - The last valid record of each type wins.
  - **An erased word never reaches `at_power_up` (Task 12 review 1, M-6).** A log with no valid
    `R` record mounts as 0 revolutions (or "no record", which `main.c` passes as 0), never as
    an erased or torn word's 0xFFFFFFFF. `wlj_init` clamps a `stored_revs` past `WLJ_REVS_MAX`
    only as a last resort: passed 0xFFFFFFFF, the box would resume at 21 474 836 revolutions
    and never persist until a tube reset. Test it: a region whose only `R` slot is erased, or
    fails its check, mounts as 0.
- **Rollover:**
  - erase the other page;
  - write the latest `R`, `S` and `G`;
  - write that page's header **last**.
- **Boot:** append `S`/`G` when this build's identity differs from the log's (R3).
- **No erase except here.** The platform's `flash.c` erases a page only inside `wlj_log_append`'s
  rollover. It is called only when `wlj_out_t.persist` is set, or at boot, so never during a
  frame (Task 4).
- **Task 4 review 1, H-1, (b) and (c):** the append is the IWDG's kick-to-kick worst case
  (Task 13, rule 2); state how
  long a persist may wait through back-to-back frames; report a failed append on the link.
- **Task 6 review 1:** report a failed flash write on the line as `revs=<n>,unsaved`, and raise
  `status_link.REPORT_MAX_LEN` to 256 in the same change. The real limit is about 576 bytes,
  what 115200 8N1 sends in 50 ms.
- **Task 13 review 1, M-4:** extend the pass-order test so that `wlj_iwdg_kick` must also come
  before `wlj_log_append`. A kick after the persist breaks rule 1 (about 119.7 ms from the
  gate's sample to a reset on the image's 43.71 ms pass, against 103 ms; 119.5 when this was
  written, before the guard pad: final review M-1).

- [ ] **Step 1: Write the failing tests.** They use ctypes over a fake flash that enforces
  program-once-per-erase and counts erases.

```python
def test_mount_of_an_erased_region_is_zero_revs_and_no_firmware(): assert mount(erased()) == (0, None)
def test_appends_survive_remount(): assert mount(after_appends([100, 200, 300])).revs == 300
def test_rollover_preserves_the_latest_count_and_identity(): assert mount(after_appends(range(0, 100_000, 100))) == (99_900, ID)
def test_power_loss_at_every_flash_operation_never_loses_more_than_the_last_append():
    for k in range(ops_across_two_rollovers()):
        assert mount(cut_after(k)).revs in {before(k), after(k)}
def test_a_torn_record_is_skipped(): assert mount(with_torn_last()).revs == previous
def test_the_python_reader_agrees_with_the_c_mount_on_every_cut_image():
    assert all(decode_counter_log(img) == c_mount(img) for img in cut_images())
def test_the_log_outlives_ten_years_of_worst_case_sessions():
    # parent 7.4: 10 000 one-rev doses a session, daily, for 10 years, at REVS_PERSIST_EVERY
    assert max_erases_per_page(sessions=3650, revs=10_000) <= FLASH_ENDURANCE_CYCLES
def test_the_platform_erases_flash_only_through_the_log():                # Review Focus 5
    # flash.c's wlj_flash_erase_page is only ever handed to the log as wlj_flash_ops_t.erase_page
    assert direct_calls("wlj_flash_erase_page", platform_sources()) == []
```

- [ ] **Step 2: Implement** `counter_log.c`, `flash.c` (unlock, program a double word, erase a
  page, lock; on any error, report it and carry on, never retrying in a loop) and the Python
  reader. Then wire them into `main.c`: mount at boot, pass `revs` to `wlj_init`, append
  identity, and append on `persist`.
- [ ] **Step 3: Run.** `python3 -m pytest tests/test_counter_log.py tests/test_firmware_build.py -q`.
  Expected: all pass. If the endurance test fails, raise `REVS_PERSIST_EVERY` in both languages,
  which bumps the fingerprint (Task 12) and so the generation. Say so.
- [ ] **Step 4: Commit** with `-m "firmware/store: wear-levelled revolution and identity log, torn-write safe, header last"`.

---

## Track F-5: flashing, interfaces, manifest

### Task 16: The guarded flash command, and the README **[agent]**

**Files:**
- Create: `firmware/tools/flash.py`, `tests/test_flash_script.py`
- Modify: `firmware/README.md` (full rewrite; the BLOCKING section is removed)

**Interfaces:**
- Consumes:
  - Task 13's `make target` variables and the `wlj_fw_id` symbol;
  - Task 15's `decode_counter_log`;
  - `POLICY_GENERATION`.
- **Produces:**
  - `python3 firmware/tools/flash.py [--dev] [--yes] [--dry-run]`;
  - `RepoState(dirty: bool, head: str, tags_at_head: tuple[str, ...])`;
  - `plan_flash(state: RepoState, dev: bool) -> FlashPlan`, which raises `Refusal(message)`;
  - `FlashPlan(version: str, generation: int, make_args: list[str], openocd: list[list[str]])`.

**Rules:**
- **Release builds:**
  - The tree must be clean, with exactly one tag matching `fw-v<M>.<m>.<p>` at HEAD.
  - The version is `<M>.<m>.<p>+<hash7>`, and the generation is `POLICY_GENERATION`.
- **Dev builds:**
  - Any tree. The version is `0.0.0-dev+<hash7>`, with `.dirty` appended when dirty, and the
    generation is 0.
  - A banner says records armed by it are flagged generation 0.
- **The sequence:**
  1. Check that `openocd` is on PATH, failing with a plain error that gives the install line.
  2. Ask for confirmation that no animal is connected to the reward line. While the core is
     halted, `ARM_SW` holds its last level.
  3. Build.
  4. Dump the counter-log region.
  5. Run `program <elf> verify reset` through `interface/stlink.cfg` and `target/stm32g0x.cfg`.
     *(As built: `program <elf> verify` without `reset`, in one session with both dumps and
     the read-back, so the new image stays halted until steps 6 and 7 pass, then `reset run`.
     An image that boots first appends its identity to the log when it differs (Task 15, R3),
     so with `reset` step 6 would fail on every new version.)*
  6. Dump the region again; it must be byte-identical.
  7. Read `wlj_fw_id` back and compare it with the version.
  8. Print the decoded log: revolutions and the last firmware.
- **Never** mass-erase, `flash erase_sector`, or erase an address range. Every failure prints
  one plain sentence and what to do, and exits with status 2, with no traceback.
- **Task 4 review 1, (a):** the interface note says `ovf` counts latch sets, and that blocked
  edges within ~5 ms of a counted one merge into it.

> **Task 4 re-review N-1 (carry forward before the README rewrite):** the board model REFUSES a dose
> whose ARM falls mid-dose and any request the sequencer would queue, because what the witness line
> shows when a paused dose resumes is an open hardware question (today only in `firmware/README.md`,
> which this task rewrites). Keep that question in the new README's open-items list and in §12's bench
> rows; once the bench answers it, model the pause, resume and queue in `tests/supervisor_board.py` and
> add the scenarios before Task 12's vectors are regenerated.

- **Task 5 review 1, H-6:** `firmware/README.md:74` (`MIN_VBAT_MV` is `None`) is stale. The new
  README states the battery rule: off below 6.70 V, on at 6.90 V (ruling F-R17), rested, VREFINT
  plausibility.

> **Task 5 re-review 2, O-1 (commissioning; also catches a wrong-value R91 or R-string):** at bring-up,
> compare the status line's `vbat=` against a meter at three supply voltages. **A reading HIGH by
> more than 141 mV fails** (ruling F-R18, Task 8 review 1 I-2). The derivation: F-R17's cutoff leaves
> 6700 − 135 − 5 − 6400 = 160 mV for the reading. Bring-up is at room temperature on a fresh part,
> so it cannot see three of §10.6's terms: VREFINT's tempco (8.4 mV), the string's TCR (3.8) and
> VREFINT's long-term drift (6.7), 18.8 mV unrounded. 160 − 18.8 = 141.2, so about 141 mV
> (`tests/test_supervisor_battery.py::test_bring_up_fails_a_reading_high_by_more_than_141_mv`
> computes it). A reading high by more than 125.1 mV, which is the 143.9 mV worst case less those
> same terms, means a term was missed, and that is reported too. *(Before F-R18 the line was 160 mV;
> before F-R17 it was the 15 mV budget, Step 9e; 16 mV before that.)* VREFINT reading low inside the VDDA band (e.g. too short a sampling time) scales
> every reading up by up to ~13.5 %, and no core rule can tell it from a high rail. Then, on a bench
> supply, show that the box refuses to arm at a metered 6.60 V and arms at 7.05 V: 300 mV under and
> 150 mV over the 6.90 V on threshold, the second clear of the worst-case error. *(Before F-R17:
> 6.45 V and 6.80 V.)* Also run parent §12's boot-loader row (ruling F-R18): with the flash empty,
> and after the first programming before a power cycle, the witness must read FAULT (HIGH).

- **Task 14 (the on-target checks the host models cannot make):** the new README's bring-up list names, on the board, the DIP read's timing on PA11/PA12/PA6 against the 74HC165's (a scope on the 50 holds of ≥ 1 µs, and a full sweep of the switches read back in the status line), the ADC's readings (`vbat=`, the two packs and VREFINT against a meter, with O-1 above), and the status line on the wire (115 200 8N1 on PA2, every line whole while the pass keeps its phase; `TP_BENCH_MCU` on PD0 for the pass's timing in a debug build), and points at parent §12's rows from Tasks 9, 10 and 13 rather than restating them.
- **Ruling F-R26 (Task 14 review 1, I-1, M-5): the bench row that closes F-R25.** F-R25's 1.5x guarantee is **provisional until this row passes**: its static bound adds a per-access APB bridge cost (`APB_WAIT_CYCLES = 4` in `tests/test_firmware_build.py`) that is assumed, not sourced, and a DMA contention charge derived from it. The row, on the board, with a WLJ_DEBUG image:
  1. Over at least 10⁵ passes, with frames playing and status lines streaming, read `wlj_pass_stats` over SWD. It passes if `max_ready_us` ≤ 500 (the read and the policy half, 1.5x to the 750 µs phase) and `max_tail_end_us` − 750 ≤ 166.7 (the tail, 1.5x to the next millisecond; both in µs from the start of the tick's millisecond, `wlj_note_us_into`, 2 µs counts). Use TP_BENCH_MCU (PD0) on the analyser alongside, for the gate-sample and kick edges. `late_writes_in_frame` must stay 0.
  2. Measure the bridge: on TIM16 at PSC 0, time 1000 back-to-back `TIM3->CNT` reads, 1000 USART2 register writes, and 1000 RAM loads. The per-access bridge cost is the peripheral loop's cycles less the RAM loop's, per access.
  3. Write the measured figure into `APB_WAIT_CYCLES`, citing this row. Check that `test_the_read_and_the_policy_half_leave_1_5x_margin_to_the_write_phase`, `test_the_pass_after_the_write_leaves_1_5x_margin_to_the_next_millisecond` and `test_1_5x_still_holds_at_twice_the_assumed_bridge_figure` still pass. By the test's own formula, break-even is about 16 cycles an access before the write and about 8 after (Task 14 report, fix round 1). A measured figure above 8 fails the after-the-write side and calls for F-R25's levers.
  - **Release versus debug (M-5):** the static bound covers the **release** image only. `wcet.py` refuses the debug image (`wlj_debug_hang`'s unbounded loop in `after_the_write`), and the debug read is slightly longer (the bench toggle). So on the bench, the debug image's timing comes from the `max_*_us` statistics, not from the release bound.
  - **Open item (Task 16 review 1; ruling F-R30 (4)):** the TIM16 loop in item 2 has no code.
    It needs a small debug hook that times the three loops and leaves the counts for SWD;
    bring-up owns it (`firmware/README.md`, open items). Task 16's `flash.py --debug` flashes
    the WLJ_DEBUG image the other rows need.

- **Ruling F-R28 (Task 15 review 1): the counter log on the board.** Carry each into the new README's bring-up list and parent §12's bench rows:
  1. **The persist while armed (M-6).** With a WLJ_DEBUG image, force a persist **while armed and mid-dose** (cross a 100-revolution boundary during a dose). On the analyser (TP_BENCH_MCU, PD0), record the gate-sample-to-next-gate-sample interval across it: it passes under 103 ms, expected about 44 ms (`test_a_persist_pass_keeps_kick_to_kick_inside_the_iwdg_window` bounds kick-to-kick at 43.71 ms, plus a read; Task 15 re-review 1, N-1). Read `wlj_pass_stats` over SWD for the pass after it (`max_ready_us`, `max_tail_end_us`), and confirm it counts in `late` and not in `late_writes_in_frame`.
  2. **One rollover, timed (M-6).** Fill a page (or start from a dump near its end) and time the persist that rolls over, PD0 to PD0: as a boot's first append it is a guard pad then the rollover, one page erase and five double-word programs, 40.625 ms at most (Task 15 re-review 1, N-1), against DS12991 Rev 6 Table 41's 40.0 ms erase and 125 µs program maxima.
  3. **ECC errors in the log mount (I-1).** Inject a single-bit error and then a double-bit error into two slots of the current page (RM0454 Rev 5 §3.3.8 allows a second program of a written double word only with zero data; a part-written program cut by a power loss is the other way). Expected: the box mounts and runs, the count from the last valid R record, and does not reset in a loop. This also settles ADDR_ECC's encoding (§3.7.6's 14-bit double-word offset, which flash.c uses, against §3.3.3's `[16:0]`).
  4. **The recovery, and its symptom (M-3).** If the mount resets in a loop anyway, the status line never appears and wl-xcon reports the box **dead**. A reflash does **not** clear it: this command writes only the program region and never erases pages 30–31. The recovery is an explicit SWD erase of 0x0800 F000–0x0800 FFFF (pages 30–31), which **resets the revolution count to 0**; the README states the OpenOCD line for it, outside `flash.py`, which never erases.

- [ ] **Step 1: Write the failing tests**

```python
def test_a_dirty_tree_is_refused_in_release_mode(): assert "uncommitted" in refusal(dirty=True)
def test_an_untagged_commit_is_refused_in_release_mode(): assert "tag" in refusal(tags=())
def test_a_tagged_clean_commit_builds_its_version_at_the_release_generation():
    assert (p.version, p.generation) == ("1.0.0+abc1234", POLICY_GENERATION)
def test_dev_mode_builds_generation_0_and_marks_a_dirty_tree():
    assert (p.version, p.generation) == ("0.0.0-dev+abc1234.dirty", 0)
def test_no_command_can_mass_erase_or_erase_a_range():
    assert not FORBIDDEN & set(" ".join(map(" ".join, p.openocd)).split())   # mass_erase, erase_sector, erase_address
def test_a_changed_counter_region_is_a_plain_failure():
    assert "revolution count" in run_with(pre=b"A" * 4096, post=b"B" * 4096).stderr and no_traceback
def test_a_missing_openocd_is_a_plain_error_with_the_install_line():
    assert "brew install open-ocd" in out and no_traceback
def test_the_readback_version_must_match(): assert "does not match" in run_with(readback=b"WLJFW1:9.9.9").stderr
```

- [ ] **Step 2: Implement.** Add the install line for Linux (`apt install openocd`) as well as
  macOS. Install OpenOCD on this dws (`brew install open-ocd`); if it cannot be installed, state
  the error. Record `openocd --version` for Task 17's `wl.yaml`. *(Ruling F-R29: OpenOCD is NOT
  installed, by the lab's rule against system-wide installs; the missing-OpenOCD error is the
  tested path, the dry run reports the missing tool and still prints the plan, and Task 17
  records "openocd: not installed on this dws".)*
- [ ] **Step 3: Run.** `python3 -m pytest tests/test_flash_script.py -q`, and
  `python3 firmware/tools/flash.py --dev --dry-run`. Expected: all pass; the dry run prints the
  plan.
- [ ] **Step 4: Rewrite `firmware/README.md`**
  - **What it is**, and the boundary rule (kept from the old README, with "Python" now "the C core
    mirrored from supervisor.py").
  - **The operating range, 0–85 °C at the MCU** (parent spec §4.3; Task 13 review 1): HSI16's
    error over that range uses 1.885 ms of the announcement's 2.5 ms tolerance; a box colder
    than 0 °C loses every announcement (fail safe).
  - **The layout.**
  - **Build and host tests:** `make -C firmware host target`, `pytest tests/test_c_core_*.py`.
  - **Flashing:** one command, what it refuses and why, dev mode, and the generation-0 warning.
  - **Wiring the ST-Link V3 Mini to the 4-pin SWD header.** Name the adapter cable from its
    STDC14 connector, and note there is no NRST pin. The box must be powered from its battery.
  - **A table mapping every plain error to its fix.**
  - **How to bump the policy generation.**
  - **Open items:** remove BLOCKING. N-2 is closed (Tasks 2 and 9) and N-5 is settled (Task 8).
    The in-flight-dose question under the change-while-armed rule stays open, with a pointer to
    main-plan Task 9e item 4.
- [ ] **Step 5: Commit** with `-m "firmware: one guarded flash command (tagged or dev gen 0, never erases the log, verifies, reads back); README rewritten"`.

On-board verification of the flash command is a bring-up step. Task 17 adds it to main-plan Task 16.

---

### Task 17: The wl-xcon interface note, `wl.yaml`, and cross-references **[agent]**

**Files:**
- Create: `docs/wl-xcon-interface-note.md`, `tests/test_interface_note.py`
- Modify: `wl.yaml`
- Modify: `docs/superpowers/plans/2026-09-12-wl-juicer.md`:
  - Task 9b Step 7;
  - Task 9e items 2, 3 and 5;
  - Task 16, the bring-up lines for the rows Tasks 9, 10 and 13 added, plus the first real
    flash;
  - Task 16 and the wl-sync note's owner (hand-on from Task 7 review 1, I-3): the witness
    recorder (wl-sync `J5B`) must timestamp finely enough that, with Task 13's J_edge,
    J_edge + r_rec <= 0.6 ms on a 100 ms field gap (in practice about 0.5 ms or better: a
    recorder that floors both edges to a 1 ms tick has r_rec up to 1 ms on a duration, which
    fails it; Task 7 re-review 1, N-3), or a correct frame reads unreadable;
  - Task 12 (floorplan) and Task 14 (chassis): the tube-reset button sits recessed inside the
    lid, reachable only with it open, and the status connector enters with the coaxes;
    as built at Task 10 (`hardware/part-selection.md` §11): the button is a 6 x 6 mm
    through-hole B3F-1002-G (4.3 mm, 1.76 N), and the connector an M8 x 1.0 panel receptacle,
    M8S-03PMMR-SF8001, front-mounted with its nut on a 2.0-4.0 mm wall (8.1 mm cut-out with a
    7.1 mm flat, Amphenol LTW drawing Rev C), its shell and nut bonded to the wall; the
    TPD2E1B06 within 10 mm of J12 (ES-001), its ground vias to the `GND_ISO` island; and the
    isolator's keep-out (parent §7.5 ISO-KO): no copper on any layer between the ISO7710's pin rows,
    the `GND_ISO` island ≥ 8 mm (SLLSER9E §5.6 CLR/CPG for DW) from side-1 copper, inner
    planes cut back under it;
  - the net-naming note that §4.3's "drives exactly three things" is superseded.
- Modify: parent spec §4.3. The supervisor also drives `QUEUE_OVERFLOW_CLR_N` and the one-way,
  isolated status TX, neither of which can reach ARM. N-2 is closed by the gate tap.

**Interfaces:**
- Consumes: `wl_juicer/status_link.py` (Task 6) and Task 10's connector and cable.
- **Step 9e (ruling R-L56 8): the line carries `packs=<A>,<B>` after `vbat=`,** an interface
  change made after Task 6 was complete (Task 6's ledger note). The note lists it, says it is
  reporting only (ARM follows `vbat`), and says: below 3.00 V means no pack or a blown fuse
  (1.00 V until main plan Step 9m fix round 1, ruling R-L76); up to about 1.55 V at 66 °C from
  LTC4414/FET leakage is expected (0.3 V with the LTC4412HV until main plan Step 9m), so a
  consumer tests the threshold,
  never `== 0.00`. The longest line is 216 bytes (`LONGEST_LINE_LEN`, with `,unsaved`; 208
  when this was written: final review M-1), under the 256-byte cap.

- [ ] **Step 1: Read before writing about another repository** (`CLAUDE.md`).
  - Run `wlo show wl-xcon`; it resolves to wl-xcon, alias wl-expcontroller, and runs on
    rig/task.
  - Read the passages in `../wl-xcon`'s own docs that the note relies on.
  - Follow `docs/wl-sync-interface-note.md`'s style: a "Written" date, why now, and the binding
    source.

- [ ] **Step 2: Write the failing test**

```python
def test_the_note_opens_by_saying_the_link_is_not_evidence_of_delivery():
    first = note().split("\n\n")[1]          # the paragraph after the title
    assert "not evidence" in first and "witness" in first
def test_the_example_line_in_the_note_parses_with_a_valid_crc():
    assert parse_status_line(example_line(note())) is not None
def test_the_note_lists_every_field_in_the_order_the_firmware_sends():
    assert fields_in_note(note()) == ["seq", "armed", "why", "vbat", "packs", "revs", "ovf", "gen", "fw", "cfg"]
def test_the_note_states_the_attribution_rule():         # ruling F-R16b, spec §2.2
    rule = section(note(), "Attributing an arm")
    assert "3980 ms" in rule and "unannounced" in rule and "250 ms" in rule
    assert str(ATTRIBUTION_WINDOW_MS) == "3980"   # from tests/test_supervisor_abandon.py
```

- [ ] **Step 3: Write `docs/wl-xcon-interface-note.md`.**
  - **Its first lines:** nothing on this link is evidence that a reward was delivered; the
    witness line to wl-sync `J5B` is the only evidence.
  - Then:
    - the physical layer: isolated, one-way, 115200 8N1, the host side powered from the
      adapter's VCC (3.3 or 5 V), the connector pinout;
      - **as built at Task 10** (`hardware/part-selection.md` §11): TI ISO7710DWR, default
        output HIGH (idle) when the box is off or PA2 is not driven; M8 3-pin, from the
        Amphenol drawing (Rev C): pad 1 = contact 1 (brown) `STATUS_VCC_ISO`, pad 2 = contact 4
        (black) `STATUS_TXD_ISO`, pad 3 = contact 3 (blue) `GND_ISO`; the builder still beeps
        the cut end to the pads before wiring the adapter, as confirmation;
      - **VCC comes from the adapter's I/O-level supply** (review 1, M-7a): VCC sets the line's
        HIGH, so a raw 5 V VCC pin into an adapter whose RX is 3.3 V-only, not 5 V-tolerant,
        overdrives that RX (the 1 kΩ in series limits the current, it does not fix the level);
      - **one line can be lost at the box's power-up or power-down** (review 1, M-7b; SLLSER9E
        Table 7-2 note 2: the output is undetermined while VCC1 is between 1.7 and 2.25 V): a
        stray byte can precede the next line, which then fails the match. Hosts resync on
        `JUICER` and count the gap by `seq`;
      - the panel pins are protected on the isolated side (ruling F-R20): 1 kΩ in series on
        TXD, a TPD2E1B06 from TXD and VCC to `GND_ISO`, and a BAT54C into VCC2 (one diode in
        series, the other clamping VCC2 to `GND_ISO`), so a reversed cable does no damage; from a 3.3 V adapter VCC2 is ≥ 2.62 V and the HIGH at the adapter's RX
        ≥ 0.7 × its VCC;
      - **while the MCU's boot loader runs** (an empty flash, or a reset before a power
        cycle) the line idles HIGH and sends nothing unless 0x7F arrives on PA3 (AN2606 Rev 71
        Table 106, Fig. 63). PA3 idles HIGH and drops LOW in each QUIET window, which PRIME and
        PURGE can cause; no plausible QUIET pattern forms 0x7F, and anything the loader sends is
        8E1 ACK bytes. Hosts must count only
        lines that start `JUICER` and carry a valid CRC-8, so the loader reads as silence and
        the 2500 ms rule reports the box unplugged or dead;
    - the cable: shield bonded at the box only, never at the computer;
    - the line format, CRC-8 with its known answer, and `seq` and how to detect gaps;
    - the heartbeat and the 2500 ms silence rule;
    - coalescing;
    - the reason codes, and `armed`'s meaning (R1);
    - **attributing an arm to its announcement (ruling F-R16b, spec §2.2; its own section,
      headed "Attributing an arm").**
      - **The rule.** Attribute an arm to the last `ConfigAnnouncement` decoded within one
        frame, **3980 ms** (the longest frame_ms), before the arm's ARM edge. If there is
        none in that window, the arm is **unannounced**. Never fall back to an older
        announcement.
      - **The ARM edge** is the first `JUICER` line reading `armed=1` after one reading
        `armed=0`, or after `seq` restarts at 0, on wl-xcon's clock. It is 0–50 ms late, plus
        up to 17 ms on the wire.
      - **The announcement's time** is `ConfigAnnouncement.t_ms` on the witness record's
        clock (wl-sync `J5B`).
      - **Alignment.** wl-xcon must align the two clocks within ±250 ms.
      - **Why the window is one frame.** The arming announcement is 2010–2530 ms before ARM.
        Any older one is at least one more frame before it. F-R15a's wrong generation is
        outside the window.
      - Before writing this, read the passage in `../wl-xcon`'s docs that says how it
        timestamps status lines, and how it aligns to wl-sync (Step 1). If none exists, say so
        in the note, as an open item for wl-xcon.
    - `gen` 0 = a development build;
    - what a host must not do (there is no receive path);
    - `wl_juicer/status_link.py` as the reference parser.
- [ ] **Step 4: Update `wl.yaml`, then run `wl-check`**
  - Update the existing `arm-none-eabi-gcc` and `make` entries, which Task 11 added (a
    constraint only if the build needs one, with its reason; the `arm-none-eabi-gcc` `why` may
    name its binutils, `arm-none-eabi-nm`, which Task 11's test runs). Add `openocd`
    (`where: dws`; the version Task 16 recorded, with why).
  - **Vendored CMSIS installs nothing.** Run `wlo stack dws` before and after any entry for it,
    and keep it out of `third_party` if it would add an install; it is recorded in
    `firmware/vendor/README.md`.
  - `builds_on` stays `[dws]`, and `runs_on` stays `[]`. Update `status.phase` and `status.next`.
  - Then run:

```bash
pip install git+https://github.com/jakewesterberg/wl-manifest.git && wl-check
```

Expected: no findings. If it cannot run, state the error.

- [ ] **Step 5: Update the cross-references** listed under Files. Each item points at this
  plan's task:
  - 9b Step 7 is superseded by Tasks 11–16;
  - 9e item 2 is closed by Tasks 2 and 9;
  - 9e item 3 was decided 2026-11-07 and is executed by this plan;
  - 9e item 5: the battery is Task 5, priming/purging is the gate tap, the overflow is Task 4,
    the revolution source is Tasks 4 and 9, and the ABD UART is Task 8;
  - 9e item 6 (pad naming, N-5) is settled by Task 8.
- [ ] **Step 6: Run** `python3 -m pytest tests/test_interface_note.py -q`, then the default
  suite. Expected: all pass.
- [ ] **Step 7: Commit** with `-m "docs + wl.yaml: the wl-xcon status-link note (not evidence of delivery); toolchain and flasher in third_party; plan and spec cross-references"`.
