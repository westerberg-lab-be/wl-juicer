/* firmware/core/wlj_report.c -- the status line. Mirrors wl_juicer/status_link.py (its module
 * docstring is the line's contract):
 *
 *   JUICER seq=<u32> armed=<0|1> why=<none|names> vbat=<V.VV|none> packs=<A>,<B> revs=<u32>
 *   ovf=<u32>[,stuck] gen=<0-7> fw=<version> cfg=<text> *HH\r\n
 *
 * No printf: integers are formatted by hand. A line is built in two passes over the same code,
 * the first only measuring it, so that a line that does not fit writes nothing at all. */
#include "wlj_core.h"

size_t wlj_sizeof_report(void) { return sizeof(wlj_report_t); }

size_t wlj_sizeof_report_cfg(void) { return sizeof(((wlj_report_t *)0)->cfg); }

static uint8_t crc8_byte(uint8_t crc, uint8_t byte)
{
    uint32_t c = (uint32_t)crc ^ byte;
    for (uint32_t k = 0u; k < 8u; k++) {
        c = (c & 0x80u) ? ((c << 1) ^ 0x07u) & 0xFFu : (c << 1) & 0xFFu;
    }
    return (uint8_t)c;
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
    char *buf;    /* written only when `write` */
    size_t len;
    uint8_t crc;
    bool write;
} line_t;

static void put_char(line_t *l, char c)
{
    if (l->write) {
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
    line_t measure = {buf, 0u, 0u, false};
    emit_config_text(&measure, config_or_null, preset_steps);
    if (measure.len + 1u > cap) {
        return 0u;
    }
    line_t text = {buf, 0u, 0u, true};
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
    line_t measure = {buf, 0u, 0u, false};
    emit_line(&measure, r, fw);
    if (measure.len > cap || measure.len > WLJ_REPORT_MAX_LEN) {
        return 0u;
    }
    line_t line = {buf, 0u, 0u, true};
    emit_line(&line, r, fw);
    return line.len;
}
