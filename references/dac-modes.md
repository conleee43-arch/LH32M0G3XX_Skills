# dac-modes —— DAC 三模式：电压 / 4-20mA（HART 通路）/ PWM（RM §13）

> **验证状态（分模式说清）**：
> - **电压模式：仅官方例程/源码复核**（本仓库无独立上板记录，字段口径核对自 `DAC_VOUT` 例程与 `lh32m0g3x_dac.h/.c`）。
> - **电流模式与 HART 发送通路：4mA 点与测试码已上板**（4mA 恒流点码值 10923，250Ω 上 1.00V；HART 发送 `{0x55,0xAA}` 测试码在 250Ω 上约 250mV p-p，即约 1mA p-p 注入）。4mA 以外量程点、HART 协议帧与接收通路**未验证**。
> - **PWM 模式、管脚监测：未验证**。
> - 三方来源：手册 RM PreB §13.3.1–§13.3.6、§13.4；LHL 来源 `lh32m0g3x_dac.h/.c`。

## 目录

- [API 索引与 DAC_KEY 铁律](#api-索引与-dac_key-铁律)
- [DAC_InitTypeDef 字段与位段映射](#dac_inittypedef-字段与位段映射)
- [电压模式（官方例程/源码复核）](#电压模式官方例程源码复核)
- [电流模式与 HART 片内通路（4mA 点与发送测试码已上板）](#电流模式与-hart-片内通路4ma-点与发送测试码已上板)
- [PWM 模式（RM §13.3.3，未验证）](#pwm-模式rm-1333未验证)
- [管脚监测（RM §13.3.5–13.3.6，LHL API 可用，未验证）](#管脚监测rm-13351336lhl-api-可用未验证)
- [寄存器直操区（RM §13.4，L2）](#寄存器直操区rm-134l2)

## API 索引与 DAC_KEY 铁律

| 函数 | 返回 | 纪律 |
|---|---|---|
| `LHL_DAC_Init(DAC_InitTypeDef*)` | `LHL_StatusTypeDef` | **必须检查返回值**（DAC 是混合风格，其余 4 个为 void） |
| `LHL_DAC_Start(void)` / `LHL_DAC_Stop(void)` | `void` | 置/清 CTRL 的 `DAC_EN` 位，保留其余配置 |
| `LHL_DAC_SetData(uint16_t data)` | `void` | 内部自动拼 `DAC_KEY`（`0x6E940000`）写 `DAC_DATA` |
| `LHL_DAC_SetRange(DAC_VOLTAGE_RANGE_t)` | `void` | 运行时改电压量程（只改 `DAC_Range` 位段） |

**DAC_KEY 铁律（RM PreB §13.4 `DAC_DATA`）**：直接写 `pDAC->DATA`（对应 RM PreB §13.4 `DAC_DATA` 寄存器，偏移 `0x04`；注意结构体成员名为 **`DATA`** 而非 `DAC_DATA`，见 `lh32m0g3x_dac.c:80`）时，高 16 位 `[31:16]` 必须写 `DAC_KEY`（`0x6E94`）；调用 `LHL_DAC_SetData` 时库内已自动拼接，勿重复叠加。

## `DAC_InitTypeDef` 字段与位段映射

`LHL_DAC_Init` 将 8 个字段直接拼入 `pDAC->CTRL`（基址 `0x40012850`，偏移 `0x00`），**必须逐个显式赋值**：

| 字段 | 类型与枚举 | CTRL 位段 | 手册 | 取值要点 |
|---|---|---|---|---|
| `Output_Mode` | `DAC_OUTPUT`=0、`OWI_OUTPUT`=1、`PWM_VOLTAGE_OUTPUT`=2、`PWM_DIGITAL_OUTPUT`=6 | `OUT_MODE[7:5]` | §13.3.1/§13.3.3/§13.4 | 枚举值非连续（0/1/2/6），照抄头文件；**注意：`PWM_DIGITAL_OUTPUT = 6`（`3'b110`）在 RM PreB §13.4（p.138）标注为“保留”**，启用前须向原厂核实正式版手册 |
| `DAC_Mode` | `DAC_VOLTAGE_MODE`=0、`DAC_CURRENT_MODE`=1 | `DAC_MODE[4]` | §13.3.1/§13.3.2 | 牵动 FB 接法与 FILTER 要求 |
| `DAC_Voltage_Range` | `DAC_VOLTAGE_RANGE_5V`=0、`DAC_VOLTAGE_RANGE_2P5V`=1、`DAC_VOLTAGE_RANGE_1P2V`=2、`DAC_VOLTAGE_RANGE_AVDD`=3 | `DAC_Range[2:1]` | §13.3.1/§13.4 | 5V 绝对档条件见 P-04；AVDD 档随 AVDD（RM PreB p.138 误印为 `0x1=AVDD`，以头文件枚举 `3` 为准） |
| `CLoad_Capability` | `DAC_CLOAD_0_to_100pF`=0、`DAC_CLOAD_0_to_25nF`=**4**、`DAC_CLOAD_25_to_50nF`=5、`DAC_CLOAD_50_to_75nF`=6、`DAC_CLOAD_75_to_100nF`=7 | `CLOAD_100NF_EN[15]` + `CLOAD_MODE[14:13]` | §13.3.1/§13.4 | **枚举非连续（0/4/5/6/7），禁按 1/2/3 猜**；电压模式负载仍受 ≤22nF 约束 |
| `LoopN_Div` | `FunctionalState` | `LOOPN_DIV_EN[12]` | §13.3.2/§13.3.5 | LOOPN 分压电阻使能；**非电流模式 Init 强制改 `DISABLE`** |
| `Filter` | `FunctionalState` | `DAC_FILTER_EN[9]` | §13.3.2 | 电流/HART 必须 `ENABLE`（开启后约 75kΩ+47nF 截止 ~45Hz，高频电压输出需 `DISABLE`） |
| `Trigger` | `DAC_TRIGGER_SOFTWARE`=0、`DAC_TRIGGER_HARDWARE` | `HARD_TRIG_EN[8]` | §13.3.4 | 软件触发写 DATA 即更新 |
| `PWM_Drive_Strength` | `DAC_DRV_STR_WEAKEST`=0、`DAC_DRV_STR_WEAK`=1、`DAC_DRV_STR_STRONG`=2、`DAC_DRV_STR_STRONGEST`=3 | `DAC_PWMDIG_DR[11:10]` | §13.3.3 | 仅数字 PWM 有效；**非该模式 Init 强制最弱档** |

**Init 内部行为**：自动先开 AFE（APB2）与 DAC（APB1）时钟，先清 `DAC_EN` 再配置，最后返回 `LHL_OK`。

## 电压模式（官方例程/源码复核）

```c
DAC_InitStructure.Output_Mode        = DAC_OUTPUT;
DAC_InitStructure.DAC_Mode           = DAC_VOLTAGE_MODE;
DAC_InitStructure.DAC_Voltage_Range  = DAC_VOLTAGE_RANGE_2P5V;
DAC_InitStructure.CLoad_Capability   = DAC_CLOAD_0_to_25nF;
DAC_InitStructure.Filter             = DISABLE;
DAC_InitStructure.Trigger            = DAC_TRIGGER_SOFTWARE;
DAC_InitStructure.LoopN_Div          = DISABLE;
DAC_InitStructure.PWM_Drive_Strength = DAC_DRV_STR_WEAKEST;
if (LHL_DAC_Init(&DAC_InitStructure) != LHL_OK) { /* 错误处理 */ }
LHL_DAC_Start();
```

板级约束：
- **FB 短接（P-03）**：电压模式下 `FB`（QFN40 pin23，其它封装以 Datasheet 为准）须片外短接到 DAC 输出脚（`DAC/OWI1`，QFN40 pin17），短接后 **`AIN9` 不可再作 ADC 输入**。
- **5V 绝对档（P-04）**：`DAC_VOLTAGE_RANGE_5V` 要求 `AVDD > 5.02V`；负载 ≥1kΩ、电容负载 ≤22nF（§13.3.1）。
- **管脚互斥**：`DAC/OWI1`（QFN40 pin17，其它封装以 Datasheet 为准）复用，启用 DAC 输出不能再用 `OWI1`；若开启滤波，复用脚 `AIN10/FILTER/HART`（QFN40 pin24）不可再作 ADC/IEXC 通道。

## 电流模式与 HART 片内通路（4mA 点与发送测试码已上板）

- **片内通路（RM §13.3.2 图 27）**：LHE2700 `HART_OUT` → `CHART`（1nF）→ `FILTER`（`AIN10/FILTER/HART`，QFN40 pin24，其它封装以 Datasheet 为准；启用后 **`AIN10` 不可再作 ADC 输入或 IEXC 输出**）；`CFILTER`（47nF）对 AGND；外部电流阱为 NPN＋50Ω 采样电阻＋`FB`（`AIN9/FB`，QFN40 pin23），同时占用 DAC 输出脚（QFN40 pin17）与 `LOOPN` 环路端子。
- **核心参数**：`DAC_Mode = DAC_CURRENT_MODE`、`Filter = ENABLE`；换算公式 **`ILOOP = DAC_DATA / 2^16 × 24 mA`**（4mA ≈ 10923，20mA ≈ 54613）。
- **回流隔离（P-02）**：环路回流走 `Loop-/LOOPN`（−1.2V~0V），与 IEXC 回流（回 AGND）物理分开。
- 异常排障链（P-05）：`FILTER_EN` → `CHART`/`CFILTER` → 电流阱回路 → `DAC_DATA` 换算。

## PWM 模式（RM §13.3.3，未验证）

`Output_Mode` 选 `PWM_VOLTAGE_OUTPUT`（2）或 `PWM_DIGITAL_OUTPUT`（6，此时才配 `PWM_Drive_Strength`）。优先走 L1 API 并声明未验证。**手册冲突申报**：`lh32m0g3x_dac.h` 定义 `PWM_DIGITAL_OUTPUT = 6u`（`3'b110`），但 RM PreB §13.4 `CTRL.OUT_MODE[7:5]`（p.138）将 `3'b110` 标注为“保留”，使用数字 PWM 模式前必须向原厂/代理商索取正式版手册核实。

## 管脚监测（RM §13.3.5–13.3.6，LHL API 可用，未验证）

经 RM PreB §13.3.5/§13.3.6（p.136–137）与 `lh32m0g3x_adc.h` 实证，以下两项监测均已有现成 LHL API，**无需寄存器直操**：
- **LOOPN 管脚监测（RM §13.3.5）**：配置 `DAC_InitStructure.LoopN_Div = ENABLE`（开启内部分压），再用 `ADC1` 选择内部通道 `AINP = ADC1_AINP_LOOPP`、`AINM = ADC1_AINM_LOOPN`（通道编码 `0x14`）；PGA=1 时 ADC 测得 `-LOOPN / 24`（0~50mV）。
- **DAC 管脚监测（RM §13.3.6）**：`ADC1` 选择内部通道 `AINP = ADC1_AINP_DACP`、`AINM = ADC1_AINM_DACN`（通道编码 `0x13`）；PGA=1 时 ADC 测得 `DAC / 5`。

## 寄存器直操区（RM §13.4，L2）

`lh32m0g3x_dac.h` 真正未覆盖、需走 L2 寄存器直操并加 `/* REG-DIRECT: RM PreB §13.4 ... */` 注释的功能：
- **输出上下限钳位**：`CLAMPH`（基址 `0x40012850` 偏移 `0x08`，默认 `0xffff`）、`CLAMPL`（偏移 `0x0c`，默认 `0x0`）。
- **DAC 作 OWI 输出码值**：`AOUT_REG0`（偏移 `0x10`）、`AOUT_REG1`（偏移 `0x14`）。
