/* firmware/platform/g030/main.c -- the STM32G030 image's start-up and pass (plan 2026-11-07
 * Task 13; Task 14 wires the pins and peripherals, Task 15 the counter log).
 *
 * No policy here. Every decision is the core's (firmware/core/, held to wl_xreward/supervisor.py);
 * this file calls wlj_init once, and each millisecond the core's two halves (ruling F-R24): the
 * policy half, wlj_tick_policy, before the write, and the report step, wlj_report_step, after
 * the kick. It moves levels between the pins and the core.
 *
 * START-UP ORDER: wlj_safe_outputs() first, then the clock, the time base, and the IWDG, and
 * only then the core. Before main() only the vendored Reset_Handler runs: the stack pointer,
 * SystemInit (which sets nothing unless USER_VECT_TAB_ADDRESS is defined, and it is not), the
 * .data copy and the .bss clear. It touches no clock and no pin, so every output is still the
 * analog input it was at reset, its net held at the safe level by its pull-down.
 *
 * ONE PASS: read, tick (the policy half), write, kick, report (the report step), persist (ruling
 * F-R13b; Task 14's pass order; ruling F-R24; Task 15).
 *   - The persist, one wlj_log_append of out.persist_revs, runs only on a pass whose tick set
 *     out.persist, and only after after_the_write has returned: after the write, the kick and
 *     the report step, outside every bounded part of the pass (firmware/tools/wcet.py bounds
 *     read + policy half and after_the_write, and cannot reach the log: its calls through
 *     wlj_flash_ops_t are indirect, which the tool refuses; tests/test_counter_log.py). The core
 *     sets persist only on a tick that leaves no frame playing, so the flash stall (up to
 *     40.625 ms: one page erase, 40.0 ms, and five double-word programs (a guard pad, then a
 *     rollover's four), 125 us each, DS12991
 *     Rev 6 Table 41) never lands in a frame, and never in the write phase's budget: this pass's
 *     write is already out, and the next pass starts when the stall ends, late (counted in
 *     wlj_pass_stats.late, never in late_in_frame). Through the stall the outputs hold what this
 *     pass wrote: ARM_SW_MCU may be HIGH (a persist can fall due mid-dose), CFG_PULSE_MCU is
 *     idle (no frame), and a QUEUE_OVERFLOW clear in progress is stretched (status_link's `ovf`).
 *     The gate goes unread from this pass's sample to the next pass's, at most the rest of this
 *     pass, the append, a millisecond and the next pass's read: about 44.1 ms, against the
 *     PURGE residual's 76.3 ms and the 103 ms the core's rule allows (iwdg.c;
 *     tests/test_firmware_build.py bounds it). A stall that never ends is the IWDG's: the kick
 *     came first, so the gate is unread at most 74.71 ms to the reset (rule 1, RL 66 since
 *     ruling R-L104; 77.97 ms at RL 69), and the reset puts the outputs safe.
 *   - A failed append of the count is reported, never retried here (counter_log.h):
 *     log_unsaved below goes into the next ticks' wlj_raw_t.log_unsaved, so the status line
 *     says revs=<n>,unsaved until an append of the count succeeds.
 *   - The pass starts only when wlj_now_ms() has moved on from the last tick's millisecond, and
 *     ticks once at the new value. wlj_tick_policy's precondition is that now_ms advances by at least
 *     1 between calls (Task 12 review 1, M-2): ticks repeated at one now_ms sum the battery
 *     window without bound and wrap its uint32_t (480 000 rested 9000 mV ticks close as 52 mV,
 *     not OK, where the Python reads 9000 mV). The core does not guard against it: the guard
 *     would be policy the oracle lacks. So this loop never calls it twice at one now_ms. A
 *     pass that overruns a millisecond is followed by one tick at the new time, not one per
 *     millisecond missed: the core reads the gap itself (TICK_GAP_BOUND_MS, long_gap).
 *   - The gate is sampled in the read. The IWDG is kicked right after the outputs are written,
 *     before the status line and the persist, so the gate is never unread for longer than the
 *     read, the tick and the write plus the IWDG timeout (iwdg.c, rule 1). Do not move the
 *     kick after the persist (iwdg.c).
 *   - wlj_keep puts out.kept in RAM a reset does not clear (kept.c, Step 9u), before the write: a
 *     stop is kept from the moment it is made, so no reset lets the motor go.
 *   - The write waits for a fixed phase of the millisecond, WLJ_WRITE_PHASE_US after it begins,
 *     and then writes CFG_PULSE_MCU, ARM_SW_MCU and MOTOR_CUT_MCU in one BSRR store. Written straight after
 *     the tick, CFG_PULSE's edges would lag the millisecond by the read and the tick, whose
 *     length varies (a tick that snapshots a line is longer than one that does not), and that
 *     spread is J_edge, which clock.c's budget 2 holds to about 0.1 ms
 *     with an integer-millisecond recorder (wl_xreward/witness.py). At a fixed phase
 *     J_edge is one poll of the timer, a few microseconds, while the read and the tick finish
 *     before the phase; a pass that reaches it late is counted (wlj_pass_stats.late_writes).
 *     The two pins stay in one store, so ARM and CFG never change apart: a CFG edge a moment
 *     behind ARM could notch a HIGH on the witness line. The wait sits between the gate's
 *     sample and the kick, so gate-sample-to-kick is at most the phase plus the write, inside
 *     the 2.0 ms that iwdg.c's rule 1 holds.
 *
 * BOOT (Task 15): after the peripherals and the pins (so STEP counts from CNT = 0 before the
 * log is read: Task 4 review 1, H-3), the log mounts (flash.c), its count goes to wlj_init, and
 * this build's identity is appended when it differs from the log's (R3). The IWDG is kicked
 * before the mount and after it and each append, so no boot stretch between kicks is longer than
 * one append (at most 40.625 ms of flash and 1.3 ms of CPU) or the mount (at most 15.9 ms of reads
 * and CRCs, by wcet.py with the log's loops stated: tests/test_firmware_build.py).
 *
 * WHAT THE BENCH MUST SHOW (none of it can be shown off the board; the parent spec's Sec.12
 * rows for firmware plan Task 13 name each, with its negative control):
 *   - gate-sample-to-kick and kick-to-kick, with a GPIO toggle and a logic analyser over at
 *     least 10 000 passes, persists and status lines included, in every state, armed included:
 *     rule 1 needs gate-sample-to-kick under 3.59 ms at RL 66 (ruling R-L104; 27.0 ms at RL 69;
 *     the pass budget holds 2.0), rule 2 every kick-to-kick under 63.03 ms (65.85 ms at RL 69;
 *     the persist pass, 40.625 ms at Table 41's maxima, is its worst case: Task 4 review 1, H-1);
 *   - the deliberate hang (WLJ_DEBUG builds: wlj_debug_hang below), ten times: last gate sample
 *     to ARM falling under 74.8 ms (74.71 ms at the slowest LSI) and over about 63.0 ms at
 *     RL 66 (under 78 and over about 65.8 ms at RL 69);
 *   - late ticks while a frame plays (wlj_pass_stats below): fewer than 1 in 100 000. A tick
 *     WLJ_FRAME_LATE_TICK_MS (2 ms) or more after the one before abandons the frame (rulings
 *     F-R11a, F-R11c), so a box whose ticks are late in every lead never arms. A lead plus two
 *     frames is about 8000 ticks: at 1 in 100 000 it passes with none 92 % of the time
 *     ((1 - 1e-5)^8000), at 1 in 10 000 only 45 % (Task 12 review 1, M-3). The pass (read,
 *     tick, write, report step) plus interrupt latency must stay under 1 ms while a frame plays; the
 *     core never persists while a frame plays, and Task 14's UART sends by interrupt or DMA and
 *     never waits, which removes the two known blockers;
 *   - CFG_PULSE's edges: J_edge, the spread of an edge's lag behind its millisecond within one
 *     frame, against clock.c's budget 2 (about 0.1 ms with an integer-ms recorder), and
 *     wlj_pass_stats.late_writes_in_frame, which must stay 0;
 *   - the counter log (ruling F-R28; main-plan Task 16 has the rows): a persist forced while
 *     armed and mid-dose, its gate-sample-to-next-sample under 103 ms (about 43 expected) and
 *     the next pass's max_*_us; one rollover timed against Table 41's 40 ms; a single-bit and
 *     then a double-bit ECC error injected in the log, which must mount, not reset in a loop.
 *     If it loops anyway the status line never appears (wl-xcon: dead), a reflash does not
 *     clear it, and the recovery is an SWD erase of pages 30-31, which resets the count to 0.
 * The bench needs a pin toggled at the gate's sample and at the kick: PD0 (pad 38,
 * TP_BENCH_MCU), on TP1 with ground on TP2 (main-plan Step 9j). WLJ_DEBUG builds toggle it in
 * the read (io.c, at the gate's sample) and right after the kick; a release build leaves PD0
 * analog.
 */
#include <stddef.h>
#include <stdint.h>

#include "pins.h"
#include "safe.h"
#include "wlj_build_id.h"
#include "wlj_core.h"

#include "stm32g0xx.h"

/* ---- the firmware's identity --------------------------------------------------------------
 * "WLJFW1:" and WLJ_FW_VERSION (the Makefile's, which check-fw has refused unless the status line
 * can carry it), NUL-padded to a fixed 40 bytes, in section .fw_id, which juicer.ld places at a
 * fixed address. The flash script reads it from the ELF's symbol table. The status line's fw=
 * is the same bytes: wlj_build_t.fw_version points into this array. */
#define WLJ_FW_ID_PREFIX "WLJFW1:"
#define WLJ_FW_ID_PREFIX_LEN (sizeof WLJ_FW_ID_PREFIX - 1u)

__attribute__((used, section(".fw_id")))
const char wlj_fw_id[WLJ_FW_ID_PREFIX_LEN + WLJ_FW_VERSION_MAX_LEN + 1u] =
    WLJ_FW_ID_PREFIX WLJ_FW_VERSION;

/* The generation this build announces (the Makefile's WLJ_BUILD_GENERATION, 0..7), not the
 * core's WLJ_POLICY_GENERATION_RELEASE (Task 12 review 1, M-4). */
static const wlj_build_t build = {
    .policy_generation = WLJ_BUILD_GENERATION,
    .fw_version = wlj_fw_id + WLJ_FW_ID_PREFIX_LEN,
};

/* The write's phase in each millisecond. The read and the policy half must finish before it on
 * every pass while a frame plays (the bench row counts the passes that do not); the write, the
 * kick and the report step (WLJ_REPORT_CHUNK bytes of the line) fit in the 250 us after it, and
 * the persist runs after them, outside the budget (Task 15). Rulings F-R23, F-R24 and F-R25: the
 * guarantee is a static worst case with at least 1.5x margin on each side of the phase, peripheral
 * waits added (F-R24's 2x, restated by F-R25): the read and the policy half at most 500 us of the
 * 750 us, and after_the_write at most 167 us of the 250 us left. firmware/tools/wcet.py computes
 * both from the image, libgcc included, and tests/test_firmware_build.py holds them
 * (test_the_read_and_the_policy_half_leave_1_5x_margin_to_the_write_phase,
 * test_the_pass_after_the_write_leaves_1_5x_margin_to_the_next_millisecond); the poll that
 * sees the new millisecond is not in either. Ruling F-R26: the peripheral waits' bridge figure
 * is assumed, so the guarantee is provisional until main-plan Task 16's bench row measures it
 * (and both sides, through max_ready_us and max_tail_end_us below). The status line is not
 * formatted in the tick: about 1 ms of work at 16 MHz, it is spread over the passes after it, a
 * chunk each (Task 13 review 1, I-2). Plan Task 14 may move this within 750-850 us (F-R25,
 * lever (c)). */
#define WLJ_WRITE_PHASE_US 750u

/* ---- bench counters, read over SWD -------------------------------------------------------- */
/* passes; ticks WLJ_FRAME_LATE_TICK_MS or more after the one before (late); the longest gap
 * between ticks; writes that reached WLJ_WRITE_PHASE_US late (late_writes). Each also counted
 * over the passes in which a frame was playing (frame_ticks, late_in_frame,
 * late_writes_in_frame): the bench's rates are those against frame_ticks.
 *   WLJ_DEBUG builds only (Task 14 review 1, I-1; ruling F-R26), both sides of the write phase
 * as measured, in us from the start of the tick's millisecond (wlj_note_us_into): max_ready_us,
 * the longest to the end of the read and the policy half (on entry to wlj_wait_for_phase), and
 * max_tail_end_us, the longest to the end of after_the_write. Ruling F-R25's 1.5x margins are
 * max_ready_us <= 500 and max_tail_end_us - WLJ_WRITE_PHASE_US <= 166.7 (main-plan Task 16's
 * bench row). A release build leaves both 0: the static bound covers it instead. */
typedef struct {
    uint32_t passes;
    uint32_t late;
    uint32_t max_gap_ms;
    uint32_t late_writes;
    uint32_t frame_ticks;
    uint32_t late_in_frame;
    uint32_t late_writes_in_frame;
    uint32_t max_ready_us;
    uint32_t max_tail_end_us;
} wlj_pass_stats_t;

volatile wlj_pass_stats_t wlj_pass_stats;

#if WLJ_DEBUG
/* Bench only (parent spec Sec.12, the deliberate-hang row). Written to 1 over SWD while armed;
 * the next pass hangs right after its kick, with no further kick and no tick, so the analyser
 * times the last gate sample (the read) to the reset (ARM falling): the read, the tick, the
 * write and the IWDG timeout. */
volatile uint32_t wlj_debug_hang;
/* Bench only (the negative controls of the gate-sample-to-kick and late-tick rows). Written
 * over SWD; the next pass busy-waits that many milliseconds between the read and the tick, once,
 * which lengthens its gate-sample-to-kick and makes the tick after it late. Over the IWDG
 * timeout it ends in a reset. */
volatile uint32_t wlj_debug_stall_ms;
/* The pass's millisecond, for max_tail_end_us. */
static uint32_t debug_tick_ms;

static void debug_stall(void)
{
    uint32_t stall = wlj_debug_stall_ms;
    if (stall != 0u) {
        wlj_debug_stall_ms = 0u;
        uint32_t since = wlj_now_ms();
        while ((uint32_t)(wlj_now_ms() - since) < stall) {
        }
    }
}
#endif

/* ---- the C run-time ------------------------------------------------------------------------
 * The vendored startup calls __libc_init_array before main. There is no libc and nothing to
 * construct: juicer.ld asserts that .preinit_array and .init_array are empty. */
void __libc_init_array(void);
void __libc_init_array(void)
{
}

/* ---- the pass ------------------------------------------------------------------------------ */
static wlj_state_t state;
static wlj_raw_t raw;
static wlj_out_t out;
static wlj_line_t line; /* zeroed, so idle: the status line the report step formats and sends */
static wlj_log_t counter_log;
/* The log's last append failed, and no append of the count has succeeded since (Task 15). */
static bool log_unsaved;

/* Boot (Task 15, R3): this build's identity into the log when the log's differs, S then G, a
 * kick after each. A failure is not `,unsaved`, which says only that the count a reset would
 * resume from is behind (Task 15 review 1, M-4; ruling F-R28): the next boot finds the identity
 * still differing and appends it again. */
static void record_identity(const wlj_log_contents_t *stored)
{
    uint32_t semver;
    uint32_t git;
    wlj_log_fw_identity(build.fw_version, &semver, &git);
    if (stored->fw_known && stored->fw_semver == semver && stored->fw_git == git) {
        return;
    }
    (void)wlj_log_append(&counter_log, WLJ_LOG_TYPE_SEMVER, semver);
    wlj_iwdg_kick();
    (void)wlj_log_append(&counter_log, WLJ_LOG_TYPE_GIT, git);
    wlj_iwdg_kick();
}

static void note_pass(uint32_t gap_ms, bool write_on_phase, bool frame_playing)
{
    bool late = gap_ms >= WLJ_FRAME_LATE_TICK_MS;
    wlj_pass_stats.passes++;
    if (gap_ms > wlj_pass_stats.max_gap_ms) {
        wlj_pass_stats.max_gap_ms = gap_ms;
    }
    if (late) {
        wlj_pass_stats.late++;
    }
    if (!write_on_phase) {
        wlj_pass_stats.late_writes++;
    }
    if (frame_playing) {
        wlj_pass_stats.frame_ticks++;
        if (late) {
            wlj_pass_stats.late_in_frame++;
        }
        if (!write_on_phase) {
            wlj_pass_stats.late_writes_in_frame++;
        }
    }
}

/* Everything from the write to the end of the pass, in one function so that firmware/tools/wcet.py
 * bounds it: the write, the kick straight after it, the bench counters, the report step. The
 * persist follows it in main() (Task 15). Its static worst case, peripheral waits added, must
 * leave at least 1.5x margin in the 1000 - WLJ_WRITE_PHASE_US us after the write (ruling F-R25). */
__attribute__((noinline))
static void after_the_write(uint32_t gap, bool on_phase, bool frame_playing)
{
    wlj_write_out(&out);                       /* write */
    __enable_irq();                            /* masked since the last phase poll (M-3) */
    wlj_iwdg_kick();                           /* kick */
#if WLJ_DEBUG
    wlj_bench_toggle();                        /* the analyser's kick edge */
#endif
    note_pass(gap, on_phase, frame_playing || state.player.playing);
#if WLJ_DEBUG
    if (wlj_debug_hang != 0u) {
        for (;;) {
        }
    }
#endif
    /* report: the next WLJ_REPORT_CHUNK bytes of the line, told how many of it the DMA has
     * taken; then the UART is handed what is newly formatted (uart.c). Neither waits. */
    size_t sent = wlj_uart_sent(&line);
    wlj_report_step(&line, sent);
    wlj_uart_send(&line);
    /* The persist is not here: main() runs it after this returns (Task 15). */
#if WLJ_DEBUG
    (void)wlj_note_us_into(&wlj_pass_stats.max_tail_end_us, debug_tick_ms); /* the tail's end */
#endif
}

int main(void)
{
    wlj_safe_outputs();
    wlj_clock_init();
    wlj_time_init();
    uint32_t kept = wlj_kept_at_reset(); /* what the last run stopped, unless this is a power-up */
    wlj_iwdg_start(); /* refuses to start, and never returns, unless its configuration took */
    /* The peripherals before their pins (wlj_pins_init): the transmitter idles HIGH before PA2
     * becomes its output, and STEP's counter is at CNT = 0 before PD2 can clock it (Task 4
     * review 1, H-3). Every wait in these is bounded on the time base, far inside the IWDG's
     * 63.03 ms (adc.c; 65.85 ms at RL 69, before ruling R-L104). */
    wlj_uart_init();
    wlj_step_init();
    wlj_request_init();
    uint16_t vrefint_cal = wlj_adc_init();
    wlj_pins_init();

    /* The counter log (Task 15): its count, 0 when it holds none (never an erased word's
     * 0xFFFFFFFF: counter_log.h), and this build's identity when it differs. */
    wlj_iwdg_kick();
    wlj_log_contents_t stored;
    if (wlj_flash_log_mount(&counter_log, &stored) != WLJ_LOG_OK) {
        log_unsaved = true; /* unreachable with 2 KB pages; the count resumes from 0 */
    }
    wlj_iwdg_kick();
    record_identity(&stored);

    uint32_t last = wlj_now_ms();
    /* VREFINT_CAL is passed unfiltered: the core judges it (Task 5 review 1, H-1). */
    wlj_init(&state, last, stored.revs, vrefint_cal, kept);

    for (;;) {
        uint32_t now;
        do {
            now = wlj_now_ms();
        } while (now == last);
        uint32_t gap = now - last;
        last = now;
        bool frame_playing = state.player.playing;

        wlj_read_raw(&raw);                    /* read: the gate is sampled here */
        raw.log_unsaved = log_unsaved ? 1u : 0u;
#if WLJ_DEBUG
        debug_stall();
#endif
        wlj_tick_policy(&state, &raw, now, &build, &out, &line); /* tick: the policy half */
        wlj_keep(out.kept);                    /* so that a reset does not release a stop */
#if WLJ_DEBUG
        debug_tick_ms = now;
        (void)wlj_note_us_into(&wlj_pass_stats.max_ready_us, now);  /* ready for the phase */
#endif
        /* returns with interrupts masked; after_the_write unmasks them after the write (M-3) */
        bool on_phase = wlj_wait_for_phase(now, WLJ_WRITE_PHASE_US);
        after_the_write(gap, on_phase, frame_playing);
        /* persist: after the write, the kick and the report step, only when the tick asked
         * (never while a frame plays), one append, never retried (Task 15) */
        if (out.persist) {
            log_unsaved =
                wlj_log_append(&counter_log, WLJ_LOG_TYPE_REVS, out.persist_revs) != WLJ_LOG_OK;
        }
    }
}
