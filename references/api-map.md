# api-map —— LHL 库导航索引与头文件读取协议

> **定位**：工程内 `Drivers/LHL/LH32M0G3x/` 是唯一 API 活真源。本册仅作外设头文件导航、编程风格分类与避坑索引，**不是冻结的全量签名表**；生成代码前必须按文末协议实读当前工程头文件。

## 头文件导航索引（`Drivers/LHL/LH32M0G3x/inc/`）

风格记号：`S`=SPL 式（多为 `void`＋Init 结构体）；`H`=HAL 式（返回 `LHL_StatusTypeDef`＋Handle/回调）；`混`=两者并存。

| 头文件 | 外设/用途 | 手册 | 风格 | 关键入口（索引级，签名以工程头文件复核） | 已验证状态 | 备注 |
|---|---|---|---|---|---|---|
| `lh32m0g3x_rcc.h` | 时钟/复位 | §4 | S（混无前缀） | `LHL_RCC_ClockConfig`（返 Status）、`LHL_RCC_GetClocksFreq`、`LHL_RCC_CalibrateHSI`；无前缀：`RCC_AHB/APB1/APB2PeriphClockCmd`、`RCC_RTCCLKConfig/Cmd` | 4MHz / 16MHz 已验 | 勿用未实现的 `LHL_RCC_DeInit`、`RCC_BackupResetCmd` |
| `lh32m0g3x_gpio.h` | GPIO/AF | §6 | S | `LHL_GPIO_Init/DeInit/SetPins/ResetPins/TogglePin/SetAFIO/SetCurrent/SetEXTILine` | 已验 | AF 宏 `GPIO<口>_<脚>_AF_<功能>` |
| `lh32m0g3x_exti.h` | EXTI | §5.2 | S | `LHL_EXTI_Init/DeInit/GenerateSWI/GetPending/ClearPending` | 官方例程/源码复核 | |
| `lh32m0g3x_adc.h` | 双路 Σ-Δ ADC/IEXC/基准 | §12 | S（Init 返 Status） | `LHL_ADC_Init`、`LHL_REF_Init`、序列器 Init、`LHL_ADC_PollForConversion`、`LHL_ADC_GetData/GetVoltage/GetTemperature`、IEXC 六函数 | 单端一档本板实测；其余未验 | 禁用 `GetPending(..., ADC_IT_RDY)`（P-12） |
| `lh32m0g3x_dac.h` | DAC（电压/4-20mA/PWM） | §13 | **混** | `LHL_DAC_Init`（返 Status 必查）、`LHL_DAC_Start/Stop/SetData/SetRange`（`void`） | 电压：例程/源码复核；4mA/HART 发送测试码：本板实测 | 管脚监测可用 `LoopN_Div`+`ADC1` |
| `lh32m0g3x_btim.h` | 基础定时器 BTIM | §14 | S | `LHL_BTIM_Base_Init/Start/Stop/ITConfig/GetPending/ClearPending/GetCycle/SetPeriod` | 官方例程/源码复核 | 中断走 `TIM5_IRQn` |
| `lh32m0g3x_timer.h` | TIM1/2/5/6 | §15 | S | `LHL_TIM_Init(TIMx, ...)`、`LHL_TIM_PWM_Init/SetDutyCycle`、`IC/OC` 等 | 官方例程/源码复核 | 首参为 `TIM_TypeDef*` |
| `lh32m0g3x_lptim.h` | LPTIM1/2 | §16 | S | `LHL_LPTIM_Init/Start/Stop/Reset/ITConfig/GetCounter/DeInit` | 未验 | `LHL_LPTIM_PWM_Init` 未实现（L10 拦截） |
| `lh32m0g3x_iwdg.h` | 独立看门狗 | §17 | S | `LHL_IWDG_Start/Stop/Reload/Lock/Unlock/SetPrescaler/SetReload/Resume` | 停狗已验 | 上电默认使能（P-01） |
| `lh32m0g3x_uart.h` | UART0/1 | §20 | S | `LHL_UART_Init/SetBaudrate/SendData/WriteData/Transmit/ReceiveData/ReadData/Receive/ITConfig/GetFlag/GetPending` | UART0/UART1 已验 | `LHL_UART_FlushData` 未实现（L10 拦截） |
| `lh32m0g3x_spi.h` | SPI0/1 | §19 | S | `LHL_SPI_Init/DeInit/Cmd/SendData/ReceiveData/TransmitReceive/ITConfig/GetFlag/GetPending/ClearPending` | 未验 | `LHL_SPI_Transmit/Receive` 未实现；CRC（§19.3.6）走 L2 直操 |
| `lh32m0g3x_i2c.h` | I2C | §21 | S | `Init/SendData/ReceiveData/Send7bitAddress/GenerateSTART/STOP`、PEC、`GetLastEvent/GetFlag/ITConfig` | 未验 | `LHL_I2C_Config` 未实现；勿套用 STM32 API |
| `lh32m0g3x_dma.h` | DMA（描述符式） | §7 | S | `LHL_DMA_Start/Stop/SetChainingChannel/SetELink/SetMLink/ITConfig/GetDestAddress/GetCiter/GetBiter` | 未验 | `LHL_DMA_SGAInit` 未实现（`.c` 已注释） |
| `lh32m0g3x_dmamux.h` | DMAMUX | §8 | H | `LHL_DMAMUX_Init(Handle)`（返 Status 必查） | 未验 | 细模式 §8.5.1–8.5.3 走 L2 直操 |
| `lh32m0g3x_crc.h` | CRC8/16/32 | §11 | S | `LHL_CRC8_Calculate`、`LHL_CRC16_Calculate`、`LHL_CRC32_Calculate` | 未验 | 软件/硬件口径以 `.c` 为准 |
| `lh32m0g3x_flash.h` | 片内 FLASH | §2.5 | S | `LHL_FLASH_Unlock/Lock/Erase/MassErase/Program/ProgramWord/GetPage/GetFlag/WaitForLastOperation` | 未验 | `WaitForLastOperation` 须查超时 |
| `lh32m0g3x_eeprom.h` | EEPROM 仿真 | **手册未载** | H | `LHL_EEPROM_Init/Read/Write/ChipErase/GarbageCollection/GetCursor` | 未验 | 手册无 EEPROM 章节，仅以 `.h/.c` 为源 |
| `lh32m0g3x_rtc.h` | RTC | §18 | H | `LHL_RTC_Init/SetCounter/SetPrescaler/GetCounter/SetAlarm/ITConfig/GetPending/ClearPending`、`RTC_WaitForReadSync/WaitForWriteDone` | 未验 | 等待函数是 R7 典型检查面 |
| `lh32m0g3x_power.h` | PMU/PVD | §3 | S | `LHL_PWR_SetPowerMode/EnterSleep`、`LHL_PVD_Init/GetFlag`、`PWR_BackupAccessCmd` | 未验 | 低功耗唤醒见 §3.3 |
| `lh32m0g3x_mio.h` | MIO 灵活 IO | §22 | S | `LHL_MIO_Init/DeInit/Reset/TimerInit/ShifterInit/UARTInit/ITConfig/GetPending/GetFlag` 及 `static inline MIO_*` | TM1622B/MIO 已验 | 多项 `MIO_*` 仅声明未实现（见下表） |
| `lh32m0g3x_xlink.h` | CROSSLINK | §10 | S | `LHL_XLINK_Init`、`LHL_XLINK_InvertSingal`（原文拼写 `Singal` 照抄） | 官方例程/源码复核 | 输入源/边沿/LU 大部走 L2/L3 直操（§10.4–10.6） |
| `lh32m0g3x_mcal.h` | MACL 乘加 | §9 | S | `MACL_Reset`、`MACL_simula0a1/uimula0a1/sfmula0a1/ufmula0a1` | 未验 | 其余指令与非线性校准走 L2/L3 直操（§9.4–9.7） |
| `lh32m0g3x_lhl_config.h` | **外设汇总伞形头**/库配置 | — | — | `#ifdef USE_LHL_DRIVERS` 下汇总 22 个外设头 + `sdk_mio_common.h`（`#ifdef USE_LHL_OWI` 另开 `lh32m0g3x_owi.h`）；自带 `#ifndef` 默认时钟宏（`SYS_VALUE = (HSI_VALUE/2)/8 = 2 MHz`、`HSI_VALUE = 32 MHz`、`LSI_VALUE = 32 kHz`、`LSE_VALUE = 32.768 kHz`、`HSE_VALUE = 8 MHz`）；预声明全部 IRQHandler；`LHL_IncTick/GetTick`、`LHL_RB_*`、`LHL_Divide_Round`、`LHL_NRM_TIMEOUT` | 已验 | 与启动文件共同约束向量名 |
| `sdk_mio_common.h` | MIO 公共定义 | §22 | — | MIO 公共宏与类型，以工程实读为准 | 官方例程/源码复核 | |

**公共核心文件与未挂牌条目（不在上表 24 个头文件内）**：
- `lh32m0xx_lhl.h`（**例程配置入口头**，三层厂商布局生效路径为各例程私有目录 `Example/LH32M0G3x/<例程名>/lh32m0xx_lhl.h`，经 Keil `IncludePath` 的 `..\` 被应用与 `lh32m0g3x_lhl_config.h` 共同包含；三层驱动层参考副本位于 `Drivers/LHL/LH32M0G3x/lh32m0xx_lhl.h`，本仓库本地扁平驱动快照对应 `Drivers/lh32m0xx_lhl.h`，会被 validator `SKIP_DIRS` 跳过，建工程须置于例程目录或单文件校验显式传入）与 `lh32m0g3x_lhl.c`（归属 `Drivers/LHL/LH32M0G3x/lib/`）：前者定义封装选择宏（`QFN48_PKG`/`QFN40_PKG`/`QFN32_PKG`）、`USE_LHL_DRIVERS`、`LHL_UART_PRINTF`（开启后由 `lhl.c` 提供 `fputc`/`fgetc`）、例程级时钟宏覆写并 `#include "lh32m0g3x_lhl_config.h"`（**注意副本差异**：驱动层参考副本硬定义 `SYS_VALUE = 16 MHz`、`HSE_VALUE = 32 MHz`，与 `lh32m0g3x_lhl_config.h` 的 `#ifndef` 默认兜底 `SYS_VALUE = (HSI_VALUE/2)/8 = 2 MHz`、`HSE_VALUE = 8 MHz` **分别相差 8 倍与 4 倍**，务必核对目标工程实际副本与 `system_lh32m0g3x.c`）；后者提供 `LHL_Delay_uS`、`LHL_Delay`、`LHL_SysTick_Init`、`LHL_IncTick/GetTick`、`LHL_RB_*`、`LHL_Divide_Round`。使用这些通用函数时 MANIFEST `depends` 须列 `lh32m0g3x_lhl.c`。
- `lh32m0g3x_owi.h`：仅 MIO 快照带 45 行空壳（`#define OWI_EN`），无任何函数；基址 `OWI_BASE 0x40012840` 落于 AFE 地址空间，RM PreB 目录无独立 OWI 章 → 全直操（L3）且标注手册未独立成章。
- `QSPI`：仅见于启动向量表名（`QSPI_IRQHandlern`/`QSPI_IRQHandler`），无驱动文件且 RM PreB 无独立章 → 暂列不用/直操区。
- `qfplib-m0-full.h` / `.a`：M0+ 软件浮点库，按目标工程现有链接配置决定。

## 声明未实现符号避坑表（SDK 实测，validator `L10` 拦截）

经 `Drivers/inc/*.h` 与 `Drivers/lib/*.c` 逐符号比对，下列 **14 个函数** 仅在头文件声明而 `.c` 无定义（排除 `static inline` 与预声明 `*_IRQHandler`），**调用即链接报错**（见 `known-pitfalls.md` P-11）：

| 头文件 | 声明未实现（禁止调用） | 替代或处理方式 |
|---|---|---|
| `lh32m0g3x_uart.h` | `LHL_UART_FlushData` | 读取 `LSR` / 接收缓冲清空 |
| `lh32m0g3x_i2c.h` | `LHL_I2C_Config` | 改用 `LHL_I2C_Init` |
| `lh32m0g3x_lptim.h` | `LHL_LPTIM_PWM_Init` | 改用 `LHL_LPTIM_Init` 或直操 |
| `lh32m0g3x_spi.h` | `LHL_SPI_Transmit`、`LHL_SPI_Receive` | 改用 `LHL_SPI_SendData`/`ReceiveData`/`TransmitReceive` |
| `lh32m0g3x_dma.h` | `LHL_DMA_SGAInit` | `.c` 已注释，按实际实现函数或 L2 处理 |
| `lh32m0g3x_rcc.h` | `LHL_RCC_DeInit`、`RCC_BackupResetCmd` | 当前库未实现，勿直接调用 |
| `lh32m0g3x_mio.h` | `MIO_GetShifterBufferAddress`、`MIO_RegisterHandleIRQ`、`MIO_UnregisterHandleIRQ`、`MIO_SetPinConfig`、`MIO_SetShifterConfig`、`MIO_SetTimerConfig` | 改用 `LHL_MIO_*` 封装或官方 MIO 驱动写法 |

## 风格与返回值纪律总表

| 风格 | 外设 | 返回值处理 |
|---|---|---|
| S（SPL 式） | RCC、GPIO、EXTI、PMU、DMA、MACL、CROSSLINK、CRC、ADC、BTIM、TIM、LPTIM、IWDG、SPI、UART、I2C、MIO、FLASH | 多数返回 `void`，靠 `GetFlag/GetPending/GetError` 确认；**必查 `LHL_StatusTypeDef` 例外**：`LHL_RCC_ClockConfig`、`LHL_ADC_Init`、`LHL_REF_Init`、`LHL_ADC_Single/DualChannelSequencerInit`、`LHL_ADC_PollForConversion` |
| H（HAL 式） | DMAMUX、RTC、EEPROM 仿真 | 一律检查 `LHL_StatusTypeDef` 返回值 |
| 混 | DAC | `LHL_DAC_Init` 返回 `LHL_StatusTypeDef` 必查；其余 4 个为 `void` |

## 无前缀函数名单（合法库函数，勿误判为编造）

- RCC：`RCC_AHBPeriphClockCmd`、`RCC_APB1PeriphClockCmd`、`RCC_APB2PeriphClockCmd`、`RCC_RTCCLKConfig`、`RCC_RTCCLKCmd`
- RTC 等待：`RTC_WaitForReadSync`、`RTC_WaitForWriteDone`
- PWR：`PWR_BackupAccessCmd`
- MACL / MIO：允许 `MACL_*`、`MIO_*` 前缀与 `LHL_*` 并存。

## 头文件读取协议（工作流程第 0.5 步）

1. **定位**：确认工程内存在 `Drivers/LHL/LH32M0G3x/inc/`；不存在 → 立即停报，不凭记忆或参考手册拼装代码。
2. **按需实读**：打开待用外设 `.h`，逐个核对结构体全字段（禁漏 `Reserved` 等成员）、原型与非连续枚举（禁止按整数顺序猜）。
3. **以工程实物为准**：发现工程库与本索引有出入，或缺 `mio.c`/`xlink.c` 等源文件（P-08），以工程实际为准并在交付说明申报。
4. **行为核对**：需确认 Init 是否内部开时钟、是否强改字段或存在类似 `LHL_ADC_GetPending` 的实现逻辑问题时，实读 `lib/*.c` 验证。
