# known-pitfalls —— 已知坑位清单（P-01 ～ P-12）

> 格式：症状 / 原因 / 修法 / 依据。排障模式第 0 步与生成模式第 5 步必须逐条核对本表；新坑经实测确认后按同格式回写。

## P-01 上电约 20 秒必复位

- **症状**：程序运行约 20 秒整机自动复位循环。
- **原因**：IWDG 上电默认使能（RM PreB §17.3.1），`main()` 未停狗也未喂狗。
- **修法**：`main()` 首句调用 `LHL_IWDG_Stop()`，或正式配置 `LHL_IWDG_Start()`＋主循环 `LHL_IWDG_Reload()`（validator `L1` 检查）。
- **依据**：RM PreB §17.3.1；PWM-P05 例程 `main.c` 首行范式。

## P-02 IEXC 回流与 DAC 环路回流混接

- **症状**：环路电流不准或激励测量相互干扰。
- **原因**：IEXC 电流回流片外经负载回 AGND；DAC 环路回流走 `Loop-/LOOPN`（−1.2V~0V），两条回流路径物理上不可混接。
- **修法**：板级接法与代码注释双处声明回流落点分离（validator `L4` 检查）。
- **依据**：RM PreB §12.3.1.5 / §13.3.2。

## P-03 DAC 电压模式 FB 悬空或误用 AIN9（及 AIN10/FILTER 复用）

- **症状**：DAC 电压输出不跟随，或 `AIN9` / `AIN10` 读数严重异常。
- **原因**：电压输出模式（RM §13.3.1 图 26）下 `FB`（`AIN9/FB`，QFN40 pin23，其它封装按 Datasheet 核对）须片外短接到 DAC 输出脚（`DAC/OWI1`，QFN40 pin17）作反馈，短接后 `AIN9` 不能再作 ADC 输入；电流模式下 `FB` 为电流阱采样点，不可混用。另 `AIN10` 与 `FILTER/HART`（QFN40 pin24）同脚复用，启用 DAC 滤波或 HART 时 `AIN10` 不可再作 ADC/IEXC 通道。
- **修法**：按模式在接线表二选一申报（validator `L3`、`L13`、`L14` 检查）。
- **依据**：RM PreB §13.3.1 / §13.3.2 图 26/27。

## P-04 5V 输出档不满幅与负载超限

- **症状**：DAC 电压输出达不到目标高电平。
- **原因**：`DAC_VOLTAGE_RANGE_5V` 为绝对输出档，要求 `AVDD > 5.02V`（与外部 VREF 无关）；同时电压模式要求负载 ≥1kΩ、电容 ≤22nF。
- **修法**：目标最大 4.5V 时可用 `AVDD = 5V`（留余量核算）；5V 档须声明 `AVDD > 5.02V`（validator `L7` 检查）。
- **依据**：RM PreB §13.3.1。

## P-05 HART 环路无调制或电流整体偏移

- **症状**：4–20mA 静态电流正常但 HART FSK 无调制，或环路电流偏移。
- **原因链**：`FILTER_EN` 未置 1；`CHART`(1nF) / `CFILTER`(47nF) 未按图 27 接；外置 NPN＋50Ω＋`FB` 未成回路；`DAC_DATA` 换算公式错误。
- **修法**：走 RM §13.3.2 片内通路：LHE2700 `HART_OUT`→`CHART`→`FILTER`（`AIN10/FILTER/HART`，QFN40 pin24，其它封装按 Datasheet 核对，启用后 `AIN10` 不可作 ADC/IEXC）、`CFILTER` 对 AGND、`DAC_CURRENT_MODE`＋`Filter = ENABLE`（validator `L2` 检查），`ILOOP = DAC_DATA / 2^16 × 24 mA`。
- **依据**：RM PreB §13.3.2 图 27；HART 发送上板实测。

## P-06 TM1622B 引脚与只写及初始化顺序约束

- **症状**：LCD 不显或通信时序错乱。
- **原因**：引脚占用 P1.4=DATA、P1.5=WR、P1.6=RD、P1.7=CS，且驱动只支持写（RD 不作读回）；驱动在 Init 时按当时 `PCLK2` 计算分频。
- **修法**：复用官方 MIO_TM1622B 例程驱动，且 `SystemClock_Config()` 必须在 `TM1622B_Init()` **之前**执行。
- **依据**：MIO_TM1622B 例程实测。

## P-07 向量名须按工具链照抄（QSPI 尾 n 差异）

- **症状**：QSPI 中断永不触发，且编译链接不报错。
- **原因**：Keil 启动文件向量名为 `QSPI_IRQHandlern`（尾带 `n`），IAR 启动文件为无尾 `n` 的 `QSPI_IRQHandler`；写错后变成普通函数被弱符号覆盖。
- **修法**：逐字符照抄所用工具链的 `startup_lh32m0g3x.s`（validator `R1`/`L8` 检查）。
- **依据**：Keil/IAR 启动文件与 `lh32m0g3x_lhl_config.h` 实测。

## P-08 工程快照驱动集不一致

- **症状**：跨工程移植后 `MIO`/`XLINK` 符号链接失败。
- **原因**：不同官方例程包的 `Drivers/lib/` 文件数不同（全量 `Drivers/lib/` 实存 **23 个 `.c`**，`MIO_TM1622B` 工程组默认加入 **22 个**，`xlink.c` 为第 23 个按需加入；`PWM`/`DAC` 例程包仅带 **21 个 `.c`**，缺 `mio.c`/`xlink.c`）。
- **修法**：建工程按全量基线检查文件清单，缺文件先补齐再编码。
- **依据**：三份官方例程 diff 实测。

## P-09 内部基准＋REFP_to_REFN 但 REFN 悬空导致满量程饱和

- **症状**：ADC 读数顶满量程，不随输入变化。
- **原因**：选 `ADC_REF_REFP_to_REFN` 时基准负端取 `REFN` 脚；若板上 `REFN` 经连接器悬空未接 AGND，基准压差不成立。
- **修法**：板上将 `REFN` 接 AGND，或代码改用 `ADC_REF_REFP_to_AVSS`。生成代码前必核 `REFN` 板级接法。
- **依据**：单端上板核对实证（`VREF-` 引脚悬空复现）。

## P-10 模板 P0.0 心跳假设与板级外设输出对打

- **症状**：同一固件在 DEMO 板正常，在目标板出现环路电流偏高且周期跳变。
- **原因**：模板默认将 `P0.0` 配为 LED 推挽输出并周期翻转，而目标板上 `P0.0` 接 LHE2700 `CD` 推挽输出，两路推挽对打注入额外电流。
- **修法**：引脚表先行时逐脚核对目标板原理图，不盲抄模板 LED 假设；冲突脚改配输入或取消翻转。
- **依据**：DEMO 板与 HART 目标板对照实测。

## P-11 头文件已声明但 `.c` 未实现符号（UNIMPL 链接报错）

- **症状**：代码引用 `lh32m0g3x_*.h` 内真实存在的函数原型，编译通过但链接报 `Undefined symbol`。
- **原因**：当前版本 LHL SDK 中存在 14 个仅声明未实现的函数（如 `LHL_UART_FlushData`、`LHL_I2C_Config`、`LHL_LPTIM_PWM_Init`、`LHL_SPI_Transmit/Receive`、`LHL_DMA_SGAInit`、`LHL_RCC_DeInit`、`RCC_BackupResetCmd` 及 6 个 `MIO_*` 非内联函数）。
- **修法**：第 0.5 步核对头文件后切勿调用上述符号（清单见 `api-map.md`），交付前用 validator `L10` 自动拦截。
- **依据**：`Drivers/inc/*.h` 与 `Drivers/lib/*.c` 全量符号比对实测。

## P-12 `LHL_ADC_GetPending(ADCx, ADC_IT_RDY)` 恒返回 `SET`

- **症状**：用 `LHL_ADC_GetPending(ADC_0, ADC_IT_RDY)` 查询或中断判据时永远返回 `SET`，导致误读旧数据或无法区分就绪状态。
- **原因**：`Drivers/lib/lh32m0g3x_adc.c:211-214` 实现逻辑为 `if (ADC_IT_FLAG != ADC_IT_ERR) return SET;`，除 `ADC_IT_ERR` 外无条件返回 `SET`。
- **修法**：轮询就绪改用 `LHL_ADC_PollForConversion(ADCx, Timeout)`；中断内需判断就绪标志时，以 L2 直操读取 `pADC->ADC_STATUS_0/1`（RM PreB §12.4）并加 `REG-DIRECT:` 注释（validator `L12` 预警）。
- **依据**：`Drivers/lib/lh32m0g3x_adc.c:211-214` 源码实读。
