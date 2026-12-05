# tests/supervisor_board.py
"""The board around the supervisor MCU, as a model, and the scenario registry.

BoardModel calls supervisor_tick every `tick_ms` and applies the board's electrical model to
what comes out. That model is written here from the sheets, independently of the
supervisor's own level functions:
- the DIP word reaches the MCU through the two-stage 74HC165 cascade (cascade_read);
- CFG_PULSE_MCU passes through ONE inverter (gen_juicer_sensors.py:829);
- ARM_SW_MCU passes through two, so ARM_SW is non-inverting (:831);
- WITNESS = (ARM_SW AND gate) ? DOSE_PULSE : CFG_PULSE, with DOSE_PULSE idling LOW. `gate`
  is the hardware ARM gate, ARM_GATE_X = RUN_PERMIT AND PARK_N. The scenario drives it, as
  PRIME, PURGE, the park switch and POR do on the board, and the MCU reads the same level
  through Task 9's non-inverting tap (RawInputs.gate, plan reading R1);
- with the MCU's outputs floating (before the first tick, and at a reset), the board's pulls
  give ARM_SW 0 and CFG_PULSE_MCU 0, so the CFG net is HIGH, and QUEUE_OVERFLOW_CLR_N HIGH;
- a dose (request_dose) raises DOSE_PULSE for 200N ms if ARM = ARM_SW AND gate is HIGH when it
  is requested, and asserts QUIET from its start to 50 ms after its end. The sequencer, not the
  MCU, owns it: a withdrawal of ARM_SW mid-dose does not stop it. No MCU input reads QUIET while
  Task 3 is deferred with the ABD05; `board.quiet` is there for a script to drive ABD_OUT from;
- STEP: 200 edges per revolution of each dose, one a millisecond, and 1000 a second while a
  scripted PRIME or PURGE (prime_or_purge) holds the gate closed. The MCU counts them in a 16-bit
  timer that restarts at 0 with the MCU (RawInputs.step_count);
- the reward-queue overflow latch (gen_juicer_sequencer.py `_place_queue_guard`): a blocked
  reward edge (overflow_at) sets it unless QUEUE_OVERFLOW_CLR_N is LOW, which holds it reset. The
  MCU drives the clear through ONE inverter. POR clears it; an MCU-only reset does not;
- the flash log: each persist the tick requests is appended, and a reset_mcu() resumes from the
  last one, as Task 15's mount does.

Each scenario the old firmware/main.py Rig ran is a named function in SCENARIOS, so that a
test can call it and a vector generator can replay it.
"""
from __future__ import annotations

import heapq
import itertools
import math
from dataclasses import dataclass
from typing import Callable

from wl_juicer.supervisor import (
    BuildInfo,
    RawInputs,
    SupervisorState,
    config_frame,
    supervisor_tick,
)
from wl_juicer.witness import JuicerConfig, Transition, decode

MS_CLOCK_MASK = 0xFFFF_FFFF

# The board's inputs, as the scenario sets them. Defaults: liquid on the line, the float
# closed (reservoir OK), no bypass shunt, 1 revolution on the DIP, battery OK, the gate open.
# The tube-reset button is released (pulled up).
ENV_DEFAULTS = dict(abd_out=0, float_sw=0, bypass=1, dip=200, battery_ok=1, gate=1,
                    tube_button=1)
STEP_MS = 1                 # the board's fixed step clock: 1000 Hz (gen_juicer_sequencer.py:403-422)
STEPS_PER_REV = 200         # written here from the motor, not read from the supervisor
QUIET_AFTER_DOSE_MS = 50


def cascade_read(dip_word):
    """An independent model of gen_juicer_sequencer.py:1561-1612: two 8-bit 74HC165 stages,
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
    stored_revs) here, which is the C core's wlj_init with the count the flash log held. It is
    deliberately not a (now_ms, raw, out) tuple, so a consumer that unpacks every entry as a
    tick fails on it rather than replaying the run as if the reset had not happened."""
    now_ms: int
    stored_revs: int = 0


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
                 tick_ms=1, build=BuildInfo(0, "0.0.0-test"), stored_revs=0):
        self.script, self.start_ms, self.tick_ms, self.build = script, start_ms, tick_ms, build
        self.stored_revs = stored_revs
        self.flash_revs = stored_revs              # what the flash log holds now
        self.persists: list[tuple[int, int]] = []
        self.env = dict(ENV_DEFAULTS)
        self.dose_pulse, self.quiet = 0, 0
        self.doses: list[tuple[float, int, bool]] = []   # (ms, revolutions, delivered)
        self._dose_end: float | None = None
        self._motor_runs: list[tuple[float, float]] = []  # STEP at 1 kHz over [start, end)
        self._step_base = 0                         # board steps when the MCU's timer restarted
        self.overflow_latch = 0                     # QUEUE_OVERFLOW; POR clears it
        self.overflow_clr_n = 1                     # pulled HIGH while the MCU does not drive it
        self.overflow_events: list[tuple[float, bool]] = []   # (ms, set the latch)
        self.t = start_ms
        self._next_tick = start_ms
        self._last_tick: int | None = None         # model time of the last tick that ran
        self._scheduled: list = []                  # heap of (t_ms, seq, changes)
        self._seq = itertools.count()
        self.state = SupervisorState.at_power_up(start_ms & MS_CLOCK_MASK, stored_revs)
        self.arm_net, self.cfg_net = 0, 1          # outputs floating: the board's pulls
        self.arm_writes: list[tuple[int, int]] = []  # every change of ARM_SW_MCU, (ms, level)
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
        """A reward request at at_ms. If ARM (ARM_SW AND the gate) is HIGH then, the sequencer
        raises DOSE_PULSE for 200N ms, steps the motor 200N times, one a millisecond, and
        asserts QUIET from the dose's start to 50 ms after its end. Otherwise it is dropped.
        The board model does not queue: a request while a dose is running is refused."""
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
        """PRIME or PURGE held from start_ms to end_ms: the gate is closed (RUN_PERMIT LOW) and
        the motor steps at 1 kHz throughout."""
        self.at(start_ms, gate=0)
        self.at(end_ms, gate=1)
        self._motor_runs.append((start_ms, end_ms))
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
            elif self._next_tick <= until_ms:
                self._tick(self._next_tick)
                self._next_tick += self.tick_ms
            else:
                break
        self.t = max(self.t, until_ms)
        return self

    def reset_mcu(self) -> None:
        """The MCU resets now: its outputs float, so the board's pulls take over (ARM_SW 0, the
        CFG net HIGH, QUEUE_OVERFLOW_CLR_N HIGH), its STEP timer restarts at 0, and its state
        is the power-up state with the count the flash log holds. The overflow latch is not
        cleared: only POR does that. The next tick runs from it. The reset is recorded in
        `ticks` as an McuReset, so a replay of `ticks` can re-initialise where it happened."""
        self._drive_arm(0)
        self.cfg_net = 1
        self.overflow_clr_n = 1
        self._record()
        self._step_base = self._steps_total(self.t)
        now_ms = int(self.t) & MS_CLOCK_MASK
        self.state = SupervisorState.at_power_up(now_ms, self.flash_revs)
        self.ticks.append(McuReset(now_ms, self.flash_revs))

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
        if self._dose_end is not None and at_ms < self._dose_end:
            raise ValueError(f"a dose requested at {at_ms} overlaps the one ending at "
                             f"{self._dose_end}; the board model does not queue")
        delivered = bool(self.arm_net and self.env["gate"])
        self.doses.append((at_ms, revolutions, delivered))
        if not delivered:
            return
        end = at_ms + revolutions * STEPS_PER_REV * STEP_MS
        self._dose_end = end
        self.dose_pulse, self.quiet = 1, 1
        self._motor_runs.append((at_ms, end))
        self._schedule(end, self._end_dose_pulse)
        self._schedule(end + QUIET_AFTER_DOSE_MS, self._end_quiet)

    def _end_dose_pulse(self) -> None:
        self.dose_pulse = 0

    def _end_quiet(self) -> None:
        self.quiet = 0

    def _overflow_event(self, t_ms: float) -> None:
        sets = self.overflow_clr_n == 1
        self.overflow_events.append((t_ms, sets))
        if sets:
            self.overflow_latch = 1

    def _steps_total(self, t_ms: float) -> int:
        """Every STEP edge the motor has been commanded by t_ms: one at each whole ms after a
        run's start, so a run of D ms makes D."""
        total = 0
        for start, end in self._motor_runs:
            total += max(0, min(math.floor(t_ms - start), int(end - start)))
        return total

    def _tick(self, t_ms: int) -> None:
        self.t = t_ms
        self._last_tick = t_ms
        if self.script is not None:
            self.script(self)
            self._record()
        raw = RawInputs(
            abd_out=self.env["abd_out"],
            float_sw=self.env["float_sw"],
            bypass=self.env["bypass"],
            preset_samples=pack_samples(cascade_read(self.env["dip"])),
            battery_ok=self.env["battery_ok"],
            gate=self.env["gate"],
            step_count=(self._steps_total(t_ms) - self._step_base) & 0xFFFF,
            tube_button=self.env["tube_button"],
            queue_overflow=self.overflow_latch,
        )
        now_ms = t_ms & MS_CLOCK_MASK
        self.state, out = supervisor_tick(self.state, raw, now_ms, self.build)
        self.ticks.append((now_ms, raw, out))
        self._drive_arm(out.arm_sw_mcu)            # two inverters: non-inverting
        self.cfg_net = 1 - out.cfg_pulse_mcu        # one inverter
        self.overflow_clr_n = 1 - out.overflow_clr_mcu   # one inverter, to an active-LOW clear
        if self.overflow_clr_n == 0:
            self.overflow_latch = 0
        if out.persist_revs is not None:
            self.persists.append((t_ms, out.persist_revs))
            self.flash_revs = out.persist_revs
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

@scenario("power_up_into_a_good_state")
def power_up_into_a_good_state():
    return BoardModel(None).run(frame_ms() + 250)


@scenario("disarm_then_rearm")
def disarm_then_rearm():
    armed = frame_ms()
    board = BoardModel(None)
    board.at(armed + 200, float_sw=1)          # the reservoir drops after the first arm
    board.at(armed + 400, float_sw=0)          # and recovers
    return board.run(armed + 400 + frame_ms() + 250)


@scenario("a_change_while_disarmed_then_the_rearm")
def a_change_while_disarmed_then_the_rearm():
    armed = frame_ms()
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
    return board.run(frame_ms(3, air_sensor_fitted=False) + 200)


@scenario("default_board_with_air")
def default_board_with_air():
    board = BoardModel(None)
    board.at(0, abd_out=1)                     # air, no shunt
    return board.run(frame_ms() + 250)


@scenario("battery_not_ok")
def battery_not_ok():
    board = BoardModel(None)
    board.at(0, battery_ok=0)
    return board.run(frame_ms() + 250)


@scenario("revolution_reduction_while_armed")
def revolution_reduction_while_armed():
    change = frame_ms(4) + 400                 # armed at 4 revolutions
    board = BoardModel(None)
    board.at(0, dip=800)
    board.at(change, dip=200)                  # 4 -> 1 while armed
    return board.run(change + frame_ms() + 750)


@scenario("reduction_while_disarmed_then_a_prompt_rearm")
def reduction_while_disarmed_then_a_prompt_rearm():
    armed = frame_ms(4)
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
    board.at(2000.5, abd_out=1)                # mid-frame (lead 1450 ms, then the pulses)
    return board.run(frame_ms() + 600)


@scenario("gate_held_closed_longer_than_t_fault")
def gate_held_closed_longer_than_t_fault():
    board = BoardModel(None)
    board.at(0, gate=0)
    board.at(9000, gate=1)
    return board.run(12_500)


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
    return board.run(open_ms + frame_ms() + 500)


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
    """A good power-up whose first frame the gate closes into at close_ms; it opens at
    open_ms. ARM_SW is not asserted during a frame, so the mux shows CFG_PULSE throughout and
    the frame plays out whole on the line (R2)."""
    board = BoardModel(None)
    board.at(close_ms, gate=0)
    board.at(open_ms, gate=1)
    return board.run(max(open_ms, frame_ms()) + frame_ms() + 500)


@scenario("gate_closing_mid_frame_and_opening_before_its_end")
def gate_closing_mid_frame_and_opening_before_its_end():
    return gate_closing_mid_frame(2000.5, 2100.5)      # inside the pulses, out before the tail


@scenario("gate_closing_mid_frame_and_opening_after_its_end")
def gate_closing_mid_frame_and_opening_after_its_end():
    return gate_closing_mid_frame(2000.5, 3000.5)


@scenario("gate_closing_between_the_frames_last_tick_and_its_end")
def gate_closing_between_the_frames_last_tick_and_its_end():
    """Task 2 review 1, I-1. The gate closes after the frame's last tick (frame_ms() - 1), so
    no tick of the frame reads it and the latch is never set. The first tick at the frame's
    end reads it closed, and that tick's own arming decision is the only thing that refuses."""
    return gate_closing_mid_frame(frame_ms() - 0.5, frame_ms() + 200.5)


def gate_closing_while_armed(close_ms, closed_ms):
    """A good power-up, armed at frame_ms(); the gate closes at close_ms, well after the arm,
    and opens again closed_ms later."""
    board = BoardModel(None)
    board.at(close_ms, gate=0)
    board.at(close_ms + closed_ms, gate=1)
    return board.run(close_ms + closed_ms + frame_ms() + 500)


GATE_CLOSE_WHILE_ARMED_MS = frame_ms() + 500.5


@scenario("gate_closing_while_armed_for_1_ms")
def gate_closing_while_armed_for_1_ms():
    return gate_closing_while_armed(GATE_CLOSE_WHILE_ARMED_MS, 1)


@scenario("gate_closing_while_armed_for_400_ms")
def gate_closing_while_armed_for_400_ms():
    return gate_closing_while_armed(GATE_CLOSE_WHILE_ARMED_MS, 400)


def gate_closing_just_after_arm(closed_ms, bypass_link=False):
    """N-2's race: the one way ARM_SW can still be asserted into a closed gate. A good
    power-up arms on the tick at frame_ms(); the gate closes 0.5 ms after that tick, before
    any tick can read it, and opens again closed_ms after it closed.

    Before Task 2 nothing withdrew ARM_SW, so the witness was HIGH (CFG_PULSE's idle) for
    exactly closed_ms and then LOW again (DOSE_PULSE): from min_dose_ms up to T_fault, a
    forged dose. Now the next tick reads the gate closed and withdraws ARM_SW, so the HIGH runs
    on into the re-announcement's lead.

    With bypass_link, the board has the bypass link fitted and air on the line, which the link
    makes the box ignore: the first build's mode while the ABD05 is deferred. It announces
    air_sensor_fitted=False, a shorter frame."""
    armed = frame_ms(air_sensor_fitted=not bypass_link)
    board = BoardModel(None)
    if bypass_link:
        board.at(0, bypass=0, abd_out=1)
    board.at(armed + 0.5, gate=0)
    board.at(armed + 0.5 + closed_ms, gate=1)
    return board.run(armed + 0.5 + closed_ms + armed + 500)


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
    armed = frame_ms()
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
# sensor, so it arms at frame_ms(air_sensor_fitted=False).

def bypass_board(**kw) -> BoardModel:
    board = BoardModel(None, **kw)
    board.at(board.start_ms, bypass=0, abd_out=1)
    return board


BYPASS_ARMED_MS = frame_ms(air_sensor_fitted=False)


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
    return board.run(purge + 10_000 + BYPASS_ARMED_MS + 300)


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
    the log. It resets after 2 s of ticks, at 2000 ms, inside the first frame; the persist of 0
    waits for that frame's end."""
    board = bypass_board(stored_revs=37)
    board.at(0, tube_button=0)
    board.at(3000.5, tube_button=1)
    return board.run(BYPASS_ARMED_MS + 1000)


@scenario("a_100_rev_boundary_crossed_during_a_frame")
def a_100_rev_boundary_crossed_during_a_frame():
    """Review Focus 5. A PURGE from power-up commands 99 revolutions; the box then arms at 4
    revolutions a dose and starts one. 50 ms in, the DIP changes 4 -> 1, so ARM_SW is withdrawn
    and the change is announced while the sequencer finishes the dose: its 200th step, the
    20 000th, lands in that frame's lead. The persist waits for the frame's end, by which time
    the dose has finished: it carries 103."""
    board = bypass_board()
    board.at(0, dip=800)
    board.prime_or_purge(0, 19_800)            # 19 800 steps
    armed = 19_800 + frame_ms(4, air_sensor_fitted=False)
    dose = armed + 100
    board.request_dose(dose, 4)
    board.at(dose + 50.5, dip=200)
    rearmed = dose + 52 + frame_ms(1, air_sensor_fitted=False)
    return board.run(rearmed + 500)


@scenario("persists_every_100_revs_and_at_a_tube_reset")
def persists_every_100_revs_and_at_a_tube_reset():
    """A 41 s PURGE from power-up (205 revolutions: persists at 100 and 200), the arm, then the
    tube-reset button held 3 s while armed: a reset, and a persist of 0."""
    board = bypass_board()
    board.prime_or_purge(0, 41_000)
    board.at(44_000.5, tube_button=0)
    board.at(47_000.5, tube_button=1)
    return board.run(47_500)


@scenario("a_persist_due_on_the_tick_a_frame_starts")
def a_persist_due_on_the_tick_a_frame_starts():
    """Review Focus 5, at the frame's first tick. A PURGE from power-up ends at 20 000 ms, so the
    tick at 20 000 both reads the gate open, and starts the announcement, and sees the 20 000th
    step: the 100-revolution persist is due on the tick that starts a frame, and waits for its
    end."""
    board = bypass_board()
    board.prime_or_purge(0, 20_000)
    return board.run(20_000 + BYPASS_ARMED_MS + 300)
