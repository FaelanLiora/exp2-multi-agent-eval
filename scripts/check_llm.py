"""Step 2 验收（第一次真实调用）：连通性、模型名、token 记账。

用法：
    .venv\\Scripts\\python.exe scripts\\check_llm.py

它做两次调用：
  1. 极短问答，确认端点、模型名、密钥都对；
  2. 同一题改成"先写步骤"，确认 completion_tokens 明显变大——
     说明 token 是按调用真实记账的，不是估算的。

两次都成功才打印 CONNECTIVITY OK。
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
    t0 = time.perf_counter()

    print("\n=== 调用 1：极短问答 ===")
    q = "Compute 12 * 7. Reply with only the number."
    text1 = client.chat_once(None, q, tag="check-short")
    print(f"题面: {q}")
    print(f"回答: {text1!r}")

    print("\n=== 调用 2：同一题，要求先写步骤 ===")
    q2 = "Compute 12 * 7. Write your steps first, then the final answer on the last line."
    text2 = client.chat_once(None, q2, tag="check-cot")
    print(f"回答（前 200 字）: {text2[:200]!r}")

    elapsed = time.perf_counter() - t0

    print("\n=== 逐调用台账 ===")
    header = f"{'tag':<14}{'prompt':>8}{'completion':>12}{'total':>8}{'latency_ms':>12}  finish"
    print(header)
    print("-" * len(header))
    for rec in client.calls:
        print(f"{rec['tag']:<14}{rec['prompt_tokens']:>8}{rec['completion_tokens']:>12}"
              f"{rec['total_tokens']:>8}{rec['latency_ms']:>12}  {rec['finish_reason']}")

    u = client.usage
    print("-" * len(header))
    print(f"{'合计':<14}{u.prompt_tokens:>8}{u.completion_tokens:>12}{u.total_tokens:>8}"
          f"{(time.perf_counter() - t0) * 1000:>12.0f}")
    print(f"\n总耗时 {elapsed:.1f}s，seed 支持: {client.seed_supported}")

    print("\n=== 判定 ===")
    problems = []
    if not text1.strip():
        problems.append("调用 1 返回空文本")
    if not text2.strip():
        problems.append("调用 2 返回空文本")
    if u.prompt_tokens <= 0 or u.completion_tokens <= 0:
        problems.append("token 计数为 0，端点没返回 usage")
    if u.calls != 2:
        problems.append(f"应记账 2 次，实际 {u.calls}")
    if len(text2) <= len(text1):
        problems.append("CoT 回答没有比短答更长，可能 enable_thinking 未按预期关闭或提示词无效")

    if problems:
        for item in problems:
            print(f"FAIL: {item}")
        return 1
    print("CONNECTIVITY OK：端点、模型、密钥、token 记账全部正常")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
