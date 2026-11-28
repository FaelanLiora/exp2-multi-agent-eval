"""批量跑一种方法：并发、断点续跑、逐题记账。

每条设计都对应一条实验约束：
1. **断点续跑**：逐题追加写 `results/runs/<run_id>/traces.jsonl`，重跑同 run_id 跳过已完成题，
   中断不丢数据、不重复计费。
2. **失败可见**：单题异常写进 `error` 字段并计为失败，不剔除——对应"失败不可删"。
3. **逐题记账**：每题单独统计 calls / prompt_tokens / completion_tokens，
   最后才能算"平均每题 token"。
4. **答案隔离**：提示词只由 problem 构造，gold 只在评测阶段使用。
"""

from __future__ import annotations

import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from mas import data
from mas.config import CONFIG, ROOT
from mas.extract import extract_answer, is_correct, normalize
from mas.llm import LLMClient, LLMError
from mas.methods import METHODS, MethodOutput

RUNS_DIR = ROOT / "results" / "runs"

# 自研方法注册（未实现时不影响前五个）
try:
    from mas.custom import custom as _custom

    METHODS.setdefault("custom", _custom)
except ImportError:  # pragma: no cover
    pass


@dataclass
class RowResult:
    method: str
    uid: str
    level: int
    subject: str
    pred: str | None
    pred_norm: str
    gold_norm: str
    correct: bool
    calls: int
    prompt_tokens: int
    completion_tokens: int
    latency_ms: float
    error: str = ""
    steps: list[dict[str, str]] | None = None
    detail: dict[str, Any] | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "method": self.method,
            "uid": self.uid,
            "level": self.level,
            "subject": self.subject,
            "pred": self.pred,
            "pred_norm": self.pred_norm,
            "gold_norm": self.gold_norm,
            "correct": self.correct,
            "calls": self.calls,
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "total_tokens": self.prompt_tokens + self.completion_tokens,
            "latency_ms": round(self.latency_ms, 1),
            "error": self.error,
            "steps": self.steps,
            "detail": self.detail,
        }


def _done_uids(trace_path: Path) -> set[str]:
    if not trace_path.exists():
        return set()
    done: set[str] = set()
    for line in trace_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            done.add(json.loads(line)["uid"])
        except (json.JSONDecodeError, KeyError):
            continue
    return done


def _usage_for(client: LLMClient, uid: str) -> tuple[int, int, int]:
    """并发下按 uid 从台账里捞这道题的所有调用。"""
    records = [r for r in client.calls if r.get("uid") == uid]
    return (
        len(records),
        sum(r["prompt_tokens"] for r in records),
        sum(r["completion_tokens"] for r in records),
    )


def run(
    method: str,
    *,
    limit: int | None = None,
    run_id: str | None = None,
    concurrency: int | None = None,
    rows: list[dict] | None = None,
    keep_steps: bool = True,
    progress: bool = True,
) -> dict[str, Any]:
    if method not in METHODS:
        raise ValueError(f"未知方法 {method}，可选：{sorted(METHODS)}")

    fn: Callable[..., MethodOutput] = METHODS[method]
    rows = rows if rows is not None else data.load()
    if limit:
        rows = rows[:limit]

    run_id = run_id or f"{time.strftime('%Y%m%d-%H%M%S')}-{method}"
    out_dir = RUNS_DIR / run_id
    out_dir.mkdir(parents=True, exist_ok=True)
    trace_path = out_dir / "traces.jsonl"
    calls_path = out_dir / "calls.jsonl"

    done = _done_uids(trace_path)
    todo = [row for row in rows if row["uid"] not in done]
    print(f"[{method}] run={run_id} 共 {len(rows)} 题，已完成 {len(done)}，待跑 {len(todo)}")

    client = LLMClient()
    write_lock = threading.Lock()
    calls_fh = calls_path.open("a", encoding="utf-8")

    def flush_call(record: dict[str, Any]) -> None:
        # 所有调用落盘：即使进程被杀，也能查清花了多少 token
        with write_lock:
            calls_fh.write(json.dumps(record, ensure_ascii=False) + "\n")
            calls_fh.flush()

    client.sink = flush_call
    started_all = time.perf_counter()

    def work(row: dict) -> RowResult:
        uid = row["uid"]
        started = time.perf_counter()
        try:
            output = fn(client, row["problem"], uid=uid)
            error = ""
        except LLMError as exc:
            return RowResult(
                method=method, uid=uid, level=row["level"],
                subject=row.get("subject") or "", pred=None, pred_norm="",
                gold_norm=normalize(row["answer"]), correct=False,
                calls=0, prompt_tokens=0, completion_tokens=0,
                latency_ms=(time.perf_counter() - started) * 1000, error=str(exc),
            )

        calls, prompt_tokens, completion_tokens = _usage_for(client, uid)
        pred = extract_answer(output.final_text)
        return RowResult(
            method=method,
            uid=uid,
            level=row["level"],
            subject=row.get("subject") or "",
            pred=pred,
            pred_norm=normalize(pred),
            gold_norm=normalize(row["answer"]),
            correct=is_correct(pred, row["answer"]),
            calls=calls,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            latency_ms=(time.perf_counter() - started) * 1000,
            steps=output.steps if keep_steps else None,
            detail=output.detail or None,
        )

    try:
        with ThreadPoolExecutor(max_workers=concurrency or CONFIG.concurrency) as pool:
            futures = {pool.submit(work, row): row for row in todo}
            finished = 0
            for future in as_completed(futures):
                result = future.result()
                with write_lock:
                    with trace_path.open("a", encoding="utf-8") as fh:
                        fh.write(json.dumps(result.as_dict(), ensure_ascii=False) + "\n")
                        fh.flush()
                finished += 1
                if progress and (finished % 10 == 0 or finished == len(todo)):
                    print(f"  进度 {finished}/{len(todo)}  用时 {time.perf_counter()-started_all:.0f}s")
    finally:
        calls_fh.close()

    summary = summarize(trace_path, method)
    summary.update(_truncation_stats(calls_path))
    summary.update(
        {
            "run_id": run_id,
            "trace": str(trace_path),
            "elapsed_s": round(time.perf_counter() - started_all, 1),
        }
    )
    (out_dir / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return summary


def _truncation_stats(calls_path: Path) -> dict[str, int]:
    """统计撞 max_tokens 上限的调用数（按 uid 取最后一次调用）。

    截断意味着答案很可能没写出来，会被判错——这个数字必须进日志和报告，
    否则"某方法准确率低"可能只是被输出上限卡住了。
    """
    if not calls_path.exists():
        return {"truncated": 0, "calls": 0}
    last: dict[str, str] = {}
    calls = 0
    for line in calls_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            continue
        calls += 1
        uid = str(record.get("uid") or "")
        if uid:
            last[uid] = record.get("finish_reason") or ""
    return {
        "truncated": sum(1 for reason in last.values() if reason == "length"),
        "calls": calls,
    }


def summarize(trace_path: Path, method: str) -> dict[str, Any]:
    """按题聚合：总体准确率、分难度、平均 token、失败数。"""
    records: list[dict[str, Any]] = []
    if trace_path.exists():
        records = [
            json.loads(line)
            for line in trace_path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
    total = len(records)
    if total == 0:
        return {"method": method, "n": 0}

    by_level: dict[str, dict[str, Any]] = {}
    for level in sorted({r["level"] for r in records}):
        subset = [r for r in records if r["level"] == level]
        correct = sum(1 for r in subset if r["correct"])
        by_level[str(level)] = {
            "n": len(subset),
            "correct": correct,
            "acc": round(correct / len(subset), 4),
            "avg_total_tokens": round(sum(r["total_tokens"] for r in subset) / len(subset), 1),
        }

    correct = sum(1 for r in records if r["correct"])
    return {
        "method": method,
        "n": total,
        "correct": correct,
        "acc": round(correct / total, 4),
        "by_level": by_level,
        "avg_prompt_tokens": round(sum(r["prompt_tokens"] for r in records) / total, 1),
        "avg_completion_tokens": round(sum(r["completion_tokens"] for r in records) / total, 1),
        "avg_total_tokens": round(sum(r["total_tokens"] for r in records) / total, 1),
        "avg_calls": round(sum(r["calls"] for r in records) / total, 2),
        "failures": sum(1 for r in records if r["error"]),
        "empty_pred": sum(1 for r in records if not r["pred"]),
    }
