/* firmware/store/counter_log.h -- the wear-levelled counter log (plan 2026-11-07 Task 15).
 *
 * Two flash pages (the image's last two, 0x0800 F000-0x0800 FFFF, juicer.ld's __counter_log_start
 * and __counter_log_end) hold the pump's revolution count since the last tube reset and the
 * identity of the firmware that last booted (R3). firmware/tools/counter_log.py reads the same
 * bytes (decode_counter_log), and tests/test_counter_log.py holds the two to each other on every
 * image a power cut can leave.
 *
 * THE RECORD. 8 bytes, one double word, little-endian:
 *     value u32 | type u8 | seq u8 | check u16
 * type is 'H' (the page's header: value = its rollover generation), 'R' (revolutions), 'S' (the
 * firmware's semver, major<<16 | minor<<8 | patch) or 'G' (its 28-bit git hash); seq is the
 * record's slot in its page (0..255), so a double word that is not where it was written fails;
 * check is CRC-16/CCITT-FALSE (poly 0x1021, init 0xFFFF, no reflection, no final XOR) over the
 * first 6 bytes.
 *
 * THE PAGE. Slot 0 is the header; slots 1..255 hold records in the order they were written, and
 * every slot after the last written is erased (0xFF in all 8 bytes).
 *
 * MOUNT. The page with a valid header and the highest generation is current (a tie, which no
 * sequence of writes makes, goes to the lower page). Every one of its slots from 1 is read (the
 * brief stopped at the first erased slot; Task 15 reads them all, because a failed program can
 * leave a slot erased with later appends past it): an erased slot is skipped, and so is a slot
 * whose check or seq fails, or whose read raised a flash ECC error (a torn write); of the valid
 * records the last of each type wins. No valid header: nothing is stored. The count is 0 when no
 * valid R record exists (Task 12 review 1, M-6): an erased or torn word's 0xFFFFFFFF never reaches
 * wlj_init. The identity is known only when both an S and a G record are valid. A power cut
 * between a boot's S and G appends leaves a new S with the old G, an identity no build had: a dump
 * (counter_log.py) shows it until the next boot, which appends both again because the pair differs
 * from the build's.
 *
 * THE GUARD SLOT (Task 15 review 1, M-1; ruling F-R28). A program cut in its first moments can
 * leave a double word that reads all 0xFF while its ECC bits are part-written. Programmed again
 * (RM0454 Sec.3.3.8 refuses only a word that reads programmed), it could read back unreadable,
 * and a successful append would be lost. So the slot after the last that is not erased is never
 * given a record after a mount: the first append after a mount programs it with the PAD, a
 * double word of zeros (allowed over any content, Sec.3.3.8; never erased, never valid: its
 * check fails), and writes its record in the slot after. The pad makes the guard non-erased, so
 * a record cut in the slot after it is itself the guard at the next mount. It costs one slot a
 * boot that appends (Task 15's endurance test counts it). Residual: a pad whose program fails
 * leaving its slot erased, and then a cut that leaves the record's slot reading erased.
 *
 * APPEND. A record goes into the current page's next slot: the one after the last this boot
 * wrote, or, on the first append after a mount, the one after the padded guard (above). When none
 * is left (or no page is current), the log rolls over: it erases the other page, writes the
 * latest R (the new value, if the record is an R), S and G into slots 1, 2, 3, and writes the
 * page's header, generation + 1, LAST. A power cut before the header leaves the old page current,
 * whole, so a cut loses at most the append in flight. That is the only erase the log makes, and
 * the platform makes none but through it (tests/test_counter_log.py,
 * test_the_platform_erases_flash_only_through_the_log).
 *
 * RESIDUAL RISK, A HEADER LOST (Task 16 re-review 2, R2-I1; ruling F-R32 (2)). One double-bit ECC
 * error in one header word (ECC corrects a single bit) makes the newer page unmountable. MOUNT then
 * takes the older page, whose count is lower, and the next rollover erases the newer page and the
 * revolutions recorded since. It shows as a drop in the status line's `revs=` after a reset. The
 * format is unchanged for now; the bring-up review decides. flash.py refuses to start an image
 * over such a log (firmware/README.md), unless both bad bits lie in the word's ECC bits, which a
 * dump cannot see (Task 16 re-review 3, R3-M3); a reboot without it does not stop.
 *
 * A FAILED WRITE is reported, never retried here: wlj_log_append returns it, and the platform says
 * so on the status line (`revs=<n>,unsaved`, main.c) until an R append succeeds: the mark means
 * the count a reset would resume from is behind the one shown, so only a failed R append sets it;
 * a failed S or G append at boot is not reported, and is tried again at the next boot, which finds
 * the identity still differing. A failed program leaves its slot spent (the next append goes to
 * the slot after it); a failed rollover leaves the old page current, and the next append tries the
 * rollover again. Retry is "the next append": the core's next persist, at least 100 revolutions
 * later (REVS_PERSIST_EVERY), or the next boot.
 *
 * WHEN IT RUNS (the platform's contract, main.c): at boot, before the first tick, and on a pass
 * whose wlj_out_t.persist is set, after the write, the kick and the report step. The core sets
 * persist only on a tick that leaves no frame playing, so the log never stalls a frame (Task 4).
 * A persist due while a frame plays waits for the first tick that leaves none. There is no bound
 * on that wait: inputs that re-announce on every frame's last tick (a gate that closes once in
 * each frame, a DIP chattering) keep a frame playing on every tick (Task 4 review 1, H-1 (b);
 * tests/test_counter_log.py pins it). ARM_SW is low on every tick a frame plays, so no dose
 * steps meanwhile: only PRIME, PURGE, the index park or a tube reset move the count. RAM keeps
 * counting, and only an MCU reset during the wait loses what the wait held back.
 *
 * TIME. A page erase holds the CPU up to 40.0 ms, a double-word program up to 125 us (DS12991
 * Rev 6 Table 41), while it executes from flash (RM0454 Rev 5 Sec.3.3.6: "any attempt to read the
 * Flash memory stalls the bus"). One append is at most one erase and five programs (the first after a
 * mount pads its guard slot, then a rollover writes R, S, G and the header): 40.625 ms. tests/test_firmware_build.py bounds a persist pass's kick-to-kick inside the
 * watchdog's window (iwdg.c).
 *
 * C11, freestanding, like firmware/core: no header beyond the three, no libc, no allocation.
 */
#ifndef WLJ_COUNTER_LOG_H
#define WLJ_COUNTER_LOG_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define WLJ_LOG_RECORD_BYTES 8u
#define WLJ_LOG_PAGES 2u
#define WLJ_LOG_TYPE_HEADER 'H'
#define WLJ_LOG_TYPE_REVS 'R'
#define WLJ_LOG_TYPE_SEMVER 'S'
#define WLJ_LOG_TYPE_GIT 'G'
/* The git hash is 7 hex digits (Task 16's versions, `+<hash7>`): 28 bits. */
#define WLJ_LOG_GIT_MASK 0x0FFFFFFFu

/* Returns of the functions below. */
#define WLJ_LOG_OK 0
#define WLJ_LOG_EFLASH (-1) /* an erase or a program reported an error */
#define WLJ_LOG_EARG (-2)   /* a record type the log does not hold, or a log never mounted */

/* The flash, as the log sees it: the brief's five members, and read_failed. erase_page and
 * program64 return 0 on success and nonzero on any error; neither retries. `base` reads the log's
 * region, WLJ_LOG_PAGES pages of page_size bytes; erase_page takes the address of a page's first
 * byte, program64 the address of a double word, each as (uint32_t)(uintptr_t) of its pointer
 * into `base` (on the target, the flash address itself; a host model subtracts the low 32 bits
 * of `base`, modulo 2^32). read_failed is Task 15's addition to the brief's interface, and may be
 * NULL (a flash with no ECC): called once a slot's 8 bytes are read, with the slot's address, it
 * says whether that read raised a double ECC error (RM0454 Rev 5 Sec.3.3.3), and clears the
 * note. A program cut by a power loss can leave a double word whose ECC no longer matches, and on
 * the STM32G030 reading it raises the NMI. On the target these are flash.c's wlj_flash_*; on the
 * host, tests/test_counter_log.py's model. */
typedef struct {
    int (*erase_page)(void *ctx, uint32_t addr);
    int (*program64)(void *ctx, uint32_t addr, uint64_t v);
    const uint8_t *base;
    uint32_t page_size;
    void *ctx;
    bool (*read_failed)(void *ctx, uint32_t addr);
} wlj_flash_ops_t;

/* What the log holds. revs is 0 when no R record is valid. fw_semver and fw_git are 0 unless
 * fw_known. */
typedef struct {
    uint32_t revs;
    uint32_t fw_semver;
    uint32_t fw_git;
    bool fw_known;
} wlj_log_contents_t;

/* The latest record of each type, which a rollover copies. */
typedef struct {
    bool has_revs, has_semver, has_git;
    uint32_t revs, semver, git;
} wlj_log_latest_t;

typedef struct {
    const wlj_flash_ops_t *ops;
    bool mounted;
    bool has_page;    /* a page with a valid header is current */
    uint8_t page;     /* 0 or 1 */
    uint32_t generation;
    uint32_t next;    /* the current page's first unwritten slot (slots_per_page: full) */
    bool pad_pending; /* `next` is the guard slot the first append after a mount pads */
    wlj_log_latest_t latest;
} wlj_log_t;

/* Reads the region and fills *out (and *log, for the appends). WLJ_LOG_EARG for a page size
 * that is not a whole number of records between 2 and 256 slots. Writes nothing to the flash. */
int wlj_log_mount(wlj_log_t *log, const wlj_flash_ops_t *ops, wlj_log_contents_t *out);
/* Appends one record (type R, S or G), rolling over first if the page is full. WLJ_LOG_OK, or
 * WLJ_LOG_EFLASH on the first flash error (nothing more is written in that call), or
 * WLJ_LOG_EARG. */
int wlj_log_append(wlj_log_t *log, uint8_t type, uint32_t value);

/* The record's check: CRC-16/CCITT-FALSE over `len` bytes. crc16("123456789") == 0x29B1. */
uint16_t wlj_log_crc16(const uint8_t *data, size_t len);
/* The record for (type, seq, value), as the double word program64 writes. */
uint64_t wlj_log_record(uint8_t type, uint8_t seq, uint32_t value);
/* The identity R3 records, from the version text the build embeds (wlj_fw_id): the leading
 * M.m.p packed major<<16 | minor<<8 | patch (each part saturating at 0xFFFF, 0xFF, 0xFF; 0 if
 * the text does not start M.m.p), and the first 7 hex digits after the last '+' (0 if none).
 * counter_log.py's fw_identity is the same function. */
void wlj_log_fw_identity(const char *version, uint32_t *semver, uint32_t *git);
/* For the host's tests. */
size_t wlj_sizeof_log(void);
size_t wlj_sizeof_flash_ops(void);
size_t wlj_sizeof_log_contents(void);

#endif /* WLJ_COUNTER_LOG_H */
