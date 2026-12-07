# firmware/Makefile -- the supervisor firmware's build (plan 2026-11-07).
#
#   make -C firmware host       the C core as a host shared library, which tests/ccore.py loads
#                               with ctypes and holds to the Python policy
#   make -C firmware cross      the C core's objects for the Cortex-M0+ (arm-none-eabi-gcc)
#   make -C firmware check-fw   refuse WLJ_FW_VERSION unless the status line can carry it
#   make -C firmware target     the STM32G030 image, build/target/juicer.elf (Task 13)
#   make -C firmware size       the image's flash and SRAM use against the two limits
#   make -C firmware clean
#
#   make target WLJ_FW_VERSION=1.2.3 WLJ_BUILD_GENERATION=1
#
# WLJ_FW_VERSION defaults to 0.0.0-dev+<short hash>, WLJ_BUILD_GENERATION to 0 (an untagged
# development build). WLJ_BUILD_GENERATION is the generation this build announces
# (wlj_build_t.policy_generation); the core's WLJ_POLICY_GENERATION_RELEASE is the release's,
# and is never set from here. They are named apart so that neither can redefine, or silently
# become, the other (Task 12 review 1, M-4).

CC := cc
ARM_CC := arm-none-eabi-gcc

CORE_DIR := core
CORE_SRC := $(sort $(wildcard $(CORE_DIR)/*.c))
CORE_HDR := $(CORE_DIR)/wlj_core.h

BUILD := build
HOST_DIR := $(BUILD)/host
CROSS_DIR := $(BUILD)/cross

ifeq ($(shell uname -s),Darwin)
HOST_LIB := $(HOST_DIR)/libwlj_core.dylib
else
HOST_LIB := $(HOST_DIR)/libwlj_core.so
endif

HOST_CFLAGS := -std=c11 -Wall -Wextra -Wconversion -Werror -O2 -fPIC -shared
CROSS_CFLAGS := -mcpu=cortex-m0plus -mthumb -ffreestanding -std=c11 -Wall -Wextra \
                -Wconversion -Werror -Os

.PHONY: host cross check-fw target size clean FORCE

host: $(HOST_LIB)

# Linked to a temporary name and renamed, so a process loading the library never sees half a
# file.
$(HOST_LIB): $(CORE_SRC) $(CORE_HDR) Makefile
	@mkdir -p $(HOST_DIR)
	$(CC) $(HOST_CFLAGS) -o $@.tmp $(CORE_SRC)
	@mv -f $@.tmp $@

CROSS_OBJ := $(patsubst $(CORE_DIR)/%.c,$(CROSS_DIR)/%.o,$(CORE_SRC))

cross: $(CROSS_OBJ)

$(CROSS_DIR)/%.o: $(CORE_DIR)/%.c $(CORE_HDR) Makefile
	@mkdir -p $(CROSS_DIR)
	$(ARM_CC) $(CROSS_CFLAGS) -c -o $@ $<

# The status line carries fw= as 1 to 32 of [0-9A-Za-z.+_-] (status_link.fw_version_fits); a
# build whose version it cannot carry stops here, not at the first line. WLJ_FW_VERSION is the
# variable Task 13's `make target` embeds in wlj_fw_id, and `target` depends on this check. The
# shell reads it, from the environment or make's command line; make never expands it.
check-fw:
	@v="$${WLJ_FW_VERSION-}"; \
	case "$$v" in \
	  ''|*[!0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz.+_-]*) \
	  echo "WLJ_FW_VERSION must be 1-32 of [0-9A-Za-z.+_-]" >&2; exit 1;; esac; \
	if [ $${#v} -gt 32 ]; then \
	  echo "WLJ_FW_VERSION must be 1-32 of [0-9A-Za-z.+_-], got $${#v} characters" >&2; exit 1; fi

# ---- the target image (Task 13) ----------------------------------------------------------
#
# The defaults are set, and exported, only when neither the environment nor make's command line
# names the variable, so check-fw's shell sees the default too. A value given either way is
# passed through untouched and checked by the shell, never expanded by make (check-fw's rule).
ifeq ($(origin WLJ_FW_VERSION),undefined)
WLJ_FW_VERSION := 0.0.0-dev+$(shell git rev-parse --short=12 HEAD 2>/dev/null || echo nogit)
export WLJ_FW_VERSION
endif
ifeq ($(origin WLJ_BUILD_GENERATION),undefined)
WLJ_BUILD_GENERATION := 0
export WLJ_BUILD_GENERATION
endif

ARM_SIZE := arm-none-eabi-size

TGT_DIR := $(BUILD)/target
PLAT_DIR := platform/g030
VENDOR := vendor
CMSIS_CORE_INC := $(VENDOR)/cmsis_core/CMSIS/Core/Include
CMSIS_DEV := $(VENDOR)/cmsis_device_g0
LDSCRIPT := $(PLAT_DIR)/juicer.ld
TGT_ELF := $(TGT_DIR)/juicer.elf
BUILD_ID := $(TGT_DIR)/wlj_build_id.h

PLAT_SRC := $(sort $(wildcard $(PLAT_DIR)/*.c))
PLAT_HDR := $(sort $(wildcard $(PLAT_DIR)/*.h))
VENDOR_SRC := $(CMSIS_DEV)/Source/Templates/system_stm32g0xx.c
VENDOR_ASM := $(CMSIS_DEV)/Source/Templates/gcc/startup_stm32g030xx.s

# WLJ_DEBUG=1 builds the bench-only hooks (main.c's deliberate hang; iwdg.c's negative control
# when WLJ_DEBUG_IWDG_NO_UNLOCK=1). Never for a release: the parent spec's Sec.12 rows say which
# row each serves.
WLJ_DEBUG ?= 0
WLJ_DEBUG_IWDG_NO_UNLOCK ?= 0

TGT_ARCH := -mcpu=cortex-m0plus -mthumb
# The vendored headers are -isystem, so their own style is not held to -Wconversion; every file
# this repository writes is.
TGT_CPPFLAGS := -DSTM32G030xx -DWLJ_DEBUG=$(WLJ_DEBUG) \
                -DWLJ_DEBUG_IWDG_NO_UNLOCK=$(WLJ_DEBUG_IWDG_NO_UNLOCK) \
                -I$(CORE_DIR) -I$(PLAT_DIR) -I$(TGT_DIR) \
                -isystem $(CMSIS_CORE_INC) -isystem $(CMSIS_DEV)/Include
TGT_CFLAGS := $(TGT_ARCH) -ffreestanding -std=c11 -Os -g -ffunction-sections -fdata-sections \
              -Wall -Wextra -Wconversion -Werror
# No libc and no startup files: the vendored startup is the only entry, and libgcc supplies only
# the integer helpers the Cortex-M0+ lacks (tests/test_firmware_build.py holds the image to it).
TGT_LDFLAGS := $(TGT_ARCH) -nostdlib -nostartfiles -T $(LDSCRIPT) -Wl,--gc-sections \
               -Wl,-Map=$(TGT_DIR)/juicer.map -Wl,--no-warn-rwx-segments

TGT_CORE_OBJ := $(patsubst $(CORE_DIR)/%.c,$(TGT_DIR)/core/%.o,$(CORE_SRC))
TGT_PLAT_OBJ := $(patsubst $(PLAT_DIR)/%.c,$(TGT_DIR)/platform/%.o,$(PLAT_SRC))
TGT_VENDOR_OBJ := $(TGT_DIR)/vendor/system_stm32g0xx.o $(TGT_DIR)/vendor/startup_stm32g030xx.o
TGT_OBJ := $(TGT_CORE_OBJ) $(TGT_PLAT_OBJ) $(TGT_VENDOR_OBJ)

target: check-fw $(TGT_ELF)

# The version and the generation reach the image through one generated header, rewritten only
# when either changes, so a new value rebuilds what embeds it. A rewrite also deletes the
# platform objects: make 3.81 (macOS's) compares modification times to the second, and would
# keep an object built in the same second as the new header. The shell reads both variables
# (check-fw has already refused a version the line cannot carry); the generation must be one
# digit 0..7, WLJ_POLICY_GENERATION_MAX, the generation field's range.
$(BUILD_ID): FORCE | check-fw
	@mkdir -p $(TGT_DIR)
	@g="$${WLJ_BUILD_GENERATION-}"; \
	case "$$g" in [01234567]) ;; \
	  *) echo "WLJ_BUILD_GENERATION must be one of 0-7, got '$$g'" >&2; exit 1;; esac; \
	printf '/* Generated by firmware/Makefile; do not edit. */\n#define WLJ_FW_VERSION "%s"\n#define WLJ_BUILD_GENERATION %su\n' \
	  "$$WLJ_FW_VERSION" "$$g" > $(BUILD_ID).tmp; \
	if cmp -s $(BUILD_ID).tmp $(BUILD_ID); then rm -f $(BUILD_ID).tmp; \
	else mv -f $(BUILD_ID).tmp $(BUILD_ID); rm -f $(TGT_DIR)/platform/*.o; fi

FORCE:

$(TGT_DIR)/core/%.o: $(CORE_DIR)/%.c $(CORE_HDR) Makefile | check-fw
	@mkdir -p $(dir $@)
	$(ARM_CC) $(TGT_CFLAGS) $(TGT_CPPFLAGS) -c -o $@ $<

$(TGT_DIR)/platform/%.o: $(PLAT_DIR)/%.c $(PLAT_HDR) $(CORE_HDR) $(BUILD_ID) Makefile | check-fw
	@mkdir -p $(dir $@)
	$(ARM_CC) $(TGT_CFLAGS) $(TGT_CPPFLAGS) -c -o $@ $<

$(TGT_DIR)/vendor/system_stm32g0xx.o: $(VENDOR_SRC) Makefile | check-fw
	@mkdir -p $(dir $@)
	$(ARM_CC) $(TGT_CFLAGS) $(TGT_CPPFLAGS) -c -o $@ $<

$(TGT_DIR)/vendor/startup_stm32g030xx.o: $(VENDOR_ASM) Makefile | check-fw
	@mkdir -p $(dir $@)
	$(ARM_CC) $(TGT_ARCH) -c -o $@ $<

$(TGT_ELF): $(TGT_OBJ) $(LDSCRIPT) Makefile
	$(ARM_CC) $(TGT_LDFLAGS) -o $@.tmp $(TGT_OBJ) -lgcc
	@mv -f $@.tmp $@

# Flash is text + data below the counter log (0x0800 F000, 60 KB); SRAM is data + bss plus the
# 1 KB stack juicer.ld reserves, in 8 KB. The linker already refuses either overflow; this
# prints the figures.
size: target
	@$(ARM_SIZE) $(TGT_ELF)
	@$(ARM_SIZE) $(TGT_ELF) | awk 'NR == 2 { \
	  printf "flash %d of 61440 bytes (%.1f %%); SRAM %d + 1024 stack of 8192 bytes (%.1f %%)\n", \
	    $$1 + $$2, 100 * ($$1 + $$2) / 61440, $$2 + $$3, 100 * ($$2 + $$3 + 1024) / 8192 }'

clean:
	rm -rf $(BUILD)
