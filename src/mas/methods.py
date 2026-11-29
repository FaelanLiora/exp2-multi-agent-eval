"""五种规定方法（自研在 custom.py）。

每个方法签名都是 `fn(client, problem, uid) -> MethodOutput`，只吃 problem，
不吃 answer/solution——答案隔离在签名层面就成立。

MethodOutput.steps 是给现场验收用的：老师要看的不是最终答案，而是
**每个智能体输出了什么、传给下一位的是哪一段**，所以每一步都留了摘要。
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from typing import Any

from mas import prompts
from mas.config import CONFIG
from mas.extract import extract_answer, normalize
from mas.llm import LLMClient


@dataclass
class MethodOutput:
    final_text: str
    steps: list[dict[str, str]] = field(default_factory=list)
    detail: dict[str, Any] = field(default_factory=dict)

    def note(self, role: str, content: str, limit: int = 4000) -> None:
        """保存步骤文本供事后分析；limit 要足够大，否则末尾的 \\boxed 会被截掉，
        导致"从轨迹里还原初版答案"失败（本实验曾因此得到假的初版准确率）。"""
        text = content if len(content) <= limit else content[:limit] + " …(截断)"
        self.steps.append({"role": role, "content": text})


def direct(client: LLMClient, problem: str, uid: str = "") -> MethodOutput:
    text = client.chat_once(None, prompts.direct(problem), tag="direct", uid=uid)
    out = MethodOutput(final_text=text)
    out.note("Direct", text)
    return out


def cot(client: LLMClient, problem: str, uid: str = "") -> MethodOutput:
    text = client.chat_once(None, prompts.cot(problem), tag="cot", uid=uid)
    out = MethodOutput(final_text=text)
    out.note("CoT", text)
    return out


def self_consistency(client: LLMClient, problem: str, uid: str = "") -> MethodOutput:
    """同一提示独立采样 n 次，抽取后多数票；平票取最早出现的那个（确定性）。"""
    prompt = prompts.cot(problem)
    samples = [
        client.chat_once(None, prompt, tag="sc", uid=uid, sample=i)
        for i in range(CONFIG.sc_samples)
    ]
    votes = [normalize(extract_answer(text)) for text in samples]
    tally = Counter(v for v in votes if v)
    winner = tally.most_common(1)[0][0] if tally else ""
    final_text = next(
        (text for text, vote in zip(samples, votes) if vote == winner), samples[0]
    )
    out = MethodOutput(
        final_text=final_text,
        detail={"votes": votes, "winner": winner, "tally": dict(tally)},
    )
    for index, (text, vote) in enumerate(zip(samples, votes), 1):
        out.note(f"样本 {index} → {vote or '(抽不出)'}", text, limit=800)
    return out


def self_refine(client: LLMClient, problem: str, uid: str = "") -> MethodOutput:
    """固定 refine_rounds 轮：自审 → 按批评改写。

    两次改动的原因（冒烟实测）：
      1. 最初让批评"若答案正确就回 The answer is correct"，结果 5 题全部第 1 轮停止，
         方法退化成 CoT + 双倍 token；
      2. 改成"必须找错，找不到才回 NO_ISSUE_FOUND"后，模型仍然滥用这个逃生门
         （5 题里 4 题直接回 NO_ISSUE_FOUND），还是退化。
    现在取消一切提前停止：批评必须点名一处最可能出错的步骤，然后固定改写满
    refine_rounds（3）轮。这也符合"最多三轮"的规定（跑满即上限）。
    """
    text = client.chat_once(None, prompts.cot(problem), tag="refine", uid=uid, round=0)
    out = MethodOutput(final_text=text)
    out.note("初版解答", text)
    out.detail["rounds_used"] = 0

    for round_index in range(1, CONFIG.refine_rounds + 1):
        critique = client.chat_once(
            None, prompts.critique(problem, text), tag="refine", uid=uid, round=round_index
        )
        out.note(f"第 {round_index} 轮 自我批评", critique, limit=600)
        text = client.chat_once(
            None,
            prompts.refine(problem, text, critique),
            tag="refine",
            uid=uid,
            round=round_index,
        )
        out.note(f"第 {round_index} 轮 改写", text)
        out.final_text = text
        out.detail["rounds_used"] = round_index
    return out


def mad(client: LLMClient, problem: str, uid: str = "") -> MethodOutput:
    """n 个智能体 × m 轮：第 1 轮独立作答，之后读他人上一轮输出，末轮投票。"""
    names = [f"Agent {chr(ord('A') + i)}" for i in range(CONFIG.mad_agents)]
    out = MethodOutput(final_text="")

    last = [
        client.chat_once(
            None, prompts.mad_first(problem, name), tag="mad", uid=uid, agent=name, round=1
        )
        for name in names
    ]
    for name, text in zip(names, last):
        out.note(f"{name} · 第 1 轮（独立）", text, limit=800)

    for round_index in range(2, CONFIG.mad_rounds + 1):
        current: list[str] = []
        for index, name in enumerate(names):
            others = "\n\n".join(
                f"[{other_name} · 上一轮]\n{other_text}"
                for other_index, (other_name, other_text) in enumerate(zip(names, last))
                if other_index != index
            )
            text = client.chat_once(
                None,
                prompts.mad_round(problem, name, others),
                tag="mad",
                uid=uid,
                agent=name,
                round=round_index,
            )
            current.append(text)
            out.note(f"{name} · 第 {round_index} 轮", text, limit=800)
        last = current

    votes = [normalize(extract_answer(text)) for text in last]
    tally = Counter(v for v in votes if v)
    winner = tally.most_common(1)[0][0] if tally else ""
    final_index = next((i for i, v in enumerate(votes) if v == winner), 0)
    out.final_text = last[final_index]
    out.detail = {
        "votes": dict(zip(names, votes)),
        "winner": winner,
        "tally": dict(tally),
        "voted_agent": names[final_index],
    }
    out.note(
        "末轮投票",
        f"票数 {dict(tally)}，采纳 {names[final_index]} 的答案：{winner or '(空)'}",
        limit=400,
    )
    return out


METHODS = {
    "direct": direct,
    "cot": cot,
    "sc": self_consistency,
    "refine": self_refine,
    "mad": mad,
}
