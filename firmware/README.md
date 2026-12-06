# firmware

Platform layer for the supervisor MCU. The placed part is an STM32G030C8Tx
(`hardware/gen/gen_juicer_sensors.py` `_place_mcu()`), not an RP2040.

**`main.py` is removed; the C firmware of plan 2026-11-07 replaces it, and its Task 16 rewrites this file. Until then, what follows describes the retired `main.py`.**

## BLOCKING: runtime undecided

`main.py` has never run on a MicroPython interpreter or on hardware, and it cannot run on the
placed part as it stands (Task 9b review finding P-1):

- The STM32G030C8 has 64 KB flash and 8 KB SRAM (ST DS12991 Rev 4, Table 2, read from a
  distributor mirror). MicroPython's stated floor is 256 KB code and 16 KB RAM, and the stm32
  port has no build anywhere near a 64K/8K part (its only G0 target is a G0B1 with 352K/128K).
- `wl_juicer/supervisor.py` and `witness.py` import `dataclasses` and `typing`, which no
  MicroPython build provides.

Three options; the decision belongs to the owner, and nothing in this directory should be
extended until it is made:

1. Swap the MCU to an RP2040 (official MicroPython port; needs external flash, new pin map,
   BOM and SWD changes; the level shifters and polarities stay).
2. Use a larger STM32 the MicroPython port already targets (for example a G0B1). Footprint
   compatibility with the G030C8 is unchecked.
3. Keep the G030 and write the firmware in C, with `supervisor.py` as the reference model and
   test oracle (shared vectors, or the C logic compiled for the host and run against the Python).

Under 1 or 2, `supervisor.py` and `witness.py` must drop `dataclasses`/`typing` or gain a shim.

## The boundary

**No policy in this file. Every decision lives in wl_juicer/supervisor.py, where it is
host-tested. If you find yourself writing an `if` here that decides whether a reward may happen,
it belongs upstairs -- and it belongs there because the hardware sequencer, not this MCU, is what
makes a dose. This file cannot make one and must not look like it could.**

The same holds for the *meaning* of a raw level. Float and bypass polarity, the 16-bit DIP
word's bit order, and the inverter on `CFG_PULSE` are all pure, cited functions in
`supervisor.py`, tested against the generator's documented truth tables. `main.py` passes
levels in and executes the actions `loop_step()` returns.

`main.py` may contain only: pin reads, `CFG_PULSE` emission from `config_frame()`'s output,
`ARM` assertion from `loop_step()`, flash persistence for `RevolutionCounter`, and the
`QUIET_SW` output. The supervisor's whole authority over a dose is withholding `ARM`; the
witness line (`DOSE_PULSE`) is hardware and has no MCU pin in its path.

The loop de-asserts ARM in a `finally`, which also returns CFG_PULSE to net HIGH (disarmed
idle, through the inverter function). There is no watchdog yet: that depends on the runtime.

## Known open items (not firmware's to settle)

- **N-2, owner decision.** The supervisor cannot see the hardware ARM gate
  (`RUN_PERMIT AND PARK_N`). If it asserts ARM_SW while the gate is held low (PRIME or PURGE held, the
  index park running, or power-on reset), the mux keeps showing CFG_PULSE, the line goes HIGH after the
  frame's terminator, and a gate rise within T_fault reads as a delivered dose. Task 9e item 1's
  decoder minimum narrows this without closing it. A gate rise within `min_dose_ms` (103 ms at
  1 revolution and 1 kHz) now leaves a `ShortHigh`, refused. A rise between `min_dose_ms` and
  T_fault, 297 ms of window at every N, still reads as a dose. Options: a buffered read-only
  gate input (not a divider tap; Task 9c removed those), or return to the hardware-made
  terminator and fix P-3 in hardware. The residual is pinned by an `xfail(strict)` test.
- **N-5, fails safe.** The sheet and `main.py` call pads 33/34 PA9/PA10, but at reset they are
  PA11/PA12; PA9/PA10 only after `SYSCFG_CFGR1.PA11_RMP`/`PA12_RMP` is set (ST HAL header;
  RM0454 not read). Nothing sets it, so the preset reads 0x0000/0xFFFF, which is illegal and
  the board never arms. Whatever runtime is chosen must name PA11/PA12 or set the bit; the
  generator's "no remap" annotation looks backwards.
- **Dose in flight under the change-while-armed rule is unresolved.** Withdrawing ARM freezes
  `GATED_STEP` with `DOSE_ACTIVE` latched; whether the remaining steps complete after the
  re-arm, or the witness stall watchdog trips first, was not simulated. Needs a hardware
  answer (abort or freeze). The same applies to every existing withdrawal (float, battery, air).
  Re-review 1's clean-resume model also produced a possible second, short Dose with its onset at
  the re-arm instant; unconfirmed, for the same watchdog reason.

- `MIN_VBAT_MV` is `None`, so the board never arms until a battery threshold exists (P-5).
- `ArmInputs.gate_open` (which replaced `priming_or_purging` in firmware plan Task 2) has no
  MCU input on the placed board yet: it reads `ARM_GATE_X` through the one-way tap firmware plan
  Task 9 builds. Until then hardware `RUN_PERMIT` still holds ARM off during prime and purge (P-5).
- `RevolutionCounter` has no source on the placed board (P-4).
