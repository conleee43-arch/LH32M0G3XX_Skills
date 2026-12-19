#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""规则级单测：覆盖 31 条规则、运行时夹具逻辑、IAR 自动识别、跨文件修复与 CLI 退出码。

用法：python -B scripts/tests/run_rule_tests.py
退出码 0=全绿，1=有失败。
"""
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
VALIDATOR = os.path.join(HERE, "..", "validate_lh32.py")
STARTUP = os.path.join(HERE, "fixtures", "startup_lh32m0g3x.s")
INC = os.path.join(HERE, "fixtures", "inc")
INC_WITH_LIB = os.path.join(HERE, "fixtures", "with_lib", "inc")
SNIP = os.path.join(HERE, "rule_snippets")

# 规则 -> 触发文件（相对 rule_snippets/）；R99 用不存在的路径；R16/R17/L10/L15 走专项夹具
CASES = {
    "R1": ["R1.c"], "R2": ["R2_a.c", "R2_b.c"], "R3": ["R3.c"],
    "R5": ["R5.c"], "R6": ["R6.c"], "R7": ["R7.c"], "R8": ["R8.c"],
    "R9": ["R9.c"], "R10": ["R10.c"], "R11": ["R11.c"], "R13": ["R13.c"],
    "R14": ["R14_a.c", "R14_b.c"], "R15": ["R15_a.c", "R15_b.c"],
    "R99": ["__nonexistent__.c"],
    "L1": ["L1.c"], "L2": ["L2.c"], "L3": ["L3.c"], "L4": ["L4.c"],
    "L5": ["L5.c"], "L6": ["L6.c"], "L7": ["L7.c"], "L8": ["L8.c"],
    "L9": ["L9.c"], "L11": ["L11.c"], "L12": ["L12.c"],
    "L13": ["L13.c"], "L14": ["L14.c"],
}

COMPLIANT_EXPECTED_WARNINGS = []

# 附加用例：(名称, snippet 文件, inc 夹具, 须命中规则集, 不得命中规则集)
EXTRA_CASES = [
    ("R10-exempt-lib", ["R10.c"], INC_WITH_LIB, set(), {"R10"}),
    ("R10-commented-clock", ["R10_noexempt.c"], INC_WITH_LIB, {"R10"}, set()),
    ("L7-current-mode", ["L7_current.c"], INC, set(), {"L7"}),
    ("L7-setrange", ["L7_setrange.c"], INC, {"L7"}, set()),
    ("L10-unimpl", ["L10.c"], INC_WITH_LIB, {"L10"}, set()),
    ("R7-lsr", ["R7_lsr.c"], INC, {"R7"}, set()),
    ("L2-func-scope", ["L2_multi_fn.c"], INC, {"L2"}, set()),
]


def run_validator(paths, extra=(), inc=INC, use_default_startup=True, env=None):
    cmd = [sys.executable, "-B", VALIDATOR]
    if use_default_startup:
        cmd.extend(["--startup", STARTUP])
    if inc is not None:
        cmd.extend(["--inc", inc])
    cmd.extend(["--format", "json", *extra, *paths])
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", env=env)
    try:
        report = json.loads(proc.stdout)
    except json.JSONDecodeError:
        return proc.returncode, None, proc.stdout + proc.stderr
    return proc.returncode, report, proc.stderr


def main():
    failures = []
    extra_checks = 0

    for rule, files in sorted(CASES.items()):
        paths = [os.path.join(SNIP, f) for f in files]
        rc, report, err = run_validator(paths)
        if report is None:
            failures.append(f"{rule}: validator 输出非 JSON (rc={rc}) {err}")
            print(f"FAIL {rule}: 输出非 JSON")
            continue
        hit = {f["rule"] for f in report["findings"]}
        if rule in hit:
            print(f"PASS {rule}: 命中 {sorted(hit)}")
        else:
            failures.append(f"{rule}: 未命中，实际 {sorted(hit)}")
            print(f"FAIL {rule}: 未命中，实际 {sorted(hit)}")

    for name, files, inc, must_hit, must_not in EXTRA_CASES:
        paths = [os.path.join(SNIP, f) for f in files]
        rc, report, err = run_validator(paths, inc=inc)
        if report is None:
            failures.append(f"{name}: 输出非 JSON (rc={rc}) {err}")
            print(f"FAIL {name}: 输出非 JSON")
            continue
        hit = {f["rule"] for f in report["findings"]}
        ok = must_hit <= hit and not (must_not & hit)
        if name == "R10-exempt-lib":
            exempt = set(report.get("r10_exempt_inits", []))
            ok = ok and "LHL_GPIO_Init" in exempt and "LHL_UART_Init" not in exempt
        elif name == "L10-unimpl":
            unimpl = set(report.get("unimpl_apis", []))
            ok = ok and report.get("l10_executed") is True and "LHL_UART_FlushData" in unimpl
        if ok:
            print(f"PASS {name}: 命中 {sorted(hit)}")
        else:
            failures.append(f"{name}: 实际 {sorted(hit)}，须含 {sorted(must_hit)}、须无 {sorted(must_not)}")
            print(f"FAIL {name}: 实际 {sorted(hit)}")

    # R16：UTF-8 BOM 检测（临时目录构造，不留脏文件）
    extra_checks += 1
    with tempfile.TemporaryDirectory() as td:
        bom_c = os.path.join(td, "bom.c")
        with open(bom_c, "wb") as fh:
            fh.write(b"\xef\xbb\xbfint main(void) { LHL_IWDG_Stop(); return 0; }\n")
        rc, report, err = run_validator([bom_c])
        if report is not None and rc == 1 and any(f["rule"] == "R16" for f in report["findings"]):
            print("PASS R16-bom: 命中 R16 且退出码 1")
        else:
            failures.append(f"R16-bom: rc={rc} err={err}")
            print("FAIL R16-bom")

    # R11：.c 文件内 #define LHL_UART_PRINTF 假修复必须仍报 R11
    extra_checks += 1
    with tempfile.TemporaryDirectory() as td:
        c_file = os.path.join(td, "main.c")
        with open(c_file, "w", encoding="utf-8") as fh:
            fh.write(
                "#define LHL_UART_PRINTF pUART0\n"
                "int main(void) { LHL_IWDG_Stop(); printf(\"hi\\n\"); while (1) {} }\n"
            )
        rc, report, err = run_validator([c_file])
        r11 = [f for f in (report or {}).get("findings", []) if f["rule"] == "R11"]
        if report is not None and r11 and "lh32m0xx_lhl.h" in r11[0]["message"]:
            print("PASS R11-dot-c-fake-fix: .c 内定义宏仍命中 R11")
        else:
            failures.append(f"R11-dot-c-fake-fix: rc={rc} findings={report and report.get('findings')}")
            print("FAIL R11-dot-c-fake-fix")

    # R13：pinpos>=8（P0.8/P2.5/GPIO_PIN_8）必须命中 R13 防移位 UB
    extra_checks += 1
    with tempfile.TemporaryDirectory() as td:
        c_file = os.path.join(td, "ub.c")
        with open(c_file, "w", encoding="utf-8") as fh:
            fh.write("/* P0.8 and P2.5 */\nvoid f(void) { unsigned int p = GPIO_PIN_8; (void)p; }\n")
        rc, report, err = run_validator([c_file])
        r13 = [f for f in (report or {}).get("findings", []) if f["rule"] == "R13"]
        if report is not None and rc == 1 and len(r13) >= 3:
            print(f"PASS R13-pin8-ub: 命中 {len(r13)} 条 R13")
        else:
            failures.append(f"R13-pin8-ub: rc={rc} r13={r13}")
            print("FAIL R13-pin8-ub")

    # R17：--strict 下缺 MANIFEST 命中 R17；非 --strict 不报
    extra_checks += 1
    with tempfile.TemporaryDirectory() as td:
        c_file = os.path.join(td, "noman.c")
        with open(c_file, "w", encoding="utf-8") as fh:
            fh.write("int main(void) { LHL_IWDG_Stop(); while (1) {} }\n")
        rc_s, rep_s, _ = run_validator([c_file], extra=("--strict",))
        rc_n, rep_n, _ = run_validator([c_file])
        hit_s = {f["rule"] for f in (rep_s or {}).get("findings", [])}
        hit_n = {f["rule"] for f in (rep_n or {}).get("findings", [])}
        if rc_s == 1 and "R17" in hit_s and "R17" not in hit_n:
            print("PASS R17-missing-manifest: --strict 拦截且普通模式不报")
        else:
            failures.append(f"R17-missing-manifest: strict={hit_s} normal={hit_n} rc_s={rc_s}")
            print("FAIL R17-missing-manifest")

    # R17：track: lhl-api 与非空 regdirect 冲突命中 R17
    extra_checks += 1
    with tempfile.TemporaryDirectory() as td:
        c_file = os.path.join(td, "conflict.c")
        with open(c_file, "w", encoding="utf-8") as fh:
            fh.write(
                "/* === LH32 MANIFEST ===\n"
                "module: test\n"
                "track: lhl-api\n"
                "mcu: LH32M0G314\n"
                "manual: RM PreB §13.4\n"
                "pins: (none)\n"
                "vectors: (none)\n"
                "regdirect: DAC CLAMPH (§13.4)\n"
                "=== END MANIFEST === */\n"
                "void helper(void) {}\n"
            )
        rc, rep, _ = run_validator([c_file], extra=("--strict",))
        hit = {f["rule"] for f in (rep or {}).get("findings", [])}
        if rc == 1 and "R17" in hit:
            print("PASS R17-track-conflict: track 与 regdirect 冲突命中 R17")
        else:
            failures.append(f"R17-track-conflict: rc={rc} hit={hit}")
            print("FAIL R17-track-conflict")

    # R17：空 MANIFEST、缺必填字段、非法 track、lhl-api+reg 无 regdirect 均命中 R17
    extra_checks += 1
    with tempfile.TemporaryDirectory() as td:
        cases_r17 = [
            ("empty.c", "/* === LH32 MANIFEST ===\n=== END MANIFEST === */\nvoid f(void) {}\n"),
            ("missing.c", "/* === LH32 MANIFEST ===\nmodule: m\ntrack: lhl-api\n=== END MANIFEST === */\nvoid f(void) {}\n"),
            ("badtrack.c", "/* === LH32 MANIFEST ===\nmodule: m\ntrack: bad\nmcu: LH32M0G314\nmanual: RM §1\npins: (none)\nvectors: (none)\n=== END MANIFEST === */\nvoid f(void) {}\n"),
            ("noreg.c", "/* === LH32 MANIFEST ===\nmodule: m\ntrack: lhl-api+reg\nmcu: LH32M0G314\nmanual: RM §1\npins: (none)\nvectors: (none)\nregdirect: (none)\n=== END MANIFEST === */\nvoid f(void) {}\n"),
        ]
        all_ok = True
        bad_detail = []
        for fn, content in cases_r17:
            fp = os.path.join(td, fn)
            with open(fp, "w", encoding="utf-8") as fh:
                fh.write(content)
            rc, rep, _ = run_validator([fp], extra=("--strict",))
            hit = {f["rule"] for f in (rep or {}).get("findings", [])}
            if not (rc == 1 and "R17" in hit):
                all_ok = False
                bad_detail.append((fn, rc, sorted(hit)))
        if all_ok:
            print("PASS R17-empty-and-bad-track: 空块/缺字段/非法 track/无 regdirect 全拦截")
        else:
            failures.append(f"R17-empty-and-bad-track: {bad_detail}")
            print("FAIL R17-empty-and-bad-track")

    # R17：封堵 (none) 混写、#if 0 隐藏 / 文件尾放置、重复字段覆盖
    extra_checks += 1
    with tempfile.TemporaryDirectory() as td:
        r17_hard = [
            ("none_mix.c", "/* === LH32 MANIFEST ===\nmodule: m\ntrack: lhl-api\nmcu: LH32M0G314\nmanual: RM §1\npins: (none)\nvectors: (none)\nregdirect: DAC CLAMPH (none)\n=== END MANIFEST === */\nvoid f(void) {}\n"),
            ("if0_eof.c", "void f(void) {}\n#if 0\n/* === LH32 MANIFEST ===\nmodule: m\ntrack: lhl-api\nmcu: LH32M0G314\nmanual: RM §1\npins: (none)\nvectors: (none)\n=== END MANIFEST === */\n#endif\n"),
            ("eof_after_fn.c", "void f(void) {}\n/* === LH32 MANIFEST ===\nmodule: m\ntrack: lhl-api\nmcu: LH32M0G314\nmanual: RM §1\npins: (none)\nvectors: (none)\n=== END MANIFEST === */\n"),
            ("dup_key.c", "/* === LH32 MANIFEST ===\nmodule: m\ntrack: invalid_xxx\ntrack: lhl-api\nmcu: LH32M0G314\nmanual: RM §1\npins: (none)\nvectors: (none)\n=== END MANIFEST === */\nvoid f(void) {}\n"),
        ]
        ok_hard = True
        bad_hard = []
        for fn, content in r17_hard:
            fp = os.path.join(td, fn)
            with open(fp, "w", encoding="utf-8") as fh:
                fh.write(content)
            rc, rep, _ = run_validator([fp], extra=("--strict",))
            hit = {f["rule"] for f in (rep or {}).get("findings", [])}
            if not (rc == 1 and "R17" in hit):
                ok_hard = False
                bad_hard.append((fn, rc, sorted(hit)))
        if ok_hard:
            print("PASS R17-hardened: (none) 混写/#if 0/文件尾/重复字段全拦截")
        else:
            failures.append(f"R17-hardened: {bad_hard}")
            print("FAIL R17-hardened")

    # L15：封堵 (void)(...)、赋值后 (void)st、case/do/顶层逗号表达式
    extra_checks += 1
    with tempfile.TemporaryDirectory() as td:
        l15_ext = [
            ("void_paren.c", "void f(void) { (void)(LHL_DAC_Init(0)); }\n"),
            ("void_st.c", "void f(void) { int st = LHL_DAC_Init(0); (void)st; }\n"),
            ("case_bare.c", "void f(int x) { switch (x) { case 0: LHL_DAC_Init(0); break; } }\n"),
            ("do_bare.c", "void f(void) { do LHL_DAC_Init(0); while (0); }\n"),
            ("comma_bare.c", "void f(void) { int a = 0; a = 1, LHL_DAC_Init(0); (void)a; }\n"),
        ]
        ok_ext = True
        bad_ext = []
        for fn, content in l15_ext:
            fp = os.path.join(td, fn)
            with open(fp, "w", encoding="utf-8") as fh:
                fh.write(content)
            rc, rep, _ = run_validator([fp])
            hit = {f["rule"] for f in (rep or {}).get("findings", [])}
            if not (rc == 1 and "L15" in hit):
                ok_ext = False
                bad_ext.append((fn, rc, sorted(hit)))
        if ok_ext:
            print("PASS L15-extended-bypasses: (void)(...)/(void)st/case/do/逗号裸调全拦截")
        else:
            failures.append(f"L15-extended-bypasses: {bad_ext}")
            print("FAIL L15-extended-bypasses")

    # L2：d.Filter = (FunctionalState)ENABLE 强转不误报
    extra_checks += 1
    with tempfile.TemporaryDirectory() as td:
        fp = os.path.join(td, "l2_cast_flt.c")
        with open(fp, "w", encoding="utf-8") as fh:
            fh.write("void f(void) { d.DAC_Mode = DAC_CURRENT_MODE; d.Filter = (FunctionalState)ENABLE; }\n")
        rc, rep, _ = run_validator([fp])
        hit = {f["rule"] for f in (rep or {}).get("findings", [])}
        if rc == 0 and "L2" not in hit:
            print("PASS L2-cast-filter-ok: 强转 Filter=ENABLE 不误报 L2")
        else:
            failures.append(f"L2-cast-filter-ok: rc={rc} hit={hit}")
            print("FAIL L2-cast-filter-ok")

    # L6：static 内部链接跨文件调用必须报 L6
    extra_checks += 1
    with tempfile.TemporaryDirectory() as td:
        fa = os.path.join(td, "a.c")
        fb = os.path.join(td, "b.c")
        with open(fa, "w", encoding="utf-8") as fh:
            fh.write("static void LHL_PrivateFake(void) {}\n")
        with open(fb, "w", encoding="utf-8") as fh:
            fh.write("void f(void) { LHL_PrivateFake(); }\n")
        rc, rep, _ = run_validator([fa, fb])
        hit = {f["rule"] for f in (rep or {}).get("findings", [])}
        if rc == 1 and "L6" in hit:
            print("PASS L6-static-cross-file: 跨文件调用 static 函数拦截 L6")
        else:
            failures.append(f"L6-static-cross-file: rc={rc} hit={hit}")
            print("FAIL L6-static-cross-file")

    # R11：putchar 调用与 fputc 原型不得骗过 R11
    extra_checks += 1
    with tempfile.TemporaryDirectory() as td:
        fa = os.path.join(td, "put_call.c")
        fb = os.path.join(td, "fputc_proto.c")
        with open(fa, "w", encoding="utf-8") as fh:
            fh.write("int main(void) { LHL_IWDG_Stop(); putchar('a'); printf(\"hi\"); while (1) {} }\n")
        with open(fb, "w", encoding="utf-8") as fh:
            fh.write("int fputc(int ch, void *f);\nint main(void) { LHL_IWDG_Stop(); printf(\"hi\"); while (1) {} }\n")
        _, ra, _ = run_validator([fa])
        _, rb, _ = run_validator([fb])
        ha = {f["rule"] for f in (ra or {}).get("findings", [])}
        hb = {f["rule"] for f in (rb or {}).get("findings", [])}
        if "R11" in ha and "R11" in hb:
            print("PASS R11-putchar-and-fputc-proto: putchar 调用与 fputc 原型仍报 R11")
        else:
            failures.append(f"R11-putchar-and-fputc-proto: ha={ha} hb={hb}")
            print("FAIL R11-putchar-and-fputc-proto")

    # R7：LHL_GetTick 时间戳超时不误报
    extra_checks += 1
    with tempfile.TemporaryDirectory() as td:
        fp = os.path.join(td, "tick.c")
        with open(fp, "w", encoding="utf-8") as fh:
            fh.write(
                "void f(void) { unsigned int t0 = LHL_GetTick(); "
                "while (LHL_UART_GetFlag(0, 1) == 0) { if ((LHL_GetTick() - t0) > 100U) break; } }\n"
            )
        _, rep, _ = run_validator([fp])
        hit = {f["rule"] for f in (rep or {}).get("findings", [])}
        if "R7" not in hit:
            print("PASS R7-tick-timeout-ok: LHL_GetTick 时间戳超时不误报 R7")
        else:
            failures.append(f"R7-tick-timeout-ok: hit={hit}")
            print("FAIL R7-tick-timeout-ok")

    # L13：跨文件 DAC_VOLTAGE_MODE 与 AIN9 互斥拦截
    extra_checks += 1
    with tempfile.TemporaryDirectory() as td:
        fa = os.path.join(td, "dac.c")
        fb = os.path.join(td, "adc.c")
        with open(fa, "w", encoding="utf-8") as fh:
            fh.write("void f(void) { d.DAC_Mode = DAC_VOLTAGE_MODE; }\n")
        with open(fb, "w", encoding="utf-8") as fh:
            fh.write("void g(void) { a.AINP = ADC0_AINP_AIN9; }\n")
        rc, rep, _ = run_validator([fa, fb])
        hit = {f["rule"] for f in (rep or {}).get("findings", [])}
        if rc == 1 and "L13" in hit:
            print("PASS L13-cross-file: 跨文件电压模式与 AIN9 互斥拦截 L13")
        else:
            failures.append(f"L13-cross-file: rc={rc} hit={hit}")
            print("FAIL L13-cross-file")

    # L11：struct/union 字段声明不误报
    extra_checks += 1
    with tempfile.TemporaryDirectory() as td:
        fp = os.path.join(td, "struct_hal.c")
        with open(fp, "w", encoding="utf-8") as fh:
            fh.write("typedef struct { int HAL_Mode; } Cfg_t;\n")
        rc, rep, _ = run_validator([fp])
        hit = {f["rule"] for f in (rep or {}).get("findings", [])}
        if rc == 0 and "L11" not in hit:
            print("PASS L11-struct-field-decl-no-fp: 结构体字段声明不误报 L11")
        else:
            failures.append(f"L11-struct-field-decl-no-fp: rc={rc} hit={hit}")
            print("FAIL L11-struct-field-decl-no-fp")

    # evals 运行器严格断言回归（重复 ID 与空 query 必被拒绝）
    extra_checks += 1
    evals_dir = os.path.join(HERE, "..", "..", "evals")
    if evals_dir not in sys.path:
        sys.path.insert(0, evals_dir)
    import run_eval_checks  # type: ignore
    bad_dup = {
        "skill": "lh32m0g3xx",
        "evaluations": [
            {"id": "S1", "category": "c", "skills": ["lh32m0g3xx"], "query": "q1",
             "expected_behavior": ["e1"], "forbidden_rationalizations": ["f1"]},
            {"id": "S1", "category": "c", "skills": ["lh32m0g3xx"], "query": "q2",
             "expected_behavior": ["e2"], "forbidden_rationalizations": ["f2"]},
        ],
    }
    bad_empty_q = {
        "skill": "lh32m0g3xx",
        "evaluations": [
            {"id": "S1", "category": "c", "skills": ["lh32m0g3xx"], "query": "   ",
             "expected_behavior": ["e1"], "forbidden_rationalizations": ["f1"]},
        ],
    }
    if run_eval_checks.validate_evals_data(bad_dup, "lh32m0g3xx") and run_eval_checks.validate_evals_data(bad_empty_q, "lh32m0g3xx"):
        print("PASS evals-runner-rejects-bad-spec: 重复 ID 与空 query 均被拦截")
    else:
        failures.append("evals-runner-rejects-bad-spec: 未能拦截重复 ID 或空 query")
        print("FAIL evals-runner-rejects-bad-spec")

    # L15：必查 LHL_StatusTypeDef 返回值入口裸调拦截，带检查放行
    extra_checks += 1
    with tempfile.TemporaryDirectory() as td:
        c_bad = os.path.join(td, "bare.c")
        c_ok = os.path.join(td, "checked.c")
        with open(c_bad, "w", encoding="utf-8") as fh:
            fh.write("void cfg(void) { LHL_DAC_Init(&d); }\n")
        with open(c_ok, "w", encoding="utf-8") as fh:
            fh.write("void cfg(void) { if (LHL_DAC_Init(&d) != LHL_OK) { while (1) {} } }\n")
        rc_bad, rep_bad, _ = run_validator([c_bad])
        rc_ok, rep_ok, _ = run_validator([c_ok])
        hit_bad = {f["rule"] for f in (rep_bad or {}).get("findings", [])}
        hit_ok = {f["rule"] for f in (rep_ok or {}).get("findings", [])}
        if rc_bad == 1 and "L15" in hit_bad and "L15" not in hit_ok:
            print("PASS L15-bare-status-call: 裸调拦截且已检查放行")
        else:
            failures.append(f"L15-bare-status-call: bad={hit_bad} ok={hit_ok} rc_bad={rc_bad}")
            print("FAIL L15-bare-status-call")

    # L15：(void) 丢弃、赋值未读与动态解析 inc/*.h Status API（同时验证 LHL_IWDG_Stop 豁免）
    extra_checks += 1
    with tempfile.TemporaryDirectory() as td:
        dyn_inc = os.path.join(td, "inc")
        os.makedirs(dyn_inc, exist_ok=True)
        with open(os.path.join(dyn_inc, "lh32m0g3x_dyn.h"), "w", encoding="utf-8") as fh:
            fh.write(
                "LHL_StatusTypeDef LHL_UART_Init(void *u, void *c);\n"
                "LHL_StatusTypeDef LHL_IWDG_Stop(void);\n"
                "LHL_StatusTypeDef LHL_DAC_Init(void *c);\n"
            )
        f_void = os.path.join(td, "void_cast.c")
        f_unused = os.path.join(td, "unused.c")
        f_dyn = os.path.join(td, "dyn_uart.c")
        f_iwdg = os.path.join(td, "iwdg_ok.c")
        with open(f_void, "w", encoding="utf-8") as fh:
            fh.write("void f(void) { (void)LHL_DAC_Init(0); }\n")
        with open(f_unused, "w", encoding="utf-8") as fh:
            fh.write("void f(void) { int st = LHL_DAC_Init(0); }\n")
        with open(f_dyn, "w", encoding="utf-8") as fh:
            fh.write("void f(void) { LHL_UART_Init(0, 0); }\n")
        with open(f_iwdg, "w", encoding="utf-8") as fh:
            fh.write("int main(void) { LHL_IWDG_Stop(); while (1) {} }\n")
        r_v, rep_v, _ = run_validator([f_void], inc=dyn_inc)
        r_u, rep_u, _ = run_validator([f_unused], inc=dyn_inc)
        r_d, rep_d, _ = run_validator([f_dyn], inc=dyn_inc)
        r_i, rep_i, _ = run_validator([f_iwdg], inc=dyn_inc)
        if (r_v == 1 and any(f["rule"] == "L15" for f in (rep_v or {}).get("findings", []))
                and r_u == 1 and any(f["rule"] == "L15" for f in (rep_u or {}).get("findings", []))
                and r_d == 1 and any(f["rule"] == "L15" for f in (rep_d or {}).get("findings", []))
                and r_i == 0 and not any(f["rule"] == "L15" for f in (rep_i or {}).get("findings", []))):
            print("PASS L15-void-and-unused-var: (void)/赋值未读/动态 UART_Init 拦截且 IWDG_Stop 豁免")
        else:
            failures.append(f"L15-void-and-unused-var: v={r_v} u={r_u} d={r_d} i={r_i}")
            print("FAIL L15-void-and-unused-var")

    # 大写后缀 .C/.H 扫描不得被忽略
    extra_checks += 1
    with tempfile.TemporaryDirectory() as td:
        with open(os.path.join(td, "a.c"), "w", encoding="utf-8") as fh:
            fh.write(
                "/* === LH32 MANIFEST ===\nmodule: a\ntrack: lhl-api\nmcu: LH32M0G314\n"
                "manual: RM §1\npins: (none)\nvectors: (none)\n=== END MANIFEST === */\n"
                "void ok(void) {}\n"
            )
        with open(os.path.join(td, "B.C"), "w", encoding="utf-8") as fh:
            fh.write("void bad(void) { LHL_FAKE_API_999(); }\n")
        rc, rep, _ = run_validator([td], extra=("--strict",))
        hit = {f["rule"] for f in (rep or {}).get("findings", [])}
        if rc == 1 and "L6" in hit and len((rep or {}).get("files_scanned", [])) == 2:
            print("PASS uppercase-ext-scan: 大写 B.C 被纳入扫描并拦截 L6")
        else:
            failures.append(f"uppercase-ext-scan: rc={rc} hit={hit} files={(rep or {}).get('files_scanned')}")
            print("FAIL uppercase-ext-scan")

    # IAR 父目录直系 .ewp 不得误判子工程
    extra_checks += 1
    with tempfile.TemporaryDirectory() as td:
        keil_s = os.path.join(td, "Device", "LH32M0G3x", "KEIL", "startup_lh32m0g3x.s")
        iar_s = os.path.join(td, "Device", "LH32M0G3x", "IAR", "startup_lh32m0g3x.s")
        proja = os.path.join(td, "Ex", "ProjA")
        os.makedirs(os.path.dirname(keil_s), exist_ok=True)
        os.makedirs(os.path.dirname(iar_s), exist_ok=True)
        os.makedirs(proja, exist_ok=True)
        with open(keil_s, "w", encoding="utf-8") as fh:
            fh.write("    DCD __initial_sp\n    DCD Reset_Handler\n" +
                     "".join(f"    DCD IRQ{i}_Handler\n" for i in range(10)) +
                     "    DCD QSPI_IRQHandlern\n")
        with open(iar_s, "w", encoding="utf-8") as fh:
            fh.write("    DCD __initial_sp\n    DCD Reset_Handler\n" +
                     "".join(f"    DCD IRQ{i}_Handler\n" for i in range(10)) +
                     "    DCD QSPI_IRQHandler\n")
        with open(os.path.join(td, "Ex", "Sibling.ewp"), "w", encoding="utf-8") as fh:
            fh.write("<project/>\n")
        main_a = os.path.join(proja, "main.c")
        with open(main_a, "w", encoding="utf-8") as fh:
            fh.write("void QSPI_IRQHandlern(void) {}\nint main(void) { LHL_IWDG_Stop(); while (1) {} }\n")
        rc, rep, _ = run_validator([main_a], inc=None, use_default_startup=False)
        if rep is not None and rc == 0 and "KEIL" in (rep.get("startup") or ""):
            print("PASS iar-parent-direct-ewp-no-misdetect: 父目录直系 .ewp 不误判子工程")
        else:
            failures.append(f"iar-parent-direct-ewp-no-misdetect: rc={rc} startup={rep and rep.get('startup')}")
            print("FAIL iar-parent-direct-ewp-no-misdetect")

    # L2 强转与顶层结构体初始化检测，纯常量不误报
    extra_checks += 1
    with tempfile.TemporaryDirectory() as td:
        f_cast = os.path.join(td, "cast.c")
        f_glob = os.path.join(td, "glob.c")
        f_const = os.path.join(td, "const.c")
        with open(f_cast, "w", encoding="utf-8") as fh:
            fh.write("void f(void) { d.DAC_Mode = (DAC_MODE_t)DAC_CURRENT_MODE; d.Filter = DISABLE; }\n")
        with open(f_glob, "w", encoding="utf-8") as fh:
            fh.write(
                "static DAC_InitTypeDef g = { .DAC_Mode = DAC_CURRENT_MODE, .Filter = DISABLE };\n"
                "void ok(void) { d2.DAC_Mode = DAC_CURRENT_MODE; d2.Filter = ENABLE; }\n"
            )
        with open(f_const, "w", encoding="utf-8") as fh:
            fh.write("static const int k_mode = DAC_CURRENT_MODE;\n")
        r_c, rep_c, _ = run_validator([f_cast])
        r_g, rep_g, _ = run_validator([f_glob])
        r_k, rep_k, _ = run_validator([f_const])
        if (r_c == 1 and any(f["rule"] == "L2" for f in (rep_c or {}).get("findings", []))
                and r_g == 1 and any(f["rule"] == "L2" for f in (rep_g or {}).get("findings", []))
                and r_k == 0 and not any(f["rule"] == "L2" for f in (rep_k or {}).get("findings", []))):
            print("PASS L2-cast-and-global-init: 强转/顶层初始化拦截且纯常量不误报")
        else:
            failures.append(f"L2-cast-and-global-init: c={r_c} g={r_g} k={r_k}")
            print("FAIL L2-cast-and-global-init")

    # L6 头文件原型不误报
    extra_checks += 1
    with tempfile.TemporaryDirectory() as td:
        fh_path = os.path.join(td, "app_api.h")
        with open(fh_path, "w", encoding="utf-8") as fh:
            fh.write("void MIO_CustomHelper(void);\n")
        rc, rep, _ = run_validator([fh_path])
        hit = {f["rule"] for f in (rep or {}).get("findings", [])}
        if rc == 0 and "L6" not in hit:
            print("PASS L6-header-prototype-no-fp: 头文件函数原型不误报 L6")
        else:
            failures.append(f"L6-header-prototype-no-fp: rc={rc} hit={hit}")
            print("FAIL L6-header-prototype-no-fp")

    # L11 成员访问不误报
    extra_checks += 1
    with tempfile.TemporaryDirectory() as td:
        fp = os.path.join(td, "mem.c")
        with open(fp, "w", encoding="utf-8") as fh:
            fh.write("void f(void) { ctx.HAL_Mode = 1; p->HAL_State = 2; }\n")
        rc, rep, _ = run_validator([fp])
        hit = {f["rule"] for f in (rep or {}).get("findings", [])}
        if rc == 0 and "L11" not in hit:
            print("PASS L11-member-access-no-fp: 结构体成员访问不误报 L11")
        else:
            failures.append(f"L11-member-access-no-fp: rc={rc} hit={hit}")
            print("FAIL L11-member-access-no-fp")

    # R11 无关头文件宏不放行，lh32m0xx_lhl.h 放行
    extra_checks += 1
    with tempfile.TemporaryDirectory() as td:
        d1 = os.path.join(td, "bad_hdr")
        d2 = os.path.join(td, "ok_hdr")
        os.makedirs(d1, exist_ok=True)
        os.makedirs(d2, exist_ok=True)
        with open(os.path.join(d1, "main.c"), "w", encoding="utf-8") as fh:
            fh.write("int main(void) { LHL_IWDG_Stop(); printf(\"x\"); while (1) {} }\n")
        with open(os.path.join(d1, "unrelated.h"), "w", encoding="utf-8") as fh:
            fh.write("#define LHL_UART_PRINTF pUART0\n")
        with open(os.path.join(d2, "main.c"), "w", encoding="utf-8") as fh:
            fh.write("#include \"lh32m0xx_lhl.h\"\nint main(void) { LHL_IWDG_Stop(); printf(\"x\"); while (1) {} }\n")
        with open(os.path.join(d2, "lh32m0xx_lhl.h"), "w", encoding="utf-8") as fh:
            fh.write("#define LHL_UART_PRINTF pUART0\n")
        _, rep1, _ = run_validator([d1])
        _, rep2, _ = run_validator([d2])
        h1 = {f["rule"] for f in (rep1 or {}).get("findings", [])}
        h2 = {f["rule"] for f in (rep2 or {}).get("findings", [])}
        if "R11" in h1 and "R11" not in h2:
            print("PASS R11-unrelated-header-still-warns: 仅 lh32m0xx_lhl.h 放行 R11")
        else:
            failures.append(f"R11-unrelated-header-still-warns: h1={h1} h2={h2}")
            print("FAIL R11-unrelated-header-still-warns")

    # L14 嵌套逗号切参 + LH32M0G314 使用 AIN11 报 VIOLATION
    extra_checks += 1
    with tempfile.TemporaryDirectory() as td:
        f_nest = os.path.join(td, "nest.c")
        f_g314 = os.path.join(td, "g314_ain11.c")
        with open(f_nest, "w", encoding="utf-8") as fh:
            fh.write("void f(void) { LHL_ADC_StartExcitationCurrent(pick(1, 2), EXC_CURRENT_100uA, EXC_CURRENT_AIN6); }\n")
        with open(f_g314, "w", encoding="utf-8") as fh:
            fh.write(
                "/* === LH32 MANIFEST ===\nmodule: t\ntrack: lhl-api\nmcu: LH32M0G314\n"
                "manual: RM §12\npins: AIN11 (IEXC, ANALOG)\nvectors: (none)\n=== END MANIFEST === */\n"
                "void f(void) { LHL_ADC_StartExcitationCurrent(EXC_CURRENT_SRC0, EXC_CURRENT_100uA, EXC_CURRENT_AIN11); }\n"
            )
        rn, rep_n, _ = run_validator([f_nest])
        rg, rep_g, _ = run_validator([f_g314])
        if (rn == 1 and any(f["rule"] == "L14" and f["severity"] == "VIOLATION" for f in (rep_n or {}).get("findings", []))
                and rg == 1 and any(f["rule"] == "L14" and f["severity"] == "VIOLATION" for f in (rep_g or {}).get("findings", []))):
            print("PASS L14-nested-comma-and-g314-ain11: 嵌套逗号与 LH32M0G314 AIN11 均 VIOLATION")
        else:
            failures.append(f"L14-nested-comma-and-g314-ain11: rn={rn} rg={rg}")
            print("FAIL L14-nested-comma-and-g314-ain11")

    # L14：EXC_CURRENT_AIN10 与 DAC_CURRENT_MODE 互斥（VIOLATION）及 AIN11 封装差异（WARNING）
    extra_checks += 1
    with tempfile.TemporaryDirectory() as td:
        c_ain10 = os.path.join(td, "ain10.c")
        c_ain11 = os.path.join(td, "ain11.c")
        with open(c_ain10, "w", encoding="utf-8") as fh:
            fh.write(
                "void f(void) {\n"
                "    s.DAC_Mode = DAC_CURRENT_MODE; s.Filter = ENABLE;\n"
                "    LHL_ADC_StartExcitationCurrent(EXC_CURRENT_SRC0, EXC_CURRENT_100uA, EXC_CURRENT_AIN10);\n"
                "}\n"
            )
        with open(c_ain11, "w", encoding="utf-8") as fh:
            fh.write(
                "void f(void) {\n"
                "    LHL_ADC_StartExcitationCurrent(EXC_CURRENT_SRC0, EXC_CURRENT_100uA, EXC_CURRENT_AIN11);\n"
                "}\n"
            )
        rc10, rep10, _ = run_validator([c_ain10])
        rc11, rep11, _ = run_validator([c_ain11])
        l14_10 = [f for f in (rep10 or {}).get("findings", []) if f["rule"] == "L14" and f["severity"] == "VIOLATION"]
        l14_11 = [f for f in (rep11 or {}).get("findings", []) if f["rule"] == "L14" and f["severity"] == "WARNING"]
        if rc10 == 1 and l14_10 and rc11 == 0 and l14_11:
            print("PASS L14-ain10-ain11: AIN10 互斥 VIOLATION 且 AIN11 封装差异 WARNING")
        else:
            failures.append(f"L14-ain10-ain11: rc10={rc10} l14_10={l14_10} rc11={rc11} l14_11={l14_11}")
            print("FAIL L14-ain10-ain11")

    # 空目录拒绝假绿（R99，退出码 1）
    extra_checks += 1
    with tempfile.TemporaryDirectory() as td:
        rc, rep, _ = run_validator([td])
        hit = {f["rule"] for f in (rep or {}).get("findings", [])}
        if rc == 1 and "R99" in hit:
            print("PASS empty-dir-r99: 空目录命中 R99 且退出码 1")
        else:
            failures.append(f"empty-dir-r99: rc={rc} hit={hit}")
            print("FAIL empty-dir-r99")

    # 非 UTF-8 stdout（ASCII 与 GBK）均不崩溃
    extra_checks += 1
    ok_enc = True
    enc_errs = []
    for enc in ("ascii", "gbk"):
        env = dict(os.environ)
        env["PYTHONIOENCODING"] = enc
        proc = subprocess.run(
            [sys.executable, "-B", VALIDATOR, "--strict", "--startup", STARTUP, "--inc", INC,
             os.path.join(HERE, "compliant")],
            capture_output=True, env=env
        )
        stderr_txt = proc.stderr.decode("utf-8", errors="replace")
        if proc.returncode != 0 or "UnicodeEncodeError" in stderr_txt:
            ok_enc = False
            enc_errs.append((enc, proc.returncode, stderr_txt[-200:]))
    if ok_enc:
        print("PASS non-utf8-stdout: ascii 与 gbk 管道均正常退出码 0")
    else:
        failures.append(f"non-utf8-stdout: {enc_errs}")
        print("FAIL non-utf8-stdout")

    # IAR 工程自动识别（并存 KEIL/IAR 启动文件时含 .ewp 不误报 QSPI_IRQHandler）
    extra_checks += 1
    with tempfile.TemporaryDirectory() as td:
        keil_s = os.path.join(td, "Device", "LH32M0G3x", "KEIL", "startup_lh32m0g3x.s")
        iar_s = os.path.join(td, "Device", "LH32M0G3x", "IAR", "startup_lh32m0g3x.s")
        proj_dir = os.path.join(td, "Example", "LH32M0G3x", "Demo")
        os.makedirs(os.path.dirname(keil_s), exist_ok=True)
        os.makedirs(os.path.dirname(iar_s), exist_ok=True)
        os.makedirs(os.path.join(proj_dir, "IAR"), exist_ok=True)
        with open(keil_s, "w", encoding="utf-8") as fh:
            fh.write("    DCD __initial_sp\n    DCD Reset_Handler\n" +
                     "".join(f"    DCD IRQ{i}_Handler\n" for i in range(10)) +
                     "    DCD QSPI_IRQHandlern\n")
        with open(iar_s, "w", encoding="utf-8") as fh:
            fh.write("    DCD __initial_sp\n    DCD Reset_Handler\n" +
                     "".join(f"    DCD IRQ{i}_Handler\n" for i in range(10)) +
                     "    DCD QSPI_IRQHandler\n")
        with open(os.path.join(proj_dir, "IAR", "Demo.ewp"), "w", encoding="utf-8") as fh:
            fh.write("<project/>\n")
        with open(os.path.join(proj_dir, "main.c"), "w", encoding="utf-8") as fh:
            fh.write(
                "void QSPI_IRQHandler(void) {}\n"
                "int main(void) {\n"
                "    LHL_IWDG_Stop();\n"
                "    while(1) {}\n"
                "}\n"
            )
        rc, report, err = run_validator([proj_dir], inc=None, use_default_startup=False)
        if report is not None and rc == 0 and "IAR" in (report.get("startup") or ""):
            print("PASS iar-startup-auto: 含 .ewp 自动选中 IAR 启动文件，0 VIOLATION")
        else:
            failures.append(f"iar-startup-auto: rc={rc} startup={report and report.get('startup')} findings={report and report.get('findings')}")
            print("FAIL iar-startup-auto")

    # IAR 兄弟工程隔离：单扫 ProjA/main.c 不得被兄弟目录 ProjB/IAR/*.ewp 误判
    extra_checks += 1
    with tempfile.TemporaryDirectory() as td:
        keil_s = os.path.join(td, "Device", "LH32M0G3x", "KEIL", "startup_lh32m0g3x.s")
        iar_s = os.path.join(td, "Device", "LH32M0G3x", "IAR", "startup_lh32m0g3x.s")
        proja = os.path.join(td, "Example", "ProjA")
        projb = os.path.join(td, "Example", "ProjB", "IAR")
        os.makedirs(os.path.dirname(keil_s), exist_ok=True)
        os.makedirs(os.path.dirname(iar_s), exist_ok=True)
        os.makedirs(proja, exist_ok=True)
        os.makedirs(projb, exist_ok=True)
        with open(keil_s, "w", encoding="utf-8") as fh:
            fh.write("    DCD __initial_sp\n    DCD Reset_Handler\n" +
                     "".join(f"    DCD IRQ{i}_Handler\n" for i in range(10)) +
                     "    DCD QSPI_IRQHandlern\n")
        with open(iar_s, "w", encoding="utf-8") as fh:
            fh.write("    DCD __initial_sp\n    DCD Reset_Handler\n" +
                     "".join(f"    DCD IRQ{i}_Handler\n" for i in range(10)) +
                     "    DCD QSPI_IRQHandler\n")
        with open(os.path.join(projb, "ProjB.ewp"), "w", encoding="utf-8") as fh:
            fh.write("<project/>\n")
        main_a = os.path.join(proja, "main.c")
        with open(main_a, "w", encoding="utf-8") as fh:
            fh.write("void QSPI_IRQHandlern(void) {}\nint main(void) { LHL_IWDG_Stop(); while (1) {} }\n")
        rc, report, _ = run_validator([main_a], inc=None, use_default_startup=False)
        if report is not None and rc == 0 and "KEIL" in (report.get("startup") or ""):
            print("PASS iar-sibling-no-misdetect: 单文件不受兄弟工程 .ewp 误判")
        else:
            failures.append(f"iar-sibling-no-misdetect: rc={rc} startup={report and report.get('startup')} findings={report and report.get('findings')}")
            print("FAIL iar-sibling-no-misdetect")

    # L6 跨文件定义排除
    extra_checks += 1
    with tempfile.TemporaryDirectory() as td:
        fa = os.path.join(td, "app_a.c")
        fb = os.path.join(td, "app_b.c")
        with open(fa, "w", encoding="utf-8") as fh:
            fh.write("void MIO_AppHelper(void) {}\n")
        with open(fb, "w", encoding="utf-8") as fh:
            fh.write("void caller(void) { MIO_AppHelper(); }\n")
        rc, rep, _ = run_validator([fa, fb])
        hit = {f["rule"] for f in (rep or {}).get("findings", [])}
        if rc == 0 and "L6" not in hit:
            print("PASS L6-cross-file-defined: 跨文件应用函数不误报 L6")
        else:
            failures.append(f"L6-cross-file-defined: rc={rc} hit={hit}")
            print("FAIL L6-cross-file-defined")

    # L2 排除 == 比较语境并支持跨函数开启 Filter
    extra_checks += 1
    with tempfile.TemporaryDirectory() as td:
        fa = os.path.join(td, "dac_cmp.c")
        fb = os.path.join(td, "dac_helper.c")
        with open(fa, "w", encoding="utf-8") as fh:
            fh.write(
                "int is_cur(int mode) { return mode == DAC_CURRENT_MODE; }\n"
                "void dac_init_cur(void) { d.DAC_Mode = DAC_CURRENT_MODE; dac_enable_filter(&d); }\n"
            )
        with open(fb, "w", encoding="utf-8") as fh:
            fh.write("void dac_enable_filter(void *p) { d.Filter = ENABLE; (void)p; }\n")
        rc, rep, _ = run_validator([fa, fb])
        hit = {f["rule"] for f in (rep or {}).get("findings", [])}
        if rc == 0 and "L2" not in hit:
            print("PASS L2-cross-fn-and-cmp: 比较语境与跨函数 Filter 开启不误报 L2")
        else:
            failures.append(f"L2-cross-fn-and-cmp: rc={rc} hit={hit}")
            print("FAIL L2-cross-fn-and-cmp")

    # CLI 退出码 2 & --version 验证
    extra_checks += 1
    p_noarg = subprocess.run([sys.executable, "-B", VALIDATOR], capture_output=True, text=True, encoding="utf-8")
    p_badinc = subprocess.run([sys.executable, "-B", VALIDATOR, "--inc", "__no_such_inc_dir__", STARTUP],
                              capture_output=True, text=True, encoding="utf-8")
    p_ver = subprocess.run([sys.executable, "-B", VALIDATOR, "--version"],
                           capture_output=True, text=True, encoding="utf-8")
    if p_noarg.returncode == 2 and p_badinc.returncode == 2 and p_ver.returncode == 0 and "1.2.1" in p_ver.stdout:
        print("PASS cli-exit2-and-version: 无参数/无效 --inc 返回 2 且 --version=1.2.1")
    else:
        failures.append(f"cli-exit2-and-version: noarg={p_noarg.returncode}, badinc={p_badinc.returncode}, ver={p_ver.stdout.strip()}")
        print("FAIL cli-exit2-and-version")

    # 合规正面样本（--strict 下仍须 0 VIOLATION, 0 WARNING）
    extra_checks += 1
    rc, report, err = run_validator([os.path.join(HERE, "compliant")], extra=("--strict",))
    if report is None:
        failures.append(f"compliant-strict: 输出非 JSON {err}")
        print("FAIL compliant-strict: 输出非 JSON")
    else:
        viols = [f for f in report["findings"] if f["severity"] == "VIOLATION"]
        warns = sorted(f["rule"] for f in report["findings"] if f["severity"] == "WARNING")
        if not viols and warns == COMPLIANT_EXPECTED_WARNINGS and rc == 0:
            print(f"PASS compliant-strict: 0 VIOLATION, WARNING={warns}")
        else:
            failures.append(f"compliant-strict: rc={rc} viols={viols} warns={warns}")
            print(f"FAIL compliant-strict: rc={rc} VIOLATION={[f['rule'] for f in viols]} WARNING={warns}")

    # MANIFEST 冲突样本对
    extra_checks += 1
    rc, report, err = run_validator([os.path.join(HERE, "manifest_conflict")])
    if report is None:
        failures.append(f"manifest_conflict: 输出非 JSON {err}")
        print("FAIL manifest_conflict: 输出非 JSON")
    else:
        hit = {f["rule"] for f in report["findings"]}
        if {"R14", "R15"} <= hit and rc == 1:
            print(f"PASS manifest_conflict: 命中 {sorted(hit)}")
        else:
            failures.append(f"manifest_conflict: 实际 {sorted(hit)} rc={rc}")
            print(f"FAIL manifest_conflict: 实际 {sorted(hit)} rc={rc}")

    # --strict：L5 升 VIOLATION 且退出码 1
    extra_checks += 1
    rc, report, err = run_validator([os.path.join(SNIP, "L5.c")], extra=("--strict",))
    if report is not None and rc == 1 and any(
            f["rule"] == "L5" and f["severity"] == "VIOLATION"
            for f in report["findings"]):
        print("PASS strict: L5 升 VIOLATION，退出码 1")
    else:
        failures.append("strict: L5 未升 VIOLATION 或退出码非 1")
        print("FAIL strict: L5 未升 VIOLATION 或退出码非 1")

    total = len(CASES) + len(EXTRA_CASES) + extra_checks
    print(f"\n{total - len(failures)}/{total} 通过")
    if failures:
        for f in failures:
            print("  FAIL:", f)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
