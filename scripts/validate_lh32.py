#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""LH32M0G3XX 跨平台纪律 validator（纯标准库 Python 3）。

单脚本闭环：向量名、ISR 纪律、等待超时、UTF-8 无 BOM（R16）、MANIFEST 冲突、
IWDG/DAC/IEXC 模式约束、API 编造拦截（L6）、动态 UNIMPL 拦截（L10）、
STM32 符号污染（L11）与已知 SDK 缺陷预警（L12）。

L6 白名单运行时从目标工程 Drivers/LHL/LH32M0G3x/inc/*.h 解析；
R10 豁免名单与 L10 UNIMPL 名单运行时从 inc 同级 lib/*.c 解析。
退出码：0=无 VIOLATION，1=有 VIOLATION，2=用法/IO 错误。
"""
import argparse
import json
import os
import re
import sys

# ---------------------------------------------------------------- 版本与常量配置
VERSION = "1.2.5"
VALID_TRACKS = {"lhl-api", "lhl-api+reg", "reg-direct"}
REQUIRED_MANIFEST_FIELDS = ("module", "track", "mcu", "manual", "pins", "vectors", "clocks", "depends")
MANIFEST_NONE_VALUES = {"(none)", "none", "-"}
L15_EXEMPT_APIS = {"LHL_IWDG_Stop", "LHL_IWDG_Start"}
# DCD 具名向量条目少于此阈值时，判定为非 KEIL DCD 格式，回退 IAR EXPORT 语法解析
IAR_VECTOR_FALLBACK_MIN = 10
# 向上回溯查找 Device/、Drivers/ 目录的最大祖先层级
ANCESTOR_SEARCH_MAX_DEPTH = 8
# 标准 IDE 专有目录名（用于发现路径、祖先回溯与排序偏好统一归一化）
IDE_IAR_DIRS = {"IAR", "EWARM"}
IDE_KEIL_DIRS = {"KEIL", "MDK", "MDK-ARM"}
IDE_ALL_DIRS = IDE_IAR_DIRS | IDE_KEIL_DIRS
# main() 入口处理 IWDG 的前段代码窗口比例（前 1/3）
MAIN_IWDG_HEAD_DIVISOR = 3
# 函数定义前允许回溯匹配 REG-DIRECT: 注释的最大行数
REG_DIRECT_LOOKBACK_LINES = 3

VALID_IEXC_CHANNELS = {
    "EXC_CURRENT_AIN2",
    "EXC_CURRENT_AIN3",
    "EXC_CURRENT_AIN4",
    "EXC_CURRENT_AIN5",
    "EXC_CURRENT_AIN7",
    "EXC_CURRENT_AIN8",
    "EXC_CURRENT_AIN10",
    "EXC_CURRENT_AIN11",
}

MUST_CHECK_STATUS_APIS = {
    "LHL_RCC_ClockConfig",
    "LHL_RCC_HSEConfig",
    "LHL_RCC_LSEConfig",
    "LHL_REF_Init",
    "LHL_ADC_Init",
    "LHL_ADC_SingleChannelSequencerInit",
    "LHL_ADC_DualChannelSequencerInit",
    "LHL_ADC_PollForConversion",
    "LHL_DAC_Init",
    "LHL_DMAMUX_Init",
    "LHL_RTC_Init",
    "LHL_RTC_SetCounter",
    "LHL_RTC_SetPrescaler",
    "LHL_RTC_GetCounter",
    "LHL_RTC_SetAlarm",
    "LHL_RTC_ITConfig",
    "LHL_RTC_ClearPending",
    "LHL_EEPROM_Init",
    "LHL_EEPROM_Read",
    "LHL_EEPROM_Write",
    "LHL_FLASH_Erase",
    "LHL_FLASH_MassErase",
    "LHL_FLASH_Program",
    "LHL_FLASH_WaitForLastOperation",
}

# ---------------------------------------------------------------- 规则映射
# rule_id -> (默认严重级, 一句话说明)；L5 在 --strict 时升 VIOLATION，R17 仅在 --strict 下执行。
RULES = {
    "R1":  ("VIOLATION", "ISR 名不在 startup 向量表内（写了也永远不会被调用）"),
    "R2":  ("VIOLATION", "同一向量多份定义"),
    "R3":  ("VIOLATION", "ISR 访问的全局量未声明 volatile"),
    "R5":  ("VIOLATION", "ISR 内禁用延时/printf 族"),
    "R6":  ("WARNING",   "ISR 内 while 轮询"),
    "R7":  ("WARNING",   "硬件等待循环未见超时"),
    "R8":  ("VIOLATION", "禁用 malloc/free"),
    "R9":  ("WARNING",   "NVIC_SetPriority 散落在非 main/系统初始化文件"),
    "R10": ("WARNING",   "LHL_*_Init 前同函数内未见 RCC 时钟使能"
                          "（库内自开时钟的 Init 豁免，运行时解析 lib/*.c）"),
    "R11": ("WARNING",   "用了 printf 但未见 fputc/__io_putchar/putchar 定义或 lh32m0xx_lhl.h 中的 LHL_UART_PRINTF"),
    "R13": ("VIOLATION", "引脚越界（硬件单端口仅 0-7：P0.0-7/P1.0-7/P2.0-4；GPIO_PIN_8..15 会触发移位 UB）"),
    "R14": ("VIOLATION", "MANIFEST pins 跨文件冲突"),
    "R15": ("VIOLATION", "MANIFEST vectors 跨文件重复"),
    "R16": ("VIOLATION", "文件必须为 UTF-8 无 BOM 编码（硬约束 9）"),
    "R17": ("VIOLATION", "纪律档（--strict）每个 .c 文件须带完整必填字段的 LH32 MANIFEST 且 track 一致"),
    "R99": ("VIOLATION", "文件不存在/不可读或未扫描到任何源文件"),
    "L1":  ("VIOLATION", "main 前 1/3 未处理 IWDG（上电默认使能，约 20s 复位，RM §17.3.1）"),
    "L2":  ("VIOLATION", "DAC 电流模式未见 .Filter = ENABLE 或 FILTER_EN（RM §13.3.2）"),
    "L3":  ("WARNING",   "DAC 电压模式：申报 FB(QFN40 pin23) 短接 DAC(QFN40 pin17)、AIN9 不可作 ADC 输入（RM §13.3.1）"),
    "L4":  ("WARNING",   "IEXC 与 DAC 电流模式共现：申报回流分离（IEXC 回 AGND / DAC 回 Loop-/LOOPN）"),
    "L5":  ("WARNING",   "寄存器直操所在函数未见 REG-DIRECT: 注释（含 § 章节号）"),
    "L6":  ("VIOLATION", "调用名不在工程 inc/*.h 声明名单内，按无 API 处理（禁止半猜 API）"),
    "L7":  ("WARNING",   "DAC 电压模式下 5V 绝对档：申报 AVDD>5.02V（RM §13.3.1；纯电流模式不报）"),
    "L8":  ("VIOLATION", "QSPI 向量拼写与所用 startup 不一致"),
    "L9":  ("WARNING",   "应用文件定义 SysTick_Handler，与 LHL tick 冲突风险"),
    "L10": ("VIOLATION", "调用了头文件已声明但 lib/*.c 未实现的 SDK 符号（链接必报错，见 P-11）"),
    "L11": ("VIOLATION", "检测到 STM32 风格符号污染（HAL_*/GPIOA-G 等），勿跨芯片套用"),
    "L12": ("WARNING",   "调用 LHL_ADC_GetPending(..., ADC_IT_RDY) 存在 SDK 缺陷（恒返回 SET，见 P-12）"),
    "L13": ("VIOLATION", "同文件 DAC_VOLTAGE_MODE 与 AIN9 共现（P-03 硬件互斥，QFN40 pin23 已作 FB）"),
    "L14": ("VIOLATION", "IEXC 输出通道不在白名单、存在 AIN10/FILTER 互斥或 LH32M0G314(QFN40) 误用 AIN11"),
    "L15": ("VIOLATION", "必查返回值的 LHL_StatusTypeDef API 被裸调、(void) 丢弃或赋值后未检查"),
}

SKIP_DIRS = {"Drivers", "Device", "CMSIS", ".git", "Objects", "Listings"}
CORE_HANDLERS = {"Reset_Handler", "NMI_Handler", "HardFault_Handler",
                 "SVC_Handler", "PendSV_Handler", "SysTick_Handler"}
KEYWORDS = {"if", "while", "for", "switch", "return", "sizeof", "do", "else",
            "case", "catch"}
PRINTF_FAMILY = ["printf", "sprintf", "snprintf", "vsprintf", "vsnprintf",
                 "vprintf", "fprintf"]
CLOCK_CMD_RE = re.compile(
    r"\bRCC_(?:AHB|APB1|APB2)PeriphClockCmd\s*\(")
INIT_CALL_RE = re.compile(r"\b(LHL_[A-Za-z0-9_]*Init)\s*\(")
API_PREFIX_RE = re.compile(r"^(?:LHL|MACL|MIO)_")
SDK_PREFIX_RE = re.compile(r"^(?:LHL|RCC|RTC|PWR|MACL|MIO)_")
IDENT_CALL_RE = re.compile(r"\b([A-Za-z_][A-Za-z0-9_]*)\s*\(")
API_CALL_RE = re.compile(r"\b((?:LHL|MACL|MIO)_[A-Za-z0-9_]+)\s*\(")
SDK_CALL_RE = re.compile(r"\b((?:LHL|RCC|RTC|PWR|MACL|MIO)_[A-Za-z0-9_]+)\s*\(")
REG_DIRECT_ASSIGN_RE = re.compile(
    r"\bp[A-Z][A-Za-z0-9_]*\s*->\s*[A-Za-z_][A-Za-z0-9_]*\s*"
    r"(?:\|=|&=|\^=|\+=|-=|=(?!=))")
PIN_IN_COMMENT_RE = re.compile(r"\bP(\d+)\.(\d+)\b")
GPIO_PIN_RE = re.compile(r"\bGPIO_PIN_(\d+)\b")
ANALOG_PIN_RE = re.compile(r"\b(AIN\d+|FILTER|FB|LOOPN|DAC_OUT)\b")
STM32_POLLUTION_RE = re.compile(
    r"\b(?:HAL_[A-Z][A-Za-z0-9_]*|GPIO[A-G]|RCC_APB[12]Periph_GPIO[A-G])\b")


class Finding:
    def __init__(self, rule, path, line, message, severity=None):
        self.rule = rule
        self.severity = severity or RULES[rule][0]
        self.path = path
        self.line = line
        self.message = message

    def as_dict(self):
        return {"rule": self.rule, "severity": self.severity,
                "file": self.path, "line": self.line,
                "message": self.message}


# ---------------------------------------------------------------- 文本处理
def neutralize(text):
    """去注释/字符串/字符字面量，保行号与列位置；返回 (代码, 注释列表)。"""
    out = []
    comments = []
    i, n = 0, len(text)
    line = 1
    state = "code"          # code | block | line | str | char
    cstart_line = 1
    cbuf = []
    while i < n:
        ch = text[i]
        nxt = text[i + 1] if i + 1 < n else ""
        if state == "code":
            if ch == "/" and nxt == "*":
                state, cstart_line, cbuf = "block", line, []
                out.append("  "); i += 2; continue
            if ch == "/" and nxt == "/":
                state, cstart_line, cbuf = "line", line, []
                out.append("  "); i += 2; continue
            if ch == '"':
                state = "str"; out.append(" "); i += 1; continue
            if ch == "'":
                state = "char"; out.append(" "); i += 1; continue
            out.append(ch)
            if ch == "\n":
                line += 1
            i += 1; continue
        if state == "block":
            if ch == "*" and nxt == "/":
                comments.append((cstart_line, line, "".join(cbuf)))
                state = "code"; out.append("  "); i += 2; continue
            cbuf.append(ch)
            if ch == "\n":
                out.append("\n"); line += 1
            else:
                out.append(" ")
            i += 1; continue
        if state == "line":
            if ch == "\n":
                comments.append((cstart_line, line, "".join(cbuf)))
                state = "code"; out.append("\n"); line += 1; i += 1; continue
            cbuf.append(ch); out.append(" "); i += 1; continue
        if state in ("str", "char"):
            quote = '"' if state == "str" else "'"
            if ch == "\\" and i + 1 < n:
                out.append("  " if text[i + 1] != "\n" else " \n")
                if text[i + 1] == "\n":
                    line += 1
                i += 2; continue
            if ch == quote:
                state = "code"; out.append(" "); i += 1; continue
            if ch == "\n":
                state = "code"; out.append("\n"); line += 1; i += 1; continue
            out.append(" "); i += 1; continue
    if state in ("block", "line"):
        comments.append((cstart_line, line, "".join(cbuf)))
    return "".join(out), comments


def blank_if0(code):
    """把字面量 #if 0 ... #else/#endif 区块抹掉（保行号）。"""
    lines = code.split("\n")
    stack = []
    for idx, ln in enumerate(lines):
        s = ln.strip()
        if re.match(r"#\s*if\s+0\s*$", s):
            stack.append(True); lines[idx] = ""; continue
        if re.match(r"#\s*(if|ifdef|ifndef)\b", s):
            stack.append(stack[-1] if stack else False); continue
        if re.match(r"#\s*(else|elif)\b", s):
            if stack:
                parent_dead = stack[-2] if len(stack) > 1 else False
                stack[-1] = parent_dead
            continue
        if re.match(r"#\s*endif\b", s):
            if stack:
                stack.pop()
            continue
        if stack and stack[-1]:
            lines[idx] = ""
    return "\n".join(lines)


def line_of(text, offset):
    return text.count("\n", 0, offset) + 1


def match_delim(text, start, open_ch, close_ch):
    """text[start] 须为 open_ch，返回配对 close_ch 的下标，找不到返回 -1。"""
    depth = 0
    for i in range(start, len(text)):
        if text[i] == open_ch:
            depth += 1
        elif text[i] == close_ch:
            depth -= 1
            if depth == 0:
                return i
    return -1


def is_member_access(text, pos):
    """判断 text[pos] 标识符前是否为成员访问运算符 '.' 或 '->'（容忍空白）。"""
    before = text[:pos].rstrip()
    return before.endswith(".") or before.endswith("->")


def split_c_args(arg_str):
    """括号感知的 C 函数参数切分（处理 ()/[]/{} 嵌套逗号）。"""
    args = []
    buf = []
    depth = 0
    for ch in arg_str:
        if ch in "([{":
            depth += 1
            buf.append(ch)
        elif ch in ")]}":
            depth = max(0, depth - 1)
            buf.append(ch)
        elif ch == "," and depth == 0:
            args.append("".join(buf).strip())
            buf = []
        else:
            buf.append(ch)
    tail = "".join(buf).strip()
    if tail or args:
        args.append(tail)
    return args


def extract_includes(raw_text):
    """去 #if 0 与注释（保留引号/尖括号）后，提取 #include 文件 basename 小写集合。"""
    text = blank_if0(raw_text)
    out = []
    i, n = 0, len(text)
    state = "code"
    while i < n:
        ch = text[i]
        nxt = text[i + 1] if i + 1 < n else ""
        if state == "code":
            if ch == "/" and nxt == "*":
                state = "block"; out.append("  "); i += 2; continue
            if ch == "/" and nxt == "/":
                state = "line"; out.append("  "); i += 2; continue
            if ch == '"':
                state = "str"; out.append(ch); i += 1; continue
            out.append(ch); i += 1; continue
        if state == "block":
            if ch == "*" and nxt == "/":
                state = "code"; out.append("  "); i += 2; continue
            out.append("\n" if ch == "\n" else " "); i += 1; continue
        if state == "line":
            if ch == "\n":
                state = "code"; out.append("\n"); i += 1; continue
            out.append(" "); i += 1; continue
        if state == "str":
            if ch == "\\" and i + 1 < n:
                out.append(text[i:i + 2]); i += 2; continue
            out.append(ch)
            if ch == '"' or ch == "\n":
                state = "code"
            i += 1; continue
    cleaned = "".join(out)
    incs = []
    seen = set()
    for m in re.finditer(r'(?m)^\s*#\s*include\s*[<"]([^>"]+)[>"]', cleaned):
        inc = m.group(1).strip().replace("\\", "/")
        if inc and inc not in seen:
            seen.add(inc)
            incs.append(inc)
    return incs


def is_define_macro_name(code, pos):
    """仅当 pos 处标识符紧跟 '#define ' 作为宏名本身时返回 True（不跳过宏替换体）。"""
    line_start = code.rfind("\n", 0, pos) + 1
    return bool(re.match(r"^[ \t]*#\s*define[ \t]+$", code[line_start:pos]))


def extract_obj_macro_aliases(code):
    """提取对象式宏别名（#define A B 或 #define A (B)，支持反斜杠续行），排除函数式宏。"""
    folded = re.sub(r"\\\r?\n", " ", code)
    aliases = {}
    pat = re.compile(
        r"(?m)^[ \t]*#[ \t]*define[ \t]+([A-Za-z_][A-Za-z0-9_]*)[ \t]+"
        r"(\(*[ \t]*[A-Za-z_][A-Za-z0-9_]*[ \t]*\)*)[ \t]*\r?$"
    )
    for m in pat.finditer(folded):
        macro_name = m.group(1)
        rhs = m.group(2).strip()
        while rhs.startswith("(") and rhs.endswith(")") and match_delim(rhs, 0, "(", ")") == len(rhs) - 1:
            rhs = rhs[1:-1].strip()
        if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", rhs) and rhs not in KEYWORDS and rhs != macro_name:
            aliases[macro_name] = rhs
    return aliases


def resolve_macro_alias(name, aliases):
    """沿对象式宏别名表追踪展开终点（最多 16 跳，防循环定义）。"""
    cur = name
    seen = set()
    for _ in range(16):
        if cur in seen:
            break
        seen.add(cur)
        nxt = aliases.get(cur)
        if not nxt:
            break
        cur = nxt
    return cur


def _strip_void_paren_inner(text, lo, hi, out):
    """递归剥除 (void)(...) 内无函数/宏调用且无写入的纯假消费子段。"""
    while lo < hi and text[lo] in " \t\r\n":
        lo += 1
    while hi > lo and text[hi - 1] in " \t\r\n":
        hi -= 1
    while lo < hi and text[lo] == "(" and match_delim(text, lo, "(", ")") == hi - 1:
        lo += 1
        hi -= 1
        while lo < hi and text[lo] in " \t\r\n":
            lo += 1
        while hi > lo and text[hi - 1] in " \t\r\n":
            hi -= 1
    if lo >= hi:
        return
    seg = text[lo:hi]
    spans = split_top_level_comma_spans(seg)
    if len(spans) > 1:
        for s0, s1 in spans:
            _strip_void_paren_inner(text, lo + s0, lo + s1, out)
        return
    has_call = any(mc.group(1) not in KEYWORDS for mc in IDENT_CALL_RE.finditer(seg))
    has_write = bool(re.search(r"(?<![=!<>])=(?!=)|\+\+|--", seg))
    if not has_call and not has_write:
        for k in range(lo, hi):
            if out[k] != "\n":
                out[k] = " "


def strip_void_casts(text):
    """括号感知剥除 (void)(...) 中的纯假消费子段与 (void)ident（保留含调用/写入的真实消费）。"""
    out = list(text)
    for m in re.finditer(r"\(\s*void\s*\)", text):
        j = m.end()
        while j < len(text) and text[j] in " \t\r\n":
            j += 1
        if j < len(text) and text[j] == "(":
            close = match_delim(text, j, "(", ")")
            if close > j:
                for k in range(m.start(), m.end()):
                    if out[k] != "\n":
                        out[k] = " "
                _strip_void_paren_inner(text, j + 1, close, out)
        else:
            mi = re.match(r"[A-Za-z_][A-Za-z0-9_]*", text[j:])
            if mi:
                end_i = j + mi.end()
                tail = text[end_i:].lstrip()
                if not tail or tail[0] in ";,)":
                    for k in range(m.start(), end_i):
                        if out[k] != "\n":
                            out[k] = " "
    return "".join(out)


def strip_attributes(prefix):
    """剥除 GCC/ARMCLANG __attribute__((...)) 修饰。"""
    return re.sub(r"\b__attribute__\s*\(\([^;{}]*\)\)", " ", prefix)


def is_func_declaration(code, match_start, close_paren, funcs):
    """判断 match_start 处的 identifier(...) 是否为函数原型/声明（含函数体内局部原型及后置 __attribute__）而非调用。"""
    in_func = any(f.body_start < match_start < f.body_end for f in funcs)
    j = close_paren + 1
    while j < len(code):
        while j < len(code) and code[j] in " \t\r\n":
            j += 1
        if code.startswith("__attribute__", j):
            am = re.match(r"__attribute__\s*\(", code[j:])
            if am:
                ap_start = j + am.end() - 1
                ap_end = match_delim(code, ap_start, "(", ")")
                if ap_end > ap_start:
                    j = ap_end + 1
                    continue
        im = re.match(r"[A-Za-z_][A-Za-z0-9_]*\b", code[j:])
        if im and im.group(0) not in KEYWORDS:
            j += im.end()
            continue
        break
    after = code[j:]
    if not (after.startswith(";") or (not in_func and after.startswith("{"))):
        return False
    stmt_start = max(code.rfind(";", 0, match_start),
                     code.rfind("{", 0, match_start),
                     code.rfind("}", 0, match_start)) + 1
    raw_prefix = re.sub(r"(?m)^[ \t]*#.*$", "", code[stmt_start:match_start])
    prefix = strip_attributes(raw_prefix).strip()
    if not prefix:
        return False
    if any(tok in prefix for tok in ("=", "(", "?", ":", "&&", "||", ",")):
        return False
    if re.search(r"\b(?:return|else|do)\b", prefix):
        return False
    # 允许末尾任意多个 * 及 const/volatile 限定符
    core = re.sub(r"(?:\s*(?:\*|\bconst\b|\bvolatile\b|\brestrict\b))+\s*$", "", prefix).strip()
    if not core:
        return False
    if in_func:
        return bool(re.search(
            r"^(?:(?:static|extern|inline|__inline|__inline__|const|volatile|register|"
            r"unsigned|signed|struct|enum|union)\s+)*"
            r"(?:void|char|short|int|long|float|double|bool|_Bool|size_t|"
            r"uint8_t|uint16_t|uint32_t|uint64_t|int8_t|int16_t|int32_t|int64_t|"
            r"FunctionalState|FlagStatus|ITStatus|ErrorStatus|LHL_StatusTypeDef|"
            r"[A-Za-z_][A-Za-z0-9_]*_t|[A-Za-z_][A-Za-z0-9_]*TypeDef|"
            r"(?:struct|enum|union)\s+[A-Za-z_][A-Za-z0-9_]*)$",
            core))
    return bool(re.search(r"[A-Za-z_][A-Za-z0-9_]*$", core))


def collect_struct_ranges(code):
    """提取所有 struct/union 定义体 { ... } 区间（严格定义头，避免误吞含 struct 参数的函数体）。"""
    ranges = []
    for m in re.finditer(r"\b(?:struct|union)\b(?:\s+[A-Za-z_][A-Za-z0-9_]*)?\s*\{", code):
        brace = code.find("{", m.start())
        close = match_delim(code, brace, "{", "}") if brace >= 0 else -1
        if close > brace:
            ranges.append((brace, close))
    return ranges


def enclosing_parens(text, pos):
    """返回包裹 text[pos] 的所有外层 '(' 下标列表（从内到外）。"""
    stack = []
    for i in range(pos):
        ch = text[i]
        if ch == "(":
            stack.append(i)
        elif ch == ")" and stack:
            stack.pop()
    return list(reversed(stack))


def find_matching_semi(text, start):
    """从 start 起在括号深度 0 处查找最近 ';' 的下标，找不到返回 -1。"""
    depth = 0
    for i in range(start, len(text)):
        ch = text[i]
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            if depth == 0:
                return -1
            depth -= 1
        elif ch == ";" and depth == 0:
            return i
    return -1


def split_top_level_comma_spans(expr):
    """在括号深度 0 处按 ',' 拆分，返回 [(start, end), ...]。"""
    spans = []
    depth = 0
    seg_start = 0
    for i, ch in enumerate(expr):
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth = max(0, depth - 1)
        elif ch == "," and depth == 0:
            spans.append((seg_start, i))
            seg_start = i + 1
    spans.append((seg_start, len(expr)))
    return spans


def has_top_level_assign(expr, limit):
    """在括号深度 0 处扫描 expr[:limit] 是否存在单等号赋值运算符 '='。"""
    depth = 0
    n = min(limit, len(expr))
    for i in range(n):
        ch = expr[i]
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth = max(0, depth - 1)
        elif ch == "=" and depth == 0:
            prev_ch = expr[i - 1] if i > 0 else ""
            next_ch = expr[i + 1] if i + 1 < len(expr) else ""
            if prev_ch not in "=!<>+-*/%&|^" and next_ch != "=":
                return True
    return False


def strip_wrapping_parens(expr, rel_start, rel_end):
    """若 expr 整体被一对匹配圆括号包裹，则剥除该对括号并同步平移 [rel_start, rel_end]。"""
    lpad = len(expr) - len(expr.lstrip())
    s = expr.strip()
    if len(s) >= 2 and s[0] == "(" and match_delim(s, 0, "(", ")") == len(s) - 1:
        inner = s[1:-1]
        shift = lpad + 1
        return inner, rel_start - shift, rel_end - shift, True
    return expr, rel_start, rel_end, False


# ---------------------------------------------------------------- 函数提取
class Func:
    def __init__(self, name, name_off, body_start, body_end, code, is_static=False):
        self.name = name
        self.name_off = name_off
        self.body_start = body_start
        self.body_end = body_end
        self.is_static = is_static
        self.line = line_of(code, name_off)
        self.body = code[body_start:body_end + 1]


def extract_functions(code):
    """花括号配对提取函数定义（原型以 ; 结尾，不算定义）。"""
    funcs = []
    for m in re.finditer(r"\b([A-Za-z_][A-Za-z0-9_]*)\s*\(", code):
        name = m.group(1)
        if name in KEYWORDS:
            continue
        paren = code.index("(", m.start())
        close = match_delim(code, paren, "(", ")")
        if close < 0:
            continue
        j = close + 1
        while j < len(code):
            while j < len(code) and code[j] in " \t\r\n":
                j += 1
            if code.startswith("__attribute__", j):
                am = re.match(r"__attribute__\s*\(", code[j:])
                if am:
                    ap_start = j + am.end() - 1
                    ap_end = match_delim(code, ap_start, "(", ")")
                    if ap_end > ap_start:
                        j = ap_end + 1
                        continue
            im = re.match(r"[A-Za-z_][A-Za-z0-9_]*\b", code[j:])
            if im and im.group(0) not in KEYWORDS:
                j += im.end()
                continue
            break
        if j >= len(code) or code[j] != "{":
            continue
        if is_member_access(code, m.start()):
            continue
        end = match_delim(code, j, "{", "}")
        if end < 0:
            continue
        stmt_start = max(code.rfind(";", 0, m.start()),
                         code.rfind("{", 0, m.start()),
                         code.rfind("}", 0, m.start())) + 1
        decl_prefix = re.sub(r"(?m)^[ \t]*#.*$", "", code[stmt_start:m.start()])
        is_static = bool(re.search(r"\bstatic\b", decl_prefix))
        funcs.append(Func(name, m.start(), j, end, code, is_static=is_static))
    funcs.sort(key=lambda f: f.body_start)
    kept = []
    for f in funcs:
        if any(k.body_start < f.name_off < k.body_end for k in kept):
            continue
        kept.append(f)
    return kept


def is_isr_name(name):
    return (name.endswith("_IRQHandler") or name.endswith("_IRQHandlern")
            or name in CORE_HANDLERS)


# ---------------------------------------------------------------- 全局变量
def extract_globals(code, funcs):
    """提取文件作用域变量声明：{name: {'volatile':bool,'const':bool}}。"""
    chars = list(code)
    for f in funcs:
        for i in range(f.name_off, f.body_end + 1):
            if chars[i] != "\n":
                chars[i] = " "
    text = "".join(chars)
    text = re.sub(r"(?m)^[ \t]*#.*$", "", text)
    globals_ = {}
    depth = 0
    stmt_start = 0
    stmts = []
    for i, ch in enumerate(text):
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth = max(0, depth - 1)
        elif ch == ";" and depth == 0:
            stmts.append(text[stmt_start:i])
            stmt_start = i + 1
    for stmt in stmts:
        s = stmt.strip()
        if not s or s.startswith("typedef"):
            continue
        if "{" in s or "}" in s:
            continue
        volatile = bool(re.search(r"\bvolatile\b", s))
        const = bool(re.search(r"\bconst\b", s))
        decl = s.split("=", 1)[0]
        if "(" in decl:
            continue
        parts = decl.split(",")
        for k, part in enumerate(parts):
            part = re.sub(r"\[[^\]]*\]", " ", part)
            idents = re.findall(r"[A-Za-z_][A-Za-z0-9_]*", part)
            if not idents:
                continue
            if k == 0 and len(idents) < 2:
                continue
            name = idents[-1]
            if name in ("struct", "enum", "union"):
                continue
            prev = globals_.get(name)
            if prev is None:
                globals_[name] = {"volatile": volatile, "const": const}
            else:
                prev["volatile"] = prev["volatile"] or volatile
                prev["const"] = prev["const"] and const
    return globals_


def local_names(func, code):
    """ISR 内局部变量/形参名（遮蔽全局时 R3 不报）。粗粒度提取。"""
    names = set()
    paren = code.index("(", func.name_off)
    close = match_delim(code, paren, "(", ")")
    if close > 0:
        for part in code[paren + 1:close].split(","):
            idents = re.findall(r"[A-Za-z_][A-Za-z0-9_]*", part)
            if len(idents) >= 2:
                names.add(idents[-1])
    for m in re.finditer(
            r"(?:^|[;{}])\s*(?:static\s+|const\s+|volatile\s+|register\s+)*"
            r"(?:unsigned\s+|signed\s+)?"
            r"(?:void|char|short|int|long|float|double|uint8_t|uint16_t|"
            r"uint32_t|int8_t|int16_t|int32_t|size_t|FunctionalState|"
            r"FlagStatus|ITStatus|ErrorStatus|[A-Za-z_][A-Za-z0-9_]*_t|"
            r"[A-Za-z_][A-Za-z0-9_]*TypeDef)\s+\*?\s*"
            r"([A-Za-z_][A-Za-z0-9_]*)", func.body):
        names.add(m.group(1))
    return names


# ---------------------------------------------------------------- MANIFEST
def parse_manifests(raw_text):
    """解析 /* === LH32 MANIFEST === ... === END MANIFEST === */ 块（检测重复键）。"""
    manifests = []
    for m in re.finditer(r"LH32 MANIFEST ===(.*?)=== END MANIFEST",
                         raw_text, re.S):
        block = m.group(1)
        base_line = raw_text.count("\n", 0, m.start()) + 1
        entry = {
            "pins": [], "vectors": [], "fields": {}, "duplicates": [],
            "track": None, "regdirect": "", "mcu": "", "line": base_line,
        }
        for off, ln in enumerate(block.split("\n")):
            s = ln.strip().lstrip("*").strip()
            km = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)\s*:\s*(.*)$", s)
            if not km:
                continue
            key = km.group(1).lower()
            val = km.group(2).split("//", 1)[0].strip()
            if key in entry["fields"]:
                entry["duplicates"].append((key, base_line + off))
                continue
            entry["fields"][key] = val
            if key == "track":
                entry["track"] = val
            elif key == "regdirect":
                entry["regdirect"] = val
            elif key == "mcu":
                entry["mcu"] = val
            elif key == "pins":
                if val.lower() in ("(none)", "none", "-"):
                    continue
                for pm in PIN_IN_COMMENT_RE.finditer(val):
                    entry["pins"].append(
                        (f"P{pm.group(1)}.{pm.group(2)}", base_line + off))
                for am in ANALOG_PIN_RE.finditer(val):
                    entry["pins"].append((am.group(1), base_line + off))
            elif key == "vectors":
                if val.lower() in MANIFEST_NONE_VALUES:
                    continue
                for vm in re.finditer(
                        r"\b([A-Za-z_][A-Za-z0-9_]*_IRQHandlern?|"
                        r"Reset_Handler|NMI_Handler|HardFault_Handler|"
                        r"SVC_Handler|PendSV_Handler|SysTick_Handler)\b", val):
                    entry["vectors"].append((vm.group(1), base_line + off))
        manifests.append(entry)
    return manifests


# ---------------------------------------------------------------- 启动文件与工程扫描
def parse_startup(path):
    """运行时解析 startup 向量表：DCD 行的具名条目（去 0 与栈顶）。"""
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        text = fh.read()
    vectors = []
    for m in re.finditer(r"(?m)^\s*DCD\s+([A-Za-z_][A-Za-z0-9_]*)", text):
        name = m.group(1)
        if name in ("__initial_sp",):
            continue
        if name not in vectors:
            vectors.append(name)
    if len(vectors) < IAR_VECTOR_FALLBACK_MIN:
        for m in re.finditer(
                r"EXPORT\s+([A-Za-z_][A-Za-z0-9_]*_Handlern?)\b", text):
            if m.group(1) not in vectors:
                vectors.append(m.group(1))
    return vectors


def _scan_dir_for_ide_files(scan_dir):
    """递归扫描单个目录树（跳过 SKIP_DIRS）内的 .ewp 与 .uvprojx/.uvproj。"""
    has_ewp = False
    has_uvprojx = False
    for _r, dirs, files in os.walk(scan_dir):
        dirs[:] = [x for x in dirs if x not in SKIP_DIRS]
        for fn in files:
            low = fn.lower()
            if low.endswith(".ewp"):
                has_ewp = True
            elif low.endswith((".uvprojx", ".uvproj")):
                has_uvprojx = True
    return has_ewp, has_uvprojx


def _check_parent_ide_subdirs(parent_dir):
    """仅检查紧邻父目录下的标准 IDE 专有子目录（直系工程文件），不查父目录直系文件也不扫其他兄弟目录。"""
    has_ewp = False
    has_uvprojx = False
    if not parent_dir or not os.path.isdir(parent_dir):
        return False, False
    try:
        entries = os.listdir(parent_dir)
    except OSError:
        return False, False
    for name in entries:
        sub = os.path.join(parent_dir, name)
        if not os.path.isdir(sub):
            continue
        up = name.upper()
        if up in IDE_IAR_DIRS:
            try:
                if any(fn.lower().endswith(".ewp") for fn in os.listdir(sub)):
                    has_ewp = True
            except OSError:
                pass
        elif up in IDE_KEIL_DIRS:
            try:
                if any(fn.lower().endswith((".uvprojx", ".uvproj")) for fn in os.listdir(sub)):
                    has_uvprojx = True
            except OSError:
                pass
    return has_ewp, has_uvprojx


def has_none_mix(val):
    """判断字段值是否将 (none)/none/- 与有效内容混写（整值 (none)/none/- 视为合法空声明）。"""
    s = (val or "").strip()
    if not s or s.lower() in MANIFEST_NONE_VALUES:
        return False
    return bool(re.search(
        r"(?:\(\s*none\s*\)|(?:^|[\s,;，；/|、])(?:none|-)(?=$|[\s,;，；/|、]))", s, re.I))


def resolve_include_path(src_path, spec, header_by_key, headers_by_basename, search_roots):
    """按路径语义解析 #include：带路径严格校验（禁回退 basename）；裸文件名优先同目录与搜索根，同名冲突返回 None。"""
    spec_norm = spec.strip().replace("\\", "/")
    if not spec_norm:
        return None
    src_dir = os.path.dirname(os.path.realpath(src_path))
    if "/" in spec_norm:
        cands = [os.path.normpath(os.path.join(src_dir, spec_norm))]
        for root in search_roots:
            cands.append(os.path.normpath(os.path.join(root, spec_norm)))
        for c in cands:
            key = os.path.normcase(os.path.realpath(c))
            if key in header_by_key:
                return header_by_key[key]
        return None
    # 裸文件名：同目录优先 → 搜索根 → 仅当全工程唯一同名头文件时放行
    local = os.path.normcase(os.path.realpath(os.path.join(src_dir, spec_norm)))
    if local in header_by_key:
        return header_by_key[local]
    for root in search_roots:
        rc = os.path.normcase(os.path.realpath(os.path.join(root, spec_norm)))
        if rc in header_by_key:
            return header_by_key[rc]
    matches = headers_by_basename.get(spec_norm.lower(), [])
    if len(matches) == 1:
        return matches[0]
    return None


def reachable_headers(sf, header_inc_map, header_by_key, headers_by_basename, search_roots):
    """按真实路径 BFS 返回 sf 直接或间接 #include 到的头文件 realpath 集合（若 sf 本身为 .h 亦包含自身）。"""
    seen = set()
    if sf.path.lower().endswith(".h"):
        seen.add(os.path.normcase(os.path.realpath(sf.path)))
    queue = []
    for spec in sf.include_specs:
        target = resolve_include_path(sf.path, spec, header_by_key, headers_by_basename, search_roots)
        if target is not None:
            queue.append(target)
    while queue:
        cur = queue.pop(0)
        if cur in seen:
            continue
        seen.add(cur)
        queue.extend(header_inc_map.get(cur, ()))
    return seen


def _check_direct_ide_files(directory):
    """仅检查单个目录直系文件（不递归子目录）中的 .ewp 与 .uvprojx/.uvproj。"""
    has_ewp = False
    has_uvprojx = False
    try:
        entries = os.listdir(directory)
    except OSError:
        return False, False
    for fn in entries:
        low = fn.lower()
        if low.endswith(".ewp"):
            has_ewp = True
        elif low.endswith((".uvprojx", ".uvproj")):
            has_uvprojx = True
    return has_ewp, has_uvprojx


def detect_toolchain_files(inputs):
    """检测输入工程中的 .ewp 与 .uvprojx/.uvproj；单文件绝不递归扫描无关子目录。"""
    has_ewp = False
    has_uvprojx = False
    for p in inputs:
        if os.path.isdir(p):
            e, u = _scan_dir_for_ide_files(p)
            if not e and not u:
                parent = os.path.dirname(os.path.abspath(p))
                if parent and parent != os.path.abspath(p):
                    e, u = _check_parent_ide_subdirs(parent)
        else:
            scan_dir = os.path.dirname(os.path.abspath(p))
            if not scan_dir or not os.path.isdir(scan_dir):
                continue
            e1, u1 = _check_direct_ide_files(scan_dir)
            e2, u2 = _check_parent_ide_subdirs(scan_dir)
            e, u = (e1 or e2), (u1 or u2)
            if not e and not u:
                parent = os.path.dirname(scan_dir)
                if parent and parent != scan_dir:
                    e, u = _check_parent_ide_subdirs(parent)
        has_ewp = has_ewp or e
        has_uvprojx = has_uvprojx or u
    return has_ewp, has_uvprojx


def detect_iar_preference(inputs):
    """兼容旧接口：仅在检测到 .ewp 且未检测到 .uvprojx 时优先 IAR。"""
    has_ewp, has_uvprojx = detect_toolchain_files(inputs)
    return has_ewp and not has_uvprojx


def _find_ide_startups_in_base(base_dir):
    """非递归检查 base_dir 下直接标准 IDE 子目录中的 startup_lh32m0g3x.s。"""
    found = []
    if not base_dir or not os.path.isdir(base_dir):
        return found
    try:
        entries = os.listdir(base_dir)
    except OSError:
        return found
    for name in entries:
        if name.upper() not in IDE_ALL_DIRS:
            continue
        cand = os.path.join(base_dir, name, "startup_lh32m0g3x.s")
        if os.path.isfile(cand):
            found.append(cand)
    return found


def find_startup(inputs, toolchain_info=None):
    """在输入路径内（tier 0）/祖先目录（tier 1）找 startup_lh32m0g3x.s，发现与排序统一归一化标准 IDE 目录。"""
    if toolchain_info is None:
        has_ewp, has_uvprojx = detect_toolchain_files(inputs)
    else:
        has_ewp, has_uvprojx = toolchain_info
    wanted = "IAR" if (has_ewp and not has_uvprojx) else "KEIL"
    best = {}  # realpath -> (tier, depth, path)
    for p in inputs:
        base = p if os.path.isdir(p) else os.path.dirname(os.path.abspath(p))
        if os.path.isdir(p):
            p_abs = os.path.abspath(p)
            for root, dirs, files in os.walk(p_abs):
                dirs[:] = [d for d in dirs if d not in (".git",)]
                if "startup_lh32m0g3x.s" in files:
                    cand = os.path.join(root, "startup_lh32m0g3x.s")
                    rel = os.path.relpath(root, p_abs)
                    depth = 0 if rel == "." else rel.count(os.sep) + 1
                    rp = os.path.realpath(cand)
                    key = (0, depth, cand)
                    if rp not in best or key[:2] < best[rp][:2]:
                        best[rp] = key
        cur = os.path.abspath(base)
        for step in range(ANCESTOR_SEARCH_MAX_DEPTH):
            cands = _find_ide_startups_in_base(cur)
            try:
                cur_entries = os.listdir(cur)
            except OSError:
                cur_entries = []
            for dname in cur_entries:
                if dname.lower() != "device":
                    continue
                dev_root = os.path.join(cur, dname)
                if not os.path.isdir(dev_root):
                    continue
                try:
                    dev_entries = os.listdir(dev_root)
                except OSError:
                    continue
                for sname in dev_entries:
                    if sname.lower() == "lh32m0g3x":
                        cands.extend(_find_ide_startups_in_base(os.path.join(dev_root, sname)))
            for cand in cands:
                rp = os.path.realpath(cand)
                key = (1, step, cand)
                if rp not in best or key[:2] < best[rp][:2]:
                    best[rp] = key
            parent = os.path.dirname(cur)
            if parent == cur:
                break
            cur = parent
    if not best:
        return None
    def sort_key(item):
        tier, depth, cand = item
        parent_dir = os.path.basename(os.path.dirname(cand)).upper()
        if parent_dir in IDE_IAR_DIRS:
            cand_tc = "IAR"
        elif parent_dir in IDE_KEIL_DIRS:
            cand_tc = "KEIL"
        else:
            cand_tc = ""
        return (tier, 0 if cand_tc == wanted else 1, depth, cand)
    ordered = sorted(best.values(), key=sort_key)
    return ordered[0][2]


def find_inc_dir(inputs):
    """找目标工程 Drivers/LHL/LH32M0G3x/inc（或兼容根目录 Drivers/inc）。"""
    rel_paths = [
        os.path.join("Drivers", "LHL", "LH32M0G3x", "inc"),
        os.path.join("Drivers", "inc"),
    ]
    for p in inputs:
        base = p if os.path.isdir(p) else os.path.dirname(os.path.abspath(p))
        if os.path.isdir(p):
            for rel in rel_paths:
                cand = os.path.join(p, rel)
                if os.path.isdir(cand):
                    return cand
        cur = os.path.abspath(base)
        for _ in range(ANCESTOR_SEARCH_MAX_DEPTH):
            for rel in rel_paths:
                cand = os.path.join(cur, rel)
                if os.path.isdir(cand):
                    return cand
            parent = os.path.dirname(cur)
            if parent == cur:
                break
            cur = parent
    return None


def iter_dir_files(directory, ext, notes, label):
    """安全遍历目录下指定后缀文件；遇到权限或读取异常记录到 notes。"""
    try:
        entries = sorted(os.listdir(directory))
    except OSError as exc:
        notes.append(f"警告：{label} 目录读取失败（{directory}）：{exc}")
        return
    for fn in entries:
        if not fn.lower().endswith(ext):
            continue
        path = os.path.join(directory, fn)
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as fh:
                yield fn, fh.read()
        except OSError as exc:
            notes.append(f"警告：{label} 文件读取失败（{path}）：{exc}")


def build_api_allowlist(inc_dir, notes):
    """从 inc/*.h 解析合法声明名单（LHL_/MACL_/MIO_ 前缀）。"""
    names = set()
    for _fn, raw in iter_dir_files(inc_dir, ".h", notes, "L6 inc"):
        code, _ = neutralize(raw)
        code = blank_if0(code)
        for m in re.finditer(r"#\s*define\s+((?:LHL|MACL|MIO)_[A-Za-z0-9_]+)",
                             code):
            names.add(m.group(1))
        for m in API_CALL_RE.finditer(code):
            stmt_start = max(code.rfind(";", 0, m.start()),
                             code.rfind("{", 0, m.start()),
                             code.rfind("}", 0, m.start())) + 1
            prefix = code[stmt_start:m.start()]
            prefix = re.sub(r"(?m)^[ \t]*#.*$", "", prefix)
            if re.search(r"[A-Za-z_][A-Za-z0-9_]*\s+\*?\s*$", prefix) or \
               re.search(r"\b(?:void|uint8_t|uint16_t|uint32_t|int|char|"
                         r"float|double|long|short|unsigned|signed|"
                         r"FlagStatus|ITStatus|ErrorStatus|FunctionalState|"
                         r"LHL_StatusTypeDef)\b", prefix):
                names.add(m.group(1))
    return names


def body_enables_clock(body):
    """函数体内是否有 RCC_*PeriphClockCmd(..., ENABLE) 调用。"""
    for m in CLOCK_CMD_RE.finditer(body):
        paren = body.index("(", m.start())
        close = match_delim(body, paren, "(", ")")
        if close < 0:
            continue
        if re.search(r"\bENABLE\b", body[paren + 1:close]):
            return True
    return False


def build_clock_exempt_inits(lib_dir, notes):
    """从 inc 同级 lib/*.c 解析库内自开时钟的 LHL_*Init 名单（R10 豁免）。"""
    names = set()
    for _fn, raw in iter_dir_files(lib_dir, ".c", notes, "R10 lib"):
        code, _ = neutralize(raw)
        code = blank_if0(code)
        for f in extract_functions(code):
            if not (f.name.startswith("LHL_") and f.name.endswith("Init")):
                continue
            if f.name.endswith("DeInit"):
                continue
            if body_enables_clock(f.body):
                names.add(f.name)
    return names


def build_status_apis(inc_dir, notes):
    """从 inc/*.h 动态解析返回 LHL_StatusTypeDef 的所有函数声明名（L15）。"""
    names = set()
    pat = re.compile(r"\bLHL_StatusTypeDef\s+([A-Za-z_][A-Za-z0-9_]*)\s*\(")
    for _fn, raw in iter_dir_files(inc_dir, ".h", notes, "L15 inc"):
        code, _ = neutralize(raw)
        code = blank_if0(code)
        no_pp = re.sub(r"(?m)^[ \t]*#.*$", "", code)
        for m in pat.finditer(no_pp):
            names.add(m.group(1))
    return names


def build_unimpl_apis(inc_dir, lib_dir, notes):
    """对比 inc/*.h 函数原型与 lib/*.c/内联实现，生成声明未实现名单（L10）。"""
    declared = set()
    defined = set()
    decl_re = re.compile(
        r"\b((?:LHL|RCC|RTC|PWR|MACL|MIO)_[A-Za-z0-9_]+)\s*\([^;{}]*\)\s*;")

    for _fn, raw in iter_dir_files(inc_dir, ".h", notes, "L10 inc"):
        code, _ = neutralize(raw)
        code = blank_if0(code)
        # 收集头文件内 static inline 定义
        for f in extract_functions(code):
            defined.add(f.name)
        # 去掉预处理宏行再匹配函数声明原型
        no_pp = re.sub(r"(?m)^[ \t]*#.*$", "", code)
        for m in decl_re.finditer(no_pp):
            name = m.group(1)
            if name.endswith(("_IRQHandler", "_IRQHandlern")):
                continue
            stmt_start = max(no_pp.rfind(";", 0, m.start()),
                             no_pp.rfind("{", 0, m.start()),
                             no_pp.rfind("}", 0, m.start())) + 1
            prefix = no_pp[stmt_start:m.start()]
            if "typedef" in prefix or "=" in prefix or "(" in prefix:
                continue
            if re.search(r"[A-Za-z_][A-Za-z0-9_]*\s*\*?\s*$", prefix):
                declared.add(name)

    for _fn, raw in iter_dir_files(lib_dir, ".c", notes, "L10 lib"):
        code, _ = neutralize(raw)
        code = blank_if0(code)
        for f in extract_functions(code):
            defined.add(f.name)

    return declared - defined


# ---------------------------------------------------------------- 文件收集
def collect_files(inputs, findings):
    files = []
    for p in inputs:
        if os.path.isfile(p):
            files.append(p)
        elif os.path.isdir(p):
            for root, dirs, fns in os.walk(p):
                dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
                for fn in sorted(fns):
                    if fn.lower().endswith((".c", ".h")):
                        files.append(os.path.join(root, fn))
        else:
            findings.append(Finding("R99", p, 0, "路径不存在或不可读"))
    seen, out = set(), []
    for f in files:
        rp = os.path.realpath(f)
        if rp not in seen:
            seen.add(rp)
            out.append(f)
    return out


class SourceFile:
    def __init__(self, path):
        self.path = path
        with open(path, "rb") as fh:
            raw_bytes = fh.read()
        self.has_bom = raw_bytes.startswith(b"\xef\xbb\xbf")
        self.invalid_utf8 = False
        try:
            text = raw_bytes.decode("utf-8")
        except UnicodeDecodeError:
            self.invalid_utf8 = True
            text = raw_bytes.decode("utf-8", errors="replace")
        if self.has_bom:
            text = text.lstrip("\ufeff")
        self.raw = text
        code, self.comments = neutralize(self.raw)
        self.code = blank_if0(code)
        self.include_specs = extract_includes(self.raw)
        self.includes = {os.path.basename(s).lower() for s in self.include_specs}
        self.funcs = extract_functions(self.code)
        self.globals = extract_globals(self.code, self.funcs)
        self.manifests = parse_manifests(blank_if0(self.raw))

    def line(self, offset):
        return line_of(self.code, offset)


# ---------------------------------------------------------------- 各规则
def check_file(sf, ctx, findings):
    code, path = sf.code, sf.path
    isrs = [f for f in sf.funcs if is_isr_name(f.name)]

    # R16：UTF-8 无 BOM
    if sf.has_bom:
        findings.append(Finding(
            "R16", path, 1, "文件包含 UTF-8 BOM 签名，须保存为 UTF-8 无 BOM（硬约束 9）"))
    elif sf.invalid_utf8:
        findings.append(Finding(
            "R16", path, 1, "文件非合法 UTF-8 编码，须保存为 UTF-8 无 BOM（硬约束 9）"))

    # R1 / L8 / L9：ISR 定义名
    for f in isrs:
        if f.name in ("QSPI_IRQHandler", "QSPI_IRQHandlern"):
            if ctx["qspi_name"] and f.name != ctx["qspi_name"]:
                findings.append(Finding(
                    "L8", path, f.line,
                    f"QSPI 向量拼写 {f.name} 与所用 startup 的 "
                    f"{ctx['qspi_name']} 不一致，照抄启动文件不要“纠正”"))
        elif ctx["vectors"] is not None and f.name not in ctx["vectors"]:
            findings.append(Finding(
                "R1", path, f.line,
                f"{f.name} 不在 startup 向量表内，不会被硬件调用"))
        if f.name == "SysTick_Handler" and \
                not re.search(r"\bLHL_IncTick\s*\(", f.body):
            findings.append(Finding(
                "L9", path, f.line,
                "应用文件定义 SysTick_Handler 且未见 LHL_IncTick："
                "确认与 LHL tick 不冲突，勿自占节拍"))

    # R3 / R5 / R6：ISR 体内纪律
    for f in isrs:
        locals_ = local_names(f, code)
        for gname, ginfo in sorted(ctx["globals"].items()):
            if ginfo["volatile"] or ginfo["const"] or gname in locals_:
                continue
            for m in re.finditer(r"\b" + re.escape(gname) + r"\b", f.body):
                if is_member_access(f.body, m.start()):
                    continue
                findings.append(Finding(
                    "R3", path, sf.line(f.body_start + m.start()),
                    f"ISR {f.name} 访问全局量 {gname}，其声明未见 volatile"))
                break
        for pat, label in [(r"\bLHL_Delay_uS\s*\(", "LHL_Delay_uS"),
                           (r"\bLHL_Delay_mS\s*\(", "LHL_Delay_mS")] + \
                [(r"\b" + p + r"\s*\(", p) for p in PRINTF_FAMILY]:
            for m in re.finditer(pat, f.body):
                findings.append(Finding(
                    "R5", path, sf.line(f.body_start + m.start()),
                    f"ISR {f.name} 内禁用 {label}（阻塞/重入风险）"))
        for m in re.finditer(r"\bwhile\s*\(", f.body):
            paren = f.body.index("(", m.start())
            close = match_delim(f.body, paren, "(", ")")
            cond = f.body[paren + 1:close] if close > 0 else ""
            if cond.strip() in ("0", "1", "1U", "true"):
                continue
            findings.append(Finding(
                "R6", path, sf.line(f.body_start + m.start()),
                f"ISR {f.name} 内 while 轮询，确认有界且不阻塞中断"))

    # R7：硬件等待循环须见超时（扩覆盖 ->LSR 与 LHL_FLASH_WaitForLastOperation）
    for m in re.finditer(r"\bwhile\s*\(", code):
        paren = code.index("(", m.start())
        close = match_delim(code, paren, "(", ")")
        if close < 0:
            continue
        cond = code[paren + 1:close]
        if cond.strip() in ("1", "1U", "true"):
            continue
        hw_wait = bool(re.search(
            r"\b\w*(?:GetFlag|GetPending|GetError)\s*\("
            r"|\bRTC_WaitFor\w*\s*\("
            r"|\bLHL_FLASH_WaitForLastOperation\s*\("
            r"|->\s*(?:[A-Za-z_][A-Za-z0-9_]*STAT[A-Za-z0-9_]*|LSR\b)", cond))
        if not hw_wait:
            continue
        j = close + 1
        while j < len(code) and code[j] in " \t\r\n":
            j += 1
        if j < len(code) and code[j] == "{":
            end = match_delim(code, j, "{", "}")
            body = code[j:end + 1] if end > 0 else ""
        elif j < len(code) and code[j] == ";":
            body = ";"
        else:
            semi = code.find(";", j)
            body = code[j:semi + 1] if semi > 0 else ""
        scope = cond + "\n" + body
        timeout_evidence = bool(re.search(
            r"--|-=|\+\+|"
            r"\b(?:LHL_)?GetTick\s*\(|"
            r"\b\w*(?:[Tt]imeout|[Rr]etry|[Cc]ount|[Aa]ttempt|_cnt|"
            r"[Ll]imit|[Mm]ax)\w*\b", scope))
        if not timeout_evidence:
            findings.append(Finding(
                "R7", path, sf.line(m.start()),
                "硬件等待循环未见超时递减/计数上限，硬件异常时将死等"))

    # R8：malloc/free
    for m in re.finditer(r"\b(malloc|free)\s*\(", code):
        findings.append(Finding(
            "R8", path, sf.line(m.start()),
            f"禁用 {m.group(1)}（裸机初始化后禁动态分配）"))

    # R9：NVIC_SetPriority 位置
    base = os.path.basename(path).lower()
    if not (base == "main.c" or base.startswith("system")
            or "init" in base):
        for m in re.finditer(r"\bNVIC_SetPriority\s*\(", code):
            findings.append(Finding(
                "R9", path, sf.line(m.start()),
                "NVIC_SetPriority 应集中在 main/系统初始化文件配置一次"))

    # R10：同函数内 Init 前须见时钟使能（库内自开时钟豁免）
    for f in sf.funcs:
        for m in INIT_CALL_RE.finditer(f.body):
            if m.group(1).endswith("DeInit") or m.group(1) == "LHL_SysTick_Init":
                continue
            if m.group(1) in ctx["clock_exempt_inits"]:
                continue
            before = f.body[:m.start()]
            if not CLOCK_CMD_RE.search(before):
                findings.append(Finding(
                    "R10", path, sf.line(f.body_start + m.start()),
                    f"{m.group(1)} 前同函数内未见 RCC_AHB/APB1/APB2"
                    "PeriphClockCmd，库内实现亦未见自开时钟（或未做"
                    "库内豁免，见报告头）；若时钟已在别处使能/默认开/"
                    "结构体式使能，请在交付说明中申报"))

    # R13：注释中 P<port>.<pin> 越界 + 代码 GPIO_PIN_x 越界（硬件单端口仅 0-7，pinpos>=8 会触发移位 UB）
    for cstart, _cend, ctext in sf.comments:
        for m in PIN_IN_COMMENT_RE.finditer(ctext):
            port, pin = int(m.group(1)), int(m.group(2))
            if port > 2 or (port in (0, 1) and pin > 7) or (port == 2 and pin > 4):
                line = cstart + ctext[:m.start()].count("\n")
                findings.append(Finding(
                    "R13", path, line,
                    f"P{port}.{pin} 越界：硬件单端口仅 P0.0-7 / P1.0-7 / P2.0-4（RM PreB §6.2；"
                    "pinpos>=8 在驱动中会触发 32 位移位 UB）"))
    for m in GPIO_PIN_RE.finditer(code):
        if int(m.group(1)) > 7:
            findings.append(Finding(
                "R13", path, sf.line(m.start()),
                f"GPIO_PIN_{m.group(1)} 越界：硬件单端口仅 0-7（RM PreB §6.2；"
                "GPIO_PIN_8..15 在 lh32m0g3x_gpio.c 中会触发移位 UB）"))

    # R17：纪律档（--strict）下每个 .c 文件头须且仅带 1 个完整必填字段 MANIFEST（禁 #if 0、禁置代码后、禁双块、禁 (none) 混写）
    if ctx["strict"] and path.lower().endswith(".c"):
        if not sf.manifests:
            findings.append(Finding(
                "R17", path, 1,
                "纪律档（--strict）要求每个 .c 文件头包含完整 LH32 MANIFEST 块（不可放在 #if 0 内）"))
        else:
            first_code_line = None
            for idx_ln, ln in enumerate(sf.code.split("\n"), 1):
                if ln.strip():
                    first_code_line = idx_ln
                    break
            if len(sf.manifests) > 1:
                for extra_man in sf.manifests[1:]:
                    findings.append(Finding(
                        "R17", path, extra_man["line"],
                        "每个 .c 文件头仅允许 1 个 LH32 MANIFEST 块，禁止重复声明多块"))
            for man in sf.manifests:
                if ((first_code_line is not None and man["line"] > first_code_line)
                        or (sf.funcs and man["line"] > sf.funcs[0].line)):
                    findings.append(Finding(
                        "R17", path, man["line"],
                        "LH32 MANIFEST 须位于文件头（首个 #include/声明/函数之前），不可置于代码之后或文件尾"))
                if man.get("duplicates"):
                    dup_keys = sorted({k for k, _ln in man["duplicates"]})
                    findings.append(Finding(
                        "R17", path, man["duplicates"][0][1],
                        f"MANIFEST 存在重复字段：{', '.join(dup_keys)}"))
                fields = man.get("fields", {})
                for nm_key in REQUIRED_MANIFEST_FIELDS + ("regdirect",):
                    nm_val = fields.get(nm_key, "")
                    if has_none_mix(nm_val):
                        findings.append(Finding(
                            "R17", path, man["line"],
                            f"MANIFEST {nm_key} 不可将 (none)/none/- 与有效内容混写：{nm_val}"))
                missing = [k for k in REQUIRED_MANIFEST_FIELDS
                           if not fields.get(k, "").strip()]
                if missing:
                    findings.append(Finding(
                        "R17", path, man["line"],
                        f"MANIFEST 缺少必填字段或为空：{', '.join(missing)}"))
                # 字段内容语义校验（防占位值如 banana 绕过）
                mod_val = fields.get("module", "").strip()
                if mod_val and (mod_val.lower() in MANIFEST_NONE_VALUES
                                or not re.match(r"^[A-Za-z_][A-Za-z0-9_.\-]*$", mod_val)):
                    findings.append(Finding(
                        "R17", path, man["line"],
                        f"MANIFEST module 取值非法：{mod_val}（须为合法模块标识符且不可为 (none)）"))
                mcu_val = fields.get("mcu", "").strip()
                if mcu_val and not re.search(r"\bLH32M0G3[A-Za-z0-9]+\b", mcu_val, re.I):
                    findings.append(Finding(
                        "R17", path, man["line"],
                        f"MANIFEST mcu 取值非法：{mcu_val}（须注明 LH32M0G3xx 型号，如 LH32M0G314）"))
                manual_val = fields.get("manual", "").strip()
                if manual_val and not (
                        re.search(r"§\s*\d+", manual_val)
                        or "手册未载" in manual_val
                        or re.search(r"\bDatasheet\b", manual_val, re.I)
                        or re.search(r"\bRM\b.*\d", manual_val, re.I)):
                    findings.append(Finding(
                        "R17", path, man["line"],
                        f"MANIFEST manual 缺少有效手册出处：{manual_val}（须含 § 章节号、Datasheet 或“手册未载”）"))
                pins_val = fields.get("pins", "").strip()
                if pins_val and pins_val.lower() not in MANIFEST_NONE_VALUES and not man.get("pins"):
                    findings.append(Finding(
                        "R17", path, man["line"],
                        f"MANIFEST pins 内容无效：{pins_val}（须声明 P口.脚 / AINx / FILTER / FB / LOOPN / DAC_OUT 或整值 (none)）"))
                vec_val = fields.get("vectors", "").strip()
                if vec_val and vec_val.lower() not in MANIFEST_NONE_VALUES and not man.get("vectors"):
                    findings.append(Finding(
                        "R17", path, man["line"],
                        f"MANIFEST vectors 内容无效：{vec_val}（须声明 *_IRQHandler(n)/内核 Handler 名或整值 (none)）"))
                clk_val = fields.get("clocks", "").strip()
                if clk_val and clk_val.lower() not in MANIFEST_NONE_VALUES and not re.search(
                        r"(?:\b(?:RCC_[A-Za-z0-9_]+|HSI|HSE|LSI|LSE|SYSCLK|HCLK|PCLK[12]?|AHB|APB[12]|AFE|default)\b|默认|库内|时钟)",
                        clk_val, re.I):
                    findings.append(Finding(
                        "R17", path, man["line"],
                        f"MANIFEST clocks 内容无效：{clk_val}（须声明 RCC_*/时钟源/总线或整值 (none)）"))
                dep_val = fields.get("depends", "").strip()
                if dep_val and dep_val.lower() not in MANIFEST_NONE_VALUES and not re.search(
                        r"\b[A-Za-z_][A-Za-z0-9_]*\.[ch]\b", dep_val):
                    findings.append(Finding(
                        "R17", path, man["line"],
                        f"MANIFEST depends 内容无效：{dep_val}（须列出依赖的 .c/.h 文件名或整值 (none)）"))
                track = (man.get("track") or "").strip()
                if track and track not in VALID_TRACKS:
                    findings.append(Finding(
                        "R17", path, man["line"],
                        f"MANIFEST track 取值非法：{track}（仅允许 lhl-api | lhl-api+reg | reg-direct）"))
                rd = (man.get("regdirect") or "").strip()
                has_regdirect = bool(rd) and rd.lower() not in MANIFEST_NONE_VALUES
                if track == "lhl-api" and has_regdirect:
                    findings.append(Finding(
                        "R17", path, man["line"],
                        f"MANIFEST track: lhl-api 与 regdirect: {rd} 冲突，应改为 track: lhl-api+reg"))
                elif track in ("lhl-api+reg", "reg-direct") and not has_regdirect:
                    findings.append(Finding(
                        "R17", path, man["line"],
                        f"MANIFEST track: {track} 要求 regdirect 字段声明直操内容（不可为空或 (none)）"))

    # L1：main 前段处理 IWDG（前 1/3 字符或首条完整语句取较长者，避免极短 main 腰斩 LHL_IWDG_Stop()）
    for f in sf.funcs:
        if f.name != "main":
            continue
        first_semi = f.body.find(";")
        head_end = max(len(f.body) // MAIN_IWDG_HEAD_DIVISOR,
                       (first_semi + 1) if first_semi >= 0 else 1)
        head = f.body[:head_end]
        ok = bool(re.search(r"\bLHL_IWDG_Stop\s*\(", head)) or (
            re.search(r"\bLHL_IWDG_Start\s*\(", head)
            and re.search(r"\bLHL_IWDG_Reload\s*\(", f.body))
        if not ok:
            findings.append(Finding(
                "L1", path, f.line,
                "main 前 1/3 未见 LHL_IWDG_Stop( 或 Start+Reload 组合；"
                "IWDG 上电默认使能，约 20 秒不处理即复位（RM §17.3.1）"))

    # L2：DAC 电流模式赋值语境（含强转）Filter=ENABLE 检查 + 顶层结构体初始化独立检查
    cur_assign_re = re.compile(
        r"(?<![=!<>])=\s*(?:\(\s*[A-Za-z_][A-Za-z0-9_\s\*]*\)\s*)?DAC_CURRENT_MODE\b")
    filter_en_re = re.compile(
        r"(?:\.|->)\s*Filter\s*=\s*(?:\(\s*[A-Za-z_][A-Za-z0-9_\s\*]*\)\s*)?ENABLE\b|DAC_CTRL_DAC_FILTER_EN_Pos")
    for f in sf.funcs:
        m_cur = cur_assign_re.search(f.body)
        if not m_cur:
            continue
        if filter_en_re.search(f.body):
            continue
        calls_filter_fn = any(
            re.search(r"\b" + re.escape(fn_name) + r"\s*\(", f.body)
            for fn_name in ctx["filter_en_funcs"]
            if fn_name != f.name
        )
        called_by_filter_fn = any(
            re.search(r"\b" + re.escape(f.name) + r"\s*\(", gbody)
            for gname, gbody in ctx["filter_en_funcs"].items()
            if gname != f.name
        )
        if not (calls_filter_fn or called_by_filter_fn):
            findings.append(Finding(
                "L2", path, sf.line(f.body_start + m_cur.start()),
                f"函数 {f.name} 启用 DAC_CURRENT_MODE 但体内（及直接调用链）未见 .Filter = ENABLE "
                "或 DAC_CTRL_DAC_FILTER_EN_Pos（HART 通路 FILTER_EN=1，RM §13.3.2）"))
    # 独立检查文件顶层（剔除函数体后）的结构体初始化块，避免同文件存在合法函数时漏报，且不误报纯常量
    top_chars = list(code)
    for f in sf.funcs:
        for i in range(f.name_off, f.body_end + 1):
            if top_chars[i] != "\n":
                top_chars[i] = " "
    top_code = "".join(top_chars)
    struct_cur_re = re.compile(
        r"\.\s*DAC_Mode\s*=\s*(?:\(\s*[A-Za-z_][A-Za-z0-9_\s\*]*\)\s*)?DAC_CURRENT_MODE\b")
    for m_sc in struct_cur_re.finditer(top_code):
        brace_open = top_code.rfind("{", 0, m_sc.start())
        brace_close = match_delim(top_code, brace_open, "{", "}") if brace_open >= 0 else -1
        init_block = top_code[brace_open:brace_close + 1] if (brace_open >= 0 and brace_close > m_sc.start()) else ""
        if not re.search(r"\.\s*Filter\s*=\s*(?:\(\s*[A-Za-z_][A-Za-z0-9_\s\*]*\)\s*)?ENABLE\b", init_block):
            findings.append(Finding(
                "L2", path, sf.line(m_sc.start()),
                "顶层结构体初始化启用 DAC_CURRENT_MODE 但未见 .Filter = ENABLE（RM §13.3.2）"))

    # L3 / L7：DAC 电压模式申报（L13 互斥已升级至 check_project 做跨文件汇总）
    m_volt = re.search(r"\bDAC_VOLTAGE_MODE\b", code)
    if m_volt:
        findings.append(Finding(
            "L3", path, sf.line(m_volt.start()),
            "DAC 电压模式申报：FB(QFN40 pin23) 须片外短接到 DAC(QFN40 pin17) 输出节点作"
            "跟随器反馈（其它封装以 Datasheet 为准），短接后 AIN9 不可作 ADC 输入（RM §13.3.1）"))

    if m_volt or re.search(r"\bLHL_DAC_SetRange\s*\(", code):
        for m in re.finditer(r"\bDAC_VOLTAGE_RANGE_5V\b", code):
            findings.append(Finding(
                "L7", path, sf.line(m.start()),
                "DAC 电压模式 5V 绝对档申报：要求 AVDD>5.02V，满幅与"
                "外部 VREF 无关（RM §13.3.1）"))

    # L5：寄存器直操标注（每函数至多报一次）
    for f in sf.funcs:
        m = REG_DIRECT_ASSIGN_RE.search(f.body)
        if not m:
            continue
        annotated = any(
            "REG-DIRECT:" in ctext and "§" in ctext
            and f.line - REG_DIRECT_LOOKBACK_LINES <= cstart <= sf.line(f.body_end)
            for cstart, _ce, ctext in sf.comments)
        if not annotated:
            sev = "VIOLATION" if ctx["strict"] else None
            findings.append(Finding(
                "L5", path,
                sf.line(f.body_start + m.start()),
                f"函数 {f.name} 内寄存器直操未见 REG-DIRECT: 注释"
                "（须含 RM 章节号 §）", severity=sev))

    allowed_defined = ctx["external_defined_in_project"] | {f.name for f in sf.funcs}
    other_c_static = {
        name for name, owners in ctx["static_in_c_files"].items()
        if any(o != sf.path for o in owners) and name not in ctx["external_defined_in_project"]
    }
    sf_declared = ctx["file_declared"].get(sf.path, set())
    included_hdr_syms = set()
    visible_aliases = {}
    for hkey in reachable_headers(
            sf, ctx["header_inc_map"], ctx["header_by_key"],
            ctx["headers_by_basename"], ctx["search_roots"]):
        included_hdr_syms.update(ctx["header_symbols_by_path"].get(hkey, ()))
        visible_aliases.update(ctx["header_obj_aliases_by_path"].get(hkey, {}))
    visible_aliases.update(ctx["file_obj_aliases"].get(sf.path, {}))
    extra_declared = (included_hdr_syms | sf_declared) - ctx["unimpl_apis"] - other_c_static

    # L6：API 编造拦截（仅放行白名单、外部定义、本文件定义/原型/宏、以及按路径真实 #include 的头文件符号；检查宏替换体及对象式宏别名）
    if ctx["allowlist"] is not None:
        l6_allowed = (
            ctx["allowlist"]
            | allowed_defined
            | ctx["file_macros"].get(sf.path, set())
            | extra_declared
        )
        for m in IDENT_CALL_RE.finditer(code):
            name = m.group(1)
            is_alias = name in visible_aliases
            if not is_alias and not API_PREFIX_RE.match(name):
                continue
            if is_alias and not API_PREFIX_RE.match(name) and is_member_access(code, m.start()):
                continue
            if is_define_macro_name(code, m.start()):
                continue
            resolved = resolve_macro_alias(name, visible_aliases) if is_alias else name
            if not API_PREFIX_RE.match(resolved):
                continue
            if resolved in l6_allowed and not (is_alias and resolved in visible_aliases):
                continue
            paren = code.index("(", m.start())
            close = match_delim(code, paren, "(", ")")
            if close >= 0 and is_func_declaration(code, m.start(), close, sf.funcs):
                continue
            if resolved != name:
                msg = (f"{name}（宏展开为 {resolved}）不在工程 inc/*.h 声明名单内，"
                       "按无 API 处理（走寄存器直操并标注，或核对函数名）")
            else:
                msg = (f"{name} 不在工程 inc/*.h 声明名单内，按无 API 处理"
                       "（走寄存器直操并标注，或核对函数名）")
            findings.append(Finding("L6", path, sf.line(m.start()), msg))

    # L10：声明未实现符号拦截（排除外部链接实现、本文件 static 实现及原型声明；检查宏替换体及对象式宏别名）
    if ctx["unimpl_apis"]:
        for m in IDENT_CALL_RE.finditer(code):
            name = m.group(1)
            is_alias = name in visible_aliases
            if not is_alias and not SDK_PREFIX_RE.match(name):
                continue
            if is_alias and not SDK_PREFIX_RE.match(name) and is_member_access(code, m.start()):
                continue
            if is_define_macro_name(code, m.start()):
                continue
            resolved = resolve_macro_alias(name, visible_aliases) if is_alias else name
            if resolved not in ctx["unimpl_apis"] or resolved in allowed_defined:
                continue
            paren = code.index("(", m.start())
            close = match_delim(code, paren, "(", ")")
            if close >= 0 and is_func_declaration(code, m.start(), close, sf.funcs):
                continue
            if resolved != name:
                msg = f"{name}（宏展开为 {resolved}）仅在头文件声明而 lib/*.c 未实现，链接必报错（见 P-11）"
            else:
                msg = f"{name} 仅在头文件声明而 lib/*.c 未实现，链接必报错（见 P-11）"
            findings.append(Finding("L10", path, sf.line(m.start()), msg))

    # L11：STM32 符号污染（排除结构体成员访问 . / -> 及 struct/union 字段声明）
    struct_ranges = collect_struct_ranges(code)
    for m in STM32_POLLUTION_RE.finditer(code):
        if is_member_access(code, m.start()):
            continue
        if any(s < m.start() < e for s, e in struct_ranges):
            continue
        findings.append(Finding(
            "L11", path, sf.line(m.start()),
            f"检测到 STM32 风格符号 {m.group(0)}，请按 LH32M0G3XX LHL 头文件原型重写"))

    # L12：已知 SDK Bug（LHL_ADC_GetPending(..., ADC_IT_RDY)）
    for m in re.finditer(r"\bLHL_ADC_GetPending\s*\(", code):
        paren = code.index("(", m.start())
        close = match_delim(code, paren, "(", ")")
        args = code[paren + 1:close] if close > 0 else ""
        if re.search(r"\bADC_IT_RDY\b", args):
            findings.append(Finding(
                "L12", path, sf.line(m.start()),
                "LHL_ADC_GetPending(..., ADC_IT_RDY) 在库中恒返回 SET（lh32m0g3x_adc.c:211 缺陷，见 P-12），"
                "请改用 LHL_ADC_PollForConversion 或直读 ADC_STATUS_x"))

    # L14：IEXC 输出通道白名单（括号感知切参）及 LH32M0G314 无 AIN11 校验
    is_g314 = any("LH32M0G314" in (man.get("mcu") or "").upper()
                  for man in sf.manifests)
    for m in re.finditer(r"\bLHL_ADC_StartExcitationCurrent\s*\(", code):
        paren = code.index("(", m.start())
        close = match_delim(code, paren, "(", ")")
        if close < 0:
            continue
        args = split_c_args(code[paren + 1:close])
        if len(args) >= 3:
            ch_match = re.search(r"\b(EXC_CURRENT_AIN\d+)\b", args[2])
            if ch_match:
                ch_name = ch_match.group(1)
                if ch_name not in VALID_IEXC_CHANNELS:
                    findings.append(Finding(
                        "L14", path, sf.line(m.start()),
                        f"IEXC 通道 {ch_name} 不在头文件枚举白名单 "
                        "AIN2/3/4/5/7/8/10/11 内"))
                elif ch_name == "EXC_CURRENT_AIN11":
                    if is_g314:
                        findings.append(Finding(
                            "L14", path, sf.line(m.start()),
                            "LH32M0G314(QFN40) 无 AIN11 物理引脚引出，禁止使用 EXC_CURRENT_AIN11"))
                    else:
                        findings.append(Finding(
                            "L14", path, sf.line(m.start()),
                            "IEXC 使用 EXC_CURRENT_AIN11：按 Datasheet Pre.D，"
                            "QFN32(pin22) 与 QFN48(pin28) 均引出 AIN11，"
                            "仅 QFN40(LH32M0G314) 无 AIN11 引出；请核对目标封装",
                            severity="WARNING"))

    # L15：必查 LHL_StatusTypeDef 返回值入口拦截（裸调、(void)/(void)(...)、三元/取反/逗号裸丢弃、局部赋值未读及 (void)st）
    local_assign_re = re.compile(
        r"^(?:(?:const|volatile|static)\s+)*(?:[A-Za-z_][A-Za-z0-9_]*\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=(?!=)")
    for f in sf.funcs:
        for m in re.finditer(r"\b([A-Za-z_][A-Za-z0-9_]*)\s*\(", f.body):
            name = m.group(1)
            if name not in ctx["status_apis"]:
                continue
            paren = f.body.index("(", m.start())
            close = match_delim(f.body, paren, "(", ")")
            if close < 0:
                continue
            # 对称剥除仅包裹本调用的外层括号（如 (LHL_DAC_Init(0))）
            outer_start, outer_end = m.start(), close
            while True:
                left = outer_start - 1
                while left >= 0 and f.body[left] in " \t\r\n":
                    left -= 1
                right = outer_end + 1
                while right < len(f.body) and f.body[right] in " \t\r\n":
                    right += 1
                if left >= 0 and right < len(f.body) and f.body[left] == "(" and f.body[right] == ")":
                    # 排除控制关键词或函数调用的括号
                    before_left = f.body[:left].rstrip()
                    if re.search(r"[A-Za-z0-9_]$", before_left):
                        break
                    outer_start, outer_end = left, right
                else:
                    break

            enc_list = enclosing_parens(f.body, outer_start)

            def _paren_owner(p_idx):
                bm = re.search(r"([A-Za-z_][A-Za-z0-9_]*)\s*$", f.body[:p_idx])
                return bm.group(1) if bm else None

            # 规则 A：逗号运算符左操作数（含外层纯分组括号包裹后处于逗号左侧）必定丢弃
            comma_dropped = False
            after_outer = f.body[outer_end + 1:].lstrip()
            if after_outer.startswith(","):
                nearest_owner = _paren_owner(enc_list[0]) if enc_list else None
                if not (nearest_owner and nearest_owner not in KEYWORDS):
                    comma_dropped = True
            if not comma_dropped:
                for idx_e, enc in enumerate(enc_list):
                    if _paren_owner(enc) is not None:
                        continue
                    c_close = match_delim(f.body, enc, "(", ")")
                    if c_close < outer_end:
                        continue
                    if f.body[c_close + 1:].lstrip().startswith(","):
                        outer_owner = _paren_owner(enc_list[idx_e + 1]) if idx_e + 1 < len(enc_list) else None
                        if not (outer_owner and outer_owner not in KEYWORDS):
                            comma_dropped = True
                            break
            if comma_dropped:
                findings.append(Finding(
                    "L15", path, sf.line(f.body_start + m.start()),
                    f"必查返回值的 LHL_StatusTypeDef API {name} 返回值被逗号表达式丢弃"))
                continue

            # 规则 B：外层控制条件或上层函数实参消费
            consumed = False
            for enc in enc_list:
                owner = _paren_owner(enc)
                if owner in ("if", "while", "switch", "for"):
                    consumed = True
                    break
                if owner and owner not in KEYWORDS:
                    consumed = True
                    break
            if consumed:
                continue

            # 规则 C：完整语句级消费判定（以最外层纯分组括号为锚点，防止分组 ')' 截断 find_matching_semi）
            top_start = enc_list[-1] if enc_list else outer_start
            if enc_list:
                top_end = match_delim(f.body, enc_list[-1], "(", ")")
                if top_end < outer_end:
                    top_end = outer_end
            else:
                top_end = outer_end
            stmt_start = max(f.body.rfind(";", 0, top_start),
                             f.body.rfind("{", 0, top_start),
                             f.body.rfind("}", 0, top_start)) + 1
            semi_pos = find_matching_semi(f.body, top_end + 1)
            if semi_pos < 0:
                continue
            expr_start = stmt_start
            # 循环剥除语句前缀：else / do / case ...: / default: / label: / 无花括号 if/while/for(...)
            while expr_start < top_start:
                s = f.body[expr_start:semi_pos]
                ls = len(s) - len(s.lstrip())
                s_off = expr_start + ls
                rem = f.body[s_off:top_start]
                m_kw = re.match(r"^(?:else|do)\b\s*", rem)
                if m_kw:
                    expr_start = s_off + m_kw.end()
                    continue
                m_ctrl = re.match(r"^(?:if|while|for)\s*\(", rem)
                if m_ctrl:
                    cp_open = s_off + m_ctrl.end() - 1
                    cp_close = match_delim(f.body, cp_open, "(", ")")
                    if cp_close > 0 and cp_close < top_start:
                        expr_start = cp_close + 1
                        continue
                m_case = re.match(r"^(?:case\b[^?:;]*|default|[A-Za-z_][A-Za-z0-9_]*)\s*:\s*", rem)
                if m_case:
                    expr_start = s_off + m_case.end()
                    continue
                break

            expr = f.body[expr_start:semi_pos]
            if re.match(r"^\s*return\b", expr):
                continue

            # 迭代剥除外层冗余分组括号并沿顶层逗号分段下降，直至定位核心子表达式
            cur = expr
            c_start = outer_start - expr_start
            c_end = outer_end - expr_start
            while True:
                cur2, s2, e2, stripped = strip_wrapping_parens(cur, c_start, c_end)
                if stripped:
                    cur, c_start, c_end = cur2, s2, e2
                    continue
                spans = split_top_level_comma_spans(cur)
                if len(spans) > 1:
                    chosen = None
                    for s0, s1 in spans:
                        if s0 <= c_start < s1:
                            chosen = (s0, s1)
                            break
                    if chosen is not None:
                        s0, s1 = chosen
                        seg_raw = cur[s0:s1]
                        lpad = len(seg_raw) - len(seg_raw.lstrip())
                        cur = seg_raw.lstrip()
                        c_start -= s0 + lpad
                        c_end -= s0 + lpad
                        continue
                break

            lpad = len(cur) - len(cur.lstrip())
            cur = cur.lstrip()
            c_start -= lpad
            before_call = cur[:max(0, c_start)]

            # 顶层赋值消费判定（含 int st = (g(1), call) 与 (st = call)）
            if has_top_level_assign(cur, max(0, c_start)):
                m_var = local_assign_re.match(cur)
                if m_var:
                    var_name = m_var.group(1)
                    rest = f.body[semi_pos + 1:]
                    cleaned_rest = strip_void_casts(rest)
                    if not re.search(r"\b" + re.escape(var_name) + r"\b(?!\s*=(?!=))", cleaned_rest):
                        findings.append(Finding(
                            "L15", path, sf.line(f.body_start + m.start()),
                            f"必查返回值的 LHL_StatusTypeDef API {name} 返回值赋给 {var_name} 后未在函数内检查"))
                continue

            # 无赋值目标且未被控制条件/函数实参/return 消费：一律拦截
            if re.search(r"^\s*\(\s*void\s*\)", cur) or re.search(r"\(\s*void\s*\)\s*$", before_call):
                findings.append(Finding(
                    "L15", path, sf.line(f.body_start + m.start()),
                    f"必查返回值的 LHL_StatusTypeDef API {name} 禁止用 (void) 静默丢弃返回值"))
            else:
                findings.append(Finding(
                    "L15", path, sf.line(f.body_start + m.start()),
                    f"必查返回值的 LHL_StatusTypeDef API {name} 返回值未检查（覆盖裸调/三元/取反/逗号/括号表达式），请检查 != LHL_OK"))


def check_project(sources, ctx, findings):
    # R2：同一向量多份定义
    defs = {}
    for sf in sources:
        for f in sf.funcs:
            if is_isr_name(f.name):
                defs.setdefault(f.name, []).append((sf.path, f.line))
    for name, places in sorted(defs.items()):
        for path, line in places[1:]:
            findings.append(Finding(
                "R2", path, line,
                f"向量 {name} 多份定义（首份在 {places[0][0]}:"
                f"{places[0][1]}）"))

    # R11：printf 重定向（仅认非 static 函数体 fputc/__io_putchar/putchar，或按真实路径直接/间接 include 定义 LHL_UART_PRINTF 的 lh32m0xx_lhl.h）
    printf_sites = []
    has_ext_redirect = False
    has_static_fputc = False
    cfg_entry_keys = set()
    other_file_macro = False
    for sf in sources:
        m = re.search(r"\bprintf\s*\(", sf.code)
        if m:
            printf_sites.append((sf, sf.line(m.start())))
        for f in sf.funcs:
            if f.name in ("fputc", "__io_putchar", "putchar"):
                if f.is_static:
                    has_static_fputc = True
                else:
                    has_ext_redirect = True
        if re.search(r"(?m)^\s*#\s*define\s+LHL_UART_PRINTF\b", sf.code):
            if os.path.basename(sf.path).lower() == "lh32m0xx_lhl.h":
                cfg_entry_keys.add(os.path.normcase(os.path.realpath(sf.path)))
            else:
                other_file_macro = True

    if printf_sites and not has_ext_redirect:
        if cfg_entry_keys:
            for sf_p, pline in printf_sites:
                reached = reachable_headers(
                    sf_p, ctx["header_inc_map"], ctx["header_by_key"],
                    ctx["headers_by_basename"], ctx["search_roots"])
                if not (reached & cfg_entry_keys):
                    findings.append(Finding(
                        "R11", sf_p.path, pline,
                        "检测到 lh32m0xx_lhl.h 定义了 LHL_UART_PRINTF，但当前文件未按有效路径直接或间接 "
                        "#include \"lh32m0xx_lhl.h\"（若通过编译器 -D 注入请人工确认）"))
        else:
            p0, l0 = printf_sites[0][0].path, printf_sites[0][1]
            if other_file_macro:
                msg = ("用了 printf 且 LHL_UART_PRINTF 未定义在例程配置入口头 lh32m0xx_lhl.h 内："
                       "写在 .c 或其他无关头文件中无法控制独立编译单元 lh32m0g3x_lhl.c 的 fputc 开关")
            elif has_static_fputc:
                msg = ("用了 printf 但仅检测到 static fputc/__io_putchar/putchar（内部链接无法重定向标准库 printf），"
                       "请去掉 static 或在 lh32m0xx_lhl.h 中定义 LHL_UART_PRINTF")
            else:
                msg = ("用了 printf 但全工程未见非 static 的 fputc/__io_putchar/putchar 函数定义或 "
                       "lh32m0xx_lhl.h 中的 LHL_UART_PRINTF，确认 printf 落点与 MicroLIB")
            findings.append(Finding("R11", p0, l0, msg))

    # L13：跨文件 DAC_VOLTAGE_MODE 与 AIN9 硬件互斥（P-03）
    volt_at = None
    ain9_hits = []
    for sf in sources:
        if volt_at is None:
            mv = re.search(r"\bDAC_VOLTAGE_MODE\b", sf.code)
            if mv:
                volt_at = (sf.path, sf.line(mv.start()))
        ma = re.search(r"\bADC[01]_AIN[PM]_AIN9\b", sf.code)
        if ma:
            ain9_hits.append((sf.path, sf.line(ma.start()), "code"))
        else:
            for man in sf.manifests:
                for pin, pline in man["pins"]:
                    if pin == "AIN9":
                        ain9_hits.append((sf.path, pline, "manifest"))
                        break
    if volt_at:
        for apath, aline, kind in ain9_hits:
            same = (apath == volt_at[0])
            where = "同文件" if same else f"跨文件（DAC_VOLTAGE_MODE 在 {volt_at[0]}:{volt_at[1]}）"
            what = "AIN9 通道枚举" if kind == "code" else "MANIFEST pins 声明了 AIN9"
            findings.append(Finding(
                "L13", apath, aline,
                f"{where}存在 DAC_VOLTAGE_MODE 且 {what}（P-03 硬件互斥，QFN40 pin23 已作 FB）"))

    # R14 / R15：MANIFEST 跨文件冲突
    pin_owner, vec_owner = {}, {}
    for sf in sources:
        for man in sf.manifests:
            for pin, line in man["pins"]:
                if pin in pin_owner and pin_owner[pin][0] != sf.path:
                    findings.append(Finding(
                        "R14", sf.path, line,
                        f"MANIFEST 引脚 {pin} 与 {pin_owner[pin][0]}:"
                        f"{pin_owner[pin][1]} 冲突"))
                else:
                    pin_owner.setdefault(pin, (sf.path, line))
            for vec, line in man["vectors"]:
                if vec in vec_owner and vec_owner[vec][0] != sf.path:
                    findings.append(Finding(
                        "R15", sf.path, line,
                        f"MANIFEST 向量 {vec} 与 {vec_owner[vec][0]}:"
                        f"{vec_owner[vec][1]} 重复"))
                else:
                    vec_owner.setdefault(vec, (sf.path, line))

    # L4：IEXC 与 DAC 电流模式共现（跨文件）；L14：EXC_CURRENT_AIN10 与 DAC FILTER/HART 互斥（跨文件）
    iexc_at = dac_at = filter_on_at = None
    ain10_iexc_at = None
    for sf in sources:
        m = re.search(r"\bLHL_ADC_StartExcitationCurrent\s*\(", sf.code)
        if m and iexc_at is None:
            iexc_at = (sf.path, sf.line(m.start()))
        m_dac = re.search(r"\bDAC_CURRENT_MODE\b", sf.code)
        if m_dac and dac_at is None:
            dac_at = (sf.path, sf.line(m_dac.start()))
        m_flt = re.search(r"(?:\.|->)\s*Filter\s*=\s*ENABLE\b|DAC_CTRL_DAC_FILTER_EN_Pos", sf.code)
        if m_flt and filter_on_at is None:
            filter_on_at = (sf.path, sf.line(m_flt.start()))
        for mi in re.finditer(r"\bLHL_ADC_StartExcitationCurrent\s*\(", sf.code):
            paren = sf.code.index("(", mi.start())
            close = match_delim(sf.code, paren, "(", ")")
            if close > 0:
                args = split_c_args(sf.code[paren + 1:close])
                if len(args) >= 3 and re.search(r"\bEXC_CURRENT_AIN10\b", args[2]):
                    ain10_iexc_at = (sf.path, sf.line(mi.start()))
    if iexc_at and dac_at:
        findings.append(Finding(
            "L4", iexc_at[0], iexc_at[1],
            "IEXC 激励与 DAC 电流模式共现：申报回流分离——IEXC 回流片外"
            "经负载回 AGND，DAC 环路回流走 Loop-/LOOPN，不可混接"))
    if ain10_iexc_at and (dac_at or filter_on_at):
        findings.append(Finding(
            "L14", ain10_iexc_at[0], ain10_iexc_at[1],
            "EXC_CURRENT_AIN10 与 DAC FILTER/HART 复用互斥（RM PreB §13.3.1/§13.3.2 图 26/27）"))


# ---------------------------------------------------------------- 主入口
def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except (OSError, ValueError, AttributeError):
                pass

    ap = argparse.ArgumentParser(
        description="LH32M0G3XX 跨平台纪律 validator（纯标准库 Python 3）")
    ap.add_argument("--version", action="version",
                    version=f"lh32m0g3xx-validator {VERSION}")
    ap.add_argument("paths", nargs="+", help="源文件或工程目录（可多个）")
    ap.add_argument("--startup", help="startup_lh32m0g3x.s 路径"
                    "（未指定时自动搜索，依工程文件自动区分 KEIL/IAR）")
    ap.add_argument("--inc", help="工程 Drivers/LHL/LH32M0G3x/inc 目录"
                    "（L6 白名单来源，R10/L10 取其同级 ../lib；未指定时自动搜索）")
    ap.add_argument("--strict", action="store_true",
                    help="纪律档：L5 升 VIOLATION，并启用 R17 MANIFEST 必填与一致性检查")
    ap.add_argument("--format", choices=("text", "json"), default="text")
    args = ap.parse_args(argv)

    if args.startup and not os.path.isfile(args.startup):
        print(f"错误：--startup 文件不存在：{args.startup}", file=sys.stderr)
        return 2
    if args.inc and not os.path.isdir(args.inc):
        print(f"错误：--inc 目录不存在：{args.inc}", file=sys.stderr)
        return 2

    findings = []
    files = collect_files(args.paths, findings)
    if not files and not any(f.rule == "R99" for f in findings):
        findings.append(Finding(
            "R99", args.paths[0], 0,
            "未扫描到任何 .c/.h 源文件（空目录或目录被 SKIP_DIRS 跳过），拒绝空跑假绿"))
    sources = []
    for path in files:
        try:
            sources.append(SourceFile(path))
        except OSError as exc:
            findings.append(Finding("R99", path, 0, f"不可读：{exc}"))

    notes = []
    toolchain_info = detect_toolchain_files(args.paths)
    has_ewp, has_uvprojx = toolchain_info
    startup = args.startup or find_startup(args.paths, toolchain_info=toolchain_info)
    if not args.startup and has_ewp and has_uvprojx:
        notes.append("同时检测到 .uvprojx 与 .ewp，默认优先 KEIL 启动文件；"
                     "若当前以 IAR 构建请用 --startup 显式指定")
    vectors = None
    qspi_name = None
    if startup:
        try:
            vec_list = parse_startup(startup)
        except OSError as exc:
            print(f"错误：startup 不可读：{exc}", file=sys.stderr)
            return 2
        vectors = set(vec_list)
        for cand in ("QSPI_IRQHandlern", "QSPI_IRQHandler"):
            if cand in vectors:
                qspi_name = cand
        notes.append(f"startup: {startup}（向量 {len(vec_list)} 个，"
                     f"QSPI 拼写 {qspi_name or '未见'}）")
    else:
        notes.append("未找到 startup_lh32m0g3x.s：R1/L8 未执行"
                     "（可用 --startup 指定）")

    inc_dir = args.inc or find_inc_dir(args.paths)
    allowlist = None
    status_apis = set(MUST_CHECK_STATUS_APIS) - L15_EXEMPT_APIS
    if inc_dir:
        allowlist = build_api_allowlist(inc_dir, notes)
        dyn_status = build_status_apis(inc_dir, notes)
        status_apis = (status_apis | dyn_status) - L15_EXEMPT_APIS
        notes.append(f"L6 白名单: {inc_dir}（运行时解析出 "
                     f"{len(allowlist)} 个声明名）")
        notes.append(f"L15 Status API: 合并解析出 {len(status_apis)} 个"
                     f"（豁免 {', '.join(sorted(L15_EXEMPT_APIS))}）")
    else:
        notes.append("未找到工程 inc 目录：L6 未执行（可用 --inc 指定 "
                     "Drivers/LHL/LH32M0G3x/inc），L15 使用内置名单")

    lib_dir = (os.path.join(os.path.dirname(os.path.abspath(inc_dir)),
                            "lib") if inc_dir else None)
    clock_exempt_inits = set()
    unimpl_apis = set()
    l10_executed = False
    if lib_dir and os.path.isdir(lib_dir):
        clock_exempt_inits = build_clock_exempt_inits(lib_dir, notes)
        unimpl_apis = build_unimpl_apis(inc_dir, lib_dir, notes)
        l10_executed = True
        notes.append(f"R10 库内豁免: {lib_dir}（解析出 "
                     f"{len(clock_exempt_inits)} 个 Init 自开时钟豁免）")
        notes.append(f"L10 UNIMPL: 对比 inc/lib 解析出 "
                     f"{len(unimpl_apis)} 个声明未实现符号")
    else:
        lib_dir = None
        notes.append("未找到工程 lib 目录（inc 同级 ../lib）：R10 未做"
                     "库内豁免且 L10 未执行")

    globals_all = {}
    for sf in sources:
        for name, info in sf.globals.items():
            prev = globals_all.get(name)
            if prev is None:
                globals_all[name] = dict(info)
            else:
                prev["volatile"] = prev["volatile"] or info["volatile"]
                prev["const"] = prev["const"] and info["const"]

    filter_en_re = re.compile(
        r"(?:\.|->)\s*Filter\s*=\s*(?:\(\s*[A-Za-z_][A-Za-z0-9_\s\*]*\)\s*)?ENABLE\b|DAC_CTRL_DAC_FILTER_EN_Pos")
    external_defined_in_project = set()
    static_in_c_files = {}
    file_declared = {}
    file_macros = {}
    search_roots = []
    seen_roots = set()
    for p in args.paths:
        if os.path.isdir(p):
            rp = os.path.realpath(p)
            rk = os.path.normcase(rp)
            if rk not in seen_roots:
                seen_roots.add(rk)
                search_roots.append(rp)
    header_by_key = {}
    headers_by_basename = {}
    for sf in sources:
        if sf.path.lower().endswith(".h"):
            rk = os.path.normcase(os.path.realpath(sf.path))
            header_by_key[rk] = rk
            bn = os.path.basename(sf.path).lower()
            headers_by_basename.setdefault(bn, []).append(rk)
    header_inc_map = {}
    header_symbols_by_path = {}
    header_obj_aliases_by_path = {}
    file_obj_aliases = {}
    filter_en_funcs = {}
    for sf in sources:
        is_hdr = sf.path.lower().endswith(".h")
        obj_aliases = extract_obj_macro_aliases(sf.code)
        file_obj_aliases[sf.path] = obj_aliases
        if is_hdr:
            rk = os.path.normcase(os.path.realpath(sf.path))
            resolved_deps = set()
            for spec in sf.include_specs:
                dep = resolve_include_path(sf.path, spec, header_by_key, headers_by_basename, search_roots)
                if dep is not None:
                    resolved_deps.add(dep)
            header_inc_map.setdefault(rk, set()).update(resolved_deps)
            hdr_syms = header_symbols_by_path.setdefault(rk, set())
            header_obj_aliases_by_path[rk] = obj_aliases
        else:
            hdr_syms = None
        f_decls = set()
        f_macros = set()
        for f in sf.funcs:
            if is_hdr:
                hdr_syms.add(f.name)
            elif not f.is_static:
                external_defined_in_project.add(f.name)
            else:
                static_in_c_files.setdefault(f.name, set()).add(sf.path)
            if filter_en_re.search(f.body):
                filter_en_funcs[f.name] = f.body
        for mm in re.finditer(r"(?m)^\s*#\s*define\s+((?:LHL|MACL|MIO)_[A-Za-z0-9_]+)", sf.code):
            f_macros.add(mm.group(1))
            if hdr_syms is not None:
                hdr_syms.add(mm.group(1))
        for ma in API_CALL_RE.finditer(sf.code):
            if is_define_macro_name(sf.code, ma.start()):
                continue
            paren = sf.code.index("(", ma.start())
            close = match_delim(sf.code, paren, "(", ")")
            if close >= 0 and is_func_declaration(sf.code, ma.start(), close, sf.funcs):
                f_decls.add(ma.group(1))
                if hdr_syms is not None:
                    hdr_syms.add(ma.group(1))
        file_declared[sf.path] = f_decls
        file_macros[sf.path] = f_macros

    ctx = {"vectors": vectors, "qspi_name": qspi_name,
           "allowlist": allowlist, "unimpl_apis": unimpl_apis,
           "status_apis": status_apis,
           "globals": globals_all,
           "external_defined_in_project": external_defined_in_project,
           "static_in_c_files": static_in_c_files,
           "search_roots": search_roots,
           "header_by_key": header_by_key,
           "headers_by_basename": headers_by_basename,
           "header_inc_map": header_inc_map,
           "header_symbols_by_path": header_symbols_by_path,
           "header_obj_aliases_by_path": header_obj_aliases_by_path,
           "file_obj_aliases": file_obj_aliases,
           "file_declared": file_declared,
           "file_macros": file_macros,
           "filter_en_funcs": filter_en_funcs,
           "clock_exempt_inits": clock_exempt_inits,
           "strict": args.strict}
    for sf in sources:
        check_file(sf, ctx, findings)
    check_project(sources, ctx, findings)

    findings.sort(key=lambda f: (f.path, f.line, f.rule))
    n_viol = sum(1 for f in findings if f.severity == "VIOLATION")
    n_warn = sum(1 for f in findings if f.severity == "WARNING")

    if args.format == "json":
        print(json.dumps({
            "version": VERSION,
            "notes": notes,
            "startup": startup,
            "inc_dir": inc_dir,
            "l6_executed": allowlist is not None,
            "l10_executed": l10_executed,
            "lib_dir": lib_dir,
            "r10_exempt_inits": sorted(clock_exempt_inits),
            "l15_status_apis_count": len(status_apis),
            "l15_exempt_apis": sorted(L15_EXEMPT_APIS),
            "unimpl_apis": sorted(unimpl_apis),
            "files_scanned": [sf.path for sf in sources],
            "findings": [f.as_dict() for f in findings],
            "summary": {"violations": n_viol, "warnings": n_warn},
        }, ensure_ascii=False, indent=2))
    else:
        print("=== LH32M0G3XX validator ===")
        for note in notes:
            print(f"注：{note}")
        print(f"扫描 {len(sources)} 个源文件（跳过 Drivers/Device/CMSIS）；"
              f"VIOLATION {n_viol}，WARNING {n_warn}")
        for f in findings:
            loc = f"{f.path}:{f.line}" if f.line else f.path
            print(f"[{f.severity}] {f.rule} {loc}: {f.message}")
    return 1 if n_viol else 0


if __name__ == "__main__":
    sys.exit(main())
