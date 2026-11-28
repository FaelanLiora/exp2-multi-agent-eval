"""Step 0 自检：环境、依赖、冻结参数、密钥、Git 状态。

用法：
    .venv\\Scripts\\python scripts\\check_env.py

全部通过时最后一行打印 "ALL CHECKS PASSED"。
这个脚本是实验日志 000 条的证据来源，输出可以直接贴进 GitHub。
"""

from __future__ import annotations

import platform
import subprocess
import sys
from importlib import metadata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from mas.config import CONFIG  # noqa: E402

CORE = ["openai", "pyyaml", "tenacity", "tqdm"]
OPTIONAL = ["pandas", "matplotlib"]  # 只有出图表时需要


def line(title: str) -> None:
    print(f"\n=== {title} " + "=" * max(0, 46 - len(title)))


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
            problems.append(f"缺少核心依赖 {name}（pip install -r requirements.txt）")
    for name in OPTIONAL:
        try:
            print(f"{name:<12}: {metadata.version(name)}  (可选)")
        except metadata.PackageNotFoundError:
            print(f"{name:<12}: 未安装  (可选，出图时才需要)")

    line("冻结参数（configs/*.yaml）")
    cfg = CONFIG
    print(f"exp_name        : {cfg.exp_name}")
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
        print(f"{cfg.api_key_env}: 未设置")
        problems.append("没有 API Key：复制 .env.example 为 .env 并填入 DASHSCOPE_API_KEY")

    line("Git")
    if (ROOT / ".git").exists():
        try:
            branch = subprocess.run(
                ["git", "rev-parse", "--abbrev-ref", "HEAD"],
                cwd=ROOT, capture_output=True, text=True, check=True,
            ).stdout.strip()
            commits = subprocess.run(
                ["git", "rev-list", "--count", "HEAD"],
                cwd=ROOT, capture_output=True, text=True,
            ).stdout.strip()
            remote = subprocess.run(
                ["git", "remote", "-v"],
                cwd=ROOT, capture_output=True, text=True,
            ).stdout.strip()
            print(f"repo        : 已初始化（branch={branch}, commits={commits or 0}）")
            print(f"remote      : {remote or '(未配置)'}")
        except subprocess.CalledProcessError as exc:
            print(f"git 查询失败: {exc}")
    else:
        print("repo        : 尚未 git init")
        problems.append("还没有 git 仓库")

    line("数据集缓存")
    raw_file = ROOT / "data" / "raw" / "math500.jsonl"
    if raw_file.exists():
        rows = [ln for ln in raw_file.read_text(encoding="utf-8").splitlines() if ln.strip()]
        print(f"data/raw    : math500.jsonl，{len(rows)} 行")
        if len(rows) == 500:
            print("             500 题全量 -> OK")
    else:
        print("data/raw    : 尚未下载（跑 scripts/check_data.py 或 mas.data.load()）")

    line("结论")
    if problems:
        for item in problems:
            print(f"TODO: {item}")
        return 1
    print("ALL CHECKS PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
