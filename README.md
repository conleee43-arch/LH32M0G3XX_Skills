# LH32M0G3XX Agent Skill（v1.2.3）

面向苏州领慧立芯（Legend Semi）**LH32M0G3XX** 系列 Cortex-M0+ MCU（含 LH32M0G314 等）裸机嵌入式 C / Keil（ARMCLANG）工程的 Agent Skill，主线场景为工业变送器信号链（Σ-Δ ADC 采集 → 换算 → DAC 4–20mA 环路 / HART 输出）。

> **版本**：`v1.2.3`（与 `scripts/validate_lh32.py --version` 及 `evals/evals.json` 保持一致）  
> **Skill 名称（frontmatter `name`）**：`lh32m0g3xx`  
> **不适用于**：RTOS 工程、非领慧 LH32 芯片、纯硬件原理图评审。

## 核心特性

- **活真源与三级用料铁律**：强制先实读当前目标工程的 `Drivers/LHL/LH32M0G3x/inc/*.h`，严格区分 **L1 库 API / L2 库内寄存器补位 / L3 全寄存器直操**，禁止编造未实读 API 或反推未核对位宏。
- **4 种模式路由**：
  - **生成（纪律档，默认）**：全流程（扫库 → 引脚分配表先行 → 带 `LH32 MANIFEST` 的代码 → `validate_lh32.py --strict` 自检 → 坑位申报 → 交付四件套＋纪律三件）。
  - **快速生成**：仅免 MANIFEST、板级确认表与纪律三件；扫库、`--strict` 校验与硬约束 1–9 不可豁免。
  - **审查**：先输出「必须改 / 建议改」两栏，确认范围前不擅自整文件重写。
  - **排障**：先匹配已知坑位表，一次只改一个变量，禁止顺手重构无关代码。
- **12 条已知坑位（P-01 ～ P-12）**：汇总上板实测、RM PreB 手册约束与 SDK/启动文件源码核对，覆盖 20 秒 IWDG 上电默认复位、IEXC/DAC 回流混接、`FB`/`AIN9` 与 `AIN10/FILTER/HART` 复用互斥、QFN40（LH32M0G314）无 `AIN11`、5V 档 `AVDD > 5.02V`、HART `FILTER_EN`、`TM1622B` 初始化顺序、Keil `QSPI_IRQHandlern` 尾 `n` 拼写、`REFN` 悬空饱和、`P0.0` 与 LHE2700 `CD` 对打、14 个 SDK 声明未实现符号及 `LHL_ADC_GetPending(ADCx, ADC_IT_RDY)` 缺陷等。
- **纯标准库 Python 3 静态纪律校验器**：内置 `scripts/validate_lh32.py`（`v1.2.3`，**31 条规则**：R1–R3, R5–R11, R13–R17, R99, L1–L15）及 **81 项**规则单测与 RED/GREEN 静态门禁夹具，零第三方依赖。
- **透明的能力验证边界**：明确区分本板实测、仅官方例程/源码复核与未验证配方，并如实列出正则静态检查器的天然边界（见 [scripts/README.md](scripts/README.md)）。

## 目录结构

```text
.
├── SKILL.md                      # Skill 主说明、基线铁律、工作流程与硬约束
├── references/                   # 按需读取的聚焦型参考文档
│   ├── api-map.md                # LHL 头文件导航、风格分类、UNIMPL 避坑表与读取协议
│   ├── clock-rcc.md              # 时钟配置（4MHz/16MHz 已验）、外设时钟与复位
│   ├── gpio-pins.md              # 引脚分配（单端口 0-7/UB 警告、封装上限）、AF 复用与模拟脚
│   ├── adc-sigma-delta.md        # 双路 24 位 Σ-Δ ADC、基准、IEXC（含 AIN10 互斥与 QFN40 无 AIN11）
│   ├── dac-modes.md              # DAC 三模式、pDAC->DATA、DAC_DRV_STR_WEAKEST 与手册冲突申报
│   └── known-pitfalls.md         # 已知坑位清单（P-01 ～ P-12，同步 23/22/21 驱动计数）
├── templates/                    # 代码骨架（仅作结构参考，不替代工程头文件实读）
│   ├── main_minimal.c            # 最小工程骨架（LED 心跳 + UART0 printf）
│   └── main_signal_chain.c       # 变送器主信号链骨架（ADC0 + DAC 电压/电流模式）
├── assets/
│   └── keil-project-layout.md    # Keil .uvprojx 目录层级、23/22/21 驱动计数与两类头文件角色归属
├── scripts/
│   ├── validate_lh32.py          # 跨平台静态纪律检查器（v1.2.3，纯标准库 Python 3）
│   ├── README.md                 # 校验器用法、31 条规则表与正则边界说明
│   └── tests/                    # 规则单元测试（81 项）与示例夹具
├── evals/
│   ├── evals.json                # 静态门禁对照与待执行 LLM 抗合理化测试场景定义（S1–S4，未含实测跑分）
│   ├── run_eval_checks.py        # 离线静态门禁 RED/GREEN 对照与严格规格校验运行器
│   ├── README.md                 # 评估说明（明确区分静态门禁对照与 LLM 会话增益评测）
│   └── fixtures/                 # S2–S4 RED/GREEN 对照夹具
├── LICENSE                       # MIT License
└── README.md
```

## 安装方式

> **重要**：请确保安装后的目录名为 `lh32m0g3xx`，与 [SKILL.md](SKILL.md) 中 YAML frontmatter 的 `name: lh32m0g3xx` 保持一致。  
> **先核实本机生效目录，再将结果赋给 `SKILLS_DIR` 执行克隆**：默认使用 `~/.gemini/antigravity/skills/`；部分旧版环境或个人配置可能使用 `~/.gemini/config/skills/`（两者可能是独立目录，也可能是符号链接）。  
> **防双装提醒**：若 `~/.gemini/antigravity/skills` 与 `~/.gemini/config/skills` 是两个**独立目录**（非符号链接），请**仅择一安装**，避免重复发现或版本冲突；同理，**不要**同时在全局目录与项目级 `.agents/skills/lh32m0g3xx` 双装同一 Skill。

### 1. 全局安装（默认 `~/.gemini/antigravity/skills/`）

**Windows（PowerShell）**：

```powershell
# 先查看本机存在哪些 skills 目录及其软链目标
Get-Item "$HOME\.gemini\antigravity\skills", "$HOME\.gemini\config\skills" -ErrorAction SilentlyContinue | Select-Object FullName, LinkType, Target

# 默认安装至 ~/.gemini/antigravity/skills（若本机实际生效目录为 config 且非软链，请改用该目录，勿双装）
$SKILLS_DIR = "$HOME\.gemini\antigravity\skills"   # 仅在确认生效目录不同时改为 "$HOME\.gemini\config\skills"
git clone https://github.com/conleee43-arch/LH32M0G3XX_Skills.git "$SKILLS_DIR\lh32m0g3xx"
```

**Windows（CMD）**：

```bat
dir "%USERPROFILE%\.gemini\antigravity\skills" "%USERPROFILE%\.gemini\config\skills" 2>nul
set "SKILLS_DIR=%USERPROFILE%\.gemini\antigravity\skills"
git clone https://github.com/conleee43-arch/LH32M0G3XX_Skills.git "%SKILLS_DIR%\lh32m0g3xx"
```

**macOS / Linux（bash）**：

```bash
ls -ld ~/.gemini/antigravity/skills ~/.gemini/config/skills 2>/dev/null
SKILLS_DIR="$HOME/.gemini/antigravity/skills"   # 若本机实际生效目录不同且非软链，请改用对应目录，勿双装
git clone https://github.com/conleee43-arch/LH32M0G3XX_Skills.git "$SKILLS_DIR/lh32m0g3xx"
```

### 2. 项目级安装（随工程共享）

```bash
git clone https://github.com/conleee43-arch/LH32M0G3XX_Skills.git .agents/skills/lh32m0g3xx
```

### 使用前提与降级行为

- **完整门禁推荐条件**：目标 Keil 工程包含原厂 `Drivers/LHL/LH32M0G3x/{inc,lib}/` 与 `Device/LH32M0G3x/KEIL/startup_lh32m0g3x.s`，以便运行时动态解析向量表、API 白名单、`LHL_StatusTypeDef` 入口全集、库内自开时钟豁免及 UNIMPL 符号清单。
- **缺失时的降级行为**：找不到 `startup_lh32m0g3x.s` 时自动跳过 `R1`/`L8`；找不到 `inc/` 时自动跳过 `L6` 且 `L15` 回退内置名单；找不到 `lib/` 时跳过 `R10` 库内豁免与 `L10`。所有降级均在输出报告的 `注：` / JSON `notes` 中显式声明（详见 [scripts/README.md](scripts/README.md)）。
- **Python 3**：仅用于运行 `scripts/validate_lh32.py`、单元测试与离线 eval 运行器，纯标准库实现，无需 `pip install` 任何依赖。全仓库命令示例统一使用 `python -B`；**macOS / Linux 若无 `python` 命令请改用 `python3 -B`，Windows 若未将 `python` 加入 PATH 请改用 `py -3 -B`**。

## 静态校验器与自测

完整规则表、降级声明与正则边界说明见 [scripts/README.md](scripts/README.md)。以下命令均为单行，兼容 PowerShell / CMD / bash（macOS/Linux 可换 `python3 -B`，Windows 可换 `py -3 -B`）：

```bash
# 1. 查看校验器版本
python -B scripts/validate_lh32.py --version

# 2. 扫描完整 Keil 工程目录（纪律档使用 --strict：L5 升 VIOLATION 并启用 R17 MANIFEST 校验）
python -B scripts/validate_lh32.py --strict <工程目录>

# 3. 扫描单个 .c 文件（配合例程配置入口头 lh32m0xx_lhl.h 可验证 printf 重定向）
python -B scripts/validate_lh32.py --strict --startup <工程根>/Device/LH32M0G3x/KEIL/startup_lh32m0g3x.s --inc <工程根>/Drivers/LHL/LH32M0G3x/inc templates/main_signal_chain.c <工程根>/Example/LH32M0G3x/<例程名>/lh32m0xx_lhl.h

# 4. 输出 JSON 报告（适合 CI 或工具集成）
python -B scripts/validate_lh32.py --format json <工程目录>

# 5. 运行规则级单元测试（预期 81/81 通过）
python -B scripts/tests/run_rule_tests.py

# 6. 运行离线静态门禁 RED/GREEN 对照与 evals.json 严格规格校验（预期 8/8 通过；仅校验静态门禁，不代表 LLM 行为增益）
python -B evals/run_eval_checks.py
```

## 验证边界与合规说明

### 验证边界

- **本板硬件已实测**：时钟配置（4 MHz / 16 MHz）、GPIO、UART0/UART1 `printf`、TM1622B 显示（MIO）、IWDG 停狗；DAC 电流模式 4mA 恒流点（码值 10923）与 HART FSK 发送测试码；ADC 单端采集一档（AIN8 对 AVSS、50SPS、PGA=1、单极性、内部 2.048V 基准 `ADC_REF_REFP_to_AVSS`，零点/1.000V 精度待回填）。
- **仅官方例程/源码复核（本仓库无独立上板记录）**：TIM1 PWM（P0.5）、DAC 电压模式（`DAC_VOUT` 例程）、BTIM、EXTI、CROSSLINK。
- **未验证**：ADC 差分/双路同步/序列器/校准/比较器/温度传感器、IEXC、DAC 电流模式 4mA 以外量程点、DAC 管脚监测、DAC PWM 模式（且 `PWM_DIGITAL_OUTPUT = 6` 与 RM PreB 保留值冲突）、HART 接收与协议帧、DMA/DMAMUX、SPI/I2C/RTC/低功耗等其余外设。
- **未编译声明**：本 Skill 内的模板与规则聚焦代码生成与静态纪律检查，不替代 Keil 编译与上板实测。

### 版权与非分发资产说明

为遵守原厂资料版权并保持仓库轻量，本仓库**不包含**：

- 原厂参考手册 PDF（如 `LHLX-3-RM-001 LH32M0G3XX Reference Manual_CN_PreB.pdf`）
- 原厂 `Drivers/` 目录（LHL SDK 头文件、源码及 `qfplib-m0-full.a`）

上述文件已在 [`.gitignore`](.gitignore) 中忽略。使用前请向苏州领慧立芯（Legend Semi）原厂或授权代理商获取正式版参考手册与工程 SDK 包；由于当前文档基准基于 **PreB 预发布版手册**，量产结论请务必以正式版手册复核。

## 许可证

本项目基于 [MIT License](LICENSE) 开源。
