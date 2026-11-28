"""环境自检：解释器、依赖、冻结参数、密钥、数据缓存。

用法：
    .venv\\Scripts\\python.exe scripts\\check_env.py

输出直接贴进 notes/环境快照.md，也是日志 Step 0 的证据。
全部通过时最后一行是 ALL CHECKS PASSED。
"""

from __future__ import annotations

import platform
import sys
from importlib import metadata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from mas.config import CONFIG  # noqa: E402

CORE = ["openai", "pyyaml", "tqdm"]


def line(title: str) -> None:
    print(f"\n=== {title} " + "=" * max(0, 44 - len(title)))


def main() -> int:
    problems: list[str] = []

    line("运行环境")
    print(f"python      : {sys.version.split()[0]}  ({sys.executable})")
    print(f"platform    : {platform.platform()}")
    print(f"project root: {ROOT}")

    line("依赖版本")
    for name in CORE:
        try:
            print(f"{name:<12}: {metadata.version(name)}")
        except metadata.PackageNotFoundError:
            print(f"{name:<12}: MISSING")
            problems.append(f"缺少依赖 {name}：pip install -r requirements.txt")

    line("冻结参数（configs/exp_v1.yaml）")
    cfg = CONFIG
    print(f"model           : {cfg.model}")
    print(f"base_url        : {cfg.base_url}")
    print(f"enable_thinking : {cfg.enable_thinking}")
    print(f"temperature     : {cfg.temperature}")
    print(f"top_p           : {cfg.top_p}")
    print(f"max_tokens      : {cfg.max_tokens}")
    print(f"seed            : {cfg.seed}")
    print(f"dataset         : {cfg.dataset} [{cfg.split}]")
    print(f"sc/refine/mad   : {cfg.sc_samples} 次 / {cfg.refine_rounds} 轮 / "
          f"{cfg.mad_agents} 智能体 × {cfg.mad_rounds} 轮")
    print(f"concurrency     : {cfg.concurrency}")

    line("密钥")
    if cfg.api_key():
        print(f"{cfg.api_key_env}: 已设置 {cfg.masked_key()}")
    else:
        print(f"{cfg.api_key_env}: 未设置（Step 2 才需要：复制 .env.example 为 .env 填 Key）")

    line("数据集缓存")
    raw_file = ROOT / "data" / "raw" / "math500.jsonl"
    if raw_file.exists():
        rows = [x for x in raw_file.read_text(encoding="utf-8").splitlines() if x.strip()]
        print(f"data/raw    : math500.jsonl，{len(rows)} 行")
        if len(rows) == 500:
            print("             500 题全量 -> OK")
    else:
        print("data/raw    : 尚未下载（跑 scripts/check_data.py）")

    line("结论")
    if problems:
        for item in problems:
            print(f"TODO: {item}")
        return 1
    print("ALL CHECKS PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
