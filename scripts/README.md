# LH32M0G3XX Validator 使用指南与规则集

`validate_lh32.py`（当前版本 `1.2.0`）是纯标准库 Python 3 跨平台静态纪律检查器（UTF-8 无 BOM，且启动时自动将 stdout/stderr `reconfigure` 为 UTF-8 防非 UTF-8 管道崩溃），负责实现本 skill 的硬约束静态门禁，覆盖 **31 条规则**（R1–R3, R5–R11, R13–R17, R99, L1–L15）。

向量表运行时解析目标工程的 `startup_lh32m0g3x.s`（若同目录含 `.ewp` 且无 `.uvprojx`，自动优先 IAR 启动文件）；`L6` 白名单运行时解析目标工程 `inc/*.h`；`R10` 自开时钟豁免名单与 `L10` 声明未实现（UNIMPL）拦截名单运行时解析 `inc` 同级 `lib/*.c`。

## 用法

```bash
# 1. 对工程目录（自动搜索 startup 与 Drivers/.../inc，递归扫 .c/.h，跳过厂商目录）
python scripts/validate_lh32.py <工程目录>

# 2. 对单文件（模板或对话输出片段保存的临时文件）
python scripts/validate_lh32.py \
  --startup <工程根>/Device/LH32M0G3x/KEIL/startup_lh32m0g3x.s \
  --inc <工程根>/Drivers/LHL/LH32M0G3x/inc \
  templates/main_signal_chain.c

# 3. 纪律档：L5（寄存器直操未标注）升 VIOLATION，并启用 R17（.c 文件 MANIFEST 必填与一致性）
python scripts/validate_lh32.py --strict <工程目录>

# 4. JSON 输出（含 version、startup/inc/lib 路径、L6/L10 执行状态、R10 豁免与 UNIMPL 清单）
python scripts/validate_lh32.py --format json <工程目录>

# 5. 查看版本号
python scripts/validate_lh32.py --version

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
| R7 | WARNING | 硬件等待循环须见超时（识别 `GetFlag/GetPending/GetError`、`RTC_WaitFor*`、`LHL_FLASH_WaitForLastOperation`、`->*STAT*`、`->LSR`；排空循环亦须加次数上限防 RX 噪声/溢流死等） |
| R8 | VIOLATION | 禁 `malloc`/`free` |
| R9 | WARNING | `NVIC_SetPriority` 散落在非 `main`/系统初始化文件 |
| R10 | WARNING | `LHL_*_Init` 前同函数内须见 `RCC_*PeriphClockCmd`（`lib/*.c` 内部自开时钟的 Init 及 `LHL_SysTick_Init` 自动豁免） |
| R11 | WARNING | 使用 `printf` 须见 `fputc`/`__io_putchar`/`putchar` 定义，或在工程伞形头 **`lh32m0xx_lhl.h`** 中见 `#define LHL_UART_PRINTF`（写在 `.c` 或其他无关 `.h` 内对独立编译单元 `lh32m0g3x_lhl.c` 无效） |
| R13 | VIOLATION | 注释/MANIFEST 中 `P<port>.<pin>` 越界（硬件单端口仅 `P0.0-7`/`P1.0-7`/`P2.0-4`）或 `GPIO_PIN_x`（`x>7`，驱动移位 UB，RM PreB §6.2） |
| R14 | VIOLATION | MANIFEST `pins` 跨文件冲突（含 `AINx`/`FILTER`/`FB`/`LOOPN`/`DAC_OUT`） |
| R15 | VIOLATION | MANIFEST `vectors` 跨文件重复 |
| R16 | VIOLATION | 文件必须为 UTF-8 无 BOM 编码（硬约束 9） |
| R17 | VIOLATION（仅 `--strict`） | 纪律档每个 `.c` 文件头须带完整 `LH32 MANIFEST` 块（必填 `module`/`track`/`mcu`/`manual`/`pins`/`vectors`），校验 `track` 枚举合法性及与 `regdirect:` 的双向一致性 |
| R99 | VIOLATION | 输入文件或目录不存在/不可读，或未扫描到任何 `.c/.h` 源文件（拒空目录假绿） |
| L1 | VIOLATION | `main()` 前 1/3 须见 `LHL_IWDG_Stop(` 或 `Start`（前 1/3）+ `Reload`（`main` 内） |
| L2 | VIOLATION | 赋值语境 `= DAC_CURRENT_MODE`（含强转）所在函数体（或其直接调用链）及顶层结构体初始化块须见 `.Filter = ENABLE` 或 `DAC_CTRL_DAC_FILTER_EN_Pos`（比较语境 `==`/`!=` 与纯常量不误报） |
| L3 | WARNING | `DAC_VOLTAGE_MODE` 申报：`FB`(QFN40 pin23) 短接 DAC(QFN40 pin17)、`AIN9` 不可作 ADC 输入 |
| L4 | WARNING | 同工程 `LHL_ADC_StartExcitationCurrent` 与 `DAC_CURRENT_MODE` 共现，申报回流分离 |
| L5 | WARNING（`--strict` 升 VIOLATION） | `pXXX->REG` 赋值形态所在函数内（或函数前 3 行内）须见 `REG-DIRECT:` 注释且含 `§` |
| L6 | VIOLATION | `LHL_/MACL_/MIO_` 调用名须在工程 `inc/*.h` 声明名单内（全工程应用层已定义函数及文件级函数原型声明不报） |
| L7 | WARNING | 电压模式语境（`DAC_VOLTAGE_MODE` 或 `LHL_DAC_SetRange(`）下 `DAC_VOLTAGE_RANGE_5V` 申报 `AVDD > 5.02V` |
| L8 | VIOLATION | `QSPI_IRQHandler`/`QSPI_IRQHandlern` 拼写须与所用 startup 一致 |
| L9 | WARNING | 应用文件定义 `SysTick_Handler` 且未见 `LHL_IncTick(`，提示与 LHL tick 冲突风险 |
| L10 | VIOLATION | 调用了工程 `inc/*.h` 已声明但同级 `lib/*.c`（含内联）未实现的 SDK 符号（见 P-11） |
| L11 | VIOLATION | 检测到 STM32 风格符号污染（`HAL_*`、`GPIOA`–`GPIOG`、`RCC_APB1/2Periph_GPIOA-G`），排除结构体成员访问 `.`/`->` |
| L12 | WARNING | 调用 `LHL_ADC_GetPending(..., ADC_IT_RDY)` 存在 SDK 缺陷（恒返回 `SET`，见 P-12） |
| L13 | VIOLATION | 同文件同时存在 `DAC_VOLTAGE_MODE` 与 `AIN9`（P-03 硬件互斥） |
| L14 | VIOLATION / WARNING | 括号感知切参；`EXC_CURRENT_AIN*` 不在白名单（VIOLATION）；`EXC_CURRENT_AIN10` 与 DAC `FILTER/HART` 共现（VIOLATION）；`LH32M0G314` 使用 `EXC_CURRENT_AIN11`（VIOLATION，其它未标明型号时 WARNING） |
| L15 | VIOLATION | 动态合并工程 `inc/*.h` 全部返回 `LHL_StatusTypeDef` 的入口 API（豁免常规看门狗首行 `LHL_IWDG_Stop`/`LHL_IWDG_Start`）：拦截裸调、`(void)` 静默丢弃及局部赋值后未在函数内检查 |

## 诚实边界

- **查纪律不查逻辑**：本脚本基于正则、括号配对与标识符集进行静态检查，不做数据流与时序分析，不替代 Keil 编译与上板实测。
- **L5 与 R7 盲区**：`L5` 只拦截 `pXXX->REG = ...` 赋值形态（只读寄存器轮询与强转指针直操不触发，需人工复核标注）；`R7` 循环体若出现任意 `timeout`/`count`/`max`/`limit` 命名变量即放行，超时分支是否真正安全（不返 `0.0f` 假值）仍需人工审查。
- **条件编译**：仅抹除 `#if 0` 分支，未知 `#ifdef` 两分支均保留，可能对互斥分支内的重复 ISR 误报 `R2`。
- **模板对比提醒**：`templates/main_minimal.c` 与 `templates/main_signal_chain.c` 为二选一骨架，将整个 `templates/` 目录合扫会因同时占用 `P0.0`/`P0.1`/`P0.2` 而触发 `R14`；请分别单扫验证。单文件扫模板（不带工程伞形头 `lh32m0xx_lhl.h`）时，因模板不再在 `.c` 内伪定义 `LHL_UART_PRINTF`，会如实报告 1 条 `R11` WARNING（`0 VIOLATION`）；带工程 `lh32m0xx_lhl.h` 合扫后清零。
