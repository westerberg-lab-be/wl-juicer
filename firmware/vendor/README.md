# firmware/vendor

Third-party sources the STM32G030 image is built from (firmware plan 2026-11-07, Task 13).
Each file is a byte-for-byte copy from its upstream at a release tag; none is edited. The
firmware's own code is in `firmware/core/` and `firmware/platform/g030/`.

`MANIFEST.sha256` lists the SHA-256 of every file in this directory except itself, this
README included. `tests/test_firmware_build.py` fails if any file differs from it, or if a
file is added or removed without it. To update a vendored file, fetch the new release tag into
an empty directory, copy only the files named here, update this README's tag and commit, and
regenerate the manifest:

    cd firmware/vendor && find . -type f ! -name MANIFEST.sha256 | sort | xargs shasum -a 256 > MANIFEST.sha256

## `cmsis_core/`: Arm CMSIS Core(M)

| | |
|---|---|
| Source | https://github.com/ARM-software/CMSIS_5 |
| Tag | `5.9.0` (the latest CMSIS_5 release) |
| Commit | `2b7495b8535bdcb306dac29b9ded4cfb679d7e5c` |
| SPDX | `Apache-2.0` (each header's own `SPDX-License-Identifier`; `LICENSE.txt`) |
| Copied | `CMSIS/Core/Include/*.h` (all 30, at their upstream paths), `LICENSE.txt` |

Why: `core_cm0plus.h` defines the Cortex-M0+ core registers (NVIC, SCB, SysTick) and
`NVIC_SystemReset()`, which `fault.c` calls; `cmsis_gcc.h` the GCC intrinsics
(`__disable_irq()`); `cmsis_compiler.h` and `cmsis_version.h` are what those include, and
`mpu_armv7.h` is included because the G030 declares an MPU. `stm32g030xx.h` includes
`core_cm0plus.h`. The other headers (other cores and compilers) are never included; they are
kept so the directory is upstream's `CMSIS/Core/Include` whole, which the brief names, and can
be checked against it file for file.

## `cmsis_device_g0/`: ST CMSIS device support for the STM32G0

| | |
|---|---|
| Source | https://github.com/STMicroelectronics/cmsis-device-g0 |
| Tag | `v1.4.5` (the latest release; `__STM32G0_CMSIS_VERSION` 1.4.5 in `stm32g0xx.h`) |
| Commit | `f576c24e123edf3332988ecd49512c0f35f85186` |
| SPDX | `Apache-2.0` (`LICENSE.md`; each file says it "is licensed under terms that can be found in the LICENSE file in the root directory of this software component") |
| Copied | `Include/stm32g0xx.h`, `Include/stm32g030xx.h`, `Include/system_stm32g0xx.h`, `Source/Templates/system_stm32g0xx.c`, `Source/Templates/gcc/startup_stm32g030xx.s`, `LICENSE.md` |

Why:

- `stm32g030xx.h`: the STM32G030's peripheral register map (`RCC`, `GPIOx`, `TIM14`,
  `IWDG`, `DBG`) and bit names. The platform uses it for direct register access (R4); there
  is no HAL and no LL driver.
- `stm32g0xx.h`: the family header that selects `stm32g030xx.h` from `-DSTM32G030xx`.
- `system_stm32g0xx.h` and `.c`: `SystemInit()`, which the startup calls before `main()`. It
  sets nothing unless `USER_VECT_TAB_ADDRESS` is defined, and the build does not define it.
- `startup_stm32g030xx.s`: the GCC vector table and `Reset_Handler` (stack pointer,
  `SystemInit`, `.data` copy, `.bss` clear, `__libc_init_array`, `main`). Its handlers are
  weak aliases of `Default_Handler`; `fault.c` replaces `HardFault_Handler` and
  `NMI_Handler`, and `main.c` supplies an empty `__libc_init_array` (there is no libc;
  `juicer.ld` asserts there is nothing to construct).

## How these were fetched

`git clone --depth 1 --branch <tag>` of each upstream into its own empty scratch directory,
then a copy of only the files above. No script from either tree was run.
