/* tests/core_host/exhaustive.c -- the divide-free arithmetic of the C core's policy half (plan
 * 2026-11-07 Task 13, ruling F-R24), checked at every input of its domain against the floor
 * division it replaces. tests/test_c_core_pure.py builds it with the core's sources and reads
 * its one line of output per mode:
 *
 *   vbat   every calibration word in [WLJ_VREFINT_CAL_MIN, WLJ_VREFINT_CAL_MAX], every VREFINT
 *          conversion 0..65535, and, where the VDDA band admits the pair, every VBAT conversion
 *          0..WLJ_ADC_FULL_SCALE + 1: wlj_vbat_reading against the same checks around
 *          wlj_vbat_mv_from_adc's uint64 floor division. Outside the band only the refusal is
 *          compared, at a handful of conversions, as the band is tested before the conversion
 *          is read.
 *   revs   every quotient q = floor(steps / 8) of a uint32 step count (2^29 of them), at
 *          steps = 8q + (q mod 8): wlj_revs against steps / 200.
 *
 * Output: "<mode> checked <n> differ <d> first <description or ->". */
#include <inttypes.h>
#include <stdio.h>
#include <string.h>

#include "wlj_core.h"

/* wlj_vbat_reading as it was before the reciprocal: the band, then the uint64 division. */
static int32_t reading_by_division(uint16_t vbat_raw, uint16_t vrefint_raw, uint16_t cal)
{
    if (cal < WLJ_VREFINT_CAL_MIN || cal > WLJ_VREFINT_CAL_MAX) {
        return -1;
    }
    uint32_t implied = WLJ_VREFINT_CAL_VDDA_MV * (uint32_t)cal;
    if (WLJ_VDDA_MIN_MV * (uint32_t)vrefint_raw > implied
        || implied > WLJ_VDDA_MAX_MV * (uint32_t)vrefint_raw) {
        return -1;
    }
    int32_t mv = wlj_vbat_mv_from_adc(vbat_raw, vrefint_raw, cal);
    return (mv < 0 || mv > (int32_t)WLJ_VBAT_MAX_MV) ? -1 : mv;
}

static int vbat(void)
{
    static const uint16_t OUTSIDE[] = {0u, 1u, 2048u, 4095u, 4096u, 65535u};
    uint64_t n = 0u, differ = 0u, in_band = 0u;
    char first[160] = "-";
    for (uint32_t cal = WLJ_VREFINT_CAL_MIN; cal <= WLJ_VREFINT_CAL_MAX; cal++) {
        for (uint32_t vref = 0u; vref <= 0xFFFFu; vref++) {
            uint32_t implied = WLJ_VREFINT_CAL_VDDA_MV * cal;
            int band = WLJ_VDDA_MIN_MV * vref <= implied && implied <= WLJ_VDDA_MAX_MV * vref;
            uint32_t top = band ? WLJ_ADC_FULL_SCALE + 1u : 0u;
            in_band += (uint64_t)band;
            for (uint32_t k = 0u; k <= top + (band ? 0u : 5u); k++) {
                uint16_t raw = band ? (uint16_t)k : OUTSIDE[k];
                int32_t want = reading_by_division(raw, (uint16_t)vref, (uint16_t)cal);
                int32_t got = wlj_vbat_reading(raw, (uint16_t)vref, (uint16_t)cal);
                n++;
                if (got != want) {
                    if (differ == 0u) {
                        snprintf(first, sizeof first,
                                 "cal=%" PRIu32 " vref=%" PRIu32 " raw=%u: %" PRId32
                                 " not %" PRId32, cal, vref, raw, got, want);
                    }
                    differ++;
                }
            }
        }
    }
    printf("vbat checked %" PRIu64 " differ %" PRIu64 " in_band %" PRIu64 " first %s\n", n,
           differ, in_band, first);
    return 0;
}

static int revs(void)
{
    uint64_t n = 0u, differ = 0u;
    char first[96] = "-";
    for (uint32_t q = 0u; q < (1u << 29); q++) {
        wlj_revs_t r;
        memset(&r, 0, sizeof r);
        r.steps = (q << 3) | (q & 7u);
        uint32_t want = r.steps / WLJ_STEPS_PER_REVOLUTION;
        uint32_t got = wlj_revs(&r);
        n++;
        if (got != want) {
            if (differ == 0u) {
                snprintf(first, sizeof first, "steps=%" PRIu32 ": %" PRIu32 " not %" PRIu32,
                         r.steps, got, want);
            }
            differ++;
        }
    }
    printf("revs checked %" PRIu64 " differ %" PRIu64 " first %s\n", n, differ, first);
    return 0;
}

int main(int argc, char **argv)
{
    if (argc == 2 && strcmp(argv[1], "vbat") == 0) {
        return vbat();
    }
    if (argc == 2 && strcmp(argv[1], "revs") == 0) {
        return revs();
    }
    fprintf(stderr, "usage: exhaustive vbat|revs\n");
    return 2;
}
