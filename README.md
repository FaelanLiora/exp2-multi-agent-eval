# 实验二 · 多智能体系统设计与评测

人工智能课程实验二。统一模型 `qwen3.7-flash`，数据集 MATH-500（全量 500 题），
比较五种规定方法与一种自研多智能体协作方法的**准确率**与**token 消耗**。

## 一句话目标

把一次模型调用，做成可复现、可比较、现场能讲清的协作系统。

## 六行结果

| # | 方法 | 机制 |
|---|---|---|
| 1 | Direct | 一次调用，只给题面与答案格式 |
| 2 | CoT | 一次调用，先写步骤再给答案 |
| 3 | Self-Consistency | 同一提示采样 5 次，抽取后多数投票 |
| 4 | Self-Refine | 最多 3 轮：自审 → 改写 |
| 5 | MAD | 3 个智能体 × 4 轮，第 1 轮独立，之后读他人上一轮解答，末轮多数票 |
| 6 | 自研 | 职责不同的多智能体，显式传递中间产物 |

## 硬性约束（全表必须一致）

- 同一模型：六行结果都来自同一个模型，不允许自研换更强模型。
- 同一 500 题：不抽子集报总分；分难度用数据自带 `level`，不重划。
- 同一抽取：六种方法共用同一个抽取与规范化函数，规则写进报告。
- 同一解码：`temperature` / `top_p` 六种方法一致。
- 答案隔离：提示词、记忆、日志回放里都不出现 `answer` / `solution`；打分只发生在运行返回之后。
- token 分项：输入、输出分开累计，除以 500 得平均每题；总 token = 二者之和。
- 失败不可删：请求失败、空答案、抽不出答案单独计数，不从分母里删除。

## 目录

```
src/mas/            实验代码（配置、推理层、数据、抽取、六种方法、评测）
scripts/            可单独运行的自检脚本（每个脚本对应日志里的一条证据）
configs/            冻结的实验参数（一次实验一份，改参数就新建一份）
data/raw/          数据集缓存（不入库）
runs/               每次运行的 trace 与 token 台账（不入库）
EXPERIMENT_LOG.md   实验日志：逐条记录做了什么、证据是什么、遇到什么问题
REPORT.md           最终报告（原理 / 设置 / 结果 / 分析 / 总结）
```

## 快速开始

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -U pip -i https://pypi.tuna.tsinghua.edu.cn/simple
.venv\Scripts\python -m pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
copy .env.example .env   # 然后把 API Key 粘进 .env
.venv\Scripts\python scripts\check_env.py
```
