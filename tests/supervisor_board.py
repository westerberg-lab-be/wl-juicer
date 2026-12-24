# tests/supervisor_board.py
"""The board around the supervisor MCU, as a model, and the scenario registry.

BoardModel calls supervisor_tick every `tick_ms` and applies the board's electrical model to
what comes out. That model is written here from the sheets, independently of the
supervisor's own level functions:
- the DIP word reaches the MCU through the two-stage 74HC165 cascade (cascade_read);
- CFG_PULSE_MCU passes through ONE inverter (gen_juicer_sensors.py _place_level_shifters());
- ARM_SW_MCU passes through two, so ARM_SW is non-inverting (the same function);
- WITNESS = (ARM_SW AND gate) ? DOSE_PULSE : CFG_PULSE, with DOSE_PULSE idling LOW. `gate`
  is the hardware ARM gate, ARM_GATE_X = RUN_PERMIT AND PARK_N AND STALL_N (STALL_N since Step
  9p). The scenario drives it, as PRIME, PURGE, the park switch, POR and a latched stall do on the board, and the MCU reads the same level
  through Task 9's non-inverting tap (RawInputs.gate, plan reading R1);
- with the MCU's outputs floating (before the first tick, and at a reset), the board's pulls
  give ARM_SW 0 and CFG_PULSE_MCU 0, so the CFG net is HIGH, and QUEUE_OVERFLOW_CLR_N HIGH;
- a dose (request_dose) raises DOSE_PULSE for 200N ms and asserts QUIET from its start to 50 ms
  after its end. No MCU input reads QUIET while Task 3 is deferred with the ABD05;
  `board.quiet` is there for a script to drive ABD_OUT from. The model covers only the doses
  the sequencer starts at once and runs unbroken; it refuses, loudly, the three shapes it does
  not model (request_dose says which and why): a request while ARM is LOW, which the board
  discards since Step 9t (QUEUE_CLR = NOT(ARM)); one during a dose or inside the 50 ms rate gap,
  which it queues; and ARM falling during a dose, which ends the dose where it stands (DOSE_END_N
  = DOSE_DONE_CLK AND ARM). tests/test_stop_discard.py covers those on the netlist;
- STEP = OR(GATED_STEP, PRIME_BYPASS_STEP) on the one STEP_CLK (:1150-1154), which this model
  runs at 1 kHz, not the board's 675 Hz, on purpose (see STEP_MS): an edge at
  every whole ms while a dose, a PRIME or PURGE, or its index park is stepping. Overlapping runs
  share the clock, so the board counts the union of their edges. A PRIME or PURGE ends with an
  index park (:1151, :2011-2015): it steps on, with the gate still closed (PARK_N), to the next
  index crossing. Every run here starts on the index (doses are whole revolutions, and each
  park ends on it), so the park is the run's steps rounded up to a whole revolution. The MCU
  counts the edges in a 16-bit timer that restarts at 0 with the MCU (RawInputs.step_count);
- the reward-queue overflow latch (gen_juicer_sequencer.py `_place_queue_guard`): a blocked
  reward edge (overflow_at) sets it unless QUEUE_OVERFLOW_CLR_N is LOW, which holds it reset. The
  MCU drives the clear through ONE inverter. POR clears it; an MCU-only reset does not;
- the flash log: each persist the tick requests is appended, and a reset_mcu() resumes from the
  last one, as Task 15's mount does;
- the battery (plan 2026-11-07 Task 5): the scenario sets the rested pack voltage
  (`env["vbat_mv"]`) and the MCU's VDDA (`env["vdda_mv"]`; VREF+ is tied to +3V3,
  gen_juicer_sensors.py _MCU_PIN_MAP). The MCU converts VBAT_ADC on PA0 (the same map), which is
  VBAT through 10k on the power sheet (gen_juicer_power.py _place_vbat_sense_and_chassis_ref()) then 20k over 10k here
  (gen_juicer_sensors.py _place_float_bypass_vbat()), and its internal VREFINT, both ratiometric to VDDA (adc_reading). While the motor
  steps, the pack sags by DOSE_SAG_MV (parent spec section 5.4: 135 mV since Step 9e, the dose
  increment over the 50 % hold through ~204 mOhm). Step 9e's two pack taps, PACK_A_ADC (PA1) and
  PACK_B_ADC (PA7), are the same 1/4 string (gen_juicer_sensors.py `_place_pack_sense`); the
  model converts `env["pack_a_mv"]` and `env["pack_b_mv"]` (None: the pack reads as VBAT does,
  rested and sagging alike) and feeds them as RawInputs.pack_a_raw and pack_b_raw. The chip's
  VREFINT_CAL is `vrefint_cal`, which the platform reads once at power-up. The drive sheet's
  holding current between doses is not modelled (plan 2026-11-07 Task 5's report, concern 1).

Each scenario the old firmware/main.py Rig ran is a named function in SCENARIOS, so that a
test can call it and a vector generator can replay it.
"""
from __future__ import annotations

import heapq
import itertools
import math
import random
from dataclasses import dataclass, field
from typing import Callable

from wl_xreward.supervisor import (
    ADC_FULL_SCALE,
    BuildInfo,
    RawInputs,
    SupervisorState,
    config_frame,
    supervisor_tick,
)
from wl_xreward.witness import JuicerConfig, Transition, decode

MS_CLOCK_MASK = 0xFFFF_FFFF

# The board's inputs, as the scenario sets them. Defaults: liquid on the line, the float
# closed (reservoir OK), no bypass shunt, 1 revolution on the DIP, a rested pack at 7.4 V (2S
# nominal) on a 3.3 V rail, the gate open. The tube-reset button is released (pulled up).
# `vrefint_raw` None means the VREFINT conversion reads what VDDA gives; an int forces it (0 is
# a conversion that read nothing). `vbat_raw` likewise: an int forces the VBAT conversion
# (ADC_FULL_SCALE is R95 open, re-review 1 N-1).
ENV_DEFAULTS = dict(abd_out=0, float_sw=0, bypass=1, dip=200, vbat_mv=7400, vdda_mv=3300,
                    vbat_raw=None, vrefint_raw=None, gate=1, tube_button=1,
                    pack_a_mv=None, pack_b_mv=None)
# The model's step clock, 1 kHz. The board's is 675 Hz since Step 9n (gen_juicer_sequencer.py
# _place_step_clock). The supervisor only COUNTS steps; no decision of its reads their rate, so the
# faster clock is kept as the harder case for the count (more steps in a late tick, an earlier
# wrap), and every scenario's whole-ms times and the recorded policy vectors with it.
# tests/test_supervisor_counters.py runs the count at the board's own rate.
STEP_MS = 1
STEPS_PER_REV = 200         # written here from the motor, not read from the supervisor
QUIET_AFTER_DOSE_MS = 50
# The rate gap after each dose, nominal (gen_juicer_sequencer.py :1418-1531: 49.5-50.5 ms, or
# 51.5 ms if the load release misses an edge). The model takes the nominal 50 ms.
RATE_GAP_MS = 50

# The battery measurement, written from the sheets, not read from the supervisor.
VBAT_ADC_NUM, VBAT_ADC_DEN = 10, 10 + 20 + 10    # 10k / (10k power sheet + 20k + 10k)
DOSE_SAG_MV = 135                                # parent spec section 5.4, while stepping
# This chip's VREFINT_CAL, and the VDDA ST's factory read it at: 3.0 V (DS12991 Rev 6, Table 6,
# p.22). The model's VREFINT is whatever that makes it, 1211.7 mV, Table 24's typical 1.212 V
# (p.42): the measurement is ratiometric, so any in-range value tests the same thing.
VREFINT_CAL = 1654
VREFINT_CAL_VDDA_MV = 3000
VREFINT_MV = VREFINT_CAL * VREFINT_CAL_VDDA_MV / 4095
# The battery is not OK until the first full window of rested readings: 1000 ms of ticks from
# power-up, on a board whose motor is still. Before it the box neither announces nor arms.
BATTERY_FIRST_OK_MS = 1000


def adc_reading(vbat_mv: float, vdda_mv: float) -> tuple[int, int]:
    """(vbat_raw, vrefint_raw): the two 12-bit conversions at this VBAT and VDDA, each
    round(V / VDDA * 4095), clamped to the converter's range."""
    def code(v_mv):
        return max(0, min(ADC_FULL_SCALE, round(v_mv / vdda_mv * ADC_FULL_SCALE)))
    return code(vbat_mv * VBAT_ADC_NUM / VBAT_ADC_DEN), code(VREFINT_MV)


def cascade_read(dip_word):
    """An independent model of gen_juicer_sequencer.py:1629-1680: two 8-bit 74HC165 stages,
    near = DIP_BIT0-7 (Q7 is PRESET_DATA), far = DIP_BIT8-15 feeding the near stage's DS.
    Each stage's Q7 is its D7; a clock shifts toward Q7. Returns the 16 samples a
    read-then-clock sequence sees."""
    near = [(dip_word >> i) & 1 for i in range(8)]
    far = [(dip_word >> (8 + i)) & 1 for i in range(8)]
    out = []
    for _ in range(16):
        out.append(near[7])
        near, far = [far[7]] + near[:7], [0] + far[:7]
    return out


def pack_samples(bits) -> int:
    """16 samples in the order they were read into a uint16: sample k is bit k."""
    bits = list(bits)
    if len(bits) != 16 or any(b not in (0, 1) for b in bits):
        raise ValueError(f"need exactly 16 samples of 0/1, got {bits!r}")
    return sum(b << k for k, b in enumerate(bits))


def frame_ms(revolutions=1, air_sensor_fitted=True, float_switch_fitted=True) -> int:
    """How long an announcement lasts, in ms. The first tick at or after this many ms from
    the emit is the one that may arm. The defaults are the default board's announcement."""
    config = JuicerConfig(revolutions, 0.0, 0.0, air_sensor_fitted, float_switch_fitted)
    return sum(int(ms) for _, ms in config_frame(config))


@dataclass(frozen=True)
class McuReset:
    """A reset_mcu() in BoardModel.ticks: the MCU restarted from at_power_up(now_ms,
    stored_revs, board.vrefint_cal, kept) here, which is the C core's wlj_init with the count the
    flash log held and the word the platform kept (Step 9u; not part of
    its equality). (The chip's VREFINT_CAL is the board's, and a reset does not change it.) It is
    deliberately not a (now_ms, raw, out) tuple, so a consumer that unpacks every entry as a
    tick fails on it rather than replaying the run as if the reset had not happened."""
    now_ms: int
    stored_revs: int = 0
    kept: int = field(default=0, compare=False)


class BoardModel:
    """The supervisor on its board, ticked every `tick_ms` from `start_ms`.

    `script(board)`, if given, runs at every tick before the MCU samples its inputs. It may
    set `board.env` from `board.t` or from what the board has seen (`board.arm_writes`,
    `board.quiet`). `at(t_ms, **env_changes)` schedules a change at any time, between ticks
    included, but not at or before a tick that has already run: that tick has sampled its
    inputs. `request_dose`, `overflow_at` and `prime_or_purge` follow the same rule.

    `stored_revs` is the count the flash log holds at power-up. `persists` holds every persist
    the supervisor requested, as (ms, revs).

    The supervisor sees `now_ms` on its 32-bit clock (model time & 0xFFFFFFFF). Witness
    transitions and `arm_writes` are in model time, which does not wrap.
    """

    def __init__(self, script: Callable[[BoardModel], None] | None, *, start_ms=0,
                 tick_ms=1, build=BuildInfo(0, "0.0.0-test"), stored_revs=0,
                 vrefint_cal=VREFINT_CAL):
        self.script, self.start_ms, self.tick_ms, self.build = script, start_ms, tick_ms, build
        self.stored_revs = stored_revs
        self.vrefint_cal = vrefint_cal               # the chip's; the same after every reset
        self.flash_revs = stored_revs              # what the flash log holds now
        self.persists: list[tuple[int, int]] = []
        self.env = dict(ENV_DEFAULTS)
        self.dose_pulse, self.quiet = 0, 0
        self._quiet_until: float | None = None     # the latest dose's end + QUIET_AFTER_DOSE_MS
        self.doses: list[tuple[float, int]] = []    # every dose delivered, (ms, revolutions)
        self._dose_end: float | None = None          # the running dose's end, or None
        self._last_dose_end: float | None = None
        # STEP runs over (start, end]: an edge at each whole ms inside. end None = still running.
        self._step_runs: list[list] = []
        self._holds = 0                              # PRIME/PURGE buttons held now
        self._bypass_run: list | None = None         # the PRIME/PURGE/park run in progress
        self.kept = 0                               # the word the platform keeps over an MCU reset
        self._requests = 0                          # REWARD_IN's rises since the MCU's timer restarted
        self._step_base = 0                         # board steps when the MCU's timer restarted
        self.overflow_latch = 0                     # QUEUE_OVERFLOW; POR clears it
        self.overflow_clr_n = 1                     # pulled HIGH while the MCU does not drive it
        self.overflow_events: list[tuple[float, bool]] = []   # (ms, set the latch)
        self.t = start_ms
        self._next_tick = start_ms
        self._last_tick: int | None = None         # model time of the last tick that ran
        self._scheduled: list = []                  # heap of (t_ms, seq, changes)
        self._stalls: list[tuple[int, int]] = []    # [from, to): no tick runs inside
        self._seq = itertools.count()
        self.state = SupervisorState.at_power_up(start_ms & MS_CLOCK_MASK, stored_revs,
                                                 vrefint_cal)
        self.arm_net, self.cfg_net = 0, 1          # outputs floating: the board's pulls
        self.arm_writes: list[tuple[int, int]] = []  # every change of ARM_SW_MCU, (ms, level)
        self.lines: list[tuple[int, bytes]] = []    # every status line the MCU sent, (ms, line)
        # Every tick, as (now_ms the MCU saw, what it read, what it drove), and an McuReset
        # where reset_mcu() ran, in the order they happened.
        self.ticks: list = []
        self.tr = [Transition(start_ms, self._witness())]

    # ----------------------------------------------------------------- the scenario's side

    def at(self, t_ms: float, **env_changes) -> BoardModel:
        unknown = set(env_changes) - set(ENV_DEFAULTS)
        if unknown:
            raise KeyError(f"no such board input: {sorted(unknown)}")
        self._check_schedulable(t_ms)
        self._schedule(t_ms, lambda: self.env.update(env_changes))
        return self

    def request_dose(self, at_ms: float, revolutions: int) -> BoardModel:
        """A reward request at at_ms, which the sequencer starts at once: DOSE_PULSE HIGH for
        200N ms, 200N STEP edges, one a millisecond, and QUIET from the dose's start to 50 ms
        after its end.

        The model refuses (ValueError) every shape it does not model, rather than guess:
        - **a request while ARM (ARM_SW AND the gate) is LOW**: the board discards it (Step 9t);
        - **a request the board would queue**: one made while a dose runs, or less than
          RATE_GAP_MS after the last dose ended. A queued dose starts later, when
          DOSE_START_POS allows; the queue, its depth of 15 and its own overflow path are left
          to the first task that needs them;
        - **ARM falling during a dose** (checked as the board runs). On the board the dose
          ends there and never resumes (Step 9t; it paused and resumed before). The head then
          stands off its index, which this model has no encoder to follow, so it refuses; the
          netlist-driven Bench does (test_stop_discard.py's cut_dose tests)."""
        self._check_schedulable(at_ms)
        self._schedule(at_ms, lambda: self._start_dose(at_ms, revolutions))
        return self

    def overflow_at(self, t_ms: float) -> BoardModel:
        """A reward edge the full queue blocks: its ~10 us OVERFLOW_EVENT_N pulse sets the
        latch, unless QUEUE_OVERFLOW_CLR_N is LOW then and holds it reset."""
        self._check_schedulable(t_ms)
        self._schedule(t_ms, lambda: self._overflow_event(t_ms))
        return self

    def prime_or_purge(self, start_ms: float, end_ms: float) -> BoardModel:
        """PRIME or PURGE held from start_ms to end_ms. The gate closes (RUN_PERMIT LOW) and the
        motor steps at 1 kHz. At the release, the index park steps on to the next index crossing
        with the gate still closed (PARK_N LOW): up to 199 more steps. The gate opens when the
        park ends. Two holds that overlap make one run, on the one clock, and one park."""
        if end_ms <= start_ms:
            raise ValueError(f"a PRIME/PURGE must end after it starts: {start_ms}, {end_ms}")
        self._check_schedulable(start_ms)
        self._schedule(start_ms, self._press_bypass)
        self._schedule(end_ms, lambda: self._release_bypass(end_ms))
        return self

    def stall(self, from_ms: int, to_ms: int) -> BoardModel:
        """The MCU's loop stalls: no tick runs at from_ms or after it, before to_ms. The
        board's outputs hold what the last tick drove. The first tick after is at to_ms."""
        if not (type(from_ms) is int and type(to_ms) is int and to_ms > from_ms):
            raise ValueError(f"a stall is [from_ms, to_ms) in whole ms: {from_ms}, {to_ms}")
        self._check_schedulable(from_ms)
        self._stalls.append((from_ms, to_ms))
        return self

    def run(self, until_ms: float) -> BoardModel:
        """Advance to until_ms: every scheduled change and every tick at or before it, in time
        order. A change scheduled at a tick's time is applied before that tick samples. at()
        refuses a change at or before a tick that has already run, so this always holds."""
        while True:
            change_t = self._scheduled[0][0] if self._scheduled else None
            if change_t is not None and change_t <= until_ms and change_t <= self._next_tick:
                _, _, apply = heapq.heappop(self._scheduled)
                self.t = change_t
                apply()
                self._record()
                self._refuse_a_paused_dose()
            elif self._next_tick <= until_ms:
                stalled = [b for a, b in self._stalls if a <= self._next_tick < b]
                if stalled:
                    self._next_tick = max(stalled)
                    continue
                self._tick(self._next_tick)
                self._next_tick += self.tick_ms
                self._refuse_a_paused_dose()
            else:
                break
        self.t = max(self.t, until_ms)
        return self

    def reset_mcu(self) -> None:
        """The MCU resets now: its outputs float, so the board's pulls take over (ARM_SW 0, the
        CFG net HIGH, QUEUE_OVERFLOW_CLR_N HIGH), its STEP and request timers restart at 0, and its state
        is the power-up state with the count the flash log holds. The overflow latch is not
        cleared: only POR does that. The next tick runs from it. The reset is recorded in
        `ticks` as an McuReset, so a replay of `ticks` can re-initialise where it happened."""
        self._drive_arm(0)
        self.cfg_net = 1
        self.overflow_clr_n = 1
        self._record()
        self._refuse_a_paused_dose()
        self._step_base = self._steps_total(self.t)
        self._requests = 0
        now_ms = int(self.t) & MS_CLOCK_MASK
        self.state = SupervisorState.at_power_up(now_ms, self.flash_revs, self.vrefint_cal,
                                                 self.kept)
        self.ticks.append(McuReset(now_ms, self.flash_revs, self.kept))

    def events(self, decode_config):
        return decode(self.tr, decode_config, record_end_ms=self.t + 2000.0)

    # ------------------------------------------------------------------- the board's side

    def _check_schedulable(self, t_ms: float) -> None:
        if t_ms < self.t:
            raise ValueError(f"t_ms={t_ms} is before the board's time {self.t}")
        if self._last_tick is not None and t_ms <= self._last_tick:
            raise ValueError(
                f"t_ms={t_ms} is at or before the tick at {self._last_tick}, which has already "
                f"sampled its inputs; schedule the change before run() reaches that tick")

    def _schedule(self, t_ms: float, apply: Callable[[], None]) -> None:
        heapq.heappush(self._scheduled, (t_ms, next(self._seq), apply))

    def _start_dose(self, at_ms: float, revolutions: int) -> None:
        queued = "the board queues it, and the model does not model the queue"
        if not (self.arm_net and self.env["gate"]):
            raise ValueError(f"a dose requested at {at_ms} while ARM is LOW: the board discards it "
                             f"(QUEUE_CLR), and the model does not model that")
        if self._dose_end is not None:
            raise ValueError(f"a dose requested at {at_ms} while the one ending at "
                             f"{self._dose_end} runs: {queued}")
        if self._last_dose_end is not None and at_ms < self._last_dose_end + RATE_GAP_MS:
            raise ValueError(f"a dose requested at {at_ms}, inside the {RATE_GAP_MS} ms rate gap "
                             f"after the dose that ended at {self._last_dose_end}: {queued} "
                             f"(gen_juicer_sequencer.py:1217, :1485-1598)")
        self.doses.append((at_ms, revolutions))
        self._requests += 1
        end = at_ms + revolutions * STEPS_PER_REV * STEP_MS
        self._dose_end = end
        self.dose_pulse, self.quiet = 1, 1
        quiet_until = self._quiet_until = end + QUIET_AFTER_DOSE_MS
        self._step_runs.append([at_ms, end])
        self._schedule(end, self._end_dose_pulse)
        self._schedule(quiet_until, lambda: self._end_quiet(quiet_until))

    def _end_dose_pulse(self) -> None:
        self.dose_pulse = 0
        self._last_dose_end, self._dose_end = self._dose_end, None

    def _refuse_a_paused_dose(self) -> None:
        if self._dose_end is not None and not (self.arm_net and self.env["gate"]):
            raise ValueError(
                f"ARM fell at {self.t} during the dose ending at {self._dose_end}: the board "
                f"pauses it (gen_juicer_sequencer.py:1218, :1807-1816), and the witness line's "
                f"shape on its resume is unresolved, so the model refuses it")

    def _press_bypass(self) -> None:
        self._holds += 1
        if self._bypass_run is None:
            self._bypass_run = [self.t, None]
            self._step_runs.append(self._bypass_run)
        else:
            self._bypass_run[1] = None              # pressed again during the park: it runs on
        self.env["gate"] = 0

    def _release_bypass(self, t_ms: float) -> None:
        self._holds -= 1
        if self._holds:
            return                                  # another hold keeps the run going
        run = self._bypass_run
        park = -self._steps_in(run, t_ms) % STEPS_PER_REV
        run[1] = end = t_ms + park * STEP_MS
        if park == 0:
            self._end_bypass(run, end)
        else:
            self._schedule(end, lambda: self._end_bypass(run, end))

    def _end_bypass(self, run, end) -> None:
        if self._bypass_run is not run or run[1] != end:
            return                                  # a new press took the park over
        self._bypass_run = None
        self.env["gate"] = 1

    def _end_quiet(self, at_ms: float) -> None:
        """QUIET = OR(OR(DOSE_ACTIVE, GUARD_PULSE), QUIET_SW) (gen_juicer_sequencer.py:1224):
        HIGH while any dose's [start, end + 50) covers it. A dose that starts exactly the rate
        gap after the last one ends starts on the instant the last one's hold ends, so this
        hold's end leaves QUIET alone when a later dose has already raised it."""
        if at_ms >= self._quiet_until:
            self.quiet = 0

    def _overflow_event(self, t_ms: float) -> None:
        sets = self.overflow_clr_n == 1
        self.overflow_events.append((t_ms, sets))
        # Refused by the queue, counted by the MCU. Only while a dose runs: a full queue is never idle,
        # and an overflow scheduled on an idle box is this model's shorthand for the latch alone.
        self._requests += self._dose_end is not None
        if sets:
            self.overflow_latch = 1

    @staticmethod
    def _edges(run, t_ms: float) -> tuple[int, int]:
        """The whole-ms STEP_CLK edges of a run (start, end] up to t_ms, as an inclusive range
        (first, last); empty when last < first."""
        start, end = run
        last = math.floor(t_ms) if end is None else min(math.floor(t_ms), math.floor(end))
        return math.floor(start) + 1, last

    def _steps_in(self, run, t_ms: float) -> int:
        first, last = self._edges(run, t_ms)
        return max(0, last - first + 1)

    def _steps_total(self, t_ms: float) -> int:
        """Every STEP edge commanded by t_ms. Every run steps on the one STEP_CLK, so two at once
        make 1 kHz, not 2: overlapping PRIME/PURGE holds are merged into one run as they are
        pressed, and a dose cannot overlap one (it needs the gate open, which they close; the
        model refuses the shapes that would). So the runs never share an edge, and this checks
        that rather than counting one twice."""
        total, prev_last = 0, None
        for first, last in sorted(r for r in (self._edges(run, t_ms) for run in self._step_runs)
                                  if r[1] >= r[0]):
            if prev_last is not None and first <= prev_last:
                raise AssertionError(f"two STEP runs share the edge at {first} ms: the model "
                                     f"would count the one clock twice")
            total += last - first + 1
            prev_last = last
        return total

    def stepping_at(self, t_ms: float) -> bool:
        """Is the motor stepping at t_ms: inside a run's (start, end]? A dose, PRIME, PURGE or
        park draws the phase current, and the pack sags."""
        return any(start < t_ms and (end is None or t_ms <= end)
                   for start, end in self._step_runs)

    def _adc(self, t_ms: float) -> tuple[int, int]:
        vbat = self.env["vbat_mv"] - (DOSE_SAG_MV if self.stepping_at(t_ms) else 0)
        vbat_raw, vrefint_raw = adc_reading(vbat, self.env["vdda_mv"])
        if self.env["vrefint_raw"] is not None:
            vrefint_raw = self.env["vrefint_raw"]
        if self.env["vbat_raw"] is not None:
            vbat_raw = self.env["vbat_raw"]
        return vbat_raw, vrefint_raw

    def _tick(self, t_ms: int) -> None:
        self.t = t_ms
        self._last_tick = t_ms
        if self.script is not None:
            self.script(self)
            self._record()
        vbat_raw, vrefint_raw = self._adc(t_ms)
        pack_raws = [vbat_raw if self.env[k] is None
                     else adc_reading(self.env[k], self.env["vdda_mv"])[0]
                     for k in ("pack_a_mv", "pack_b_mv")]
        raw = RawInputs(
            abd_out=self.env["abd_out"],
            float_sw=self.env["float_sw"],
            bypass=self.env["bypass"],
            preset_samples=pack_samples(cascade_read(self.env["dip"])),
            vbat_raw=vbat_raw,
            vrefint_raw=vrefint_raw,
            gate=self.env["gate"],
            step_count=(self._steps_total(t_ms) - self._step_base) & 0xFFFF,
            tube_button=self.env["tube_button"],
            queue_overflow=self.overflow_latch,
            pack_a_raw=pack_raws[0],
            pack_b_raw=pack_raws[1],
            request_count=self._requests & 0xFFFF,
        )
        now_ms = t_ms & MS_CLOCK_MASK
        self.state, out = supervisor_tick(self.state, raw, now_ms, self.build)
        self.ticks.append((now_ms, raw, out))
        self._drive_arm(out.arm_sw_mcu)            # two inverters: non-inverting
        self.cfg_net = 1 - out.cfg_pulse_mcu        # one inverter
        self.overflow_clr_n = 1 - out.overflow_clr_mcu   # one inverter, to an active-LOW clear
        if self.overflow_clr_n == 0:
            self.overflow_latch = 0
        self.kept = out.kept
        if out.persist_revs is not None:
            self.persists.append((t_ms, out.persist_revs))
            self.flash_revs = out.persist_revs
        if out.report is not None:
            self.lines.append((t_ms, out.report))
        self._record()

    def _drive_arm(self, level: int) -> None:
        if level != self.arm_net:
            self.arm_writes.append((self.t, level))
        self.arm_net = level

    def _witness(self) -> int:
        # WITNESS = (ARM_SW AND gate) ? DOSE_PULSE : CFG_PULSE; DOSE_PULSE idles LOW
        return self.dose_pulse if (self.arm_net and self.env["gate"]) else self.cfg_net

    def _record(self) -> None:
        level = self._witness()
        if level != self.tr[-1].level:
            if self.tr[-1].t_ms == self.t:
                self.tr.pop()
                if self.tr and self.tr[-1].level == level:
                    return
            self.tr.append(Transition(self.t, level))


# ------------------------------------------------------------------- the scenario registry

SCENARIOS: dict[str, Callable[[], BoardModel]] = {}


def scenario(name: str):
    def register(fn: Callable[[], BoardModel]) -> Callable[[], BoardModel]:
        if name in SCENARIOS:
            raise ValueError(f"scenario {name!r} is registered twice")
        SCENARIOS[name] = fn
        return fn
    return register


# The old Rig ran a 50 ms pass, and its scripts were keyed to the pass number. Each is moved
# onto times, written from the frames' own lengths so that each change lands where the Rig's
# did relative to the frames: after an arm, during a frame, after a frame.
#
# Since plan 2026-11-07 Task 5 the first announcement starts at BATTERY_FIRST_OK_MS, when the
# first full rested window has read the battery OK, not at power-up; so a good board first arms
# at ARMED_MS. Every time below that the Rig keyed to the first frame is moved by that 1000 ms.
#
# CHANGED AT PLAN 2026-11-07 TASK 7 FIX ROUND 3 (ruling F-R14): the first frame after a power-up
# or reset never arms; it plays again, and the replay arms. So a good board first arms two
# frames after BATTERY_FIRST_OK_MS, and FIRST_FRAME_END_MS is where the replay starts.

def first_armed_ms(frame: int, emitted_ms: float = BATTERY_FIRST_OK_MS) -> float:
    """The first arm after a power-up whose first frame, `frame` ms long, is emitted at
    emitted_ms: the end of its replay (F-R14). Before fix round 3, emitted_ms + frame."""
    return emitted_ms + 2 * frame


FIRST_FRAME_END_MS = BATTERY_FIRST_OK_MS + frame_ms()
ARMED_MS = first_armed_ms(frame_ms())


@scenario("power_up_into_a_good_state")
def power_up_into_a_good_state():
    return BoardModel(None).run(ARMED_MS + 250)


# Plan 2026-11-07 Task 7 fix round 1b (ruling F-R11a): late ticks while a frame plays. A
# stall [t, t + n) leaves no tick there, so the tick at t + n is n + 1 ms after the one before:
# late, and the frame is abandoned and replayed.
ONE_LATE_TICK_MS = 2455        # 5 ms into the first frame's first preamble pulse


@scenario("one_late_tick_in_the_first_frames_preamble")
def one_late_tick_in_the_first_frames_preamble():
    """A single 1 ms stall, 5 ms into the first frame's first preamble pulse. Since Task 7 fix
    round 3 (F-R14, F-R15 option (i)) that frame is marked, so the late tick ends the pulse at
    6 ms and restarts the lead with no abandon LOW; the attempt completes, plays again, and the
    replay, announced, arms. (Until then the pulse ran on as the abandon's 100 ms LOW, and the
    replay after it armed.)"""
    board = BoardModel(None)
    board.stall(ONE_LATE_TICK_MS, ONE_LATE_TICK_MS + 1)
    return board.run(ONE_LATE_TICK_MS + 2 * frame_ms() + 2000)


# 10 ms into the field gap after the first frame's preamble (its pulses start at 2450 ms),
# a stall of 300 ms: past Task 13's 103 ms bound (fix round 2b). On the board the IWDG would
# reset the MCU first (ruling F-R13b: under 103 ms from the last tick); the core is asked here
# what it does if a gap that long reaches it anyway.
FIELD_GAP_STALL_MS = (2560, 2860)


@scenario("one_stall_past_the_bound_in_a_field_gap")
def one_stall_past_the_bound_in_a_field_gap():
    """One 300 ms stall in the first frame's field gap after the preamble, and none after it.
    The gap has run 310 ms when the tick after the stall runs, so the abandon goes straight
    to the lead (F-R11b) and the partial merges with the attempt after it, whose announcement
    is lost. That tick followed a 301 ms gap, so the attempt never arms (F-R12a): after its
    terminator the frame plays again, and the replay is announced and arms."""
    board = BoardModel(None)
    board.stall(*FIELD_GAP_STALL_MS)
    return board.run(FIELD_GAP_STALL_MS[1] + 2 * frame_ms() + 2000)


# Plan 2026-11-07 Task 7 fix round 3 (ruling F-R14): an MCU reset mid-frame. The outputs float,
# so the CFG net goes HIGH and the cut frame stays open; the post-reset frame follows it across
# one HIGH (the reset's, the battery's first window and the lead), and the decoder reads the
# two as one scan, a Fault (Task 7 re-review 2, N2-2). That frame is the first since the reset,
# so it is marked and never arms: after its terminator it plays again, and the replay arms.
# The points are ms after BATTERY_FIRST_OK_MS, where the first frame's lead starts; its pulses
# start 1450 ms in (re-review 2's reset_mid.py).
RESET_POINTS_MS = {
    "the lead": 1000.5, "the preamble": 1460.5, "the gap after the preamble": 1560.5,
    "rev to flags": 1700.5, "the flags field": 1780.5, "the gen field": 2030.5,
    "the tail": 2500.5, "the terminator": 3560.5,
}


def a_reset_mid_frame(reset_at_ms: float, generation: int = 1,
                      hang_from_ms: int | None = None) -> BoardModel:
    """A good power-up with a build of `generation`, and reset_mcu() at reset_at_ms; with
    hang_from_ms, the loop hangs from there until the reset, as one the IWDG ends."""
    board = BoardModel(None, build=BuildInfo(generation, "0.0.0-test"))
    if hang_from_ms is not None:
        board.stall(hang_from_ms, int(reset_at_ms) + 1)
    board.run(reset_at_ms)
    board.reset_mcu()
    return board.run(reset_at_ms + BATTERY_FIRST_OK_MS + 2 * frame_ms() + 2000)


@scenario("a_reset_in_the_first_frames_gen_field")
def a_reset_in_the_first_frames_gen_field():
    """A generation-1 build reset in its first frame's generation field, after its first
    pulse: the open fields merge with the post-reset frame, which is unreadable and never
    arms; its replay is announced and arms."""
    return a_reset_mid_frame(BATTERY_FIRST_OK_MS + RESET_POINTS_MS["the gen field"])


def storm_stalls(seed=20261206, from_ms=2000, to_ms=20_000, lengths=(1, 1, 2, 3, 16, 30, 50,
                 80, 97, 103, 150, 300)):
    """A seeded stall storm: stalls of 1-103 ms, and a few of 150-300 ms (past Task 13's
    bound; on the board the IWDG resets first, ruling F-R13b, so these ask the core what it
    does if such a gap reaches it anyway), at random spacing of 40-2600 ms, so that they land
    in leads, pulses, gaps, tails, terminators and abandon LOWs alike."""
    rng = random.Random(seed)
    out, t = [], from_ms
    while t < to_ms:
        n = rng.choice(lengths)
        out.append((t, t + n))
        t += n + rng.randint(40, 2600)
    return out


STORM_STALLS = storm_stalls()
STORM_END_MS = STORM_STALLS[-1][1]
STORM_TUBE_PRESS_MS = (4000.5, 6500.5)


@scenario("a_stall_storm_through_the_first_frame")
def a_stall_storm_through_the_first_frame():
    """The first frame under STORM_STALLS for 18 s, with the tube-reset button held 2.5 s in
    the middle and 150 revolutions in the log: a persist of 0 is due mid-storm and waits for
    a frame to end. The box arms once ticks are on time again, after one whole replay."""
    board = BoardModel(None, stored_revs=150)
    for a, b in STORM_STALLS:
        board.stall(a, b)
    board.at(STORM_TUBE_PRESS_MS[0], tube_button=0)
    board.at(STORM_TUBE_PRESS_MS[1], tube_button=1)
    return board.run(STORM_END_MS + frame_ms() + 2000)


# The same storm within the bound (fix round 2): every stall of 1-102 ms, so every gap between
# ticks is at most TICK_GAP_BOUND_MS (103 ms).
BOUNDED_STORM_STALLS = storm_stalls(lengths=(1, 1, 2, 3, 16, 30, 50, 80, 97, 102))
BOUNDED_STORM_END_MS = BOUNDED_STORM_STALLS[-1][1]


@scenario("a_stall_storm_within_the_bound")
def a_stall_storm_within_the_bound():
    """BOUNDED_STORM_STALLS through the first frames, with the tube-reset button as in the
    storm above. Within the bound no gap reaches the 250 ms rule, so every abandon gets the
    LOW and the frame that arms is announced."""
    board = BoardModel(None, stored_revs=150)
    for a, b in BOUNDED_STORM_STALLS:
        board.stall(a, b)
    board.at(STORM_TUBE_PRESS_MS[0], tube_button=0)
    board.at(STORM_TUBE_PRESS_MS[1], tube_button=1)
    return board.run(BOUNDED_STORM_END_MS + 100 + frame_ms() + 2000)


@scenario("disarm_then_rearm")
def disarm_then_rearm():
    armed = ARMED_MS
    board = BoardModel(None)
    board.at(armed + 200, float_sw=1)          # the reservoir drops after the first arm
    board.at(armed + 400, float_sw=0)          # and recovers
    return board.run(armed + 400 + frame_ms() + 250)


@scenario("a_change_while_disarmed_then_the_rearm")
def a_change_while_disarmed_then_the_rearm():
    armed = ARMED_MS
    change = armed + 300
    recover = change + frame_ms(3) + 300
    board = BoardModel(None)
    board.at(armed + 150, float_sw=1)          # disarmed after the first arm
    board.at(change, dip=600)                  # 1 -> 3 revolutions while disarmed
    board.at(recover, float_sw=0)              # after the change's frame: the re-arm
    return board.run(recover + frame_ms(3) + 150)


@scenario("bypass_link_and_dip_announced")
def bypass_link_and_dip_announced():
    board = BoardModel(None)
    board.at(0, bypass=0, dip=600, abd_out=1)  # shunt fitted, 3 revolutions, air
    return board.run(first_armed_ms(frame_ms(3, air_sensor_fitted=False)) + 200)


@scenario("default_board_with_air")
def default_board_with_air():
    board = BoardModel(None)
    board.at(0, abd_out=1)                     # air, no shunt
    return board.run(ARMED_MS + 250)


def battery_from_power_up(**env):
    board = BoardModel(None)
    board.at(0, **env)
    return board.run(ARMED_MS + 2000)


@scenario("battery_not_ok")
def battery_not_ok():
    return battery_from_power_up(vbat_mv=6000)


@scenario("battery_between_the_thresholds_from_power_up")
def battery_between_the_thresholds_from_power_up():
    """6.85 V: above the 6.70 V off threshold, but the battery starts off, and only 6.90 V turns
    it on. CHANGED (F-R17): threshold move only; 6.7 V between 6.55 and 6.75 V before."""
    return battery_from_power_up(vbat_mv=6850)


@scenario("vrefint_reads_zero")
def vrefint_reads_zero():
    """Every VREFINT conversion reads 0: there is no battery reading at all."""
    return battery_from_power_up(vrefint_raw=0)


@scenario("revolution_reduction_while_armed")
def revolution_reduction_while_armed():
    change = first_armed_ms(frame_ms(4)) + 400     # armed at 4 revolutions
    board = BoardModel(None)
    board.at(0, dip=800)
    board.at(change, dip=200)                  # 4 -> 1 while armed
    return board.run(change + frame_ms() + 750)


@scenario("reduction_while_disarmed_then_a_prompt_rearm")
def reduction_while_disarmed_then_a_prompt_rearm():
    armed = first_armed_ms(frame_ms(4))
    board = BoardModel(None)
    board.at(0, dip=800)
    board.at(armed + 300, float_sw=1)          # the shortest disarm: the next change ...
    board.at(armed + 350, dip=200)             # ... is 4 -> 1, announced while disarmed
    # The float closes during that frame, so the first tick after it re-arms: the Rig's
    # "first pass after the frame".
    board.at(armed + 400, float_sw=0)
    return board.run(armed + 350 + 2 * frame_ms() + 500)


@scenario("air_appearing_during_the_frame")
def air_appearing_during_the_frame():
    board = BoardModel(None)
    # mid-frame: the arming frame, the first frame's replay, starts at FIRST_FRAME_END_MS (its
    # lead 1450 ms, then the pulses). At 1000 + 2000.5 until fix round 3 (F-R14).
    board.at(FIRST_FRAME_END_MS + 2000.5, abd_out=1)
    return board.run(ARMED_MS + 600)


@scenario("gate_held_closed_longer_than_t_fault")
def gate_held_closed_longer_than_t_fault():
    board = BoardModel(None)
    board.at(0, gate=0)
    board.at(9000, gate=1)
    # 1130 ms past the arm at first_armed_ms(frame_ms(), 9000): until plan 2026-11-07 Task 7
    # lengthened the frame (option A's tail, the generation field) this was a fixed 12_500, and
    # until fix round 3 (F-R14) the arm was at 9000 + frame_ms().
    return board.run(first_armed_ms(frame_ms(), 9000) + 1130)


# ---------------------------------------------- the ARM gate (plan 2026-11-07 Task 2, N-2)
#
# Every gate edge below falls half a millisecond after a tick, as an asynchronous PRIME,
# PURGE, park or POR edge can: the next tick is the first that can read it.

def power_up_with_the_gate_closed(open_ms):
    """The gate is closed from power-up (a held PRIME, or POR still asserted) and opens at
    open_ms. Every other input is good."""
    board = BoardModel(None)
    board.at(0, gate=0)
    board.at(open_ms, gate=1)
    return board.run(first_armed_ms(frame_ms(), open_ms) + 500)


@scenario("power_up_with_the_gate_closed")
def power_up_with_the_gate_closed_until_5000_5_ms():
    return power_up_with_the_gate_closed(5000.5)


@scenario("gate_closed_from_power_up_with_a_dip_change")
def gate_closed_from_power_up_with_a_dip_change():
    board = BoardModel(None)
    board.at(0, gate=0)
    board.at(1000.5, dip=600)                  # 1 -> 3 revolutions, still closed
    return board.run(10_000)


def gate_closing_mid_frame(close_ms, open_ms):
    """A good power-up whose arming frame (the first frame's replay, from FIRST_FRAME_END_MS to
    ARMED_MS, F-R14) the gate closes into at close_ms; it opens at open_ms. ARM_SW is not asserted during a frame, so the mux
    shows CFG_PULSE throughout and the frame plays out whole on the line (R2)."""
    board = BoardModel(None)
    board.at(close_ms, gate=0)
    board.at(open_ms, gate=1)
    return board.run(max(open_ms, ARMED_MS) + frame_ms() + 500)


@scenario("gate_closing_mid_frame_and_opening_before_its_end")
def gate_closing_mid_frame_and_opening_before_its_end():
    # inside the pulses, out before the tail
    return gate_closing_mid_frame(FIRST_FRAME_END_MS + 2000.5, FIRST_FRAME_END_MS + 2100.5)


@scenario("gate_closing_mid_frame_and_opening_after_its_end")
def gate_closing_mid_frame_and_opening_after_its_end():
    return gate_closing_mid_frame(FIRST_FRAME_END_MS + 2000.5, FIRST_FRAME_END_MS + 3000.5)


@scenario("gate_closing_between_the_frames_last_tick_and_its_end")
def gate_closing_between_the_frames_last_tick_and_its_end():
    """Task 2 review 1, I-1. The gate closes after the frame's last tick (ARMED_MS - 1), so
    no tick of the frame reads it and the latch is never set. The first tick at the frame's
    end reads it closed, and that tick's own arming decision is the only thing that refuses."""
    return gate_closing_mid_frame(ARMED_MS - 0.5, ARMED_MS + 200.5)


def gate_closing_while_armed(close_ms, closed_ms):
    """A good power-up, armed at ARMED_MS; the gate closes at close_ms, well after the arm,
    and opens again closed_ms later."""
    board = BoardModel(None)
    board.at(close_ms, gate=0)
    board.at(close_ms + closed_ms, gate=1)
    return board.run(close_ms + closed_ms + frame_ms() + 500)


GATE_CLOSE_WHILE_ARMED_MS = ARMED_MS + 500.5


@scenario("gate_closing_while_armed_for_1_ms")
def gate_closing_while_armed_for_1_ms():
    return gate_closing_while_armed(GATE_CLOSE_WHILE_ARMED_MS, 1)


@scenario("gate_closing_while_armed_for_400_ms")
def gate_closing_while_armed_for_400_ms():
    return gate_closing_while_armed(GATE_CLOSE_WHILE_ARMED_MS, 400)


def gate_closing_just_after_arm(closed_ms, bypass_link=False):
    """N-2's race: the one way ARM_SW can still be asserted into a closed gate. A good
    power-up arms on the tick at ARMED_MS (the bypass board's own, earlier); the gate closes
    0.5 ms after that tick, before any tick can read it, and opens again closed_ms after it
    closed.

    Before Task 2 nothing withdrew ARM_SW, so the witness was HIGH (CFG_PULSE's idle) for
    exactly closed_ms and then LOW again (DOSE_PULSE): from min_dose_ms up to T_fault, a
    forged dose. Now the next tick reads the gate closed and withdraws ARM_SW, so the HIGH runs
    on into the re-announcement's lead.

    With bypass_link, the board has the bypass link fitted and air on the line, which the link
    makes the box ignore: the first build's mode while the ABD05 is deferred. It announces
    air_sensor_fitted=False, a shorter frame."""
    frame = frame_ms(air_sensor_fitted=not bypass_link)
    armed = first_armed_ms(frame)
    board = BoardModel(None)
    if bypass_link:
        board.at(0, bypass=0, abd_out=1)
    board.at(armed + 0.5, gate=0)
    board.at(armed + 0.5 + closed_ms, gate=1)
    return board.run(armed + 0.5 + closed_ms + frame + 500)


@scenario("gate_closing_just_after_arm_for_1_ms")
def gate_closing_just_after_arm_for_1_ms():
    return gate_closing_just_after_arm(1)


@scenario("gate_closing_just_after_arm_for_50_ms")
def gate_closing_just_after_arm_for_50_ms():
    return gate_closing_just_after_arm(50)


@scenario("gate_closing_just_after_arm_for_200_ms")
def gate_closing_just_after_arm_for_200_ms():
    return gate_closing_just_after_arm(200)


@scenario("gate_closing_just_after_arm_for_200_ms_on_the_bypass_board")
def gate_closing_just_after_arm_for_200_ms_on_the_bypass_board():
    """Task 2 review 1, M-3: the race on the first build's board (bypass link fitted)."""
    return gate_closing_just_after_arm(200, bypass_link=True)


@scenario("a_change_while_disarmed_with_the_gate_closed_waits_for_it_to_open")
def a_change_while_disarmed_with_the_gate_closed_waits_for_it_to_open():
    """Armed, then disarmed by the float; the gate closes, and the DIP changes 1 -> 3 while it
    is closed. Nothing may be announced until the gate opens: then the change is announced
    (still disarmed), and the float's recovery re-arms through its own announcement."""
    armed = ARMED_MS
    board = BoardModel(None)
    board.at(armed + 150, float_sw=1)
    board.at(armed + 300.5, gate=0)
    board.at(armed + 500.5, dip=600)
    board.at(armed + 3000.5, gate=1)
    recover = armed + 3001 + frame_ms(3) + 300
    board.at(recover, float_sw=0)
    return board.run(recover + frame_ms(3) + 150)


# ------------------------------------------- the two counters (plan 2026-11-07 Task 4)
#
# Every board below is the first build's: the bypass link fitted, with air on ABD_OUT, which the
# link makes the box ignore (Task 3 is deferred with the ABD05). Its announcement says no air
# sensor, a shorter frame (BYPASS_FRAME_MS), so it first arms at BYPASS_ARMED_MS.

def bypass_board(**kw) -> BoardModel:
    board = BoardModel(None, **kw)
    board.at(board.start_ms, bypass=0, abd_out=1)
    return board


BYPASS_FRAME_MS = frame_ms(air_sensor_fitted=False)
BYPASS_ARMED_MS = first_armed_ms(BYPASS_FRAME_MS)     # the replay's end (F-R14)
BYPASS_FIRST_FRAME_END_MS = BATTERY_FIRST_OK_MS + BYPASS_FRAME_MS


def one_rev_doses(board, first_ms, n, every_ms=250):
    for k in range(n):
        board.request_dose(first_ms + k * every_ms, 1)


@scenario("twenty_doses_and_a_10_s_purge")
def twenty_doses_and_a_10_s_purge():
    """20 one-revolution doses at 4/s, then a 10 s PURGE (gate closed, 1 kHz), then the
    re-announcement and the re-arm: 4000 + 10 000 commanded steps, 70 revolutions."""
    armed = BYPASS_ARMED_MS
    board = bypass_board()
    one_rev_doses(board, armed + 100, 20)
    purge = armed + 100 + 20 * 250 + 200.5
    board.prime_or_purge(purge, purge + 10_000)
    return board.run(purge + 10_000 + BYPASS_FRAME_MS + 300)


@scenario("three_overflows_while_armed_and_dosing")
def three_overflows_while_armed_and_dosing():
    """Armed, 20 one-revolution doses at 4/s, and three blocked reward edges among them: one at
    a dose's start, one mid-dose, one between doses. The overflow is counted and cleared, and
    ARM_SW is never withdrawn."""
    armed = BYPASS_ARMED_MS
    board = bypass_board()
    one_rev_doses(board, armed + 100, 20)
    for t in (armed + 100.25, armed + 1450.5, armed + 3325.75):
        board.overflow_at(t)
    return board.run(armed + 100 + 20 * 250 + 300)


@scenario("tube_button_held_from_power_up")
def tube_button_held_from_power_up():
    """Review Focus 4 and 5. The tube-reset button is held from power-up, with 37 revolutions in
    the log. It resets after 2 s of ticks, at 2000 ms, inside the first frame (from 1000 ms,
    BATTERY_FIRST_OK_MS); the persist of 0 waits for that frame's end."""
    board = bypass_board(stored_revs=37)
    board.at(0, tube_button=0)
    board.at(3000.5, tube_button=1)
    return board.run(BYPASS_ARMED_MS + 1000)


@scenario("a_100_rev_boundary_crossed_by_a_purge_during_a_frame")
def a_100_rev_boundary_crossed_by_a_purge_during_a_frame():
    """Review Focus 5, in the only shape the board allows: ARM_SW is LOW in every frame, so
    nothing but PRIME, PURGE, the index park or a tube reset moves the count during one (Task 4
    review 1, I-1). POR holds the gate closed for 100 ms, then a PURGE commands 19 800 steps
    (99 revolutions, ending on the index, so no park). The announcement starts when the gate
    opens at 19 900. PURGE is pressed again 500.5 ms into it, for 1 s (1000 more steps, 104
    revolutions): the 20 000th step lands at 20 600, inside the frame. That frame is the first
    since power-up, so it plays again (F-R14), and the closure, latched, cancels the arm at the
    replay's end (R2), so the box re-announces back to back at 26 980. The persist waits through
    all three frames and lands on the arming tick, 30 520, carrying 104. (23 440 and 26 980
    until Task 7 fix round 3; 22 270 and 24 640 until plan 2026-11-07 Task 7 lengthened the
    frame.)

    The battery (Task 5) is OK from 1000 ms on: the first window's ticks 0 .. 100 are rested,
    101 samples, at least VBAT_MIN_SAMPLES, and the PURGE's windows have no rested sample, so
    they keep it."""
    board = bypass_board()
    board.at(0, gate=0)
    board.prime_or_purge(100, 19_900)
    board.prime_or_purge(20_400.5, 21_400.5)
    return board.run(19_900 + 2 * BYPASS_ARMED_MS + 500)


@scenario("persists_every_100_revs_and_at_a_tube_reset")
def persists_every_100_revs_and_at_a_tube_reset():
    """A 41 s PURGE from 1000 ms, once the battery has read OK (205 revolutions: persists at 100
    and 200), the arm, then the tube-reset button held 3 s, pressed 539.5 ms before the arm: a
    reset, and a persist of 0. CHANGED AT TASK 7 FIX ROUND 3 (F-R14): the arm moved one frame
    later, to 49 080, so the press moved with it, from 45 000.5 to 48 540.5."""
    board = bypass_board()
    board.prime_or_purge(BATTERY_FIRST_OK_MS, 42_000)
    press = first_armed_ms(BYPASS_FRAME_MS, 42_000) - 539.5
    board.at(press, tube_button=0)
    board.at(press + 3000, tube_button=1)
    return board.run(press + 3499.5)


@scenario("a_persist_due_on_the_tick_a_frame_starts")
def a_persist_due_on_the_tick_a_frame_starts():
    """Review Focus 5, at the frame's first tick. A PURGE from 1000 ms, once the battery has read
    OK, ends at 21 000 ms, so the tick at 21 000 both reads the gate open, and starts the
    announcement, and sees the 20 000th step: the 100-revolution persist is due on the tick that
    starts a frame, and waits for its end: since Task 7 fix round 3 (F-R14), the end of that
    frame's replay, which starts on the tick the frame ends."""
    board = bypass_board()
    board.prime_or_purge(BATTERY_FIRST_OK_MS, 21_000)
    return board.run(first_armed_ms(BYPASS_FRAME_MS, 21_000) + 300)


@scenario("tube_button_held_through_a_purge")
def tube_button_held_through_a_purge():
    """Task 4 review 1, M-1: the button held while STEP runs, as when a technician purges and
    resets at a tube change. 37 revolutions in the log; a 10 s PURGE from 1000 (edges 1001 to
    11 000); the button pressed from the tick at 3001 to 6000. The reset lands at 5001 and
    discards that tick's step, so the count is the 5999 steps after it: 29 revolutions, and
    one persist of 0 at the reset."""
    board = bypass_board(stored_revs=37)
    board.prime_or_purge(1000, 11_000)
    board.at(3000.5, tube_button=0)
    board.at(6000.5, tube_button=1)
    return board.run(first_armed_ms(BYPASS_FRAME_MS, 11_000) + 300)


# ------------------------------------------------------- the battery (plan 2026-11-07 Task 5)
#
# Windows close on the ticks at whole seconds: the first starts at power-up, and each closes
# on the first tick 1000 ms after its start. A change made half a millisecond after an arm
# lands inside a window, so the first window wholly at the new voltage is the next one.

@scenario("doses_at_1_per_s_on_a_6750_mv_battery")
def doses_at_1_per_s_on_a_6750_mv_battery():
    """Armed on a 6.95 V pack; from the arm on it rests at 6.75 V, inside the band, so the
    battery stays on. Eight one-revolution doses at 1/s each sag it to 6.615 V for their 200 ms,
    below the 6.70 V off threshold; between them it rests for 700 ms of each second.
    CHANGED (F-R17): threshold move only -- every voltage +150 mV (was ..._6600_mv_battery:
    armed on 6.8 V, resting at 6.6 V, sagging to 6.465 V, under 6.55 V)."""
    armed = BYPASS_ARMED_MS
    board = bypass_board()
    board.at(0, vbat_mv=6950)
    board.at(armed + 0.5, vbat_mv=6750)
    one_rev_doses(board, armed + 100, 8, every_ms=1000)
    return board.run(armed + 100 + 8 * 1000 + 1500)


@scenario("a_sustained_4_per_s_burst_on_a_7000_mv_battery")
def a_sustained_4_per_s_burst_on_a_7000_mv_battery():
    """Armed on a 7.0 V pack; twenty one-revolution doses at 4/s. The 50 ms gap after each is
    under VBAT_REST_MS, so no tick of the burst is rested, and the battery's figure holds at
    7000 mV. The pack's rested voltage drops to 6.9 V half a second into the burst, which no
    rested reading sees. It stops 50 ms after the last dose, still inside its rest. The rail is
    3.172 V, +3V3's worst-case low (gen_juicer_power.py _place_linear_rails()), where 7000 mV converts to exactly
    7000 (3.3 V reads it 6999: adc_reading rounds)."""
    armed = BYPASS_ARMED_MS
    board = bypass_board()
    board.at(0, vbat_mv=7000, vdda_mv=3172)
    one_rev_doses(board, armed + 100, 20)
    board.at(armed + 600.5, vbat_mv=6900)
    return board.run(armed + 100 + 19 * 250 + 200 + 50)


@scenario("a_sustained_4_per_s_burst_on_a_6750_mv_battery")
def a_sustained_4_per_s_burst_on_a_6750_mv_battery():
    """Armed on 6.95 V, resting at 6.75 V from the arm on; a full window at 6.75 V, then twenty
    one-revolution doses at 4/s, each sagging the pack to 6.615 V. CHANGED (F-R17): threshold
    move only -- every voltage +150 mV (was ..._6600_mv_battery: 6.8, 6.6, 6.465 V)."""
    armed = BYPASS_ARMED_MS
    board = bypass_board()
    board.at(0, vbat_mv=6950)
    board.at(armed + 0.5, vbat_mv=6750)
    first = (armed // 1000 + 2) * 1000 + 100        # after the first window wholly at 6.75 V
    one_rev_doses(board, first, 20)
    return board.run(first + 19 * 250 + 200 + 50)


# A battery event mid-session, 870.5 ms into the window [5000, 6000), so that window closes still
# OK and the next, [6000, 7000), is the first wholly after it. Until plan 2026-11-07 Task 7
# lengthened the frame this was ARMED_MS + 500.5 = 3910.5 (ARMED_MS was 3410), 910.5 ms into
# [3000, 4000). Every window the tests read has moved by exactly two, and each keeps its role:
# the window with the event still closes OK and the next is wholly after it. The event's phase
# moved by 40 ms, so the window with the event holds 40 ms more of the new reading than it did
# (Task 7 review 1, M-2; it corrects "each window's mix of readings is unchanged").
# CHANGED AT TASK 7 FIX ROUND 3 (ruling F-R14): the first arm moved one frame later, to 8160 ms,
# past 5870.5, so the event moved by four whole windows to 9870.5, 870.5 ms into [9000, 10000):
# the same phase, and every window the tests read moves by exactly four, each keeping its role.
MID_SESSION_EVENT_MS = 9870.5
assert ARMED_MS < MID_SESSION_EVENT_MS - 1000 < MID_SESSION_EVENT_MS
FLAT_AT_MS = MID_SESSION_EVENT_MS


@scenario("a_flat_battery_while_armed")
def a_flat_battery_while_armed():
    """Armed on 7.4 V; the rested pack falls to 6.5 V at FLAT_AT_MS. The first window wholly at
    6.5 V turns the battery off, ARM_SW is withdrawn on that tick, and the line returns to its
    disarmed HIGH: a Fault."""
    board = BoardModel(None)
    board.at(FLAT_AT_MS, vbat_mv=6500)
    return board.run(FLAT_AT_MS + 2000 + 3000)


@scenario("a_flat_battery_recovers_only_at_6900_mv")
def a_flat_battery_recovers_only_at_6900_mv():
    """The flat battery above, then charged back: 6.85 V, inside the band, re-arms nothing;
    6.91 V does, through a new announcement. CHANGED (F-R17): threshold move only -- was
    ..._at_6750_mv, 6.7 V then 6.76 V; each +150 mV. The flat 6.5 V is below either floor."""
    board = BoardModel(None)
    board.at(FLAT_AT_MS, vbat_mv=6500)
    board.at(FLAT_AT_MS + 2000, vbat_mv=6850)
    board.at(FLAT_AT_MS + 5000, vbat_mv=6910)
    return board.run(FLAT_AT_MS + 7000 + frame_ms() + 500)


# Review 1, I-1: readings that cannot be right. Each must end with ARM withheld.

@scenario("erased_vrefint_cal_on_a_5_v_pack")
def erased_vrefint_cal_on_a_5_v_pack():
    """The calibration word reads 0xFFFF, as erased flash does. With it a 5.0 V pack converted
    to 198 V."""
    board = BoardModel(None, vrefint_cal=0xFFFF)
    board.at(0, vbat_mv=5000)
    return board.run(ARMED_MS + 2000)


@scenario("vrefint_reads_a_few_counts_on_a_5_v_pack")
def vrefint_reads_a_few_counts_on_a_5_v_pack():
    """Every VREFINT conversion reads 3 counts: VREFEN left unset, or too short a sampling time
    (DS12991 Table 24: tS_vrefint >= 4 us). With it a 5.0 V pack converted to 2506 V."""
    return battery_from_power_up(vbat_mv=5000, vrefint_raw=3)


@scenario("vrefint_lost_mid_session_on_a_5_v_pack")
def vrefint_lost_mid_session_on_a_5_v_pack():
    """Armed on 7.4 V; from MID_SESSION_EVENT_MS every VREFINT conversion reads 0 and the pack
    is at 5.0 V. The window [6000, 7000) has no reading on any rested tick."""
    board = BoardModel(None)
    board.at(MID_SESSION_EVENT_MS, vrefint_raw=0, vbat_mv=5000)
    return board.run(MID_SESSION_EVENT_MS + 4000)


# Re-review 1, N-1: R95, the 10k from VBAT_ADC to GND (gen_juicer_sensors.py
# _place_float_bypass_vbat()), open, unsoldered or missing. PA0 is pulled toward VBAT through
# 30k and the conversion reads full scale, 4095, whatever the pack.

@scenario("r85_open_on_a_5_v_pack")
def r85_open_on_a_5_v_pack():
    """From power-up: a 5.0 V pack read 13 196 mV at VDDA 3.3 V, and armed."""
    return battery_from_power_up(vbat_mv=5000, vbat_raw=ADC_FULL_SCALE)


@scenario("r85_opens_mid_session_on_a_5_v_pack")
def r85_opens_mid_session_on_a_5_v_pack():
    """Armed on 7.4 V; from MID_SESSION_EVENT_MS the VBAT conversion is full scale and the pack
    is at 5.0 V. Every rested tick of the window [6000, 7000) is above VBAT_MAX_MV."""
    board = BoardModel(None)
    board.at(MID_SESSION_EVENT_MS, vbat_raw=ADC_FULL_SCALE, vbat_mv=5000)
    return board.run(MID_SESSION_EVENT_MS + 4000)


# ------------------------------- the first build: unfitted and bypassed (plan 2026-11-07 Task 6)
#
# Step 1b. On the first boards J8 is empty and the bypass link is set. ABD_OUT is then not a
# steady level: its pull-up to +5V_ABD reads H (air) between doses, and QUIET drops that rail for
# every dose, so it reads L from each dose's start to 50 ms after its end (parent spec 6.4, 12).

class EmptyJ8:
    """The board's script for an empty J8: before every tick it drives ABD_OUT from QUIET (H when
    QUIET is off, L while it is on), and logs (tick ms, board.quiet) in `quiet`."""

    def __init__(self, then: Callable[[BoardModel], None] | None = None):
        self.quiet: list[tuple[float, int]] = []
        self.then = then

    def __call__(self, board: BoardModel) -> None:
        self.quiet.append((board.t, board.quiet))
        board.env["abd_out"] = 0 if board.quiet else 1
        if self.then is not None:
            self.then(board)


def first_build_board(link=True, **kw) -> BoardModel:
    """A board with J8 empty and, with `link`, the bypass link set (AIR_SENSOR_BYPASS LOW)."""
    board = BoardModel(EmptyJ8(), **kw)
    if link:
        board.at(board.start_ms, bypass=0)
    return board


FIRST_BUILD_DOSES_FROM_MS = BYPASS_ARMED_MS + 100


@scenario("first_build_twenty_doses_at_4_per_s")
def first_build_twenty_doses_at_4_per_s():
    """The first build's session: link set, J8 empty, armed, then 20 one-revolution doses at 4/s.
    Each holds QUIET for its 200 ms and 50 ms after, which at 4/s is exactly the 50 ms rate gap:
    QUIET is held from the first dose's start to 50 ms after the last one's end, and ABD_OUT reads
    L throughout the burst."""
    board = first_build_board()
    one_rev_doses(board, FIRST_BUILD_DOSES_FROM_MS, 20)
    return board.run(FIRST_BUILD_DOSES_FROM_MS + 19 * 250 + 200 + 50 + 1500)


@scenario("first_build_eight_doses_at_1_per_s")
def first_build_eight_doses_at_1_per_s():
    """As above at 1/s: ABD_OUT reads L for each dose and 50 ms after, and H (air) for the 750 ms
    between, all while armed."""
    board = first_build_board()
    one_rev_doses(board, FIRST_BUILD_DOSES_FROM_MS, 8, every_ms=1000)
    return board.run(FIRST_BUILD_DOSES_FROM_MS + 7 * 1000 + 200 + 50 + 1500)


# The lead of the first build's arming frame (the first frame's replay, F-R14; the first frame
# itself until fix round 3) runs from BYPASS_FIRST_FRAME_END_MS for 1450 ms, then its pulses;
# it ends at BYPASS_ARMED_MS, the arming tick. Each change lands half a millisecond after a
# tick, so the next tick is the first to read it.
_ARM_FRAME = BYPASS_FIRST_FRAME_END_MS
AWKWARD_ABD_OUT = (
    (_ARM_FRAME + 700.5, 1), (_ARM_FRAME + 1200.5, 0),      # in the lead
    (_ARM_FRAME + 1480.5, 1), (_ARM_FRAME + 1600.5, 0),     # among the pulses
    (_ARM_FRAME + 2000.5, 1), (_ARM_FRAME + 2010.5, 0),     # in the tail
    (BYPASS_ARMED_MS - 0.5, 1), (BYPASS_ARMED_MS + 0.5, 0),                   # the arming tick
)


def first_build_held_low_or_toggled(toggles=()) -> BoardModel:
    """The link set, no script: ABD_OUT held L (liquid), or changed at each (ms, level)."""
    board = BoardModel(None)
    board.at(0, bypass=0, abd_out=0)
    for t, level in toggles:
        board.at(t, abd_out=level)
    return board.run(BYPASS_ARMED_MS + 1000)


@scenario("first_build_abd_out_toggled_at_awkward_moments")
def first_build_abd_out_toggled_at_awkward_moments():
    return first_build_held_low_or_toggled(AWKWARD_ABD_OUT)


FIRST_BUILD_GATE_OPENS_MS = 2000.5


def first_build_gate_opening(link):
    """J8 empty, the gate closed from power-up until FIRST_BUILD_GATE_OPENS_MS. With the link the
    box announces and arms; without it (parent spec 12's bench control) ABD_OUT reads air
    between doses and the box never arms."""
    board = first_build_board(link=link)
    board.at(0, gate=0)
    board.at(FIRST_BUILD_GATE_OPENS_MS, gate=1)
    # the first frame since power-up and its replay (F-R14; one frame until fix round 3)
    return board.run(first_armed_ms(BYPASS_FRAME_MS, FIRST_BUILD_GATE_OPENS_MS) + 1500)


@scenario("first_build_gate_opening_with_the_link")
def first_build_gate_opening_with_the_link():
    return first_build_gate_opening(link=True)


@scenario("first_build_gate_opening_with_the_link_removed")
def first_build_gate_opening_with_the_link_removed():
    return first_build_gate_opening(link=False)


# ------------------------------------------------- the status line (plan 2026-11-07 Task 6)

CHATTER_UNTIL_MS = 6000


def chattering_float(board: BoardModel) -> None:
    """Review Focus 3: a bouncing float switch, open and closed on alternate ticks until
    CHATTER_UNTIL_MS, then open (the reservoir low)."""
    board.env["float_sw"] = int(board.t) % 2 if board.t < CHATTER_UNTIL_MS else 1


@scenario("a_float_switch_chattering_at_the_tick_rate")
def a_float_switch_chattering_at_the_tick_rate():
    return BoardModel(chattering_float).run(CHATTER_UNTIL_MS + 4000)


STUCK_FROM_MS, STUCK_UNTIL_MS = BYPASS_ARMED_MS + 300, BYPASS_ARMED_MS + 2300
# CHANGED AT TASK 7 FIX ROUND 3 (F-R14): + 3500.5, from + 3000.5. The arm moved one frame later,
# and the heartbeat's phase against it moved (lines at arm + 20 + k * 1000 ms), so the 700 ms
# between STUCK_UNTIL_MS and + 3000.5 held no line; the window now holds the one at + 3020.
OVERFLOW_AFTER_STUCK_MS = BYPASS_ARMED_MS + 3500.5


def latch_stuck_set(board: BoardModel) -> None:
    """Task 4 review 1, H-4: PB13's path stuck HIGH from STUCK_FROM_MS (the MCU reads the latch
    set whatever its clear does), and healthy again from STUCK_UNTIL_MS."""
    if STUCK_FROM_MS <= board.t < STUCK_UNTIL_MS:
        board.overflow_latch = 1
    elif board.t == STUCK_UNTIL_MS:
        board.overflow_latch = 0


@scenario("overflow_latch_stuck_set_while_armed")
def overflow_latch_stuck_set_while_armed():
    """Armed on the first build's board; the latch reads set for 2 s, then a real overflow."""
    board = BoardModel(latch_stuck_set)
    board.at(0, bypass=0, abd_out=1)
    board.overflow_at(OVERFLOW_AFTER_STUCK_MS)
    return board.run(OVERFLOW_AFTER_STUCK_MS + 1500)
