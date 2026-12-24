/* firmware/core/wlj_frame.c -- the announcement frame. Mirrors config_frame in
 * wl_xreward/supervisor.py: a HIGH lead (WLJ_CONFIG_LEAD_MS), four fields of LOW pulses on the
 * HIGH baseline (the preamble, the revolutions, flags + 1, generation + 1), a HIGH tail as long
 * as the lead (option A), and a LOW terminator. Levels are NET levels; wlj_cfg_pulse_mcu_level
 * applies the inverter. */
#include "wlj_core.h"

#define WLJ_FIELDS 4

size_t wlj_sizeof_config(void) { return sizeof(wlj_config_t); }

size_t wlj_sizeof_segment(void) { return sizeof(wlj_segment_t); }

size_t wlj_frame_max_segments(void) { return WLJ_FRAME_MAX_SEGMENTS; }

/* The pulse count of each field, or false for a frame config_frame is never asked for. */
static bool frame_fields(const wlj_config_t *config, uint8_t gen, uint32_t counts[WLJ_FIELDS])
{
    if (gen > WLJ_POLICY_GENERATION_MAX || config->revs < WLJ_MIN_REVOLUTIONS
        || config->revs > WLJ_MAX_REVOLUTIONS) {
        return false;
    }
    uint32_t flags = (config->air_fitted ? 1u : 0u) | (config->float_fitted ? 2u : 0u);
    counts[0] = WLJ_PREAMBLE_PULSES;
    counts[1] = config->revs;
    counts[2] = flags + 1u;
    counts[3] = (uint32_t)gen + 1u;
    return true;
}

/* The lead, each pulse and the HIGH after it, and the terminator: no loop (Task 13 review 1, I-2:
 * the tick asks for it several times a tick). */
static uint32_t frame_len_of(const uint32_t counts[WLJ_FIELDS])
{
    return 2u + 2u * (counts[0] + counts[1] + counts[2] + counts[3]);
}

int wlj_frame_len(const wlj_config_t *config, uint8_t gen)
{
    uint32_t counts[WLJ_FIELDS];
    if (!frame_fields(config, gen, counts)) {
        return -1;
    }
    return (int)frame_len_of(counts);
}

bool wlj_frame_segment(const wlj_config_t *config, uint8_t gen, int index, wlj_segment_t *out)
{
    uint32_t counts[WLJ_FIELDS];
    if (!frame_fields(config, gen, counts)) {
        return false;
    }
    int len = (int)frame_len_of(counts);
    if (index < 0 || index >= len) {
        return false;
    }
    if (index == 0) {
        out->level = 1u;
        out->ms = (uint16_t)WLJ_CONFIG_LEAD_MS;
        return true;
    }
    if (index == len - 1) {
        out->level = 0u;
        out->ms = (uint16_t)WLJ_CONFIG_TERMINATOR_MS;
        return true;
    }
    uint32_t j = (uint32_t)index - 1u;
    for (uint32_t f = 0u; f < WLJ_FIELDS; f++) {
        uint32_t span = 2u * counts[f];
        if (j < span) {
            if (j % 2u == 0u) {
                out->level = 0u;
                out->ms = (uint16_t)WLJ_CONFIG_PULSE_MS;
            } else if (j != span - 1u) {
                out->level = 1u;
                out->ms = (uint16_t)WLJ_CONFIG_INTRA_FIELD_GAP_MS;
            } else {
                out->level = 1u;
                out->ms = (uint16_t)(f == WLJ_FIELDS - 1u ? WLJ_CONFIG_FRAME_TAIL_MS
                                                          : WLJ_CONFIG_FIELD_GAP_MS);
            }
            return true;
        }
        j -= span;
    }
    return false; /* unreachable: len counts every segment */
}

int wlj_config_frame(const wlj_config_t *config, uint8_t gen, wlj_segment_t *out, int cap)
{
    int len = wlj_frame_len(config, gen);
    if (len < 0 || len > cap) {
        return -1;
    }
    for (int k = 0; k < len; k++) {
        if (!wlj_frame_segment(config, gen, k, &out[k])) {
            return -1; /* unreachable */
        }
    }
    return len;
}
