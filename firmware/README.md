# firmware

The supervisor firmware for wl-xreward's STM32G030C8Tx (the placed part,
`hardware/gen/gen_juicer_sensors.py` `_place_mcu()`): C, on direct registers and the vendored
CMSIS headers, with no HAL and no RTOS. The supervisor's whole authority over a dose is
**withholding ARM**. It cannot make, time or certify a dose: the hardware sequencer makes every
dose, and the witness line (`DOSE_PULSE`), which has no MCU pin in its path, is the only evidence
one was delivered. Nothing on the status line is evidence of delivery.

Design: `docs/superpowers/specs/2026-11-07-wl-juicer-supervisor-firmware-design.md` (the firmware
spec) under `docs/superpowers/specs/2026-09-12-wl-juicer-design.md` (the parent spec). Plan:
`docs/superpowers/plans/2026-11-07-wl-juicer-supervisor-firmware.md`.

## The boundary

**No policy in the platform layer. Every decision lives in the C core mirrored from
`wl_xreward/supervisor.py` (`firmware/core/`), which is host-tested against the Python on every
vector. If you find yourself writing an `if` in `firmware/platform/` that decides whether a
reward may happen, it belongs in the core, and in `supervisor.py` first. It belongs there because
the hardware sequencer, not this MCU, is what makes a dose. The platform cannot make one and must
not look like it could** (firmware spec §4, "Policy in the platform layer").

The same holds for the *meaning* of a raw level. Float and bypass polarity, the DIP word's bit
order and the inverter on `CFG_PULSE` are pure, cited functions in `supervisor.py`, mirrored in
`firmware/core/wlj_levels.c`. The platform reads levels, passes them in, and drives what the
core's tick returns: `ARM_SW`, `CFG_PULSE`, `QUEUE_OVERFLOW_CLR_N`, the status line and the
counter log's writes.

## The operating range: 0–85 °C at the MCU

The supervisor runs on HSI16. Over 0–85 °C its error (DS12991 Rev 6 Table 38: −1.85/+1.55 %)
uses **1.885 ms of the configuration announcement's 2.5 ms tolerance**. Over −40–85 °C the clock
alone takes 2.93 ms and overruns it, so **a box colder than 0 °C loses every announcement** and
never arms on a wrong one: it fails safe, and it is outside what the design supports. Source:
parent spec §4.3, "Operating range" (firmware plan Task 13 review 1), and §2.2.1 for the 2.5 ms
(`CONFIG_PULSE_TOLERANCE_MS`).

## The layout

| Path | What it is |
|---|---|
| `core/` | The C policy core: levels, preset, reasons, frame, battery, counters, status line and the 1 ms tick (`wlj_core.h`). Freestanding C11. `policy_generations.json` records each policy generation's fingerprint. |
| `store/` | The wear-levelled counter log (`counter_log.h` documents the format), freestanding like the core. |
| `platform/g030/` | The STM32G030 platform: startup and clock, time base, IWDG, pins (`pins.h`), DIP read, STEP timer (TIM3), request timer (TIM1), ADC, UART, flash, `main.c`'s pass, and the memory map `juicer.ld`. |
| `vendor/` | ST's CMSIS core and G0 device headers, vendored unmodified (`vendor/README.md`, `MANIFEST.sha256`). |
| `tools/flash.py` | The one flash command (below). |
| `tools/counter_log.py` | Decodes a 4 KB dump of the counter log: `python3 firmware/tools/counter_log.py dump.bin`. |
| `tools/wcet.py` | The static worst-case cycle bound of the pass, which `tests/test_firmware_build.py` runs on every build. |
| `build/` | Build output, ignored by git. `build/target/juicer.elf` is the image; `build/flash/` holds the last flash's dumps, which the next run overwrites and `make clean` deletes. |
| `log-dumps/` | Counter-log dumps `flash.py` keeps as evidence when it refuses (below), ignored by git and outside `build/`, so no later run and no `make clean` removes them. Copy them off the machine and report them. |

## Build and host tests

    make -C firmware host target      # the host library for the tests, and the STM32 image
    make -C firmware size             # flash and SRAM use against the 60 KB and 8 KB limits
    python3 -m pytest tests/test_c_core_*.py -n auto     # the C core against supervisor.py
    python3 -m pytest tests/test_firmware_build.py tests/test_counter_log.py tests/test_flash_script.py -n auto

`make host` needs a host C compiler (`cc`); `make target` needs `arm-none-eabi-gcc` and its
binutils. Both are in `wl.yaml`'s `third_party`. Without one, the tests that need it skip, and a
skip reads green. **`WLJ_REQUIRE_TOOLCHAINS=1` makes each of those a failure instead**
(`tests/toolchains.py`): `flash.py` sets it, and so should any CI.

## Flashing

One command. Run it from the repository root, with the box on and powered from its battery,
and the ST-Link wired as below:

    python3 firmware/tools/flash.py              # a release
    python3 firmware/tools/flash.py --dev        # a development build, generation 0
    python3 firmware/tools/flash.py --debug      # a bench image (WLJ_DEBUG=1), generation 0
    python3 firmware/tools/flash.py --dry-run    # print the plan; build and flash nothing

It checks that OpenOCD is installed, asks you to confirm that **no animal is connected to the
reward line**, builds the image, checks what it built, and **tests the image it just built**
(below). The confirmation is there because the
reset that halts the MCU withdraws ARM (`ARM_SW` returns LOW through its 100 k pull-down,
`gen_juicer_sensors.py` `_place_mcu()`'s "RESET STATE"), mid-dose if a dose is running, which
is the open in-flight question below; and because after the MCU's first programming it runs
ST's boot loader until a power cycle. Then, in one OpenOCD session, it halts the MCU, dumps the counter log,
programs and verifies the image, dumps the counter log again and reads the image's version
(`wlj_fw_id`) back. The new image is still halted at that point, so it has not yet run. It
requires the two dumps to be byte-identical and the version to be the one it built, prints the
revolution count and the last firmware to boot, and starts the image. `--yes` skips the
question.

**It tests the image before it flashes it** (final whole-branch review, I-1 and M-6; ruling
F-R36). After the build, and before any OpenOCD session, it runs `tests/test_firmware_build.py`
on **the image it just built**: `WLJ_FIRMWARE_BUILD` names its build directory, so the tests
read that `juicer.elf` (and make's output beside it, `target/make-output.txt`) instead of
building their own, and `WLJ_REQUIRE_TOOLCHAINS=1` makes a test whose toolchain is missing fail
instead of skipping. These are the ARM-safety proofs: the IWDG's two rules, the 1.5× pass
margins, the stack's depth, the image's layout against the counter log. For a release it first
runs the policy-fingerprint test and the C core's replay of the fingerprint's inputs, so a release
cannot flash generation *k* with a policy, in Python or in C, that is not generation *k*'s. **Any failure, error or skip refuses**, and nothing is flashed. This takes
a minute or two, and needs `pytest` and `pytest-xdist` (`python3 -m pip install -e '.[dev]'`).
For a bench image (`--debug`) the tests marked `release_image` are deselected: they are the
static timing proofs of the release image, which `wcet.py` cannot run on a debug image (its hang
hook is an unbounded loop). Everything else runs on it. The dry run prints the commands.

**What it refuses, and why:**

- **A release from a tree with uncommitted changes, or without exactly one `fw-v<M>.<m>.<p>` tag
  at HEAD.** A release names one commit, and its version is `<M>.<m>.<p>+<hash7>`. An untracked
  file under `firmware/` counts as a change, because the build compiles every `.c` it finds.
  To release, commit, then `git tag fw-v1.0.0`, then run it.
- **Anything that could erase the counter log.** The log holds the pump's revolutions since the
  last tube change, and it lives in flash pages 30–31 (`juicer.ld`'s `__counter_log_start` to
  `__counter_log_end`). `flash.py` never mass-erases, and never erases a sector or an address
  range. OpenOCD's `program` runs `flash write_image erase`, which erases every sector its
  sections span, **the gaps between them included** (OpenOCD user's guide, `flash write_image`),
  so `flash.py` requires every loaded segment to end at or below the log's first page.
  **A reflash therefore keeps the count.** The only way
  to erase the log is the recovery below, by hand.
- **A debug image by accident.** A release or `--dev` build always passes `WLJ_DEBUG=0` and both
  IWDG controls at 0 on make's command line, whatever your environment says, and checks the
  built header for them.
- **A debug image as a release.** `--debug` always builds generation 0.

**Development builds** (`--dev`): any tree, version `0.0.0-dev+<hash7>`, with `.dirty` appended
when the tree has uncommitted changes. **Generation 0.** Every configuration frame the image
announces carries generation 0, so every record armed by it is flagged generation 0: an untagged
build, not a release. `flash.py` prints that banner before and after. Never run an experiment
on a development build.

**Bench images** (`--debug`, which implies `--dev`): a development build with `WLJ_DEBUG=1`,
version `0.0.0-dev+<hash7>[.dirty].debug`, **always generation 0**, for parent spec §12's
bench rows. It carries `wlj_debug_hang` and `wlj_debug_stall_ms`, which anything on SWD can
write to hang or stall the supervisor, and drives PD0 (`TP_BENCH_MCU`). `--iwdg-control
no-unlock` builds the IWDG negative control that never arms and resets about every 0.5 s;
`--iwdg-control long` the one with an 87–101 ms timeout (both only with `--debug`, as the
Makefile requires). The same guards apply: no erase, the log dumped before and after, the
read-back. **Never with an animal**, and flash a release before the box is used again.

**After the MCU's first programming, switch the box off and on.** On an empty flash, and on every
reset after a first programming until a power-on reset, the MCU runs ST's boot loader
(RM0454 §2.5; `juicer.ld`'s header), and the witness reads FAULT while it does (ruling F-R18;
parent spec §12, "The witness reads FAULT while the MCU runs its boot loader"). The new image
records its own identity in the counter log the first time it boots.

### Wiring the ST-Link V3 Mini to the SWD header

The board's SWD header is **J11**, a 1×4, 2.54 mm pin header: pin 1 `+3V3`, pin 2 `SWDIO`
(PA13), pin 3 `SWCLK` (PA14), pin 4 `GND` (`hardware/gen/gen_juicer_sensors.py`, `_place_mcu()`).
**It has no NRST pin**, so OpenOCD cannot reset the MCU through NRST or connect under reset.

The STLINK-V3MINIE's target connector is an **STDC14**: 2 × 7 pins at 1.27 mm (Samtec
FTSH-107-01-L-DV-K-A; ST UM2910 Rev 5 §6.3 and Table 4), and the probe ships with an
STDC14-to-STDC14 flat cable (§1 and §5.3). Reaching J11 takes that cable into an STDC14 breakout to 2.54 mm pins, wired by
UM2910 Table 4:

| STDC14 pin | Signal | J11 pin |
|---|---|---|
| 3 | T_VCC (an input: the probe senses the target's voltage) | 1, `+3V3` |
| 4 | T_SWDIO | 2, `SWDIO` |
| 6 | T_SWCLK | 3, `SWCLK` |
| 5 (or 7) | GND | 4, `GND` |

Leave every other pin unconnected; pins 1, 2 and 9 are "Do not connect on target". The breakout
part is not chosen yet (open items, below).

**Power the box from its battery.** The probe supplies no power to the target (UM2910 Rev 5 §1, note).
For the same reason, J11's `+3V3` is only a sense line, never a supply. Note also that a probe
on an earthed computer ties the box's `GND` to earth, so the floating-box rows of parent spec §12 are never run
with the probe attached.

### Every error, and its fix

Every failure prints one plain line starting `flash.py:` and exits with status 2.

| The error says | What to do |
|---|---|
| OpenOCD is not installed | Install it: on macOS `brew install open-ocd`, on Debian or Ubuntu `sudo apt install openocd`. Then run again. |
| The build tools are missing | Install `make` and the Arm GNU Toolchain (`arm-none-eabi-gcc`, with its binutils). |
| The tree has uncommitted changes | Commit or discard them, or flash a development build with `--dev`. |
| HEAD has no release tag / more than one release tag / is not a release tag | Tag the commit once, `git tag fw-v<M>.<m>.<p>` (M at most 65535, m and p at most 255), or use `--dev`. |
| Not confirmed | Disconnect the reward line from every animal, run again, and type `yes`. |
| The build failed | Read make's last lines, printed above the error, and fix it. Nothing was flashed. |
| The image built is not the one planned | Run `make -C firmware clean`, then flash again. |
| The image's `__counter_log_start` and `__counter_log_end` are not the pages flash.py protects | `juicer.ld` changed: make `linker_layout` in `flash.py` agree with it. Nothing was flashed. |
| juicer.ld no longer defines the counter log the way flash.py reads them | The same: update `linker_layout`. |
| juicer.ld's counter log is … bytes, but the log's format is … | `juicer.ld` and `firmware/tools/counter_log.py` disagree about the log's size: make them agree. Nothing was flashed. |
| The image's wlj_fw_id is not at juicer.ld's WLJ_FW_ID_ADDR | `juicer.ld` or `main.c` moved the version: fix it. Nothing was flashed. |
| arm-none-eabi-readelf found nothing to load in the image | Run `make -C firmware clean`, then flash again. Nothing was flashed. |
| The image reaches into or past the counter log's pages | The image has outgrown its 60 KB, or `juicer.ld` is wrong. Nothing was flashed. |
| The image's own tests (tests/test_firmware_build.py) did not all pass on the image just built | Read pytest's last lines, printed above the error. A skip, or a failure that names `WLJ_REQUIRE_TOOLCHAINS`, means a tool is missing: install it. Any other failure is the image breaking one of its proofs: fix the code. Nothing was flashed. |
| The policy-fingerprint tests did not pass | A release only. If only the C core's replay failed, the C core disagrees with the policy: fix it. Otherwise the arming policy changed without a new generation: follow "Bumping the policy generation" below, tag again and flash. Nothing was flashed. |
| The tests that must pass before a flash could not run | `pytest` or `pytest-xdist` is missing: `python3 -m pip install -e '.[dev]'` in the repository. Nothing was flashed. |
| flash.py must run from a git checkout of wl-xreward | Run it in a clone of the repository: the commit names the build. |
| A bench (debug) image is never a release | Use `--debug` alone; it implies `--dev`. |
| --iwdg-control … needs a bench image | Add `--debug`, or drop `--iwdg-control`. |
| OpenOCD could not reach the MCU or read the counter log | Check the wiring, and that the box is switched on and on its battery. Nothing was written. If the box is in a reset loop, see the recovery below. |
| Programming failed or did not verify | Do not connect an animal. Check the wiring and run again. |
| The image was programmed and verified, but a dump of the counter log is incomplete | Do not use the box. Run again: the next run dumps and compares again. If it repeats, the log may hold a double ECC error; see the recovery below. |
| OpenOCD failed while reading the version back | Run again before the box is used. |
| The counter log changed during flashing | Do not use the box. `flash.py` kept both dumps under `firmware/log-dumps/`: `log-changed-before-<time>.bin` is the count as it was, and `log-changed-after-<time>.bin` the log after. Report them. |
| The counter log holds data but neither page has a valid header … was NOT started | The log is neither fresh (all 0xFF) nor readable, and the new image's first boot would erase it, so `flash.py` flashed and verified the image but did not start it. Leave the box halted, or switch it off and keep it off. Report the dump it kept under `firmware/log-dumps/log-unreadable-<time>.bin`, which no later run and no `make clean` removes. Only then decide on the recovery below: the erase resets the count to 0, and that is your decision, never `flash.py`'s. |
| The counter log holds a higher count (N revolutions) on a page whose header is unreadable than the one the image would mount (M) … was NOT started | The newer page's header no longer reads, so the image would mount the older page, show M instead of N, and erase the newer page at its first rollover. `flash.py` flashed and verified the image but did not start it. Leave the box halted, or switch it off and keep it off. Report the dump it kept under `firmware/log-dumps/log-header-lost-<time>.bin`, and write down N as the tube's count. Only then decide on the recovery below, which resets the count to 0. One case is not refused: a rollover cut before its header leaves one R record, the append in flight, on a headerless page, which the format allows to lose. |
| warning: the counter log's current page holds records that do not read and no readable revolution count | Not a refusal: the image is started. The count printed is the firmware's fallback (an older R, or 0) and may be lower than the true count. Report the dump kept under `firmware/log-dumps/log-counts-unreadable-<time>.bin`, and check the count against your records. |
| The version read back does not match | Run again. If it repeats, check that the probe is on this box. |
| OpenOCD reported an error after every step had completed | Run again before the box is used. |
| The image is flashed and verified, but OpenOCD could not start it | Switch the box off and on. |
| stopped (Ctrl-C) | If it stopped while programming, the image may be incomplete: run again before the box is used. |
| An unexpected error stopped it | A bug in `flash.py`. Run again, and report the line if it repeats. |

## The counter log, and its recovery

Two flash pages, 0x0800 F000–0x0800 FFFF (pages 30–31), hold the revolution count since the last
tube reset and the identity of the firmware that last booted, as a wear-levelled log. The format
and its guarantees are in `store/counter_log.h`: a torn write loses at most the append in flight,
and a power cut never loses the page. The count is persisted every 100 revolutions
(`REVS_PERSIST_EVERY`). To read a dump, use `python3 firmware/tools/counter_log.py dump.bin`.

**The symptom of a log the firmware cannot mount (ruling F-R28 (4)).** If mounting the log resets
the MCU in a loop, the status line never appears, and wl-xcon reports the box **dead** after
2500 ms of silence. **A reflash does not clear it**, because `flash.py` writes only the program
region and never erases pages 30–31.

**The recovery is an explicit erase of pages 30–31 over SWD, and it resets the revolution count
to 0.** Write down the last count the status line showed, and which tube is fitted. Then, with
no animal connected and the box on its battery:

    openocd -f interface/stlink.cfg -f target/stm32g0x.cfg -c init -c "reset halt" \
        -c "dump_image log-broken.bin 0x0800F000 4096" \
        -c "flash erase_address 0x0800F000 0x1000" -c "reset run" -c shutdown

The dump keeps the broken log as evidence; if it fails, because a double ECC error stops the read,
drop that `-c` and run the line again. Keep `log-broken.bin` with the other evidence in
`firmware/log-dumps/`. This line is deliberately not part of `flash.py`, which never erases
anything. Afterwards, the next status line reads `revs=0`. Re-enter the count the
tube had by hand in your records, since the box now counts from 0, and report the dump.

**A residual risk on the box itself (ruling F-R32 (2)).** One double-bit ECC error in one header
word, on the newer page, loses the count at the next rollover, with no `flash.py` involved: the
box mounts the older page, whose count is lower, and its first rollover erases the newer page.
ECC corrects a single-bit error, so it takes two bits in the same word. It shows as **a drop in
the status line's `revs=`** after a reset, with no `,unsaved` mark. If you see one, keep the box
powered (a dump needs it) and halt it at once, so no further rollover runs: connect the probe and
run the recovery line above **without** its `flash erase_address` and `reset run`, which halts,
dumps pages 30–31 and leaves it halted. Then switch it off and report the dump (Task 16
re-review 3, R3-M4). `flash.py` refuses to start an image over such a log, unless both bad bits
lie in the word's ECC bits, which a dump cannot see (R3-M3); a reboot alone does not stop. The
log format is unchanged for now; the bring-up review decides whether to change it.

## The status line, briefly

`wl_xreward/status_link.py` is the reference, and Task 17's wl-xcon interface note is written from
it. One line on PA2 (USART2), 115 200 8N1, through the isolated link: on a change, at most every
50 ms and only once the last line has finished, and a heartbeat about every 1000 ms (on the box
at most about 1096 ms apart: the note's §4 has the figures). The format is
`JUICER seq= armed= why= vbat= packs= revs=[,unsaved] ovf=[,stuck] gen= fw= cfg= *HH`, with a
CRC-8.

- **`ovf` counts latch sets** of the reward-queue overflow, not blocked edges. A blocked edge
  within about 5 ms of a counted one, or inside a flash stall that stretches its clear, merges into
  it, so `ovf` can undercount a burst and never overcounts (Task 4 review 1, (a);
  `OVERFLOW_CLR_MS` = 5).
- `,stuck` is a hardware fault, and `,unsaved` means the last write of the count failed. Both are
  reported, and neither withholds ARM.

- **`why=stall`** stands in place of `gate` once the gate has been closed for 10 ms with no step since it closed: a jam or a dead
  encoder. `gate` is then a button, its park, or a closure's first 10 ms. A fault that silences the STEP tap makes every closure read `stall`.
- **`why=limit`** is the limit on doses, and **`why=prime`** the limit on `PRIME` and `PURGE`. The longest line is 234 bytes.

## The limit on doses

**Parked with this design (2026-12-24). Fix before it is ever built:** parent spec §3.1's open items R1 to R7 and the `Q203` short. R1: a healthy box can, rarely, be stopped for good.

The one rule here that stops the box for good. The core counts requests (PA8, TIM1) and doses (from the STEP count), and
drops `ARM_SW` when a dose starts that nobody asked for, when one runs longer than the preset, when a request gives no steps, or when steps appear with
the box disarmed and no button pressed. Parent spec §3.1 has the rule, what still reaches the animal, and what it does not cover.

- **To release it, switch the box off for at least 10 s, and on.** An MCU reset does not (`platform/g030/kept.c`: two words of SRAM that the start-up leaves alone). It is a hardware fault: find it first (design-review BL-46 lists the nets).
- **`wlj_read_raw` must read STEP, then the requests, then the gate.** In any other order a healthy box can be stopped.
- The action is one function, `stop_the_motor` in `core/wlj_tick.c`: `ARM_SW` LOW, and `MOTOR_CUT_MCU` (PB5) HIGH, which takes the motor's current away. `wlj_safe_outputs` keeps the cut if the kept words ask for it, so a fault handler or a refused start does not let the motor go.
- **`why=prime`** (`press_limit_step`): a `PRIME` or `PURGE` of 81 000 steps (120 s, 20.25 mL; decided by the owner, 2026-12-24) is cut until it is let go, 100 ms with no STEP. `tests/test_prime_limit.py`.
- Tests: `tests/test_dose_limit.py`, the placed netlist's queue closed through the real tick.

## The battery rule

ARM is withheld when the **rested** pack voltage, averaged over a 1 s window, is **below
6.70 V**, and allowed again once it reaches **6.90 V** (ruling F-R17; firmware spec §2 item 8;
`VBAT_OFF_MV`, `VBAT_ON_MV` and `VBAT_WINDOW_MS` in `supervisor.py`). "Rested" means no STEP
edge on the tick and none in the 100 ms before (`VBAT_REST_MS`). A window with fewer than 100
rested samples keeps the previous figure. The ADC is calibrated against the MCU's internal
reference, VREFINT, using the factory calibration word. A calibration word outside
`VREFINT_CAL_MIN`–`VREFINT_CAL_MAX`, or a VREFINT reading that implies a VDDA outside its band,
is no reading (`supervisor.py`, `vbat_reading`).
No reading means not armed. 6.70 V leaves the loaded voltage at or above the 6.4 V torque floor
after the 135 mV dose increment, about 5 mV for warm FETs and fuse, and the reading's own error
(parent spec §5.4; `hardware/part-selection.md` §10.6).

## Bumping the policy generation

The policy generation (1–7; 0 is a development build) is announced in every configuration
frame, so that a record says which arming policy armed it. Bump it whenever the arming policy
changes:

1. Change the policy in `wl_xreward/supervisor.py`, then mirror it in `firmware/core/`.
   `tests/test_c_core_tick.py`'s `test_the_policy_fingerprint_matches_the_recorded_generation`
   fails, because what the tick does with the frozen inputs
   (`tests/policy_fingerprint_inputs.jsonl.gz`) has changed.
2. Raise `POLICY_GENERATION` in `wl_xreward/supervisor.py` and `WLJ_POLICY_GENERATION_RELEASE` in
   `firmware/core/wlj_core.h` to the same number
   (`test_release_generation_is_the_same_in_c_and_python`).
3. Record the new fingerprint, `tests.policy_vectors.policy_fingerprint()`, under the new number
   in `firmware/core/policy_generations.json`. Keep the old entries.
4. Re-record the inputs (`python3 -m tests.policy_vectors --record-fingerprint-inputs`) only if
   the inputs themselves must change, and then in the same commit (ruling F-R22).
5. Commit, tag the next `fw-v<M>.<m>.<p>`, and flash a release. `flash.py` builds a release at
   `POLICY_GENERATION`.

Generation 2 (Step 9t, 2026-12-23): the frame's lit terminator is 50 ms, was 100, so ARM rises
before a far end can call the box ready (60 ms lit).
Generation 3 (Step 9u, 2026-12-24): the limits on doses (`limit`) and on `PRIME` and `PURGE` (`prime`), the motor's cut, and the name for a stall (`stall`), above.
**Every reader of the status line must know the three words before a generation 3 image is fitted:** the reference parser refuses a
reason it does not know, and a refused line counts as lost.

## Bring-up: what the host tests cannot show

On-board verification of `flash.py` itself is a bring-up step (main-plan Task 16). These are
the firmware's checks on the first board, in addition to parent spec §12's rows. Run item 8,
`flash.py`'s own assumptions about OpenOCD, before relying on `flash.py`.

1. **The first programming, and the boot loader (ruling F-R18).** Run parent spec §12's
   boot-loader row: with the flash empty, and again after the first programming before a power
   cycle, the witness must read FAULT (HIGH).
2. **The battery reading against a meter (Task 5 re-review 2, O-1; ruling F-R18).** Compare
   the status line's `vbat=` against a meter on VBAT at three supply voltages. **A reading HIGH
   by more than 141 mV fails.** F-R17's cutoff leaves 6700 − 135 − 5 − 6400 = 160 mV for the
   reading. Bring-up at room temperature on a fresh part cannot see three terms of
   `hardware/part-selection.md` §10.6: VREFINT's tempco (8.4 mV), the string's TCR (3.8 mV) and
   VREFINT's long-term drift (6.7 mV), 18.8 mV in all. 160 − 18.8 = 141.2 mV
   (`tests/test_supervisor_battery.py::test_bring_up_fails_a_reading_high_by_more_than_141_mv`).
   A reading high by more than 125.1 mV (the 143.9 mV worst case less the same terms) means a
   term was missed, so report that too. This check also catches a wrong-value R91 or VBAT string.
   A VREFINT that reads low inside the VDDA band, from too short a sampling time for example,
   scales every reading up by as much as about 13.5 %, and no core rule can tell that from a
   high rail. Then, on a bench supply, show that the box **refuses to arm at a metered 6.60 V
   and arms at 7.05 V**: 300 mV under and 150 mV over the 6.90 V on-threshold, the second clear
   of the worst-case error. Repeat the meter check at every tube change (parent spec §9).
3. **The peripherals on the board (Task 14).**
   - The DIP read's timing on PA11 (clock), PA12 (load) and PA6 (data), against the 74HC165's:
     scope the 34 holds of at least 1 µs each (`platform/g030/dip.c`). Then sweep every switch
     and read each back in the status line's `cfg=`.
   - The ADC's readings: `vbat=`, both packs (`packs=`) and VREFINT against a meter, with item 2.
   - The status line on the wire: 115 200 8N1 on PA2, every line whole while the pass keeps its
     phase. `TP_BENCH_MCU` on PD0 (TP1) gives the pass's timing in a debug build.
   - The request timer (Step 9u): one reward pulse adds one to `TIM1->CNT`, **also while a flash page is being erased**
     (parent spec §12). RM0454 implies it and does not say it.
4. **The pass's timing and the APB bridge (ruling F-R26).** F-R25's 1.5× guarantee is
   **provisional until this row passes**. Its static bound adds a per-access APB bridge cost,
   `APB_WAIT_CYCLES = 4` in `tests/test_firmware_build.py`, that is assumed, not sourced. With a
   `WLJ_DEBUG=1` image:
   1. Over at least 10⁵ passes, with frames playing and status lines streaming, read
      `wlj_pass_stats` over SWD. It passes if `max_ready_us` ≤ 500 (the read and the policy
      half, 1.5× to the 750 µs phase) and `max_tail_end_us` − 750 ≤ 166.7 (the tail, 1.5× to
      the next millisecond), both in µs from the start of the tick's millisecond, in 2 µs
      counts. Put PD0 on the analyser alongside, for the gate-sample and kick edges.
      `late_writes_in_frame` must stay 0. The maxima are sticky: run the row's negative control
      (a 1 ms `wlj_debug_stall_ms`, which must push `max_ready_us` past 1000) last, or zero
      `max_ready_us` and `max_tail_end_us` over SWD after it, and run it with no frame playing,
      since a 2 ms tick gap (`FRAME_LATE_TICK_MS`) abandons a frame.
   2. Measure the bridge. **The code for this does not exist yet:** a small debug hook that runs
      the three loops below and leaves their cycle counts for SWD to read, owned by bring-up
      (open items). On TIM16 at PSC 0, time 1000 back-to-back `TIM3->CNT` reads, 1000
      USART2 register writes and 1000 RAM loads. The per-access bridge cost is the peripheral
      loop's cycles less the RAM loop's, divided by the accesses.
   3. Write the measured figure into `APB_WAIT_CYCLES`, citing this row, and **record beside
      it that it was measured on a `WLJ_DEBUG=1` image** (and which: `--iwdg-control long`
      reloads at RL 92, not 69), not on the release image the static bound describes (final
      whole-branch review, M-7). Then check that the three 1.5× tests in
      `tests/test_firmware_build.py` still pass. Break-even is about 16
      cycles an access before the write and about 8 after. A figure above 8 fails the
      after-the-write side and calls for F-R25's levers.

   The static bound covers the **release** image only: `wcet.py` refuses the debug image, whose
   read is also slightly longer. So the debug image's timing comes from the `max_*_us`
   statistics, not from the release bound (M-5).
5. **The counter log on the board (ruling F-R28).**
   1. **A persist while armed (M-6).** With a `WLJ_DEBUG=1` image, force a persist **while
      armed and mid-dose**, by crossing a 100-revolution boundary during a dose. On the analyser
      (PD0), record the gate-sample-to-next-gate-sample interval across it. It passes under
      103 ms (a bound set when the shortest dose the decoder takes was 103 ms; it is 152.6 ms since Step 9n, so this is the stricter limit, kept), and should be about 44 ms: kick-to-kick is bounded at **43.65 ms**
      (`test_a_persist_pass_keeps_kick_to_kick_inside_the_iwdg_window`), plus a read. Wherever
      the measured interval is written down, record beside it that it was measured on the
      `WLJ_DEBUG=1` image, whose read is slightly longer and whose timing the release bound does
      not cover (M-7). Read
      `wlj_pass_stats` for the pass after it (`max_ready_us`, `max_tail_end_us`), and confirm
      that it counts in `late` and not in `late_writes_in_frame`. Zero the `max_*_us` maxima
      over SWD before the persist, and again after the row's 20 ms stall control.
   2. **One rollover, timed (M-6).** Fill a page, or start from a dump near its end, and time
      the persist that rolls over, PD0 to PD0. As the boot's first append it is a guard pad and
      then the rollover: **one page erase and five double-word programs, at most 40.625 ms**
      against DS12991 Rev 6 Table 41's 40.0 ms erase and 125 µs program maxima (re-review 1,
      N-1). Later in a boot it is one erase and four programs.
   3. **ECC errors at the log's mount (I-1).** Inject a single-bit error, then a double-bit
      error, into two slots of the current page. RM0454 Rev 5 §3.3.8 allows a second program of
      a written double word only with zero data, so the other way to make one is a program cut
      by a power loss. Expected: the box mounts and runs, with the count from the last valid R
      record, and does not reset in a loop. This also settles ADDR_ECC's encoding: §3.7.6's
      14-bit double-word offset, which `flash.c` uses, against §3.3.3's `[16:0]`.
   4. **The recovery, and its symptom (M-3).** Parent spec §12's row: a reflash keeps the
      count (`flash.py` must report "counter log unchanged" with the count the status line
      showed, so the row cannot pass on a dump that failed), and the SWD erase of pages 30–31
      above brings the box back with `revs=0`. The reset-loop symptom itself is shown only if
      item 5.3, or any other log, produces one: F-R28's fix is meant to make it unreachable.
6. **What ARM's withdrawal does to a dose in flight** (open item, below). Parent spec §12 has
   the row.
7. **Parent spec §12's firmware rows**, run as written there, not restated here:
   - from Task 9: "The ARM-gate tap follows the gate" and "The STEP tap counts commanded
     motion";
   - from Task 10: the status link's rows (no DC path, the floating box with a mains-earthed
     laptop, with the cable attached or absent, silent while the boot loader runs, pad to
     contact on the M8, the host side and a reversed cable) and "The tube reset";
   - from Task 13: "The watchdog resets a hung supervisor to disarmed", "The gate is never
     unread for 103 ms", "The configured IWDG timeout took effect", "Ticks stay punctual while
     a frame plays" and "CFG_PULSE's edges keep their widths".
8. **`flash.py`'s assumptions about OpenOCD** (Task 16 review 1). Its guarantees rest on five
   behaviours that the OpenOCD user's guide does not fully document:
   1. a failing `-c` command stops the session and OpenOCD exits non-zero, so a failed first
      dump never reaches `program`. **Check it without a probe** once OpenOCD is installed:
      `openocd -c "error boom" -c "echo REACHED" -c shutdown; echo $?` must not print
      `REACHED`, and must print a non-zero status;
   2. `program` without `reset` leaves the core halted (the guide's "Flash Programming");
   3. `target/stm32g0x.cfg` resets the G030 without NRST (SYSRESETREQ under the `st-link`
      driver; record the OpenOCD version, since older hla builds reset differently): one
      `reset halt` and one `reset run` on J11;
   4. `dump_image` reads a double-ECC word (with item 5.3);
   5. **the core stays halted through OpenOCD's `shutdown` and the ST-Link's disconnect**
      between the two sessions. This is the assumption "a failed check never starts the image"
      rests on: if the disconnect released the core, the new image would boot before the
      checks, and its identity records would land after the second dump. **Check it by hand:**
      run `flash.py --debug --dry-run`, then **build the image first** with its step 3 `make`
      line (`make -C firmware target` with those variables): a dry run builds nothing, and a
      normal run stopped at the confirmation builds nothing either, because the confirmation
      comes before the build. Run its step 4 test command too, and see it pass. Then run its
      step 5 command (the first OpenOCD session) on its own, and confirm there is no status
      line and no PD0 activity (a `--debug` image) for 10 s; then run step 7's command, and the
      box starts.

## Open items

- **A dose in flight when ARM is withdrawn: answered by the circuit since Step 9t (main-plan Task 9e
  item 4).** A configuration change while armed withdraws ARM so that the change can be announced,
  and so do the float, the battery and the air sensor. `DOSE_END_N = DOSE_DONE_CLK AND ARM` now
  **aborts** the dose; it never resumes, and the queue is emptied (`QUEUE_CLR`). An MCU reset does the
  same. The box then needs one PRIME, as it did before Step 9t, but it may re-arm and give one whole
  uncertified dose before it asks (parent spec §6.1). Simulated on the netlist in
  `tests/test_stop_discard.py` and `tests/test_stop_whole_box.py`; the bench row in parent spec §12 confirms it. The board model (`tests/supervisor_board.py`) still
  **refuses** a dose whose ARM falls mid-dose, because it has no encoder to follow.
- **F-R25's 1.5× pass margin is provisional** until bring-up item 4 measures the APB bridge.
- **ADDR_ECC's encoding**, which RM0454 states two ways, waits on bring-up item 5.3.
- **The STDC14-to-2.54 mm breakout for J11 is not chosen.** ST sells none for the V3 Mini, so
  choose one and name it here.
- **The APB bridge measurement hook for bring-up item 4.2 does not exist.** F-R26's row
  needs a small debug hook that times 1000 `TIM3->CNT` reads, 1000 USART2 writes and 1000 RAM
  loads on TIM16 at PSC 0 and leaves the counts for SWD. It is owned by bring-up.
- **One double-bit ECC error in the newer page's header loses the count at the next
  rollover** (above, ruling F-R32 (2)). The log format is unchanged; recorded for the bring-up
  review.
- **`flash.py`'s five OpenOCD assumptions** (bring-up item 8) are unchecked; the fifth is what
  keeps a failed check from starting the image.
- **OpenOCD is not installed on the development workstation this was written on**, by the
  lab's rule against system-wide installs (ruling F-R29). `flash.py`'s missing-OpenOCD error is
  tested, and its OpenOCD sessions have never run against a probe. `wl.yaml`'s third_party
  declares it (Task 17), with no version until the first flash records one.

Closed since the C firmware replaced `main.py`:

- **N-2** (the supervisor could not see the hardware ARM gate) is closed. Task 2 announces and
  arms only while the gate is open, and Task 9 placed the gate's one-way tap on PB14.
- **N-5** (PA9/PA10 against PA11/PA12 on pads 33/34) is settled by Task 8: the pins are named at
  their reset functions, PA11 and PA12, with no remap.
- The battery threshold (`MIN_VBAT_MV` was `None`) is the rule above. The revolution count's
  source is Task 9's STEP tap on PD2, and its persistence is the counter log.
