#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""check_lh32.py 单测：每规则 1 正（应报）1 反（不应报），直白断言。
跑法: python -B scripts/tests/run_tests.py   退出码 0=全过 1=有失败
"""
import pathlib
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
CHECK = HERE.parent / "check_lh32.py"
INC = HERE / "fixtures" / "inc"
LIB = HERE / "fixtures" / "lib"
MAIN_OK = "int main(void) { LHL_IWDG_Stop(); %s return 0; }\n"

# (用例名, 源码或 bytes, 期望命中的规则或 None 表示应干净)
CASES = [
    ("L6 编造API", MAIN_OK % "LHL_Fake_Run();", "L6"),
    ("L6 真API不报", MAIN_OK % "LHL_Real_Run();", None),
    ("L10 未实现API", MAIN_OK % "LHL_Unimpl_Flush();", "L10"),
    ("L1 未停狗", "int main(void) { LHL_Real_Run(); return 0; }\n", "L1"),
    ("L1 已停狗不报", MAIN_OK % "", None),
    ("L2 电流模式无Filter", "void f(void){ s.DAC_Mode = DAC_CURRENT_MODE; }\n", "L2"),
    ("L2 有Filter不报", "void f(void){ s.DAC_Mode = DAC_CURRENT_MODE; s.Filter = ENABLE; }\n", None),
    ("R13 引脚越界", "/* pins: P0.8 (LED) */\nvoid f(void){ x = GPIO_PIN_9; }\n", "R13"),
    ("R13 合法引脚不报", "/* pins: P0.7, P2.4 */\nvoid f(void){ x = GPIO_PIN_7; }\n", None),
    ("R16 BOM", b"\xef\xbb\xbfvoid f(void){}\n", "R16"),
    ("R16 无BOM不报", "void f(void){}\n", None),
    ("L11 STM32污染", "void f(void){ HAL_GPIO_WritePin(GPIOA, 1); }\n", "L11"),
    ("L11 本芯片写法不报", "void f(void){ LHL_Real_Run(); x = GPIO_PIN_0; }\n", None),
    ("L13 FB/AIN9互斥", "void f(void){ s.DAC_Mode = DAC_VOLTAGE_MODE; ch = ADC_AIN9; }\n", "L13"),
    ("L13 电压模式无AIN9不报", "void f(void){ s.DAC_Mode = DAC_VOLTAGE_MODE; }\n", None),
    ("R5 ISR内printf", "void UART0_IRQHandler(void){ printf(\"x\"); }\n", "R5"),
    ("R5 ISR外printf不报", "void f(void){ printf(\"x\"); }\n", None),
    ("R8 malloc", "void f(void){ p = malloc(4); }\n", "R8"),
    ("R8 静态缓冲不报", "static char buf[4]; void f(void){ buf[0] = 1; }\n", None),
    ("L15 返回值裸调", MAIN_OK % "LHL_Real_Init(0);", "L15"),
    ("L15 检查返回值不报", MAIN_OK % "if (LHL_Real_Init(0) != LHL_OK) { }", None),
]


def run_case(src):
    with tempfile.TemporaryDirectory() as td:
        f = pathlib.Path(td) / "case.c"
        if isinstance(src, bytes):
            f.write_bytes(src)
        else:
            f.write_text(src, encoding="utf-8")
        r = subprocess.run(
            [sys.executable, "-B", str(CHECK), "--inc", str(INC),
             "--lib", str(LIB), str(f)],
            capture_output=True, text=True)
        return r.returncode, r.stdout + r.stderr


def main():
    failed = 0
    for name, src, expect in CASES:
        rc, out = run_case(src)
        if expect is None:
            ok = rc == 0
        else:
            ok = rc == 1 and f"[{expect}]" in out
        print(f"{'PASS' if ok else 'FAIL'}  {name}")
        if not ok:
            failed += 1
            print(f"  期望={expect} rc={rc}\n  输出: {out.strip()}")
    print(f"{len(CASES) - failed}/{len(CASES)} 通过")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
