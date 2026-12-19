# clock-rcc —— 时钟与复位（RM §4）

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
- **注意 `SYS_VALUE` / `HSE_VALUE` 副本差异**：`lh32m0xx_lhl.h` 驱动层参考副本（三层 `Drivers/LHL/LH32M0G3x/lh32m0xx_lhl.h` / 本仓库扁平快照 `Drivers/lh32m0xx_lhl.h`）硬定义 `SYS_VALUE = 16 MHz`、`HSE_VALUE = 32 MHz`，而外设汇总伞形头 `lh32m0g3x_lhl_config.h` 的 `#ifndef` 兜底默认为 `SYS_VALUE = ((HSI_VALUE/2)/8) = 2 MHz`、`HSE_VALUE = 8 MHz`——两者 **`SYS_VALUE` 相差 8 倍**、`HSE_VALUE` 相差 4 倍。请核对例程目录 `Example/LH32M0G3x/<例程名>/lh32m0xx_lhl.h` 与 `system_lh32m0g3x.c` 口径一致，防漏定义或错拷副本导致时钟计算偏差。

## 外设时钟使能

- 无前缀函数：`RCC_AHBPeriphClockCmd`、`RCC_APB1PeriphClockCmd`、`RCC_APB2PeriphClockCmd`（掩码如 `RCC_APB2ENR_AFEEN_Msk`、`RCC_APB1ENR_DACEN_Msk`，RM PreB §4.3 `RCC_APB2ENR`）。
- **库内自开时钟实证**：`LHL_GPIO_Init`、`LHL_TIM_Init`、`LHL_DAC_Init`（开 AFE＋DAC）、`LHL_ADC_Init`（`lh32m0g3x_adc.c:26, 33, 63` 开 `AFEEN`＋`ADC0EN/ADC1EN`）、`LHL_REF_Init`（`:393` 开 `AFEEN`）内部均已使能对应总线时钟；其余外设以目标工程 `lib/*.c` 实读为准，未见自开则应用侧显式使能（由 validator `R10` 自动识别库内豁免）。

## HSI 校准与其它功能（未验证）

- **HSI 校准**：`LHL_RCC_CalibrateHSI`（签名以 `lh32m0g3x_rcc.h` 复核，精度口径见 RM §4.1.1）。
- **HSE/LSE 与分项调钟**：`LHL_RCC_HSEConfig`、`LHL_RCC_LSEConfig`（返 Status）；分项函数仅用于动态调钟。
- **复位源判读（RM §4.2）**：`RCC_ResetSourceTypeDef`（POR/PIN/SFT/IWDG）＋ `RCC_FLAG_*RST`，排障莫名复位时先查复位源（配合 P-01）。
- **RTC 时钟**：`RCC_RTCCLKConfig`、`RCC_RTCCLKCmd`（注意 `RCC_BackupResetCmd` 在当前库中仅声明未实现，禁止调用）。

## 与 IWDG 的关系

IWDG 上电默认使能约 20 秒复位（RM §17.3.1），`main()` 第一件事先处理看门狗再配时钟（见 P-01）。
