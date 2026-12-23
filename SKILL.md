---
name: lh32m0g3xx
description: 当需要为苏州领慧立芯（Legend Semi）LH32M0G3XX 系列 Cortex-M0+ MCU（含 LH32M0G314 等）生成、审查或排障裸机嵌入式 C / Keil 工程代码，或排查 20 秒 IWDG 自动复位、Σ-Δ ADC 满量程饱和、4-20mA/HART（LHE2700）无调制、IEXC 回流干扰、TM1622B 显示异常、QSPI 中断失效时使用。不适用于 RTOS 工程、非领慧 LH32 芯片或纯硬件原理图评审。
---

# LH32M0G3XX 专用开发 Skill

为 Legend Semi LH32M0G3XX（Cortex-M0+，最高 32 MHz）裸机工程生成、审查、排障嵌入式 C 代码，主线场景为工业变送器信号链（Σ-Δ ADC 采集 → 换算 → DAC 4-20mA 环路 / HART 输出）。

## 铁律

1. **以工程内库文件为唯一 API 活真源**：生成代码前必须先实读当前工程 `Drivers/LHL/LH32M0G3x/inc/*.h`；`references/*.md` 与 `templates/*.c` 均不替代头文件实读，无库文件时停下申报。头文件未读到的函数名一律视作不存在；永不修改 `Drivers/LHL/**` 与 `Device/**`。
2. **以厂商 LHL 库为主，手册出处必引**：优先 LHL 库 API，无 API 时才按三级用料直操寄存器。寄存器与位段断言必须标注 `RM PreB`（`LHLX-3-RM-001 LH32M0G3XX Reference Manual_CN_PreB`）精确章节号；手册未载则明写“手册未载”并停报，不推断、不反推、不凭 `.h` 位宏猜硬件逻辑。
3. **工具链与编码**：Keil（ARMCLANG）裸机无 RTOS；交付文件 UTF-8 无 BOM（LF），Keil 编译开启 `/utf-8`；不做真编译，交付必带未编译声明。

## 能力边界（先说清，不许越界承诺）

- **已上板实测**：时钟配置（4 MHz / 16 MHz）、GPIO、UART0/UART1 printf、TM1622B 显示（MIO）、IWDG 停狗；DAC 电流模式 4mA 恒流点（码值 10923）与 HART FSK 发送测试通路（仅验发送测试码，协议帧与接收未验）；ADC 单端采集一档（AIN8 对 AVSS、50SPS、PGA=1、单极性、内部 2.048V 基准 `ADC_REF_REFP_to_AVSS`，零点/1.000V 精度待回填）。
- **仅官方例程/源码复核**：TIM1 PWM（P0.5）、DAC 电压模式（`DAC_VOUT` 例程）、BTIM、EXTI、CROSSLINK。交付时按“例程/源码复核，未在本板实测”标注。
- **未验证**：ADC 差分/双路同步/序列器/校准/比较器/温度传感器、IEXC、DAC 电流模式 4mA 以外量程点、DAC 管脚监测（`LoopN_Div = ENABLE` 配合 `ADC1` 的 `LOOPP/LOOPN`、`DACP/DACN`）、DAC PWM 模式、HART 接收与协议层、DMA/DMAMUX、SPI/I2C/RTC/低功耗等其余外设。用到时先声明“未验证配方”并在交付时复标。
- **寄存器直操区**（无 LHL API 或覆盖残缺）：OWI（无驱动/手册未独立成章）、MACL 大部（§9）、CROSSLINK 大部（§10）、DAC 上下限钳位 `CLAMPH/CLAMPL` 与 OWI 码 `AOUT_REG0/1`（§13.4）、ADC 比较器阈值（§12.3.1.8/§12.4）、ADC Offset/Gain 校准流程（§12.3.2.6.2）、AFE 细位（§12.4）、DMAMUX 细模式（§8.5.1–8.5.3）、SPI CRC（§19.3.6）、QSPI（无驱动/手册未载）。
- **SDK 源码核对陷阱**：14 个“头文件已声明但 `.c` 未实现”符号（如 `LHL_UART_FlushData`、`LHL_RCC_DeInit`，清单见 api-map，检查脚本拦截）及 `LHL_ADC_GetPending(ADCx, ADC_IT_RDY)` 恒返回 `SET` 缺陷（known-pitfalls P-11/P-12）。PreB 为预发布版手册，量产结论须提醒向代理商索取正式版复核。

## 模式路由

| 模式 | 触发 | 行为 |
|---|---|---|
| 生成（默认） | “写/生成/做一个……”且未说简单示例 | 全流程：扫库→引脚表先行→代码（每 `.c` 带 3 行文件头）→检查脚本自检→坑位申报→四件套 |
| 快速生成 | 明确要求“简单示例/试一下/演示” | 仅免文件头与板级确认表；扫库、检查脚本与硬约束不可豁免 |
| 审查 | 含“审查/看看有没有问题” | 先对照硬约束与坑清单输出「必须改 / 建议改」两栏，不擅自重写；确认范围后再改 |
| 排障 | “不出波形/采不到/20s 重启/不显……” | 先查 known-pitfalls 匹配症状，一次只改一个变量，禁止顺手重构无关代码 |

## 三级用料规则（决策顺序，不可协商）

| 级 | 条件 | 用法 |
|---|---|---|
| L1 库 API | 工程 `inc/*.h` 实读到声明且 `lib/*.c` 有实现 | 直接调用；原型与枚举以工程头文件为准，禁凭 STM32 经验改名/猜值 |
| L2 库内寄存器补位 | 驱动存在但目标功能无 API | 独立函数（后缀 `_Reg` 或 `*_reg.c`）内用 `lh32m0g3x.h` 结构体直操，块首加 `REG-DIRECT:` 注释 |
| L3 全寄存器 | 外设无驱动或实现残缺（如 OWI、MACL/CROSSLINK 大部） | 按 RM PreB 章节逐寄存器写初始化序列，块首加 `REG-DIRECT:` 注释并显式申报 |

寄存器段块首一行：`/* REG-DIRECT: RM PreB §x.x.x 功能名（LHL 无 API） */`。
返回值纪律：返 `LHL_StatusTypeDef` 的入口（`LHL_RCC_ClockConfig`、`LHL_ADC_Init`、`LHL_REF_Init`、序列器 Init、`LHL_DAC_Init`、DMAMUX/RTC/EEPROM 等）**必须检查返回值**；其余 void API 靠 `GetFlag/GetPending/GetError` 后置确认。

## 工作流程（生成模式）

0. **排障/移植**：先查 [references/known-pitfalls.md](references/known-pitfalls.md) 匹配症状。
1. **扫工程内 API 库（必做）**：实读 `Drivers/LHL/LH32M0G3x/inc/*.h` 待用外设原型、结构体与枚举；与 [references/api-map.md](references/api-map.md) 冲突时以工程库为准并申报；无库文件直接停报。
2. **确认硬件信息**：具体型号（如 LH32M0G314）、封装（QFN48/40/32）、时钟源与板级接法（基准/回流/AVDD），未确认项申报假设。
3. **引脚分配表先行**：输出任何外设初始化代码**之前**先落 P0/P1/P2＋AF 冲突表，模拟脚（`AINx`/`FILTER`/`FB`/`LOOPN`/DAC）单列一栏。
4. **生成代码**：给全 Init＋IRQ＋主循环；每个 `.c` 带 3 行文件头（见下）。
5. **自检**：跑轻检查脚本（对话内代码借临时文件单扫；无运行环境须明说“未运行检查脚本”）：
   ```bash
   python -B scripts/check_lh32.py --inc <工程>/Drivers/LHL/LH32M0G3x/inc --lib <工程>/Drivers/LHL/LH32M0G3x/lib <工程目录或文件...>
   ```
   违规清零后，再人工复核盲区（参数/时序/接线/RM 章节出处/向量名/跨文件引脚冲突）。
6. **坑位申报＋交付**：对照 known-pitfalls 声明命中或规避的坑位（P-01~P-12），按四件套交付，含未编译/未上板声明。

## 硬约束（不可协商，6 条）

1. **main 首行处理 IWDG**：上电默认使能约 20s 复位（RM §17.3.1），首句 `LHL_IWDG_Stop()` 或正式 Start＋主循环喂狗。
2. **引脚表先行、模拟脚单列**：单独核对 `AIN9/FB`（QFN40 pin23）、`DAC/OWI1`（QFN40 pin17）、`AIN10/FILTER/HART`（QFN40 pin24）复用冲突（其它封装以 Datasheet 为准）；封装引出差异：`AIN11` 仅 QFN40 无（QFN32 pin22、QFN48 pin28 有），`AIN6` 仅 QFN48 有，`AIN5` QFN32 无。单端口仅 P0.0–7/P1.0–7/P2.0–4，`GPIO_PIN_8` 以上移位 UB 禁用。
3. **API 与返回值以实读为准**：未实读函数禁入代码，必查返回值入口禁裸调，声明未实现符号禁调用。
4. **寄存器与魔数必引章节**：标 `RM PreB §x.x.x`，手册未载写“手册未载”并停报。
5. **中断与等待安全**：ISR 共享量 `volatile`；ISR 内禁阻塞/延时/`printf`；硬件等待必带超时，超时分支严禁返回正常量程值（如 `0.0f`）继续参与控制；初始化后禁 `malloc/free`；`NVIC_SetPriority` 仅在 main/系统初始化集中配一次（M0+ 仅 2 位电平）。
6. **向量名逐字符抄启动文件＋未验证/未编译声明**：Keil 为 `QSPI_IRQHandlern`（带 `n`），IAR 为 `QSPI_IRQHandler`，全工程仅一份定义；未验证配方与“未经 Keil 编译验证”必须显式声明并给 PC 端 `.uvprojx` 验证路径。

## 文件头（每个 `.c` 三行，快速生成可免）

```c
/* LH32 文件头
 * module: hart_loop_out
 * pins: P1.4 (TM1622_DATA, GPIO_OUT), DAC_OUT (QFN40 pin17, ANALOG), FILTER (AIN10/FILTER/HART, QFN40 pin24, ANALOG), FB (AIN9/FB, QFN40 pin23, ANALOG)
 * vectors: (none)
 */
```

## 交付四件套

1. **代码**：工程 `.c/.h`（带 3 行文件头；快速生成免）＋自检结果（检查脚本输出＋人工硬约束核对）。
2. **引脚分配表**（全模式必出）：数字脚（`P口.脚/AF/接向`）与模拟脚分两栏，含 SWD 预留与冲突结论。
3. **接线/板级确认表**（快速生成免）：`CHART` 1nF、`CFILTER` 47nF、NPN＋50Ω 电流阱、FB 短接与否、IEXC 与环路回流分离、AVDD 电压条件。
4. **烧录与验证说明**（全模式必含未编译/未上板声明）：Keil 打开路径、SWD 烧录、编译检查单与串口/示波器首测点。

## 检查脚本盲区（申报，不追形态）

`scripts/check_lh32.py` 只查 10 条规则的正常写法（规则表见脚本头注释）。以下**不查**，靠人工复核：宏别名/括号/逗号等变体形态、向量表与 startup 一致性、跨文件引脚/向量冲突、文件头内容语义、参数数值与时序、接线正确性、RM 章节出处真伪。

## 资源导航

- 外设→头文件导航与未实现名单：[references/api-map.md](references/api-map.md)
- 引脚/AF/模拟脚＋时钟复位：[references/pins-clock.md](references/pins-clock.md)
- Σ-Δ ADC/IEXC/比较器/校准：[references/adc-sigma-delta.md](references/adc-sigma-delta.md)
- DAC 三模式/4-20mA/HART：[references/dac-modes.md](references/dac-modes.md)
- 已知坑位 P-01~P-12：[references/known-pitfalls.md](references/known-pitfalls.md)
- Keil 工程结构：[assets/keil-project-layout.md](assets/keil-project-layout.md)
- 代码骨架（结构参考，不替代扫库）：[templates/main_minimal.c](templates/main_minimal.c)、[templates/main_signal_chain.c](templates/main_signal_chain.c)
- 轻检查脚本（直接执行，勿通读）：`scripts/check_lh32.py`，规则与盲区见脚本头注释
