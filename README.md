# LH32M0G3XX Agent Skill

面向苏州领慧立芯（Legend Semi）**LH32M0G3XX** 系列 Cortex-M0+ MCU（含 LH32M0G314 等）裸机嵌入式 C / Keil（ARMCLANG）工程的 Agent Skill，主线场景为工业变送器信号链（Σ-Δ ADC 采集 → 换算 → DAC 4–20mA 环路 / HART 输出）。不适用于 RTOS 工程、非领慧 LH32 芯片、纯硬件原理图评审。

> **版本**：v2.0.0（待发布，发布时打 annotated tag；版本号只在本文件维护一处）
> **Skill 名称**：`lh32m0g3xx`（安装目录名须与 SKILL.md frontmatter `name` 一致）

v2.0.0 为全面瘦身版：硬件知识（references/templates/能力边界）保留，校验层由 31 条规则的 validator＋evals 改为 10 条正常形态的轻检查脚本，MANIFEST 8 字段降为 3 行文件头。变体形态、向量表、跨文件冲突不再自动查，改为申报盲区靠人工复核（见 SKILL.md「检查脚本盲区」）。

## 结构

```text
lh32m0g3xx/
├── SKILL.md                       # 铁律、能力边界、模式路由、流程、硬约束 6 条
├── README.md                      # 本文件（版本号唯一出处）
├── LICENSE                        # MIT
├── references/
│   ├── api-map.md                 # 外设→头文件导航＋14 个声明未实现符号名单
│   ├── pins-clock.md              # 引脚/AF/模拟脚＋时钟复位（SYS/HSE 副本差 8/4 倍）
│   ├── adc-sigma-delta.md         # 双路 Σ-Δ ADC、基准、IEXC、封装引出差异
│   ├── dac-modes.md               # DAC 三模式、4-20mA/HART 通路
│   └── known-pitfalls.md          # 已知坑位 P-01~P-12
├── assets/
│   └── keil-project-layout.md     # Keil 工程目录、IncludePath、文件组
├── templates/
│   ├── main_minimal.c             # 最小骨架（LED 心跳＋UART0 printf）
│   └── main_signal_chain.c        # 变送器主信号链骨架（ADC0＋DAC）
└── scripts/
    ├── check_lh32.py              # 轻检查脚本（10 条规则，规则表见脚本头注释）
    └── tests/                     # 每规则 1 正 1 反用例（run_tests.py＋fixtures）
```

## 安装（Antigravity）

先核实本机实际生效的 skills 目录（默认 `~/.gemini/antigravity/skills/`；个别环境为 `~/.gemini/config/skills/`，两处独立目录时只装一处、勿双装），再克隆：

```powershell
# Windows PowerShell
git clone https://github.com/conleee43-arch/LH32M0G3XX_Skills.git "$HOME\.gemini\antigravity\skills\lh32m0g3xx"
```

```bash
# macOS / Linux
git clone https://github.com/conleee43-arch/LH32M0G3XX_Skills.git ~/.gemini/antigravity/skills/lh32m0g3xx
```

其他宿主（Trae、Claude Code 等）把本目录放进其 skills 目录即可，目录名保持 `lh32m0g3xx`，未逐一验证。

## 检查脚本用法

纯标准库 Python 3，零第三方依赖。生成/审查代码后跑一遍，违规清零再交付：

```bash
python -B scripts/check_lh32.py --inc <工程>/Drivers/LHL/LH32M0G3x/inc \
                               --lib <工程>/Drivers/LHL/LH32M0G3x/lib \
                               <工程目录或 .c/.h 文件...>
```

输出 `文件:行号 [规则] 说明`；退出码 0=干净、1=有违规、2=用法错误。不给 `--inc` 时编造/未实现/裸调三条跳过并打印申报行。规则表与盲区只写在脚本头注释一处。

自测：`python -B scripts/tests/run_tests.py`（每规则 1 正 1 反）。

## 维护约定（给嵌入式维护者）

- 加一个硬件坑：改 `references/known-pitfalls.md` 一处；能用直白字符串检查抓的，再往 `check_lh32.py` 加一条规则＋1 正 1 反用例。不追宏别名/括号变体等形态，抓不到的写进盲区申报。
- 改版本号：只改本文件顶部一行，发布时打同名 annotated tag。
- references 里的数值（脚号、时钟宏、未实现名单）改动须对 Datasheet Pre.D / RM PreB / 工程头文件实核，不凭记忆。
