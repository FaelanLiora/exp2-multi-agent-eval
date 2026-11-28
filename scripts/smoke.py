"""Step 4 冒烟：5 道题 × 6 种方法，先验通链路再谈全量。

用法：
    .venv\\Scripts\\python.exe scripts\\smoke.py

三件事：
1. **答案隔离检查**：把提示词拼出来，断言标准答案与解析片段不在里面；
2. 依次跑 Direct / CoT / SC / Self-Refine / MAD / 自研 PSV，各 5 题；
3. 打印迷你八列表（准确率 + token 分项 + 调用次数 + 失败数），并抽一题的自研轨迹，
   展示"传给下一位的那段内容"。

注意：这一步会花钱（约 150 次调用），但只跑 5 题，用来定型参数。
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from mas import data, prompts, runner  # noqa: E402
from mas.config import CONFIG  # noqa: E402

METHODS = ["direct", "cot", "sc", "refine", "mad", "custom"]
LIMIT = 5


def check_isolation(rows: list[dict]) -> list[str]:
    """六种方法的提示词只允许由 problem 构造：用真实题面验证一遍。"""
    problems: list[str] = []
    for row in rows:
        built = [
            prompts.direct(row["problem"]),
            prompts.cot(row["problem"]),
            prompts.mad_first(row["problem"], "Agent A"),
            prompts.plan(row["problem"]),
            prompts.verify(row["problem"], "占位解答"),
        ]
        solution_head = (row.get("solution") or "")[:40].strip()
        for text in built:
            if solution_head and solution_head in text:
                problems.append(f"{row['uid']}: 提示词里出现了 solution 片段")
                break
        gold = (row.get("answer") or "").strip()
        if len(gold) > 6 and any(gold in text for text in built):
            problems.append(f"{row['uid']}: 提示词里出现了标准答案 {gold}")
    return problems


def main() -> int:
    rows = data.load()[:LIMIT]

    print("=== 1. 答案隔离检查 ===")
    leaks = check_isolation(rows)
    if leaks:
        for item in leaks:
            print(f"FAIL: {item}")
        return 1
    print(f"{LIMIT} 道题的提示词中未出现 solution / answer -> PASS")

    print("\n=== 2. 冒烟跑 ===")
    print(f"模型 {CONFIG.model}，temperature={CONFIG.temperature}，top_p={CONFIG.top_p}，"
          f"enable_thinking={CONFIG.enable_thinking}，并发 {CONFIG.concurrency}")
    print(f"SC 采样 {CONFIG.sc_samples} 次；Self-Refine 最多 {CONFIG.refine_rounds} 轮；"
          f"MAD {CONFIG.mad_agents} 智能体 × {CONFIG.mad_rounds} 轮\n")

    results = []
    stamp = time.strftime("%m%d-%H%M")
    for method in METHODS:
        started = time.perf_counter()
        summary = runner.run(method, rows=rows, run_id=f"smoke-{stamp}-{method}", progress=False)
        elapsed = time.perf_counter() - started
        results.append((summary, elapsed))
        print(f"  {method:<7} 完成，用时 {elapsed:.0f}s，run_id={summary['run_id']}")

    print("\n=== 3. 迷你八列表（5 题，只验链路，不是实验结论） ===")
    header = (f"{'方法':<8}{'n':>4}{'正确':>6}{'准确率':>9}{'平均输入':>10}"
              f"{'平均输出':>10}{'平均总':>9}{'平均调用':>9}{'失败':>6}{'空答案':>7}")
    print(header)
    print("-" * 84)
    total_tokens = 0
    for summary, _ in results:
        total_tokens += summary["avg_total_tokens"] * summary["n"]
        print(f"{summary['method']:<8}{summary['n']:>4}{summary['correct']:>6}"
              f"{summary['acc']*100:>8.0f}%{summary['avg_prompt_tokens']:>10.0f}"
              f"{summary['avg_completion_tokens']:>10.0f}{summary['avg_total_tokens']:>9.0f}"
              f"{summary['avg_calls']:>9.2f}{summary['failures']:>6}{summary['empty_pred']:>7}")
    print(f"\n本次冒烟合计约 {total_tokens:,.0f} token")

    print("\n=== 4. 中间传递长什么样（自研 PSV 第一题） ===")
    custom_summary = next(s for s, _ in results if s["method"] == "custom")
    trace_path = Path(custom_summary["trace"])
    first = json.loads(trace_path.read_text(encoding="utf-8").splitlines()[0])
    print(f"题目 {first['uid']}｜抽取到 {first['pred']!r}｜标准答案 {first['gold_norm']!r}"
          f"｜判对 {first['correct']}")
    print(f"投票/审查明细：{first.get('detail')}")
    for step in (first.get("steps") or []):
        head = step["content"].replace("\n", " ")[:100]
        print(f"  · {step['role']}：{head} …")

    print("\n=== 5. 结论 ===")
    bad = [s["method"] for s, _ in results if s["failures"] or s["n"] != LIMIT]
    if bad:
        print(f"FAIL: {bad} 有失败或漏题，先修再全量")
        return 1
    print("链路打通：六种方法都能跑、都记账、失败可见。可以进 Step 5 全量。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
