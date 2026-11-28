"""自研方法：三角色协作 —— Planner → Solver → Verifier（必要时回传修正）。

设计理由（对应 PPT 的"原理"与"信息传递"）：

- **职责不同**：Planner 只拆解、明令"不许给答案"；Solver 按计划算；Verifier 不重解、只审别人。
  三者输入输出完全不同，不是同一个提示词换个名字。
- **信息传递可见**：`plan → 解答 → 审查报告 → (修正)` 每段都存进 `MethodOutput.steps`，
  现场验收要展示的"传给下一位的那段内容"就是它们。
- **有回路**：Verifier 判 FAIL 时把报告回传给 Solver 修正一次——这是与 CoT/SC 的本质区别，
  信息不是单向流过，而是有一次基于审查的反馈。上限 1 次，避免无限循环与 token 爆炸。

与 MAD 的区别：MAD 是平级同伴互看 + 投票，本方法是**上游给计划、下游做审查**的分工结构，
角色不同质，因此不靠多数票，而靠"计划约束 + 独立审查"收敛。
"""

from __future__ import annotations

from mas import prompts
from mas.llm import LLMClient
from mas.methods import MethodOutput

VERDICT_FAIL = "VERDICT: FAIL"


def custom(client: LLMClient, problem: str, uid: str = "") -> MethodOutput:
    out = MethodOutput(final_text="")

    # 1. Planner：只出计划，不给答案
    plan_text = client.chat_once(
        None, prompts.plan(problem), tag="custom", uid=uid, stage="planner"
    )
    out.note("Planner · 解题计划", plan_text, limit=900)

    # 2. Solver：按计划求解
    draft = client.chat_once(
        None, prompts.solve(problem, plan_text), tag="custom", uid=uid, stage="solver", round=1
    )
    out.note("Solver · 初版解答（含计划）", draft)
    out.final_text = draft

    # 3. Verifier：只审不重解
    verdict = client.chat_once(
        None, prompts.verify(problem, draft), tag="custom", uid=uid, stage="verifier"
    )
    out.note("Verifier · 审查报告", verdict, limit=700)

    # 4. 有回路：判 FAIL 才回传修正一次
    failed = VERDICT_FAIL in verdict.upper()
    out.detail["verdict_fail"] = failed
    if failed:
        revised = client.chat_once(
            None,
            prompts.revise(problem, draft, verdict),
            tag="custom",
            uid=uid,
            stage="solver",
            round=2,
        )
        out.note("Solver · 按审查意见修正", revised)
        out.final_text = revised
        out.detail["revision_rounds"] = 1
    else:
        out.detail["revision_rounds"] = 0

    return out
