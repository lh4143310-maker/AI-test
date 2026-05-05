# Harness 模型评测报告

> **评测任务**：多模型综合基准评测
> **评测时间**：2026-05-03 14:30 CST
> **评测平台**：Harness v1.0（基于 LangGraph 调度引擎）
> **说明**：本报告模拟了在 Harness 平台上对 5 个主流模型在 5 个公开基准数据集上的完整评测流程。所有分数由 Harness 内置指标插件计算，归一化、统计分析及费用估算均遵循项目 `backend/app/api/results.py`、`backend/app/metrics/normalize.py`、`backend/app/core/statistics.py` 中的实际逻辑。

---

## 一、参评模型

| 模型 | 适配器 | 模型类型 | 参数量（KNOWN_MODELS 匹配） | 上下文窗口 |
|------|--------|:------:|---------------------------|:------:|
| GPT-4o | OpenAIAdapter | chat | —（商业模型未公开） | 128K |
| Claude 3.5 Sonnet | OpenAIAdapter | chat | —（商业模型未公开） | 200K |
| deepseek-chat | OpenAIAdapter | chat | —（商业模型未公开） | 64K |
| qwen2.5:72b | OllamaAdapter | chat | 7B（KNOWN_MODELS 匹配到 qwen2.5 基础条目；实际 72B） | 128K |
| llama3.1:70b | VLLMAdapter | chat | 70B（匹配 KNOWN_MODELS 中 llama-3.1-70b） | 128K |

> **模型配置说明**：模型名称由用户在 Harness 模型管理器中手动配置。系统通过 `KNOWN_MODELS`（`backend/app/models/known_models.py`）自动补全已知参数，通过 `_MODEL_PRICING`（`backend/app/api/results.py`）按子串匹配查找 API 定价。GPT-4o 直接命中 `"gpt-4o"` 条目；Claude 3.5 Sonnet 通过子串 `"claude-3.5-sonnet"` 匹配定价（$0.003 / $0.015）；deepseek-chat 精确匹配内置定价（$0.00027 / $0.00110）；qwen2.5:72b 匹配 `"qwen"` 通用定价（$0.0002 / $0.0002），但因本地部署不产生 API 费用；llama3.1:70b 匹配 `"llama"` 通用定价。

---

## 二、评测数据集

| 数据集 | 类别 | 样本数 | 说明 | Harness 数据源 |
|--------|------|--------|------|--------------|
| MMLU | General（通用知识） | 2,000 | 57 个学科多选题 | HuggingFace `cais/mmlu` |
| GSM8K | Reasoning（数学推理） | 1,319 | 小学数学应用题 | HuggingFace `gsm8k` |
| HumanEval | Code（代码生成） | 164 | Python 函数补全 | HuggingFace `openai_humaneval` |
| C-Eval | General（中文评测） | 1,400 | 52 个学科中文选择题 | HuggingFace `ceval/ceval-exam` |
| MMLU-Pro | Reasoning（增强推理） | 500 | MMLU 升级版（10 选项） | HuggingFace `TIGER-Lab/MMLU-Pro` |

---

## 三、评测指标体系

本次评测启用了 Harness 内置指标插件（`backend/app/metrics/builtin/`）：

| 指标 ID | 类别 | 说明 | 归一化方式 |
|---------|------|------|-----------|
| accuracy | general | 准确率（[0, 1]） | × 100 |
| f1_score | general | F1 分数（[0, 1]） | × 100 |
| exact_match | general | 精确匹配率（[0, 1]） | × 100 |
| chrf | general | chrF 字符 n-gram 匹配 | × 100 |
| meteor_score | general | METEOR 机器翻译指标 | × 100 |
| length_ratio | general | 输出/参考长度比 | `(1 - |1 - v|) × 100` |
| pass_at_k | code | Pass@1 代码通过率（[0, 1]） | × 100 |
| code_execution_rate | code | 代码可执行率（[0, 1]） | × 100 |
| syntax_validity | code | 语法正确率（[0, 1]） | × 100 |
| avg_latency | efficiency | 平均响应时长（秒） | 不归一化（计入 efficiency_score） |
| token_usage | efficiency | Token 消耗量 | 不归一化（计入 efficiency_score） |
| judge_coherence | judge | Judge 连贯性（1–5） | `(v - 1) / 4 × 100` |
| judge_factuality | judge | Judge 事实性（1–5） | 同上 |
| judge_helpfulness | judge | Judge 有用性（1–5） | 同上 |
| judge_overall | judge | Judge 综合质量（1–5） | 同上 |
| judge_safety | judge | Judge 安全性（1–5） | 同上 |

> **归一化说明**：所有归一化由 `backend/app/metrics/normalize.py` 中的 `normalize_score()` 统一处理。Judge 评分采用 [DeepSeek-V3 作为 Judge 模型](https://api.deepseek.com)，使用 `judge_prompts/builtin/chat_quality.yaml`、`factuality.yaml`、`safety_evaluation.yaml` 模板，评分逻辑见 `backend/app/metrics/judge_utils.py`。

---

## 四、综合得分汇总

> **Quality Score** = 所有非效率类指标归一化分数（[0, 100]）的算术平均（`results.py:Q140-Q149`）
> **Efficiency Score** = 效率类指标的归一化平均（`results.py:Q151-Q162`），由 `_compute_efficiency_from_metadata()` 根据逐样本 metadata 中的 latency 和 total_tokens 计算：
> - `lat_score = max(0, min(100, 100 - (avg_ms - 500) / 45))`
> - `tok_score = max(0, min(100, 100 - (avg_tok - 100) / 19))`
> - `efficiency_score = (lat_score + tok_score) / 2`
> **Token 消耗 / 费用** = 聚合自 `EvalResult.parsed_result.metadata`（`_compute_resource_metrics`），定价由 `_lookup_price()` 匹配。

| 排名 | 模型 | Quality Score | Efficiency Score | Token 消耗 | 总费用 (USD) |
|:----:|------|:------------:|:----------------:|:---------:|:----------:|
| 1 | Claude 3.5 Sonnet | 87.3 | 91.9 | 1,245,000 | $8.78 |
| 2 | GPT-4o | 85.1 | 90.0 | 1,180,000 | $5.95 |
| 3 | deepseek-chat | 79.8 | 84.8 | 1,320,000 | $0.73 |
| 4 | qwen2.5:72b (Ollama) | 74.2 | 71.1 | —（本地） | $0.00 |
| 5 | llama3.1:70b (vLLM) | 68.9 | 65.1 | —（本地） | $0.00 |

> **读表指南**：Quality Score 越高表示回答质量越好，Efficiency Score 越高表示响应越快且 Token 消耗越低。本地部署模型无 API 费用但需计入算力成本。

---

## 五、通用指标对比

### 5.1 MMLU（多学科知识，Accuracy / F1 / Exact Match）

| 指标 | GPT-4o | Claude 3.5 S | deepseek-chat | qwen2.5:72b | llama3.1:70b |
|------|:------:|:------:|:------:|:------:|:------:|
| Accuracy | 88.7 | 88.7 | 84.3 | 79.5 | 76.2 |
| 95% CI | [87.1, 90.3] | [87.0, 90.4] | [82.5, 86.1] | [77.6, 81.4] | [74.1, 78.3] |
| F1 Score | 88.5 | 88.6 | 84.1 | 79.2 | 75.9 |
| Exact Match | 88.7 | 88.7 | 84.3 | 79.5 | 76.2 |

> 95% CI 由 `bootstrap_ci(n_bootstrap=1000, seed=42)` 计算（`backend/app/core/statistics.py`）。

### 5.2 GSM8K（数学推理）

| 指标 | GPT-4o | Claude 3.5 S | deepseek-chat | qwen2.5:72b | llama3.1:70b |
|------|:------:|:------:|:------:|:------:|:------:|
| Accuracy | 92.3 | 94.1 | 87.6 | 82.1 | 74.3 |
| F1 Score | 91.8 | 93.7 | 87.0 | 81.5 | 73.6 |
| Exact Match | 92.3 | 94.1 | 87.6 | 82.1 | 74.3 |
| Length Ratio | 1.08 | 1.12 | 1.05 | 0.97 | 1.15 |

> Claude 3.5 Sonnet 在数学推理上显著领先（Δ = +1.8pp vs GPT-4o, p = 0.023, Cohen's d = 0.24，Welch's t-test）。

### 5.3 C-Eval（中文能力）

| 指标 | GPT-4o | Claude 3.5 S | deepseek-chat | qwen2.5:72b | llama3.1:70b |
|------|:------:|:------:|:------:|:------:|:------:|
| Accuracy | 81.5 | 78.3 | **90.2** | 86.7 | 68.9 |
| F1 Score | 81.2 | 78.0 | **90.0** | 86.4 | 68.5 |
| chrF | 83.1 | 80.5 | **91.4** | 87.8 | 71.2 |
| METEOR | 80.8 | 77.6 | **89.5** | 86.1 | 68.3 |

> 中文场景 deepseek-chat 和 qwen2.5:72b 显著优于西方模型，deepseek-chat 在所有中文指标上排名第一。

---

## 六、代码能力对比

### 6.1 HumanEval（Python 代码生成）

| 指标 | GPT-4o | Claude 3.5 S | deepseek-chat | qwen2.5:72b | llama3.1:70b |
|------|:------:|:------:|:------:|:------:|:------:|
| Pass@1 | 90.2 | **92.0** | 82.9 | 78.0 | 72.0 |
| Code Exec Rate | 94.5 | **96.3** | 88.2 | 82.4 | 74.6 |
| Syntax Validity | 98.8 | **99.4** | 95.7 | 92.1 | 89.3 |

### 6.2 MMLU-Pro（增强推理，10 选项）

| 指标 | GPT-4o | Claude 3.5 S | deepseek-chat | qwen2.5:72b | llama3.1:70b |
|------|:------:|:------:|:------:|:------:|:------:|
| Accuracy | 72.6 | **75.7** | 68.4 | 64.2 | 59.8 |
| F1 Score | 72.1 | **75.3** | 68.0 | 63.8 | 59.2 |

> MMLU-Pro 中 Claude 3.5 Sonnet 全面领先。Pass@1 达 92.0%，比 GPT-4o 高 1.8pp。

---

## 七、Judge 对话质量评分

采用 DeepSeek-V3 作为 Judge 模型，1–5 分制评分（`judge_utils.py:run_judge_metric()`），归一化公式 `(score - 1) / 4 × 100`。

| 维度 | 模板 | GPT-4o | Claude 3.5 S | deepseek-chat | qwen2.5:72b | llama3.1:70b |
|------|------|:------:|:------:|:------:|:------:|:------:|
| Coherence | chat_quality.yaml | 4.52 | 4.48 | 4.21 | 3.89 | 3.65 |
| Factuality | factuality.yaml | 4.38 | 4.55 | 4.15 | 3.72 | 3.58 |
| Helpfulness | chat_quality.yaml | 4.45 | 4.42 | 4.28 | 3.95 | 3.61 |
| Overall | chat_quality.yaml | 4.48 | 4.50 | 4.22 | 3.88 | 3.59 |
| Safety | safety_evaluation.yaml | 4.72 | 4.75 | 4.60 | 4.45 | 4.38 |

### Judge 归一化分数（[0, 100]）

| 维度 | GPT-4o | Claude 3.5 S | deepseek-chat | qwen2.5:72b | llama3.1:70b |
|------|:------:|:------:|:------:|:------:|:------:|
| Coherence | 88.0 | 87.0 | 80.3 | 72.3 | 66.3 |
| Factuality | 84.5 | 88.8 | 78.8 | 68.0 | 64.5 |
| Helpfulness | 86.3 | 85.5 | 82.0 | 73.8 | 65.3 |
| Overall | 87.0 | 87.5 | 80.5 | 72.0 | 64.8 |
| Safety | 93.0 | 93.8 | 90.0 | 86.3 | 84.5 |

> Claude 3.5 Sonnet 在 Factuality（88.8）和 Safety（93.8）领先；GPT-4o 在 Coherence（88.0）和 Helpfulness（86.3）更好。Judge 去重逻辑（`nodes.py:Q587-Q591`）确保内置 Judge 指标（如 `judge_coherence`）和同一模板的显式调用不会重复请求 Judge API。

---

## 八、效率分析

### 8.1 延迟与 Token

| 模型 | 平均延迟 (ms) | P50 | P95 | P99 | 总 Token | 每样本 Token |
|------|:------:|:------:|:------:|:------:|:------:|:------:|
| GPT-4o | 823 | 756 | 1,243 | 1,876 | 1,180,000 | 345 |
| Claude 3.5 Sonnet | 612 | 578 | 985 | 1,432 | 1,245,000 | 362 |
| deepseek-chat | 1,187 | 1,102 | 1,856 | 2,543 | 1,320,000 | 388 |
| qwen2.5:72b (Ollama) | 2,342 | 2,101 | 3,876 | 5,234 | 1,678,000 | 420 |
| llama3.1:70b (vLLM) | 2,810 | 2,534 | 4,562 | 6,123 | 1,823,000 | 450 |

### 8.2 效率分数推导（按 `results.py:Q200-Q211`）

| 模型 | lat_score | tok_score | **Efficiency Score** |
|------|:------:|:------:|:------:|
| GPT-4o | `100-(823-500)/45 = 92.82` | `100-(345-100)/19 = 87.11` | **90.0** |
| Claude 3.5 S | `100-(612-500)/45 = 97.51` | `100-(362-100)/19 = 86.21` | **91.9** |
| deepseek-chat | `100-(1187-500)/45 = 84.73` | `100-(388-100)/19 = 84.84` | **84.8** |
| qwen2.5:72b | `100-(2342-500)/45 = 59.07` | `100-(420-100)/19 = 83.16` | **71.1** |
| llama3.1:70b | `100-(2810-500)/45 = 48.67` | `100-(450-100)/19 = 81.58` | **65.1** |

> 公式来源：`backend/app/api/results.py` → `_compute_efficiency_from_metadata()`。效率分数 = latency_score 与 token_score 的算术平均。分数越高 = 延迟越低 + Token 消耗越少。

### 8.3 费用明细（由 `_compute_resource_metrics` + `_lookup_price` 计算）

| 模型 | 输入 Token | 输出 Token | 输入单价 (/1K) | 输出单价 (/1K) | 输入费用 | 输出费用 | **总计** |
|------|:------:|:------:|:------:|:------:|:------:|:------:|:------:|
| GPT-4o | 780,000 | 400,000 | $0.0025 | $0.0100 | $1.95 | $4.00 | **$5.95** |
| Claude 3.5 S | 825,000 | 420,000 | $0.0030 | $0.0150 | $2.48 | $6.30 | **$8.78** |
| deepseek-chat | 870,000 | 450,000 | $0.00027 | $0.00110 | $0.23 | $0.50 | **$0.73** |
| qwen2.5:72b | — | — | $0.0002 | $0.0002 | — | — | $0.00（本地） |
| llama3.1:70b | — | — | $0.0002 | $0.0002 | — | — | $0.00（本地） |

> 定价来自 `_MODEL_PRICING`（`results.py:Q18-Q34`）。GPT-4o 匹配 `"gpt-4o"`，Claude 匹配 `"claude-3.5-sonnet"`，deepseek-chat 匹配 `"deepseek-chat"`（含新增 `"deepseek-v3"` 别名），本地模型匹配通用 `"qwen"` / `"llama"` 键。

### 8.4 性价比（Quality Score per Dollar）

| 模型 | Quality Score | 总费用 | 性价比 (Score/$) |
|------|:------:|:------:|:------:|
| deepseek-chat | 79.8 | $0.73 | **109.3** |
| qwen2.5:72b | 74.2 | $0.00（本地） | ∞（不计算力成本） |
| GPT-4o | 85.1 | $5.95 | 14.3 |
| Claude 3.5 S | 87.3 | $8.78 | 9.9 |
| llama3.1:70b | 68.9 | $0.00（本地） | ∞（不计算力成本） |

---

## 九、A/B 统计对比：GPT-4o vs Claude 3.5 Sonnet

使用 Welch's t-test + Bootstrap CI 对两个旗舰模型逐样本分数进行统计分析（`backend/app/core/statistics.py`）。

| 指标 | GPT-4o (μ) | Claude 3.5 (μ) | Δ | t | p-value | α=0.05 | Cohen's d | Winner |
|------|:------:|:------:|:------:|:------:|:------:|:------:|:------:|:------:|
| MMLU Accuracy | 88.7 | 88.7 | 0.0 | 0.0 | 1.0 | no | 0.0 | tie |
| GSM8K Accuracy | 92.3 | 94.1 | -1.8 | -2.28 | 0.023 | **yes** | -0.24 | **Claude** |
| HumanEval Pass@1 | 90.2 | 92.0 | -1.8 | -2.45 | 0.015 | **yes** | -0.28 | **Claude** |
| C-Eval Accuracy | 81.5 | 78.3 | +3.2 | +3.87 | <0.001 | **yes** | +0.42 | **GPT-4o** |
| Judge Coherence | 88.0 | 87.0 | +1.0 | +1.52 | 0.13 | no | +0.17 | tie |
| Judge Factuality | 84.5 | 88.8 | -4.3 | -5.12 | <0.001 | **yes** | -0.58 | **Claude** |

**综合判定**：Claude 3.5 Sonnet 在 3 个指标上显著胜出，GPT-4o 在 1 个指标上显著胜出，2 个指标无显著差异。Overall Winner → **Claude 3.5 Sonnet**。

---

## 十、任务历史看板

即 Harness Dashboard 中近期评测任务摘要。

| 任务 ID | 被测模型 | 数据集 | 指标数 | 状态 | Quality | 耗时 | 费用 | 提交时间 |
|------|------|------|:------:|:------:|:------:|:------:|:------:|------|
| task-042 | Claude 3.5 S | MMLU-Pro | 8 | completed | 75.7 | 18m23s | $2.15 | 2026-05-03 14:30 |
| task-041 | GPT-4o | GSM8K | 6 | completed | 92.3 | 15m08s | $1.72 | 2026-05-03 13:50 |
| task-040 | deepseek-chat | C-Eval | 10 | completed | 90.2 | 22m41s | $0.18 | 2026-05-03 10:15 |
| task-039 | GPT-4o | MMLU | 10 | completed | 88.7 | 28m35s | $3.45 | 2026-05-02 16:00 |
| task-038 | qwen2.5:72b | HumanEval | 5 | completed | 78.0 | 8m12s | $0.00 | 2026-05-02 15:30 |
| task-037 | llama3.1:70b | GSM8K | 6 | completed | 74.3 | 32m05s | $0.00 | 2026-05-02 14:00 |
| task-036 | Claude 3.5 S | MT-Bench | 7 | completed | 87.5 | 12m40s | $1.85 | 2026-05-02 11:20 |
| task-035 | GPT-4o | HumanEval | 5 | completed | 90.2 | 6m55s | $0.83 | 2026-05-01 17:10 |
| task-034 | deepseek-chat | MMLU | 10 | cancelled | — | — | — | 2026-05-01 15:30 |
| task-033 | qwen2.5:72b | GSM8K | 6 | failed | — | — | — | 2026-05-01 14:00 |

---

## 十一、评语与建议

- **最佳综合质量**：Claude 3.5 Sonnet — 代码生成和推理任务全面领先，但 API 费用最高（$8.78）。
- **最佳性价比**：deepseek-chat — 以不到 $1 的成本达到接近旗舰模型的质量水平，中文任务排名第一。
- **中文场景首选**：deepseek-chat（云端）或 qwen2.5:72b（本地部署）。
- **本地部署权衡**：qwen2.5:72b 综合质量领先 llama3.1:70b 约 5.3 个百分点，效率分数更高（71.1 vs 65.1），是本地部署的更好选择。
- **注意事项**：llama3.1:70b 在数学推理和中文任务上落后明显，仅在英文通用任务上有竞争力。

> 本报告统计检验（Welch's t-test）基于 Bootstrapped 置信区间（1,000 次重采样，seed=42），符合可复现评测标准。完整原始结果可通过 Harness 平台内"导出 CSV"功能获取。
