"""Decoder for the wl-xreward witness line, as the sync box records it.

The line is one digital channel. Design spec sections 2.2 and 2.2.1 define it:

    LOW                     armed, healthy, idle
    HIGH pulse, at least    one dose. Rising edge is encoder-confirmed rotor onset
    min_dose and < T_fault  (+/-1 ms); falling edge is confirmed completion.
    HIGH >= T_fault         fault, inhibited, priming, powered off, unplugged, or a
                            dose that started and never completed.
    HIGH pulse < min_dose   no dose the hardware certifies is this short, so it is
                            not one (ShortHigh): evidence of a supervisor or wiring
                            fault on the disarmed path (Task 9e item 1).
    HIGH < T_fault that     its rising edge came before the record, so the record
    the record begins in    cannot say what it was (PartialAtRecordStart). Never
                            counted (Task 9e item 1 fix round 1).
    HIGH < T_fault bridged  not one continuous HIGH, so not a dose (BridgedHigh).
    across short LOWs       Never counted (Task 9e item 1 fix round 2, R-L34).
    HIGH < T_fault before   the armed baseline is not yet visible, so the record
    the record's first      cannot say what the HIGH was (HighBeforeBaseline).
    LOW > 35 ms             Never counted (Task 9e item 1 fix round 3, R-L36).
    20 ms LOW pulses        configuration announcement, emitted only while the line
    while otherwise HIGH    is HIGH, i.e. only while disarmed. Four fields since plan
                            2026-11-07 Task 7: preamble (3), revolutions, flags + 1,
                            policy generation + 1 (ConfigAnnouncement). A three-field
                            frame is a record made before Task 7 (its tail 400 ms) and
                            decodes with no generation. Any other field count is a
                            Fault. A frame with
                            any pulse or gap outside its specified width, by more than
                            CONFIG_PULSE_TOLERANCE_MS, is AnnouncementUnreadable (Jake,
                            2026-11-07): no configuration is taken from it, and it is
                            never counted.

Dose and config pulses differ in polarity, baseline, width AND arm state, so no
single decoding error turns one into the other.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

# 20 ms config pulse vs. the hardware's 50 ms minimum LOW between dose pulses. This
# ceiling must sit STRICTLY BETWEEN them: at 50.0 a 4 doses/s burst decodes as a
# configuration frame. Found during plan review by
# test_consecutive_doses_at_the_sustained_maximum_stay_separable.
CONFIG_PULSE_MAX_MS = 35.0          # a LOW pulse longer than this is not config
CONFIG_INTRA_FIELD_GAP_MAX_MS = 50.0
FAULT_MARGIN_MS = 200.0
# Spec 2.2.1, amended 2026-09-12: a frame is terminated by an observed LOW
# longer than CONFIG_PULSE_MAX_MS -- i.e. any LOW interval that is not itself
# is_short_low. This is the same LOW the box already emits when settling to
# armed (or re-announcing while disarmed); the format previously specified no
# terminator at all, which is what let a frame truncated mid-field decode
# confidently and wrongly (Task 3 review finding I4). No separate "frame end"
# duration constant is needed: CONFIG_PULSE_MAX_MS already is one, on the same
# LOW-interval axis _config_frames is already measuring.

# THE FRAME'S SPECIFIED WIDTHS (spec 2.2.1), and JAKE'S OUT-OF-SPEC RULE (2026-11-07, plan
# 2026-11-07 Task 7): "REJECT OUT-OF-SPEC FRAMES. A frame is accepted only if every config
# pulse and every gap in it is within its specified width. Otherwise decode() reports an
# AnnouncementUnreadable event and takes NO configuration from it. Never a confident wrong
# one." supervisor.config_frame emits exactly these widths (tests/test_supervisor.py checks
# that the two modules agree).
CONFIG_PULSE_MS = 20.0              # every config pulse, LOW
CONFIG_INTRA_FIELD_GAP_MS = 20.0    # the HIGH between two pulses of one field
CONFIG_FIELD_GAP_MS = 100.0         # the HIGH between two fields
CONFIG_TERMINATOR_MS = 50.0         # the LOW the box ends every frame with (100 until Step 9t)
# A four-field frame's tail, from its last pulse to the terminator: at least the largest legal
# T_fault (4 revolutions at the 300 ms period ceiling, + FAULT_MARGIN_MS), option (A). The box
# emits 1450 ms, the lead's length; the 50 ms between is the lead's own margin, for the
# supervisor's clock and the recorder (tests/test_supervisor_tick.py, I-2).
CONFIG_GENERATION_TAIL_MIN_MS = 1400.0
# A three-field frame (a box before Task 7) closed its last field with a 400 ms tail. The
# decoder requires at least CONFIG_OLD_TAIL_MIN_MS (Task 7 review 1, I-2, and fix round 1's
# hunt; see _out_of_spec) and refuses CONFIG_GENERATION_TAIL_MIN_MS or more (C-1).
CONFIG_OLD_TAIL_MS = 400.0
CONFIG_OLD_TAIL_MIN_MS = 300.0
CONFIG_GENERATION_FIELD_MAX_PULSES = 8      # generation 0-7, sent as generation + 1 pulses
# THE TOLERANCE. Every pulse and gap must be within this of its specified width. It is chosen
# between two bounds:
#   * Below CONFIG_PULSE_MAX_MS - CONFIG_PULSE_MS = 15 ms, by a wide margin, so that every
#     in-spec pulse is still a short LOW (the 35 ms ceiling is unchanged), and below 3 ms, so
#     that the longest in-spec gap, CONFIG_FIELD_GAP_MS + this = 102.5 ms, stays under the
#     shortest HIGH the encoder path certifies: 152.6 ms on this board (min_dose_ms at 1
#     revolution, 675 Hz step clock), and 103 ms on a record from the 1 kHz design before Step
#     9n, which is what chose this 3 ms and the bounds below it. Nothing that links config traffic below
#     (CONFIG_GAP_MAX_MS) can therefore be a certified dose. A 25 ms pulse, 5 ms over, must
#     already be out of spec (Jake's check).
#   * Above what a correct frame's widths move by on the way to the record. That budget
#     does not close on a field gap as the supervisor stands (Task 7 review 1, I-3). DS12991
#     Rev 6 Table 38 (p.55) puts HSI16 at 15.88-16.08 MHz at 30 C and 3.0 V (-0.75/+0.5 %),
#     drifting -1/+1 % over 0-85 C (-2/+1.5 % over -40-85 C) and -0.1/+0.05 % over VDD:
#     -1.85/+1.55 % in a lab. A 100 ms field gap then lasts 98.5-101.9 ms, so
#         100 ms x 1.885 % + J_edge + r_rec <= 2.5 ms,  i.e.  J_edge + r_rec <= 0.6 ms,
#     where J_edge is the largest difference in CFG_PULSE's edge latency within one frame
#     and r_rec the recorder's timestamp error. A 1 ms tick's lateness and a 1 ms recorder
#     (3.9 ms with the clock) do not meet it, and an integer-ms recorder can read 101.9 ms
#     only as 101 or 102, leaving J_edge <= 0.1 ms. Plan Task 13 must show the condition
#     (CFG_PULSE written with sub-0.1 ms jitter, e.g. first in the tick or by output
#     compare) or accept the loss. It fails safe: a correct frame that misses it is
#     AnnouncementUnreadable, never a wrong announcement and never a Dose. On a 20 ms pulse
#     the clock's share is 0.4 ms. The tolerance stays 2.5 ms: it cannot pass 3 ms (above).
CONFIG_PULSE_TOLERANCE_MS = 2.5
# The longest HIGH inside a frame, a field gap at the top of its tolerance. A frame's last
# field is accepted only when a longer HIGH (the tail) closes it (_out_of_spec): otherwise the
# record cannot tell the frame from one whose last pulse was stretched into a terminator.
CONFIG_GAP_MAX_MS = CONFIG_FIELD_GAP_MS + CONFIG_PULSE_TOLERANCE_MS
# A LOW wider than CONFIG_PULSE_MAX_MS but narrower than this, with config traffic after it (a
# HIGH no longer than CONFIG_GAP_MAX_MS, then another LOW narrower than this), is a stretched
# config pulse, not a terminator: the box's own terminator, whatever its width, is followed by
# the lead of the next frame or by the armed LOW and a dose, never by a gap. Such a pulse
# keeps the frame in one piece, so the decoder can say the frame is unreadable instead of
# reading its two halves as two frames, or the second half as noise.
# STEP 9t: a number of its own. It was CONFIG_TERMINATOR_MS less the tolerance, 97.5 ms, and stays
# there now that the terminator is 50 ms: what tells the two apart is the HIGH that follows, and a
# pulse a late tick stretched to 50-97 ms must still be kept in its frame.
CONFIG_STRETCHED_PULSE_MAX_MS = 97.5

# THE MINIMUM DOSE WIDTH (Task 9e item 1, Task 9b review 1 P-2). While the box is
# disarmed the witness mux shows the supervisor's push-pull CFG_PULSE, so a wrong
# supervisor can put any HIGH it likes on a LOW line, and before this a 20 ms one
# counted 50 uL. A HIGH shorter than JuicerConfig.min_dose_ms is now not a Dose. The
# number is the encoder path's own lower bound, not a tolerance. It comes from three
# facts of hardware/gen/gen_juicer_sequencer.py, cited by function and net because the
# generator's line numbers move:
#   RISE (_place_witness). DOSE_PULSE's flip-flop is set only through its ~SD,
#     MOVED_N. MOVED is clocked by ENC_DIFF, the dose's first quadrature transition, and
#     set through its own ~SD by IDX_FRESH = NOT WD_HI_Q3, which falls at v = 96. That
#     forces the line HIGH even if the rotor never moves. v is 0 at a HOMED dose's start,
#     because IDX_TICK_N still holds the watchdog's ~PL. The STEP edge that releases it
#     may or may not be counted (the docstring's +-1 step of reload slop). So the line
#     has risen by the dose's 97th commanded step edge at the latest.
#   FALL (_place_witness, _place_control_logic, _place_down_counter). On a line armed
#     from the dose's start to its fall, DOSE_PULSE is reset only through
#     DOSE_PULSE_RESET_N = NAND4(DA_N, IDX_FRESH_SYNC, STALL_N, HOMED_OR_PARK). Its
#     other clear, the single POR_N clock edge with D = GND, acts only during POR, when
#     RUN_PERMIT and so ARM are LOW and the mux shows CFG_PULSE. DA_N = NOT DOSE_ACTIVE.
#     DOSE_ACTIVE is reset by DOSE_DONE_CLK, the down counter's last ~BO, which goes LOW
#     when the count is 0 and GATED_STEP is LOW: the falling edge of the dose's 200N-th
#     step. The fall's other terms only make it later: an honoured crossing (v >= 192
#     since the last) within the last 96 steps, through a two-stage synchroniser.
#   PERIOD (_place_step_clock). STEP_CLK is an 11.0592 MHz crystal (OSC_IN/OSC_OUT) divided
#     by 2^14 in the 74HC4060, 675 Hz (Step 9n; 4.096 MHz / 2^12 = 1 kHz until then). A
#     revolution is 200 commanded steps (spec 4.2), so 296.296 ms: BOARD_REVOLUTION_PERIOD_MS.
# From edge 97 to the falling edge of step 200N is (200N - 96.5) step periods. This
# assumes the down counter and the watchdog see the same commanded edges. They do on a
# line armed throughout. A runt first step, when DOSE_ACTIVE rises inside a STEP_CLK HIGH
# half, is held out of the down counter by PRESET_LOAD_N, so it only widens the pulse. An
# ARM edge re-asserted mid-dose could feed one counter a runt the other misses, at worst
# half a step under the minimum. That case is refused, never counted. So every HIGH the
# encoder path can certify lasts at least 200N - 96.5 steps, whatever the rotor did. The
# extreme is a rotor that sits still until v = 96. On a board without Task 9d Step 8g's
# fix, its families b and c reach it one revolution short; with the fix they are refused,
# and the extreme is the full delivery that tests/test_witness_min_width.py pins
# (200N - 95 in the model). Rounded
# down to a whole step, the minimum is (200N - 97) steps: 152.6, 448.9, 745.2 and 1041.5 ms at
# N = 1-4, i.e. N x period x (1 - 0.485/N). The half step this leaves is the slack for
# recording jitter and crystal error. A rotor in step rises within a step of the dose's
# start, so its HIGH sits about 96 steps above the minimum.
# The 192-step crossing floor gives a weaker bound here, not a stronger one: it spaces
# the honoured crossings, but the rise can trail the dose's start by up to 96 steps.
# THE PERIOD IS CAPPED AT THE BOARD'S (Task 9e item 1 review 1, I-2). The snapshot's
# revolution_period_ms can be wrong, and the published one is rounded up on purpose (below).
# A minimum scaled by a period that is too long refuses healthy doses: on the 1 kHz design a
# 300 ms snapshot would have refused every one at N = 2-4. So min_dose_ms uses
# min(snapshot, BOARD_REVOLUTION_PERIOD_MS).
# The cost: a future board with a slower step clock would get a smaller minimum than its
# own bound allows. That refuses fewer forgeries, but it never refuses a dose.
# The bound is about the encoder path only. A supervisor HIGH at least this long, from
# a LOW baseline and shorter than T_fault, still decodes as a Dose. Here "HIGH" means the
# decoder's merged run: two short HIGHs split by a short LOW glitch are bridged into one.
# THE FRAME'S OWN TAIL WAS SUCH A HIGH (fix round 4, re-review 1 NB-3), and the record-start
# rule left a premise: each config pulse recorded at 35 ms or less. config_frame's 400 ms
# tail, from the last pulse to the terminator, was kept from counting only by that pulse
# staying under CONFIG_PULSE_MAX_MS. Recorded at 35.5 ms, the tail decoded as a Dose (100 uL
# at 2 revolutions and 1 kHz). OPTION (A) IS ADOPTED (plan 2026-11-07 Task 7): the tail is at
# least the largest legal T_fault (CONFIG_GENERATION_TAIL_MIN_MS; the box emits 1450 ms), so
# it is a Fault on its own however wide the pulse before it, and the volume premise is gone.
# That needs the tail to keep its width when the pulse before it is widened. A recorder's
# widening does; a supervisor stall did not, until Task 7 fix round 1: every edge was timed
# from the frame's start, so a stall that lengthened the last pulse by d shortened the tail
# by d, and under DEC_MAX a 51 ms stall forged 200 uL (review 1, I-1). Since ruling F-R10
# each segment is timed from the tick that ended the one before it
# (supervisor.FramePlayer), so a stall lengthens the frame and never shortens the tail. A
# frame with any out-of-spec pulse or gap is AnnouncementUnreadable (Jake). One widened
# pulse or gap never makes the decoder announce a wrong configuration; two can only when one
# of them is widened by more than the longest gap between ticks Task 13 allows (103 ms),
# which no late tick does (task-7-report.md, fix round 1's hunt).
#
# THE ONE SOURCE OF WHAT A READER USES (Step 9n). The next five constants are the board's clock and
# the one period that is published. tests/test_step_clock.py derives them again from the
# committed sheets and reads them back out of the documents that quote them.
#   BOARD_REVOLUTION_PERIOD_MS is exact, 296.296 ms, and is only ever a LOWER bound.
#   NOMINAL_REVOLUTION_PERIOD_MS is what a snapshot carries and what is published: 300 ms, so
#     T_fault = 300 N + 200 = 500, 800, 1100, 1400 ms at N = 1-4. It is rounded UP, so a
#     reader never calls a healthy dose a fault; the cost is 3.7 ms a revolution on the time
#     to call a real one. No reader should use 296.3 or 496.3.
STEPS_PER_REVOLUTION = 200
DOSE_SHORTFALL_STEPS = 97     # a certified HIGH is at most 96.5 steps short of 200N
STEP_CLOCK_HZ = 675.0         # _place_step_clock: 11.0592 MHz / 2^14
DOSE_GAP_STEPS = 34           # _place_rate_limit_counter: 33.5-34.5 periods, 49.6-51.1 ms
BOARD_REVOLUTION_PERIOD_MS = STEPS_PER_REVOLUTION * 1000.0 / STEP_CLOCK_HZ
NOMINAL_REVOLUTION_PERIOD_MS = 300.0


@dataclass(frozen=True)
class JuicerConfig:
    revolutions_per_dose: int
    revolution_period_ms: float
    ul_per_dose: float
    air_sensor_fitted: bool
    float_switch_fitted: bool

    @property
    def nominal_dose_ms(self) -> float:
        return self.revolutions_per_dose * self.revolution_period_ms

    @property
    def t_fault_ms(self) -> float:
        return self.nominal_dose_ms + FAULT_MARGIN_MS

    @property
    def step_ms(self) -> float:
        return self.revolution_period_ms / STEPS_PER_REVOLUTION

    @property
    def min_dose_ms(self) -> float:
        """The shortest HIGH the encoder path can certify as a dose of this many
        revolutions. See DOSE_SHORTFALL_STEPS for the derivation. The step period is the
        snapshot's or the board's, whichever is shorter, so a snapshot period that is too
        long cannot refuse a healthy dose. t_fault_ms is unaffected and still uses the
        snapshot's."""
        period = min(self.revolution_period_ms, BOARD_REVOLUTION_PERIOD_MS)
        return ((STEPS_PER_REVOLUTION * self.revolutions_per_dose - DOSE_SHORTFALL_STEPS)
                * period / STEPS_PER_REVOLUTION)


@dataclass(frozen=True)
class Transition:
    t_ms: float
    level: int          # the level the line takes AT t_ms


@dataclass(frozen=True)
class Dose:
    """A HIGH interval whose rising edge was observed and whose duration classifies it as
    a dose: shorter than t_fault_ms and, when its completion was observed, at least
    min_dose_ms.

    onset_ms is always an observed rising edge. Before Task 9e item 1 fix round 1 it was
    None when the recording began with the line already HIGH (Task 3's I5), and that
    Dose counted. Such a HIGH is now a PartialAtRecordStart and never counts.

    completion_ms is None when record_end_ms was reached before a falling edge
    was observed: the onset is solid evidence, but there is no confirmed
    completion, and volume_ul() must not count it as delivered.
    """
    onset_ms: float
    completion_ms: float | None

    @property
    def duration_ms(self) -> float | None:
        if self.onset_ms is None or self.completion_ms is None:
            return None
        return self.completion_ms - self.onset_ms


@dataclass(frozen=True)
class Fault:
    start_ms: float
    end_ms: float | None        # None: still faulted at the end of the record


@dataclass(frozen=True)
class ShortHigh:
    """A completed HIGH interval shorter than min_dose_ms. It is not a Dose and
    volume_ul() never counts it (Task 9e item 1).

    No HIGH the encoder path certifies is this short (see DOSE_SHORTFALL_STEPS), so
    one with both edges observed did not come from a certified dose. It is evidence of
    a fault on the disarmed path: the supervisor's CFG_PULSE, which the witness mux
    shows while ARM is LOW, or the wiring between them. It is kept as its own event,
    not folded into Fault, because it says something Fault does not. A Fault is a state
    the box reports: disarmed, inhibited, unpowered, or a dose that did not complete. A
    ShortHigh is a pulse the box's dose logic could not have made.

    Both edges are always observed, and it is one continuous HIGH. A HIGH the record
    begins inside is a PartialAtRecordStart, and one bridged across a short LOW is a
    BridgedHigh, whatever their width.
    """
    start_ms: float
    end_ms: float


@dataclass(frozen=True)
class PartialAtRecordStart:
    """The record began with the line already HIGH, and the HIGH ended in less than
    t_fault_ms of record, or had not ended by record_end_ms. volume_ul() never counts it
    (Task 9e item 1 fix round 1, review 1 I-1, Jake's decision).

    Its rising edge happened before recording started, so the record cannot say what it
    was. It may be the tail of a real dose. It may equally be the tail of something that
    was never a dose: config_frame's lead, a fault-length HIGH, or a supervisor HIGH.
    Review 1 counted 50-200 uL from a correctly formed frame recorded from inside its
    lead, with a behaving supervisor. A HIGH the record begins inside that lasts t_fault_ms
    or longer is still a Fault, because the record shows it lasted that long.

    seen_from_ms is transitions[0].t_ms, when recording began, not a rising edge.
    end_ms is the observed falling edge, or None if the line was still HIGH at
    record_end_ms.

    THE COST: at most one HIGH RUN per record goes uncounted, the one in flight when
    recording started. Only the record's first HIGH run can lack an observed rising
    edge. That run is usually one dose, but it can hold a second. A dose whose pulse
    falls late, a lagging rotor's settle, leaves under 35 ms of LOW before the next
    queued dose, and the two are bridged into the one run (fix round 4, re-review 1 NB-2:
    a record 100-150 ms into such a dose loses both).
    """
    seen_from_ms: float
    end_ms: float | None


@dataclass(frozen=True)
class HighBeforeBaseline:
    """A HIGH run, rising edge observed and shorter than t_fault_ms, that starts before
    the record's first LOW longer than CONFIG_PULSE_MAX_MS. volume_ul() never counts it
    (Task 9e item 1 fix round 3, ruling R-L36).

    That first long LOW is the first point at which the armed baseline is visible. Until
    the record has shown one, it cannot tell a LOW it began inside from a config pulse,
    nor the HIGH after that LOW from the frame that pulse belongs to. The case this closes
    is a correct config frame recorded from inside its last config pulse. The HIGH after
    it is the frame's 400 ms tail, one continuous HIGH with an observed rise, ending at
    the terminator, and at fix round 2 it counted 50-100 uL. The rule holds whatever the
    supervisor emits, so it covers the class, not only that frame.

    It is the record-start rule's sibling of PartialAtRecordStart. That event is the
    case where the rise was not seen at all, and this one the case where it was but its
    context was not. A HIGH before the baseline that reaches t_fault_ms is still a Fault.

    THE COST: at most one HIGH RUN per record that would otherwise have counted. Only
    one HIGH run can start before the first long LOW, because a short LOW after it is
    bridged into it. On the board it holds a real dose only if the record started within
    the last 35 ms of the armed-idle LOW before that dose. It can hold a second dose too,
    when a late fall leaves 35 ms or less of LOW before the next (see
    PartialAtRecordStart), though two healthy doses bridged that way already reach
    t_fault_ms and are a Fault. That is the same class Jake accepted for the record-start
    rule.

    end_ms is None if the run was still HIGH at record_end_ms. bridged_lows is how many
    short LOWs the run was bridged across, 0 for a continuous HIGH.
    """
    start_ms: float
    end_ms: float | None
    bridged_lows: int


@dataclass(frozen=True)
class BridgedHigh:
    """A HIGH run, rising edge observed and shorter than t_fault_ms, that decode() had
    to bridge across one or more short LOWs (at most CONFIG_PULSE_MAX_MS, anchoring no
    config frame: Task 3's C2). It is never a Dose, and volume_ul() never counts it (Task
    9e item 1 fix round 2, ruling R-L34). A bridged run that reaches t_fault_ms is still a
    Fault, exactly as before: C2's merge is unchanged for faults.

    WHY. A real dose is one continuous hardware HIGH. In _place_witness(), MOVED stays set
    from the dose's first transition until DOSE_ACTIVE falls, and it holds DOSE_PULSE's
    ~SD the whole time, so the flip-flop cannot go LOW mid-dose. It falls once, after
    DOSE_ACTIVE, and it cannot rise again until the next dose. Through the mux, while ARM
    is HIGH, that is the line. Every committed simulation agrees: 2225 dose windows in
    tests/test_witness_logic.py and tests/test_timed_model.py, all eleven models, 520 of
    them certified, every one a single HIGH (measured at fix round 2 with an uncommitted
    probe). A run with a LOW inside it did not come from one certified dose. The case it
    closed at fix round 2 was a correct config frame recorded from inside its pulses. The
    cut preamble anchors nothing, and the rest of the frame bridged into one dose-length
    HIGH with an observed rise, which counted 50-200 uL at fix round 1. Since fix round 3
    that run comes before the record's first long LOW, so it is a HighBeforeBaseline,
    which comes first in the precedence. BridgedHigh still refuses a bridged run after
    the baseline: review 1's two 90 ms HIGHs split by a 20 ms LOW, for example.

    THE COST, in the refuse direction only. Three kinds of real dose are refused:
      * A real dose with a recording glitch inside it (a LOW of at most 35 ms).
      * A DOSE QUEUED BEHIND A GATE CLOSURE (records made before Step 9t, which empties the
        queue at every closure; fix round 4, re-review 1 NB-1, kept by ruling
        R-L37). A PRIME/PURGE tap, its park, or N-2's arming into a closed gate holds ARM
        LOW, and the mux shows the supervisor's CFG_PULSE HIGH. A request queued
        meanwhile starts its dose the moment ARM returns, and both simulators put its rise
        0.094 steps later. So the line is CFG HIGH, a LOW of 0.1-1 ms, then a certified
        dose. If the recorder resolves that LOW and the merged run is under t_fault_ms,
        it is a BridgedHigh, where round 0 counted one dose. Requests during a PRIME are
        rare.
      * Two real doses that the decoder bridges into one run under t_fault_ms.
    The witness's LOW between doses is the rate limiter's
    50 ms from DOSE_ACTIVE's fall, less however late DOSE_PULSE falls. Only a fall more
    than about 15 ms late brings it under 35 ms, and two healthy doses bridged that way
    already reach t_fault_ms and were already a Fault. A pair stays under t_fault_ms only
    at N = 1, and only when the first pulse rose more than about 48 steps after its dose
    began, which a rotor in step does not do. This matches Jake's record-start decision:
    don't count it, report it separately.

    end_ms is None if the run was still HIGH at record_end_ms. bridged_lows is how many
    short LOWs were bridged.
    """
    start_ms: float
    end_ms: float | None
    bridged_lows: int


@dataclass(frozen=True)
class ConfigAnnouncement:
    t_ms: float
    revolutions_per_dose: int
    air_sensor_fitted: bool
    float_switch_fitted: bool
    # The fourth field, since plan 2026-11-07 Task 7: the firmware's policy generation, 0-7,
    # 0 an untagged development build. None for a three-field frame, a record made before it.
    policy_generation: int | None = None


@dataclass(frozen=True)
class AnnouncementUnreadable:
    """A preamble-anchored, terminated frame of a legal field count with a pulse or a gap
    outside its specified width by more than CONFIG_PULSE_TOLERANCE_MS (Jake, 2026-11-07,
    plan 2026-11-07 Task 7). decode() takes NO configuration from it, and volume_ul() never
    counts it. `reason` says which width was out of spec.

    Its span is config traffic, so, like a rejected attempt, it is consumed and forces the
    HIGH run before it (the lead) to a Fault that ends at the terminator: the box was disarmed
    for all of it. That Fault comes first in the event list, then this event.

    Out of spec includes five things that are not a single width. A frame whose preamble
    follows a HIGH, its start observed, shorter than CONFIG_GENERATION_TAIL_MIN_MS: every
    frame's lead is longer, so it is the rest of a frame (Task 7 fix round 1). A frame whose
    last field is not closed by a HIGH longer than CONFIG_GAP_MAX_MS: its last pulse may have
    been stretched into what looks like a terminator. A three-field frame with a tail of at least
    CONFIG_GENERATION_TAIL_MIN_MS, after any HIGH: no box emits one, and it is the shape of
    the last three fields of a 3-revolution frame (Task 7 review 1, C-1). A three-field frame
    with a tail under CONFIG_OLD_TAIL_MIN_MS: it may be a generation-0 frame whose one
    generation pulse was recorded as a terminator (review 1, I-2). And a four-field frame
    whose tail is shorter than CONFIG_GENERATION_TAIL_MIN_MS.

    end_ms is the terminator's start."""
    start_ms: float
    end_ms: float | None
    reason: str


@dataclass(frozen=True)
class _Interval:
    level: int
    start: float
    end: float
    observed_end: bool     # False: `end` is record_end_ms, not an observed transition
    observed_start: bool   # False: `start` is merely the recording's own start time --
                            # i.e. this is transitions[0] and its level was never entered
                            # by a witnessed edge, only found already in that state.


def _validate(transitions: Sequence[Transition]) -> None:
    """Reject a malformed transition sequence instead of silently normalising it.

    This is a welfare-relevant decode: a traceback beats a plausible wrong number.
    Transitions must be strictly time-ordered with strictly alternating levels.
    """
    for i in range(1, len(transitions)):
        prev, cur = transitions[i - 1], transitions[i]
        if cur.t_ms <= prev.t_ms:
            raise ValueError(
                f"transition {i} (t_ms={cur.t_ms}) does not strictly follow "
                f"transition {i - 1} (t_ms={prev.t_ms}): timestamps must strictly increase"
            )
        if cur.level == prev.level:
            raise ValueError(
                f"transition {i} (t_ms={cur.t_ms}) repeats level {cur.level} of "
                f"transition {i - 1}: levels must strictly alternate"
            )


def _intervals(transitions: Sequence[Transition], record_end_ms: float) -> list[_Interval]:
    n = len(transitions)
    out = []
    for i, tr in enumerate(transitions):
        observed_end = i + 1 < n
        end = transitions[i + 1].t_ms if observed_end else record_end_ms
        out.append(_Interval(tr.level, tr.t_ms, end, observed_end, observed_start=i != 0))
    return out


def _pulse_like(iv: list[_Interval], width: list[float], is_short_low: list[bool]) -> list[bool]:
    """Every LOW the frame scan may count as a config pulse: a short LOW (is_short_low), or a
    stretched one (plan 2026-11-07 Task 7). A stretched pulse is a LOW wider than
    CONFIG_PULSE_MAX_MS and narrower than CONFIG_STRETCHED_PULSE_MAX_MS that has config
    traffic after it: a HIGH no longer than CONFIG_GAP_MAX_MS, then a LOW narrower than
    CONFIG_STRETCHED_PULSE_MAX_MS. A terminator never does: the box follows it with a lead or
    with the armed LOW and a dose, both longer. Counting it keeps a frame with a stretched
    pulse in one piece; the frame is then AnnouncementUnreadable, never two frames or a frame
    and noise. A stretched pulse with no traffic after it, a frame's last, ends the scan as a
    terminator would, and the field it leaves unclosed makes the frame unreadable."""
    out = list(is_short_low)
    for k in range(1, len(iv) - 2):
        if (iv[k].level == 0 and not is_short_low[k]
                and width[k] < CONFIG_STRETCHED_PULSE_MAX_MS
                and width[k + 1] <= CONFIG_GAP_MAX_MS
                and (is_short_low[k + 2] or width[k + 2] < CONFIG_STRETCHED_PULSE_MAX_MS)):
            out[k] = True
    return out


def _out_of_spec(iv: list[_Interval], width: list[float], start_idx: int, fields: list[int],
                 lows: list[int], intra: list[int], closers: list[int],
                 ended_mid_field: bool) -> str | None:
    """Why a preamble-anchored, terminated frame of a legal field count breaks Jake's rule,
    or None if every pulse and gap is within CONFIG_PULSE_TOLERANCE_MS of its width."""
    tol = CONFIG_PULSE_TOLERANCE_MS
    for n_pulse, k in enumerate(lows, 1):
        if abs(width[k] - CONFIG_PULSE_MS) > tol:
            return (f"config pulse {n_pulse} lasts {width[k]:g} ms, outside "
                    f"{CONFIG_PULSE_MS:g} +/- {tol:g} ms")
    for k in intra:
        if abs(width[k] - CONFIG_INTRA_FIELD_GAP_MS) > tol:
            return (f"a gap inside a field lasts {width[k]:g} ms, outside "
                    f"{CONFIG_INTRA_FIELD_GAP_MS:g} +/- {tol:g} ms")
    field_gaps = closers if ended_mid_field else closers[:-1]
    for k in field_gaps:
        if abs(width[k] - CONFIG_FIELD_GAP_MS) > tol:
            return (f"a gap between fields lasts {width[k]:g} ms, outside "
                    f"{CONFIG_FIELD_GAP_MS:g} +/- {tol:g} ms")
    if ended_mid_field:
        return "the frame ends inside a field: no tail closes its last field"
    tail = width[closers[-1]]
    if tail <= CONFIG_GAP_MAX_MS:
        return (f"the last field is closed by a {tail:g} ms HIGH, no longer than a field gap "
                f"({CONFIG_GAP_MAX_MS:g} ms), not by a tail")
    if len(fields) == 4 and tail < CONFIG_GENERATION_TAIL_MIN_MS:
        return (f"the tail lasts {tail:g} ms, under the {CONFIG_GENERATION_TAIL_MIN_MS:g} ms a "
                f"four-field frame's tail must last")
    # A THREE-FIELD FRAME'S TAIL (Task 7 review 1, I-2). A generation-0 frame has one
    # generation pulse. Recorded wider than CONFIG_PULSE_MAX_MS it ends the scan, and the
    # field gap before it, if it was recorded over CONFIG_GAP_MAX_MS, closes [3, revolutions,
    # flags + 1] as a three-field frame: the right configuration with generation None, which
    # is wrong. The same happens when a generation pulse that is not the last is widened past
    # CONFIG_STRETCHED_PULSE_MAX_MS, and when an intra-field gap closes a cut field. A box
    # before Task 7 emitted a 400 ms tail, so a three-field frame's tail must last at least
    # CONFIG_OLD_TAIL_MIN_MS. Review 1 proposed 200 ms; since re-anchoring a late tick
    # lengthens a gap by up to the longest gap between ticks, and Task 13 bounds that at
    # 103 ms, a field gap reaches 203 ms. 300 ms leaves the old 400 ms tail 25 % of margin
    # and puts the hazard out of reach of one late tick per gap.
    if len(fields) == 3 and tail < CONFIG_OLD_TAIL_MIN_MS:
        return (f"three fields with a {tail:g} ms tail, under the {CONFIG_OLD_TAIL_MIN_MS:g} ms "
                f"a three-field frame's tail must last: the last field may be a generation "
                f"field whose one pulse was recorded as a terminator")
    # THE LEAD (Task 7 fix round 1, found by its pairs hunt). Every frame a box emits starts
    # after a HIGH of at least CONFIG_GENERATION_TAIL_MIN_MS: config_frame's lead is 1450 ms,
    # and the HIGH before a re-announcement only runs longer. A preamble after a shorter HIGH
    # whose start the record saw is therefore not a frame's start. It is the rest of a frame
    # whose first part a LOW wider than CONFIG_STRETCHED_PULSE_MAX_MS cut off (a late tick
    # in a config pulse, since re-anchoring), split into four fields by a gap a second late
    # tick widened to a field gap's width. Read as a frame, it announced a wrong
    # configuration, and with a third late tick widening the field gap before it past
    # min_dose_ms, that gap was a Dose: 50 uL from a 3-revolution frame whose third preamble
    # pulse ended 16 ms late, the gap after it 3 ms late and an intra-field gap of the
    # generation field 80 ms late. A HIGH the record starts inside is exempt: a record that
    # starts in a frame's lead sees any part of it, and the frame after it is the frame.
    lead = start_idx - 1
    if lead >= 0 and iv[lead].observed_start and width[lead] < CONFIG_GENERATION_TAIL_MIN_MS:
        return (f"the HIGH before the preamble lasts {width[lead]:g} ms, shorter than any "
                f"frame's lead ({CONFIG_GENERATION_TAIL_MIN_MS:g} ms or more): the fields "
                f"after it are the rest of a frame, not a frame")
    # THE REST OF A FRAME (Task 7 review 1, C-1). A three-field frame with a tail of at least
    # CONFIG_GENERATION_TAIL_MIN_MS is never a frame a box emits: a frame from before Task 7
    # has a 400 ms tail, and one since has four fields. It is the shape of the last three
    # fields of a 3-revolution frame ([3, flags + 1, generation + 1] and the tail) whose
    # revolutions field was read as the preamble: the record started inside the real
    # preamble or the field gap after it, or a preamble pulse wider than CONFIG_PULSE_MAX_MS
    # ended the scan before it. Read as a frame, it announced (flags + 1, generation, None)
    # and, by consuming the frame's second half, left the field gap before it a lone HIGH,
    # a Dose (50 uL from a 103 ms gap under a 1-revolution decoder). 96af61c refused the
    # shape only after a HIGH of at most CONFIG_GAP_MAX_MS; it is now refused after any.
    if len(fields) == 3 and tail >= CONFIG_GENERATION_TAIL_MIN_MS:
        return (f"three fields with a {tail:g} ms tail: the last three fields of a "
                f"four-field frame, not a frame (a three-field frame's tail is "
                f"{CONFIG_OLD_TAIL_MS:g} ms)")
    return None


def _config_frames(
    iv: list[_Interval], is_short_low: list[bool]
) -> tuple[list[bool], dict[int, ConfigAnnouncement | Fault], dict[int, int],
           dict[int, AnnouncementUnreadable]]:
    """Validate candidate config frames looked ahead from each short LOW interval.

    A frame is valid only if it is anchored by an exact 3-pulse preamble field
    AND terminated by an *observed* LOW: a LOW interval that is not itself
    is_short_low (spec 2.2.1, amended 2026-09-12, fix round 1c). The scan below
    consumes short-low pulses and HIGH gaps exactly as before to build up
    `fields`; it stops the moment it reaches an interval that is neither --
    which, since every interval is either HIGH, a short LOW, or a long LOW, can
    only be a long (terminating) LOW. Reaching one mid-scan (`j < n`) means the
    frame closed there; running out of transitions first (`j == n`) without
    ever seeing one means it didn't.

    Fix round 2: an attempt is config traffic -- consumed either way, never
    noise for decode()'s bridging loop -- as soon as it is *preamble-anchored*
    (`fields[0] == 3`), whether or not everything after the preamble validates.
    Previously only a *fully validated* attempt's span was consumed; a
    rejected one (even a preamble-anchored one) left every pulse unconsumed,
    and the bridging loop (which skips unconsumed is_short_low pulses as noise,
    per C2) would bridge straight through it, merging an aborted announcement
    into the surrounding HIGH run and reporting the whole thing as a
    completed, delivered Dose. An attempt that never matches the preamble at
    all (`fields[0] != 3`, e.g. a single stray glitch) is genuinely not config
    traffic and is left exactly as unconsumed noise, for the bridging loop to
    treat as before -- that is what C2 depends on and this round must not
    disturb.

    A fully validated attempt is keyed (by its starting index) to its
    ConfigAnnouncement, exactly as before. A preamble-anchored but otherwise
    rejected one -- too few fields, or no terminator ever observed -- is keyed
    to a Fault instead: config frames are only ever emitted while disarmed
    (spec 2.2.1), and disarmed *is* the fault state (spec 2.2), so a span
    containing an aborted announcement genuinely was one. That Fault ends at
    the terminator's own start when one was observed (the line is ARMED from
    there, not faulted -- LOW means idle, not fault), else None (still
    unresolved at record_end_ms). Its exclusive end index is returned
    separately (`fault_span_end`), so decode()'s bridging loop -- reaching this
    attempt from a still-open HIGH run before it, e.g. one that began before
    recording started -- can absorb the whole rejected span into that run
    (forcing it to Fault) rather than stopping at its edge, exactly as it
    absorbs plain noise.

    Task 9e item 1 fix round 2 (ruling R-L34) leaves all of this as it is, and changes
    only what the bridging loop calls a merged run that stays under T_fault. Such a run
    is a BridgedHigh, never a Dose. So an unanchored attempt, such as a frame whose
    preamble the record cut off, can no longer decode as a delivered dose either.

    PLAN 2026-11-07 TASK 7 changes four things:
      * THE FIELD-COUNT RULE. A terminated, anchored attempt decodes only with exactly 3
        fields (a record made before Task 7: policy_generation None) or exactly 4, the 4th
        of 1 to CONFIG_GENERATION_FIELD_MAX_PULSES pulses (policy_generation = fields[3] -
        1). Any other is rejected, a Fault. Until Task 7 fields past the third were
        ignored, and a reset mid-frame, which leaves a cut frame followed across one HIGH
        by the post-reset frame, merged into a confident wrong announcement (plan reading
        R2). Every such merge has at least 5 fields. The cost: the post-reset announcement
        merged that way is lost.
      * JAKE'S OUT-OF-SPEC RULE (_out_of_spec). An attempt that passes the field-count rule
        but has a pulse or gap outside its width is keyed to a Fault exactly as a rejected
        one is, and also to an AnnouncementUnreadable (the fourth dict), which decode()
        reports after that Fault. The field-count rule is checked first, so a merge is a
        Fault alone.
      * STRETCHED PULSES (_pulse_like). The scan counts a LOW of up to
        CONFIG_STRETCHED_PULSE_MAX_MS with config traffic after it as a pulse, so a frame
        with one stays one attempt. An attempt that starts at such a LOW and is not anchored
        is dropped without skipping past its span, so every short LOW after it is tried as
        before.
      * The width checks need a lead of at least CONFIG_GENERATION_TAIL_MIN_MS before the
        preamble (unless the record starts inside it), the last field closed by a tail
        longer than any gap inside a frame, and a three-field frame's tail from
        CONFIG_OLD_TAIL_MIN_MS to under
        CONFIG_GENERATION_TAIL_MIN_MS (shorter, it may be a four-field frame that lost its
        generation pulse; longer, the rest of a four-field frame; see _out_of_spec). None
        was checked before, and a frame any box emits passes them all.
    """
    n = len(iv)
    width = [x.end - x.start for x in iv]
    pulse = _pulse_like(iv, width, is_short_low)
    consumed = [False] * n
    outcomes: dict[int, ConfigAnnouncement | Fault] = {}
    fault_span_end: dict[int, int] = {}
    unreadable: dict[int, AnnouncementUnreadable] = {}
    i = 0
    while i < n:
        if not pulse[i] or consumed[i]:
            i += 1
            continue
        start_idx = i
        j, pulses, fields = i, 0, []
        lows: list[int] = []      # every pulse
        intra: list[int] = []     # every HIGH inside a field
        closers: list[int] = []   # every HIGH that closed a field: field gaps, then the tail
        while j < n and (pulse[j] or iv[j].level == 1):
            if iv[j].level == 0:
                pulses += 1
                lows.append(j)
            elif width[j] > CONFIG_INTRA_FIELD_GAP_MAX_MS:
                fields.append(pulses)
                pulses = 0
                closers.append(j)
            else:
                intra.append(j)
            j += 1
        # A field still open when the scan stopped: the interval before the stop was a HIGH
        # of at most CONFIG_INTRA_FIELD_GAP_MAX_MS (it cannot be a LOW: levels alternate).
        ended_mid_field = pulses > 0
        if pulses:
            fields.append(pulses)
        # The loop above can only stop with j < n by reaching an interval that
        # is neither a pulse nor HIGH -- i.e. a LOW longer than CONFIG_PULSE_MAX_MS
        # that is not a stretched pulse: the terminator. j == n means it ran out of
        # transitions first, with no terminator ever observed. fields always
        # has at least one entry here: start_idx itself is a pulse, so
        # `pulses` is already >= 1 before the loop can exit.
        frame_closed = j < n
        terminator_start = iv[j].start if frame_closed else None
        if frame_closed:
            j += 1  # the terminator itself belongs to this frame
        preamble_anchored = fields[0] == 3
        if not preamble_anchored:
            # Never matched the preamble at all -- not config traffic, just
            # noise. Leave it unconsumed for decode()'s bridging loop, as before.
            # An attempt from a stretched pulse is dropped without skipping its span.
            i = j if is_short_low[start_idx] else start_idx + 1
            continue
        legal_count = (len(fields) == 3 or (
            len(fields) == 4 and fields[3] <= CONFIG_GENERATION_FIELD_MAX_PULSES))
        if frame_closed and legal_count:
            reason = _out_of_spec(iv, width, start_idx, fields, lows, intra, closers,
                                  ended_mid_field)
            if reason is None:
                # I6: fields[2] == 0 would make flags == -1, and Python's infinite-
                # precision negative-int bitwise AND then reports BOTH capability
                # flags as fitted (-1 & 0b01 == 1, -1 & 0b10 == 2 -- both truthy).
                # This is unreachable, not merely unlikely: every field after the
                # first is only ever appended (above) immediately after resetting
                # `pulses`, and the sole way to reach the NEXT `fields.append` is to
                # first cross a LOW interval -- which either increments `pulses` (if
                # it is a pulse) or, if it isn't, fails this loop's own while-condition
                # and exits *before* any further append. So a field can never be
                # appended with pulses still at 0. _validate()'s strict-alternation
                # guarantee is what makes "two consecutive HIGH intervals" (which
                # could otherwise close a field twice with nothing counted between)
                # impossible in `iv`. Assert rather than silently guard: if this ever
                # fires, an invariant this code depends on has broken elsewhere. The
                # same argument holds for the generation field, fields[3].
                assert min(fields) >= 1, f"unreachable: a field decoded with 0 pulses: {fields}"
                flags = fields[2] - 1
                outcomes[start_idx] = ConfigAnnouncement(
                    t_ms=iv[start_idx].start,
                    revolutions_per_dose=fields[1],
                    air_sensor_fitted=bool(flags & 0b01),
                    float_switch_fitted=bool(flags & 0b10),
                    policy_generation=fields[3] - 1 if len(fields) == 4 else None,
                )
                for k in range(start_idx, j):
                    consumed[k] = True
                i = j
                continue
            unreadable[start_idx] = AnnouncementUnreadable(
                start_ms=iv[start_idx].start, end_ms=terminator_start, reason=reason)
        # Preamble-anchored but otherwise rejected (no terminator, an illegal field count,
        # or out of spec): still config traffic, not noise (fix round 2) -- the box was
        # disarmed for this whole span, so it is a Fault, never a Dose, regardless of
        # duration.
        outcomes[start_idx] = Fault(
            start_ms=iv[start_idx].start,
            end_ms=terminator_start,
        )
        fault_span_end[start_idx] = j
        for k in range(start_idx, j):
            consumed[k] = True
        i = j
    return consumed, outcomes, fault_span_end, unreadable


def decode(
    transitions: Sequence[Transition],
    config: JuicerConfig,
    record_end_ms: float,
) -> list[Dose | Fault | ConfigAnnouncement | ShortHigh | PartialAtRecordStart
          | BridgedHigh | HighBeforeBaseline | AnnouncementUnreadable]:
    """Decode a witness line's transitions into doses, faults, config announcements,
    unreadable announcements, short HIGHs, bridged HIGHs and a partial HIGH at the record's
    start.

    A frame with a pulse or gap out of spec is an AnnouncementUnreadable, reported after the
    Fault its span forces, and never counted (plan 2026-11-07 Task 7; see _config_frames).

    A HIGH run the decoder had to bridge across a short LOW (Task 3's C2) is a Fault if
    it reaches t_fault_ms, as before, and otherwise a BridgedHigh, never a Dose (Task 9e
    item 1 fix round 2, R-L34). No HIGH before the record's first LOW longer than
    CONFIG_PULSE_MAX_MS is a Dose (fix round 3, R-L36). Precedence, for a run under
    t_fault_ms:
      1. its rising edge preceded the record: PartialAtRecordStart;
      2. it starts before that first long LOW: HighBeforeBaseline;
      3. it was bridged across a short LOW: BridgedHigh;
      4. it is narrower than min_dose_ms: ShortHigh;
      5. otherwise a Dose.
    1 and 2 are the record-start rule, siblings that say whether the rise was seen.

    `transitions` must be strictly time-ordered with strictly alternating levels;
    one that shares a timestamp with, or repeats the level of, its predecessor
    raises ValueError naming the offending index rather than being silently
    normalised (there is no lick detector -- this line is the only evidence a
    reward happened, so a traceback beats a plausible wrong number).

    A HIGH interval still open at record_end_ms has no confirmed completion:
    Dose.completion_ms and Fault.end_ms are None rather than record_end_ms.

    A completed HIGH interval shorter than config.min_dose_ms is a ShortHigh, never a
    Dose (Task 9e item 1). One still open at record_end_ms is not judged on width,
    since it may yet become a dose; it stays a Dose with completion_ms None, which
    volume_ul() already refuses to count. The minimum, like T_fault and ul_per_dose,
    comes from `config`, the session's snapshot, and not from any ConfigAnnouncement
    in the record. If the box runs more revolutions than the snapshot says, this rule
    changes nothing: T_fault decides those doses, as before. If it runs fewer, its doses
    fall below the minimum and decode as ShortHighs, where before they were counted at
    the snapshot's larger ul_per_dose. The snapshot's revolution period is capped at the
    board's own (BOARD_REVOLUTION_PERIOD_MS) for the minimum only, so a period that is
    too long, such as the published 300 ms on this 296.3 ms board, cannot refuse a
    healthy dose (review 1 I-2). A period that is too short makes the minimum smaller,
    which refuses fewer forgeries but never a dose. T_fault still uses the snapshot's
    period.

    Precondition: the recording is expected to begin with the line LOW (armed,
    idle) -- see design spec 2.2. If it instead begins with the line already
    HIGH, `transitions[0]`'s timestamp is only when recording started, not a
    witnessed rising edge: decode() has no way to know whether the line went
    HIGH before recording began. That initial span is a Fault if it lasted t_fault_ms
    or more, and otherwise a PartialAtRecordStart, which volume_ul() never counts
    (Task 9e item 1 fix round 1). Before that it was a Dose with onset_ms None, and it
    counted: a correct config_frame recorded from inside its lead then decoded as a
    delivered dose. At most one HIGH run per record, the one in flight when recording
    began, goes uncounted for it. It can hold a second dose behind a late fall (see
    PartialAtRecordStart).
    """
    _validate(transitions)
    iv = _intervals(transitions, record_end_ms)
    n = len(iv)

    # A LOW interval is a config-pulse CANDIDATE if it is short. Whether it is
    # really a config pulse is decided by _config_frames, not by width alone.
    is_short_low = [
        interval.level == 0 and (interval.end - interval.start) <= CONFIG_PULSE_MAX_MS and i != 0
        for i, interval in enumerate(iv)
    ]
    consumed, outcomes, fault_span_end, unreadable = _config_frames(iv, is_short_low)
    # Task 9e item 1 fix round 3 (ruling R-L36): the first LOW longer than
    # CONFIG_PULSE_MAX_MS is the first point at which the armed baseline is visible.
    # No HIGH run that starts before it is judged a Dose (HighBeforeBaseline). A LOW
    # at index 0 counts by its observed width, since its true width is at least that.
    baseline = next((j for j, interval in enumerate(iv) if interval.level == 0
                     and interval.end - interval.start > CONFIG_PULSE_MAX_MS), n)

    events: list[Dose | Fault | ConfigAnnouncement | ShortHigh | PartialAtRecordStart
                 | BridgedHigh | HighBeforeBaseline | AnnouncementUnreadable] = []
    i = 0
    while i < n:
        if consumed[i]:
            if i in outcomes:
                events.append(outcomes[i])
            if i in unreadable:
                events.append(unreadable[i])
            i += 1
            continue
        if iv[i].level == 0:
            # Baseline LOW, or a short LOW that never matched a preamble at
            # all: on its own it produces no event. That kind of short LOW is
            # bridged into the surrounding HIGH run below, when the HIGH
            # interval before it is processed.
            i += 1
            continue
        # A HIGH run. Bridge over anything that isn't real armed/idle context:
        # plain noise (a short LOW that never matched a preamble), or a
        # preamble-anchored attempt that did but was then rejected (fix round
        # 2) -- neither is a real gap, so neither may fragment what is
        # otherwise one continuous HIGH span. A rejected attempt also forces
        # the whole merged span to Fault: it was config traffic, not a dose,
        # for however much of the span it covers (I4 x C2 -- see task-3-report.md).
        # Task 9e item 1 fix round 2 (ruling R-L34) keeps the merge exactly as it
        # was for a FAULT and changes only the Dose classification: a run that
        # had to be bridged across one or more short LOWs is never a Dose. It is
        # a BridgedHigh, reported and not counted. A real dose is one continuous
        # hardware HIGH. The real doses this refuses are listed in BridgedHigh's
        # cost: one with a recording glitch inside it, one queued behind a gate
        # closure, and two bridged under T_fault.
        start, end, observed_end = iv[i].start, iv[i].end, iv[i].observed_end
        observed_start = iv[i].observed_start
        k = i
        forced_fault = False
        bridged_lows = 0
        absorbed_unreadable: list[AnnouncementUnreadable] = []
        while True:
            nxt = k + 1
            if (
                nxt + 1 < n
                and iv[nxt].level == 0
                and not consumed[nxt]
                and is_short_low[nxt]
                and iv[nxt + 1].level == 1
            ):
                k = nxt + 1
                end, observed_end = iv[k].end, iv[k].observed_end
                bridged_lows += 1
                continue
            if nxt in fault_span_end:
                rejected = outcomes[nxt]
                if nxt in unreadable:
                    absorbed_unreadable.append(unreadable[nxt])
                forced_fault = True
                k = fault_span_end[nxt] - 1
                if rejected.end_ms is not None:
                    end, observed_end = rejected.end_ms, True
                else:
                    observed_end = False
                continue
            break
        duration = end - start
        if forced_fault or duration >= config.t_fault_ms:
            events.append(Fault(start_ms=start, end_ms=end if observed_end else None))
        elif not observed_start:
            # Task 9e item 1 fix round 1: its rising edge preceded the record.
            events.append(PartialAtRecordStart(seen_from_ms=start,
                                               end_ms=end if observed_end else None))
        elif i < baseline:
            # Task 9e item 1 fix round 3 (R-L36): before the armed baseline is visible.
            events.append(HighBeforeBaseline(start_ms=start,
                                             end_ms=end if observed_end else None,
                                             bridged_lows=bridged_lows))
        elif bridged_lows:
            # Task 9e item 1 fix round 2 (R-L34): not one continuous HIGH.
            events.append(BridgedHigh(start_ms=start,
                                      end_ms=end if observed_end else None,
                                      bridged_lows=bridged_lows))
        elif observed_end and duration < config.min_dose_ms:
            # Task 9e item 1: shorter than any HIGH the encoder path certifies.
            events.append(ShortHigh(start_ms=start, end_ms=end))
        else:
            events.append(Dose(onset_ms=start, completion_ms=end if observed_end else None))
        events.extend(absorbed_unreadable)
        i = k + 1
    return events


def volume_ul(events, config: JuicerConfig) -> float:
    """Delivered volume is the count of Doses whose completion was observed, times
    ul_per_dose. Since Task 9e item 1 fix round 1 every Dose's rising edge was observed
    too, so this is the count of doses with BOTH edges observed. Until then it was not:
    an I5 Dose with onset_ms None counted (review 1 I-1). These never contribute:
      * a Dose whose completion was never observed (completion_ms is None);
      * a Fault, a HIGH that reached t_fault_ms;
      * a ShortHigh, a completed HIGH shorter than min_dose_ms;
      * a PartialAtRecordStart, a HIGH whose rising edge preceded the record;
      * a HighBeforeBaseline, a HIGH before the record's first LOW longer than
        CONFIG_PULSE_MAX_MS;
      * a BridgedHigh, a run bridged across a short LOW, so not one continuous HIGH;
      * an AnnouncementUnreadable, a frame with a pulse or gap out of spec (Task 7), or any
        other event that is not a Dose."""
    return sum(
        1 for e in events if isinstance(e, Dose) and e.completion_ms is not None
    ) * config.ul_per_dose
