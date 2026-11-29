"""评测规则 04「答案隔离」的全量检查：500 题 × 六种方法的提示词模板。

用法：
    .venv\\Scripts\\python.exe scripts\\check_isolation.py

检查三件事：
1. 结构：六个方法函数的参数只有 (client, problem, uid)，根本没有 answer 入口；
2. 内容：对全部 500 题分别拼出六种方法的提示词，断言不含 `solution` 片段；
3. 内容：标准答案长度 > 6 字符时，断言不出现在提示词里（避免 "4" 这种到处都有的答案误报）。

不联网、不调用模型、不花钱。
"""

from __future__ import annotations

import inspect
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from mas import data, prompts  # noqa: E402
from mas.methods import METHODS  # noqa: E402

PLACEHOLDER_ANSWER = "占位解答，用于检查模板是否泄漏标准答案"
PLACEHOLDER_REPORT = "占位批评"


def build_prompts(problem: str) -> dict[str, str]:
    """六种方法真实会发送的提示词（多轮方法只取首轮模板，模板同源）。"""
    return {
        "direct": prompts.direct(problem),
        "cot": prompts.cot(problem),
        "sc": prompts.cot(problem),  # SC 与 CoT 用同一提示，独立采样
        "refine.initial": prompts.cot(problem),
        "refine.critique": prompts.critique(problem, PLACEHOLDER_ANSWER),
        "refine.rewrite": prompts.refine(problem, PLACEHOLDER_ANSWER, PLACEHOLDER_REPORT),
        "mad.first": prompts.mad_first(problem, "Agent A"),
        "mad.round": prompts.mad_round(problem, "Agent A", "[Agent B]\n" + PLACEHOLDER_ANSWER),
        "custom.plan": prompts.plan(problem),
        "custom.solve": prompts.solve(problem, "占位计划"),
        "custom.verify": prompts.verify(problem, PLACEHOLDER_ANSWER),
        "custom.revise": prompts.revise(problem, PLACEHOLDER_ANSWER, PLACEHOLDER_REPORT),
    }


def check_signatures() -> list[str]:
    problems: list[str] = []
    for name, fn in METHODS.items():
        params = [p for p in inspect.signature(fn).parameters if p != "uid"]
        if params != ["client", "problem"]:
            problems.append(f"{name} 的参数是 {params}，应为 [client, problem]")
    return problems


def main() -> int:
    rows = data.load()
    print(f"题目数 {len(rows)}，方法 {sorted(METHODS)}\n")

    print("=== 1. 结构检查：方法签名里没有 answer 入口 ===")
    problems = check_signatures()
    if problems:
        for item in problems:
            print(f"  FAIL: {item}")
        return 1
    print(f"  {len(METHODS)} 个方法签名均为 (client, problem, uid) -> PASS")

    print("\n=== 2. 内容检查：500 题 × 12 个提示词模板 ===")
    leaks: list[str] = []
    checked = 0
    inherent = 0
    for row in rows:
        solution_head = (row.get("solution") or "")[:40].strip()
        gold = (row.get("answer") or "").strip()
        problem = row["problem"]
        for label, text in build_prompts(problem).items():
            checked += 1
            # 先抠掉题面本身：有些题的答案就写在题干里
            # （如 "What is \sqrt{53} in simplest radical form?" 的答案就是 \sqrt{53}），
            # 那是题目自身的性质，不是我们把答案喂给了模型。
            template = text.replace(problem, "")
            if solution_head and solution_head in template:
                leaks.append(f"{row['uid']} / {label}: 模板部分出现 solution 片段")
            if len(gold) > 6 and gold in template:
                leaks.append(f"{row['uid']} / {label}: 模板部分出现标准答案 {gold!r}")
            elif len(gold) > 6 and gold in text:
                inherent += 1

    print(f"  检查提示词 {checked} 条（500 题 × {checked // len(rows)} 个模板）")
    if inherent:
        print(f"  其中 {inherent} 处答案出现在**题面内部**（题目自带答案，非泄漏）")
    if leaks:
        print(f"  发现 {len(leaks)} 处泄漏，前 5 条：")
        for item in leaks[:5]:
            print(f"    {item}")
        return 1
    print("  模板部分未发现 answer / solution 泄漏 -> PASS")

    print("\n=== 3. 结论 ===")
    print("规则 04（答案隔离）在 500 题全量上成立：提示词只由 problem 构造，")
    print("answer 与 solution 只存在于 results/runs/*/traces.jsonl 的评测字段里，运行时从不发给模型。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
