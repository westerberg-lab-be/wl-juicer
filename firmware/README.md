# firmware

MicroPython for the RP2040 supervisor MCU (3.3 V, matching `+3V3`).

**No policy in this file. Every decision lives in wl_juicer/supervisor.py, where it is
host-tested. If you find yourself writing an `if` here that decides whether a reward may happen,
it belongs upstairs -- and it belongs there because the hardware sequencer, not this MCU, is what
makes a dose. This file cannot make one and must not look like it could.**

`main.py` may contain only: pin reads, `CFG_PULSE` emission from `config_frame()`'s output,
`ARM` assertion from `should_arm()`, flash persistence for `RevolutionCounter`, and the
`QUIET_SW` output. The supervisor's whole authority over a dose is withholding `ARM`; the
witness line (`DOSE_PULSE`) is hardware and has no MCU pin in its path.

Copy `wl_juicer/supervisor.py` and `wl_juicer/witness.py` onto the board; supervisor imports
`JuicerConfig` and `Transition` from witness.

Pin numbers in `main.py` are unassigned (`None`) until bring-up. Until they are set the
firmware refuses to run, which leaves ARM de-asserted.
