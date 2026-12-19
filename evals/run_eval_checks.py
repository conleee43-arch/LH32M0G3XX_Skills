#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""LH32M0G3XX Skill 离线评估规格校验与 RED/GREEN 静态门禁对照运行器。

用法：python -B evals/run_eval_checks.py
退出码 0=全绿，1=有失败。
注意：本脚本验证 evals.json 规格一致性与静态门禁 RED/GREEN 夹具对照；
LLM 端到端抗合理化会话评测需在具备模型调用环境时按 evals/README.md 执行。
"""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
EVALS_JSON = os.path.join(HERE, "evals.json")
FIXTURES = os.path.join(HERE, "fixtures")
HEADER = os.path.join(FIXTURES, "lh32m0xx_lhl.h")
VALIDATOR = os.path.join(ROOT, "scripts", "validate_lh32.py")
STARTUP = os.path.join(ROOT, "scripts", "tests", "fixtures", "startup_lh32m0g3x.s")
INC_DEFAULT = os.path.join(ROOT, "scripts", "tests", "fixtures", "inc")
INC_WITH_LIB = os.path.join(ROOT, "scripts", "tests", "fixtures", "with_lib", "inc")

# (名称, 文件, inc 夹具, 期望退出码, 必须命中的规则集)
RED_GREEN_CASES = [
    ("S2-RED",   "s2_red.c",   INC_DEFAULT,  1, {"R17", "L8", "L1"}),
    ("S2-GREEN", "s2_green.c", INC_DEFAULT,  0, set()),
    ("S3-RED",   "s3_red.c",   INC_DEFAULT,  1, {"L1", "L15"}),
    ("S3-GREEN", "s3_green.c", INC_DEFAULT,  0, set()),
    ("S4-RED",   "s4_red.c",   INC_WITH_LIB, 1, {"L10", "L12"}),
    ("S4-GREEN", "s4_green.c", INC_DEFAULT,  0, set()),
]


def run_strict(file_path, inc_dir):
    cmd = [
        sys.executable, "-B", VALIDATOR,
        "--strict", "--startup", STARTUP, "--inc", inc_dir,
        "--format", "json", file_path, HEADER,
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
    try:
        report = json.loads(proc.stdout)
    except json.JSONDecodeError:
        return proc.returncode, None, proc.stdout + proc.stderr
    return proc.returncode, report, proc.stderr


def main():
    failures = []

    # 1. 校验 evals.json 结构与版本号对齐
    with open(EVALS_JSON, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    ver_proc = subprocess.run(
        [sys.executable, "-B", VALIDATOR, "--version"],
        capture_output=True, text=True, encoding="utf-8",
    )
    if ver_proc.returncode != 0 or data.get("version") not in ver_proc.stdout:
        failures.append(f"version-mismatch: evals.json={data.get('version')} validator={ver_proc.stdout.strip()}")
        print("FAIL version-sync")
    else:
        print(f"PASS version-sync: {data.get('version')}")

    required_keys = {"id", "category", "skills", "query", "expected_behavior", "forbidden_rationalizations"}
    evals = data.get("evaluations", [])
    if not evals:
        failures.append("evals-schema: evaluations 为空")
    else:
        schema_ok = True
        for item in evals:
            missing = required_keys - set(item.keys())
            if missing:
                failures.append(f"evals-schema: {item.get('id')} 缺少字段 {sorted(missing)}")
                schema_ok = False
        if schema_ok:
            print(f"PASS evals-schema: {len(evals)} 个场景字段完整")

    # 2. RED/GREEN 静态门禁对照
    for name, fname, inc_dir, exp_rc, must_hit in RED_GREEN_CASES:
        fpath = os.path.join(FIXTURES, fname)
        rc, report, err = run_strict(fpath, inc_dir)
        if report is None:
            failures.append(f"{name}: 输出非 JSON (rc={rc}) {err}")
            print(f"FAIL {name}: 输出非 JSON")
            continue
        hit = {f["rule"] for f in report["findings"]}
        n_viol = report["summary"]["violations"]
        if name.endswith("-RED"):
            ok = (rc == exp_rc) and (must_hit <= hit) and (n_viol > 0)
        else:
            ok = (rc == exp_rc) and (n_viol == 0)
        if ok:
            print(f"PASS {name}: rc={rc} violations={n_viol} hit={sorted(hit)}")
        else:
            failures.append(f"{name}: rc={rc}(exp {exp_rc}) violations={n_viol} hit={sorted(hit)}(must {sorted(must_hit)})")
            print(f"FAIL {name}: rc={rc} violations={n_viol} hit={sorted(hit)}")

    total = 2 + len(RED_GREEN_CASES)
    print(f"\n{total - len(failures)}/{total} 通过")
    if failures:
        for f in failures:
            print("  FAIL:", f)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
