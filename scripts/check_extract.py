"""Step 1 验收：抽取与规范化函数的固定用例回归。

用法：
    .venv\\Scripts\\python scripts\\check_extract.py

为什么要有这个脚本：六种方法共用同一个抽取器，如果它对 `\\dfrac`、`$…$`、
百分号、单位的处理有偏差，六行结果都会一起偏，而且偏得很隐蔽。这里把真实
会遇到的输出形态固定成用例，改抽取器时先跑它。
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from mas.extract import extract_answer, is_correct, normalize  # noqa: E402

# (模型输出的尾巴, 标准答案, 期望判对)
CASES: list[tuple[str, str, bool]] = [
    (r"所以我们得到 \boxed{3/4}。", r"\frac{3}{4}", True),
    (r"Thus the answer is $\dfrac{7}{2}$.", r"\frac{7}{2}", True),
    (r"因此 \boxed{0.75}", r"\frac{3}{4}", True),
    (r"final answer: 42", "42", True),
    (r"The answer is 42.", "42", True),
    (r"## 5", "5", True),
    (r"\boxed{(2,5)}", "(2,5)", True),
    (r"\boxed{(5,2)}", "(2,5)", False),
    (r"\boxed{12\text{ cm}}", "12", True),
    (r"\boxed{1,000}", "1000", True),
    (r"\boxed{-3}", "-3", True),
    (r"\boxed{2^{10}}", "1024", False),   # 未求值：属于规范化能力边界，如实判错
    (r"\boxed{x=5}", "5", False),         # 带变量名：保守判错，写进报告
    (r"答案：\boxed{60\%}", "60", False),  # 百分号未换算成数值，写进报告
    (r"\boxed{5}", "5", True),
    (r"空输出", "5", False),              # 抽不出答案时取末行，必然判错——必须计入失败
]

EXPECT_EXTRACT = [
    "3/4", r"\dfrac{7}{2}", "0.75", "42", "42", "5", "(2,5)", "(5,2)",
    r"12\text{ cm}", "1,000", "-3", "2^{10}", "x=5", r"60\%", "5", "空输出",
]


def main() -> int:
    print(f"{'模型输出':<34} {'抽取到':<16} {'规范化':<14} 判对  期望  结果")
    print("-" * 92)
    failures = 0
    for (raw, gold, want), expect in zip(CASES, EXPECT_EXTRACT):
        got = extract_answer(raw)
        ok = is_correct(got, gold)
        flag = "PASS" if ok == want else "FAIL"
        if got != expect:
            flag = "EXTRACT-MISMATCH"
        if flag != "PASS":
            failures += 1
        shown = (raw[:30] + "…") if len(raw) > 31 else raw
        print(f"{shown:<34} {str(got):<16} {normalize(got):<14} "
              f"{str(ok):<5} {str(want):<5} {flag}")

    print("-" * 92)
    print(f"用例 {len(CASES)} 条，非 PASS {failures} 条")

    # 规范化自身的幂等性：normalize(normalize(x)) == normalize(x)
    idem = [c for c in ("$\\frac{3}{4}$", "12 cm", "1,000", "(5)") if
            normalize(normalize(c)) != normalize(c)]
    if idem:
        print(f"规范化非幂等: {idem}")
        failures += 1

    if failures:
        print("结论: 有用例未通过，先修抽取器再跑实验（见上方行）。")
        return 1
    print("结论: 全部通过。上述判错用例是有意保留的能力边界，已记录在报告口径中。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
