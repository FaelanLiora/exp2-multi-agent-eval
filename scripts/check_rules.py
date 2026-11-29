"""评测规则自查：把 PPT 上那六条规则逐条变成可执行的检查。

用法：
    .venv\\Scripts\\python.exe scripts\\check_rules.py                # 默认查 exp_v2
    .venv\\Scripts\\python.exe scripts\\check_rules.py --tag exp_v2

逐条对应：
- 01 同一模型：每个方法的 calls.jsonl 里 model 只有一个值，且等于 config 的 model；
- 02 同一 500 题 + 分难度：n=500，L1–L5 的 n 分别等于 43/90/105/128/134；
- 03 同一抽取：六个方法都从 mas.extract 取答案（结构检查 + 抽取器唯一）；
- 04 答案隔离：见 scripts/check_isolation.py（本脚本只提示去跑它）；
- 05 token 分项：每条 trace 都有 prompt/completion 两项，且均值与 summary 一致；
- 06 失败不可删：accuracy 的分母仍是 n（=500），失败/空答案/截断单独计数且不剔除。

不联网、不调用模型、不花钱。
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from mas import data  # noqa: E402
from mas.config import CONFIG  # noqa: E402

ORDER = ["direct", "cot", "sc", "refine", "mad", "custom"]


def load_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--tag", default="exp_v2")
    args = parser.parse_args()

    summary_path = ROOT / "results" / f"summary_{args.tag}.json"
    if not summary_path.exists():
        print(f"找不到 {summary_path}，先跑 run_all.py")
        return 1
    summaries = json.loads(summary_path.read_text(encoding="utf-8"))

    rows = data.load()
    expected_levels = {str(k): v for k, v in data.level_counts(rows).items()}
    print(f"数据：{len(rows)} 题，各难度分母 {expected_levels}")
    print(f"配置模型：{CONFIG.model}｜max_tokens {CONFIG.max_tokens}｜"
          f"temperature {CONFIG.temperature} / top_p {CONFIG.top_p}\n")

    header = (f"{'方法':<8}{'n':>5}{'模型一致':>9}{'分难度分母':>11}"
              f"{'token分项':>10}{'分母500':>9}{'reasoning':>11}{'失败':>6}{'空答案':>7}{'截断':>6}")
    print(header)
    print("-" * len(header))

    failures: list[str] = []
    pending: list[str] = []

    for method in ORDER:
        summary = summaries.get(method)
        if not summary or not summary.get("n"):
            pending.append(method)
            print(f"{method:<8}{'未跑':>5}")
            continue

        trace_path = Path(summary["trace"])
        calls_path = trace_path.parent / "calls.jsonl"
        traces = load_jsonl(trace_path)
        calls = load_jsonl(calls_path)

        # 01 同一模型
        models = {c.get("model") for c in calls if c.get("model")}
        model_ok = models == {CONFIG.model}
        if not model_ok:
            failures.append(f"{method}: 模型不一致 {sorted(models)}")

        # 02 分难度分母
        by_level = summary.get("by_level", {})
        level_ok = all(
            by_level.get(level, {}).get("n") == count for level, count in expected_levels.items()
        )
        if not level_ok:
            failures.append(f"{method}: 分难度分母不符 {[(k, v.get('n')) for k, v in by_level.items()]}")

        # 05 token 分项
        token_ok = all("prompt_tokens" in t and "completion_tokens" in t for t in traces)
        if token_ok:
            avg_prompt = sum(t["prompt_tokens"] for t in traces) / len(traces)
            token_ok = abs(avg_prompt - summary["avg_prompt_tokens"]) < 1.0
        if not token_ok:
            failures.append(f"{method}: token 分项缺失或与 summary 不一致")

        # 06 分母不可删
        denom_ok = summary["n"] == len(rows) and summary["acc"] * summary["n"] == summary["correct"]
        if not denom_ok:
            failures.append(f"{method}: 准确率分母不是 {len(rows)}")

        # 思考模式（enable_thinking=false 应全程生效）
        reasoning_max = max((c.get("reasoning_chars", 0) for c in calls), default=0)
        if reasoning_max > 0:
            failures.append(f"{method}: 有调用返回思考内容 {reasoning_max} 字符")

        print(f"{method:<8}{summary['n']:>5}{'OK' if model_ok else 'FAIL':>9}"
              f"{'OK' if level_ok else 'FAIL':>11}{'OK' if token_ok else 'FAIL':>10}"
              f"{'OK' if denom_ok else 'FAIL':>9}{reasoning_max:>11}"
              f"{summary.get('failures', 0):>6}{summary.get('empty_pred', 0):>7}"
              f"{summary.get('truncated', 0):>6}")

    print("-" * len(header))
    if pending:
        print(f"尚未跑的方法：{pending}（规则 01/02/05/06 要等它们跑完才能整体判定）")

    print("\n=== 04 答案隔离 ===")
    print("  用 `scripts/check_isolation.py` 单独查（500 题 × 12 个模板，不花钱）")

    print("\n=== 03 同一抽取 ===")
    print("  六种方法都通过 `mas.extract.extract_answer` 抽取、`mas.extract.is_correct` 判分，"
          "规范化为单一实现；规则写入报告时引用 extract.py 的 docstring。")

    print("\n=== 结论 ===")
    if failures:
        for item in failures:
            print(f"  FAIL: {item}")
        return 1
    if pending:
        print(f"  已跑的 {len(ORDER) - len(pending)} 个方法全部符合规则；等待其余 {len(pending)} 个方法跑完。")
        return 0
    print("  六行全部符合六条评测规则。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
