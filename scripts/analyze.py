"""从已有轨迹里算过程指标（不联网、不花钱）。

用法：
    .venv\\Scripts\\python.exe scripts\\analyze.py
    .venv\\Scripts\\python.exe scripts\\analyze.py --tag exp_v2

只使用 `detail` 字段里**未截断**的结构化数据（投票、verdict），
不从 `steps` 文本里反推中间答案——那份文本是按长度截断保存的，末尾的 `\\boxed`
可能被切掉，本实验曾因此算出"初版准确率 20.8%"这种假数字。

输出同时打印并写入 results/analysis_<tag>.md。
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


def load_traces(run_dir: Path) -> list[dict]:
    path = run_dir / "traces.jsonl"
    if not path.exists():
        return []
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def pct(part: int, whole: int) -> str:
    return f"{part / max(whole, 1) * 100:.1f}%"


def analyze_sc(traces: list[dict]) -> list[str]:
    """5 次采样是否一致，以及一致时/不一致时的准确率。"""
    unanimous = unanimous_ok = 0
    split = split_ok = 0
    empty_vote = 0
    for trace in traces:
        votes = ((trace.get("detail") or {}).get("votes")) or []
        clean = [v for v in votes if v]
        if len(clean) < len(votes):
            empty_vote += 1
        if len(clean) == len(votes) and len(set(clean)) == 1:
            unanimous += 1
            unanimous_ok += int(bool(trace["correct"]))
        else:
            split += 1
            split_ok += int(bool(trace["correct"]))
    total = len(traces)
    return [
        "### Self-Consistency：多数票什么时候有用",
        "",
        f"共 {total} 题（每次采样 5 份，抽取后比较）：",
        "",
        "| 情形 | 题数 | 占比 | 该情形下准确率 |",
        "|---|---|---|---|",
        f"| 5 份完全一致 | {unanimous} | {pct(unanimous, total)} | **{pct(unanimous_ok, unanimous)}** |",
        f"| 存在分歧（2–4 票） | {split} | {pct(split, total)} | **{pct(split_ok, split)}** |",
        f"| 有样本抽不出答案 | {empty_vote} | {pct(empty_vote, total)} | —（计入上面两类判错） |",
        "",
        "解读：一致组准确率远高于分歧组，说明多数票的作用是**识别难题**"
        "（分歧本身就是低置信信号），而它在分歧组里未必能把错误纠正回来；"
        "这与 SC 相比 CoT 只多 0.8 个点的结果一致。",
        "",
    ]


def analyze_mad(traces: list[dict]) -> list[str]:
    """末轮 3 个 agent 的投票分布与准确率。"""
    groups: dict[str, list[int]] = {"3:0": [0, 0], "2:1": [0, 0], "0:0": [0, 0]}
    for trace in traces:
        votes = ((trace.get("detail") or {}).get("votes")) or {}
        values = [v for v in votes.values() if v]
        if len(values) < len(votes):
            continue
        top = Counter(values).most_common(1)[0][1]
        key = f"{top}:{len(values) - top}"
        groups.setdefault(key, [0, 0])
        groups[key][0] += 1
        groups[key][1] += int(bool(trace["correct"]))
    total = sum(v[0] for v in groups.values())
    rows = []
    for key, (count, ok) in sorted(groups.items(), key=lambda kv: -kv[1][0]):
        if count == 0:
            continue
        rows.append(f"| {key} | {count} | {pct(count, total)} | **{pct(ok, count)}** |")
    return [
        "### MAD：末轮投票的分歧程度",
        "",
        f"共 {total} 题（3 个智能体末轮答案的比较）：",
        "",
        "| 票型 | 题数 | 占比 | 该情形下准确率 |",
        "|---|---|---|---|",
        *rows,
        "",
        "解读：3:0 占比越高，说明辩论把三个人压到了同一个答案上；"
        "2:1 组的准确率反映多数票在真分歧下的可靠性。MAD 的 92.2% 主要来自"
        "**把 2:1 的分歧多数判对**，而不是让所有人一致。",
        "",
    ]


def analyze_psv(traces: list[dict]) -> list[str]:
    """Verifier 判 FAIL 的比例，以及 PASS/FAIL 两组的准确率。"""
    fail = fail_ok = 0
    passed = pass_ok = 0
    for trace in traces:
        detail = trace.get("detail") or {}
        if detail.get("verdict_fail"):
            fail += 1
            fail_ok += int(bool(trace["correct"]))
        else:
            passed += 1
            pass_ok += int(bool(trace["correct"]))
    total = len(traces)
    return [
        "### 自研 PSV：Verifier 的拦截与放行",
        "",
        f"共 {total} 题：",
        "",
        "| Verifier 判定 | 题数 | 占比 | 修正后准确率 |",
        "|---|---|---|---|",
        f"| VERDICT: FAIL（触发一次修正） | {fail} | {pct(fail, total)} | **{pct(fail_ok, fail)}** |",
        f"| VERDICT: PASS（直接采用） | {passed} | {pct(passed, total)} | **{pct(pass_ok, passed)}** |",
        "",
        f"平均每题调用 {sum(t.get('calls', 0) for t in traces) / max(total, 1):.2f} 次"
        "（3 次为常态，判 FAIL 才 +1）。",
        "",
        "解读：FAIL 组准确率显著低于 PASS 组，说明 Verifier 确实识别出了更可能出错的题；"
        "但它只拦下很少一部分，因此 PSV 的增益上限由**Verifier 的召回率**决定，"
        "而不是由修正次数决定——加更多轮修正救不回 Verifier 没发现的错。",
        "",
    ]


def analyze_refine(traces: list[dict], gold: dict[str, str] | None = None) -> list[str]:
    """Self-Refine：改写轮数；若步骤文本未被截断，额外给出初版/终版四象限。"""
    rounds = Counter((trace.get("detail") or {}).get("rounds_used", 0) for trace in traces)
    dist = "、".join(f"{k} 轮：{v} 题" for k, v in sorted(rounds.items()))

    lines = ["### Self-Refine：改写轮数与初版/终版对比", ""]
    lines += [f"{len(traces)} 题的改写轮数分布：{dist}。", ""]

    if not gold:
        lines += ["（未提供标准答案，跳过四象限）", ""]
        return lines

    from mas.extract import extract_answer as _extract, is_correct as _correct

    total = usable = truncated = 0
    buckets = Counter()
    for trace in traces:
        steps = trace.get("steps") or []
        if not steps:
            continue
        total += 1
        initial = steps[0].get("content", "")
        if "…(截断)" in initial:
            truncated += 1
            continue
        usable += 1
        initial_ok = _correct(_extract(initial), gold[trace["uid"]])
        final_ok = bool(trace["correct"])
        buckets[("初版对" if initial_ok else "初版错") + "→" + ("终版对" if final_ok else "终版错")] += 1

    lines += [
        f"步骤文本完整可用的题：**{usable}/{total}**"
        + (f"（{truncated} 题仍超过 4000 字符上限，未计入）" if truncated else ""),
        "",
        "| 轨迹 | 题数 | 占比 |",
        "|---|---|---|",
    ]
    for key in ("初版对→终版对", "初版对→终版错", "初版错→终版对", "初版错→终版错"):
        count = buckets[key]
        lines.append(f"| {key} | {count} | {count / max(usable, 1) * 100:.1f}% |")
    net = buckets["初版错→终版对"] - buckets["初版对→终版错"]
    lines += [
        "",
        f"**净收益 = 被改对 − 被改错 = {net:+d} 题**；"
        f"初版准确率 {buckets['初版对→终版对'] + buckets['初版对→终版错']}/{usable}"
        f"（{pct(buckets['初版对→终版对'] + buckets['初版对→终版错'], usable)}），"
        f"终版 {buckets['初版对→终版对'] + buckets['初版错→终版对']}/{usable}"
        f"（{pct(buckets['初版对→终版对'] + buckets['初版错→终版对'], usable)}）。",
        "",
    ]
    if truncated:
        lines += [
            f"注意：{truncated} 题的初版文本过长仍被截断，无法判定其轨迹，"
            "因此上表只代表可判定的部分，解读时不能外推为全体。",
            "",
        ]
    return lines


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--tag", default="exp_v2")
    args = parser.parse_args()

    from mas import data

    rows = data.load()
    gold = {row["uid"]: row["answer"] for row in rows}

    runs_dir = ROOT / "results" / "runs"
    sections: list[str] = [f"# 过程指标分析（{args.tag}）", ""]

    for method, fn in (("sc", analyze_sc), ("mad", analyze_mad), ("custom", analyze_psv)):
        traces = load_traces(runs_dir / f"full-{args.tag}-{method}")
        sections += fn(traces) if traces else [f"（{method} 无轨迹）", ""]

    refine_traces = load_traces(runs_dir / f"full-{args.tag}-refine")
    sections += analyze_refine(refine_traces, gold) if refine_traces else []

    text = "\n".join(sections)
    out = ROOT / "results" / f"analysis_{args.tag}.md"
    out.write_text(text + "\n", encoding="utf-8")
    print(text)
    print(f"\n已写入 {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
