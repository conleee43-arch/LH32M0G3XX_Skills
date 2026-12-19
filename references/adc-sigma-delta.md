# adc-sigma-delta —— 双路 24 位 Σ-Δ ADC 与 IEXC（RM §12）

> **验证状态（先说清）**：API 主体以 `lh32m0g3x_adc.h/.c` 实读为准。
> **单端一档已上板**：AIN8 对 AVSS、50SPS、PGA=1、单极性、连续转换、内部 2.048V 基准 `ADC_REF_REFP_to_AVSS`、UART1 打印跑通（注：先前上板曾用 `Reference=2048.0f` 作 mV 缩放特例；**LHL 驱动官方单位为伏特 V**，零点/1.000V 精度待回填）。
> 其余配方（差分/双路同步/序列器/校准/比较器/温度传感器/IEXC）均标**未验证**，生成时按硬约束 5 显式声明。
> 三方来源：手册 RM PreB §12（重点 §12.3.1.5–12.3.1.8、§12.3.2.6、§12.4）；LHL 来源 `lh32m0g3x_adc.h/.c`。

## 架构与配置入口

- 两路独立 Σ-Δ ADC：`ADC_0`（=1）、`ADC_1`（=2），`LHL_ADC_Init(ADC_ID_t ADCx, ADC_InitTypeDef*)` 返回 `LHL_StatusTypeDef`，**必须检查**。
- **AFE 与 ADC 时钟（`lh32m0g3x_adc.c` 实证）**：`LHL_ADC_Init`（`:26, 33, 63`）与 `LHL_REF_Init`（`:393`）内部均已调用 `RCC_APB2PeriphClockCmd` 开启 `RCC_APB2ENR_AFEEN_Msk`（RM PreB §4.3）及 `ADC0EN`/`ADC1EN` 时钟；反初始化与停止用 `LHL_ADC_Stop(ADCx)`、`LHL_ADC_DeInit(ADCx)`。

## 基准配置（先于 ADC Init）

`LHL_REF_Init(REF_InitTypeDef*)`（返回 `LHL_StatusTypeDef` 必查），结构体字段：

| 字段 | 取值（`lh32m0g3x_adc.h` 实读） | 说明 |
|---|---|---|
| `VREF` | `REF_INTERNAL_2P5V / 2P048V / 1P25V / 4P096V / REF_INTERNAL_OFF` | REF0 基准电压（给 ADC 的 VREF） |
| `VREF_Boost` | `ENABLE / DISABLE` | `REFBUF0_BOOST_EN`（AFE 细位，§12.4） |
| `VDRIVE` | 同上枚举 | REF1 基准电压（VDRIVE 引脚驱动） |
| `VDRIVE_Boost` | `ENABLE / DISABLE` | `REFBUF1_BOOST_EN`（§12.4） |

运行时改基准：`LHL_ADC_SetVREF(REF_VOLTAGE_t, NewState)`、`LHL_ADC_SetVDRIVE(...)`。
每路 ADC 的基准源选择在 `ReferenceSelect` 里选：`ADC_REF_REFP_to_REFN`、`ADC_REF_EXTREFP_to_EXTREFN`、`ADC_REF_REFP_to_AVSS`、`ADC_REF_VDRIVE_to_AVSS`。
**硬约束（P-09）**：用内部基准＋`ADC_REF_REFP_to_REFN` 时，REFN 脚必须在板上接 AGND；REFN 悬空（经连接器引出未接）则满量程饱和，此时必须改 `ADC_REF_REFP_to_AVSS`。生成代码前先确认板上 REFN 接法，不许默认照抄模板的 `REFP_to_REFN`。

## `ADC_InitTypeDef` 字段表（`lh32m0g3x_adc.h` 实读，逐字段显式赋值）

| 字段 | 类型/枚举 | 要点 |
|---|---|---|
| `Mode` | `ADC_MODE_IDLE / CONTINUOUS_CONVERSION / SINGLE_CONVERSION` | 连续或单次 |
| `Trigger` | `ADC_TRIGGER_SOFTWARE / HARDWARE` | 启动触发源 |
| `AINP` / `AINM` | `uint8_t`，填通道枚举 | `ADC0` 用 `ADC0_AINP_AIN0..AIN11 / AVSS / REFP`；`ADC1` 另有 `TEMPP/TEMPN`、`DACP/DACN`、`LOOPP/LOOPN`、`AVDDP/AVDDN`、`IOVDDP/IOVDDN` 内部通道。**就地警告（Datasheet Pre.D）**：① **`AIN11`**：QFN32（pin22）与 QFN48（pin28）均引出，仅 QFN40（LH32M0G314）无引出；② **`AIN6`**：**仅 QFN48 引出**（QFN40 与 QFN32 均无引出）；③ **`AIN5`**：**QFN32 无引出**（QFN40 与 QFN48 引出）；④ 启用 DAC 电压模式时 `AIN9/FB` 互斥，启用 DAC 滤波/HART 时 `AIN10/FILTER/HART` 互斥 |
| `PGA` | `ADC_PGA_GAIN_1/2/4/8/16/32/64/128` 或 `ADC_PGA_BYPASS` | 增益或旁路 |
| `FS` | `ADC_DATA_RATE_t` | 数据率：7813..15 SPS 与 50..2.5 SPS 两组（枚举原样抄头文件）；建立时间/滤波见 §12.3.2.6 |
| `Code` | `ADC_CODE_UNIPOLAR / BIPOLAR` | 输出码型单/双极性 |
| `ReferenceSelect` | `ADC_REF_SELECT_t` | 见上节 |
| `REF_BUFP` / `REF_BUFM` | `FunctionalState` | 基准正/负输入缓冲器 |
| `REF_Precharge` | `FunctionalState` | 基准采样电容预充电（增加少许功耗） |
| `Reserved` | `uint8_t` | 保留位，显式置 `0U`（`lh32m0g3x_adc.h:264`） |
| `Reference` | **`float`** | **官方换算单位：伏特（V）或欧姆（Ω）**（`lh32m0g3x_adc.h:266`、`lh32m0g3x_adc.c:305-337`）。`LHL_ADC_GetVoltage` 按该值返回 V，`LHL_ADC_GetTemperature` 公式 `3022000.0f / Reference` 亦强制要求 V（若误填 `2048.0f` mV 会导致温度差 1000 倍） |

## 转换流程配方（单端一档已上板；其余未验证）

```c
/* 轮询式读数骨架：函数名与签名均出自 lh32m0g3x_adc.h */
if (LHL_ADC_PollForConversion(ADC_0, timeout) == LHL_OK)   /* 带超时等待，满足硬约束 7 */
{
    uint32_t raw = LHL_ADC_GetData(ADC_0);
    float volt = LHL_ADC_GetVoltage(raw, &ADC_InitStructure);  /* 返回单位：V */
}
```

- 启动/停止：`LHL_ADC_Start(ADCx)` / `LHL_ADC_Stop(ADCx)`。
- **中断与标志陷阱（见 P-12）**：`LHL_ADC_ITConfig(ADCx, ADC_IT_RDY | ADC_IT_ERR, ...)` 开启中断。**切勿调用 `LHL_ADC_GetPending(ADCx, ADC_IT_RDY)` 判断数据就绪**——`lh32m0g3x_adc.c:211-214` 存在缺陷（`ADC_IT_FLAG != ADC_IT_ERR` 时恒返回 `SET`）。轮询就绪请使用 `LHL_ADC_PollForConversion`，中断内判标志请直接读取 `pADC->ADC_STATUS_0/1` 的 `RDYN` 位并注明 RM §12.4。
- DMA：`LHL_ADC_DMACmd(ADCx, NewState)`（未验证）。
- 双路同步采样：`LHL_ADC_SetSync(NewState)`（RM §12.3.2.3，未验证）。

## 通道序列器（未验证）

- 单路：`LHL_ADC_SingleChannelSequencerInit(ADC_InitTypeDef*, ADC_SingleCSInitTypeDef*)`；双路：`LHL_ADC_DualChannelSequencerInit(...)`，均返回 `LHL_StatusTypeDef` 必查。
- 每路最多 8 通道（`ADC_MAX_SEQUENCER_CHANNELS`），`Active_Channels` 2..8；结构体 `ADC_Data_t` / `ADC_DualData_t`（含 `Dummy0..3` 占位字）按头文件原样取字段，勿按数组下标猜偏移。

## 温度传感器（RM §12.3.1.7，未验证）

`LHL_ADC_SetTempSensor(NewState)` 开关，经 `ADC1` 的 `TEMPP/TEMPN`（`ADC1_AINP_TEMPP`/`ADC1_AINM_TEMPN`）采集，须配 `ADC_CODE_BIPOLAR`、推荐 `PGA=1`，用 `LHL_ADC_GetTemperature(raw, &ADC_Init)` 换算（依赖 `Reference` 为伏特口径，具体系数见 RM §12.3.1.7）。

## IEXC 激励电流源 / 偏置电压 / 烧毁电流（未验证）

入口（`lh32m0g3x_adc.h` 实读）：

```c
LHL_ADC_StartExcitationCurrent(IEXC_SOURCE_t source, IEXC_RANGE_t range, IEXC_CHANNEL_t channel);
LHL_ADC_StopExcitationCurrent(IEXC_SOURCE_t source);
LHL_ADC_StartBiasVoltage(VBIAS_CHANNEL_t channel);   /* RM §12.3.1.6，虽为位掩码但限单通道（禁 | 多选）；封装禁选：QFN40 无 AIN11/AIN6，QFN32 无 AIN5/AIN6；DAC 电压/滤波模式禁选 AIN9/AIN10 */
LHL_ADC_StopBiasVoltage(void);
LHL_ADC_StartBurnoutCurrent(ADC_ID_t ADCx, BURNOUT_CURRENT_t current);
LHL_ADC_StopBurnoutCurrent(ADC_ID_t ADCx);
```

- **激励电流源（RM §12.3.1.5）**：路数 `EXC_CURRENT_SRC0 / SRC1 / DUAL`；档位 `IEXC_RANGE_t` 含 `0/50/100/.../500/600/700/800/900/1000 µA`（原样抄枚举）。
- **输出通道白名单（`IEXC_CHANNEL_t`）**：LHL 头文件枚举仅允许 **`AIN2, AIN3, AIN4, AIN5, AIN7, AIN8, AIN10, AIN11`**（注：RM §12.3.1.5 文字提及 `AIN6`，但不仅驱动枚举未包含 `AIN6`，且按 **Datasheet Pre.D，`AIN6` 仅 QFN48 引出**，QFN40 与 QFN32 均无引出）。
  - **复用互斥警告（`AIN10/FILTER/HART`）**：RM PreB §13.3.1/§13.3.2 图 26/27 明确 `AIN10` 与 DAC `FILTER/HART` 同脚复用；启用 DAC 滤波或 HART 环路通路时**禁止**对 `EXC_CURRENT_AIN10` 输出 IEXC（validator `L14` 拦截）。
  - **封装引出差异警告（`AIN5` / `AIN6` / `AIN11`，按 Datasheet Pre.D 实核）**：白名单为驱动全系列枚举——① **`AIN11`**：**QFN32（pin22）与 QFN48（pin28）均引出**，**仅 QFN40（LH32M0G314）无 `AIN11` 物理引脚引出，禁止用于 `EXC_CURRENT_AIN11`**（validator `L14` 按 MANIFEST `mcu` 字段拦截）；② **`AIN6`**：**仅 QFN48 引出**（QFN40 与 QFN32 均无引出，且 `IEXC_CHANNEL_t` 未包含）；③ **`AIN5`**：**QFN32 无引出**（QFN40 与 QFN48 引出；QFN32 工程禁止用于 `EXC_CURRENT_AIN5` 与 ADC 输入）。
- **VBIAS 偏置（RM §12.3.1.6）**：偏压 `AVDD/2`。**三项就地警告**：① 虽 `VBIAS_CHANNEL_t` 定义为位掩码（`0x0001u..0x0800u`），但 RM §12.3.1.6 明确**同时只能选一个模拟输入通道输出（禁止按位或 `|` 多选）**；② **按 Datasheet Pre.D 封装限制**：**QFN40（LH32M0G314）无 `AIN11` 与 `AIN6`**（禁选 `BIAS_VOLTAGE_AIN11`/`BIAS_VOLTAGE_AIN6`），**QFN32 无 `AIN5` 与 `AIN6`**（禁选 `BIAS_VOLTAGE_AIN5`/`BIAS_VOLTAGE_AIN6`，QFN32 pin22 有 `AIN11`），**QFN48 均引出**（`AIN11` 在 pin28）；③ 启用 DAC 电压模式时禁止对 `AIN9/FB` 叠加 VBIAS，启用 DAC 滤波/HART 时禁止对 `AIN10/FILTER/HART` 叠加 VBIAS。
- **烧毁电流**：`0 / 0.5 / 2 / 4 µA`（`BURNOUT_CURRENT_t`），按 ADC 分别开关。
- **回流铁律（见 P-02）**：IEXC 电流回流片外经负载回 **AGND**，与 DAC 环路回流（`Loop-/LOOPN`）物理上不可混接。

## 错误、比较器与校准（L1 API ＋ L2 寄存器直操区）

- **错误框架（L1 API，RM §12.3.2.4.2）**：`LHL_ADC_ErrorConfig(ADC_ERRs 掩码, NewState)`、`LHL_ADC_GetError(ADC_ERR)`；全开掩码 `ADC_ERROR_ALL`。
- **数字比较器阈值（L2 寄存器直操区，RM §12.3.1.8 / §12.4）**：`lh32m0g3x_adc.h` 无阈值配置 API。寄存器 `ADC_0/1_HI/LO_COMPARATOR`（基址 `0x40012880`，ADC0 HI `0x3c`/LO `0x40`，ADC1 HI `0x68`/LO `0x6c`，补码格式），直操加 `/* REG-DIRECT: RM PreB §12.3.1.8/§12.4 比较器阈值（LHL 无 API） */`。
- **Offset/Gain 校准（L2/L3 流程型直操区，RM §12.3.2.6.2）**：`lh32m0g3x_adc.h` 无校准 API。写码前必须回手册 §12.3.2.6.2 原文核对寄存器与时序步骤，禁凭概述编造位名。
- **AFE 细位（L2 寄存器直操区，RM §12.4）**：`ADC_SUBSYS_USER` / `AFE` 中未被 `REF_InitTypeDef` 覆盖的位（如 `PSW_EN` 等），直操时逐位列表并引章节。
