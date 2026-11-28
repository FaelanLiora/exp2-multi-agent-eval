"""统一推理层：六种方法共用。

它只做四件事，对应实验的四条硬约束：
1. **同一模型 / 同一解码**：temperature、top_p、max_tokens、enable_thinking 全部来自
   configs/exp_v1.yaml，调用方不允许自己传一套。
2. **token 分项记账**：每次调用记录 prompt_tokens 与 completion_tokens，不估算、不补算。
3. **失败可见**：重试耗尽后抛 LLMError，由上层记 failure，绝不静默跳过。
4. **答案隔离**：这一层只发送调用方给的 messages，自己永远不读 answer/solution。

另外记录 `reasoning_chars`：如果 enable_thinking 没真正关掉，输出 token 会成倍增加，
而这件事在结果表里看不出来——只能靠每次调用的思考内容长度来证明。
"""

from __future__ import annotations

import json
import random
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Callable

from openai import APIConnectionError, APIStatusError, OpenAI, RateLimitError

from mas.config import CONFIG, Config


class LLMError(RuntimeError):
    """重试耗尽后的失败：上层必须计为 failure，而不是丢弃。"""


@dataclass
class Usage:
    calls: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    failures: int = 0

    @property
    def total_tokens(self) -> int:
        return self.prompt_tokens + self.completion_tokens

    def add(self, prompt_tokens: int, completion_tokens: int) -> None:
        self.calls += 1
        self.prompt_tokens += prompt_tokens
        self.completion_tokens += completion_tokens

    def as_dict(self) -> dict[str, int]:
        return {
            "calls": self.calls,
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "total_tokens": self.total_tokens,
            "failures": self.failures,
        }


@dataclass
class LLMClient:
    config: Config = field(default_factory=lambda: CONFIG)
    sink: Callable[[dict[str, Any]], None] | None = None
    usage: Usage = field(default_factory=Usage)
    calls: list[dict[str, Any]] = field(default_factory=list)
    seed_supported: bool = True

    def __post_init__(self) -> None:
        key = self.config.api_key()
        if not key:
            raise RuntimeError(
                f"没有读到 {self.config.api_key_env}：把 .env 里的占位符换成真实 Key"
            )
        # max_retries=0：重试自己控制，才能把每次失败记进台账
        self._client = OpenAI(
            api_key=key,
            base_url=self.config.base_url,
            timeout=self.config.timeout_s,
            max_retries=0,
        )
        # 并发跑 500 题时台账必须原子更新，否则汇总数会比实际调用少
        self._lock = threading.Lock()

    def chat(
        self,
        messages: list[dict[str, str]],
        *,
        tag: str = "",
        meta: dict[str, Any] | None = None,
    ) -> str:
        cfg = self.config
        payload: dict[str, Any] = {
            "model": cfg.model,
            "messages": messages,
            "temperature": cfg.temperature,
            "top_p": cfg.top_p,
            "max_tokens": cfg.max_tokens,
            "extra_body": {"enable_thinking": cfg.enable_thinking},
        }
        if cfg.seed is not None and self.seed_supported:
            payload["seed"] = cfg.seed

        last_error: Exception | None = None
        for attempt in range(cfg.max_retries + 1):
            started = time.perf_counter()
            try:
                resp = self._client.chat.completions.create(**payload)
            except APIStatusError as exc:
                # 有的端点不认 seed，去掉后重试一次并记住
                if exc.status_code == 400 and "seed" in str(exc).lower() and self.seed_supported:
                    self.seed_supported = False
                    payload.pop("seed", None)
                    continue
                last_error = exc
                if exc.status_code in (400, 401, 403, 404):
                    break  # 配置类错误，重试无意义
            except (RateLimitError, APIConnectionError) as exc:
                last_error = exc
            except Exception as exc:  # noqa: BLE001
                last_error = exc
            else:
                latency_ms = (time.perf_counter() - started) * 1000
                message = resp.choices[0].message
                text = message.content or ""
                reasoning = getattr(message, "reasoning_content", None)
                if reasoning is None and getattr(message, "model_extra", None):
                    reasoning = (message.model_extra or {}).get("reasoning_content")
                usage = resp.usage
                prompt_tokens = getattr(usage, "prompt_tokens", 0) or 0
                completion_tokens = getattr(usage, "completion_tokens", 0) or 0
                record = {
                    "tag": tag,
                    "attempt": attempt,
                    "model": resp.model,
                    "prompt_tokens": prompt_tokens,
                    "completion_tokens": completion_tokens,
                    "total_tokens": prompt_tokens + completion_tokens,
                    "reasoning_chars": len(reasoning or ""),
                    "latency_ms": round(latency_ms, 1),
                    "finish_reason": resp.choices[0].finish_reason,
                    "chars": len(text),
                    **(meta or {}),
                }
                with self._lock:
                    self.usage.add(prompt_tokens, completion_tokens)
                    self.calls.append(record)
                    if self.sink is not None:
                        self.sink(record)
                return text

            time.sleep(min(2 ** attempt, 16) + random.uniform(0, 1))

        self.usage.failures += 1
        raise LLMError(f"调用失败 tag={tag}: {type(last_error).__name__}: {last_error}")

    def chat_once(self, system: str | None, user: str, *, tag: str = "", **meta: Any) -> str:
        messages: list[dict[str, str]] = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": user})
        return self.chat(messages, tag=tag, meta=meta)

    def dump_calls(self, path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8") as fh:
            for record in self.calls:
                fh.write(json.dumps(record, ensure_ascii=False) + "\n")
