"""MATH-500 数据加载与本地缓存。

口径：
- 数据集 HuggingFaceH4/MATH-500，split=test，**500 题全量**，不抽子集。
- 难度用数据自带的 `level`（1–5），不重新划分。
- `answer` 与 `solution` 只进入评测环节；构造提示词时只允许读 `problem`。
"""

from __future__ import annotations

import json
import os
from pathlib import Path

from mas.config import CONFIG, ROOT

RAW_DIR = ROOT / "data" / "raw"
RAW_FILE = RAW_DIR / "math500.jsonl"

FIELDS = ("problem", "answer", "solution", "subject", "level", "unique_id")


def _apply_hf_mirror() -> None:
    """国内直连 huggingface.co 常被重置，默认走镜像；可用 .env 覆盖。"""
    os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")


def download(force: bool = False) -> Path:
    """把数据集落盘成 jsonl，已存在则直接复用（离线可复现）。"""
    if RAW_FILE.exists() and not force:
        return RAW_FILE

    _apply_hf_mirror()
    from datasets import load_dataset  # 延迟导入，避免无网络时连 import 都失败

    ds = load_dataset(CONFIG.dataset, split=CONFIG.split)
    print(f"[data] loaded {len(ds)} rows, features={list(ds.features)}")

    RAW_DIR.mkdir(parents=True, exist_ok=True)
    with RAW_FILE.open("w", encoding="utf-8") as fh:
        for idx, row in enumerate(ds):
            item = {key: row.get(key) for key in FIELDS}
            item["uid"] = str(row.get("unique_id") or f"math500-{idx:04d}")
            item["level"] = int(item["level"]) if item.get("level") is not None else 0
            fh.write(json.dumps(item, ensure_ascii=False) + "\n")
    return RAW_FILE


def load() -> list[dict]:
    """读取本地缓存；不存在时先下载。返回按 uid 排序的 500 条记录。"""
    if not RAW_FILE.exists():
        download()
    rows = [json.loads(line) for line in RAW_FILE.read_text(encoding="utf-8").splitlines() if line.strip()]
    rows.sort(key=lambda r: r["uid"])
    return rows


def level_counts(rows: list[dict]) -> dict[int, int]:
    counts: dict[int, int] = {}
    for row in rows:
        counts[row["level"]] = counts.get(row["level"], 0) + 1
    return dict(sorted(counts.items()))


def check(rows: list[dict]) -> list[str]:
    """返回问题清单；空列表表示数据符合口径。"""
    problems: list[str] = []
    if len(rows) != 500:
        problems.append(f"题目数应为 500，实际 {len(rows)}")
    levels = level_counts(rows)
    if set(levels) - {1, 2, 3, 4, 5}:
        problems.append(f"出现非法 level: {sorted(set(levels) - {1,2,3,4,5})}")
    if sum(levels.values()) != len(rows):
        problems.append("level 计数总和与题目数不一致")
    empty = [r["uid"] for r in rows if not (r.get("problem") or "").strip()]
    if empty:
        problems.append(f"{len(empty)} 题 problem 为空，例如 {empty[:3]}")
    no_answer = [r["uid"] for r in rows if not (r.get("answer") or "").strip()]
    if no_answer:
        problems.append(f"{len(no_answer)} 题 answer 为空，例如 {no_answer[:3]}")
    dup = len(rows) - len({r["uid"] for r in rows})
    if dup:
        problems.append(f"uid 重复 {dup} 条")
    return problems
