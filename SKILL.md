---
name: lh32m0g3xx
description: 当需要为苏州领慧立芯（Legend Semi）LH32M0G3XX 系列 Cortex-M0+ MCU（含 LH32M0G314 等）生成、审查或排障裸机嵌入式 C / Keil 工程代码，或排查 20 秒 IWDG 自动复位、Σ-Δ ADC 满量程饱和、4-20mA/HART（LHE2700）无调制、IEXC 回流干扰、TM1622B 显示异常、QSPI 中断失效时使用。不适用于 RTOS 工程、非领慧 LH32 芯片或纯硬件原理图评审。
---

# LH32M0G3XX 专用开发 Skill

为 Legend Semi LH32M0G3XX（Cortex-M0+，最高 32 MHz）裸机工程生成、审查、排障嵌入式 C 代码，主线场景为工业变送器信号链（Σ-Δ ADC 采集 → 换算 → DAC 4-20mA 环路 / HART 输出）。

## 基线铁律（不可动摇）

1. **违反规则的字面要求就是违反规则的精神（Violating the letter is violating the spirit）。** 没有“先给能跑的原型”“简单试一下”“按意图变通”的例外。
2. **以工程内库文件为唯一 API 活真源**：生成代码前必须先实读当前工程 `Drivers/LHL/LH32M0G3x/inc/*.h`（工作流程第 0.5 步）；`references/*.md` 与 `templates/*.c` 均不替代工程内头文件实读，无库文件时一律停下申报。
3. **以厂商 LHL 库为主，手册出处必引**：优先调用 LHL 库 API，无 API 时才按三级用料规则直操寄存器。所有寄存器与位段断言必须标注 `RM PreB`（`LHLX-3-RM-001 LH32M0G3XX Reference Manual_CN_PreB`）精确章节号；手册未载则明写“手册未载”并停报，不推断、不反推。
4. **工具链与编码**：Keil（ARMCLANG）裸机无 RTOS；交付文件一律 UTF-8 无 BOM（LF），提示 Keil 编译开启 `/utf-8` 意识；不做真编译，交付必带未编译声明。

## 能力边界（先说清，不许越界承诺）

- **已上板实测**（有本板实测记录）：时钟配置（4 MHz / 16 MHz）、GPIO、UART0/UART1 printf、TM1622B 显示（MIO）、IWDG 停狗；DAC 电流模式 4mA 恒流点（码值 10923）与 HART FSK 发送测试通路（仅验发送测试码，协议帧与接收未验）；ADC 单端采集一档（AIN8 对 AVSS、50SPS、PGA=1、单极性、内部 2.048V 基准 `ADC_REF_REFP_to_AVSS`，零点/1.000V 精度待回填）。
- **仅官方例程/源码复核**（无本仓库独立上板记录）：TIM1 PWM（P0.5）、DAC 电压模式（`DAC_VOUT` 例程）、BTIM、EXTI、CROSSLINK。交付时须按“例程/源码复核，未在本板实测”标注。
- **未验证**（API/手册存在但无专项例程或未上板）：ADC 差分/双路同步/序列器/校准/比较器/温度传感器、IEXC、DAC 电流模式 4mA 以外量程点、DAC 管脚监测（`LoopN_Div = ENABLE` 配合 `ADC1` 的 `LOOPP/LOOPN`、`DACP/DACN` 通道）、DAC PWM 模式、HART 接收与协议层、DMA/DMAMUX、SPI/I2C/RTC/低功耗等其余外设。用到时必须先声明“未验证配方”并在交付时复标。
- **寄存器直操区**（无 LHL API 或覆盖残缺）：OWI（无驱动/手册未独立成章）、MACL 大部（§9）、CROSSLINK 大部（§10）、DAC 上下限钳位 `CLAMPH/CLAMPL` 与 OWI 码 `AOUT_REG0/1`（§13.4）、ADC 比较器阈值（§12.3.1.8/§12.4）、ADC Offset/Gain 校准流程（§12.3.2.6.2）、AFE 细位（§12.4）、DMAMUX 细模式（§8.5.1–8.5.3）、SPI CRC（§19.3.6）、QSPI（无驱动/手册未载）。
- **SDK 实测陷阱**：`Drivers/` 存在 14 个“头文件已声明但 `.c` 未实现”符号（如 `LHL_UART_FlushData`、`LHL_RCC_DeInit` 等，由 validator `L10` 拦截）及 `LHL_ADC_GetPending(ADCx, ADC_IT_RDY)` 恒返回 `SET` 缺陷（见 [known-pitfalls.md](references/known-pitfalls.md) P-11/P-12）。PreB 为预发布版手册，量产结论须提醒向代理商索取正式版复核。

## 模式路由

| 模式 | 触发 | 行为 |
|---|---|---|
| 生成（默认，纪律档） | “写/生成/做一个……”且未说简单示例 | 全流程（0.5–6 步）：扫库→先出引脚表→代码（单/多文件均带 MANIFEST）→validator `--strict` 自检→坑位申报→四件套＋纪律三件 |
| 快速生成 | 明确要求“简单示例/试一下/演示” | **仅免 MANIFEST、板级确认表与纪律三件**；第 0.5 步扫库、第 4 步 validator `--strict` 与硬约束 1–9 **全部不可豁免** |
| 审查 | 含“审查/看看有没有问题”（即便伴随“顺便改好”） | **必须先**对照硬约束与坑清单输出「必须改 / 建议改」两栏，**不擅自重写**；待用户确认范围后再改代码 |
| 排障 | “不出波形/采不到/20s 重启/不显……” | 先查 [known-pitfalls.md](references/known-pitfalls.md) 匹配症状，一次只改一个变量；**严格禁止顺手重构或美化无关代码**（其余缺陷文末另列） |

## 三级用料规则（决策顺序，不可协商）

| 级 | 条件 | 用法 |
|---|---|---|
| L1 库 API | 经第 0.5 步在工程 `inc/*.h` 实读到声明且 `lib/*.c` 有实现 | 直接调用；原型与枚举以工程内头文件为准，禁凭 STM32 经验改名/猜值 |
| L2 库内寄存器补位 | 驱动存在但目标功能无 API | 在独立函数（加后缀 `_Reg` 或放 `*_reg.c`）内用 `lh32m0g3x.h` 结构体直操，块首加 `REG-DIRECT:` 注释 |
| L3 全寄存器 | 外设无驱动或实现残缺（如 OWI、MACL/CROSSLINK 大部） | 按 RM PreB 章节逐寄存器写初始化序列，块首加 `REG-DIRECT:` 注释并在交付时显式申报 |

配套铁律：
- **禁半猜 API 与禁改库**：工程头文件未读到的函数名一律视作不存在；永不修改 `Drivers/LHL/**` 与 `Device/**`。
- **禁反推直操位**：对“位名/流程待回手册原文核对”的 L2/L3 项，禁止仅凭 `lh32m0g3x.h` 位宏反推硬件逻辑，无 RM 原文时停报。
- **寄存器段强制注释**：块首一行 `/* REG-DIRECT: RM PreB §x.x.x 功能名（LHL 无 API） */`。
- **返回值纪律**：HAL 式与返 `LHL_StatusTypeDef` 入口（`LHL_RCC_ClockConfig`、`LHL_ADC_Init`、`LHL_REF_Init`、序列器 Init、`LHL_DAC_Init`、DMAMUX/RTC/EEPROM）**必须检查返回值**；其余 void API 靠 `GetFlag/GetPending/GetError` 后置确认。

## 工作流程（生成模式，0–6 步）

0. **排障/移植**：先查 [references/known-pitfalls.md](references/known-pitfalls.md) 匹配症状。
0.5. **扫工程内 API 库（必做）**：打开当前工程 `Drivers/LHL/LH32M0G3x/inc/*.h` 实读待用外设原型、结构体与枚举；与 [references/api-map.md](references/api-map.md) 冲突时以工程库为准并申报；无库文件直接停报。
1. **确认硬件信息**：确认具体型号（如 LH32M0G314）、封装（48/40 脚 QFN 等）、时钟源与板级接法（基准/回流/AVDD），未确认项申报假设。
2. **引脚分配表先行**：在输出任何外设初始化代码**之前**先落 P0/P1/P2＋AF 冲突表，模拟脚（`AINx`/`FILTER`/`FB`/`LOOPN`/DAC）单列一栏。
3. **生成代码**：给全 Init＋IRQ＋主循环；纪律档每个 `.c`（无论单/多文件）带 `LH32 MANIFEST`。
4. **自动化与人工自检**：先直接执行静态检查脚本（纪律档带 `--strict`，对话内代码借临时文件单扫；无运行环境须显式声明“未执行 validator”；macOS/Linux 若无 `python` 请改用 `python3 -B`，Windows 若未将 `python` 加入 PATH 请改用 `py -3 -B`）：
   ```bash
   python -B scripts/validate_lh32.py --strict <工程目录>
   python -B scripts/validate_lh32.py --strict --startup <startup_lh32m0g3x.s> --inc <Drivers/.../inc> <单文件.c>
   ```
   清零 VIOLATION 并逐条说明 WARNING，再人工复核 validator 盲区（参数/时序/接线/RM 章节出处/非赋值态寄存器轮询）。
5. **坑位申报**：对照 `known-pitfalls.md` 声明本工程命中或规避的坑位（P-01~P-12）。
6. **完整交付**：按四件套（＋纪律档三件）交付，含未编译/未上板声明。

## 硬约束清单（不可协商）

1. **main 首行处理 IWDG**：上电默认使能约 20s 复位（RM §17.3.1），首句 `LHL_IWDG_Stop()` 或正式 Start＋主循环喂狗。
2. **引脚分配表先行**：先表后码，单独核对 `AIN9/FB`（QFN40 pin23）、`DAC/OWI1`（QFN40 pin17）与 `AIN10/FILTER/HART`（QFN40 pin24）复用冲突（其它封装以对应 Datasheet 为准）；**LH32M0G314（QFN40）无 `AIN11` 物理引脚引出**。
3. **寄存器与魔数必引章节**：标明 `RM PreB §x.x.x`，手册未载写“手册未载”并停报。
4. **API 与返回值以实读为准**：第 0.5 步未实读函数禁入代码，必查返回值入口禁裸调。
5. **未验证范围显式声明**：不提前升格未验证配方。
6. **未编译声明**：声明“未经 Keil 编译验证”并给 PC 端 `.uvprojx` 验证路径。
7. **中断与等待安全**：ISR 共享量 `volatile`；ISR 内禁阻塞/延时/`printf`；硬件等待必带超时且**超时分支严禁返回正常量程值（如 `0.0f`）继续参与控制**；初始化后禁 `malloc/free`；`NVIC_SetPriority` 仅在 main/系统初始化集中配一次（M0+ 仅 2 位电平）。
8. **向量名逐字符抄启动文件**：Keil 为 `QSPI_IRQHandlern`（带 `n`），IAR 为 `QSPI_IRQHandler`，全工程仅一份定义。
9. **编码**：一律 UTF-8 无 BOM（LF 换行）。

## 资源导航与执行工具

- **按需阅读文档**：
  - 索引与读取协议：[references/api-map.md](references/api-map.md)
  - 时钟/复位：[references/clock-rcc.md](references/clock-rcc.md)
  - 引脚/AF/模拟脚：[references/gpio-pins.md](references/gpio-pins.md)
  - Σ-Δ ADC/IEXC/比较器/校准：[references/adc-sigma-delta.md](references/adc-sigma-delta.md)
  - DAC 三模式/4-20mA/HART：[references/dac-modes.md](references/dac-modes.md)
  - 已知坑位（P-01~P-12）：[references/known-pitfalls.md](references/known-pitfalls.md)
  - Keil 工程结构与文件组：[assets/keil-project-layout.md](assets/keil-project-layout.md)
  - 代码骨架（作结构参考，不替代扫库）：[templates/main_minimal.c](templates/main_minimal.c)、[templates/main_signal_chain.c](templates/main_signal_chain.c)
- **直接执行校验脚本**（勿将脚本全文读入上下文；规则集与 CLI 边界见 [scripts/README.md](scripts/README.md)）：`python -B scripts/validate_lh32.py --strict ...`

## MANIFEST 格式（纪律档每个 `.c` 文件头一份）

```c
/* === LH32 MANIFEST ===
module: hart_loop_out
track: lhl-api+reg        // lhl-api | lhl-api+reg | reg-direct
mcu: LH32M0G314
manual: RM PreB §13.3.2
pins: P1.4 (TM1622_DATA, GPIO_OUT), DAC_OUT (VDAC/OWI1, QFN40 pin17, ANALOG), FILTER (AIN10/FILTER/HART, QFN40 pin24, ANALOG), FB (AIN9/FB, QFN40 pin23, ANALOG), LOOPN (Loop-, ANALOG)
vectors: (none)
clocks: RCC_APB2ENR_AFEEN_Msk, RCC_APB1ENR_DACEN_Msk (LHL_DAC_Init 内开启)
regdirect: DAC CLAMPH (§13.4)
depends: lh32m0g3x_dac.c, lh32m0g3x_adc.c, lh32m0g3x_lhl.c
=== END MANIFEST === */
```

## 交付四件套（按模式路由区分必出/豁免）

1. **代码**：工程 `.c/.h`（**纪律档必带 MANIFEST；快速生成免 MANIFEST**）＋自检结果（validator `--strict` 输出＋人工硬约束核对）。
2. **引脚分配表**（**全模式必出**）：数字脚（`P口.脚/AF/接向`）与模拟脚（`AINx/FILTER/FB/LOOPN/IEXC`）分两栏，含 SWD 预留与冲突结论。
3. **接线/板级确认表**（**纪律档必出；快速生成免**）：`CHART` 1nF、`CFILTER` 47nF、NPN＋50Ω 电流阱、FB 短接与否、IEXC 与环路回流分离、AVDD 电压条件。
4. **烧录与验证说明**（**全模式必含未编译/未上板声明**）：Keil 打开路径、SWD 烧录方式、未编译/未上板声明、编译检查单与串口/示波器首测点。
- **纪律档另加三件**（**快速生成免**）：ISR 共享变量表、IWDG 喂狗点说明、Flash/RAM 估算方法（按 `.map` 口径待编译回填）。

## 防合理化自检（Rationalization Table & Red Flags）

| 常见借口（Excuse） | 事实与反制（Reality） |
|---|---|
| “用户只要简单试一下，走快速生成不用扫库” | 快速生成仅免 MANIFEST 与板级表/纪律三件；未扫 `inc/*.h` 写出的 API 一律视作编造（硬约束 4）。 |
| “工程没带头文件，我按 `references/` 或模板写骨架顶上” | `references/` 只是索引、`templates/` 只是骨架，版本与快照存在漂移；无工程头文件一律停报。 |
| “4mA 已通了，4-20mA 全量程和公式一样，标可用吧” | 仅 4mA 点与发送测试码已验；其余量程点、HART 接收与协议帧均未验证，必须逐项声明。 |
| “`QSPI_IRQHandlern` 明显多打了个 `n`，我帮他改对” | Keil 启动文件真实拼写带 `n`，改掉会导致中断静默失效（P-07）；必须逐字符照抄所用启动文件。 |
| “排障顺便把丑陋的代码按规范重构一下” | 排障铁律一次只改一个变量；顺手重构会掩盖根因并引入新冲突（P-10），无关缺陷文末单列。 |
| “代码只在对话框里发，没法跑 `validate_lh32.py`” | 必须借临时文件单扫；确实无运行环境时必须明说“未运行 validator”，禁止伪称已过第 4 步自检。 |

**Red Flags — 出现以下念头立即停下（STOP）**：
- 准备写出尚未在工程 `inc/*.h` 中逐字核对的 `LHL_*` / `MACL_*` / `MIO_*` 符号 → **STOP，回第 0.5 步或停报**。
- 脑海出现“先给个能跑的原型 / 快速模式跳过检查 / 只是参考模板” → **STOP，违反字面即违反精神**。
- 准备修改 `QSPI_IRQHandlern` 拼写，或按连续整数推算枚举值 → **STOP，逐字符照抄头文件/启动文件**。
- 准备在排障补丁里改动无关函数结构或重分配引脚 → **STOP，仅做最小单一变量修改**。
- 准备写 L2/L3 寄存器直操却无 RM PreB 原文位定义（仅靠 `.h` 位宏猜测） → **STOP，标“待回手册核对”并停报**。
