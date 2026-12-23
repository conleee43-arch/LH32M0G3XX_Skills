#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""LH32M0G3XX 轻检查脚本：只查 10 条规则的正常写法，纯标准库。

用法:
    python -B check_lh32.py [--inc DIR] [--lib DIR] <文件或目录...>
    --inc  工程 Drivers/LHL/LH32M0G3x/inc 目录（编造/未实现/裸调三条靠它）
    --lib  工程 Drivers/LHL/LH32M0G3x/lib 目录（未实现判定靠它，可选）
输出: 文件:行号 [规则] 说明；退出码 0=干净 1=有违规 2=用法错误。
扫目录时递归 .c/.h，跳过 Drivers/、Device/、KEIL/（库与工程文件不查）。

规则表（只此一处维护）:
    L6   编造 API：LHL_/MACL_/MIO_ 调用名不在 inc 声明名单、也不是本工程定义
    L10  未实现 API：inc 已声明但 lib 无实现（声明未实现 14 符号，调用即链接报错）
    L1   IWDG：有 main() 但 main 前段未见 LHL_IWDG_Stop/Start（上电约 20s 复位）
    L2   DAC 电流模式未开 Filter：赋值 DAC_CURRENT_MODE 的文件内无 Filter = ENABLE
    R13  引脚越界：P0.8+/P1.8+/P2.5+ 或 GPIO_PIN_8+（单端口 8 脚，8+ 移位 UB）
    R16  文件带 UTF-8 BOM
    L11  STM32 污染：HAL_* 或 GPIOA-G
    L13  FB/AIN9 互斥：DAC_VOLTAGE_MODE 与 AIN9 同文件共现
    R5   ISR 内阻塞：*_IRQHandler 函数体内 LHL_Delay* 或 printf 族
    R8   动态内存：malloc/calloc/realloc/free
    L15  返回值裸调：语句级裸调返 LHL_StatusTypeDef 的入口（豁免 IWDG_Stop/Start）

盲区（申报，不追形态）: 宏别名/括号/逗号等变体写法、向量表与 startup 一致性、
跨文件引脚/向量冲突、文件头内容语义、参数数值与时序、接线、RM 章节出处。
无 --inc 时 L6/L10/L15 跳过并打印申报；无 --lib 时 L10 跳过并打印申报。
"""
import argparse
import pathlib
import re
import sys

SKIP_DIRS = {"Drivers", "Device", "KEIL", ".git"}
CALL_RE = re.compile(r"\b((?:LHL|MACL|MIO)_\w+)\s*\(")
DEF_RE = re.compile(r"(?m)^[ \t]*(?:static\s+|inline\s+|__STATIC_INLINE\s+)*"
                    r"[\w][\w \t\*]*?\b((?:LHL|MACL|MIO)_\w+)\s*\([^;{}]*\)\s*\{")
PROTO_RE = re.compile(r"\b((?:LHL|MACL|MIO)_\w+)\s*\([^;{}]*\)\s*;")
MACRO_RE = re.compile(r"(?m)^[ \t]*#[ \t]*define[ \t]+((?:LHL|MACL|MIO)_\w+)")
STATUS_RE = re.compile(r"\bLHL_StatusTypeDef\s*\*?\s*((?:LHL|MACL|MIO)_\w+)\s*\(")
EXEMPT_BARE = {"LHL_IWDG_Stop", "LHL_IWDG_Start"}


def strip_comments_strings(text):
    """去掉注释与字符串/字符字面量，保留换行以便行号对齐。"""
    out, i, n = [], 0, len(text)
    while i < n:
        if text.startswith("//", i):
            j = text.find("\n", i)
            j = n if j < 0 else j
            out.append(" " * (j - i)); i = j
        elif text.startswith("/*", i):
            j = text.find("*/", i)
            j = n if j < 0 else j + 2
            out.append("".join(c if c == "\n" else " " for c in text[i:j])); i = j
        elif text[i] in "\"'":
            q, j = text[i], i + 1
            while j < n and text[j] != q:
                j += 2 if text[j] == "\\" else 1
            j = min(j + 1, n)
            out.append("".join(c if c == "\n" else " " for c in text[i:j])); i = j
        else:
            out.append(text[i]); i += 1
    return "".join(out)


def read_text(path):
    return path.read_bytes().decode("utf-8", errors="replace")


def collect_files(paths):
    files = []
    for p in paths:
        p = pathlib.Path(p)
        if p.is_file():
            files.append(p)
        elif p.is_dir():
            for f in sorted(p.rglob("*")):
                if f.suffix in (".c", ".h") and not (set(f.parts) & SKIP_DIRS):
                    files.append(f)
        else:
            print(f"用法错误: 路径不存在: {p}", file=sys.stderr)
            sys.exit(2)
    if not files:
        print("用法错误: 未找到 .c/.h 文件", file=sys.stderr)
        sys.exit(2)
    return files


def load_library(inc_dir, lib_dir):
    """从工程 inc/lib 提取声明名单、未实现名单、返 Status 名单。"""
    declared, status_fns, implemented = set(), set(), set()
    if inc_dir:
        for h in sorted(pathlib.Path(inc_dir).glob("*.h")):
            code = strip_comments_strings(read_text(h))
            declared |= {m.group(1) for m in CALL_RE.finditer(code)}
            declared |= {m.group(1) for m in MACRO_RE.finditer(code)}
            status_fns |= {m.group(1) for m in STATUS_RE.finditer(code)}
            implemented |= {m.group(1) for m in DEF_RE.finditer(code)}  # static inline
            implemented |= {m.group(1) for m in MACRO_RE.finditer(code)}  # 宏即实现
    unimplemented = set()
    if inc_dir and lib_dir:
        for c in sorted(pathlib.Path(lib_dir).glob("*.c")):
            code = strip_comments_strings(read_text(c))
            implemented |= {m.group(1) for m in DEF_RE.finditer(code)}
        unimplemented = {n for n in declared - implemented
                         if not n.endswith(("_IRQHandler", "_IRQHandlern"))}
    return declared, status_fns, unimplemented


def line_of(text, pos):
    return text.count("\n", 0, pos) + 1


def check_file(path, declared, status_fns, unimplemented, local_defs):
    """返回 [(行号, 规则, 说明)]。local_defs 为全工程自有定义/原型/宏名。"""
    hits = []
    raw = path.read_bytes()
    if raw.startswith(b"\xef\xbb\xbf"):
        hits.append((1, "R16", "文件带 UTF-8 BOM，须存为 UTF-8 无 BOM"))
    text = raw.decode("utf-8", errors="replace")
    code = strip_comments_strings(text)
    lines = code.splitlines()

    # R13 引脚越界（文件头 pins: 行也在注释里，故查原文）
    for m in re.finditer(r"\bP([012])\.(\d+)\b|\bGPIO_PIN_(\d+)\b", text):
        if m.group(3) is not None:
            bad = int(m.group(3)) > 7
        else:
            bad = int(m.group(2)) > (4 if m.group(1) == "2" else 7)
        if bad:
            hits.append((line_of(text, m.start()), "R13",
                         f"引脚越界 {m.group(0)}（单端口仅 P0.0-7/P1.0-7/P2.0-4）"))

    # L6 编造 / L10 未实现（成员访问与定义处不算调用）
    if declared:
        for m in CALL_RE.finditer(code):
            name = m.group(1)
            before = code[max(0, m.start() - 2):m.start()]
            if before.endswith((".", "->")) or name in local_defs:
                continue
            # 定义/原型行本身：名字后括号闭合跟 { 或 ; 且行首是类型词时跳过，
            # 简化判定：该行同时被 DEF_RE/PROTO_RE 命中则跳过
            ln = line_of(code, m.start())
            line = lines[ln - 1] if ln <= len(lines) else ""
            if re.match(r"\s*(static\s+|inline\s+)?[\w][\w \t\*]*\b" + name + r"\s*\(", line) \
                    and ("{" in line or line.rstrip().endswith(";")) \
                    and "=" not in line.split(name)[0]:
                continue
            if name not in declared:
                hits.append((ln, "L6", f"调用名 {name} 不在工程 inc 声明名单（疑似编造 API）"))
            elif name in unimplemented:
                hits.append((ln, "L10", f"{name} 头文件已声明但 lib 无实现，调用即链接报错"))

    # L1 IWDG
    m = re.search(r"\bmain\s*\([^)]*\)\s*\{", code)
    if m:
        head = code[m.end():]
        head = "\n".join(head.splitlines()[:40])
        if not re.search(r"\bLHL_IWDG_(Stop|Start)\s*\(", head):
            hits.append((line_of(code, m.start()), "L1",
                         "main 前段未见 LHL_IWDG_Stop/Start，上电约 20s 将复位（RM §17.3.1）"))

    # L2 电流模式 Filter
    m = re.search(r"=\s*\(?\s*DAC_CURRENT_MODE\b", code)
    if m and not re.search(r"\.Filter\s*=\s*\(?\s*ENABLE\b|DAC_FILTER_EN", code):
        hits.append((line_of(code, m.start()), "L2",
                     "DAC_CURRENT_MODE 文件内未见 Filter = ENABLE（HART 通路必需，RM §13.3.2）"))

    # L11 STM32 污染
    for m in re.finditer(r"\b(HAL_\w+|GPIO[A-G])\b", code):
        hits.append((line_of(code, m.start()), "L11",
                     f"STM32 风格符号 {m.group(1)}，本芯片无此 API/端口"))

    # L13 FB/AIN9 互斥
    if re.search(r"\bDAC_VOLTAGE_MODE\b", code):
        m = re.search(r"\b\w*AIN9\w*\b", code)
        if m:
            hits.append((line_of(code, m.start()), "L13",
                         "DAC_VOLTAGE_MODE 与 AIN9 共现：电压模式 FB 须短接 DAC 输出，AIN9 不可作 ADC 输入"))

    # R5 ISR 内阻塞
    for m in re.finditer(r"\b(\w+_IRQHandlern?)\s*\([^)]*\)\s*\{", code):
        depth, i = 1, m.end()
        while i < len(code) and depth:
            depth += {"{": 1, "}": -1}.get(code[i], 0)
            i += 1
        body = code[m.end():i]
        for b in re.finditer(r"\b(LHL_Delay\w*|printf|fprintf|sprintf|puts)\s*\(", body):
            hits.append((line_of(code, m.end() + b.start()), "R5",
                         f"ISR {m.group(1)} 内调用 {b.group(1)}（阻塞/延时/打印）"))

    # R8 动态内存
    for m in re.finditer(r"\b(malloc|calloc|realloc|free)\s*\(", code):
        hits.append((line_of(code, m.start()), "R8", f"禁用动态内存 {m.group(1)}"))

    # L15 返回值裸调（语句级：行首即调用，或 (void) 强转丢弃）
    if status_fns:
        for seg in re.finditer(r"[^;{}]+", code):
            m = re.match(r"\s*(?:\(void\)\s*)?((?:LHL|MACL|MIO)_\w+)\s*\(", seg.group(0))
            if m and m.group(1) in status_fns and m.group(1) not in EXEMPT_BARE:
                hits.append((line_of(code, seg.start() + m.start(1)), "L15",
                             f"{m.group(1)} 返回 LHL_StatusTypeDef 被裸调丢弃，须检查返回值"))
    return hits


def main(argv=None):
    ap = argparse.ArgumentParser(description="LH32M0G3XX 轻检查（10 条正常形态规则）")
    ap.add_argument("--inc", help="工程 Drivers/LHL/LH32M0G3x/inc 目录")
    ap.add_argument("--lib", help="工程 Drivers/LHL/LH32M0G3x/lib 目录")
    ap.add_argument("paths", nargs="+", help="文件或目录")
    args = ap.parse_args(argv)
    for d in (args.inc, args.lib):
        if d and not pathlib.Path(d).is_dir():
            print(f"用法错误: 目录不存在: {d}", file=sys.stderr)
            return 2
    if not args.inc:
        print("申报: 未给 --inc，L6/L10/L15 跳过（编造/未实现/裸调未查）")
    elif not args.lib:
        print("申报: 未给 --lib，L10 跳过（未实现 API 未查）")

    files = collect_files(args.paths)
    declared, status_fns, unimplemented = load_library(args.inc, args.lib)

    # 全工程自有定义/原型/宏（应用层函数不算编造）
    local_defs = set()
    for f in files:
        code = strip_comments_strings(read_text(f))
        local_defs |= {m.group(1) for m in DEF_RE.finditer(code)}
        local_defs |= {m.group(1) for m in MACRO_RE.finditer(code)}
        if f.suffix == ".h":  # 原型只认头文件，.c 里的裸调语句不是原型
            local_defs |= {m.group(1) for m in PROTO_RE.finditer(code)}

    total = 0
    for f in files:
        for ln, rule, msg in sorted(check_file(f, declared, status_fns,
                                               unimplemented, local_defs)):
            print(f"{f}:{ln} [{rule}] {msg}")
            total += 1
    print(f"共扫 {len(files)} 个文件，违规 {total} 条")
    return 1 if total else 0


if __name__ == "__main__":
    sys.exit(main())
