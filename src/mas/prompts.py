"""六种方法的提示词模板。

统一约定：
1. **只接受 problem 作为输入**：函数签名里没有 answer 参数，答案隔离在结构上成立。
2. 所有方法都要求最后一行用 `\\boxed{...}` 给最终答案，这样六种方法能吃同一个抽取器。
3. 除 Direct 外都要求写出步骤——这是"机制差异"的载体，报告里要对比的正是它。
"""

from __future__ import annotations

DIRECT = """Solve the following math problem.
Give only the final answer on the last line as \\boxed{{...}}, with no explanation before it.

Problem:
{problem}"""

COT = """Solve the following math problem step by step.
Put the final answer on the last line as \\boxed{{...}}.

Problem:
{problem}"""

CRITIQUE = """Here is a math problem together with a proposed solution.

Problem:
{problem}

Proposed solution:
{solution}

Audit the proposed solution. You MUST name at least one concrete place that could
plausibly be wrong: an arithmetic step, an unjustified assumption, or a mismatch
between the last step and the boxed answer.

Only if you genuinely cannot find any weakness, reply exactly: NO_ISSUE_FOUND
Otherwise, describe the weakest point in at most three sentences, starting with "WEAKNESS:"."""

REFINE = """Here is a math problem, a previous solution, and a critique of it.

Problem:
{problem}

Previous solution:
{solution}

Critique:
{critique}

Write a corrected and complete solution. End with the final answer on the last line
as \\boxed{{...}}."""

MAD_FIRST = """You are {name}, a careful mathematical problem solver.
Solve the following problem on your own. Put the final answer on the last line
as \\boxed{{...}}.

Problem:
{problem}"""

MAD_ROUND = """You are {name}, participating in a multi-agent debate on a math problem.

Problem:
{problem}

Here are the answers produced by the other agents in the previous round:

{others}

Reconsider the problem in light of their reasoning. If you find an error in your own
earlier reasoning, correct it; if you disagree, say why.
Put your final answer on the last line as \\boxed{{...}}."""

# ---- 自研 PSV：计划 → 求解 → 校验 ----

PLAN = """You are the Planner in a three-agent math team.
You will NOT solve the problem. Your job is to produce a short, concrete plan that
another agent can follow blindly.

Problem:
{problem}

Write at most 6 numbered steps. Each step states what to compute or prove and which
formula or theorem to use. Do not compute the final numerical answer."""

SOLVE = """You are the Solver in a three-agent math team.
Follow the plan you were given. If the plan is wrong, you may deviate, but say so.

Problem:
{problem}

Plan from the Planner:
{plan}

Work through the steps and put the final answer on the last line as \\boxed{{...}}."""

VERIFY = """You are the Verifier in a three-agent math team. You do NOT solve the problem from scratch.
Your only job is to audit the Solver's work.

Problem:
{problem}

Solver's answer:
{solution}

Check: (1) does the final answer follow from the steps, (2) are the arithmetic and algebra correct,
(3) is the answer in the required form.
End your reply with exactly one line:
VERDICT: PASS
or
VERDICT: FAIL"""

REVISE = """You are the Solver. The Verifier found problems with your previous answer.

Problem:
{problem}

Your previous answer:
{solution}

Verifier's report:
{report}

Rewrite the solution, fixing the reported problems. Put the final answer on the last line
as \\boxed{{...}}."""


def direct(problem: str) -> str:
    return DIRECT.format(problem=problem.strip())


def cot(problem: str) -> str:
    return COT.format(problem=problem.strip())


def critique(problem: str, solution: str) -> str:
    return CRITIQUE.format(problem=problem.strip(), solution=solution.strip())


def refine(problem: str, solution: str, critique_text: str) -> str:
    return REFINE.format(
        problem=problem.strip(), solution=solution.strip(), critique=critique_text.strip()
    )


def mad_first(problem: str, name: str) -> str:
    return MAD_FIRST.format(problem=problem.strip(), name=name)


def mad_round(problem: str, name: str, others: str) -> str:
    return MAD_ROUND.format(problem=problem.strip(), name=name, others=others.strip())


def plan(problem: str) -> str:
    return PLAN.format(problem=problem.strip())


def solve(problem: str, plan_text: str) -> str:
    return SOLVE.format(problem=problem.strip(), plan=plan_text.strip())


def verify(problem: str, solution: str) -> str:
    return VERIFY.format(problem=problem.strip(), solution=solution.strip())


def revise(problem: str, solution: str, report: str) -> str:
    return REVISE.format(
        problem=problem.strip(), solution=solution.strip(), report=report.strip()
    )
