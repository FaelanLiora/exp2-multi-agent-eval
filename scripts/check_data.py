"""Step 1 验收：MATH-500 全量 500 题与难度分布。

用法：
    .venv\\Scripts\\python.exe scripts\\check_data.py
"""

from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from mas import data  # noqa: E402


def main() -> int:
    print("下载 / 复用数据集 ...")
    rows = data.load()
    print(f"缓存文件: {data.RAW_FILE}")

    print(f"\n总题数: {len(rows)}")
    print("难度分布（数据自带 level）:")
    for level, count in data.level_counts(rows).items():
        print(f"  L{level}: {count:>3} 题  {'#' * round(count / 5)}")

    subjects = Counter(r.get("subject") or "?" for r in rows)
    print(f"\n学科数: {len(subjects)}，前 8:")
    for name, count in subjects.most_common(8):
        print(f"  {name:<24} {count}")

    print("\n样例（只展示题面开头与标准答案，solution 不打印）:")
    for row in (rows[0], rows[250], rows[-1]):
        problem = " ".join((row["problem"] or "").split())[:90]
        print(f"  [{row['uid']} L{row['level']}] {problem} ...")
        print(f"      answer = {row['answer']}")

    problems = data.check(rows)
    print("\n口径检查:")
    if problems:
        for item in problems:
            print(f"  FAIL: {item}")
        return 1
    print("  500 题全量、level ∈ {1..5}、无空题面/空答案、uid 无重复 -> PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
