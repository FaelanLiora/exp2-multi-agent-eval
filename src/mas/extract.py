r"""答案抽取与规范化：六种方法共用同一个函数（这是硬约束之一）。

设计原则
1. 抽取只做"从模型输出里找出它宣称的最终答案"，不判断对错。
2. 规范化只做确定性的文本整理，规则全部写进报告，六种方法完全一致。
3. 判分 `is_correct` 在规范化之后进行，先比字符串，再按数值/分数比。

为什么要在意这件事：MATH-500 的答案形态极杂——`\dfrac{3}{4}`、`$\\frac{3}{4}$`、
`0.75`、`\boxed{(2,5)}`、`\text{cm}`……如果每种方法各写一套抽取，准确率差异里
就会混进评测噪声，实验结论不可信。
"""

from __future__ import annotations

import re
from fractions import Fraction

__all__ = ["extract_answer", "normalize", "is_correct"]

# ---------------------------------------------------------------- 抽取

_BOXED = re.compile(r"\\boxed\s*\{")
_ANSWER_IS = re.compile(
    r"(?:the\s+)?(?:final\s+)?answer\s*(?:is|:|=)\s*(.+)", re.IGNORECASE
)
_HASH_LINE = re.compile(r"^\s*#{1,6}\s*(.+)$")


def _match_brace(text: str, start: int) -> str | None:
    """从 `{` 之后开始，按花括号配对取内容（支持嵌套）。"""
    depth = 1
    out: list[str] = []
    for ch in text[start:]:
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return "".join(out)
        out.append(ch)
    return None


def _last_boxed(text: str) -> str | None:
    """取最后一个 \\boxed{...}：模型常在过程中写多个，最终答案是最后一个。"""
    matches = list(_BOXED.finditer(text))
    for match in reversed(matches):
        inner = _match_brace(text, match.end())
        if inner and inner.strip():
            return inner.strip()
    return None


_TRAILING = " \t\r\n.,;:。，；：$"


def _clean(candidate: str) -> str:
    """去掉句尾标点与包裹的 $，但不动真正属于答案的符号。"""
    text = candidate.strip().strip("$").strip()
    # "42." -> "42"；"3.5" 不受影响，因为只有一个点且不在末尾
    while text and text[-1] in _TRAILING:
        text = text[:-1].rstrip()
    # 去掉包裹的 "$x$" 之后可能还剩一个前导 $
    return text.lstrip("$").strip()


def extract_answer(text: str) -> str | None:
    """按优先级抽取：\\boxed → 'answer is/:' → 末行 \\#。抽不出返回 None。"""
    if not text or not text.strip():
        return None

    boxed = _last_boxed(text)
    if boxed:
        return boxed

    hits = _ANSWER_IS.findall(text)
    if hits:
        candidate = hits[-1].strip()
        # 截到句末或换行，避免把解释一起吞进去
        candidate = re.split(r"(?<=[.!?。])\s|\n", candidate)[0]
        candidate = _clean(candidate)
        if candidate:
            return candidate

    for line in reversed([ln for ln in text.splitlines() if ln.strip()]):
        m = _HASH_LINE.match(line)
        if m:
            return _clean(m.group(1))

    last = text.strip().splitlines()[-1]
    return _clean(last) or None


# ------------------------------------------------------------ 规范化

_SUBSTITUTIONS = [
    (r"\\dfrac", r"\\frac"),
    (r"\\tfrac", r"\\frac"),
    (r"\\left", ""),
    (r"\\right", ""),
    (r"\\!", ""),
    (r"\\,", ""),
    (r"\\;", ""),
    (r"\\:", ""),
    (r"\\quad", ""),
    (r"\\qquad", ""),
    (r"\\text\s*\{([^{}]*)\}", r"\1"),
    (r"\\mathrm\s*\{([^{}]*)\}", r"\1"),
    (r"\$", ""),
    (r"\\%", "%"),
    (r"\u2212", "-"),          # 减号
    (r"\u00d7", "*"),
    (r"\u00f7", "/"),
    (r"\u3002", "."),          # 中文句号
    (r"\s+", ""),
]

_UNIT_TAIL = re.compile(
    r"(?:cm|mm|km|m|kg|g|mg|s|sec|min|h|hour|hours|days?|years?|"
    r"degrees?|dollars?|usd|yuan|元|厘米|毫米|米|千克|克|秒|分钟|小时|天|年|度)$",
    re.IGNORECASE,
)

_THOUSANDS = re.compile(r"(?<=\d),(?=\d{3}\b)")


def normalize(answer: str | None) -> str:
    """确定性规范化：去排版噪声 → 统一分数写法 → 去掉数值单位与千分位。"""
    if answer is None:
        return ""
    text = answer.strip()
    for pattern, repl in _SUBSTITUTIONS:
        text = re.sub(pattern, repl, text)

    # 去掉最外层的括号/花括号包裹： (x) 与 {x}
    while len(text) >= 2 and text[0] + text[-1] in {"()", "{}", "[]"}:
        text = text[1:-1]

    text = text.rstrip(".。")
    text = _THOUSANDS.sub("", text)

    # 纯数值答案去掉单位： 12 cm -> 12
    m = re.fullmatch(r"([-+]?\d+(?:\.\d+)?)\s*([A-Za-z\u4e00-\u9fff]+)", text)
    if m and _UNIT_TAIL.search(m.group(2)):
        text = m.group(1)

    return text.strip()


# -------------------------------------------------------------- 判分

def _as_number(text: str) -> Fraction | None:
    """把 '3/4'、'0.75'、'-2'、'\\frac{3}{4}' 变成 Fraction，失败返回 None。"""
    if not text:
        return None
    t = text.replace(" ", "")
    m = re.fullmatch(r"\\frac\{(-?\d+(?:\.\d+)?)\}\{(-?\d+(?:\.\d+)?)\}", t)
    if m:
        try:
            return Fraction(m.group(1)) / Fraction(m.group(2))
        except ZeroDivisionError:
            return None
    m = re.fullmatch(r"[-+]?\d+(?:\.\d+)?/[-+]?\d+(?:\.\d+)?", t)
    if m:
        try:
            return Fraction(t)
        except ZeroDivisionError:
            return None
    m = re.fullmatch(r"[-+]?\d+(?:\.\d+)?", t)
    if m:
        return Fraction(t)
    return None


def is_correct(prediction: str | None, gold: str) -> bool:
    """先比规范化字符串，再比数值（含分数与小数等价）。"""
    pred_n = normalize(prediction)
    gold_n = normalize(gold)
    if not pred_n:
        return False
    if pred_n == gold_n:
        return True

    # 数值等价：0.75 == 3/4 == \frac{3}{4}
    p_num, g_num = _as_number(pred_n), _as_number(gold_n)
    if p_num is not None and g_num is not None:
        return p_num == g_num

    # 集合类答案：只在两侧都是 {…} 时排序后比较（元组 (2,5) 有序，不排序）。
    if pred_n.startswith("{") and gold_n.startswith("{"):
        ps = sorted(x.strip() for x in pred_n.strip("{}").split(","))
        gs = sorted(x.strip() for x in gold_n.strip("{}").split(","))
        return ps == gs

    return False
