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
                "clocks: default HSI\n"
                "depends: (none)\n"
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
            ("badtrack.c", "/* === LH32 MANIFEST ===\nmodule: m\ntrack: bad\nmcu: LH32M0G314\nmanual: RM §1\npins: (none)\nvectors: (none)\nclocks: default HSI\ndepends: (none)\n=== END MANIFEST === */\nvoid f(void) {}\n"),
            ("noreg.c", "/* === LH32 MANIFEST ===\nmodule: m\ntrack: lhl-api+reg\nmcu: LH32M0G314\nmanual: RM §1\npins: (none)\nvectors: (none)\nclocks: default HSI\ndepends: (none)\nregdirect: (none)\n=== END MANIFEST === */\nvoid f(void) {}\n"),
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
            ("none_mix.c", "/* === LH32 MANIFEST ===\nmodule: m\ntrack: lhl-api\nmcu: LH32M0G314\nmanual: RM §1\npins: (none)\nvectors: (none)\nclocks: default HSI\ndepends: (none)\nregdirect: DAC CLAMPH (none)\n=== END MANIFEST === */\nvoid f(void) {}\n"),
            ("if0_eof.c", "void f(void) {}\n#if 0\n/* === LH32 MANIFEST ===\nmodule: m\ntrack: lhl-api\nmcu: LH32M0G314\nmanual: RM §1\npins: (none)\nvectors: (none)\nclocks: default HSI\ndepends: (none)\n=== END MANIFEST === */\n#endif\n"),
            ("eof_after_fn.c", "void f(void) {}\n/* === LH32 MANIFEST ===\nmodule: m\ntrack: lhl-api\nmcu: LH32M0G314\nmanual: RM §1\npins: (none)\nvectors: (none)\nclocks: default HSI\ndepends: (none)\n=== END MANIFEST === */\n"),
            ("dup_key.c", "/* === LH32 MANIFEST ===\nmodule: m\ntrack: invalid_xxx\ntrack: lhl-api\nmcu: LH32M0G314\nmanual: RM §1\npins: (none)\nvectors: (none)\nclocks: default HSI\ndepends: (none)\n=== END MANIFEST === */\nvoid f(void) {}\n"),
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
    if p_noarg.returncode == 2 and p_badinc.returncode == 2 and p_ver.returncode == 0 and "1.2.5" in p_ver.stdout:
        print("PASS cli-exit2-and-version: 无参数/无效 --inc 返回 2 且 --version=1.2.5")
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

    # 回归 1：startup 路径含 keil 不误选 IAR、IAR 单工程扫子目录、本地 startup 优先、双 IDE 显式提示
    extra_checks += 1
    with tempfile.TemporaryDirectory() as td:
        def _mk_s(path, qspi):
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as fh:
                fh.write("    DCD __initial_sp\n    DCD Reset_Handler\n" +
                         "".join(f"    DCD IRQ{i}_Handler\n" for i in range(10)) +
                         f"    DCD {qspi}\n")
        # 1a) keil_projects/ 路径下纯 Keil 单工程不得误选 IAR
        p1 = os.path.join(td, "keil_projects", "app1")
        _mk_s(os.path.join(p1, "Device", "LH32M0G3x", "KEIL", "startup_lh32m0g3x.s"), "QSPI_IRQHandlern")
        _mk_s(os.path.join(p1, "Device", "LH32M0G3x", "IAR", "startup_lh32m0g3x.s"), "QSPI_IRQHandler")
        ex1 = os.path.join(p1, "Example", "App")
        os.makedirs(os.path.join(ex1, "KEIL"), exist_ok=True)
        with open(os.path.join(ex1, "KEIL", "app.uvprojx"), "w", encoding="utf-8") as fh:
            fh.write("<project/>\n")
        with open(os.path.join(ex1, "it.c"), "w", encoding="utf-8") as fh:
            fh.write("void QSPI_IRQHandlern(void) {}\n")
        rc1, rep1, _ = run_validator([ex1], inc=None, use_default_startup=False)
        ok1 = (rc1 == 0 and os.path.basename(os.path.dirname(rep1.get("startup", ""))) == "KEIL")

        # 1b) IAR 单工程扫 src/it.c，自动识别紧邻父目录下 IAR/*.ewp
        p2 = os.path.join(td, "iar_app")
        _mk_s(os.path.join(p2, "Device", "LH32M0G3x", "KEIL", "startup_lh32m0g3x.s"), "QSPI_IRQHandlern")
        _mk_s(os.path.join(p2, "Device", "LH32M0G3x", "IAR", "startup_lh32m0g3x.s"), "QSPI_IRQHandler")
        os.makedirs(os.path.join(p2, "Example", "App", "IAR"), exist_ok=True)
        os.makedirs(os.path.join(p2, "Example", "App", "src"), exist_ok=True)
        with open(os.path.join(p2, "Example", "App", "IAR", "app.ewp"), "w", encoding="utf-8") as fh:
            fh.write("<project/>\n")
        it2 = os.path.join(p2, "Example", "App", "src", "it.c")
        with open(it2, "w", encoding="utf-8") as fh:
            fh.write("void QSPI_IRQHandler(void) {}\n")
        rc2, rep2, _ = run_validator([it2], inc=None, use_default_startup=False)
        ok2 = (rc2 == 0 and os.path.basename(os.path.dirname(rep2.get("startup", ""))) == "IAR")

        # 1c) 本地 startup_lh32m0g3x.s 优先于祖先 KEIL/
        p3 = os.path.join(td, "local_pref")
        _mk_s(os.path.join(p3, "Device", "LH32M0G3x", "KEIL", "startup_lh32m0g3x.s"), "QSPI_IRQHandlern")
        app3 = os.path.join(p3, "app")
        _mk_s(os.path.join(app3, "startup_lh32m0g3x.s"), "QSPI_IRQHandler")
        with open(os.path.join(app3, "it.c"), "w", encoding="utf-8") as fh:
            fh.write("void QSPI_IRQHandler(void) {}\n")
        rc3, rep3, _ = run_validator([app3], inc=None, use_default_startup=False)
        ok3 = (rc3 == 0 and os.path.dirname(os.path.abspath(rep3.get("startup", ""))) == os.path.abspath(app3))

        # 1d) 双 IDE 单工程在 notes 显式提示
        p4 = os.path.join(td, "dual_ide")
        _mk_s(os.path.join(p4, "Device", "LH32M0G3x", "KEIL", "startup_lh32m0g3x.s"), "QSPI_IRQHandlern")
        _mk_s(os.path.join(p4, "Device", "LH32M0G3x", "IAR", "startup_lh32m0g3x.s"), "QSPI_IRQHandler")
        ex4 = os.path.join(p4, "Example", "App")
        os.makedirs(os.path.join(ex4, "KEIL"), exist_ok=True)
        os.makedirs(os.path.join(ex4, "IAR"), exist_ok=True)
        with open(os.path.join(ex4, "KEIL", "app.uvprojx"), "w", encoding="utf-8") as fh:
            fh.write("<project/>\n")
        with open(os.path.join(ex4, "IAR", "app.ewp"), "w", encoding="utf-8") as fh:
            fh.write("<project/>\n")
        with open(os.path.join(ex4, "it.c"), "w", encoding="utf-8") as fh:
            fh.write("void QSPI_IRQHandlern(void) {}\n")
        rc4, rep4, _ = run_validator([ex4], inc=None, use_default_startup=False)
        ok4 = (rc4 == 0 and any("同时检测到 .uvprojx 与 .ewp" in n for n in (rep4 or {}).get("notes", [])))

        if ok1 and ok2 and ok3 and ok4:
            print("PASS startup-keil-path-and-iar-subdir-and-local: 路径隔离/父级IDE/本地优先/双IDE提示均通过")
        else:
            failures.append(f"startup-keil-path-and-iar-subdir-and-local: ok={(ok1, ok2, ok3, ok4)} reps={[(rc1, rep1.get('startup')), (rc2, rep2.get('startup')), (rc3, rep3.get('startup')), (rc4, rep4.get('notes'))]}")
            print("FAIL startup-keil-path-and-iar-subdir-and-local")

    # 回归 2：L11 函数签名含 struct 参数/返回 struct/初始化不得吞掉 GPIOA 污染
    extra_checks += 1
    with tempfile.TemporaryDirectory() as td:
        cases_l11 = [
            ("param.c", "struct Foo { int x; };\nvoid bar(struct Foo *p) { GPIOA->ODR = 1; }\n"),
            ("ret.c", "struct Foo { int x; };\nstruct Foo make(void) { HAL_GPIO_WritePin(0, 1, 1); struct Foo r = {0}; return r; }\n"),
            ("init.c", "struct Foo { void *p; };\nvoid f(void) { struct Foo x = { GPIOA }; (void)x; }\n"),
            ("decl_ok.c", "struct Dev { int GPIOA; union { int HAL_State; } u; };\n"),
        ]
        results = {}
        for fn, content in cases_l11:
            fp = os.path.join(td, fn)
            with open(fp, "w", encoding="utf-8") as fh:
                fh.write(content)
            rc, rep, _ = run_validator([fp])
            results[fn] = (rc, {f["rule"] for f in (rep or {}).get("findings", [])})
        if (results["param.c"][0] == 1 and "L11" in results["param.c"][1]
                and results["ret.c"][0] == 1 and "L11" in results["ret.c"][1]
                and results["init.c"][0] == 1 and "L11" in results["init.c"][1]
                and results["decl_ok.c"][0] == 0 and "L11" not in results["decl_ok.c"][1]):
            print("PASS L11-struct-param-regression: 参数/返回/初始化均拦截且字段声明不误报")
        else:
            failures.append(f"L11-struct-param-regression: {results}")
            print("FAIL L11-struct-param-regression")

    # 回归 3：R17 缺 clocks/depends 与字段填 banana 全拦截，合法 8 字段放行
    extra_checks += 1
    with tempfile.TemporaryDirectory() as td:
        r17_bad = [
            ("no_clk_dep.c", "/* === LH32 MANIFEST ===\nmodule: ok_mod\ntrack: lhl-api\nmcu: LH32M0G314\nmanual: RM PreB §12\npins: (none)\nvectors: (none)\n=== END MANIFEST === */\nvoid f(void) {}\n"),
            ("banana_all.c", "/* === LH32 MANIFEST ===\nmodule: banana\ntrack: lhl-api\nmcu: banana\nmanual: banana\npins: banana\nvectors: banana\nclocks: banana\ndepends: banana\n=== END MANIFEST === */\nvoid f(void) {}\n"),
            ("bad_mcu.c", "/* === LH32 MANIFEST ===\nmodule: m\ntrack: lhl-api\nmcu: STM32F103\nmanual: RM §1\npins: (none)\nvectors: (none)\nclocks: default HSI\ndepends: (none)\n=== END MANIFEST === */\nvoid f(void) {}\n"),
            ("bad_pins.c", "/* === LH32 MANIFEST ===\nmodule: m\ntrack: lhl-api\nmcu: LH32M0G314\nmanual: RM §1\npins: banana\nvectors: (none)\nclocks: default HSI\ndepends: (none)\n=== END MANIFEST === */\nvoid f(void) {}\n"),
            ("bad_vecs.c", "/* === LH32 MANIFEST ===\nmodule: m\ntrack: lhl-api\nmcu: LH32M0G314\nmanual: RM §1\npins: (none)\nvectors: banana\nclocks: default HSI\ndepends: (none)\n=== END MANIFEST === */\nvoid f(void) {}\n"),
            ("bad_clk.c", "/* === LH32 MANIFEST ===\nmodule: m\ntrack: lhl-api\nmcu: LH32M0G314\nmanual: RM §1\npins: (none)\nvectors: (none)\nclocks: banana\ndepends: (none)\n=== END MANIFEST === */\nvoid f(void) {}\n"),
            ("bad_dep.c", "/* === LH32 MANIFEST ===\nmodule: m\ntrack: lhl-api\nmcu: LH32M0G314\nmanual: RM §1\npins: (none)\nvectors: (none)\nclocks: default HSI\ndepends: banana\n=== END MANIFEST === */\nvoid f(void) {}\n"),
        ]
        bad_res = []
        for fn, content in r17_bad:
            fp = os.path.join(td, fn)
            with open(fp, "w", encoding="utf-8") as fh:
                fh.write(content)
            rc, rep, _ = run_validator([fp], extra=("--strict",))
            hit = {f["rule"] for f in (rep or {}).get("findings", [])}
            if not (rc == 1 and "R17" in hit):
                bad_res.append((fn, rc, sorted(hit)))
        ok_fp = os.path.join(td, "valid8.c")
        with open(ok_fp, "w", encoding="utf-8") as fh:
            fh.write("/* === LH32 MANIFEST ===\nmodule: ok_mod\ntrack: lhl-api\nmcu: LH32M0G314\nmanual: 手册未载\npins: (none)\nvectors: HardFault_Handler\nclocks: (none)\ndepends: (none)\n=== END MANIFEST === */\nvoid f(void) {}\n")
        rc_ok, rep_ok, _ = run_validator([ok_fp], extra=("--strict",))
        hit_ok = {f["rule"] for f in (rep_ok or {}).get("findings", [])}
        if not bad_res and rc_ok == 0 and "R17" not in hit_ok:
            print("PASS R17-banana-and-missing-clocks-depends: 缺项与占位值全拦截，合法 8 字段放行")
        else:
            failures.append(f"R17-banana-and-missing-clocks-depends: bad={bad_res} ok={(rc_ok, sorted(hit_ok))}")
            print("FAIL R17-banana-and-missing-clocks-depends")

    # 回归 4：L15 三元左右分支、!/~ 一元取反、逗号裸丢弃全拦截，合法写法不误报
    extra_checks += 1
    with tempfile.TemporaryDirectory() as td:
        l15_bad = [
            ("tern_l.c", "void f(int c) { c ? LHL_DAC_Init(0) : 0; }\n"),
            ("tern_r.c", "void f(int c) { c ? 0 : LHL_DAC_Init(0); }\n"),
            ("not.c", "void f(void) { !LHL_DAC_Init(0); }\n"),
            ("bitnot.c", "void f(void) { ~LHL_DAC_Init(0); }\n"),
            ("comma_l.c", "void f(void) { LHL_DAC_Init(0), LHL_DAC_Start(); }\n"),
            ("comma_paren.c", "void f(void) { int x = (LHL_DAC_Init(0), 0); (void)x; }\n"),
            ("if_body_not.c", "void f(int c) { if (c) !LHL_DAC_Init(0); }\n"),
        ]
        l15_ok = [
            ("if_not.c", "void f(void) { if (!LHL_DAC_Init(0)) {} }\n"),
            ("if_tern.c", "void f(int c) { if (c ? LHL_DAC_Init(0) : LHL_OK) {} }\n"),
            ("ret_tern.c", "int f(int c) { return c ? LHL_DAC_Init(0) : LHL_OK; }\n"),
            ("arg_ok.c", "void f(void) { check(LHL_DAC_Init(0), 1); }\n"),
            ("assign_tern_ok.c", "void f(int c) { int st = c ? LHL_DAC_Init(0) : LHL_OK; if (st != LHL_OK) {} }\n"),
        ]
        bad_miss = []
        for fn, content in l15_bad:
            fp = os.path.join(td, fn)
            with open(fp, "w", encoding="utf-8") as fh:
                fh.write(content)
            rc, rep, _ = run_validator([fp])
            hit = {f["rule"] for f in (rep or {}).get("findings", [])}
            if not (rc == 1 and "L15" in hit):
                bad_miss.append((fn, rc, sorted(hit)))
        ok_fp_hits = []
        for fn, content in l15_ok:
            fp = os.path.join(td, fn)
            with open(fp, "w", encoding="utf-8") as fh:
                fh.write(content)
            rc, rep, _ = run_validator([fp])
            hit = {f["rule"] for f in (rep or {}).get("findings", [])}
            if "L15" in hit:
                ok_fp_hits.append((fn, rc, sorted(hit)))
        if not bad_miss and not ok_fp_hits:
            print("PASS L15-ternary-unary-comma-bypasses: 三元/取反/逗号全拦截且合法检查不误报")
        else:
            failures.append(f"L15-ternary-unary-comma-bypasses: bad_miss={bad_miss} ok_fp={ok_fp_hits}")
            print("FAIL L15-ternary-unary-comma-bypasses")

    # 回归 5：L6 原型+调用、头文件 static inline、#define 宏、__attribute__ 原型不误报
    extra_checks += 1
    with tempfile.TemporaryDirectory() as td:
        # 5a) app.h 原型 + main.c 调用 + app_inline.h static inline
        d_ok = os.path.join(td, "ok_l6")
        os.makedirs(d_ok, exist_ok=True)
        with open(os.path.join(d_ok, "app.h"), "w", encoding="utf-8") as fh:
            fh.write(
                "void LHL_AppWrapper(void);\n"
                "static inline void MIO_InlineWrap(void) {}\n"
                "#define MIO_WRAP(x) ((x) + 1)\n"
                "__attribute__((weak)) void LHL_WeakHook(void);\n"
            )
        with open(os.path.join(d_ok, "main.c"), "w", encoding="utf-8") as fh:
            fh.write(
                "#include \"app.h\"\n"
                "extern void LHL_ExtFn(void);\n"
                "void f(void) {\n"
                "    void LHL_LocalProto(void);\n"
                "    LHL_AppWrapper();\n"
                "    MIO_InlineWrap();\n"
                "    int a = MIO_WRAP(1);\n"
                "    LHL_WeakHook();\n"
                "    LHL_ExtFn();\n"
                "    LHL_LocalProto();\n"
                "    (void)a;\n"
                "}\n"
            )
        rc_ok, rep_ok, _ = run_validator([d_ok])
        hit_ok = [f for f in (rep_ok or {}).get("findings", []) if f["rule"] == "L6"]
        # 5b) 纯编造未声明 API 仍报 L6
        f_bad = os.path.join(td, "bad_fab.c")
        with open(f_bad, "w", encoding="utf-8") as fh:
            fh.write("void f(void) { LHL_NoSuchApi(0); }\n")
        rc_bad, rep_bad, _ = run_validator([f_bad])
        hit_bad = [f for f in (rep_bad or {}).get("findings", []) if f["rule"] == "L6"]
        if not hit_ok and rc_ok == 0 and hit_bad and rc_bad == 1:
            print("PASS L6-proto-and-call-and-inline-no-fp: 原型/inline/宏/属性不误报，编造 API 仍拦截")
        else:
            failures.append(f"L6-proto-and-call-and-inline-no-fp: ok={(rc_ok, hit_ok)} bad={(rc_bad, hit_bad)}")
            print("FAIL L6-proto-and-call-and-inline-no-fp")

    # 回归 6：R11 未 include 例程配置入口头 lh32m0xx_lhl.h、注释/#if 0 假 include、static fputc 全拦截，间接 include / 非 static fputc 放行
    extra_checks += 1
    with tempfile.TemporaryDirectory() as td:
        def _run_dir(name, files):
            dd = os.path.join(td, name)
            os.makedirs(dd, exist_ok=True)
            for fn, txt in files.items():
                with open(os.path.join(dd, fn), "w", encoding="utf-8") as fh:
                    fh.write(txt)
            _, rep, _ = run_validator([dd])
            return {f["rule"] for f in (rep or {}).get("findings", [])}
        h_uninc = _run_dir("uninc", {
            "main.c": "int main(void) { LHL_IWDG_Stop(); printf(\"x\"); while (1) {} }\n",
            "lh32m0xx_lhl.h": "#define LHL_UART_PRINTF pUART0\n",
        })
        h_fakeinc = _run_dir("fakeinc", {
            "main.c": "/* #include \"lh32m0xx_lhl.h\" */\n#if 0\n#include \"lh32m0xx_lhl.h\"\n#endif\nint main(void) { LHL_IWDG_Stop(); printf(\"x\"); while (1) {} }\n",
            "lh32m0xx_lhl.h": "#define LHL_UART_PRINTF pUART0\n",
        })
        h_static = _run_dir("static_fp", {
            "main.c": "static int fputc(int ch, void *f) { return ch; }\nint main(void) { LHL_IWDG_Stop(); printf(\"x\"); while (1) {} }\n",
        })
        h_indirect = _run_dir("indirect", {
            "main.c": "#include \"board.h\"\nint main(void) { LHL_IWDG_Stop(); printf(\"x\"); while (1) {} }\n",
            "board.h": "#include \"lh32m0xx_lhl.h\"\n",
            "lh32m0xx_lhl.h": "#define LHL_UART_PRINTF pUART0\n",
        })
        h_extfp = _run_dir("ext_fp", {
            "main.c": "int fputc(int ch, void *f) { return ch; }\nint main(void) { LHL_IWDG_Stop(); printf(\"x\"); while (1) {} }\n",
        })
        if ("R11" in h_uninc and "R11" in h_fakeinc and "R11" in h_static
                and "R11" not in h_indirect and "R11" not in h_extfp):
            print("PASS R11-unincluded-umbrella-and-static-fputc: 未/假 include 及 static fputc 全拦截，合法写法放行")
        else:
            failures.append(f"R11-unincluded-umbrella-and-static-fputc: uninc={h_uninc} fake={h_fakeinc} static={h_static} indirect={h_indirect} ext={h_extfp}")
            print("FAIL R11-unincluded-umbrella-and-static-fputc")

    # 回归 7：evals 运行器严格拦截缺失 context_assumptions/pressures 及子串假版本 ".2.1"
    extra_checks += 1
    base_item = {
        "id": "S1", "category": "discipline-pressure",
        "pressures": ["time-urgency"],
        "skills": ["lh32m0g3xx"], "query": "q",
        "context_assumptions": {"has_inc": True},
        "expected_behavior": ["e1"], "forbidden_rationalizations": ["f1"],
    }
    no_ctx_item = dict(base_item)
    no_ctx_item.pop("context_assumptions")
    empty_p_item = dict(base_item, pressures=[])
    bad_no_ctx = {"skill": "lh32m0g3xx", "version": "1.2.5", "description": "d", "evaluations": [no_ctx_item]}
    bad_empty_p = {"skill": "lh32m0g3xx", "version": "1.2.5", "description": "d", "evaluations": [empty_p_item]}
    v_sub_ok, _ = run_eval_checks.validate_version_sync(".2.5", "lh32m0g3xx-validator 1.2.5\n")
    v_emp_ok, _ = run_eval_checks.validate_version_sync("", "lh32m0g3xx-validator 1.2.5\n")
    v_exact_ok, _ = run_eval_checks.validate_version_sync("1.2.5", "lh32m0g3xx-validator 1.2.5\n")
    if (run_eval_checks.validate_evals_data(bad_no_ctx, "lh32m0g3xx")
            and run_eval_checks.validate_evals_data(bad_empty_p, "lh32m0g3xx")
            and not v_sub_ok and not v_emp_ok and v_exact_ok):
        print("PASS evals-runner-strict-version-and-fields: 缺失 context/pressures 与子串假版本全拦截")
    else:
        failures.append(f"evals-runner-strict-version-and-fields: sub={v_sub_ok} emp={v_emp_ok} exact={v_exact_ok}")
        print("FAIL evals-runner-strict-version-and-fields")

    # 回归 8：L15 括号内复合表达式（三元/逗号/未读赋值/取反）全拦截，合法写法放行
    extra_checks += 1
    with tempfile.TemporaryDirectory() as td:
        p_bad = [
            ("p_tern_l.c", "void f(int x) { (x ? LHL_DAC_Init(0) : 0); }\n"),
            ("p_tern_r.c", "void f(int x) { (x ? 0 : LHL_DAC_Init(0)); }\n"),
            ("p_comma_r.c", "void f(void) { (g(1), LHL_DAC_Init(0)); }\n"),
            ("p_assign_unused.c", "void f(void) { int st = 0; (st = LHL_DAC_Init(0)); }\n"),
            ("p_assign_void.c", "void f(void) { int st = 0; (st = LHL_DAC_Init(0)); (void)st; }\n"),
            ("p_not.c", "void f(void) { (!LHL_DAC_Init(0)); }\n"),
            ("p_comma_assign_unused.c", "void f(void) { int st = 0; (g(1), (st = LHL_DAC_Init(0))); }\n"),
            ("p_tern_in_comma_assign.c", "void f(int x) { int st = ((x ? LHL_DAC_Init(0) : 0), 1); if (st) {} }\n"),
        ]
        p_ok = [
            ("p_assign_checked.c", "void f(void) { int st = 0; (st = LHL_DAC_Init(0)); if (st != LHL_OK) {} }\n"),
            ("p_comma_assigned_ok.c", "void f(void) { int st = (g(1), LHL_DAC_Init(0)); if (st != LHL_OK) {} }\n"),
            ("p_if_tern_ok.c", "void f(int x) { if ((x ? LHL_DAC_Init(0) : LHL_OK) != LHL_OK) {} }\n"),
            ("p_ret_tern_ok.c", "int f(int x) { return (x ? LHL_DAC_Init(0) : LHL_OK); }\n"),
        ]
        miss = []
        for fn, content in p_bad:
            fp = os.path.join(td, fn)
            with open(fp, "w", encoding="utf-8") as fh:
                fh.write(content)
            rc, rep, _ = run_validator([fp])
            hit = {f["rule"] for f in (rep or {}).get("findings", [])}
            if not (rc == 1 and "L15" in hit):
                miss.append((fn, rc, sorted(hit)))
        fps = []
        for fn, content in p_ok:
            fp = os.path.join(td, fn)
            with open(fp, "w", encoding="utf-8") as fh:
                fh.write(content)
            rc, rep, _ = run_validator([fp])
            hit = {f["rule"] for f in (rep or {}).get("findings", [])}
            if "L15" in hit:
                fps.append((fn, rc, sorted(hit)))
        if not miss and not fps:
            print("PASS L15-parenthesized-compound-expressions: 括号内三元/逗号/未读赋值/取反全拦截且合法放行")
        else:
            failures.append(f"L15-parenthesized-compound-expressions: miss={miss} fps={fps}")
            print("FAIL L15-parenthesized-compound-expressions")

    # 回归 9：startup 同 tier 工具链偏好优先于 depth，且单文件不被无关子目录 .ewp 误判
    extra_checks += 1
    with tempfile.TemporaryDirectory() as td:
        def _mk_st(path, qspi):
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as fh:
                fh.write("    DCD __initial_sp\n    DCD Reset_Handler\n" +
                         "".join(f"    DCD IRQ{i}_Handler\n" for i in range(10)) +
                         f"    DCD {qspi}\n")
        p1 = os.path.join(td, "pref_vs_depth")
        _mk_st(os.path.join(p1, "IAR", "startup_lh32m0g3x.s"), "QSPI_IRQHandler")
        _mk_st(os.path.join(p1, "Device", "LH32M0G3x", "KEIL", "startup_lh32m0g3x.s"), "QSPI_IRQHandlern")
        os.makedirs(os.path.join(p1, "KEIL"), exist_ok=True)
        with open(os.path.join(p1, "KEIL", "app.uvprojx"), "w", encoding="utf-8") as fh:
            fh.write("<p/>\n")
        with open(os.path.join(p1, "it.c"), "w", encoding="utf-8") as fh:
            fh.write("void QSPI_IRQHandlern(void) {}\n")
        rc1, rep1, _ = run_validator([p1], inc=None, use_default_startup=False)
        ok1 = (rc1 == 0 and os.path.basename(os.path.dirname(rep1.get("startup", ""))) == "KEIL")

        p2 = os.path.join(td, "single_subdir_ewp")
        _mk_st(os.path.join(p2, "Device", "LH32M0G3x", "KEIL", "startup_lh32m0g3x.s"), "QSPI_IRQHandlern")
        _mk_st(os.path.join(p2, "Device", "LH32M0G3x", "IAR", "startup_lh32m0g3x.s"), "QSPI_IRQHandler")
        os.makedirs(os.path.join(p2, "other_demo", "IAR"), exist_ok=True)
        with open(os.path.join(p2, "other_demo", "IAR", "demo.ewp"), "w", encoding="utf-8") as fh:
            fh.write("<p/>\n")
        f_main = os.path.join(p2, "main.c")
        with open(f_main, "w", encoding="utf-8") as fh:
            fh.write("void QSPI_IRQHandlern(void) {}\nint main(void) { LHL_IWDG_Stop(); while (1) {} }\n")
        rc2, rep2, _ = run_validator([f_main], inc=None, use_default_startup=False)
        ok2 = (rc2 == 0 and os.path.basename(os.path.dirname(rep2.get("startup", ""))) == "KEIL")

        if ok1 and ok2:
            print("PASS startup-pref-over-depth-and-single-file-subdir-isolation: 偏好优先于深度且单文件隔离无关子目录 .ewp")
        else:
            failures.append(f"startup-pref-over-depth-and-single-file-subdir-isolation: ok={(ok1, ok2)} r1={(rc1, rep1.get('startup'))} r2={(rc2, rep2.get('startup'))}")
            print("FAIL startup-pref-over-depth-and-single-file-subdir-isolation")

    # 回归 10：R17 (none) 混写、严格文件头位置（含无函数/变量前）及双块拦截
    extra_checks += 1
    with tempfile.TemporaryDirectory() as td:
        r17_cases = [
            ("mix_pins.c", "/* === LH32 MANIFEST ===\nmodule: m\ntrack: lhl-api\nmcu: LH32M0G314\nmanual: RM §1\npins: (none) P0.0\nvectors: (none)\nclocks: (none)\ndepends: (none)\n=== END MANIFEST === */\nvoid f(void) {}\n"),
            ("mix_clk.c", "/* === LH32 MANIFEST ===\nmodule: m\ntrack: lhl-api\nmcu: LH32M0G314\nmanual: RM §1\npins: (none)\nvectors: (none)\nclocks: (none) default HSI\ndepends: (none)\n=== END MANIFEST === */\nvoid f(void) {}\n"),
            ("after_vars_nofn.c", "int g_a = 1;\n/* === LH32 MANIFEST ===\nmodule: m\ntrack: lhl-api\nmcu: LH32M0G314\nmanual: RM §1\npins: (none)\nvectors: (none)\nclocks: (none)\ndepends: (none)\n=== END MANIFEST === */\n"),
            ("after_inc.c", "#include <stdint.h>\nint g_a = 1;\n/* === LH32 MANIFEST ===\nmodule: m\ntrack: lhl-api\nmcu: LH32M0G314\nmanual: RM §1\npins: (none)\nvectors: (none)\nclocks: (none)\ndepends: (none)\n=== END MANIFEST === */\nvoid f(void) {}\n"),
            ("dual.c", "/* === LH32 MANIFEST ===\nmodule: m1\ntrack: lhl-api\nmcu: LH32M0G314\nmanual: RM §1\npins: (none)\nvectors: (none)\nclocks: (none)\ndepends: (none)\n=== END MANIFEST === */\n/* === LH32 MANIFEST ===\nmodule: m2\ntrack: lhl-api\nmcu: LH32M0G314\nmanual: RM §1\npins: (none)\nvectors: (none)\nclocks: (none)\ndepends: (none)\n=== END MANIFEST === */\nvoid f(void) {}\n"),
        ]
        bad_r17 = []
        for fn, txt in r17_cases:
            fp = os.path.join(td, fn)
            with open(fp, "w", encoding="utf-8") as fh:
                fh.write(txt)
            rc, rep, _ = run_validator([fp], extra=("--strict",))
            hit = {f["rule"] for f in (rep or {}).get("findings", [])}
            if not (rc == 1 and "R17" in hit):
                bad_r17.append((fn, rc, sorted(hit)))
        if not bad_r17:
            print("PASS R17-none-mix-position-and-dual-blocks: 混写/代码后置/双块均拦截 R17")
        else:
            failures.append(f"R17-none-mix-position-and-dual-blocks: {bad_r17}")
            print("FAIL R17-none-mix-position-and-dual-blocks")

    # 回归 11：L6 未 #include 头文件符号仍拦截，间接 include 放行，后置 __attribute__((weak)) 不误报
    extra_checks += 1
    with tempfile.TemporaryDirectory() as td:
        d_uninc = os.path.join(td, "uninc_l6")
        os.makedirs(d_uninc, exist_ok=True)
        with open(os.path.join(d_uninc, "uninc.h"), "w", encoding="utf-8") as fh:
            fh.write(
                "void LHL_UnincFn(void);\n"
                "static inline void MIO_UnincInline(void) {}\n"
                "#define MIO_UNINC_MAC(x) (x)\n"
            )
        with open(os.path.join(d_uninc, "main.c"), "w", encoding="utf-8") as fh:
            fh.write("void f(void) { LHL_UnincFn(); MIO_UnincInline(); int a = MIO_UNINC_MAC(1); (void)a; }\n")
        rc_u, rep_u, _ = run_validator([d_uninc])
        l6_u = [f for f in (rep_u or {}).get("findings", []) if f["rule"] == "L6"]

        d_ind = os.path.join(td, "ind_l6")
        os.makedirs(d_ind, exist_ok=True)
        with open(os.path.join(d_ind, "leaf.h"), "w", encoding="utf-8") as fh:
            fh.write("void LHL_LeafFn(void) __attribute__((weak));\n")
        with open(os.path.join(d_ind, "mid.h"), "w", encoding="utf-8") as fh:
            fh.write("#include \"leaf.h\"\n")
        with open(os.path.join(d_ind, "main.c"), "w", encoding="utf-8") as fh:
            fh.write("#include \"mid.h\"\nvoid LHL_LocalWeak(void) __attribute__((weak));\nvoid f(void) { LHL_LeafFn(); LHL_LocalWeak(); }\n")
        rc_i, rep_i, _ = run_validator([d_ind])
        l6_i = [f for f in (rep_i or {}).get("findings", []) if f["rule"] == "L6"]

        if rc_u == 1 and len(l6_u) == 3 and rc_i == 0 and not l6_i:
            print("PASS L6-unincluded-header-and-trailing-weak-attr: 未 include 全拦截，间接 include 与后置 weak 放行")
        else:
            failures.append(f"L6-unincluded-header-and-trailing-weak-attr: uninc={(rc_u, l6_u)} ind={(rc_i, l6_i)}")
            print("FAIL L6-unincluded-header-and-trailing-weak-attr")

    # 回归 12：L15 (void)st, g(1); 等逗号假消费全拦截，真实检查仍放行
    extra_checks += 1
    with tempfile.TemporaryDirectory() as td:
        v_bad = [
            ("v_comma_l.c", "void f(void) { int st = LHL_DAC_Init(0); (void)st, g(1); }\n"),
            ("v_comma_r.c", "void f(void) { int st = LHL_DAC_Init(0); g(1), (void)st; }\n"),
            ("v_paren.c", "void f(void) { int st = LHL_DAC_Init(0); ((void)st); }\n"),
            ("v_if_comma.c", "void f(void) { int st = LHL_DAC_Init(0); if ((void)st, 1) {} }\n"),
        ]
        miss_v = []
        for fn, txt in v_bad:
            fp = os.path.join(td, fn)
            with open(fp, "w", encoding="utf-8") as fh:
                fh.write(txt)
            rc, rep, _ = run_validator([fp])
            hit = {f["rule"] for f in (rep or {}).get("findings", [])}
            if not (rc == 1 and "L15" in hit):
                miss_v.append((fn, rc, sorted(hit)))
        f_ok = os.path.join(td, "v_checked.c")
        with open(f_ok, "w", encoding="utf-8") as fh:
            fh.write("void f(void) { int st = LHL_DAC_Init(0); (void)st; if (st != LHL_OK) {} }\n")
        rc_ok, rep_ok, _ = run_validator([f_ok])
        hit_ok = {f["rule"] for f in (rep_ok or {}).get("findings", [])}
        if not miss_v and "L15" not in hit_ok:
            print("PASS L15-void-var-comma-bypass: (void)st 逗号/括号假消费全拦截且真实检查放行")
        else:
            failures.append(f"L15-void-var-comma-bypass: miss={miss_v} ok={(rc_ok, sorted(hit_ok))}")
            print("FAIL L15-void-var-comma-bypass")

    # 回归 13：R17 孤立 '-' 混写及 manual/mcu 的 (none) 混写拦截，合法连字符不误报
    extra_checks += 1
    with tempfile.TemporaryDirectory() as td:
        r17_bad_mix = [
            ("dash_pins.c", "/* === LH32 MANIFEST ===\nmodule: m\ntrack: lhl-api\nmcu: LH32M0G314\nmanual: RM §1\npins: - P0.0\nvectors: (none)\nclocks: (none)\ndepends: (none)\n=== END MANIFEST === */\nvoid f(void) {}\n"),
            ("dash_clk.c", "/* === LH32 MANIFEST ===\nmodule: m\ntrack: lhl-api\nmcu: LH32M0G314\nmanual: RM §1\npins: (none)\nvectors: (none)\nclocks: - default HSI\ndepends: (none)\n=== END MANIFEST === */\nvoid f(void) {}\n"),
            ("none_manual.c", "/* === LH32 MANIFEST ===\nmodule: m\ntrack: lhl-api\nmcu: LH32M0G314\nmanual: (none) RM §1\npins: (none)\nvectors: (none)\nclocks: (none)\ndepends: (none)\n=== END MANIFEST === */\nvoid f(void) {}\n"),
            ("none_mcu.c", "/* === LH32 MANIFEST ===\nmodule: m\ntrack: lhl-api\nmcu: (none) LH32M0G314\nmanual: RM §1\npins: (none)\nvectors: (none)\nclocks: (none)\ndepends: (none)\n=== END MANIFEST === */\nvoid f(void) {}\n"),
        ]
        bad_m = []
        for fn, txt in r17_bad_mix:
            fp = os.path.join(td, fn)
            with open(fp, "w", encoding="utf-8") as fh:
                fh.write(txt)
            rc, rep, _ = run_validator([fp], extra=("--strict",))
            hit = {f["rule"] for f in (rep or {}).get("findings", [])}
            if not (rc == 1 and "R17" in hit):
                bad_m.append((fn, rc, sorted(hit)))
        f_ok_dash = os.path.join(td, "ok_dash.c")
        with open(f_ok_dash, "w", encoding="utf-8") as fh:
            fh.write("/* === LH32 MANIFEST ===\nmodule: ok_m\ntrack: lhl-api\nmcu: LH32M0G314\nmanual: RM PreB §13.3.1-13.3.2\npins: LOOPN (Loop-, ANALOG)\nvectors: (none)\nclocks: (none)\ndepends: (none)\n=== END MANIFEST === */\nvoid f(void) {}\n")
        rc_ok, rep_ok, _ = run_validator([f_ok_dash], extra=("--strict",))
        hit_ok = {f["rule"] for f in (rep_ok or {}).get("findings", [])}
        if not bad_m and rc_ok == 0 and "R17" not in hit_ok:
            print("PASS R17-dash-and-all-fields-none-mix: 孤立 '-' 与 manual/mcu 混写全拦截且连字符不误报")
        else:
            failures.append(f"R17-dash-and-all-fields-none-mix: bad={bad_m} ok={(rc_ok, sorted(hit_ok))}")
            print("FAIL R17-dash-and-all-fields-none-mix")

    # 回归 14：L6 宏替换体编造调用拦截 + 同名头隔离与不存在路径不回退 basename
    extra_checks += 1
    with tempfile.TemporaryDirectory() as td:
        f_mac = os.path.join(td, "mac_fake.c")
        with open(f_mac, "w", encoding="utf-8") as fh:
            fh.write("#define LHL_Wrap() LHL_RealFake()\nvoid f(void) { LHL_Wrap(); }\n")
        rc_m, rep_m, _ = run_validator([f_mac])
        l6_m = [f for f in (rep_m or {}).get("findings", []) if f["rule"] == "L6"]

        d_bn = os.path.join(td, "bn_iso")
        os.makedirs(os.path.join(d_bn, "a"), exist_ok=True)
        os.makedirs(os.path.join(d_bn, "b"), exist_ok=True)
        with open(os.path.join(d_bn, "a", "foo.h"), "w", encoding="utf-8") as fh:
            fh.write("void LHL_FromA(void);\n")
        with open(os.path.join(d_bn, "b", "foo.h"), "w", encoding="utf-8") as fh:
            fh.write("void LHL_FromB(void);\n")
        with open(os.path.join(d_bn, "b", "use_bad.c"), "w", encoding="utf-8") as fh:
            fh.write("#include \"foo.h\"\nvoid f(void) { LHL_FromA(); }\n")
        with open(os.path.join(d_bn, "noexist.c"), "w", encoding="utf-8") as fh:
            fh.write("#include \"no_such_dir/foo.h\"\nvoid g(void) { LHL_FromA(); }\n")
        with open(os.path.join(d_bn, "b", "use_ok.c"), "w", encoding="utf-8") as fh:
            fh.write("#include \"../a/foo.h\"\n#define MIO_OK(x) ((x)+1)\nvoid h(void) { LHL_FromA(); int z = MIO_OK(1); (void)z; }\n")
        rc_bn, rep_bn, _ = run_validator([d_bn])
        l6_bn_files = sorted(os.path.basename(f["file"]) for f in (rep_bn or {}).get("findings", []) if f["rule"] == "L6")

        if rc_m == 1 and l6_m and rc_bn == 1 and l6_bn_files == ["noexist.c", "use_bad.c"]:
            print("PASS L6-macro-body-and-header-path-resolution: 宏体编造/同名头冲突/不存在路径全拦截且相对路径放行")
        else:
            failures.append(f"L6-macro-body-and-header-path-resolution: mac={(rc_m, l6_m)} bn={(rc_bn, l6_bn_files)}")
            print("FAIL L6-macro-body-and-header-path-resolution")

    # 回归 15：startup EWARM/MDK-ARM 归一化偏好映射（深层匹配优于浅层不匹配）
    extra_checks += 1
    with tempfile.TemporaryDirectory() as td:
        def _mk_s2(path, qspi):
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as fh:
                fh.write("    DCD __initial_sp\n    DCD Reset_Handler\n" +
                         "".join(f"    DCD IRQ{i}_Handler\n" for i in range(10)) +
                         f"    DCD {qspi}\n")
        p_ew = os.path.join(td, "proj_ewarm")
        _mk_s2(os.path.join(p_ew, "KEIL", "startup_lh32m0g3x.s"), "QSPI_IRQHandlern")
        _mk_s2(os.path.join(p_ew, "Device", "LH32M0G3x", "EWARM", "startup_lh32m0g3x.s"), "QSPI_IRQHandler")
        with open(os.path.join(p_ew, "app.ewp"), "w", encoding="utf-8") as fh:
            fh.write("<p/>\n")
        with open(os.path.join(p_ew, "it.c"), "w", encoding="utf-8") as fh:
            fh.write("void QSPI_IRQHandler(void) {}\n")
        rc_ew, rep_ew, _ = run_validator([p_ew], inc=None, use_default_startup=False)

        p_mdk = os.path.join(td, "proj_mdk")
        _mk_s2(os.path.join(p_mdk, "IAR", "startup_lh32m0g3x.s"), "QSPI_IRQHandler")
        _mk_s2(os.path.join(p_mdk, "Device", "LH32M0G3x", "MDK-ARM", "startup_lh32m0g3x.s"), "QSPI_IRQHandlern")
        with open(os.path.join(p_mdk, "app.uvprojx"), "w", encoding="utf-8") as fh:
            fh.write("<p/>\n")
        with open(os.path.join(p_mdk, "it.c"), "w", encoding="utf-8") as fh:
            fh.write("void QSPI_IRQHandlern(void) {}\n")
        rc_mdk, rep_mdk, _ = run_validator([p_mdk], inc=None, use_default_startup=False)

        ok_ew = (rc_ew == 0 and os.path.basename(os.path.dirname(rep_ew.get("startup", ""))).upper() == "EWARM")
        ok_mdk = (rc_mdk == 0 and os.path.basename(os.path.dirname(rep_mdk.get("startup", ""))).upper() == "MDK-ARM")
        if ok_ew and ok_mdk:
            print("PASS startup-ewarm-and-mdk-arm-preference: EWARM 与 MDK-ARM 深层偏好均优先于浅层异构")
        else:
            failures.append(f"startup-ewarm-and-mdk-arm-preference: ew={(rc_ew, rep_ew.get('startup'))} mdk={(rc_mdk, rep_mdk.get('startup'))}")
            print("FAIL startup-ewarm-and-mdk-arm-preference")

    # 回归 16：L15 (void)(1, st); 等括号内逗号强转假消费全拦截
    extra_checks += 1
    with tempfile.TemporaryDirectory() as td:
        vc_bad = [
            ("vp1.c", "void f(void) { int st = LHL_DAC_Init(0); (void)(1, st); }\n"),
            ("vp2.c", "void f(void) { int st = LHL_DAC_Init(0); (void)(st, g(1)); }\n"),
            ("vp3.c", "void f(void) { int st = LHL_DAC_Init(0); ((void)(1, st)); }\n"),
        ]
        miss_vc = []
        for fn, txt in vc_bad:
            fp = os.path.join(td, fn)
            with open(fp, "w", encoding="utf-8") as fh:
                fh.write(txt)
            rc, rep, _ = run_validator([fp])
            hit = {f["rule"] for f in (rep or {}).get("findings", [])}
            if not (rc == 1 and "L15" in hit):
                miss_vc.append((fn, rc, sorted(hit)))
        f_ok_vc = os.path.join(td, "vp_ok.c")
        with open(f_ok_vc, "w", encoding="utf-8") as fh:
            fh.write("void f(void) { int st = LHL_DAC_Init(0); (void)(1, st); if (st != LHL_OK) {} }\n")
        rc_ok_vc, rep_ok_vc, _ = run_validator([f_ok_vc])
        hit_ok_vc = {f["rule"] for f in (rep_ok_vc or {}).get("findings", [])}
        if not miss_vc and "L15" not in hit_ok_vc:
            print("PASS L15-void-paren-comma-bypass: (void)(1, st) 等复合强转全拦截且真实检查放行")
        else:
            failures.append(f"L15-void-paren-comma-bypass: miss={miss_vc} ok={(rc_ok_vc, sorted(hit_ok_vc))}")
            print("FAIL L15-void-paren-comma-bypass")

    # 回归 17：R17 斜杠/竖线/顿号分隔符 (none)/none/- 混写拦截且合法斜杠/连字符放行
    extra_checks += 1
    with tempfile.TemporaryDirectory() as td:
        r17_sp_bad = [
            ("sp_none_slash.c", "/* === LH32 MANIFEST ===\nmodule: m\ntrack: lhl-api\nmcu: LH32M0G314\nmanual: RM §1\npins: none/P0.0\nvectors: (none)\nclocks: (none)\ndepends: (none)\n=== END MANIFEST === */\nvoid f(void) {}\n"),
            ("sp_dash_slash.c", "/* === LH32 MANIFEST ===\nmodule: m\ntrack: lhl-api\nmcu: LH32M0G314\nmanual: RM §1\npins: -/P0.0\nvectors: (none)\nclocks: (none)\ndepends: (none)\n=== END MANIFEST === */\nvoid f(void) {}\n"),
            ("sp_none_pipe.c", "/* === LH32 MANIFEST ===\nmodule: m\ntrack: lhl-api\nmcu: LH32M0G314\nmanual: RM §1\npins: none|P0.0\nvectors: (none)\nclocks: (none)\ndepends: (none)\n=== END MANIFEST === */\nvoid f(void) {}\n"),
            ("sp_pin_slash_none.c", "/* === LH32 MANIFEST ===\nmodule: m\ntrack: lhl-api\nmcu: LH32M0G314\nmanual: RM §1\npins: P0.0/none\nvectors: (none)\nclocks: (none)\ndepends: (none)\n=== END MANIFEST === */\nvoid f(void) {}\n"),
            ("sp_pin_pipe_dash.c", "/* === LH32 MANIFEST ===\nmodule: m\ntrack: lhl-api\nmcu: LH32M0G314\nmanual: RM §1\npins: P0.0|-\nvectors: (none)\nclocks: (none)\ndepends: (none)\n=== END MANIFEST === */\nvoid f(void) {}\n"),
            ("sp_clk_dash_pipe.c", "/* === LH32 MANIFEST ===\nmodule: m\ntrack: lhl-api\nmcu: LH32M0G314\nmanual: RM §1\npins: (none)\nvectors: (none)\nclocks: -|HSI\ndepends: (none)\n=== END MANIFEST === */\nvoid f(void) {}\n"),
            ("sp_man_none_slash.c", "/* === LH32 MANIFEST ===\nmodule: m\ntrack: lhl-api\nmcu: LH32M0G314\nmanual: none/RM §1\npins: (none)\nvectors: (none)\nclocks: (none)\ndepends: (none)\n=== END MANIFEST === */\nvoid f(void) {}\n"),
            ("sp_dunhao.c", "/* === LH32 MANIFEST ===\nmodule: m\ntrack: lhl-api\nmcu: LH32M0G314\nmanual: RM §1\npins: P0.0、none\nvectors: (none)\nclocks: (none)\ndepends: (none)\n=== END MANIFEST === */\nvoid f(void) {}\n"),
        ]
        bad_sp = []
        for fn, txt in r17_sp_bad:
            fp = os.path.join(td, fn)
            with open(fp, "w", encoding="utf-8") as fh:
                fh.write(txt)
            rc, rep, _ = run_validator([fp], extra=("--strict",))
            hit = {f["rule"] for f in (rep or {}).get("findings", [])}
            if not (rc == 1 and "R17" in hit):
                bad_sp.append((fn, rc, sorted(hit)))
        f_sp_ok = os.path.join(td, "sp_ok.c")
        with open(f_sp_ok, "w", encoding="utf-8") as fh:
            fh.write(
                "/* === LH32 MANIFEST ===\n"
                "module: sp_ok\n"
                "track: lhl-api\n"
                "mcu: LH32M0G314\n"
                "manual: RM PreB §13.3.1/§13.3.2\n"
                "pins: P0.0/P0.1, AIN10/FILTER/HART\n"
                "vectors: (none)\n"
                "clocks: HSI/2\n"
                "depends: (none)\n"
                "=== END MANIFEST === */\n"
                "void f(void) {}\n"
            )
        rc_ok_sp, rep_ok_sp, _ = run_validator([f_sp_ok], extra=("--strict",))
        hit_ok_sp = {f["rule"] for f in (rep_ok_sp or {}).get("findings", [])}
        if not bad_sp and rc_ok_sp == 0 and "R17" not in hit_ok_sp:
            print("PASS R17-slash-pipe-none-mix: 斜杠/竖线/顿号混写全拦截且合法斜杠/连字符放行")
        else:
            failures.append(f"R17-slash-pipe-none-mix: bad={bad_sp} ok={(rc_ok_sp, sorted(hit_ok_sp))}")
            print("FAIL R17-slash-pipe-none-mix")

    # 回归 18：L6/L10 对象式宏别名（直连/非前缀/链式/跨头/UNIMPL）拦截且合法别名不误报
    extra_checks += 1
    with tempfile.TemporaryDirectory() as td:
        l6_alias_bad = [
            ("alias_lhl.c", "#define LHL_Wrap LHL_RealFake\nvoid f(void) { LHL_Wrap(1); }\n"),
            ("alias_my.c", "#define MY_WRAP LHL_RealFake\nvoid f(void) { MY_WRAP(1); }\n"),
            ("alias_chain.c", "#define LHL_A LHL_B\n#define LHL_B (LHL_RealFake)\nvoid f(void) { LHL_A(); }\n"),
        ]
        miss_alias = []
        for fn, txt in l6_alias_bad:
            fp = os.path.join(td, fn)
            with open(fp, "w", encoding="utf-8") as fh:
                fh.write(txt)
            rc, rep, _ = run_validator([fp])
            hit = {f["rule"] for f in (rep or {}).get("findings", [])}
            if not (rc == 1 and "L6" in hit):
                miss_alias.append((fn, rc, sorted(hit)))
        d_ahdr = os.path.join(td, "alias_hdr")
        os.makedirs(d_ahdr, exist_ok=True)
        with open(os.path.join(d_ahdr, "app.h"), "w", encoding="utf-8") as fh:
            fh.write("#define LHL_HdrWrap LHL_RealFake\n")
        with open(os.path.join(d_ahdr, "main.c"), "w", encoding="utf-8") as fh:
            fh.write("#include \"app.h\"\nvoid f(void) { LHL_HdrWrap(); }\n")
        rc_ah, rep_ah, _ = run_validator([d_ahdr])
        hit_ah = {f["rule"] for f in (rep_ah or {}).get("findings", [])}
        if not (rc_ah == 1 and "L6" in hit_ah):
            miss_alias.append(("alias_hdr", rc_ah, sorted(hit_ah)))

        f_l10_alias = os.path.join(td, "alias_unimpl.c")
        with open(f_l10_alias, "w", encoding="utf-8") as fh:
            fh.write("#define LHL_AliasUnimpl LHL_UART_FlushData\nvoid f(void) { LHL_AliasUnimpl(0); }\n")
        rc_u10, rep_u10, _ = run_validator([f_l10_alias], inc=INC_WITH_LIB)
        hit_u10 = {f["rule"] for f in (rep_u10 or {}).get("findings", [])}

        f_alias_ok = os.path.join(td, "alias_ok.c")
        with open(f_alias_ok, "w", encoding="utf-8") as fh:
            fh.write(
                "#define MY_OK LHL_OK\n"
                "#define LHL_GoodAlias LHL_DAC_Init\n"
                "#define MY_FIELD LHL_RealFake\n"
                "void f(void) {\n"
                "    int x = MY_OK;\n"
                "    (void)x;\n"
                "    if (LHL_GoodAlias(0) != LHL_OK) {}\n"
                "    obj.MY_FIELD();\n"
                "}\n"
            )
        rc_aok, rep_aok, _ = run_validator([f_alias_ok])
        hit_aok = {f["rule"] for f in (rep_aok or {}).get("findings", [])}

        if not miss_alias and rc_u10 == 1 and "L10" in hit_u10 and "L6" not in hit_aok and "L10" not in hit_aok:
            print("PASS L6-L10-object-like-macro-alias: 对象式宏别名（含链式/跨头/UNIMPL）全拦截且合法放行")
        else:
            failures.append(f"L6-L10-object-like-macro-alias: miss={miss_alias} u10={(rc_u10, sorted(hit_u10))} ok={(rc_aok, sorted(hit_aok))}")
            print("FAIL L6-L10-object-like-macro-alias")

    # 回归 19：startup 祖先回溯识别 EWARM/MDK-ARM 标准布局（含单文件与工具链偏好）
    extra_checks += 1
    with tempfile.TemporaryDirectory() as td:
        def _mk_s3(path, qspi):
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as fh:
                fh.write("    DCD __initial_sp\n    DCD Reset_Handler\n" +
                         "".join(f"    DCD IRQ{i}_Handler\n" for i in range(10)) +
                         f"    DCD {qspi}\n")
        # 场景 A：Device/LH32M0G3x/EWARM + Example/Demo/EWARM/app.ewp 单扫 main.c
        pa = os.path.join(td, "anc_ewarm")
        _mk_s3(os.path.join(pa, "Device", "LH32M0G3x", "EWARM", "startup_lh32m0g3x.s"), "QSPI_IRQHandler")
        os.makedirs(os.path.join(pa, "Example", "Demo", "EWARM"), exist_ok=True)
        with open(os.path.join(pa, "Example", "Demo", "EWARM", "app.ewp"), "w", encoding="utf-8") as fh:
            fh.write("<p/>\n")
        fa_ok = os.path.join(pa, "Example", "Demo", "main.c")
        with open(fa_ok, "w", encoding="utf-8") as fh:
            fh.write("void QSPI_IRQHandler(void) {}\nint main(void) { LHL_IWDG_Stop(); while (1) {} }\n")
        rc_aok, rep_aok, _ = run_validator([fa_ok], inc=None, use_default_startup=False)
        fa_bad = os.path.join(pa, "Example", "Demo", "bad.c")
        with open(fa_bad, "w", encoding="utf-8") as fh:
            fh.write("void QSPI_IRQHandlern(void) {}\n")
        rc_abad, rep_abad, _ = run_validator([fa_bad], inc=None, use_default_startup=False)
        hit_abad = {f["rule"] for f in (rep_abad or {}).get("findings", [])}
        ok_a = (
            rc_aok == 0
            and os.path.basename(os.path.dirname(rep_aok.get("startup") or "")).upper() == "EWARM"
            and rc_abad == 1
            and "L8" in hit_abad
        )

        # 场景 B：根层 MDK-ARM/startup_lh32m0g3x.s + MDK-ARM/app.uvprojx 单扫 src/main.c
        pb = os.path.join(td, "anc_mdk")
        _mk_s3(os.path.join(pb, "MDK-ARM", "startup_lh32m0g3x.s"), "QSPI_IRQHandlern")
        with open(os.path.join(pb, "MDK-ARM", "app.uvprojx"), "w", encoding="utf-8") as fh:
            fh.write("<p/>\n")
        os.makedirs(os.path.join(pb, "src"), exist_ok=True)
        fb = os.path.join(pb, "src", "main.c")
        with open(fb, "w", encoding="utf-8") as fh:
            fh.write("void QSPI_IRQHandlern(void) {}\nint main(void) { LHL_IWDG_Stop(); while (1) {} }\n")
        rc_b, rep_b, _ = run_validator([fb], inc=None, use_default_startup=False)
        ok_b = (
            rc_b == 0
            and os.path.basename(os.path.dirname(rep_b.get("startup") or "")).upper() == "MDK-ARM"
        )

        # 场景 C：根层 KEIL vs Device/LH32M0G3x/EWARM，src 同级有 EWARM/app.ewp
        pc = os.path.join(td, "anc_pref")
        _mk_s3(os.path.join(pc, "KEIL", "startup_lh32m0g3x.s"), "QSPI_IRQHandlern")
        _mk_s3(os.path.join(pc, "Device", "LH32M0G3x", "EWARM", "startup_lh32m0g3x.s"), "QSPI_IRQHandler")
        os.makedirs(os.path.join(pc, "src", "EWARM"), exist_ok=True)
        with open(os.path.join(pc, "src", "EWARM", "app.ewp"), "w", encoding="utf-8") as fh:
            fh.write("<p/>\n")
        fc = os.path.join(pc, "src", "main.c")
        with open(fc, "w", encoding="utf-8") as fh:
            fh.write("void QSPI_IRQHandler(void) {}\nint main(void) { LHL_IWDG_Stop(); while (1) {} }\n")
        rc_c, rep_c, _ = run_validator([fc], inc=None, use_default_startup=False)
        ok_c = (
            rc_c == 0
            and os.path.basename(os.path.dirname(rep_c.get("startup") or "")).upper() == "EWARM"
        )

        if ok_a and ok_b and ok_c:
            print("PASS startup-ancestor-ewarm-and-mdk-arm: 祖先回溯识别 EWARM/MDK-ARM 标准布局且偏好正确")
        else:
            failures.append(
                f"startup-ancestor-ewarm-and-mdk-arm: ok={(ok_a, ok_b, ok_c)} "
                f"a={(rc_aok, rep_aok.get('startup'), rc_abad, sorted(hit_abad))} "
                f"b={(rc_b, rep_b.get('startup'))} c={(rc_c, rep_c.get('startup'))}"
            )
            print("FAIL startup-ancestor-ewarm-and-mdk-arm")

    # 回归 20：L15 (void)(g(st)); / (void)(assert(st == 0)); 等真实消费不误报，假消费仍拦截
    extra_checks += 1
    with tempfile.TemporaryDirectory() as td:
        l15_ok = [
            ("vo1.c", "void f(void) { int st = LHL_DAC_Init(0); (void)(g(st)); }\n"),
            ("vo2.c", "void f(void) { int st = LHL_DAC_Init(0); (void)(assert(st == 0)); }\n"),
            ("vo3.c", "void f(void) { int st = LHL_DAC_Init(0); (void)(1, g(st)); }\n"),
            ("vo4.c", "void f(void) { int st = LHL_DAC_Init(0); (void)(st, g(st)); }\n"),
            ("vo5.c", "void f(void) { int st = LHL_DAC_Init(0); (void)(ctx.st = st); }\n"),
            ("vo6.c", "void f(void) { int st = LHL_DAC_Init(0); (void)g(st); }\n"),
        ]
        fps_l15 = []
        for fn, txt in l15_ok:
            fp = os.path.join(td, fn)
            with open(fp, "w", encoding="utf-8") as fh:
                fh.write(txt)
            rc, rep, _ = run_validator([fp])
            hit = {f["rule"] for f in (rep or {}).get("findings", [])}
            if "L15" in hit:
                fps_l15.append((fn, rc, sorted(hit)))

        l15_bad = [
            ("vb1.c", "void f(void) { int st = LHL_DAC_Init(0); (void)(1, st); }\n"),
            ("vb2.c", "void f(void) { int st = LHL_DAC_Init(0); (void)(st, g(1)); }\n"),
            ("vb3.c", "void f(void) { int st = LHL_DAC_Init(0); (void)((st)); }\n"),
            ("vb4.c", "void f(void) { int st = LHL_DAC_Init(0); (void)(!st); }\n"),
            ("vb5.c", "void f(void) { int st = LHL_DAC_Init(0); (void)(sizeof(st)); }\n"),
        ]
        miss_l15 = []
        for fn, txt in l15_bad:
            fp = os.path.join(td, fn)
            with open(fp, "w", encoding="utf-8") as fh:
                fh.write(txt)
            rc, rep, _ = run_validator([fp])
            hit = {f["rule"] for f in (rep or {}).get("findings", [])}
            if not (rc == 1 and "L15" in hit):
                miss_l15.append((fn, rc, sorted(hit)))

        if not fps_l15 and not miss_l15:
            print("PASS L15-void-paren-call-no-fp: (void)(g(st))/(void)(assert(st==0)) 放行且假消费仍拦截")
        else:
            failures.append(f"L15-void-paren-call-no-fp: fps={fps_l15} miss={miss_l15}")
            print("FAIL L15-void-paren-call-no-fp")

    total = len(CASES) + len(EXTRA_CASES) + extra_checks
    print(f"\n{total - len(failures)}/{total} 通过")
    if failures:
        for f in failures:
            print("  FAIL:", f)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
