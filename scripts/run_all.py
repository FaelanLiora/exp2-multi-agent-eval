"""Step 5：全量 500 题，逐个方法跑，最后生成八列表。

用法（逐个方法跑，中断后可续）：
    .venv\\Scripts\\python.exe scripts\\run_all.py --methods direct
    .venv\\Scripts\\python.exe scripts\\run_all.py --methods cot
    .venv\\Scripts\\python.exe scripts\\run_all.py --methods sc
    .venv\\Scripts\\python.exe scripts\\run_all.py --methods refine
    .venv\\Scripts\\python.exe scripts\\run_all.py --methods mad
    .venv\\Scripts\\python.exe scripts\\run_all.py --methods custom

一次性全跑：
    .venv\\Scripts\\python.exe scripts\\run_all.py

只跑前 N 题估算花费：
    .venv\\Scripts\\python.exe scripts\\run_all.py --limit 20

要点：
- run_id 固定为 `full-exp_v1-<method>`，同一方法重复跑会**跳过已完成题**（断点续跑）。
- 每跑完一个方法就把八列表写进 `results/table_v1.md`。
- 失败题计入结果、不从分母删除（对应"失败不可删"）。
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from mas import data, runner  # noqa: E402
from mas.config import CONFIG  # noqa: E402

ORDER = ["direct", "cot", "sc", "refine", "mad", "custom"]
LABELS = {
    "direct": "Direct",
    "cot": "CoT",
    "sc": "Self-Consistency",
    "refine": "Self-Refine",
    "mad": "MAD",
    "custom": "自研 PSV",
}


def fmt_rate(value: float | None) -> str:
    return "—" if value is None else f"{value * 100:.1f}"


def write_table(summaries: dict[str, dict], n_expected: int, tag: str) -> Path:
    """按 PPT 要求的八列格式落盘；文件名带 tag，不同轮次互不覆盖。"""
    path = ROOT / "results" / f"table_{tag}.md"
    path.parent.mkdir(parents=True, exist_ok=True)

    lines = [
        f"# 实验二结果表（{tag}）",
        "",
        f"模型 `{CONFIG.model}`，MATH-500 全量 {n_expected} 题，"
        f"`temperature={CONFIG.temperature}`，`top_p={CONFIG.top_p}`，"
        f"`enable_thinking={CONFIG.enable_thinking}`。",
        "",
        "| 方法 | Overall | L1 | L2 | L3 | L4 | L5 | 输入 | 输出 |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for method in ORDER:
        summary = summaries.get(method)
        if not summary:
            lines.append(f"| {LABELS[method]} | — | — | — | — | — | — | — | — |")
            continue
        by_level = summary.get("by_level", {})
        cells = [
            fmt_rate(summary.get("acc")),
            *[fmt_rate(by_level.get(str(level), {}).get("acc")) for level in range(1, 6)],
            f"{summary.get('avg_prompt_tokens', 0):.0f}",
            f"{summary.get('avg_completion_tokens', 0):.0f}",
        ]
        lines.append(f"| {LABELS[method]} | " + " | ".join(cells) + " |")

    lines += [
        "",
        "表注：",
        f"- 准确率 = 规范化后与 `answer` 一致的题数 ÷ 全部 {n_expected} 题。",
        "- L1–L5 在该 level 的题目内部计算，分母分别为 "
        "43 / 90 / 105 / 128 / 134（数据自带 level，不重划）。",
        "- 输入、输出为该列方法的**平均每题 token**（输入、输出分开累计再除以题数）；"
        "总 token = 输入 + 输出。",
        "- 「截断」= 撞 `max_tokens` 上限的题数，截断的答案可能不完整，会被判错。",
        "- 失败题、空答案题计入分母并判错，未从结果中剔除。",
        "",
        "| 方法 | 调用次数/题 | 失败 | 空答案 | 截断 | 跑完时间(s) | run_id |",
        "|---|---|---|---|---|---|---|",
    ]
    for method in ORDER:
        summary = summaries.get(method)
        if not summary:
            continue
        lines.append(
            f"| {LABELS[method]} | {summary.get('avg_calls', 0):.2f} | "
            f"{summary.get('failures', 0)} | {summary.get('empty_pred', 0)} | "
            f"{summary.get('truncated', 0)} | "
            f"{summary.get('elapsed_s', 0)} | `{summary.get('run_id', '')}` |"
        )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--methods", default="all",
                        help="逗号分隔：direct,cot,sc,refine,mad,custom 或 all")
    parser.add_argument("--limit", type=int, default=None, help="只跑前 N 题（估费用）")
    parser.add_argument("--concurrency", type=int, default=None)
    parser.add_argument("--prefix", default="full-exp_v1")
    args = parser.parse_args()

    methods = ORDER if args.methods == "all" else [m.strip() for m in args.methods.split(",")]
    unknown = [m for m in methods if m not in ORDER]
    if unknown:
        print(f"未知方法 {unknown}，可选 {ORDER}")
        return 1

    rows = data.load()
    if args.limit:
        rows = rows[: args.limit]
    tag = args.prefix.split("-", 1)[1] if "-" in args.prefix else args.prefix
    summary_path = ROOT / "results" / f"summary_{tag}.json"
    summaries: dict[str, dict] = {}
    if summary_path.exists():
        # 分批跑时把之前方法的结果读回来，保证表格是累加的
        summaries = json.loads(summary_path.read_text(encoding="utf-8"))
        print(f"读入已有结果 {summary_path.name}：{sorted(summaries)}")

    print(f"模型 {CONFIG.model}｜题数 {len(rows)}｜并发 {args.concurrency or CONFIG.concurrency}｜"
          f"方法 {methods}｜tag {tag}")

    started_all = time.perf_counter()
    for method in methods:
        print(f"\n=== {LABELS[method]} ===")
        started = time.perf_counter()
        summary = runner.run(
            method,
            rows=rows,
            run_id=f"{args.prefix}-{method}",
            concurrency=args.concurrency,
        )
        summaries[method] = summary
        path = write_table(summaries, len(rows), tag)
        print(f"  准确率 {summary['acc']*100:.1f}%｜平均输入 {summary['avg_prompt_tokens']:.0f}"
              f"｜平均输出 {summary['avg_completion_tokens']:.0f}"
              f"｜失败 {summary['failures']}｜空答案 {summary['empty_pred']}"
              f"｜截断 {summary.get('truncated', 0)}"
              f"｜用时 {time.perf_counter()-started:.0f}s")
        print(f"  八列表已写入 {path}")

    total_tokens = sum(
        s["avg_total_tokens"] * s["n"] for s in summaries.values() if s.get("n")
    )
    print(f"\n合计用时 {(time.perf_counter()-started_all)/60:.1f} 分钟，"
          f"合计约 {total_tokens:,.0f} token")
    (summary_path).write_text(
        json.dumps(summaries, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    bad = [m for m, s in summaries.items() if s.get("failures")]
    if bad:
        print(f"注意：{bad} 有失败题，已在表里计入（未剔除），需要时重跑同名 run_id 补齐。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
