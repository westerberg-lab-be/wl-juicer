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
  give ARM_SW 0 and CFG_PULSE_MCU 0, so the CFG net is HIGH.

Each scenario the old firmware/main.py Rig ran is a named function in SCENARIOS, so that a
test can call it and a vector generator can replay it.
"""
from __future__ import annotations

import heapq
import itertools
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
ENV_DEFAULTS = dict(abd_out=0, float_sw=0, bypass=1, dip=200, battery_ok=1, gate=1)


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
    """A reset_mcu() in BoardModel.ticks: the MCU restarted from at_power_up(now_ms) here,
    which is the C core's wlj_init. It is deliberately not a (now_ms, raw, out) tuple, so a
    consumer that unpacks every entry as a tick fails on it rather than replaying the run as if
    the reset had not happened."""
    now_ms: int


class BoardModel:
    """The supervisor on its board, ticked every `tick_ms` from `start_ms`.

    `script(board)`, if given, runs at every tick before the MCU samples its inputs. It may
    set `board.env` from `board.t` or from what the board has seen (`board.arm_writes`).
    `at(t_ms, **env_changes)` schedules a change at any time, between ticks included, but not
    at or before a tick that has already run: that tick has sampled its inputs.

    The supervisor sees `now_ms` on its 32-bit clock (model time & 0xFFFFFFFF). Witness
    transitions and `arm_writes` are in model time, which does not wrap.
    """

    def __init__(self, script: Callable[[BoardModel], None] | None, *, start_ms=0,
                 tick_ms=1, build=BuildInfo(0, "0.0.0-test")):
        self.script, self.start_ms, self.tick_ms, self.build = script, start_ms, tick_ms, build
        self.env = dict(ENV_DEFAULTS)
        self.t = start_ms
        self._next_tick = start_ms
        self._last_tick: int | None = None         # model time of the last tick that ran
        self._scheduled: list = []                  # heap of (t_ms, seq, changes)
        self._seq = itertools.count()
        self.state = SupervisorState.at_power_up(start_ms & MS_CLOCK_MASK)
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
        if t_ms < self.t:
            raise ValueError(f"t_ms={t_ms} is before the board's time {self.t}")
        if self._last_tick is not None and t_ms <= self._last_tick:
            raise ValueError(
                f"t_ms={t_ms} is at or before the tick at {self._last_tick}, which has already "
                f"sampled its inputs; schedule the change before run() reaches that tick")
        heapq.heappush(self._scheduled, (t_ms, next(self._seq), env_changes))
        return self

    def run(self, until_ms: float) -> BoardModel:
        """Advance to until_ms: every scheduled change and every tick at or before it, in time
        order. A change scheduled at a tick's time is applied before that tick samples. at()
        refuses a change at or before a tick that has already run, so this always holds."""
        while True:
            change_t = self._scheduled[0][0] if self._scheduled else None
            if change_t is not None and change_t <= until_ms and change_t <= self._next_tick:
                _, _, changes = heapq.heappop(self._scheduled)
                self.t = change_t
                self.env.update(changes)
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
        CFG net HIGH), and its state is the power-up state. The next tick runs from it. The
        reset is recorded in `ticks` as an McuReset, so a replay of `ticks` can re-initialise
        where it happened."""
        self._drive_arm(0)
        self.cfg_net = 1
        self._record()
        now_ms = int(self.t) & MS_CLOCK_MASK
        self.state = SupervisorState.at_power_up(now_ms)
        self.ticks.append(McuReset(now_ms))

    def events(self, decode_config):
        return decode(self.tr, decode_config, record_end_ms=self.t + 2000.0)

    # ------------------------------------------------------------------- the board's side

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
        )
        now_ms = t_ms & MS_CLOCK_MASK
        self.state, out = supervisor_tick(self.state, raw, now_ms, self.build)
        self.ticks.append((now_ms, raw, out))
        self._drive_arm(out.arm_sw_mcu)            # two inverters: non-inverting
        self.cfg_net = 1 - out.cfg_pulse_mcu        # one inverter
        self._record()

    def _drive_arm(self, level: int) -> None:
        if level != self.arm_net:
            self.arm_writes.append((self.t, level))
        self.arm_net = level

    def _witness(self) -> int:
        # WITNESS = (ARM_SW AND gate) ? DOSE_PULSE : CFG_PULSE; DOSE_PULSE idles LOW
        return 0 if (self.arm_net and self.env["gate"]) else self.cfg_net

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
