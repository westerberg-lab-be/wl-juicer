/* firmware/platform/g030/juicer.ld -- the STM32G030C8 image's memory map (plan 2026-11-07
 * Task 13).
 *
 * Figures, confirmed for Task 13 Step 1:
 *   - 64 KB of flash and 8 KB of SRAM: STM32G030C8 (DS12991 Rev 6 Sec.3.3-3.4 and the ordering
 *     code, "8 = 64 Kbytes").
 *   - Flash pages are 2 KB: RM0454 Rev 5 Sec.3.3.1 and Table 8 (p.54), 0x0800 0000-07FF is
 *     page 0 and 0x0800 F800-FFFF page 31; the erase unit is one page (Sec.3.3.7).
 *   - Page erase tERASE 22.0 ms typical, 40.0 ms max; 64-bit program 85 / 125 us: DS12991
 *     Table 41 (p.57). Endurance NEND 1 kcycle minimum at TA -40-85 C, retention 15 years at
 *     1 kcycle and 85 C: Table 42 (p.57). Task 15's wear-levelling is sized against 1000
 *     cycles a page.
 *   - The GPIOs reset to analog inputs (DS12991 Table 11 note; RM0454 Sec.6.4.1), so nothing
 *     the image does before main() drives a pin.
 *   - PA14 is also BOOT0, but the pin is read only when the nBOOT_SEL option bit is 0 (RM0454
 *     Sec.2.5, Table 7, p.51). ST ships nBOOT_SEL = 1, so the boot area is the nBOOT0 option
 *     bit's (main flash) and SWCLK cannot select the loader. An empty flash still boots the
 *     system-memory loader (the EMPTY check, Sec.2.5), as does every system reset after a first
 *     programming until a power-on reset or OBL_LAUNCH; the witness reads FAULT while it runs
 *     (ruling F-R18).
 *
 * The map:
 *   FLASH        0x0800 0000-0x0800 EFFF   60 KB, pages 0-29: the image
 *   COUNTER_LOG  0x0800 F000-0x0800 FFFF   4 KB, pages 30-31: Task 15's counter log, never
 *                                          loaded; __counter_log_start / __counter_log_end
 *   RAM          0x2000 0000-0x2000 1FFF   8 KB: .data, .bss, .noinit (kept.c), and at
 *                                          least 1 KB of stack
 *
 * The image's identity, wlj_fw_id (main.c), sits in .fw_id at the fixed address
 * WLJ_FW_ID_ADDR, right after the vector table, so the flash script finds it in the ELF's
 * symbol table at the same place in every build.
 */

ENTRY(Reset_Handler)

MEMORY
{
    FLASH (rx)      : ORIGIN = 0x08000000, LENGTH = 60K
    COUNTER_LOG (r) : ORIGIN = 0x0800F000, LENGTH = 4K
    RAM (rwx)       : ORIGIN = 0x20000000, LENGTH = 8K
}

WLJ_STACK_SIZE = 1024;
WLJ_FW_ID_ADDR = 0x080000C0;
WLJ_FW_ID_SIZE = 64;

_estack = ORIGIN(RAM) + LENGTH(RAM);
__counter_log_start = ORIGIN(COUNTER_LOG);
__counter_log_end = ORIGIN(COUNTER_LOG) + LENGTH(COUNTER_LOG);

SECTIONS
{
    .isr_vector ORIGIN(FLASH) :
    {
        KEEP(*(.isr_vector))
    } > FLASH

    .fw_id WLJ_FW_ID_ADDR :
    {
        __fw_id_start = .;
        KEEP(*(.fw_id))
        . = __fw_id_start + WLJ_FW_ID_SIZE;
    } > FLASH

    .text :
    {
        . = ALIGN(4);
        *(.text .text.*)
        *(.rodata .rodata.*)
        . = ALIGN(4);
    } > FLASH

    /* libgcc's division helpers carry unwind tables; nothing here unwinds. */
    .ARM.exidx :
    {
        *(.ARM.exidx* .gnu.linkonce.armexidx.*)
    } > FLASH

    .preinit_array : { KEEP(*(.preinit_array*)) } > FLASH
    .init_array : { KEEP(*(.init_array*)) } > FLASH
    .fini_array : { KEEP(*(.fini_array*)) } > FLASH

    .data :
    {
        . = ALIGN(4);
        _sdata = .;
        *(.data .data.*)
        . = ALIGN(4);
        _edata = .;
    } > RAM AT > FLASH
    _sidata = LOADADDR(.data);

    .bss (NOLOAD) :
    {
        . = ALIGN(4);
        _sbss = .;
        *(.bss .bss.*)
        *(COMMON)
        . = ALIGN(4);
        _ebss = .;
    } > RAM

    /* kept.c: what survives an MCU reset. After _ebss, so the startup does not clear it. */
    .noinit (NOLOAD) :
    {
        . = ALIGN(4);
        KEEP(*(.noinit .noinit.*))
        . = ALIGN(4);
        _enoinit = .;
    } > RAM
}

ASSERT(ADDR(.isr_vector) == 0x08000000, "the vector table must start the flash")
ASSERT(ADDR(.isr_vector) + SIZEOF(.isr_vector) <= WLJ_FW_ID_ADDR,
       "the vector table overlaps wlj_fw_id's fixed address")
ASSERT(SIZEOF(.fw_id) == WLJ_FW_ID_SIZE, "wlj_fw_id outgrew its fixed slot")
ASSERT(SIZEOF(.preinit_array) == 0 && SIZEOF(.init_array) == 0,
       "a constructor needs running, and main.c's __libc_init_array runs none")
ASSERT(_enoinit + WLJ_STACK_SIZE <= _estack, "data + bss + noinit leave less than 1 KB of stack in 8 KB")
ASSERT(LOADADDR(.data) + SIZEOF(.data) <= ORIGIN(COUNTER_LOG),
       "the image reaches the counter log")
