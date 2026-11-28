"""冻结的实验参数（一次实验一份）与密钥加载。

设计原则：
1. 所有影响结果的数字只写在 configs/*.yaml 里，代码不留默认魔数，
   这样"六种方法共用同一套设置"是可核验的事实，而不是口头承诺。
2. 密钥只从环境变量 / .env 读取，永远不写进 yaml、日志或 trace。
"""

from __future__ import annotations

import os
from dataclasses import dataclass, asdict, fields
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG = ROOT / "configs" / "exp_v1.yaml"


def load_dotenv(path: Path | None = None) -> None:
    """极简 .env 读取：不覆盖已有环境变量。"""
    path = path or (ROOT / ".env")
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


@dataclass(frozen=True)
class Config:
    # ---- 模型与服务 ----
    model: str
    base_url: str
    api_key_env: str = "DASHSCOPE_API_KEY"

    # ---- 解码参数：六种方法必须一致 ----
    temperature: float = 0.6
    top_p: float = 0.95
    max_tokens: int = 2048
    seed: int | None = 42
    enable_thinking: bool = False

    # ---- 数据集 ----
    dataset: str = "HuggingFaceH4/MATH-500"
    split: str = "test"

    # ---- 各方法的次数参数 ----
    sc_samples: int = 5
    refine_rounds: int = 3
    mad_agents: int = 3
    mad_rounds: int = 4

    # ---- 运行控制 ----
    concurrency: int = 4
    timeout_s: float = 180.0
    max_retries: int = 4

    # ---- 命名 ----
    exp_name: str = "exp_v1"

    def api_key(self) -> str | None:
        key = os.environ.get(self.api_key_env, "").strip()
        return key or None

    def masked_key(self) -> str:
        key = self.api_key()
        if not key:
            return "(未设置)"
        if len(key) <= 10:
            return key[:2] + "***"
        return f"{key[:6]}…{key[-4:]} (len={len(key)})"

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def load_config(path: str | Path | None = None) -> Config:
    """读 yaml 配置；缺失的键用 dataclass 默认值补齐。"""
    load_dotenv()
    path = Path(path) if path else DEFAULT_CONFIG
    data: dict[str, Any] = {}
    if path.exists():
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    known = {f.name for f in fields(Config)}
    unknown = set(data) - known
    if unknown:
        raise ValueError(f"配置里有未知字段 {sorted(unknown)}，请检查 {path}")
    return Config(**data)


CONFIG = load_config()
