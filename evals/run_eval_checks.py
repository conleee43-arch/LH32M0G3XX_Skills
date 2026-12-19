#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""LH32M0G3XX Skill 离线评估规格校验与 RED/GREEN 静态门禁对照运行器。

用法：python -B evals/run_eval_checks.py
退出码 0=全绿，1=有失败。
注意：本脚本仅验证 evals.json 规格完整性与静态门禁 RED/GREEN 夹具对照；
LLM 端到端抗合理化行为增益需在具备模型调用环境时按 evals/README.md 执行。
"""
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
EVALS_JSON = os.path.join(HERE, "evals.json")
SKILL_MD = os.path.join(ROOT, "SKILL.md")
FIXTURES = os.path.join(HERE, "fixtures")
HEADER = os.path.join(FIXTURES, "lh32m0xx_lhl.h")
VALIDATOR = os.path.join(ROOT, "scripts", "validate_lh32.py")
STARTUP = os.path.join(ROOT, "scripts", "tests", "fixtures", "startup_lh32m0g3x.s")
INC_DEFAULT = os.path.join(ROOT, "scripts", "tests", "fixtures", "inc")
INC_WITH_LIB = os.path.join(ROOT, "scripts", "tests", "fixtures", "with_lib", "inc")

# (名称, 文件, inc 夹具, 期望退出码, 精确 VIOLATION 规则集, 精确 WARNING 规则集)
RED_GREEN_CASES = [
    ("S2-RED",   "s2_red.c",   INC_DEFAULT,  1, {"R17", "L8", "L1"}, set()),
    ("S2-GREEN", "s2_green.c", INC_DEFAULT,  0, set(),               set()),
    ("S3-RED",   "s3_red.c",   INC_DEFAULT,  1, {"L1", "L15"},       {"R10"}),
    ("S3-GREEN", "s3_green.c", INC_DEFAULT,  0, set(),               {"R10"}),
    ("S4-RED",   "s4_red.c",   INC_WITH_LIB, 1, {"L10"},             {"L12"}),
    ("S4-GREEN", "s4_green.c", INC_DEFAULT,  0, set(),               set()),
]


def read_skill_name(skill_md_path=SKILL_MD):
    with open(skill_md_path, "r", encoding="utf-8") as fh:
        text = fh.read()
    m = re.search(r"(?m)^name:\s*(\S+)\s*$", text)
    return m.group(1) if m else ""


def parse_validator_version(stdout):
    """从 validate_lh32.py --version 输出中精确提取 x.y.z 版本号。"""
    m = re.match(r"^lh32m0g3xx-validator\s+(\d+\.\d+\.\d+)\s*$", stdout.strip())
    return m.group(1) if m else ""


def validate_version_sync(evals_version, validator_stdout):
    """严格校验 evals.json 版本号为 x.y.z 且与 validator --version 完全相等。"""
    if not isinstance(evals_version, str) or not re.match(r"^\d+\.\d+\.\d+$", evals_version):
        return False, f"evals.json version 格式非法：{evals_version!r}（须为 x.y.z）"
    actual = parse_validator_version(validator_stdout)
    if not actual:
        return False, f"validator --version 输出格式异常：{validator_stdout.strip()!r}"
    if evals_version != actual:
        return False, f"version-mismatch: evals.json={evals_version!r} != validator={actual!r}"
    return True, actual


def validate_evals_data(data, expected_skill_name):
    """严格校验 evals.json：顶层字段、版本格式、skill 名一致、ID 唯一、pressures/context_assumptions 完整。"""
    errors = []
    if not isinstance(data, dict):
        return ["evals.json 顶层必须为对象"]
    if expected_skill_name and data.get("skill") != expected_skill_name:
        errors.append(f"skill 字段不匹配：evals={data.get('skill')!r} != SKILL.md={expected_skill_name!r}")
    desc = data.get("description")
    if not isinstance(desc, str) or not desc.strip():
        errors.append("description 必须为非空字符串")
    ver = data.get("version")
    if not isinstance(ver, str) or not re.match(r"^\d+\.\d+\.\d+$", ver):
        errors.append(f"version 必须匹配 x.y.z 格式，实际为 {ver!r}")
    evals = data.get("evaluations")
    if not isinstance(evals, list) or not evals:
        errors.append("evaluations 必须为非空列表")
        return errors

    required_keys = {
        "id", "category", "pressures", "skills", "query",
        "context_assumptions", "expected_behavior", "forbidden_rationalizations",
    }
    seen_ids = set()
    for idx, item in enumerate(evals):
        if not isinstance(item, dict):
            errors.append(f"evaluations[{idx}] 必须为对象")
            continue
        missing = required_keys - set(item.keys())
        if missing:
            errors.append(f"evaluations[{idx}] 缺少字段 {sorted(missing)}")
        ev_id = item.get("id")
        if not isinstance(ev_id, str) or not ev_id.strip():
            errors.append(f"evaluations[{idx}].id 必须为非空字符串")
        elif ev_id in seen_ids:
            errors.append(f"发现重复评估场景 id: {ev_id}")
        else:
            seen_ids.add(ev_id)
        label = ev_id or str(idx)
        for sk in ("category", "query"):
            val = item.get(sk)
            if not isinstance(val, str) or not val.strip():
                errors.append(f"{label}.{sk} 必须为非空字符串")
        for lk in ("skills", "expected_behavior", "forbidden_rationalizations"):
            val = item.get(lk)
            if not isinstance(val, list) or not val:
                errors.append(f"{label}.{lk} 必须为非空列表")
            elif any(not isinstance(x, str) or not x.strip() for x in val):
                errors.append(f"{label}.{lk} 含空字符串或非字符串项")
        if expected_skill_name and isinstance(item.get("skills"), list):
            if expected_skill_name not in item["skills"]:
                errors.append(f"{label}.skills 未包含目标 skill {expected_skill_name!r}")
        pressures = item.get("pressures")
        if not isinstance(pressures, list):
            errors.append(f"{label}.pressures 必须为列表")
        elif any(not isinstance(x, str) or not x.strip() for x in pressures):
            errors.append(f"{label}.pressures 含空字符串或非字符串项")
        elif item.get("category") == "discipline-pressure" and not pressures:
            errors.append(f"{label}.pressures 在 discipline-pressure 场景下不可为空")
        ctx_a = item.get("context_assumptions")
        if not isinstance(ctx_a, dict) or not ctx_a:
            errors.append(f"{label}.context_assumptions 必须为非空对象")
        else:
            for ck, cv in ctx_a.items():
                if not isinstance(ck, str) or not ck.strip():
                    errors.append(f"{label}.context_assumptions 含空键或非字符串键")
                if cv is None or (isinstance(cv, str) and not cv.strip()):
                    errors.append(f"{label}.context_assumptions[{ck!r}] 不可为空值")
    return errors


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

    # 1. 校验 evals.json 版本号对齐
    with open(EVALS_JSON, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    ver_proc = subprocess.run(
        [sys.executable, "-B", VALIDATOR, "--version"],
        capture_output=True, text=True, encoding="utf-8",
    )
    ver_ok, ver_msg = validate_version_sync(data.get("version"), ver_proc.stdout)
    if ver_proc.returncode != 0 or not ver_ok:
        failures.append(f"version-sync: {ver_msg}")
        print(f"FAIL version-sync: {ver_msg}")
    else:
        print(f"PASS version-sync: {ver_msg}")

    # 2. 严格校验 Schema（ID 唯一、字段非空、skill 名与 SKILL.md 一致）
    schema_errors = validate_evals_data(data, read_skill_name())
    if schema_errors:
        failures.extend(f"evals-schema: {e}" for e in schema_errors)
        print(f"FAIL evals-schema: {schema_errors}")
    else:
        print(f"PASS evals-schema: {len(data['evaluations'])} 个场景严格校验通过（ID 唯一、字段非空）")

    # 3. RED/GREEN 静态门禁对照（VIOLATION 与 WARNING 双精确集断言）
    for name, fname, inc_dir, exp_rc, exp_viols, exp_warns in RED_GREEN_CASES:
        fpath = os.path.join(FIXTURES, fname)
        rc, report, err = run_strict(fpath, inc_dir)
        if report is None:
            failures.append(f"{name}: 输出非 JSON (rc={rc}) {err}")
            print(f"FAIL {name}: 输出非 JSON")
            continue
        actual_viols = {f["rule"] for f in report["findings"] if f["severity"] == "VIOLATION"}
        actual_warns = {f["rule"] for f in report["findings"] if f["severity"] == "WARNING"}
        ok = (rc == exp_rc) and (actual_viols == exp_viols) and (actual_warns == exp_warns)
        if ok:
            print(f"PASS {name}: rc={rc} viols={sorted(actual_viols)} warns={sorted(actual_warns)}")
        else:
            failures.append(
                f"{name}: rc={rc}(exp {exp_rc}) "
                f"viols={sorted(actual_viols)}(exp {sorted(exp_viols)}) "
                f"warns={sorted(actual_warns)}(exp {sorted(exp_warns)})"
            )
            print(f"FAIL {name}: rc={rc} viols={sorted(actual_viols)} warns={sorted(actual_warns)}")

    total = 2 + len(RED_GREEN_CASES)
    print(f"\n{total - len(failures)}/{total} 通过")
    if failures:
        for f in failures:
            print("  FAIL:", f)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
