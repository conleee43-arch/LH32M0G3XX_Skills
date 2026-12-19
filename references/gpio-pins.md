# gpio-pins —— 引脚分配、AF 复用与模拟脚（RM §6；引脚定义以 Datasheet Pre.D 为准）

> 三方来源：手册 RM PreB §6.1.4/§6.1.8（复用）、§6.2（寄存器）、§1（48/40 脚 QFN 封装）；引脚物理脚号以对应型号 `LH32M0G3XX_Datasheet_CN_Pre.D` 与 `lh32m0xx_lhl.h` 封装宏（`QFN48_PKG`/`QFN40_PKG`/`QFN32_PKG`）为准；LHL 来源 `lh32m0g3x_gpio.h`。

## 端口与 `GPIO_InitTypeDef`（`lh32m0g3x_gpio.h` 实读）

- 端口实例：`pGPIO0`、`pGPIO1`、`pGPIO2`（对应 P0/P1/P2，单端口最多 0–15）。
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

> 注意：下表物理脚号（pin17/23/24）源自已验 40/48 脚变送器目标板核对；切换具体封装型号时须对照 Datasheet Pre.D 复核。

| 模拟功能 | 物理脚/通道 | 要点 |
|---|---|---|
| `AIN0`–`AIN11` | ADC 输入通道（`ADC0/1_AINP/AINM_AINn`） | `ADC1` 另有内部通道 `TEMPP/TEMPN`、`DACP/DACN`、`LOOPP/LOOPN`、`AVDDP/AVDDN`、`IOVDDP/IOVDDN` |
| `FILTER` | pin24（目标板封装核对） | DAC 电流模式 HART 通路滤波脚，接 `CHART`/`CFILTER`（RM §13.3.2），数字功能不得占用 |
| `FB` | pin23 ＝ `AIN9/FB` | 双身份脚：DAC 电压模式须片外短接 `pin17`（此时 **`AIN9` 不可再作 ADC 输入**）；电流模式为电流阱采样点（RM §13.3.1/§13.3.2，P-03） |
| DAC 输出 | pin17（`DAC/OWI1`） | DAC 输出与 `OWI1` 复用，用 DAC 则不可再用 `OWI1` |
| `LOOPN/LOOPP` | 环路端子 | DAC 4-20mA 回流走 `Loop-/LOOPN`（−1.2V~0V），与 IEXC 回流（AGND）物理分开（P-02）；可经 `ADC1` 内部通道监测 |

## 已定版外设引脚占用（板级冲突须逐脚复核）

- **TM1622B**：P1.4=DATA、P1.5=WR、P1.6=RD、P1.7=CS（只写，见 P-06）。
- **UART0 调试口**：P0.1 RX / P0.2 TX（`printf` 落点）。
- **DEMO LED 假设**：模板将 P0.0 用作心跳 LED；若目标板接外设推挽输出（如 LHE2700 CD），必须避让（见 P-10）。

## SWD 调试脚预留

SWD 调试脚（RM §24.2）必须在引脚表预留、禁止分给外设；具体物理脚位按对应封装的 Datasheet Pre.D 核对，勿凭其它 Cortex-M0+ 经验填写。

## 冲突检查法（落表后逐项核对）

1. **同脚多用**：同一 `P口.脚` 不得重复分配（时分复用须显式申报）。
2. **模拟/数字互斥**：`FILTER`、`FB`、`DAC` 输出脚禁被数字 AF 占用；用 `AIN9` 则不得启用 DAC 电压模式（由 validator `L13` 检查）。
3. **回流与通道白名单**：IEXC 输出脚仅限 `AIN2/3/4/5/7/8/10/11`（validator `L14` 检查），回流与 DAC 环路分开声明。
4. **SWD 预留**：确认调试脚未分配外设。
5. **MANIFEST 对照**：各 `.c` 文件头 `pins:` 行汇总与引脚总表逐项对齐，防止跨文件冲突（validator `R14` 检查）。
