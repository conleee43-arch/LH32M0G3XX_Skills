# api-map —— 外设→头文件导航与未实现名单

> 工程内 `Drivers/LHL/LH32M0G3x/` 是唯一 API 活真源。本册只作导航：用哪个外设先实读哪个头文件，签名/结构体/枚举一律以工程头文件为准，不在此冻结副本。

风格记号：`S`=SPL 式（多为 `void`＋Init 结构体，靠 GetFlag/GetPending 确认）；`H`=HAL 式（返 `LHL_StatusTypeDef` 必查）；`混`=两者并存。

## 头文件导航（`Drivers/LHL/LH32M0G3x/inc/`）

| 头文件 | 外设/用途 | 手册 | 风格 | 备注 |
|---|---|---|---|---|
| `lh32m0g3x_rcc.h` | 时钟/复位 | §4 | S（混无前缀） | `LHL_RCC_ClockConfig` 返 Status 必查；无前缀 `RCC_AHB/APB1/APB2PeriphClockCmd` 合法；4MHz/16MHz 已验 |
| `lh32m0g3x_gpio.h` | GPIO/AF | §6 | S | AF 宏 `GPIO<口>_<脚>_AF_<功能>` 逐脚查头文件；`GPIO_PIN_8` 以上 UB 禁用 |
| `lh32m0g3x_exti.h` | EXTI | §5.2 | S | 官方例程/源码复核 |
| `lh32m0g3x_adc.h` | 双路 Σ-Δ ADC/IEXC/基准 | §12 | S（Init 返 Status） | `LHL_ADC_Init`/`LHL_REF_Init`/序列器 Init 必查返回值；禁用 `GetPending(..., ADC_IT_RDY)`（P-12）；单端一档本板实测 |
| `lh32m0g3x_dac.h` | DAC（电压/4-20mA/PWM） | §13 | 混 | `LHL_DAC_Init` 返 Status 必查，其余 void；4mA/HART 发送测试码本板实测 |
| `lh32m0g3x_btim.h` | 基础定时器 BTIM | §14 | S | 中断走 `TIM5_IRQn` |
| `lh32m0g3x_timer.h` | TIM1/2/5/6 | §15 | S | 首参 `TIM_TypeDef*`；TIM1 PWM 例程/源码复核 |
| `lh32m0g3x_lptim.h` | LPTIM1/2 | §16 | S | 未验 |
| `lh32m0g3x_iwdg.h` | 独立看门狗 | §17 | S | 上电默认使能约 20s（P-01），停狗已验 |
| `lh32m0g3x_uart.h` | UART0/1 | §20 | S | UART0/UART1 已验 |
| `lh32m0g3x_spi.h` | SPI0/1 | §19 | S | 未验；CRC（§19.3.6）走 L2 直操 |
| `lh32m0g3x_i2c.h` | I2C | §21 | S | 未验；勿套用 STM32 API |
| `lh32m0g3x_dma.h` | DMA（描述符式） | §7 | S | 未验 |
| `lh32m0g3x_dmamux.h` | DMAMUX | §8 | H | `LHL_DMAMUX_Init` 必查；细模式 §8.5.1–8.5.3 走 L2 |
| `lh32m0g3x_crc.h` | CRC8/16/32 | §11 | S | 未验 |
| `lh32m0g3x_flash.h` | 片内 FLASH | §2.5 | S | `WaitForLastOperation` 须查超时 |
| `lh32m0g3x_eeprom.h` | EEPROM 仿真 | 手册未载 | H | 仅以 `.h/.c` 为源；未验 |
| `lh32m0g3x_rtc.h` | RTC | §18 | H | 无前缀 `RTC_WaitForReadSync/WaitForWriteDone` 合法 |
| `lh32m0g3x_power.h` | PMU/PVD | §3 | S | 低功耗唤醒见 §3.3；未验 |
| `lh32m0g3x_mio.h` | MIO 灵活 IO | §22 | S | TM1622B/MIO 已验；多项 `MIO_*` 仅声明未实现（见下表） |
| `lh32m0g3x_xlink.h` | CROSSLINK | §10 | S | `LHL_XLINK_InvertSingal` 原文拼写照抄；大部走 L2/L3 |
| `lh32m0g3x_mcal.h` | MACL 乘加 | §9 | S | `MACL_*` 前缀合法；其余走 L2/L3（§9.4–9.7） |
| `lh32m0g3x_lhl_config.h` | 外设汇总伞形头/库配置 | — | — | 见下节 |
| `sdk_mio_common.h` | MIO 公共定义 | §22 | — | 以工程实读为准 |

## 两类头文件角色（勿混称“伞形头”）

- **外设汇总伞形头** `Drivers/LHL/LH32M0G3x/inc/lh32m0g3x_lhl_config.h`：`#ifdef USE_LHL_DRIVERS` 内汇总 22 个外设头＋`sdk_mio_common.h`（`lh32m0g3x_owi.h` 另开 `USE_LHL_OWI`）；自带 `#ifndef` 默认时钟宏 `HSI_VALUE=32MHz`、`LSI_VALUE=32kHz`、`LSE_VALUE=32.768kHz`、`HSE_VALUE=8MHz`、`SYS_VALUE=((HSI_VALUE/2)/8)=2MHz`；预声明全部 IRQHandler；反向 `#include "lh32m0xx_lhl.h"`。
- **例程配置入口头** `Example/LH32M0G3x/<例程名>/lh32m0xx_lhl.h`：经 IncludePath 的 `..\` 生效，定义封装宏（`QFN48_PKG`/`QFN40_PKG`/`QFN32_PKG`）、`USE_LHL_DRIVERS`、`LHL_UART_PRINTF`（开启后 `lh32m0g3x_lhl.c` 提供 `fputc`/`fgetc`）、例程级时钟宏，并 `#include "lh32m0g3x_lhl_config.h"`。
- **驱动层参考副本** `Drivers/LHL/LH32M0G3x/lh32m0xx_lhl.h`（与 `inc/`、`lib/` 同级）：IncludePath 不含驱动层目录本身，故此副本不参与编译（见 assets）；但它硬定义 `SYS_VALUE=16MHz`、`HSE_VALUE=32MHz`，与 config 兜底 `SYS_VALUE=2MHz`、`HSE_VALUE=8MHz` **差 8 倍/4 倍**——错拷副本或漏定义会静默差 8 倍，务必核对例程副本与 `system_lh32m0g3x.c`。
- `lh32m0g3x_lhl.c`（`lib/`）：`LHL_Delay_uS`、`LHL_Delay`、`LHL_SysTick_Init`、`LHL_IncTick/GetTick`、`LHL_RB_*`、`LHL_Divide_Round`。
- `lh32m0g3x_owi.h`：45 行空壳（`#define OWI_EN`），无函数；RM 无独立 OWI 章 → 全直操（L3）。
- QSPI：仅启动向量表名（`QSPI_IRQHandlern`/`QSPI_IRQHandler`），无驱动、手册无章 → 不用/直操区。
- `qfplib-m0-full.h`/`.a`：M0+ 软件浮点库，按工程链接配置决定。

## 声明未实现符号（源码核对，调用即链接报错，P-11）

`inc/*.h` 声明而 `lib/*.c` 无定义的 14 个函数（排除 `static inline` 与 IRQHandler 预声明），检查脚本自动拦截：

| 头文件 | 禁止调用 | 替代 |
|---|---|---|
| `lh32m0g3x_uart.h` | `LHL_UART_FlushData` | 读 `LSR` / 清接收缓冲 |
| `lh32m0g3x_i2c.h` | `LHL_I2C_Config` | `LHL_I2C_Init` |
| `lh32m0g3x_lptim.h` | `LHL_LPTIM_PWM_Init` | `LHL_LPTIM_Init` 或直操 |
| `lh32m0g3x_spi.h` | `LHL_SPI_Transmit`、`LHL_SPI_Receive` | `LHL_SPI_SendData`/`ReceiveData`/`TransmitReceive` |
| `lh32m0g3x_dma.h` | `LHL_DMA_SGAInit` | 按实际实现或 L2 |
| `lh32m0g3x_rcc.h` | `LHL_RCC_DeInit`、`RCC_BackupResetCmd` | 无替代，勿调用 |
| `lh32m0g3x_mio.h` | `MIO_GetShifterBufferAddress`、`MIO_RegisterHandleIRQ`、`MIO_UnregisterHandleIRQ`、`MIO_SetPinConfig`、`MIO_SetShifterConfig`、`MIO_SetTimerConfig` | `LHL_MIO_*` 封装或官方 MIO 写法 |

## 无前缀合法函数（勿误判编造）

`RCC_AHBPeriphClockCmd`、`RCC_APB1PeriphClockCmd`、`RCC_APB2PeriphClockCmd`、`RCC_RTCCLKConfig`、`RCC_RTCCLKCmd`、`RTC_WaitForReadSync`、`RTC_WaitForWriteDone`、`PWR_BackupAccessCmd`；`MACL_*`、`MIO_*` 前缀与 `LHL_*` 并存。

## 读取协议（扫库步）

1. 确认工程有 `Drivers/LHL/LH32M0G3x/inc/`，没有 → 停报，不凭记忆拼代码。
2. 打开待用外设 `.h`，核对结构体全字段（含 `Reserved`）、原型与非连续枚举（禁按整数顺序猜）。
3. 工程库与本册出入时以工程实物为准并申报（缺 `mio.c`/`xlink.c` 等见 P-08）。
4. 需确认 Init 是否自开时钟/强改字段时，实读 `lib/*.c`。
