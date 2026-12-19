# keil-project-layout —— Keil 工程组织（三工程实测）

> 来源：三份官方例程的 `.uvprojx` 与目录实读。**全量 `Drivers/LHL/LH32M0G3x/lib/` 实存 23 个 `.c`**（含 `lh32m0g3x_xlink.c`）；`MIO_TM1622B` 工程组 `lhl` 默认加入其中 **22 个**（`xlink.c` 按需加入），而 `PWM`/`DAC` 例程包快照仅带 **21 个**（缺 `mio.c`/`xlink.c`）。与目标工程实物不一致时以实物为准并申报。

## 工程目录（三层厂商布局，原样沿用）

```text
<工程根>/
├── Device/LH32M0G3x/            # lh32m0g3x.h、system_lh32m0g3x.c、KEIL/startup_lh32m0g3x.s
├── Drivers/
│   ├── CMSIS/Core/Include/
│   └── LHL/LH32M0G3x/{inc,lib}/ # LHL 库（外设汇总伞形头 lh32m0g3x_lhl_config.h 在 inc/，见 api-map.md）
└── Example/LH32M0G3x/<例程名>/
    ├── main.c
    ├── lh32m0xx_it.c            # 中断服务文件（Handler 在此定义）
    ├── lh32m0xx_lhl.h           # 例程配置入口头（定义封装宏、USE_LHL_DRIVERS、LHL_UART_PRINTF、时钟宏，并 #include "lh32m0g3x_lhl_config.h"）
    ├── hardware/                # 可选：板级驱动（如 tm1622b_driver.c/.h）
    └── KEIL/<例程名>.uvprojx    # Keil 工程文件（.uvoptx 为用户选项文件）
```

## `.uvprojx` 关键设定（MIO_TM1622B 实测）

| 项 | 值 |
|---|---|
| Device / Vendor | `LH32M0G3x` / `LegendSemi` |
| Pack | `LegendSemi.LH32M0G3x_DFP.1.0.2` |
| CPU | Cortex-M0+，IRAM `0x20000000` 大小 `0x2000`（8KB），IROM `0x08000000` 大小 `0x20000`（128KB） |
| 工具链 | ARMCLANG V6.24（`uAC6=1`），C99＋GNU 扩展开 |
| 预处理 Define | **空**（不靠宏区分芯片型号，别自创型号宏） |
| IncludePath（C，`.uvprojx` 原样 Windows 字面路径） | `..\..\..\..\Device\LH32M0G3X`；`..\..\..\..\Drivers\CMSIS\Core\Include`；`..\..\..\..\Drivers\LHL\LH32M0G3x\inc`；`..\`；`..\hardware`（相对 `KEIL/` 目录；注意实际磁碟目录中存在 `LH32M0G3x` 大小写，Windows 下不敏感） |
| 输出 | `.\Objects\`，Listings 到 `.\Listings\`，`CreateHexFile=1` |
| 烧录 | Flash 驱动 `LH32M0G3x_FLASH.FLM`（UL2CM3/J-Link 经 SWD） |
| SVD | Pack 内 `LH32M0G3x.svd`（寄存器级调试查看用） |
| 链接 | 无自定义 ScatterFile（用目标内存布局自动生成） |

## 文件组（Groups）与文件清单

固定三组，新建工程照抄组名：

- **组 `user`**（应用代码）：`main.c`、`lh32m0xx_it.c`（以及同目录的例程配置入口头 `lh32m0xx_lhl.h`，通过 IncludePath `..\` 被应用与 LHL 库共用），外加例程专属板级驱动（如 `hardware/tm1622b_driver.c`）。
- **组 `lhl`**（全量 `Drivers/LHL/LH32M0G3x/lib/` 共 **23 个 `.c`**；`MIO_TM1622B` 工程组默认加入 **22 个**，`lh32m0g3x_xlink.c` 为第 23 个按需加入）：
  `lh32m0g3x_adc.c`、`lh32m0g3x_btim.c`、`lh32m0g3x_crc.c`、`lh32m0g3x_dac.c`、`lh32m0g3x_dma.c`、`lh32m0g3x_dmamux.c`、`lh32m0g3x_eeprom.c`、`lh32m0g3x_exti.c`、`lh32m0g3x_flash.c`、`lh32m0g3x_gpio.c`、`lh32m0g3x_i2c.c`、`lh32m0g3x_iwdg.c`、`lh32m0g3x_lptim.c`、`lh32m0g3x_mcal.c`、`lh32m0g3x_mio.c`、`lh32m0g3x_power.c`、`lh32m0g3x_rcc.c`、`lh32m0g3x_rtc.c`、`lh32m0g3x_spi.c`、`lh32m0g3x_timer.c`、`lh32m0g3x_uart.c`、`lh32m0g3x_lhl.c`，另加 `lh32m0g3x_xlink.c`（第 23 个，按需加入）。

注意（对应 P-08）：
- 完整 `lib/` 实存 **23 个 `.c`**，`MIO_TM1622B` 工程组加了 22 个（未加或单列 `xlink.c`），部分 `PWM`/`DAC` 例程包仅带 **21 个 `.c`**（缺 `mio.c`/`xlink.c`）。遇到链接报错，先核查“文件是否在 `lib/`”与“工程组里是否已加入”。
- **两类头文件角色与归属说明（勿混称“伞形头”）**：
  - **外设汇总伞形头**：`Drivers/LHL/LH32M0G3x/inc/lh32m0g3x_lhl_config.h`——在 `#ifdef USE_LHL_DRIVERS` 条件块内集中 `#include` **22 个外设驱动头文件 + 1 个公共定义头 `sdk_mio_common.h`**（共 23 条）；`lh32m0g3x_owi.h` 另在 `#ifdef USE_LHL_OWI` 下按需开启。同时自带 `SYS_VALUE`/`HSI_VALUE`/`LSI_VALUE`/`LSE_VALUE`/`HSE_VALUE` 的 `#ifndef` 默认时钟宏（`:29–43`），并反向 `#include "lh32m0xx_lhl.h"`。
  - **例程配置入口头**：`Example/LH32M0G3x/<例程名>/lh32m0xx_lhl.h`——归属各例程私有目录（经 Keil `IncludePath` 的 `..\` 被应用与 `lh32m0g3x_lhl_config.h` 共同包含），用于提供例程级封装宏（`QFN48_PKG`/`QFN40_PKG`/`QFN32_PKG`）、`USE_LHL_DRIVERS`、`LHL_UART_PRINTF` 及对默认时钟宏的覆写。`LHL_UART_PRINTF` 必须定义在 `lh32m0xx_lhl.h`（或编译器 `-D` 选项）中，才能控制独立编译单元 `lh32m0g3x_lhl.c` 的 `fputc` 条件编译开关。
  - **独立驱动包快照与 `validator` 联动**：若独立提取的驱动包把 `lh32m0xx_lhl.h` 放在 `Drivers/lh32m0xx_lhl.h`，由于 `validate_lh32.py` 的 `SKIP_DIRS` 会跳过 `Drivers/`，整目录扫描时不会扫到该文件（会导致 `R11` 报警）。新建工程须将该配置入口头移回 `Example/LH32M0G3x/<例程名>/`，单文件校验时须显式把 `lh32m0xx_lhl.h` 作为额外路径传入。
- 按需裁剪未用外设 `.c` 时须在工程说明记录，不可静默删减。

- **组 `startup`**：`Device/LH32M0G3x/KEIL/startup_lh32m0g3x.s` ＋ `Device/LH32M0G3x/system_lh32m0g3x.c`。向量名以此启动文件为唯一真源（硬约束 8）。

## 新建工程检查单

1. 三层目录与相对路径深度对齐（`Example/LH32M0G3x/<例程>/` 下四级回溯到工程根）。
2. 三组文件清单按基线落齐，`user` 组放应用文件，**禁止把应用代码塞进 `Drivers/` 或 `Device/`**。
3. 预处理 Define 保持空；IncludePath 五段齐全（用到 `hardware/` 才加最后一段）。
4. 打开工程先确认 Device/Pack 识别正常、Flash 驱动 FLM 存在，再编译；建议开启编译器 `/utf-8` 选项防中文注释乱码。
