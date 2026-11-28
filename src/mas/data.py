"""MATH-500 数据加载与本地缓存（只用标准库，不依赖 datasets/pyarrow）。

口径：
- 数据集 HuggingFaceH4/MATH-500，split=test，**500 题全量**，不抽子集。
- 难度用数据自带的 `level`（1–5），不重新划分。
- `answer` 与 `solution` 只进入评测环节；构造提示词时只允许读 `problem`。

为什么不装 `datasets`：它会把 pyarrow（几十 MB）一起拖下来，而这里只需要 500 行
文本。仓库里有现成的 `test.jsonl`，直接用 urllib 取一次、落盘缓存，离线可复现。
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from pathlib import Path

from mas.config import ROOT

RAW_DIR = ROOT / "data" / "raw"
RAW_FILE = RAW_DIR / "math500.jsonl"

FIELDS = ("problem", "answer", "solution", "subject", "level", "unique_id")

# 优先单个 jsonl 文件；镜像在前，官方在后
JSONL_SOURCES = [
    "https://hf-mirror.com/datasets/HuggingFaceH4/MATH-500/resolve/main/test.jsonl",
    "https://huggingface.co/datasets/HuggingFaceH4/MATH-500/resolve/main/test.jsonl",
]

# 兜底：datasets-server 分页接口（每页 100 行）
ROWS_API = (
    "https://datasets-server.huggingface.co/rows"
    "?dataset=HuggingFaceH4%2FMATH-500&config=default&split=test&offset={offset}&length={length}"
)

_UA = {"User-Agent": "curl/8.0"}


def _fetch(url: str, timeout: float = 60.0) -> bytes:
    request = urllib.request.Request(url, headers=_UA)
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read()


def _from_jsonl() -> list[dict]:
    errors: list[str] = []
    for url in JSONL_SOURCES:
        try:
            raw = _fetch(url)
            rows = [json.loads(line) for line in raw.decode("utf-8").splitlines() if line.strip()]
            if len(rows) >= 500:
                print(f"[data] 来源 {url}，{len(rows)} 行")
                return rows
            errors.append(f"{url}: 只有 {len(rows)} 行")
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{url}: {type(exc).__name__} {exc}")
    raise RuntimeError("jsonl 源全部失败：" + "; ".join(errors))


def _from_rows_api() -> list[dict]:
    rows: list[dict] = []
    for offset in range(0, 500, 100):
        payload = json.loads(_fetch(ROWS_API.format(offset=offset, length=100)).decode("utf-8"))
        rows.extend(item["row"] for item in payload["rows"])
    print(f"[data] 来源 datasets-server，{len(rows)} 行")
    return rows


def download(force: bool = False) -> Path:
    """把数据集落盘成 jsonl，已存在则直接复用。"""
    if RAW_FILE.exists() and not force:
        return RAW_FILE

    try:
        rows = _from_jsonl()
    except RuntimeError as exc:
        print(f"[data] jsonl 源不可用，改用分页接口（{exc}）")
        rows = _from_rows_api()

    RAW_DIR.mkdir(parents=True, exist_ok=True)
    with RAW_FILE.open("w", encoding="utf-8") as fh:
        for index, row in enumerate(rows):
            item = {key: row.get(key) for key in FIELDS}
            item["uid"] = str(row.get("unique_id") or f"math500-{index:04d}")
            item["level"] = int(item["level"]) if item.get("level") is not None else 0
            fh.write(json.dumps(item, ensure_ascii=False) + "\n")
    return RAW_FILE


def load() -> list[dict]:
    if not RAW_FILE.exists():
        download()
    rows = [
        json.loads(line)
        for line in RAW_FILE.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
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
        problems.append(f"出现非法 level: {sorted(set(levels) - {1, 2, 3, 4, 5})}")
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
