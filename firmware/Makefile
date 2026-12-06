# firmware/Makefile -- the supervisor firmware's build (plan 2026-11-07).
#
#   make -C firmware host       the C core as a host shared library, which tests/ccore.py loads
#                               with ctypes and holds to the Python policy
#   make -C firmware cross      the C core's objects for the Cortex-M0+ (arm-none-eabi-gcc)
#   make -C firmware check-fw   refuse WLJ_FW_VERSION unless the status line can carry it
#   make -C firmware clean
#
# Task 13 adds the target image to this file.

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

.PHONY: host cross check-fw clean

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

clean:
	rm -rf $(BUILD)
