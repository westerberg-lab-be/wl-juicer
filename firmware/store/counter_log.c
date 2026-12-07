/* firmware/store/counter_log.c -- the wear-levelled counter log (plan 2026-11-07 Task 15).
 * counter_log.h is the format and the contract; firmware/tools/counter_log.py reads the same
 * bytes. */
#include "counter_log.h"

#define SLOTS_MIN 2u
#define SLOTS_MAX 256u /* seq is a u8 */
#define ERASED_BYTE 0xFFu

typedef struct {
    uint32_t value;
    uint8_t type;
    bool readable; /* no ECC error on its read */
    bool erased;   /* all 8 bytes 0xFF, read without error */
    bool valid;    /* check and seq agree */
} slot_t;

uint16_t wlj_log_crc16(const uint8_t *data, size_t len)
{
    uint16_t crc = 0xFFFFu;
    for (size_t i = 0u; i < len; i++) {
        crc = (uint16_t)(crc ^ (uint16_t)((uint16_t)data[i] << 8));
        for (uint8_t bit = 0u; bit < 8u; bit++) {
            crc = (crc & 0x8000u) != 0u ? (uint16_t)((uint16_t)(crc << 1) ^ 0x1021u)
                                        : (uint16_t)(crc << 1);
        }
    }
    return crc;
}

static void encode(uint8_t out[WLJ_LOG_RECORD_BYTES], uint8_t type, uint8_t seq, uint32_t value)
{
    out[0] = (uint8_t)value;
    out[1] = (uint8_t)(value >> 8);
    out[2] = (uint8_t)(value >> 16);
    out[3] = (uint8_t)(value >> 24);
    out[4] = type;
    out[5] = seq;
    uint16_t check = wlj_log_crc16(out, 6u);
    out[6] = (uint8_t)check;
    out[7] = (uint8_t)(check >> 8);
}

uint64_t wlj_log_record(uint8_t type, uint8_t seq, uint32_t value)
{
    uint8_t b[WLJ_LOG_RECORD_BYTES];
    encode(b, type, seq, value);
    uint64_t v = 0u;
    for (uint8_t i = WLJ_LOG_RECORD_BYTES; i > 0u; i--) {
        v = (v << 8) | b[i - 1u];
    }
    return v;
}

static uint32_t slots_per_page(const wlj_flash_ops_t *ops)
{
    return ops->page_size / WLJ_LOG_RECORD_BYTES;
}

static const uint8_t *slot_ptr(const wlj_flash_ops_t *ops, uint8_t page, uint32_t slot)
{
    return ops->base + (uint32_t)page * ops->page_size + slot * WLJ_LOG_RECORD_BYTES;
}

static uint32_t flash_addr(const uint8_t *p)
{
    return (uint32_t)(uintptr_t)p;
}

static void read_slot(const wlj_flash_ops_t *ops, uint8_t page, uint32_t slot, slot_t *s)
{
    const volatile uint8_t *p = slot_ptr(ops, page, slot);
    uint8_t b[WLJ_LOG_RECORD_BYTES];
    bool erased = true;
    for (uint8_t i = 0u; i < WLJ_LOG_RECORD_BYTES; i++) {
        b[i] = p[i];
        erased = erased && b[i] == ERASED_BYTE;
    }
    s->readable = ops->read_failed == NULL
                  || !ops->read_failed(ops->ctx, flash_addr(slot_ptr(ops, page, slot)));
    s->erased = s->readable && erased;
    s->value = (uint32_t)b[0] | (uint32_t)b[1] << 8 | (uint32_t)b[2] << 16 | (uint32_t)b[3] << 24;
    s->type = b[4];
    uint16_t check = (uint16_t)(b[6] | (uint16_t)b[7] << 8);
    s->valid = s->readable && !erased && b[5] == (uint8_t)slot && check == wlj_log_crc16(b, 6u);
}

static bool header_of(const wlj_flash_ops_t *ops, uint8_t page, uint32_t *generation)
{
    slot_t s;
    read_slot(ops, page, 0u, &s);
    if (s.valid && s.type == WLJ_LOG_TYPE_HEADER) {
        *generation = s.value;
        return true;
    }
    return false;
}

/* A record of one of the three types becomes the latest of its type; any other is ignored. */
static void note(wlj_log_latest_t *l, uint8_t type, uint32_t value)
{
    if (type == WLJ_LOG_TYPE_REVS) {
        l->has_revs = true;
        l->revs = value;
    } else if (type == WLJ_LOG_TYPE_SEMVER) {
        l->has_semver = true;
        l->semver = value;
    } else if (type == WLJ_LOG_TYPE_GIT) {
        l->has_git = true;
        l->git = value;
    }
}

static void no_latest(wlj_log_latest_t *l)
{
    l->has_revs = false;
    l->has_semver = false;
    l->has_git = false;
    l->revs = 0u;
    l->semver = 0u;
    l->git = 0u;
}

int wlj_log_mount(wlj_log_t *log, const wlj_flash_ops_t *ops, wlj_log_contents_t *out)
{
    /* Field by field: a whole-struct zeroing compiles to memset, which a libc-less image lacks. */
    log->ops = ops;
    log->mounted = false;
    log->has_page = false;
    log->page = 0u;
    log->generation = 0u;
    log->next = 0u;
    log->pad_pending = false;
    no_latest(&log->latest);
    out->revs = 0u;
    out->fw_semver = 0u;
    out->fw_git = 0u;
    out->fw_known = false;
    uint32_t slots = ops->page_size / WLJ_LOG_RECORD_BYTES;
    if (ops->page_size % WLJ_LOG_RECORD_BYTES != 0u || slots < SLOTS_MIN || slots > SLOTS_MAX) {
        return WLJ_LOG_EARG;
    }
    log->mounted = true;
    log->next = slots; /* no page current: the first append rolls over */
    uint32_t gen[WLJ_LOG_PAGES];
    bool valid[WLJ_LOG_PAGES];
    for (uint8_t p = 0u; p < WLJ_LOG_PAGES; p++) {
        valid[p] = header_of(ops, p, &gen[p]);
    }
    if (!valid[0] && !valid[1]) {
        return WLJ_LOG_OK;
    }
    uint8_t page = (uint8_t)((valid[0] && (!valid[1] || gen[0] >= gen[1])) ? 0u : 1u);
    log->has_page = true;
    log->page = page;
    log->generation = gen[page];
    /* Every slot is looked at. An erased slot before the last written one is a program that
     * failed and left it so (counter_log.h, a failed write), and the records after it stand.
     * The slot after the last that is not erased is the GUARD: it may be a program cut so early
     * that it reads erased while its ECC bits are part-written. The first append after this
     * mount fills it with the pad, then writes its record past it (Task 15 review 1, M-1;
     * ruling F-R28; counter_log.h). */
    uint32_t last = 0u; /* the header */
    for (uint32_t k = 1u; k < slots; k++) {
        slot_t s;
        read_slot(ops, page, k, &s);
        if (!s.erased) {
            last = k;
        }
        if (!s.valid) {
            continue;
        }
        note(&log->latest, s.type, s.value);
    }
    log->next = last + 1u;
    log->pad_pending = log->next < slots;
    const wlj_log_latest_t *l = &log->latest;
    out->revs = l->has_revs ? l->revs : 0u;
    out->fw_known = l->has_semver && l->has_git;
    out->fw_semver = out->fw_known ? l->semver : 0u;
    out->fw_git = out->fw_known ? l->git : 0u;
    return WLJ_LOG_OK;
}

static int program(const wlj_flash_ops_t *ops, uint8_t page, uint32_t slot, uint8_t type,
                   uint32_t value)
{
    uint64_t v = wlj_log_record(type, (uint8_t)slot, value);
    return ops->program64(ops->ctx, flash_addr(slot_ptr(ops, page, slot)), v) == 0
               ? WLJ_LOG_OK
               : WLJ_LOG_EFLASH;
}

/* Erase the other page; the latest R, S and G (the new record among them) into slots 1..; the
 * header, generation + 1, last. Commits to *log only once the header is written. */
static int roll_over(wlj_log_t *log, const wlj_log_latest_t *latest)
{
    const wlj_flash_ops_t *ops = log->ops;
    uint8_t page = log->has_page ? (uint8_t)(1u - log->page) : 0u;
    uint32_t generation = log->has_page ? log->generation + 1u : 1u;
    if (ops->erase_page(ops->ctx, flash_addr(slot_ptr(ops, page, 0u))) != 0) {
        return WLJ_LOG_EFLASH;
    }
    uint32_t slot = 1u;
    if (latest->has_revs) {
        if (program(ops, page, slot++, WLJ_LOG_TYPE_REVS, latest->revs) != WLJ_LOG_OK) {
            return WLJ_LOG_EFLASH;
        }
    }
    if (latest->has_semver) {
        if (program(ops, page, slot++, WLJ_LOG_TYPE_SEMVER, latest->semver) != WLJ_LOG_OK) {
            return WLJ_LOG_EFLASH;
        }
    }
    if (latest->has_git) {
        if (program(ops, page, slot++, WLJ_LOG_TYPE_GIT, latest->git) != WLJ_LOG_OK) {
            return WLJ_LOG_EFLASH;
        }
    }
    if (program(ops, page, 0u, WLJ_LOG_TYPE_HEADER, generation) != WLJ_LOG_OK) {
        return WLJ_LOG_EFLASH;
    }
    log->latest = *latest;
    log->has_page = true;
    log->page = page;
    log->generation = generation;
    log->next = slot;
    log->pad_pending = false; /* a page this boot erased has no cut program in it */
    return WLJ_LOG_OK;
}

int wlj_log_append(wlj_log_t *log, uint8_t type, uint32_t value)
{
    if (!log->mounted
        || (type != WLJ_LOG_TYPE_REVS && type != WLJ_LOG_TYPE_SEMVER
            && type != WLJ_LOG_TYPE_GIT)) {
        return WLJ_LOG_EARG;
    }
    wlj_log_latest_t latest = log->latest;
    note(&latest, type, value);
    if (log->has_page && log->pad_pending) {
        /* The guard slot, once a boot: all zeros, which a slot never reads as when erased or
         * valid, and which RM0454 Sec.3.3.8 allows over any earlier, part-written, content. Its
         * result does not matter: the slot is spent either way. */
        log->pad_pending = false;
        (void)log->ops->program64(log->ops->ctx,
                                  flash_addr(slot_ptr(log->ops, log->page, log->next)), 0u);
        log->next++;
    }
    if (!log->has_page || log->next >= slots_per_page(log->ops)) {
        return roll_over(log, &latest);
    }
    uint32_t slot = log->next;
    log->next = slot + 1u; /* spent, whether the program takes or not */
    if (program(log->ops, log->page, slot, type, value) != WLJ_LOG_OK) {
        return WLJ_LOG_EFLASH;
    }
    log->latest = latest;
    return WLJ_LOG_OK;
}

/* ---- the identity (R3) ------------------------------------------------------------------- */

static bool is_digit(char c)
{
    return c >= '0' && c <= '9';
}

static int hex_value(char c)
{
    if (is_digit(c)) {
        return c - '0';
    }
    if (c >= 'a' && c <= 'f') {
        return c - 'a' + 10;
    }
    if (c >= 'A' && c <= 'F') {
        return c - 'A' + 10;
    }
    return -1;
}

/* One decimal part of M.m.p at *p, saturating at `max`; false if it has no digit. */
static bool part(const char **p, uint32_t max, uint32_t *out)
{
    const char *s = *p;
    uint32_t v = 0u;
    if (!is_digit(*s)) {
        return false;
    }
    while (is_digit(*s)) {
        v = v * 10u + (uint32_t)(*s - '0');
        if (v > max) {
            v = max;
        }
        s++;
    }
    *p = s;
    *out = v;
    return true;
}

void wlj_log_fw_identity(const char *version, uint32_t *semver, uint32_t *git)
{
    uint32_t major = 0u, minor = 0u, patch = 0u;
    const char *s = version;
    *semver = 0u;
    if (part(&s, 0xFFFFu, &major) && *s++ == '.' && part(&s, 0xFFu, &minor) && *s++ == '.'
        && part(&s, 0xFFu, &patch)) {
        *semver = major << 16 | minor << 8 | patch;
    }
    const char *plus = NULL;
    for (const char *c = version; *c != '\0'; c++) {
        if (*c == '+') {
            plus = c;
        }
    }
    *git = 0u;
    if (plus != NULL) {
        uint32_t v = 0u;
        for (uint8_t i = 1u; i <= 7u; i++) {
            int h = hex_value(plus[i]); /* stops at the NUL: it is no hex digit */
            if (h < 0) {
                return;
            }
            v = v << 4 | (uint32_t)h;
        }
        *git = v & WLJ_LOG_GIT_MASK;
    }
}

size_t wlj_sizeof_log(void)
{
    return sizeof(wlj_log_t);
}

size_t wlj_sizeof_flash_ops(void)
{
    return sizeof(wlj_flash_ops_t);
}

size_t wlj_sizeof_log_contents(void)
{
    return sizeof(wlj_log_contents_t);
}
