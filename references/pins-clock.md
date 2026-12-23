# pins-clock —— 引脚/AF/模拟脚与时钟复位（RM §6/§4；脚号以 Datasheet Pre.D 为准）

> 三方来源：手册 RM PreB §6.1.4/§6.1.8（复用）、§6.2（寄存器）、§1（48/40 脚 QFN 封装）；引脚物理脚号以对应型号 `LH32M0G3XX_Datasheet_CN_Pre.D` 与 `lh32m0xx_lhl.h` 封装宏（`QFN48_PKG`/`QFN40_PKG`/`QFN32_PKG`）为准；LHL 来源 `lh32m0g3x_gpio.h`。

## 端口与 `GPIO_InitTypeDef`（`lh32m0g3x_gpio.h` 实读）

- 端口实例：`pGPIO0`、`pGPIO1`、`pGPIO2`（对应 P0/P1/P2）。**硬件单端口寄存器仅 8 位（0–7）**（RM PreB §6.2：`CON0` 仅含 `PORTx_0_SEL..7_SEL`，`OE/PUE/PDE/OD/IE/SMT` 均为 `[7:0]`）；驱动头文件与最大封装（**QFN48**）引出上限为 **`P0.0–P0.7`、`P1.0–P1.7`、`P2.0–P2.4`**（其中 `P2.3`=SWCLK、`P2.4`=SWDIO）。**QFN40（如 LH32M0G314）/ QFN32 实际引出脚更少，分配前须以对应封装 Datasheet Pre.D 逐脚复核。**
- **警告（UB 风险）**：`lh32m0g3x_gpio.h` 虽遗留 `GPIO_PIN_8..15` 宏与 `0~15` 注释，但 `lh32m0g3x_gpio.c` 对 `CON0` 执行 `(uint32_t)0xf << (pinpos * 4)`，`pinpos >= 8` 时移位量 `>= 32`，构成 C 语言未定义行为（UB）；严禁使用 8–15。
- `LHL_GPIO_Init(pGPIOx, &GPIO_InitStructure)`，字段：`Pin`（`GPIO_PIN_n`）、`Mode`、`Current`、`Pull`、`SchmittTrigger`、`Alternate`。
- 已验取值：`Mode = GPIO_MODE_OUTPUT_PP / GPIO_MODE_INPUT`；`Current = GPIO_CURRENT_4mA`；`Pull = GPIO_NOPULL`；`SchmittTrigger = ENABLE/DISABLE`（UART RX 开、TX 关）。
- `LHL_GPIO_Init` 内部已使能 GPIO 时钟，无需另开。常用运行时函数：`LHL_GPIO_SetPins/ResetPins/TogglePin`、`LHL_GPIO_SetAFIO`、`LHL_GPIO_SetCurrent`、`LHL_GPIO_SetEXTILine`。

## AF 复用命名规律与已验条目

AF 宏命名：`GPIO<口>_<脚>_AF_<功能>`，普通 GPIO 为 `GPIOx_AF_GPIO`。已验条目：

| 引脚 | AF 宏 | 用途 | 出处 |
|---|---|---|---|
| P0.0 | `GPIOx_AF_GPIO` | DEMO 板载 LED（推挽输出，目标板必核冲突，见 P-10） | 三工程模板 |
| P0.1 | `GPIO0_1_AF_SIN0` | UART0 RX（输入＋施密特使能） | Template_Minimal / DAC-VOUT |
| P0.2 | `GPIO0_2_AF_SOUT0` | UART0 TX（推挽输出） | Template_Minimal / DAC-VOUT |
| P0.5 | `GPIO0_5_AF_TIM1_CH1` | TIM1 通道 1 PWM 输出 | PWM-P05 |

其余引脚的 AF 宏名**逐脚查工程内 `lh32m0g3x_gpio.h`**，禁止按命名规律自造。

## 模拟脚清单（引脚表必须单列一栏）

> 注意：下表物理脚号（QFN40 pin17/23/24）为 **QFN40 参考脚号（其它封装以对应 Datasheet 为准）**；切换具体封装型号时须对照 Datasheet Pre.D 复核。

| 模拟功能 | 物理脚/通道 | 要点 |
|---|---|---|
| `AIN0`–`AIN11` | ADC 输入通道（`ADC0/1_AINP/AINM_AINn`） | `ADC1` 另有内部通道 `TEMPP/TEMPN`、`DACP/DACN`、`LOOPP/LOOPN`、`AVDDP/AVDDN`、`IOVDDP/IOVDDN`。**封装差异（Datasheet Pre.D 实核）**：**`AIN11`** 仅 QFN40（LH32M0G314）无引出（QFN32 pin22 与 QFN48 pin28 均有）；**`AIN6`** 仅 QFN48 引出（QFN40 与 QFN32 均无）；**`AIN5`** QFN32 无引出（QFN40 与 QFN48 有） |
| `FILTER` | QFN40 pin24（`AIN10/FILTER/HART`，其它封装按 Datasheet 核对） | DAC 电流/滤波模式 HART 通路滤波脚，接 `CHART`/`CFILTER`（RM §13.3.1/§13.3.2 图 26/27）；启用后 **`AIN10` 不可再作 ADC 输入或 IEXC 输出**，数字功能不得占用 |
| `FB` | QFN40 pin23（`AIN9/FB`，其它封装按 Datasheet 核对） | 双身份脚：DAC 电压模式须片外短接 DAC 输出（QFN40 pin17，此时 **`AIN9` 不可再作 ADC 输入**）；电流模式为电流阱采样点（RM §13.3.1/§13.3.2，P-03） |
| DAC 输出 | QFN40 pin17（`DAC/OWI1`，其它封装按 Datasheet 核对） | DAC 输出与 `OWI1` 复用，用 DAC 则不可再用 `OWI1` |
| `LOOPN/LOOPP` | 环路端子 | DAC 4-20mA 回流走 `Loop-/LOOPN`（−1.2V~0V），与 IEXC 回流（AGND）物理分开（P-02）；可经 `ADC1` 内部通道监测 |

## 已定版外设引脚占用（板级冲突须逐脚复核）

- **TM1622B**：P1.4=DATA、P1.5=WR、P1.6=RD、P1.7=CS（只写，见 P-06）。
- **UART0 调试口**：P0.1 RX / P0.2 TX（`printf` 落点）。
- **DEMO LED 假设**：模板将 P0.0 用作心跳 LED；若目标板接外设推挽输出（如 LHE2700 CD），必须避让（见 P-10）。

## SWD 调试脚预留

SWD 调试脚（RM §24.2）必须在引脚表预留、禁止分给外设；具体物理脚位按对应封装的 Datasheet Pre.D 核对，勿凭其它 Cortex-M0+ 经验填写。

## 冲突检查法（落表后逐项核对）

1. **同脚多用**：同一 `P口.脚` 不得重复分配（时分复用须显式申报）。
2. **模拟/数字互斥**：`FILTER`（`AIN10/FILTER/HART`）、`FB`（`AIN9/FB`）、`DAC` 输出脚禁被数字 AF 占用；用 `AIN9` 则不得启用 DAC 电压模式；启用 DAC 滤波/HART 时 `AIN10` 不可再作 ADC 输入或 IEXC 输出。
3. **回流与通道白名单**：IEXC 输出脚仅限头文件枚举 `AIN2/3/4/5/7/8/10/11`；按 Datasheet Pre.D 实核，**`AIN11`** 仅 QFN40（LH32M0G314）无引出（QFN32 pin22 与 QFN48 pin28 均有），**`AIN6`** 仅 QFN48 引出（且不在 IEXC 枚举内），**`AIN5`** 在 QFN32 无引出（QFN32 禁选 `EXC_CURRENT_AIN5`），回流与 DAC 环路分开声明。
4. **SWD 预留**：确认调试脚未分配外设。
5. **文件头对照**：各 `.c` 文件头 `pins:` 行汇总与引脚总表逐项对齐，防止跨文件冲突。

---

> 三方来源：手册 RM PreB §4.1 时钟 / §4.2 复位 / §4.3 寄存器描述；
> LHL 来源：`lh32m0g3x_rcc.h/.c`、`system_lh32m0g3x.c`；
> 工程来源：三工程 `SystemClock_Config`（写法已验证）。

## 时钟源与分频（`lh32m0g3x_rcc.h` 实读）

- SYSCLK 源（`RCC_ClockInitTypeDef.SYSCLKSource`）：`RCC_SYSCLK_SRC_HSI_DIV2`（`=0x4`，内部 HSI 32 MHz 二分频得 16 MHz）、`RCC_SYSCLK_SRC_HSI_DIV1`、`RCC_SYSCLK_SRC_HSE`、`RCC_SYSCLK_SRC_LSI`、`RCC_SYSCLK_SRC_LSE`。
- AHB 分频（`AHBCLKDivider`）：`RCC_SYSCLK_DIV1/2/4/8/16/64/128/256/512`。
- APB1/APB2 分频（`APB1CLKDivider`/`APB2CLKDivider`）：`RCC_HCLK_DIV1/2/4/8/16`。
- 读回：`LHL_RCC_GetClocksFreq(RCC_ClocksTypeDef*)`、`LHL_RCC_GetSystemClockFreq/GetHCLKFreq/GetPCLK1Freq/GetPCLK2Freq` 及 `SystemCoreClock`。

## 已验证范式：`SystemClock_Config`（唯一推荐写法）

用 `LHL_RCC_ClockConfig(&Clock_InitStructure, LHL_NRM_TIMEOUT)` 一次配齐 SYSCLK/AHB/APB，返回 `LHL_StatusTypeDef` **必须检查**，失败进 `while(1)` 死等。

**变体 A：4 MHz（已验证）**

```c
Clock_InitStructure.SYSCLKSource   = RCC_SYSCLK_SRC_HSI_DIV2; /* 32MHz HSI / 2 = 16MHz */
Clock_InitStructure.AHBCLKDivider  = RCC_SYSCLK_DIV4;         /* HCLK = 16MHz / 4 = 4MHz */
Clock_InitStructure.APB1CLKDivider = RCC_HCLK_DIV1;           /* PCLK1 = 4MHz */
Clock_InitStructure.APB2CLKDivider = RCC_HCLK_DIV1;           /* PCLK2 = 4MHz */
```

**变体 B：16 MHz（已验证；BTIM 64 kHz 节拍依赖此时钟）**

```c
Clock_InitStructure.SYSCLKSource   = RCC_SYSCLK_SRC_HSI_DIV2; /* SYSCLK = 16MHz */
Clock_InitStructure.AHBCLKDivider  = RCC_SYSCLK_DIV1;         /* HCLK = 16MHz */
Clock_InitStructure.APB1CLKDivider = RCC_HCLK_DIV1;
Clock_InitStructure.APB2CLKDivider = RCC_HCLK_DIV1;
```

要点：
- 依赖 PCLK 的驱动（如 TM1622B）必须在 `SystemClock_Config()` **之后**初始化。
- 切换时钟档位后，须同步重算基于 `SystemCoreClock` 的波特率/定时/采样率。
- 上电默认时钟以目标工程 `Device/LH32M0G3x/system_lh32m0g3x.c` 为准，勿拿 Keil IDE 的 CPU CLOCK 显示值当默认主频依据。
- **注意 `SYS_VALUE` / `HSE_VALUE` 副本差异**：`lh32m0xx_lhl.h` 驱动层参考副本（`Drivers/LHL/LH32M0G3x/lh32m0xx_lhl.h`，不在 IncludePath 内、不参与编译，见 assets）硬定义 `SYS_VALUE = 16 MHz`、`HSE_VALUE = 32 MHz`，而外设汇总伞形头 `lh32m0g3x_lhl_config.h` 的 `#ifndef` 兜底默认为 `SYS_VALUE = ((HSI_VALUE/2)/8) = 2 MHz`、`HSE_VALUE = 8 MHz`——两者 **`SYS_VALUE` 相差 8 倍**、`HSE_VALUE` 相差 4 倍。请核对例程目录 `Example/LH32M0G3x/<例程名>/lh32m0xx_lhl.h` 与 `system_lh32m0g3x.c` 口径一致，防漏定义或错拷副本导致时钟计算偏差。

## 外设时钟使能

- 无前缀函数：`RCC_AHBPeriphClockCmd`、`RCC_APB1PeriphClockCmd`、`RCC_APB2PeriphClockCmd`（掩码如 `RCC_APB2ENR_AFEEN_Msk`、`RCC_APB1ENR_DACEN_Msk`，RM PreB §4.3 `RCC_APB2ENR`）。
- **库内自开时钟实证**：`LHL_GPIO_Init`、`LHL_TIM_Init`、`LHL_DAC_Init`（开 AFE＋DAC）、`LHL_ADC_Init`（`lh32m0g3x_adc.c:26, 33, 63` 开 `AFEEN`＋`ADC0EN/ADC1EN`）、`LHL_REF_Init`（`:393` 开 `AFEEN`）内部均已使能对应总线时钟；其余外设以目标工程 `lib/*.c` 实读为准，未见自开则应用侧显式使能。

## HSI 校准与其它功能（未验证）

- **HSI 校准**：`LHL_RCC_CalibrateHSI`（签名以 `lh32m0g3x_rcc.h` 复核，精度口径见 RM §4.1.1）。
- **HSE/LSE 与分项调钟**：`LHL_RCC_HSEConfig`、`LHL_RCC_LSEConfig`（返 Status）；分项函数仅用于动态调钟。
- **复位源判读（RM §4.2）**：`RCC_ResetSourceTypeDef`（POR/PIN/SFT/IWDG）＋ `RCC_FLAG_*RST`，排障莫名复位时先查复位源（配合 P-01）。
- **RTC 时钟**：`RCC_RTCCLKConfig`、`RCC_RTCCLKCmd`（注意 `RCC_BackupResetCmd` 在当前库中仅声明未实现，禁止调用）。

## 与 IWDG 的关系

IWDG 上电默认使能约 20 秒复位（RM §17.3.1），`main()` 第一件事先处理看门狗再配时钟（见 P-01）。
