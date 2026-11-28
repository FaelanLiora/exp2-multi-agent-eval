# 实验日志 · 实验二 多智能体系统设计与评测

> **记录规则**
> 1. 一个步骤一条，追加在文件末尾，**不改历史**；发现写错了就新增一条"更正"。
> 2. 每条固定四段：**做了什么 / 证据 / 结果 / 遗留**。
> 3. "证据"必须是可直接核对的输出（命令原文 + 真实 stdout），不放"应该没问题"这类描述。
> 4. 日期用实验当天的本地日期。

## 索引

| # | 日期 | 步骤 | 状态 |
|---|---|---|---|
| 000 | 2026-11-28 | 立项：任务口径与硬性约束确认 | ✅ |
| 001 | 2026-11-28 | Step 0：环境、仓库与首次推送 | ✅ |
| 002 | 2026-11-28 | Step 1：MATH-500 全量入库（500 题） | ✅ |
| 003 | 2026-11-28 | Step 2：模型连通性与 token 记账 | 🔄 |

---

## 000 · 2026-11-28 · 立项：任务口径与硬性约束确认

**做了什么**

通读课程 PPT《实验二-多智能体系统设计与评测》（8 页，原 18 页节选版），把评分与验收口径抄成
本仓库的约束条款，作为后续所有实现与报告的验收标准。

**证据**

PPT 关键页内容（原文摘录）：

- 评分：40 理解方法（CoT / Self-Refine / SC / MAD 及自研，能解释多智能体设计、核心公式与关键参数）；
  30 完成环境准备、数据处理、Baseline、自研评测，能保存/加载模型并推理；
  20 配置与结果记录完整、评测条件一致、能合理分析；
  10 能定位关键代码并回答与本人实验相关的问题。
- 报告五部分：原理（智能体、输入输出、信息传递、结构图）／设置（模型、数据、温度、top_p、思考开关、
  采样次数、辩论人数轮数）／结果（完整八列表，token 单位与 6500 的比较口径写进表注）／
  分析（与五种对照比机制和难度）／总结（哪条约束最难满足，为此删掉了什么调用）。
- 现场：随机一题运行自研系统，展示每个智能体的输出、**传给下一位的那段内容**、最终答案。

**结果**

确定六行实验矩阵与七条硬约束（同一模型 / 同一 500 题 / 同一抽取 / 同一解码 / 答案隔离 /
token 分项 / 失败不可删），写入 `README.md`。

两处需要自行决策、并必须在报告里写明的地方：

1. `temperature` 不能设 0，否则 Self-Consistency 的 5 次采样完全相同、退化成 CoT。
   统一取 `temperature=0.6, top_p=0.95`，六种方法共用，SC 的多样性由采样本身提供。
2. PPT 只提到"6500 的比较口径"却未在本节选版中解释该数字，报告表注里需要自行定义
   （暂按"每题平均总 token 的相对上限"处理，待与同学/助教核对后定稿）。

**遗留**

- 阿里云百炼 API Key 还未配置（001 内解决）。
- GitHub 远端仓库地址待定（001 内解决）。

---

## 001 · 2026-11-28 · Step 0：环境、仓库与首次推送

**做了什么**

1. 建立目录骨架：`src/mas/`（代码）、`scripts/`（可单独跑的自检脚本）、`configs/`（冻结参数）、
   `data/raw/`（数据集缓存，不入库）、`runs/`（trace 与 token 台账，不入库）。
2. 把所有影响结果的数字集中到 `configs/exp_v1.yaml`，代码不留魔数——"六种方法共用一套设置"由此可核验。
3. 写 `scripts/check_env.py`，一次性打印解释器、依赖版本、冻结参数、密钥状态、Git 状态、数据缓存状态。
4. 在 `C:\Users\1\Desktop\人工智能实验二` 初始化仓库并推送到
   `https://github.com/FaelanLiora/exp2-multi-agent-eval`（提交 `1310b78`，14 个文件）。

**证据**

```
=== 运行环境 ==========================================
python      : 3.12.5  (C:\Users\1\Desktop\人工智能实验二\.venv\Scripts\python.exe)
platform    : Windows-11-10.0.26200-SP0
project root: C:\Users\1\Desktop\人工智能实验二

=== 依赖版本 ==========================================
openai      : 3.60.0
pyyaml      : 6.0.4
tenacity    : 9.2.1
tqdm        : 4.70.1
pandas      : 未安装  (可选，出图时才需要)
matplotlib  : 未安装  (可选，出图时才需要)

=== 冻结参数（configs/*.yaml） ==========================
exp_name        : exp_v1
model           : qwen3.7-flash
base_url        : https://w6-og6uue5e99dbbtq4.cn-beijing.maas.aliyuncs.com/compatible-mode/v1
enable_thinking : False
temperature     : 0.6
top_p           : 0.95
max_tokens      : 2048
seed            : 42
dataset         : HuggingFaceH4/MATH-500 [test]
sc/refine/mad   : 5 次 / 3 轮 / 3 智能体 × 4 轮
concurrency     : 4

=== Git ===========================================
repo        : 已初始化（branch=main, commits=1）
remote      : origin  https://github.com/FaelanLiora/exp2-multi-agent-eval.git
```

**过程中踩到的两个坑（都会影响后面能不能跑）**

1. **pip 卡死**：最初 `requirements.txt` 里有 `datasets`，它连带 pyarrow（几十 MB）一起装，
   在镜像上长时间停在 `Collecting` 之后不动，第二次重试同样卡住。
   处理：**砍掉 `datasets` 依赖**——MATH-500 仓库里有现成的 `test.jsonl`，用标准库 `urllib`
   取 446 KB 落盘即可，`src/mas/data.py` 改为零第三方依赖，`requirements.txt` 只剩 4 个小包。
2. **Base URL 不是公开端点**：百炼"API 快捷接入"给的是专属 MaaS 地址
   `w6-og6uue5e99dbbtq4.cn-beijing.maas.aliyuncs.com`，不是 `dashscope.aliyuncs.com`。
   若照文档写默认地址会直接 404，已写进 `configs/exp_v1.yaml` 并在注释里标明来源。

**结果**

环境可用：Python 3.12.5 + 4 个核心依赖全部就位；仓库已推送，远端与本地一致。
`pandas` / `matplotlib` 标记为可选，只在 Step 5 出图时再装，不影响跑实验。

**遗留**

- API Key 尚未写入 `.env`。
- 抽取器固定用例（`scripts/check_extract.py`）还没跑。

---

## 002 · 2026-11-28 · Step 1：MATH-500 全量入库（500 题）

**做了什么**

`src/mas/data.py` 下载 `HuggingFaceH4/MATH-500` 的 `test.jsonl`（优先 hf-mirror，官方源兜底，
再兜底 datasets-server 分页接口），落盘为 `data/raw/math500.jsonl`，并做口径检查：
题数、level 合法性、空题面、空答案、uid 重复。

**证据**

```
$ .venv\Scripts\python.exe scripts\check_data.py
[data] 来源 https://hf-mirror.com/datasets/HuggingFaceH4/MATH-500/resolve/main/test.jsonl，500 行
缓存文件: C:\Users\1\Desktop\人工智能实验二\data\raw\math500.jsonl

总题数: 500
难度分布（数据自带 level）:
  L1:  43 题
  L2:  90 题
  L3: 105 题
  L4: 128 题
  L5: 134 题

学科数: 7，前 8:
  Algebra                  124
  Intermediate Algebra      97
  Prealgebra                82
  Number Theory             62
  Precalculus               56
  Geometry                  41
  Counting & Probability    38

样例（只展示题面开头与标准答案，solution 不打印）:
  [test/algebra/1004.jsonl L1] If $2^8=4^x$, what is the value of $x$? ...
      answer = 4
  [test/intermediate_algebra/1797.jsonl L4] The asymptotes of a hyperbola are $y = 2x - 3$ and $y = 17 - 2x$. Also, the hyperbola pass ...
      answer = 2 \sqrt{5}
  [test/precalculus/990.jsonl L5] Let $z = 2 + \sqrt{2} - (3 + 3 \sqrt{2})i$, and let $c = 2 - 3i$. Let $w$ be the result ...
      answer = 6 - 5i

口径检查:
  500 题全量、level ∈ {1..5}、无空题面/空答案、uid 无重复 -> PASS
```

**证据 B：抽取器回归（16 条固定用例）**

```
$ .venv\Scripts\python.exe scripts\check_extract.py
模型输出                               抽取到              规范化            判对  期望  结果
--------------------------------------------------------------------------------------------
所以我们得到 \boxed{3/4}。                3/4              3/4            True  True  PASS
Thus the answer is $\dfrac{7}{…       \dfrac{7}{2}     \frac{7}{2}    True  True  PASS
因此 \boxed{0.75}                    0.75             0.75           True  True  PASS
final answer: 42                   42               42             True  True  PASS
The answer is 42.                  42               42             True  True  PASS
## 5                               5                5              True  True  PASS
\boxed{(2,5)}                      (2,5)            2,5            True  True  PASS
\boxed{(5,2)}                      (5,2)            5,2            False False PASS
\boxed{12\text{ cm}}               12\text{ cm}     12             True  True  PASS
\boxed{1,000}                      1,000            1000           True  True  PASS
\boxed{-3}                         -3               -3             True  True  PASS
\boxed{2^{10}}                     2^{10}           2^{10}         False False PASS
\boxed{x=5}                        x=5              x=5            False False PASS
答案：\boxed{60\%}                    60\%             60%            False False PASS
\boxed{5}                          5                5              True  True  PASS
空输出                              空输出             空输出            False False PASS
--------------------------------------------------------------------------------------------
用例 16 条，非 PASS 0 条
结论: 全部通过。上述判错用例是有意保留的能力边界，已记录在报告口径中。
```

其中 4 条是**故意判错**的，属于规范化能力边界，必须写进报告：

| 用例 | 抽取结果 | 为什么判错 | 影响 |
|---|---|---|---|
| `\boxed{2^{10}}` vs `1024` | `2^{10}` | 不化简指数表达式 | 少量 L4/L5 题 |
| `\boxed{x=5}` vs `5` | `x=5` | 不剥离变量名 | 少数"求 x"题 |
| `\boxed{60\%}` vs `60` | `60\%` | 不换算百分数 | 极少数 |
| `(5,2)` vs `(2,5)` | `(5,2)` | 元组有序，不做排序（集合 `{}` 才排序） | 与标准一致，属正确行为 |

**结果**

- 500 题全量入库，缓存 446 KB，后续完全离线可复现（不再依赖网络）。
- 难度分布 L1 43 / L2 90 / L3 105 / L4 128 / L5 134，合计 500 —— 与 MATH-500 官方分布一致，
  说明没有抽样、没有丢题。**这一点很重要**：后面 L4/L5 的准确率分母就是 128 和 134，
  不能再用"总共 500"去除。
- 标准答案形态已确认很杂（`4`、`2 \sqrt{5}`、`6 - 5i`），抽取与规范化必须先过回归再跑全量；
  16 条用例现已全过，抽取器可以定版。
- 惩罚口径：抽不出答案的题**计入失败**（判错），不从未跑/失败里静默剔除——对应约束"失败不可删"。

**遗留**

- 每题的 `solution` 已入库但**禁止进入提示词**，由 `mas.llm` 只在 message 里传 `problem` 来保证；
  Step 3 会加一条自动检查来验证"提示词里不含 answer/solution"。

---
