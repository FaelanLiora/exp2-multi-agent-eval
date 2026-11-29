# 实验二报告 · 多智能体系统设计与评测

> 状态：骨架 + 已完成部分（原理 / 设置 / 评测口径）。结果与分析待六个方法跑完后填入。
> 数字来源：`results/table_exp_v2.md`、`results/summary_exp_v2.json`、
> `results/runs/full-exp_v2-*/traces.jsonl`。
> 过程记录见 `notes/实验日志.md`，环境见 `notes/环境快照.md`。

## 摘要

在 MATH-500 全量 500 题上，用同一个模型 `qwen3.7-flash`、同一套抽取与判分、同一解码参数，
比较 5 种规定方法与 1 种自研多智能体协作方法（PSV：计划 → 求解 → 校验）的准确率与 token 消耗。

<!-- 待填：一句话结论 + 六行 Overall / 平均总 token 的极值对比 -->

---

## 1 原理

### 1.1 五种对照方法

| 方法 | 智能体数 | 每题调用数 | 信息流 | 机制要点 |
|---|---|---|---|---|
| Direct | 1 | 1 | 题面 → 答案 | 不要求步骤，测"裸调用"上限 |
| CoT | 1 | 1 | 题面 → 步骤 → 答案 | 步骤是答案的中间载体 |
| Self-Consistency | 1（重复采样） | 5 | 同一提示 5 次独立 → 抽取 → 多数票 | 靠采样方差换稳定性 |
| Self-Refine | 1（自我审查） | 7 | 初版 → 自我批评 → 改写 ×3 | 同一模型自审，3 轮固定 |
| MAD | 3 | 12 | 3 人独立 → 互看上一轮 → 4 轮后投票 | 平级同伴互看 + 多数票 |

### 1.2 自研方法：PSV（Planner → Solver → Verifier）

与上面五种的本质区别是**角色分工 + 一次下行反馈**，而不是同质重复或平级辩论：

```mermaid
flowchart LR
    Q[题目 problem] --> P["Planner<br/>只拆解计划，明令不给答案"]
    P -->|"计划文本<br/>（≤6 步，含步骤方法与公式）"| S1["Solver<br/>按计划求解"]
    S1 -->|"初版解答<br/>（含 \\boxed{}）"| V["Verifier<br/>只审不重解"]
    V -->|"VERDICT: PASS"| F[最终答案]
    V -->|"VERDICT: FAIL<br/>+ 审查报告"| S2["Solver 修正<br/>（最多 1 次）"]
    S2 --> F
```

**三处信息传递（现场演示看这三段）**

1. Planner → Solver：一份不含答案的计划，Solver 若认为计划有错可以偏离，但必须说明；
2. Solver → Verifier：初版解答，Verifier 被明确禁止重新解题，只做审计；
3. Verifier → Solver：仅在 `VERDICT: FAIL` 时回传审查意见，Solver 据此改写一次（上限 1 次，
   防止无限循环与 token 爆炸）。

**设计取舍**

- 为什么不让 Verifier 也解题：那样会退化成"两个 Solver + 投票"，与 MAD 重叠；
- 为什么反馈只给一轮：两轮以上的收益递减，而 token 线性增长（见第 4 节分析）；
- 与 MAD 的对照价值：MAD 靠"多数"消噪，PSV 靠"分工"消错——前者假设错误独立，后者假设
  计划与审查能各自降低不同来源的错误。

---

## 2 设置

### 2.1 模型与端点

| 项 | 值 |
|---|---|
| 模型 | `qwen3.7-flash`（六行同一个模型） |
| 端点 | `https://dashscope.aliyuncs.com/compatible-mode/v1`（OpenAI 兼容） |
| 思考模式 | `enable_thinking=false`，由 `scripts/check_rules.py` 逐次核查已跑方法的 `reasoning_chars` 全为 0 |
| temperature / top_p | 0.6 / 0.95（六种方法共用；不设 0 是为了让 SC 的 5 次采样有差异） |
| max_tokens | **8192**（见 2.4 的修订说明） |
| seed | 42 |

### 2.2 数据

- `HuggingFaceH4/MATH-500`，split=test，**全量 500 题**，不抽子集；
- 难度用数据自带 `level`，不重划；各难度题数 **L1 43 / L2 90 / L3 105 / L4 128 / L5 134**；
- 学科 7 个：Algebra 124、Intermediate Algebra 97、Prealgebra 82、Number Theory 62、
  Precalculus 56、Geometry 41、Counting & Probability 38。

### 2.3 各方法参数

| 方法 | 参数 | 每题调用 |
|---|---|---|
| SC | 采样 5 次 | 5 |
| Self-Refine | 固定 3 轮（批评 + 改写） | 7 |
| MAD | 3 智能体 × 4 轮（第 1 轮独立） | 12 |
| PSV | Planner + Solver + Verifier，FAIL 时 +1 | 3 或 4 |

### 2.4 一次参数修订（必须写明）

初版 `max_tokens=2048`。全量跑 CoT/SC 时发现：**CoT 有 87/500 次、SC 有 393/2500 次调用
`finish_reason=length` 被截断**，截断输出常常没写完 `\boxed{}`，抽取不到答案即判错——
等于系统性惩罚"话多"的方法。改为 8192 后重跑，CoT 从 76.2% 升到 90.6%（+14.4pp），
Direct 从 48.6% 升到 53.6%（+5.0pp）。**旧结果全部作废，归档在 `results/deprecated/`。**

---

## 3 结果

<!-- 待填：六行八列表，直接从 results/table_exp_v2.md 粘贴 -->

### 3.1 总结表

| 方法 | Overall | L1 | L2 | L3 | L4 | L5 | 输入 | 输出 |
|---|---|---|---|---|---|---|---|---|
| Direct | — | — | — | — | — | — | — | — |
| CoT | — | — | — | — | — | — | — | — |
| Self-Consistency | — | — | — | — | — | — | — | — |
| Self-Refine | — | — | — | — | — | — | — | — |
| MAD | — | — | — | — | — | — | — | — |
| 自研 PSV | — | — | — | — | — | — | — | — |

**表注**

- 准确率 = 规范化后与 `answer` 一致的题数 ÷ 全部 500 题；L1–L5 在各自 level 内计算，
  分母 43/90/105/128/134；
- 输入、输出为**平均每题 token**（分项累计后除以题数），总 token = 输入 + 输出；
- 失败、空答案、超长截断的题**计入分母并判错**，未剔除；
- 六行均来自同一模型、同一端点、同一解码参数、同一抽取器。

### 3.2 运行完整性

| 方法 | 每题调用 | 失败 | 空答案 | 截断 | 用时 |
|---|---|---|---|---|---|
| Direct | 1.00 | 0 | 0 | 0 | 301 s |
| CoT | 1.00 | 0 | 0 | 5 | 764 s |
| … | | | | | |

---

## 4 分析

### 4.1 评测口径与已知边界

六种方法共用 `mas/extract.py` 的单一实现，规则如下（**必须与代码一致**）：

1. 抽取优先级：最后一个 `\boxed{...}`（支持嵌套花括号）→ `answer is/:/=` 之后 → 末行 `#` 标题；
2. 规范化：`\dfrac/\tfrac → \frac`、去 `$`、去空白与 `\,`/`\;`、去千分位、去数值单位、
   剥掉 `x=` / `x\in` 这类变量前缀、去外层括号、去句尾标点；
3. 判分：先比规范化字符串，再比数值等价（`0.75 == 3/4 == \frac{3}{4}`），集合排序后比较。

**有意保留的判错边界**（影响面小但必须在报告里承认）：

| 情况 | 例子 | 处理 |
|---|---|---|
| 不化简指数 | `2^{10}` vs `1024` | 判错 |
| 不做百分数换算 | `60\%` vs `60` | 判错 |
| 有序元组不排序 | `(5,2)` vs `(2,5)` | 判错（正确行为） |
| 抽不出答案 | 空输出 / 被截断 | 判错且单独计数 |

### 4.2 准确率与 token 的取舍

<!-- 待填：以 Overall 为纵轴、平均总 token 为横轴做帕累托图，说明"谁高效、谁只是堆算力" -->

### 4.3 提升出现在哪几个难度

<!-- 待填：比较各方法相对 CoT 在 L1–L5 上的差值；预期 L4/L5 是主战场 -->

### 4.4 机制解释

<!-- 待填：SC 的增益来自采样方差、MAD 的增益来自辩论修正、PSV 的增益来自计划与审查分工；

    并结合失败模式（截断率、空答案率、被"改错"的题）解释 -->

---

## 5 总结：哪条约束最难满足

<!-- 待填：候选答案——"同一抽取"最难：它要求一个函数同时吃六种截然不同的输出形态，
     任何一处规范化偏差都会同时污染六行；为了守住它，我们放弃了"按方法定制抽取"这条捷径，
     并付出了一次全量重跑（max_tokens 截断）的代价。 -->

---

## 附：可复现性

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt -i https://mirrors.aliyun.com/pypi/simple/
copy .env.example .env      # 填入 DASHSCOPE_API_KEY
.venv\Scripts\python.exe scripts\check_env.py
.venv\Scripts\python.exe scripts\check_data.py
.venv\Scripts\python.exe scripts\check_extract.py
.venv\Scripts\python.exe scripts\check_isolation.py
.venv\Scripts\python.exe scripts\run_all.py --prefix full-exp_v2
.venv\Scripts\python.exe scripts\check_rules.py
```
