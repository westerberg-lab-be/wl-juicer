/* firmware/core/wlj_report.c -- the status line. Mirrors wl_juicer/status_link.py (its module
 * docstring is the line's contract):
 *
 *   JUICER seq=<u32> armed=<0|1> why=<none|names> vbat=<V.VV|none> packs=<A>,<B> revs=<u32>
 *   ovf=<u32>[,stuck] gen=<0-7> fw=<version> cfg=<text> *HH\r\n
 *
 * No printf: integers are formatted by hand. A line that does not fit writes nothing at all.
 *
 * Cost (Task 13 review 1, I-2). The tick formats a line about once a second, frames playing or
 * not, and the platform writes the pins at a fixed 750 us phase of the millisecond, so the whole
 * read and tick must fit well inside it at 16 MHz on a Cortex-M0+. So the CRC-8 is a 256-entry
 * table, one lookup a character; and a line whose buffer can hold any valid line (cap >=
 * WLJ_REPORT_MAX_LEN, which wlj_tick's always does) is formatted once, straight into the buffer.
 * WLJ_REPORT_MAX_LEN is the longest valid line exactly (tests/test_c_core_pure.py,
 * test_the_longest_frame_and_cfg_text_fit_the_c_buffers), so that pass can never overrun; only a
 * smaller buffer pays for a measuring pass first. firmware/tools/wcet.py bounds the tick's
 * cycles from the image. */
#include "wlj_core.h"

size_t wlj_sizeof_report(void) { return sizeof(wlj_report_t); }

size_t wlj_sizeof_report_cfg(void) { return sizeof(((wlj_report_t *)0)->cfg); }

/* CRC-8, poly 0x07, init 0, MSB first: CRC8_TABLE[x] is the CRC of the one byte x, so a byte
 * steps the CRC as crc = CRC8_TABLE[crc ^ byte]. tests/test_c_core_pure.py regenerates the
 * table from the bitwise definition, and holds wlj_crc8 to the Python's crc8 on every vector. */
static const uint8_t CRC8_TABLE[256] = {
    0x00u, 0x07u, 0x0Eu, 0x09u, 0x1Cu, 0x1Bu, 0x12u, 0x15u, 0x38u, 0x3Fu, 0x36u, 0x31u,
    0x24u, 0x23u, 0x2Au, 0x2Du, 0x70u, 0x77u, 0x7Eu, 0x79u, 0x6Cu, 0x6Bu, 0x62u, 0x65u,
    0x48u, 0x4Fu, 0x46u, 0x41u, 0x54u, 0x53u, 0x5Au, 0x5Du, 0xE0u, 0xE7u, 0xEEu, 0xE9u,
    0xFCu, 0xFBu, 0xF2u, 0xF5u, 0xD8u, 0xDFu, 0xD6u, 0xD1u, 0xC4u, 0xC3u, 0xCAu, 0xCDu,
    0x90u, 0x97u, 0x9Eu, 0x99u, 0x8Cu, 0x8Bu, 0x82u, 0x85u, 0xA8u, 0xAFu, 0xA6u, 0xA1u,
    0xB4u, 0xB3u, 0xBAu, 0xBDu, 0xC7u, 0xC0u, 0xC9u, 0xCEu, 0xDBu, 0xDCu, 0xD5u, 0xD2u,
    0xFFu, 0xF8u, 0xF1u, 0xF6u, 0xE3u, 0xE4u, 0xEDu, 0xEAu, 0xB7u, 0xB0u, 0xB9u, 0xBEu,
    0xABu, 0xACu, 0xA5u, 0xA2u, 0x8Fu, 0x88u, 0x81u, 0x86u, 0x93u, 0x94u, 0x9Du, 0x9Au,
    0x27u, 0x20u, 0x29u, 0x2Eu, 0x3Bu, 0x3Cu, 0x35u, 0x32u, 0x1Fu, 0x18u, 0x11u, 0x16u,
    0x03u, 0x04u, 0x0Du, 0x0Au, 0x57u, 0x50u, 0x59u, 0x5Eu, 0x4Bu, 0x4Cu, 0x45u, 0x42u,
    0x6Fu, 0x68u, 0x61u, 0x66u, 0x73u, 0x74u, 0x7Du, 0x7Au, 0x89u, 0x8Eu, 0x87u, 0x80u,
    0x95u, 0x92u, 0x9Bu, 0x9Cu, 0xB1u, 0xB6u, 0xBFu, 0xB8u, 0xADu, 0xAAu, 0xA3u, 0xA4u,
    0xF9u, 0xFEu, 0xF7u, 0xF0u, 0xE5u, 0xE2u, 0xEBu, 0xECu, 0xC1u, 0xC6u, 0xCFu, 0xC8u,
    0xDDu, 0xDAu, 0xD3u, 0xD4u, 0x69u, 0x6Eu, 0x67u, 0x60u, 0x75u, 0x72u, 0x7Bu, 0x7Cu,
    0x51u, 0x56u, 0x5Fu, 0x58u, 0x4Du, 0x4Au, 0x43u, 0x44u, 0x19u, 0x1Eu, 0x17u, 0x10u,
    0x05u, 0x02u, 0x0Bu, 0x0Cu, 0x21u, 0x26u, 0x2Fu, 0x28u, 0x3Du, 0x3Au, 0x33u, 0x34u,
    0x4Eu, 0x49u, 0x40u, 0x47u, 0x52u, 0x55u, 0x5Cu, 0x5Bu, 0x76u, 0x71u, 0x78u, 0x7Fu,
    0x6Au, 0x6Du, 0x64u, 0x63u, 0x3Eu, 0x39u, 0x30u, 0x37u, 0x22u, 0x25u, 0x2Cu, 0x2Bu,
    0x06u, 0x01u, 0x08u, 0x0Fu, 0x1Au, 0x1Du, 0x14u, 0x13u, 0xAEu, 0xA9u, 0xA0u, 0xA7u,
    0xB2u, 0xB5u, 0xBCu, 0xBBu, 0x96u, 0x91u, 0x98u, 0x9Fu, 0x8Au, 0x8Du, 0x84u, 0x83u,
    0xDEu, 0xD9u, 0xD0u, 0xD7u, 0xC2u, 0xC5u, 0xCCu, 0xCBu, 0xE6u, 0xE1u, 0xE8u, 0xEFu,
    0xFAu, 0xFDu, 0xF4u, 0xF3u,
};

static uint8_t crc8_byte(uint8_t crc, uint8_t byte)
{
    return CRC8_TABLE[crc ^ byte];
}

uint8_t wlj_crc8(const uint8_t *data, size_t len)
{
    uint8_t crc = 0u;
    for (size_t k = 0u; k < len; k++) {
        crc = crc8_byte(crc, data[k]);
    }
    return crc;
}

/* ---- the emitter: measures, or writes, and keeps the CRC of what it has emitted -------- */
typedef struct {
    char *buf;    /* written only when `write`, and never at or past `cap` */
    size_t len;
    size_t cap;
    uint8_t crc;
    bool write;
} line_t;

static void put_char(line_t *l, char c)
{
    if (l->write && l->len < l->cap) {
        l->buf[l->len] = c;
    }
    l->crc = crc8_byte(l->crc, (uint8_t)c);
    l->len++;
}

static void put_str(line_t *l, const char *s)
{
    while (*s != '\0') {
        put_char(l, *s++);
    }
}

static void put_u32(line_t *l, uint32_t v)
{
    char digits[10];
    uint32_t n = 0u;
    do {
        digits[n++] = (char)('0' + v % 10u);
        v /= 10u;
    } while (v != 0u);
    while (n != 0u) {
        put_char(l, digits[--n]);
    }
}

/* vbat_text: volts to two decimals, truncated (6699 mV is 6.69); -1 is `none`. */
static void put_volts(line_t *l, int32_t mv)
{
    if (mv < 0) {
        put_str(l, "none");
        return;
    }
    uint32_t u = (uint32_t)mv;
    uint32_t centi = (u % 1000u) / 10u;
    put_u32(l, u / 1000u);
    put_char(l, '.');
    put_char(l, (char)('0' + centi / 10u));
    put_char(l, (char)('0' + centi % 10u));
}

/* why_text: the names of the set bits in WHY_NAMES order, or `none`. */
static const char *const WHY_NAMES[6] = {"air", "float", "battery", "preset", "gate",
                                         "announcing"};

static void put_why(line_t *l, uint8_t why)
{
    if (why == 0u) {
        put_str(l, "none");
        return;
    }
    bool first = true;
    for (uint32_t k = 0u; k < 6u; k++) {
        if ((why >> k) & 1u) {
            if (!first) {
                put_char(l, ',');
            }
            put_str(l, WHY_NAMES[k]);
            first = false;
        }
    }
}

static void put_hex2(line_t *l, uint8_t v)
{
    static const char HEX[16] = {'0', '1', '2', '3', '4', '5', '6', '7',
                                 '8', '9', 'A', 'B', 'C', 'D', 'E', 'F'};
    put_char(l, HEX[(v >> 4) & 0xFu]);
    put_char(l, HEX[v & 0xFu]);
}

/* ---- validation: what StatusReport refuses, C refuses ------------------------------- */
static bool fw_char_ok(char c)
{
    return (c >= '0' && c <= '9') || (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z')
           || c == '.' || c == '+' || c == '_' || c == '-';
}

bool wlj_fw_version_fits(const char *fw)
{
    if (fw == NULL) {
        return false;
    }
    size_t n = 0u;
    while (fw[n] != '\0') {
        if (n == WLJ_FW_VERSION_MAX_LEN || !fw_char_ok(fw[n])) {
            return false;
        }
        n++;
    }
    return n >= 1u;
}

/* The `n` bytes at `s` are exactly the NUL-terminated literal `lit`. */
static bool same(const char *s, size_t n, const char *lit)
{
    size_t k = 0u;
    for (; k < n; k++) {
        if (lit[k] == '\0' || lit[k] != s[k]) {
            return false;
        }
    }
    return lit[k] == '\0';
}

/* `[1-4]rev,(air|noair),(float|nofloat)` or `bad:(0|[1-9][0-9]{0,4})` at most 65535, NUL
 * inside the array. */
static bool cfg_valid(const char cfg[WLJ_CFG_TEXT_CAP])
{
    size_t n = 0u;
    while (n < WLJ_CFG_TEXT_CAP && cfg[n] != '\0') {
        n++;
    }
    if (n == WLJ_CFG_TEXT_CAP) {
        return false; /* unterminated */
    }
    if (n >= 5u && same(cfg, 4u, "bad:")) {
        size_t digits = n - 4u;
        if (digits > 5u || (digits > 1u && cfg[4] == '0')) {
            return false;
        }
        uint32_t value = 0u;
        for (size_t k = 4u; k < n; k++) {
            if (cfg[k] < '0' || cfg[k] > '9') {
                return false;
            }
            value = value * 10u + (uint32_t)(cfg[k] - '0');
        }
        return value <= WLJ_DIP_WORD_MAX;
    }
    if (n < 5u || cfg[0] < '1' || cfg[0] > '4' || !same(cfg + 1, 4u, "rev,")) {
        return false;
    }
    const char *rest = cfg + 5;
    size_t m = n - 5u;
    return same(rest, m, "air,float") || same(rest, m, "air,nofloat")
           || same(rest, m, "noair,float") || same(rest, m, "noair,nofloat");
}

static bool figure_ok(int32_t mv) { return mv >= -1 && mv <= (int32_t)WLJ_VBAT_LINE_MAX_MV; }

static bool report_valid(const wlj_report_t *r, const char *fw)
{
    return r->why <= 63u && !(r->armed && r->why != 0u) && figure_ok(r->vbat_mv)
           && figure_ok(r->pack_a_mv) && figure_ok(r->pack_b_mv)
           && r->gen <= WLJ_POLICY_GENERATION_MAX && wlj_fw_version_fits(fw) && cfg_valid(r->cfg);
}

/* ---- the configuration text and the line ---------------------------------------------- */
static void emit_config_text(line_t *l, const wlj_config_t *config, uint16_t preset_steps)
{
    if (config == NULL) {
        put_str(l, "bad:");
        put_u32(l, preset_steps);
        return;
    }
    put_u32(l, config->revs);
    put_str(l, "rev,");
    put_str(l, config->air_fitted ? "air," : "noair,");
    put_str(l, config->float_fitted ? "float" : "nofloat");
}

size_t wlj_config_text(const wlj_config_t *config_or_null, uint16_t preset_steps, char *buf,
                       size_t cap)
{
    if (config_or_null != NULL
        && (config_or_null->revs < WLJ_MIN_REVOLUTIONS
            || config_or_null->revs > WLJ_MAX_REVOLUTIONS)) {
        return 0u;
    }
    line_t measure = {buf, 0u, cap, 0u, false};
    emit_config_text(&measure, config_or_null, preset_steps);
    if (measure.len + 1u > cap) {
        return 0u;
    }
    line_t text = {buf, 0u, cap, 0u, true};
    emit_config_text(&text, config_or_null, preset_steps);
    buf[text.len] = '\0';
    return text.len;
}

static void emit_line(line_t *l, const wlj_report_t *r, const char *fw)
{
    put_str(l, "JUICER seq=");
    put_u32(l, r->seq);
    put_str(l, r->armed ? " armed=1 why=" : " armed=0 why=");
    put_why(l, r->why);
    put_str(l, " vbat=");
    put_volts(l, r->vbat_mv);
    put_str(l, " packs=");
    put_volts(l, r->pack_a_mv);
    put_char(l, ',');
    put_volts(l, r->pack_b_mv);
    put_str(l, " revs=");
    put_u32(l, r->revs);
    put_str(l, " ovf=");
    put_u32(l, r->ovf);
    if (r->ovf_stuck) {
        put_str(l, ",stuck");
    }
    put_str(l, " gen=");
    put_u32(l, r->gen);
    put_str(l, " fw=");
    put_str(l, fw);
    put_str(l, " cfg=");
    put_str(l, r->cfg);
    uint8_t crc = l->crc; /* over every byte before " *" */
    put_str(l, " *");
    put_hex2(l, crc);
    put_str(l, "\r\n");
}

size_t wlj_format_report(const wlj_report_t *r, const char *fw, char *buf, size_t cap)
{
    if (!report_valid(r, fw)) {
        return 0u;
    }
    if (cap < WLJ_REPORT_MAX_LEN) {
        /* A small buffer: measure first, so a line that does not fit writes nothing. */
        line_t measure = {buf, 0u, cap, 0u, false};
        emit_line(&measure, r, fw);
        if (measure.len > cap) {
            return 0u;
        }
    }
    line_t line = {buf, 0u, cap, 0u, true};
    emit_line(&line, r, fw);
    /* Unreachable for a valid report (none is longer than WLJ_REPORT_MAX_LEN); kept so that
     * nothing past cap is ever written or returned. */
    if (line.len > cap || line.len > WLJ_REPORT_MAX_LEN) {
        return 0u;
    }
    return line.len;
}
