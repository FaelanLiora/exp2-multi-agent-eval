"""现场验收演示：随机抽一题，完整跑一遍自研 PSV，把三段传递原样打出来。

用法：
    .venv\\Scripts\\python.exe scripts\\demo.py                    # 随机抽一题
    .venv\\Scripts\\python.exe scripts\\demo.py --level 5          # 指定难度
    .venv\\Scripts\\python.exe scripts\\demo.py --uid test/algebra/1004.json

只花 3–4 次调用（约十几秒），输出按"老师会问的顺序"组织：
题目 → Planner 计划 → 传给 Solver 的那段 → Solver 解答 → 传给 Verifier 的那段 →
Verifier 报告 → (若 FAIL) 修正 → 最终抽取答案 vs 标准答案。
"""

from __future__ import annotations

import argparse
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from mas import data, prompts  # noqa: E402
from mas.custom import custom  # noqa: E402
from mas.extract import extract_answer, is_correct  # noqa: E402
from mas.llm import LLMClient  # noqa: E402


def rule(title: str) -> None:
    print(f"\n{'=' * 72}\n{title}\n{'=' * 72}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--uid", default=None)
    parser.add_argument("--level", type=int, default=None)
    parser.add_argument("--seed", type=int, default=None, help="固定随机种子，便于复现抽到的题")
    args = parser.parse_args()

    rows = data.load()
    if args.uid:
        candidates = [r for r in rows if r["uid"] == args.uid]
    elif args.level:
        candidates = [r for r in rows if r["level"] == args.level]
    else:
        candidates = rows
    if not candidates:
        print("没找到匹配的题")
        return 1

    row = random.Random(args.seed).choice(candidates)

    rule(f"题目 {row['uid']}（level {row['level']}，{row['subject']}）")
    print(row["problem"])

    client = LLMClient()
    plan = client.chat_once(None, prompts.plan(row["problem"]), tag="demo", stage="planner")
    rule("① Planner —— 只出计划，明令不给答案")
    print(plan)

    solve_prompt = prompts.solve(row["problem"], plan)
    rule("② 传给 Solver 的那段内容（题面 + 上一位的计划）")
    print(solve_prompt)

    draft = client.chat_once(None, solve_prompt, tag="demo", stage="solver", round=1)
    rule("③ Solver 初版解答")
    print(draft)

    verdict = client.chat_once(None, prompts.verify(row["problem"], draft), tag="demo", stage="verifier")
    rule("④ 传给 Verifier 的那段内容（题面 + Solver 的解答）")
    print(prompts.verify(row["problem"], draft))
    rule("⑤ Verifier 审查报告")
    print(verdict)

    final_text = draft
    if "VERDICT: FAIL" in verdict.upper():
        rule("⑥ 判 FAIL，回传审查意见给 Solver 修正")
        print(prompts.revise(row["problem"], draft, verdict))
        final_text = client.chat_once(
            None,
            prompts.revise(row["problem"], draft, verdict),
            tag="demo",
            stage="solver",
            round=2,
        )
        rule("⑦ Solver 修正后的解答")
        print(final_text)
    else:
        rule("⑥ Verifier 判 PASS，不再修正")

    pred = extract_answer(final_text)
    correct = is_correct(pred, row["answer"])

    rule("结果")
    print(f"抽取到的答案 : {pred!r}")
    print(f"标准答案     : {row['answer']!r}")
    print(f"判定         : {'正确' if correct else '错误'}")
    print(f"\n本次演示用量 : {client.usage.calls} 次调用，"
          f"输入 {client.usage.prompt_tokens} / 输出 {client.usage.completion_tokens} token")
    print("\n（讲解要点：②④ 两段就是「信息如何传递」；Verifier 不重新解题，只审计。）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
