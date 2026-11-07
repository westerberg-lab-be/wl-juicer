# firmware

Platform layer for the supervisor MCU. The placed part is an STM32G030C8Tx
(`hardware/gen/gen_juicer_sensors.py:929-971`), not an RP2040.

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

The loop de-asserts ARM in a `finally`. There is no watchdog yet: that depends on the runtime.

## Known open items (not firmware's to settle)

- `MIN_VBAT_MV` is `None`, so the board never arms until a battery threshold exists (P-5).
- `priming_or_purging` has no MCU input; hardware `RUN_PERMIT` covers it (P-5).
- `RevolutionCounter` has no source on the placed board (P-4).
- `PRESET_CLK`/`PRESET_LOAD` pins are annotated PA9/PA11 and PA10/PA12 on the sheet; confirm
  which against the netlist.
