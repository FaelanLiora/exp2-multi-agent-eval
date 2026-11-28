"""Step 3 验收：抽取与规范化函数的 17 条固定用例回归。

用法：
    .venv\\Scripts\\python.exe scripts\\check_extract.py

为什么要有这个脚本：六种方法共用同一个抽取器，如果它对 dfrac、$…$、千分位、
单位的处理有偏差，六行结果会一起偏，而且偏得很隐蔽。改抽取器前先跑它。

其中 3 条**故意判错**（2^{10} 不化简、百分数不换算、有序元组不排序），
另有 1 条模拟"抽不出答案"必须记失败。这些是抽取器的能力边界，必须写进报告的评测口径。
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
    (r"\boxed{2^{10}}", "1024", False),
    (r"\boxed{x=5}", "5", True),
    (r"\boxed{[-2,7]}", r"x\in[-2,7]", True),
    (r"答案：\boxed{60\%}", "60", False),
    (r"\boxed{5}", "5", True),
    (r"空输出", "5", False),
]

EXPECT_EXTRACT = [
    "3/4", r"\dfrac{7}{2}", "0.75", "42", "42", "5", "(2,5)", "(5,2)",
    r"12\text{ cm}", "1,000", "-3", "2^{10}", "x=5", "[-2,7]", r"60\%", "5", "空输出",
]


def main() -> int:
    print(f"{'模型输出':<34}{'抽取到':<18}{'规范化':<16}判对  期望  结果")
    print("-" * 96)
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
        print(f"{shown:<34}{str(got):<18}{normalize(got):<16}"
              f"{str(ok):<6}{str(want):<6}{flag}")

    print("-" * 96)

    idem = [c for c in (r"$\frac{3}{4}$", "12 cm", "1,000", "(5)")
            if normalize(normalize(c)) != normalize(c)]
    if idem:
        print(f"规范化非幂等: {idem}")
        failures += 1

    print(f"用例 {len(CASES)} 条，非 PASS {failures} 条")
    if failures:
        print("结论: 有用例未通过，先修抽取器再跑实验。")
        return 1
    print("结论: 全部通过。上述判错用例是抽取器的能力边界（不化简、不换算、不排序），已记录在报告口径中。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
