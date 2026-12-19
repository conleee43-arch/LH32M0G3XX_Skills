# LH32M0G3XX Agent Skill

面向苏州领慧立芯（Legend Semi）**LH32M0G3XX** 系列 Cortex-M0+ MCU（含 LH32M0G314 等）裸机嵌入式 C / Keil（ARMCLANG）工程的 Agent Skill，主线场景为工业变送器信号链（Σ-Δ ADC 采集 → 换算 → DAC 4–20mA 环路 / HART 输出）。

> **Skill 名称（frontmatter `name`）**：`lh32m0g3xx`  
> **不适用于**：RTOS 工程、非领慧 LH32 芯片、纯硬件原理图评审。

## 核心特性

- **活真源与三级用料铁律**：强制先实读当前目标工程的 `Drivers/LHL/LH32M0G3x/inc/*.h`，严格区分 **L1 库 API / L2 库内寄存器补位 / L3 全寄存器直操**，禁止编造未实读 API 或反推未核对位宏。
- **4 种模式路由**：
  - **生成（纪律档，默认）**：全流程（扫库 → 引脚分配表先行 → 带 `LH32 MANIFEST` 的代码 → `validate_lh32.py --strict` 自检 → 坑位申报 → 交付四件套＋纪律三件）。
  - **快速生成**：仅免 MANIFEST、板级确认表与纪律三件；扫库、`--strict` 校验与硬约束 1–9 不可豁免。
  - **审查**：先输出「必须改 / 建议改」两栏，确认范围前不擅自整文件重写。
  - **排障**：先匹配已知坑位表，一次只改一个变量，禁止顺手重构无关代码。
- **12 条实测已知坑位（P-01 ～ P-12）**：覆盖 20 秒 IWDG 上电默认复位、IEXC/DAC 回流混接、`FB`/`AIN9` 互斥、5V 档 `AVDD > 5.02V`、HART `FILTER_EN`、`TM1622B` 初始化顺序、Keil `QSPI_IRQHandlern` 尾 `n` 拼写、`REFN` 悬空饱和、`P0.0` 与 LHE2700 `CD` 对打、14 个 SDK 声明未实现符号及 `LHL_ADC_GetPending(ADCx, ADC_IT_RDY)` 缺陷等。
- **纯标准库 Python 3 静态纪律校验器**：内置 `scripts/validate_lh32.py`（29 条规则：R1–R3, R5–R11, R13–R16, R99, L1–L14）与 40 项规则级单元测试，零第三方依赖。
- **透明的能力验证边界**：明确区分已上板验证项与未验证配方，杜绝越界承诺。

## 目录结构

```text
.
├── SKILL.md                      # Skill 主说明、基线铁律、工作流程与硬约束
├── references/                   # 按需读取的聚焦型参考文档
│   ├── api-map.md                # LHL 头文件导航、风格分类、UNIMPL 避坑表与读取协议
│   ├── clock-rcc.md              # 时钟配置（4MHz/16MHz 已验）、外设时钟与复位
│   ├── gpio-pins.md              # 引脚分配、AF 复用、模拟脚与 SWD 预留
│   ├── adc-sigma-delta.md        # 双路 24 位 Σ-Δ ADC、基准、IEXC、比较器与校准
│   ├── dac-modes.md              # DAC 电压 / 4-20mA（HART）/ PWM 三模式与管脚监测
│   └── known-pitfalls.md         # 已知坑位清单（P-01 ～ P-12）
├── templates/                    # 代码骨架（仅作结构参考，不替代工程头文件实读）
│   ├── main_minimal.c            # 最小工程骨架（LED 心跳 + UART0 printf）
│   └── main_signal_chain.c       # 变送器主信号链骨架（ADC0 + DAC 电压/电流模式）
├── assets/
│   └── keil-project-layout.md    # Keil .uvprojx 目录层级、文件组与新建检查单
├── scripts/
│   ├── validate_lh32.py          # 跨平台静态纪律检查器（纯标准库 Python 3）
│   ├── README.md                 # 校验器用法、29 条规则表与诚实边界
│   └── tests/                    # 规则单元测试（40 项）与示例夹具
├── evals/
│   └── evals.json                # 行为评估与抗合理化压力测试场景（S1–S4）
├── LICENSE                       # MIT License
└── README.md
```

## 安装方式

> **重要**：请确保安装后的目录名为 `lh32m0g3xx`，与 [SKILL.md](SKILL.md) 中 YAML frontmatter 的 `name: lh32m0g3xx` 保持一致。

### 1. 全局安装（Antigravity / 通用 Agent Skills）

```bash
git clone https://github.com/conleee43-arch/LH32M0G3XX_Skills.git ~/.gemini/config/skills/lh32m0g3xx
```

### 2. 项目级安装（随工程共享）

```bash
git clone https://github.com/conleee43-arch/LH32M0G3XX_Skills.git .agents/skills/lh32m0g3xx
```

### 使用前提

- **目标 Keil 工程**：需包含原厂 `Drivers/LHL/LH32M0G3x/{inc,lib}/` 与 `Device/LH32M0G3x/KEIL/startup_lh32m0g3x.s`（`validate_lh32.py` 运行时会自动解析向量表、API 白名单、库内自开时钟豁免及 UNIMPL 符号清单）。
- **Python 3**：仅用于运行 `scripts/validate_lh32.py` 与单元测试，纯标准库实现，无需 `pip install` 任何依赖。

## 静态校验器与自测

完整规则表、降级声明与盲区说明见 [scripts/README.md](scripts/README.md)。常用命令如下：

```bash
# 1. 扫描完整 Keil 工程目录（纪律档使用 --strict 将 L5 升为 VIOLATION）
python scripts/validate_lh32.py --strict <工程目录>

# 2. 扫描单个 .c 文件（例如模板或对话生成的临时文件）
python scripts/validate_lh32.py --strict \
  --startup <工程根>/Device/LH32M0G3x/KEIL/startup_lh32m0g3x.s \
  --inc <工程根>/Drivers/LHL/LH32M0G3x/inc \
  templates/main_signal_chain.c

# 3. 输出 JSON 报告（适合 CI 或工具集成）
python scripts/validate_lh32.py --format json <工程目录>

# 4. 运行规则级单元测试（预期 40/40 通过）
python -B scripts/tests/run_rule_tests.py
```

## 验证边界与合规说明

### 验证边界

- **已验证（有实测/上板依据）**：时钟配置（4 MHz / 16 MHz）、GPIO、UART0/UART1 `printf`、TIM1 PWM（P0.5）、DAC 电压模式、TM1622B 显示（MIO）、IWDG 停狗；DAC 电流模式 4mA 恒流点（码值 10923）与 HART FSK 发送测试码；ADC 单端采集一档（AIN8 对 AVSS、50SPS、PGA=1、单极性、内部 2.048V 基准 `ADC_REF_REFP_to_AVSS`，零点/1.000V 精度待回填）。
- **未验证**：ADC 差分/双路同步/序列器/校准/比较器/温度传感器、IEXC、DAC 电流模式 4mA 以外量程点、DAC 管脚监测、DAC PWM 模式、HART 接收与协议帧、DMA/DMAMUX、SPI/I2C/RTC/低功耗等其余外设。
- **未编译声明**：本 Skill 内的模板与规则聚焦代码生成与静态纪律检查，不替代 Keil 编译与上板实测。

### 版权与非分发资产说明

为遵守原厂资料版权并保持仓库轻量，本仓库**不包含**：

- 原厂参考手册 PDF（如 `LHLX-3-RM-001 LH32M0G3XX Reference Manual_CN_PreB.pdf`）
- 原厂 `Drivers/` 目录（LHL SDK 头文件、源码及 `qfplib-m0-full.a`）

上述文件已在 [`.gitignore`](.gitignore) 中忽略。使用前请向苏州领慧立芯（Legend Semi）原厂或授权代理商获取正式版参考手册与工程 SDK 包；由于当前文档基准基于 **PreB 预发布版手册**，量产结论请务必以正式版手册复核。

## 许可证

本项目基于 [MIT License](LICENSE) 开源。
