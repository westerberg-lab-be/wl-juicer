/* firmware/core/wlj_report.c -- the status line. Mirrors wl_xreward/status_link.py (its module
 * docstring is the line's contract):
 *
 *   JUICER seq=<u32> armed=<0|1> why=<none|names> vbat=<V.VV|none> packs=<A>,<B>
 *   revs=<u32>[,unsaved] ovf=<u32>[,stuck] gen=<0-7> fw=<version> cfg=<text> *HH\r\n
 *
 * No printf: integers are formatted by hand, and without a divide (the Cortex-M0+ has none). A
 * line that does not fit writes nothing at all.
 *
 * Two formatters (Task 13 review 1, I-2; ruling F-R24). wlj_format_report formats a whole line at
 * once, as status_link.format_status_line does; the host's wlj_tick no longer calls it, and the
 * tests hold it to the Python on every report vector. The report half (the end of this file)
 * formats the line a policy half has snapshotted, a chunk of bytes a call, with bounded work a
 * byte: formatting a line is about 1 ms of work at 16 MHz, and the platform's pass has 250 us
 * after its write, so the line is spread over the passes after the tick that produced it. The
 * CRC-8 is a 256-entry table, one lookup a character. firmware/tools/wcet.py bounds both halves'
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

/* Decimal without a divide (ruling F-R24). A digit is the multiples 8, 4, 2 and 1 of its power of
 * ten taken off greedily: no loop, and exact for any value under 16 times the power (a digit is
 * at most 9). 8 x 10^9 does not fit a uint32, and a uint32 is under 4.3 x 10^9, so the top
 * power's digit (at most 4) skips the 8. tests/test_c_core_pure.py holds the line, the config
 * text and every number in them to the Python's on every vector. */
static const uint32_t POW10[10] = {1u,      10u,      100u,      1000u,      10000u,
                                   100000u, 1000000u, 10000000u, 100000000u, 1000000000u};

/* The index of v's leading power of ten (0 for v < 10), by halving: the index is in [0, 4] or,
 * from 10^5 up, [5, 9] (a uint32 is under 10^10); three more tests narrow it to one. No loop. */
static uint32_t leading_power(uint32_t v)
{
    uint32_t p = v >= POW10[5] ? 5u : 0u;
    if (v >= POW10[p + 2u]) {
        p += 2u;
    }
    if (v >= POW10[p + 1u]) {
        p += 1u;
    }
    if (v >= POW10[p + 1u]) {
        p += 1u;
    }
    return p;
}

/* The digit of *v at POW10[p], and *v less it. *v < 10 * POW10[p] (or p is 9). */
static char take_digit(uint32_t *v, uint32_t p)
{
    uint32_t one = POW10[p];
    uint32_t d = 0u;
    if (p < 9u && *v >= one << 3) {
        *v -= one << 3;
        d += 8u;
    }
    if (*v >= one << 2) {
        *v -= one << 2;
        d += 4u;
    }
    if (*v >= one << 1) {
        *v -= one << 1;
        d += 2u;
    }
    if (*v >= one) {
        *v -= one;
        d += 1u;
    }
    return (char)('0' + d);
}

static void put_u32(line_t *l, uint32_t v)
{
    uint32_t p = leading_power(v);
    for (;;) {
        put_char(l, take_digit(&v, p));
        if (p == 0u) {
            return;
        }
        p--;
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
static const char *const WHY_NAMES[WLJ_REASONS] = {
    "air", "float", "battery", "preset", "gate", "announcing", "stall", "limit", "prime"};

static void put_why(line_t *l, uint32_t why)
{
    if (why == 0u) {
        put_str(l, "none");
        return;
    }
    bool first = true;
    for (uint32_t k = 0u; k < WLJ_REASONS; k++) {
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
/* [0-9A-Za-z.+_-]: FW_CHARS[c] is 1 for those ASCII codes, one lookup a character (Task 13
 * review 1, I-2). tests/test_c_core_pure.py tries all 256 bytes against the Python's FW_VERSION
 * pattern. */
static const uint8_t FW_CHARS[128] = {
    0u, 0u, 0u, 0u, 0u, 0u, 0u, 0u, 0u, 0u, 0u, 0u, 0u, 0u, 0u, 0u,
    0u, 0u, 0u, 0u, 0u, 0u, 0u, 0u, 0u, 0u, 0u, 0u, 0u, 0u, 0u, 0u,
    0u, 0u, 0u, 0u, 0u, 0u, 0u, 0u, 0u, 0u, 0u, 1u, 0u, 1u, 1u, 0u,
    1u, 1u, 1u, 1u, 1u, 1u, 1u, 1u, 1u, 1u, 0u, 0u, 0u, 0u, 0u, 0u,
    0u, 1u, 1u, 1u, 1u, 1u, 1u, 1u, 1u, 1u, 1u, 1u, 1u, 1u, 1u, 1u,
    1u, 1u, 1u, 1u, 1u, 1u, 1u, 1u, 1u, 1u, 1u, 0u, 0u, 0u, 0u, 1u,
    0u, 1u, 1u, 1u, 1u, 1u, 1u, 1u, 1u, 1u, 1u, 1u, 1u, 1u, 1u, 1u,
    1u, 1u, 1u, 1u, 1u, 1u, 1u, 1u, 1u, 1u, 1u, 0u, 0u, 0u, 0u, 0u,
};

static bool fw_char_ok(char c)
{
    uint8_t u = (uint8_t)c;
    return u < 128u && FW_CHARS[u] != 0u;
}

bool wlj_fw_version_fits(const char *fw)
{
    if (fw == NULL) {
        return false;
    }
    for (size_t n = 0u; n <= WLJ_FW_VERSION_MAX_LEN; n++) {
        char c = fw[n];
        if (c == '\0') {
            return n >= 1u;
        }
        if (!fw_char_ok(c)) {
            return false;
        }
    }
    return false; /* WLJ_FW_VERSION_MAX_LEN characters and no NUL: too long */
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

bool wlj_report_fields_ok(const wlj_report_t *r)
{
    return r->why < (1u << WLJ_REASONS) && !(r->armed && r->why != 0u) && figure_ok(r->vbat_mv)
           && figure_ok(r->pack_a_mv) && figure_ok(r->pack_b_mv);
}

bool wlj_report_valid(const wlj_report_t *r, const char *fw)
{
    return wlj_report_fields_ok(r) && r->gen <= WLJ_POLICY_GENERATION_MAX
           && wlj_fw_version_fits(fw) && cfg_valid(r->cfg);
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

/* Appends the NUL-terminated literal `lit` at buf[n]; the new length. */
static size_t append(char *buf, size_t n, const char *lit)
{
    while (*lit != '\0') {
        buf[n] = *lit;
        n++;
        lit++;
    }
    return n;
}

/* The tick's config_text (ruling F-R24: the policy half's, so its own short path): straight into
 * an array that holds the longest text and its NUL (tests/test_c_core_pure.py), with no measure
 * and no CRC. wlj_config_text calls it for any buffer that large, so every test of that function
 * at WLJ_CFG_TEXT_CAP holds this one to the Python's config_text. */
size_t wlj_config_text_whole(const wlj_config_t *config_or_null, uint16_t preset_steps,
                             char buf[WLJ_CFG_TEXT_CAP])
{
    size_t n;
    if (config_or_null == NULL) {
        n = append(buf, 0u, "bad:");
        uint32_t v = preset_steps; /* under 10^5: at most 5 digits */
        uint32_t p = leading_power(v);
        for (;;) {
            buf[n] = take_digit(&v, p);
            n++;
            if (p == 0u) {
                break;
            }
            p--;
        }
    } else {
        if (config_or_null->revs < WLJ_MIN_REVOLUTIONS
            || config_or_null->revs > WLJ_MAX_REVOLUTIONS) {
            return 0u;
        }
        buf[0] = (char)('0' + config_or_null->revs); /* one digit: 1..4 */
        n = append(buf, 1u, "rev,");
        n = append(buf, n, config_or_null->air_fitted ? "air," : "noair,");
        n = append(buf, n, config_or_null->float_fitted ? "float" : "nofloat");
    }
    buf[n] = '\0'; /* n <= 18: "4rev,noair,nofloat", or "bad:" and 5 digits */
    return n;
}

size_t wlj_config_text(const wlj_config_t *config_or_null, uint16_t preset_steps, char *buf,
                       size_t cap)
{
    if (cap >= WLJ_CFG_TEXT_CAP) {
        return wlj_config_text_whole(config_or_null, preset_steps, buf);
    }
    if (config_or_null != NULL
        && (config_or_null->revs < WLJ_MIN_REVOLUTIONS
            || config_or_null->revs > WLJ_MAX_REVOLUTIONS)) {
        return 0u;
    }
    /* A small buffer: measure first, so a text that does not fit writes nothing. */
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
    if (r->revs_unsaved) {
        put_str(l, ",unsaved");
    }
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
    if (!wlj_report_valid(r, fw)) {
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

/* ==== the report half: one line, a chunk at a time (ruling F-R24) ========================= */
/* The line is a fixed list of items, each a text of at least one byte: a literal, one of two
 * literals, a number, a voltage, the why names, the fw and cfg texts, the CRC. A byte is the next
 * byte of the current item's text, the next digit of its number, or the first byte of the next
 * why name or the next item: never more than one item's start per byte, so the work a byte
 * costs is bounded on its own (firmware/tools/wcet.py) and any chunk size gives the same bytes.
 * Every snapshot reaching here has passed wlj_report_valid (wlj_tick_policy takes no other), so
 * the line is at most WLJ_REPORT_MAX_LEN bytes and every loop's count below holds. */
enum {
    ITEM_LIT,    /* lit */
    ITEM_CHOOSE, /* alt if the snapshot's flag `field` is set, else lit */
    ITEM_U32,    /* the uint32 `field`, in decimal */
    ITEM_VOLTS,  /* the figure `field`: V.VV, or none */
    ITEM_WHY,    /* the why names, comma-separated, or none */
    ITEM_FW,     /* the build's fw text */
    ITEM_CFG,    /* the snapshot's cfg text */
    ITEM_STAR,   /* lit (" *"), the CRC taken before it */
    ITEM_HEX     /* that CRC, two upper-case hex digits */
};
enum { F_SEQ, F_REVS, F_OVF, F_GEN, F_VBAT, F_PACK_A, F_PACK_B, F_ARMED, F_STUCK, F_UNSAVED };

typedef struct {
    uint8_t kind;
    uint8_t field;
    const char *lit;
    const char *alt;
} item_t;

/* JUICER seq=<u32> armed=<0|1> why=<..> vbat=<..> packs=<A>,<B> revs=<u32>[,unsaved]
 * ovf=<u32>[,stuck] gen=<0-7> fw=<version> cfg=<text> *HH\r\n, as emit_line writes it. */
static const item_t ITEMS[] = {
    {ITEM_LIT, 0u, "JUICER seq=", NULL},
    {ITEM_U32, F_SEQ, NULL, NULL},
    {ITEM_CHOOSE, F_ARMED, " armed=0 why=", " armed=1 why="},
    {ITEM_WHY, 0u, NULL, NULL},
    {ITEM_LIT, 0u, " vbat=", NULL},
    {ITEM_VOLTS, F_VBAT, NULL, NULL},
    {ITEM_LIT, 0u, " packs=", NULL},
    {ITEM_VOLTS, F_PACK_A, NULL, NULL},
    {ITEM_LIT, 0u, ",", NULL},
    {ITEM_VOLTS, F_PACK_B, NULL, NULL},
    {ITEM_LIT, 0u, " revs=", NULL},
    {ITEM_U32, F_REVS, NULL, NULL},
    {ITEM_CHOOSE, F_UNSAVED, " ovf=", ",unsaved ovf="},
    {ITEM_U32, F_OVF, NULL, NULL},
    {ITEM_CHOOSE, F_STUCK, " gen=", ",stuck gen="},
    {ITEM_U32, F_GEN, NULL, NULL},
    {ITEM_LIT, 0u, " fw=", NULL},
    {ITEM_FW, 0u, NULL, NULL},
    {ITEM_LIT, 0u, " cfg=", NULL},
    {ITEM_CFG, 0u, NULL, NULL},
    {ITEM_STAR, 0u, " *", NULL},
    {ITEM_HEX, 0u, NULL, NULL},
    {ITEM_LIT, 0u, "\r\n", NULL},
};
#define ITEM_COUNT (sizeof ITEMS / sizeof ITEMS[0])

/* WHY_NAMES with the comma that goes before every name but the first. */
static const char *const WHY_NAMES_AFTER[WLJ_REASONS] = {
    ",air", ",float", ",battery", ",preset", ",gate", ",announcing", ",stall", ",limit", ",prime"};

static const char *const NO_TEXT = "";

/* The selections below compare ranges as well as values: a chain of three or more equality
 * tests of one variable becomes a jump table through __gnu_thumb1_case_uqi, a call outside the
 * core and an indirect branch that firmware/tools/wcet.py refuses. */
static uint32_t number_field(const wlj_report_t *r, uint8_t field)
{
    if (field < F_OVF) {
        return field == F_SEQ ? r->seq : r->revs;
    }
    return field == F_OVF ? r->ovf : r->gen;
}

static int32_t figure_field(const wlj_report_t *r, uint8_t field)
{
    if (field == F_VBAT) {
        return r->vbat_mv;
    }
    if (field == F_PACK_A) {
        return r->pack_a_mv;
    }
    return r->pack_b_mv;
}

/* The lowest set bit of a why word (0..8); the word is not 0. By halving, no loop. */
static uint32_t lowest_why(uint32_t why)
{
    if ((why & 0xFFu) == 0u) {
        return 8u;
    }
    uint32_t k = 0u;
    if ((why & 0xFu) == 0u) {
        why >>= 4;
        k = 4u;
    }
    if ((why & 3u) == 0u) {
        why >>= 2;
        k += 2u;
    }
    return (why & 1u) != 0u ? k : k + 1u;
}

/* vbat_text: V.VV truncated (mv at most WLJ_VBAT_LINE_MAX_MV, so one digit before the point),
 * or none. The digits of mv at 10^3, 10^2 and 10^1, a point after the first, one a byte. */
static void start_volts(wlj_line_t *l, int32_t mv)
{
    if (mv < 0) {
        l->str = "none";
        return;
    }
    l->value = (uint32_t)mv;
    l->power = 3u;
    l->last_power = 1u;
    l->point = true;
    l->digits = true;
}

static void start_item(wlj_line_t *l)
{
    const item_t *it = &ITEMS[l->item];
    l->item++;
    uint8_t kind = it->kind;
    if (kind <= ITEM_CHOOSE) {
        bool flag = it->field == F_ARMED ? l->r.armed
                    : it->field == F_STUCK ? l->r.ovf_stuck
                                           : l->r.revs_unsaved;
        l->str = (kind == ITEM_CHOOSE && flag) ? it->alt : it->lit;
    } else if (kind <= ITEM_VOLTS) {
        if (kind == ITEM_U32) {
            l->value = number_field(&l->r, it->field);
            l->power = (uint8_t)leading_power(l->value);
            l->last_power = 0u;
            l->point = false;
            l->digits = true;
        } else {
            start_volts(l, figure_field(&l->r, it->field));
        }
    } else if (kind == ITEM_WHY) {
        if (l->r.why == 0u) {
            l->str = "none";
        } else {
            uint32_t why = l->r.why;
            l->str = WHY_NAMES[lowest_why(why)];
            l->why_rest = (uint16_t)(why & (why - 1u)); /* without its lowest bit */
        }
    } else if (kind <= ITEM_CFG) {
        l->str = kind == ITEM_FW ? l->fw : l->r.cfg;
    } else if (kind == ITEM_STAR) {
        l->line_crc = l->crc; /* over every byte before " *" */
        l->str = it->lit;
    } else {
        static const char HEX[16] = {'0', '1', '2', '3', '4', '5', '6', '7',
                                     '8', '9', 'A', 'B', 'C', 'D', 'E', 'F'};
        l->tmp[0] = HEX[(l->line_crc >> 4) & 0xFu];
        l->tmp[1] = HEX[l->line_crc & 0xFu];
        l->tmp[2] = '\0';
        l->str = l->tmp;
    }
}

static char next_digit(wlj_line_t *l)
{
    char c = take_digit(&l->value, l->power);
    if (l->power == l->last_power) {
        l->digits = false;
    } else {
        if (l->point) {
            l->str = "."; /* a voltage's point, after its first digit; the digits go on after it */
            l->point = false;
        }
        l->power--;
    }
    return c;
}

/* The line's next byte. Called only while bytes remain (line_done is false). */
static char next_byte(wlj_line_t *l)
{
    if (*l->str == '\0') {
        if (!l->digits) {
            if (l->why_rest != 0u) {
                uint32_t why = l->why_rest;
                l->str = WHY_NAMES_AFTER[lowest_why(why)];
                l->why_rest = (uint16_t)(why & (why - 1u));
            } else {
                start_item(l);
            }
        }
        if (l->digits) {
            return next_digit(l);
        }
    }
    return *l->str++;
}

static bool line_done(const wlj_line_t *l)
{
    return l->item == ITEM_COUNT && *l->str == '\0' && !l->digits;
}

/* One byte onto the line; the line is formatted after its last. */
static void format_byte(wlj_line_t *l)
{
    if (l->len >= WLJ_REPORT_MAX_LEN) {
        /* Unreachable: a valid snapshot's line is at most WLJ_REPORT_MAX_LEN bytes. Kept so that
         * nothing past the buffer is written. */
        l->phase = WLJ_LINE_FORMATTED;
        return;
    }
    char c = next_byte(l);
    l->crc = crc8_byte(l->crc, (uint8_t)c);
    l->buf[l->len] = c;
    l->len++;
    if (line_done(l)) {
        l->phase = WLJ_LINE_FORMATTED;
    }
}

void wlj_line_begin(wlj_line_t *l, const char *fw)
{
    l->fw = fw;
    l->item = 0u;
    l->str = NO_TEXT;
    l->value = 0u;
    l->power = 0u;
    l->last_power = 0u;
    l->point = false;
    l->digits = false;
    l->why_rest = 0u;
    l->crc = 0u;
    l->line_crc = 0u;
    l->len = 0u;
    l->phase = WLJ_LINE_FORMATTING;
}

void wlj_report_format(wlj_line_t *l, size_t chunk)
{
    for (size_t k = 0u; k < chunk && l->phase == WLJ_LINE_FORMATTING; k++) {
        format_byte(l);
    }
}

void wlj_report_step(wlj_line_t *l, size_t sent)
{
    if (l->phase == WLJ_LINE_FORMATTING) {
        uint32_t k = WLJ_REPORT_CHUNK; /* tested at the end, so wcet.py counts five bytes, not six */
        do {
            format_byte(l);
            k--;
        } while (k != 0u && l->phase == WLJ_LINE_FORMATTING);
    } else if (l->phase == WLJ_LINE_FORMATTED && sent >= l->len) {
        l->phase = WLJ_LINE_IDLE;
    }
}

size_t wlj_sizeof_line(void) { return sizeof(wlj_line_t); }

uint8_t wlj_line_phase(const wlj_line_t *l) { return l->phase; }

size_t wlj_line_len(const wlj_line_t *l) { return l->len; }

const char *wlj_line_text(const wlj_line_t *l) { return l->buf; }

wlj_report_t *wlj_line_report(wlj_line_t *l) { return &l->r; }
