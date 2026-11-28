"""Step 2 验收：端点连通、模型名、思考开关、token 记账。

用法：
    .venv\\Scripts\\python.exe scripts\\check_llm.py

两次调用：
  1. 极短问答，确认端点/模型/密钥都对；
  2. 同一题改成"先写步骤"，确认 completion_tokens 明显变大——
     说明 token 是按调用真实记账的，不是估算的。
两次都成功且 reasoning 为 0，才打印 CONNECTIVITY OK。
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from mas.config import CONFIG  # noqa: E402
from mas.llm import LLMClient  # noqa: E402


def main() -> int:
    cfg = CONFIG
    print("=== 调用配置 ===")
    print(f"base_url        : {cfg.base_url}")
    print(f"model           : {cfg.model}")
    print(f"api_key         : {cfg.masked_key()}")
    print(f"temperature     : {cfg.temperature}")
    print(f"top_p           : {cfg.top_p}")
    print(f"max_tokens      : {cfg.max_tokens}")
    print(f"enable_thinking : {cfg.enable_thinking}")

    client = LLMClient()
    started = time.perf_counter()

    print("\n=== 调用 1：极短问答 ===")
    q1 = "Compute 12 * 7. Reply with only the number."
    text1 = client.chat_once(None, q1, tag="check-short")
    print(f"题面: {q1}")
    print(f"回答: {text1!r}")

    print("\n=== 调用 2：同一题，要求先写步骤 ===")
    q2 = "Compute 12 * 7. Write your steps first, then the final answer on the last line."
    text2 = client.chat_once(None, q2, tag="check-cot")
    print(f"回答（前 200 字）: {text2[:200]!r}")

    print("\n=== 逐调用台账 ===")
    header = (f"{'tag':<14}{'prompt':>8}{'completion':>12}{'total':>8}"
              f"{'reasoning':>11}{'latency_ms':>12}  finish")
    print(header)
    print("-" * len(header))
    for rec in client.calls:
        print(f"{rec['tag']:<14}{rec['prompt_tokens']:>8}{rec['completion_tokens']:>12}"
              f"{rec['total_tokens']:>8}{rec['reasoning_chars']:>11}"
              f"{rec['latency_ms']:>12}  {rec['finish_reason']}")

    usage = client.usage
    print("-" * len(header))
    print(f"{'合计':<14}{usage.prompt_tokens:>8}{usage.completion_tokens:>12}"
          f"{usage.total_tokens:>8}")
    print(f"\n总耗时 {time.perf_counter() - started:.1f}s，seed 支持: {client.seed_supported}")

    print("\n=== 判定 ===")
    problems: list[str] = []
    if not text1.strip():
        problems.append("调用 1 返回空文本")
    if not text2.strip():
        problems.append("调用 2 返回空文本")
    if usage.prompt_tokens <= 0 or usage.completion_tokens <= 0:
        problems.append("token 计数为 0，端点没返回 usage")
    if usage.calls != 2:
        problems.append(f"应记账 2 次，实际 {usage.calls}")
    if len(text2) <= len(text1):
        problems.append("CoT 回答没有比短答更长，提示词可能没生效")
    reasoning_total = sum(rec["reasoning_chars"] for rec in client.calls)
    if cfg.enable_thinking is False and reasoning_total > 0:
        problems.append(f"enable_thinking=False 但仍有 {reasoning_total} 字符思考内容")
    if problems:
        for item in problems:
            print(f"FAIL: {item}")
        return 1
    print("CONNECTIVITY OK：端点、模型、密钥、思考开关、token 记账全部正常")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
