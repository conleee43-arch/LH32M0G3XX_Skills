# LH32M0G3XX Validator 使用指南与规则集

`validate_lh32.py`（当前版本 `1.2.5`）是纯标准库 Python 3 跨平台静态纪律检查器（UTF-8 无 BOM，且启动时自动将 stdout/stderr `reconfigure` 为 UTF-8 防非 UTF-8 管道崩溃），负责实现本 skill 的硬约束静态门禁，覆盖 **31 条规则**（R1–R3, R5–R11, R13–R17, R99, L1–L15）。

向量表运行时解析目标工程的 `startup_lh32m0g3x.s`（若同目录含 `.ewp` 且无 `.uvprojx`，自动优先 IAR 启动文件）；`L6` 白名单运行时解析目标工程 `inc/*.h`；`R10` 自开时钟豁免名单与 `L10` 声明未实现（UNIMPL）拦截名单运行时解析 `inc` 同级 `lib/*.c`。

## 用法

以下命令均为跨平台单行（macOS/Linux 若无 `python` 请改用 `python3 -B`，Windows 若未将 `python` 加入 PATH 请改用 `py -3 -B`）：

```bash
# 1. 对工程目录（自动搜索 startup 与 Drivers/.../inc，递归扫 .c/.h，跳过厂商目录）
python -B scripts/validate_lh32.py <工程目录>

# 2. 对单文件（模板或对话输出片段保存的临时文件）
python -B scripts/validate_lh32.py --startup <工程根>/Device/LH32M0G3x/KEIL/startup_lh32m0g3x.s --inc <工程根>/Drivers/LHL/LH32M0G3x/inc templates/main_signal_chain.c <工程根>/Example/LH32M0G3x/<例程名>/lh32m0xx_lhl.h

# 3. 纪律档：L5（寄存器直操未标注）升 VIOLATION，并启用 R17（.c 文件 MANIFEST 必填与一致性）
python -B scripts/validate_lh32.py --strict <工程目录>

# 4. JSON 输出（含 version、startup/inc/lib 路径、L6/L10 执行状态、R10 豁免与 UNIMPL 清单）
python -B scripts/validate_lh32.py --format json <工程目录>

# 5. 查看版本号
python -B scripts/validate_lh32.py --version

# 6. 运行规则级单元测试
python -B scripts/tests/run_rule_tests.py
```

- **退出码**：`0` = 无 VIOLATION，`1` = 有 VIOLATION（含输入路径不存在 `R99`），`2` = 参数或 `--startup`/`--inc` 路径错误。
- **降级声明**：找不到 `startup` 时跳过 `R1`/`L8`，找不到 `inc` 时跳过 `L6`，找不到 `lib` 时跳过 `R10` 豁免与 `L10` 拦截，所有降级均在报告头 `注：` / JSON `notes` 中显式声明。

## 规则表（共 31 条）

| ID | 级别 | 检查内容 |
|---|---|---|
| R1 | VIOLATION | ISR 定义名须在 startup 向量表内（含内核异常；QSPI 拼写差异归 L8 不叠加） |
| R2 | VIOLATION | 同一向量全工程仅一份定义（`lh32m0g3x_lhl_config.h` 预声明原型不算） |
| R3 | VIOLATION | ISR 访问的全局量须声明 `volatile`（跨文件合并声明，const 与局部遮蔽不报） |
| R5 | VIOLATION | ISR 内禁 `LHL_Delay_uS/LHL_Delay_mS` 与 `printf` 族 |
| R6 | WARNING | ISR 内 `while` 轮询（`while(1)` 故障死循环不报） |
| R7 | WARNING | 硬件等待循环须见超时（识别 `GetFlag/GetPending/GetError`、`RTC_WaitFor*`、`LHL_FLASH_WaitForLastOperation`、`->*STAT*`、`->LSR`；支持 `GetTick`/`LHL_GetTick` 时间戳超时；排空循环亦须加次数上限防 RX 噪声/溢流死等） |
| R8 | VIOLATION | 禁 `malloc`/`free` |
| R9 | WARNING | `NVIC_SetPriority` 散落在非 `main`/系统初始化文件 |
| R10 | WARNING | `LHL_*_Init` 前同函数内须见 `RCC_*PeriphClockCmd`（`lib/*.c` 内部自开时钟的 Init 及 `LHL_SysTick_Init` 自动豁免） |
| R11 | WARNING | 使用 `printf` 须见**非 `static`** 的 `fputc`/`__io_putchar`/`putchar` 函数体定义，或当前 `.c` **直接/间接 `#include`** 了定义 `#define LHL_UART_PRINTF` 的例程配置入口头 **`lh32m0xx_lhl.h`**（`static fputc`、原型、`putchar` 调用、未 include 的配置头、写在 `.c` 或其他 `.h` 均不放行） |
| R13 | VIOLATION | 注释/MANIFEST 中 `P<port>.<pin>` 越界（硬件单端口仅 `P0.0-7`/`P1.0-7`/`P2.0-4`）或 `GPIO_PIN_x`（`x>7`，驱动移位 UB，RM PreB §6.2） |
| R14 | VIOLATION | MANIFEST `pins` 跨文件冲突（含 `AINx`/`FILTER`/`FB`/`LOOPN`/`DAC_OUT`） |
| R15 | VIOLATION | MANIFEST `vectors` 跨文件重复 |
| R16 | VIOLATION | 文件必须为 UTF-8 无 BOM 编码（硬约束 9） |
| R17 | VIOLATION（仅 `--strict`） | 纪律档每个 `.c` 文件头须且仅带 **1 个**完整 `LH32 MANIFEST`（位于首个 `#include`/声明/函数之前、不在 `#if 0` 内、禁双块、无重复键、必填 **8 字段** `module/track/mcu/manual/pins/vectors/clocks/depends` 并校验内容语义防 `banana` 占位、全字段含 `manual`/`mcu` 禁 `(none)`/`none`/孤立 `-` 混写——分隔符覆盖空白、逗号、分号、斜杠 `/`、竖线 `|` 与顿号 `、`——`track` 合法且与 `regdirect:` 双向一致） |
| R99 | VIOLATION | 输入文件或目录不存在/不可读，或未扫描到任何 `.c/.h` 源文件（拒空目录假绿） |
| L1 | VIOLATION | `main()` 前 1/3 须见 `LHL_IWDG_Stop(` 或 `Start`（前 1/3）+ `Reload`（`main` 内） |
| L2 | VIOLATION | 赋值语境 `= DAC_CURRENT_MODE`（含强转）所在函数体（或其直接调用链）及顶层结构体初始化块须见 `.Filter = ENABLE`（含强转）或 `DAC_CTRL_DAC_FILTER_EN_Pos`（比较语境 `==`/`!=` 与纯常量不误报） |
| L3 | WARNING | `DAC_VOLTAGE_MODE` 申报：`FB`(QFN40 pin23) 短接 DAC(QFN40 pin17)、`AIN9` 不可作 ADC 输入 |
| L4 | WARNING | 同工程 `LHL_ADC_StartExcitationCurrent` 与 `DAC_CURRENT_MODE` 共现，申报回流分离 |
| L5 | WARNING（`--strict` 升 VIOLATION） | `pXXX->REG` 赋值形态所在函数内（或函数前 3 行内）须见 `REG-DIRECT:` 注释且含 `§` |
| L6 | VIOLATION | `LHL_/MACL_/MIO_` 调用名须在工程 `inc/*.h` 声明名单内（仅放行全工程外部链接函数、本文件定义/原型/宏、以及按**真实路径**直接/间接 `#include` 的头文件声明/`static inline`/宏；带路径 `#include` 严格校验不回退 basename、同名头冲突不误放行；`#define` 宏替换体内的编造调用与对象式宏别名（如 `#define LHL_Wrap LHL_RealFake` / `#define MY_WRAP LHL_RealFake` 及链式/跨头别名）在调用处同样按最终展开目标拦截，`L10` 同步适用；支持后置 `__attribute__((weak))` 等修饰） |
| L7 | WARNING | 电压模式语境（`DAC_VOLTAGE_MODE` 或 `LHL_DAC_SetRange(`）下 `DAC_VOLTAGE_RANGE_5V` 申报 `AVDD > 5.02V` |
| L8 | VIOLATION | `QSPI_IRQHandler`/`QSPI_IRQHandlern` 拼写须与所用 startup 一致 |
| L9 | WARNING | 应用文件定义 `SysTick_Handler` 且未见 `LHL_IncTick(`，提示与 LHL tick 冲突风险 |
| L10 | VIOLATION | 调用了工程 `inc/*.h` 已声明但同级 `lib/*.c`（含内联）未实现的 SDK 符号（见 P-11） |
| L11 | VIOLATION | 检测到 STM32 风格符号污染（`HAL_*`、`GPIOA`–`GPIOG`、`RCC_APB1/2Periph_GPIOA-G`），仅排除成员访问 `.`/`->` 及严格 `struct`/`union` 定义体内的字段声明（含 `struct` 参数的函数体照常拦截） |
| L12 | WARNING | 调用 `LHL_ADC_GetPending(..., ADC_IT_RDY)` 存在 SDK 缺陷（恒返回 `SET`，见 P-12） |
| L13 | VIOLATION | 全工程（同文件或跨文件）同时存在 `DAC_VOLTAGE_MODE` 与 `AIN9`（代码枚举或 MANIFEST `pins:`，P-03 硬件互斥） |
| L14 | VIOLATION / WARNING | 括号感知切参；`EXC_CURRENT_AIN*` 不在白名单（VIOLATION）；`EXC_CURRENT_AIN10` 与 DAC `FILTER/HART` 共现（VIOLATION）；`LH32M0G314` 使用 `EXC_CURRENT_AIN11`（VIOLATION；未标明型号时 WARNING，按 Datasheet Pre.D 明确仅 QFN40 无 `AIN11`，QFN32 pin22 与 QFN48 pin28 均引出） |
| L15 | VIOLATION | 动态合并工程 `inc/*.h` 全部返回 `LHL_StatusTypeDef` 的入口 API（豁免常规看门狗首行 `LHL_IWDG_Stop`/`LHL_IWDG_Start`）：语句级拦截裸调、`(void)`/`(void)(...)`、三元左右分支裸丢弃、`!`/`~` 一元取反裸丢弃、`case`/`do`/顶层及括号逗号裸丢弃、含括号包裹的复合表达式 `(x ? call : 0)`/`(g(1), call)`/`(st = call)`/`(!call)`、局部赋值未读及 `(void)st;`/`(void)st, g(1);`/`(void)(1, st);` 假消费（保留 `(void)(g(st));`/`(void)(assert(st == 0));` 等含调用或写入的真实消费） |

## 诚实边界（纯正则静态检查器的天然限制）

- **查纪律不查逻辑**：本脚本基于正则、括号配对与标识符集进行静态检查，不做完整 C 预处理、AST 解析、指针别名或跨过程数据流分析，不替代 Keil 编译与上板实测。
- **`L15` 数据流边界**：不追踪将返回值写入结构体成员/全局/出参指针（如 `ctx.st = LHL_DAC_Init(...)`）或作为实参传给上层辅助函数（如 `check(LHL_DAC_Init(...))`）后是否被真正检查，此类合法 C 写法不强行误报，需人工复核。`(void)(...)` 仅剥除无函数/宏调用且无写入的纯假消费子段，保留 `(void)(g(st));`、`(void)(assert(st == 0));`、`(void)(1, g(st));` 等合法消费写法，与数据流边界保持一致。
- **`L2` 别名边界**：跨函数调用 helper 启用 `Filter = ENABLE` 时，无法证明 helper 与调用方操作的是同一 `DAC_InitTypeDef` 实例指针；仅作调用链级静态提示。
- **`startup` 与工具链识别边界**：`KEIL`/`MDK`/`MDK-ARM` 与 `IAR`/`EWARM` 归一化已同时作用于目录扫描、**祖先回溯发现路径**与排序键（仅按启动文件的直接父目录名区分工具链，不受上层路径含 `keil`/`iar` 污染；单文件回溯同样识别 `Device/LH32M0G3x/<IDE>/` 与根层 `<IDE>/` 标准布局）；输入目录本地启动文件（`tier=0`）优先于祖先回溯（`tier=1`），**同一 `tier` 内工具链偏好优先于目录深度 `depth`**。单文件校验不递归扫描所在目录的无关子目录（仅查同目录直系文件、同目录标准 IDE 子目录及无工程文件时紧邻父目录的标准 IDE 子目录），绝不误扫兄弟工程或无关子工程 `.ewp`。以下三种情形请显式传入 `--startup` 指向目标启动文件：① **单工程双 IDE**（同含 `.uvprojx` 与 `.ewp`，默认优先 KEIL 并在 `notes` 显式提示）；② **非标准 IDE 目录层级**（工程文件既不在扫描范围也不在标准 IDE 子目录中）；③ **多工程根树/混合目录**。
- **`L5` 与 `R7` 盲区**：`L5` 只拦截 `pXXX->REG = ...` 赋值形态（只读寄存器轮询与强转指针直操不触发，需人工复核标注）；`R7` 循环体若出现任意 `timeout`/`count`/`max`/`limit`/`GetTick` 即放行，超时分支是否真正安全（不返 `0.0f` 假值）仍需人工审查；无界排空循环仍会被预警（建议加次数上限防 RX 噪声/溢流卡死）。
- **条件编译**：仅抹除字面量 `#if 0` 分支，未知 `#ifdef` 两分支均保留，可能对互斥分支内的重复 ISR 误报 `R2`。
- **模板对比提醒**：`templates/main_minimal.c` 与 `templates/main_signal_chain.c` 为二选一骨架，将整个 `templates/` 目录合扫会因同时占用 `P0.0`/`P0.1`/`P0.2` 而触发 `R14`；请分别单扫验证。单文件扫模板（不带例程配置入口头 `lh32m0xx_lhl.h`）时，因模板不再在 `.c` 内伪定义 `LHL_UART_PRINTF`，会如实报告 1 条 `R11` WARNING（`0 VIOLATION`）；带例程配置入口头 `lh32m0xx_lhl.h` 合扫后清零（注意：`SKIP_DIRS` 会跳过 `Drivers/`，整目录扫描时 `lh32m0xx_lhl.h` 须位于例程目录，或单文件校验时显式传入）。
