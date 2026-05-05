# 大模型评测调度 Harness 底座 - 系统架构设计文档

## 1. 项目概述

基于 LangGraph 构建的本地化大模型评测调度平台（Harness），支持多类型模型（Chat、Reason、Embedding、多模态、Code）的标准化评测。采用插件化指标机制，通过可视化 Web 界面完成模型配置、任务调度、结果评分与报告生成。

### 1.1 核心定位
- **个人评测工具**：本地化部署，单用户低并发使用
- **插件化扩展**：评测指标与数据集支持热插拔
- **流水线编排**：基于 LangGraph 实现评测流程的状态机管理
- **多模态覆盖**：文本、推理、代码、Embedding、文生图

### 1.2 非功能性需求
- 支持本地 SQLite 存储，零配置部署
- 评测结果支持 CSV 导出
- 公开数据集来源与版本清晰标注
- 评测过程可复现、可追踪

> **设计理由**：个人工具场景下，优先考虑"开箱即用"而非高可用。SQLite 免去了安装 PostgreSQL/MySQL 的麻烦；CSV 是最通用的数据交换格式，方便在 Excel 中二次分析；来源与版本标注是评测公信力的基础，确保三个月后仍能复现同一结果。

---

## 2. 系统架构

### 2.1 整体架构（分层）

```
┌─────────────────────────────────────────────────────────────┐
│                      前端展示层 (Web UI)                      │
│  ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────────┐   │
│  │ 模型配置  │ │ 任务管理  │ │ 评测看板  │ │ 可视化报告    │   │
│  └──────────┘ └──────────┘ └──────────┘ └──────────────┘   │
└────────────────────────┬────────────────────────────────────┘
                         │ HTTP/API
┌────────────────────────▼────────────────────────────────────┐
│                    接口网关层 (FastAPI)                       │
│              模型配置 / 任务调度 / 结果查询 / 报告导出          │
└────────────────────────┬────────────────────────────────────┘
                         │
┌────────────────────────▼────────────────────────────────────┐
│                   核心引擎层 (LangGraph)                      │
│  ┌─────────────────────────────────────────────────────┐   │
│  │              StateGraph 评测流水线                    │   │
│  │   [数据加载] → [模型调用] → [结果解析] → [评分] → [报告] │   │
│  └─────────────────────────────────────────────────────┘   │
│  ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────┐      │
│  │ 数据集管理 │ │ 模型适配器 │ │ 指标插件  │ │ 报告生成  │      │
│  └──────────┘ └──────────┘ └──────────┘ └──────────┘      │
└────────────────────────┬────────────────────────────────────┘
                         │
┌────────────────────────▼────────────────────────────────────┐
│                    数据持久层                                 │
│           SQLite (评测记录 / 模型配置 / 任务状态)              │
└─────────────────────────────────────────────────────────────┘
```

### 2.2 核心模块职责

| 模块 | 职责 |
|------|------|
| **模型适配器 (Model Adapter)** | 统一封装不同类型模型的调用接口（OpenAI API、本地 vLLM、Ollama、HuggingFace 等），屏蔽底层差异 |
| **数据集管理 (Dataset Manager)** | 加载公开基准数据集，管理数据集元信息（来源、版本、License），支持按模型类别过滤 |
| **指标插件 (Metric Plugin)** | 插件化评分指标，支持注册、发现、执行。内置通用指标 + 专业指标，支持用户自定义 |
| **LangGraph 流水线 (Harness Graph)** | 评测任务的状态机编排，管理节点流转、重试、状态持久化 |
| **报告生成 (Report Generator)** | 聚合评测结果，生成可视化图表，支持 CSV 导出 |

> **设计理由**：
> - **分层架构**：展示层/网关层/引擎层/持久层四层分离，符合单一职责原则。前端只关心展示，后端只关心编排，未来替换前端技术栈（如改成桌面应用）不影响核心逻辑。
> - **模型适配器抽象**：不同模型的调用协议差异很大（OpenAI 是 JSON over HTTP，Ollama 有自己的 SDK，SD WebUI 又是另一套参数），通过适配器模式将差异收敛到一处，流水线节点只调用统一的 `predict()` 方法。
> - **数据集与指标独立管理**：数据集和指标都是会频繁扩展的维度，独立成模块后新增一个数据集或指标不需要修改流水线核心代码。
> - **LangGraph 作为引擎层**：把 LangGraph 放在"引擎层"而非"接口层"，确保 HTTP 请求触发任务后能快速返回，评测在后台异步执行，前端通过轮询获取进度。

---

## 3. LangGraph 评测流水线设计

### 3.1 State 定义

```python
class HarnessState(TypedDict):
    # 配置
    task_id: str
    model_config: ModelConfig       # 被测模型：类别、API 地址、参数
    judge_model_config: Optional[ModelConfig]  # Judge 模型：用于 LLM-as-Judge 评分与报告分析
    dataset_config: DatasetConfig   # 数据集名称、拆分、采样数
    metric_plugins: List[str]       # 启用的指标插件 ID
    judge_prompt_templates: List[str]  # Judge Prompt 模板 ID 列表
    few_shot_config: Optional[Dict] # Few-shot 示例配置
    enable_llm_analysis: bool       # 是否生成 LLM 定性分析报告

    # 执行过程
    dataset: List[Dict]             # 加载后的数据样本
    predictions: List[Dict]         # 模型输出结果
    parsed_results: List[Dict]      # 解析后的结构化结果
    scores: Dict[str, float]        # 各指标评分
    per_sample_scores: List[Dict]   # 逐样本分数（用于统计分析）
    analysis_text: Optional[str]    # LLM 生成的定性分析文本

    # 分析结果
    confidence_intervals: Optional[Dict[str, Any]]  # Bootstrap CI 结果
    statistical_report: Optional[Dict[str, Any]]    # A/B 统计对比报告

    # 状态
    current_node: str
    error_message: Optional[str]
```

> **State 设计理由**：
> - **配置与数据分离**：`model_config` / `dataset_config` / `metric_plugins` 是任务的"输入参数"，而 `dataset` / `predictions` / `scores` 是执行过程中的"中间产物"。分离后便于调试时只关注某一类数据。
> - **全量状态传递**：LangGraph 的 State 会在每个节点间完整传递，因此把 `dataset`（原始数据）和 `predictions`（模型输出）同时保留在 State 中。评分节点需要同时访问 predictions 和 references（references 来自 dataset），避免重复加载。
> - **`per_sample_scores` 逐样本记录**：每个样本的分数单独存储，是 Bootstrap CI 和 Welch's t-test 的数据基础（需要每个样本作为独立的观测值）。
> - **`confidence_intervals` 和 `statistical_report`**：在 score 节点完成后自动计算，存入 State 供 persist 节点落盘和前端报告展示。
> - **`current_node` 显式记录**：用于前端轮询时展示"当前执行到哪个节点"，提升用户体验。也便于任务中断后恢复时定位断点。
> - **错误信息独立字段**：`error_message` 与正常数据隔离，失败任务可以带着错误信息进入 persist 节点记录到数据库，便于事后排查。
> - **Judge 模型独立配置**：`judge_model_config` 与被测模型 `model_config` 分离。Judge 通常用 GPT-4/Claude 等强模型，被测模型可能是 weaker 模型或自研模型。分离后两者 API 地址、参数完全独立。
> - **`enable_llm_analysis` 开关**：LLM 分析报告需要额外调用一次 Judge 模型，有成本。作为可选开关，用户可以在"快速评测"时关闭，"深度评测"时开启。

### 3.2 Graph 节点设计

```
          ┌──────────────┐
          │   START      │
          └──────┬───────┘
                 │
          ┌──────▼───────┐
          │  load_data   │  加载数据集，校验格式
          └──────┬───────┘
                 │
          ┌──────▼───────┐
          │ call_model   │  调用模型 API，批量生成预测
          └──────┬───────┘
                 │
          ┌──────▼───────┐
          │parse_result  │  解析模型输出，提取关键字段
          └──────┬───────┘
                 │
          ┌──────▼───────┐
          │   score      │  执行指标插件，计算分数
          └──────┬───────┘
                 │
          ┌──────▼───────┐
          │ gen_report   │  聚合分数，生成报告数据
          └──────┬───────┘
                 │
          ┌──────▼───────┐
          │  persist     │  保存结果到 SQLite
          └──────┬───────┘
                 │
          ┌──────▼───────┐
          │    END       │
          └──────────────┘
```

### 3.3 节点路由规则

- `load_data` → `call_model`：数据集加载成功
- `call_model` → `parse_result`：模型调用成功
- `parse_result` → `score`：解析成功
- `score` → `gen_report`：评分完成
- `gen_report` → `persist`：报告生成完成
- 任意节点失败 → `error_handler` → `persist`（记录失败状态）→ END

> **节点拆分理由**：
> - **为什么拆成 6 个节点而非 1 个大函数**：LangGraph 的核心价值在于"每个节点是一个独立的状态快照点"。拆成细粒度节点后，任何一个步骤失败都可以从上一个节点恢复，而不是从头重来。例如模型 API 超时后，只需重试 `call_model` 节点，无需重新加载数据集。
> - **`parse_result` 独立成节点**：不同模型的输出格式差异很大（Chat 模型输出文本字符串，Code 模型输出 Markdown 代码块，文生图输出图片 URL）。独立解析节点让"格式转换"逻辑与"模型调用"解耦，新增模型类型时只需新增解析器。
> - **`persist` 放在最后**：确保所有中间产物（原始数据、预测结果、评分）都已生成后再落盘。如果提前持久化，可能出现"有评分但没预测结果"的不完整记录。
> - **错误处理不中断流程**：失败不走异常抛出，而是进入 `error_handler` 节点再 `persist`，确保数据库中始终有一条完整的任务记录，不会"任务消失了但用户不知道"。

### 3.4 分支逻辑（未来扩展）

虽然当前以线性流水线为主，但 LangGraph 预留了以下分支能力：
- **模型类别路由**：不同模型类别（Chat/Code/文生图）进入不同的 `call_model` 子图
- **多指标并行**：`score` 节点可拆分为并行子节点，各自运行不同指标
- **条件重试**：`call_model` 失败时根据错误类型决定是否重试

> **为什么预留分支而非现在实现**：当前个人使用场景下，线性流水线足够。但 LangGraph 的图结构天然支持分支，预留这些扩展点可以避免未来重构核心代码。例如后续接入 Embedding 评测时，Embedding 模型不需要 "parse_result" 节点（输出本身就是向量），可以直接从 `call_model` 跳到 `score`。

---

## 4. 评测指标体系

### 4.1 指标分类

```
metrics/
├── builtin/                    # 内置指标（34 个，7 类别）
│   ├── general/                # 通用指标（applicable_to_all = True）
│   │   ├── accuracy.py         # 准确率
│   │   ├── f1_score.py         # F1 分数
│   │   ├── exact_match.py      # 精确匹配
│   │   ├── precision.py        # 精确率
│   │   ├── recall.py           # 召回率
│   │   ├── wer.py              # 词错误率
│   │   ├── cer.py              # 字符错误率
│   │   ├── chrf.py             # chrF 分数
│   │   ├── meteor_score.py     # METEOR
│   │   ├── edit_distance.py    # 编辑距离
│   │   ├── jaccard_similarity.py
│   │   ├── distinct_n.py       # 文本多样性
│   │   ├── self_bleu.py        # 自 BLEU（多样性）
│   │   ├── repetition.py       # 重复度
│   │   ├── length_ratio.py     # 长度比
│   │   ├── avg_latency.py      # 平均延迟
│   │   └── token_usage.py      # Token 消耗
│   ├── chat/                   # Chat 模型指标
│   │   ├── bleu.py
│   │   └── rouge.py
│   ├── code/                   # Code 模型指标
│   │   ├── pass_at_k.py
│   │   ├── code_execution_rate.py
│   │   └── syntax_validity.py
│   ├── embedding/              # Embedding 模型指标
│   │   ├── cosine_similarity.py
│   │   ├── pearson_correlation.py
│   │   └── spearman_correlation.py
│   ├── multimodal/             # 多模态指标
│   │   └── image_similarity.py  # CLIP / SSIM / LPIPS
│   ├── judge/                  # LLM-as-Judge 指标
│   │   ├── judge_coherence.py  # 连贯性
│   │   ├── judge_factuality.py # 事实性
│   │   ├── judge_helpfulness.py # 有用性
│   │   ├── judge_overall.py    # 综合质量
│   │   └── judge_safety.py     # 安全性
│   └── quality/                # 质量元指标
│       ├── calibration_ece.py  # 校准误差
│       └── hallucination_detection.py  # 幻觉检测
└── custom/                     # 用户自定义指标（插件目录）
```

### 4.2 指标插件接口

```python
class BaseMetric(ABC):
    @property
    @abstractmethod
    def metric_id(self) -> str: ...

    @property
    @abstractmethod
    def applicable_model_types(self) -> List[ModelType]: ...

    @property
    def applicable_to_all(self) -> bool:
        """该指标是否适用于所有模型类型（GPT 系列等）"""
        return False

    @property
    def requires_judge(self) -> bool:
        """该指标是否需要调用 Judge LLM（默认 False）"""
        return False

    @abstractmethod
    def compute(self, predictions: List[Dict], references: List[Dict]) -> Dict[str, float]: ...
```

### 4.3 按模型类别的指标映射

| 模型类别 | 通用指标 (applicable_to_all) | 专业指标 |
|---------|---------|---------|
| Chat | Accuracy, F1, Exact Match, Precision, Recall, WER, CER, chrF, METEOR, Edit Distance, Jaccard, Distinct-N, Self-BLEU, Repetition, Length Ratio, Latency, Token Usage | BLEU, ROUGE, LLM-as-Judge (5 维度) |
| Reason | 同上 17 项 | Accuracy, F1, Judge Coherence |
| Code | 同上 17 项 | Pass@k, Code Execution Rate, Syntax Validity |
| Embedding | Latency, Token Usage | Cosine Similarity, Pearson r, Spearman rho |
| 文生图 | Latency | Image Similarity (CLIP/SSIM/LPIPS) |
| 全部 | — | Calibration ECE, Hallucination Detection (Quality 元指标) |

> **指标插件化设计理由**：
> - **为什么不用硬编码指标**：评测领域发展很快，新的指标（如 GPT-4 Judge、ImageReward）层出不穷。硬编码会导致每新增一个指标就要改核心代码并重新部署。插件化让用户丢一个 Python 文件到 `custom/` 目录即可生效。
> - **`applicable_model_types` 限制**：防止用户在 Chat 模型评测时误选 `Pass@k` 这种 Code 专用指标，降低使用门槛。
> - **通用指标与专业指标分离**：`Latency` / `Token Usage` 与模型类别无关，放在 `general/` 下可以被所有模型复用。专业指标与特定输出格式强相关（如 BLEU 需要文本，CLIP Score 需要图片），按类别隔离避免调用错误。
> - **目录即注册表**：不需要额外的配置文件来注册指标。系统启动时扫描目录、import 模块、自动发现继承 `BaseMetric` 的类。这是 Python 插件系统的惯用做法（类似 pytest 的 conftest 机制）。

---

## 5. 数据集管理

### 5.1 支持的数据集（13 个内置 + 用户上传）

| 数据集 | 适用模型 | 来源 | 评测维度 | Prompt 适配 | 答案格式 |
|--------|---------|------|---------|------------|---------|
| MMLU | Chat / Reason | `cais/mmlu` (all) | 57 学科多选题 | choices 数组 + 索引 | choices_index (0→A) |
| GSM8K | Reason | `openai/gsm8k` | 数学推理 | question 直传 | 数值/算式 |
| HumanEval | Code | `openai_humaneval` | 代码生成 | prompt 字段 | 代码片段 |
| MBPP | Code | `mbpp` | Python 编程 | text 字段 | 代码片段 |
| C-Eval | Chat / Reason | `ceval/ceval-exam` | 中文多学科 | A/B/C/D 独立字段 | 字母 A/B/C/D |
| TruthfulQA | Chat / Reason | `truthful_qa` (multiple_choice) | 真实性/抗幻觉 | mc1_targets.choices 嵌套 | labels 数组 |
| BoolQ | Chat / Reason | `google/boolq` | 是/否理解 | passage + question | True/False |
| WinoGrande | Chat / Reason | `winogrande` (winogrande_debiased) | 代词消解/常识 | sentence + option1/2 | option_12 (1→A) |
| SQuAD | Chat / Reason | `squad` | 阅读理解 | context + question | answers.text[0] |
| COCO | Multimodal | `yerevann/coco-karpathy` | 图像描述 | —（需图片输入） | — |
| LAION | Multimodal | `laion/laion400m` | 图文对齐 | —（需图片输入） | — |
| STSB | Embedding | `glue` (stsb) | 语义相似度 | —（需 embedding pipeline） | — |
| MNLI | Embedding | `glue` (mnli) | NLI 推理 | —（需分类 pipeline） | — |

> **已废弃数据集**：CMMLU（`haonan-li/cmmlu`）、PIQA（`ybisk/piqa`）因旧版 HuggingFace dataset script 格式不再被新版 `datasets` 库支持，已从注册表中移除。相关 Prompt 构建逻辑（sol1/sol2 二选一格式）保留以兼容未来类似结构的数据集。

### 5.2 Prompt 格式适配机制

不同数据集的字段结构差异巨大，`_build_messages()` 按优先级检测 6 种格式：

| 优先级 | 格式 | 检测条件 | 示例数据集 |
|--------|------|---------|----------|
| 1 | 多选题（choices 列表） | `choices` 字段存在且为 list | MMLU |
| 2 | 多选题（嵌套 choices） | `mc1_targets.choices` | TruthfulQA |
| 3 | 二选一（sentence + options） | `option1`/`option2` + `sentence` | WinoGrande |
| 4 | 四选一（A/B/C/D 字段） | `A`/`B` 字段同时存在 | C-Eval |
| 5 | 二选一（goal + solutions） | `goal` + `sol1`/`sol2` | 二选一数据集 |
| 6 | 阅读理解（context + question） | `passage`/`context` + `question` | BoolQ, SQuAD |

每种格式会自动组装 system prompt（指示模型只返回字母/True/False）和带格式化选项的 user prompt。

### 5.3 参考答案归一化

`normalize_reference_answer()` 将不同数据集的参考答案统一为小写字母/字符串：

- **MMLU/C-Eval**：整数索引或字母 → `'a'`/`'b'`/`'c'`/`'d'`
- **WinoGrande**：`'1'`/`'2'` → `'a'`/`'b'`
- **TruthfulQA**：`mc1_targets.labels` 中 label=1 的索引 → 字母
- **BoolQ**：`True`/`False` → `'true'`/`'false'`
- **SQuAD**：`answers.text[0]` → 原始文本
- **GSM8K/MBPP/HumanEval**：原始 answer/output 字段

### 5.4 子集选择机制

部分数据集（如 C-Eval）由多个独立子集（学科）组成，加载时必须指定 config：

```python
# 注册表中标记 requires_subset: True
ds_info = {"name": "c-eval", "source": "ceval/ceval-exam", "requires_subset": True}

# 前端检测后调用 GET /api/datasets/c-eval/configs 获取 52 个学科列表
# 用户选择学科后，后端 load_dataset('ceval/ceval-exam', 'college_chemistry', split='test')
```

- 前端 Wizard 在用户选择 `requires_subset` 数据集时自动弹出子集下拉框
- 后端在任务创建时强制校验：`requires_subset` 数据集未提供 subset → 返回 400 错误

### 5.5 数据集元信息

每个数据集需标注：
- `name`：数据集名称
- `source`：来源 URL / HuggingFace ID
- `version`：版本号或 commit hash
- `license`：开源协议
- `model_types`：适用的模型类别列表
- `split`：支持的拆分（train/test/validation）

> **数据集设计理由**：
> - **为什么优先 HuggingFace Datasets**：HuggingFace 的 `datasets` 库提供了统一的数据加载接口，一行代码即可下载缓存。避免了每个数据集写不同的爬虫/解析器。
> - **手动下载的数据集（DrawBench / PartiPrompts）**：这两个数据集没有上架 HuggingFace，但它们是文生图领域最权威的评测基准，不可替代。通过内置下载脚本 + 本地缓存管理来弥合差异。
> - **`model_types` 过滤**：防止用户在 Code 模型评测时误选 MMLU（虽然 MMLU 也可以测 Code 模型的通用知识，但界面上的过滤能引导用户选择更专业的 HumanEval）。
> - **版本与 License 强制标注**：公开数据集经常更新（如 C-Eval 从 v1 升级到 v2），版本号确保复现。License 标注避免在商用场景中误用非商用数据集（如某些版本的 MMLU 子集）。

---

## 6. 模型适配器设计

### 6.1 支持的模型接口

```
models/
├── adapter.py           # BaseModelAdapter 抽象类
├── factory.py           # create_adapter() 工厂方法
├── openai_adapter.py    # OpenAI 兼容 API（GPT、Claude、Qwen 等）
├── ollama_adapter.py    # Ollama 本地模型
├── vllm_adapter.py      # vLLM 本地部署（继承 OpenAIAdapter）
├── sd_webui_adapter.py  # Stable Diffusion WebUI API（文生图）
└── known_models.py      # 已知模型元信息（参数规模、上下文窗口、开发者等 7 项固定参数自动填充）
```

### 6.1.1 known_models.py 模型参数自动填充

创建或更新模型配置时，系统根据 `model_name` 在 `known_models.py` 中查找匹配条目，自动填充以下 7 项固定参数到 `model_info` JSON 字段：

| 字段 | 示例 | 说明 |
|------|------|------|
| parameters | "671B (37B activated)" | 参数规模 |
| context_window | "128K" | 上下文窗口大小 |
| developer | "DeepSeek AI" | 开发者/厂商 |
| release_date | "2024-12" | 发布日期 |
| architecture | "MoE Transformer" | 模型架构 |
| knowledge_cutoff | "2024-07" | 训练数据截止日期 |
| languages | "中文, English" | 支持语言 |

**设计理由**：模型参数是固定客观事实，不应由用户手动输入（容易出错且不一致）。系统内置 `known_models.py` 维护权威数据源，创建模型时自动匹配填充，保证所有报告中的模型参数数据可靠、一致。用户无法在 UI 中手动修改这些字段。

### 6.2 适配器统一接口

```python
class BaseModelAdapter(ABC):
    def __init__(self, api_base=None, api_key=None, model_name=None,
                 extra_params=None, few_shot_examples=None): ...

    @abstractmethod
    async def predict(self, inputs: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        统一预测接口。
        输入: List[Dict]，每个 Dict 包含数据集样本
        输出: List[Dict]，每个 Dict 包含 {"output": ..., "metadata": {
            "prompt_tokens": int, "completion_tokens": int,
            "total_tokens": int, "latency": float
        }}
        """
        pass

    @property
    @abstractmethod
    def adapter_type(self) -> str: ...
```

> **适配器设计理由**：
> - **为什么是 Adapter + Factory 模式**：Factory (`create_adapter()`) 先根据 `adapter_type` 字段创建具体适配器实例，Adapter 再负责"转换"不同模型的输入输出格式。两者分工明确：工厂管创建，适配器管使用。
> - **支持 4 种适配器（VLLMAdapter 继承 OpenAIAdapter）**：
>   - **OpenAIAdapter**：覆盖 90% 的云 API（OpenAI、Azure、Claude、Gemini、通义、文心等，只要兼容 OpenAI 协议）。
>   - **OllamaAdapter**：本地快速验证小模型的首选，零配置启动。
>   - **VLLMAdapter**：继承 OpenAIAdapter，复用 OpenAI 兼容的调用逻辑。
>   - **SDWebUIAdapter**：文生图模型的标准接口，几乎所有 Stable Diffusion 衍生模型都支持。
> - **统一 Token 元数据契约**：所有适配器的 metadata 必须返回 `prompt_tokens`、`completion_tokens`、`total_tokens`、`latency` 四个字段。这是费用估算和效率分数计算的基础。即使 SDWebUI 无法获取 Token 信息，也返回零值占位，保证下游代码不加条件分支。
> - **返回 `List[Dict]` 而非原始响应**：强制适配器把各类模型的原始响应（可能是字符串、可能是图片 bytes、可能是向量数组）统一包装成 `{"output": ..., "metadata": {...}}`，下游节点无需关心原始格式。

---

## 7. 数据模型与存储

### 7.1 SQLite 表结构

```sql
-- 模型配置表
CREATE TABLE model_configs (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    model_type TEXT NOT NULL,        -- chat/reason/code/embedding/multimodal
    purpose TEXT NOT NULL DEFAULT 'target',  -- target（被测模型）/ judge（评分模型）
    adapter_type TEXT NOT NULL,       -- openai_api/ollama/vllm/...
    api_base TEXT,
    api_key TEXT,
    model_name TEXT,
    extra_params TEXT,                -- JSON
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 评测任务表
CREATE TABLE eval_tasks (
    id INTEGER PRIMARY KEY,
    task_id TEXT UNIQUE NOT NULL,
    model_config_id INTEGER,              -- 被测模型
    judge_model_config_id INTEGER,        -- Judge 模型（可为 NULL）
    dataset_name TEXT NOT NULL,
    dataset_source TEXT NOT NULL,
    dataset_version TEXT,
    dataset_sample_config TEXT,            -- 采样配置 JSON
    metric_plugins TEXT,                   -- JSON 数组
    judge_prompt_templates TEXT,           -- Judge prompt 模板 ID 列表 JSON
    enable_llm_analysis INTEGER DEFAULT 0, -- 是否生成 LLM 分析报告（0/1）
    status TEXT,                           -- pending/running/success/failed/cancelled
    progress INTEGER DEFAULT 0,            -- 当前进度百分比（0-100）
    error_message TEXT,
    created_at TIMESTAMP,
    completed_at TIMESTAMP,
    FOREIGN KEY (model_config_id) REFERENCES model_configs(id),
    FOREIGN KEY (judge_model_config_id) REFERENCES model_configs(id)
);

-- 评测结果表
CREATE TABLE eval_results (
    id INTEGER PRIMARY KEY,
    task_id TEXT NOT NULL,
    sample_id TEXT,
    input TEXT,
    prediction TEXT,
    reference TEXT,
    parsed_result TEXT,               -- JSON
    scores TEXT,                      -- JSON
    FOREIGN KEY (task_id) REFERENCES eval_tasks(task_id)
);

-- 汇总报告表
CREATE TABLE eval_reports (
    id INTEGER PRIMARY KEY,
    task_id TEXT UNIQUE NOT NULL,
    overall_scores TEXT,              -- JSON
    analysis_text TEXT,               -- LLM 生成的定性分析文本
    csv_export_path TEXT,
    generated_at TIMESTAMP,
    FOREIGN KEY (task_id) REFERENCES eval_tasks(task_id)
);
```

> **数据库设计理由**：
> - **为什么 4 张表而非 1 张宽表**：模型配置会被多个任务复用（比如反复测同一个 GPT-4 端点），独立成 `model_configs` 表避免冗余。任务、结果、报告三级分离符合"一次任务产生多条结果、汇总成一份报告"的业务关系。
> - **`task_id` 用字符串而非自增 ID**：任务 ID 需要在前后端之间传递（如 `/api/tasks/{task_id}`），使用 UUID 字符串可以避免被遍历攻击，也便于分布式扩展（虽然当前是单机）。
> - **JSON 字段的使用场景**：`extra_params`（模型配置）、`metric_plugins`（任务）、`parsed_result` / `scores`（结果）、`overall_scores`（报告）都是结构多变的数据。用 JSON 文本存储避免了频繁的 DDL 变更，SQLite 3.9+ 原生支持 JSON 函数。
> - **为什么结果表不直接存图片/音频**：文生图任务的输出是图片，但数据库里只存图片的相对路径或 URL。图片文件存在文件系统，`datasets_cache/` 和 `data/images/` 分开管理，避免数据库膨胀。
> - **外键约束**：`eval_results` 和 `eval_reports` 都外键关联到 `eval_tasks`，删除任务时级联删除结果和报告，保持数据一致性。

---

## 8. API 接口设计

### 8.1 模型配置接口

```
POST   /api/models              # 创建模型配置
GET    /api/models              # 列出所有模型配置
GET    /api/models/{id}         # 获取单个配置
PUT    /api/models/{id}         # 更新配置
DELETE /api/models/{id}         # 删除配置
```

### 8.2 评测任务接口

```
POST   /api/tasks               # 创建评测任务（触发 LangGraph）
GET    /api/tasks               # 列出任务（支持状态过滤）
GET    /api/tasks/{task_id}     # 获取任务详情与状态
DELETE /api/tasks/{task_id}     # 删除任务
POST   /api/tasks/{task_id}/rerun  # 重新运行任务
```

### 8.3 结果与报告接口

```
GET    /api/tasks/{task_id}/results        # 获取详细结果列表（逐样本）
GET    /api/tasks/{task_id}/report         # 获取汇总报告
GET    /api/tasks/{task_id}/report/markdown  # 导出 Markdown 报告
GET    /api/tasks/{task_id}/export/csv     # 导出 CSV（10 列：样本ID/输入/预测/参考答案/分数/延迟/Token/输出）
GET    /api/tasks/{task_id}/export/json    # 导出 JSON（含逐样本完整元数据与模型参数）
```

### 8.4 对比与趋势接口

```
POST   /api/reports/compare               # A/B 统计对比（Bootstrap CI + Welch's t-test + Cohen's d）
POST   /api/reports/compare/markdown      # 对比报告 Markdown 导出
GET    /api/reports/trend                  # 评测趋势数据（按模型+数据集）
```

### 8.5 任务控制接口

```
GET    /api/tasks/{task_id}/weights        # 获取指标权重配置
PUT    /api/tasks/{task_id}/weights        # 更新指标权重
POST   /api/tasks/{task_id}/cancel         # 取消正在运行的评测任务
```

### 8.6 指标插件接口

```
GET    /api/metrics             # 列出所有可用指标（含自定义）
GET    /api/metrics/{id}/schema  # 获取指标输入输出 schema
```

### 8.7 数据集管理接口

```
GET    /api/datasets                     # 列出所有可用数据集（含元信息）
GET    /api/datasets/{name}              # 获取单个数据集详情
GET    /api/datasets/{name}/configs      # 获取需子集选择的数据集可用配置列表（如 C-Eval 的 52 个学科）
GET    /api/datasets/{name}/samples      # 分页获取数据集样本
POST   /api/datasets/upload              # 上传自定义数据集（.json/.jsonl/.csv）
DELETE /api/datasets/{name}              # 删除上传的数据集
```

### 8.8 模型连通性测试

```
POST   /api/models/{id}/test              # 测试模型 API 连通性（发送一条测试请求）
```

### 8.9 Judge Prompt 模板接口

```
GET    /api/judge-prompts                 # 列出所有可用 prompt 模板
GET    /api/judge-prompts/{id}            # 获取模板详情
```

> **API 设计理由**：
> - **RESTful 资源导向**：以 `models`、`tasks`、`results`、`metrics` 为核心资源，用 HTTP 动词表达操作。符合 FastAPI 自动生成 OpenAPI 文档的惯例，前端可以直接用生成的 TypeScript 类型。
> - **任务触发为什么是 POST 而非 GET**：`POST /api/tasks` 不仅是创建记录，还会触发 LangGraph 流水线执行。用 POST 表达"副作用"语义，避免浏览器预加载或爬虫误触发评测。
> - **`/rerun` 独立接口**：重跑任务需要复制原任务的配置并生成新的 `task_id`，与 PUT（更新）语义不同。独立接口让前端明确知道"这是重新执行"。
> - **CSV 导出走独立端点**：`GET /api/tasks/{task_id}/export/csv` 返回 `text/csv` 响应头，浏览器可直接触发下载。JSON 导出含逐样本元数据（延迟/Token/输出），Markdown 导出含模型参数与多指标分类，三者互补覆盖不同使用场景。
> - **对比接口使用 `/api/reports/` 前缀**：对比操作跨任务聚合，不属于单个任务资源。独立路由前缀表达"报告级聚合操作"语义。
> - **`/metrics/{id}/schema` 的作用**：前端在"新建评测"页面需要根据指标类型动态渲染配置表单（如 `Pass@k` 需要输入 `k` 值）。通过 schema 接口获取指标的参数定义，实现配置界面自动生成。
> - **数据集接口（8.7）**：前端"新建评测"第三步需要展示可用数据集列表和预览，独立成资源接口符合 RESTful 设计。
> - **模型连通性测试（8.8）**：独立为 POST 接口而非内嵌在创建模型配置中，因为测试是可选操作且可能有副作用（消耗 API 额度），用户可能只想保存配置但暂不测试。
> - **取消任务（8.5）**：用 POST 表达副作用，且放在 `/tasks/{task_id}/cancel` 路径下（而非 DELETE），因为取消不是删除资源，而是改变任务状态。
> - **Judge prompt 模板接口（8.9）**：模板是独立资源，但数量少且只读（用户通过文件系统添加），所以只提供列表和详情查询，不提供增删改接口。
> - **权重接口（8.5）**：指标权重是任务级配置，用于调整综合总分中各指标的占比，支持 GET/PUT 操作。

---

## 9. 前端页面设计

### 9.1 页面规划

| 页面 | 功能 |
|------|------|
| **Dashboard** | 首页仪表盘，概览模型配置、任务数量与最近活动 |
| **模型管理** | 增删改查模型配置，选择适配器和参数 |
| **新建评测 (Wizard)** | 五步向导：选被测模型 → 选 Judge 模型 → 选数据集 → 选指标与 Prompt 模板 → 确认提交 |
| **任务看板** | 任务列表，查看状态、进度、日志 |
| **样本详情 (SampleViewer)** | 单条样本的输入/输出/评分对比 |
| **报告看板** | 汇总分数（质量/效率/信度/延迟/Token/费用）、ECharts 可视化 |
| **对比看板 (CompareBoard)** | A/B 多任务对比，柱状图 + 统计显著性标注 |
| **数据集管理** | 数据集列表浏览、字段预览 |
| **Prompt 管理** | Judge Prompt 模板列表查看 |

### 9.2 关键交互

- **新建评测**：五步向导（选被测模型 → 选 Judge 模型 → 选数据集 → 选指标与 Prompt 模板 → 确认提交）
- **任务看板**：实时轮询任务状态，显示 LangGraph 当前节点
- **报告看板**：支持多任务对比，图表展示（柱状图、雷达图）
- **CSV 导出**：一键下载评测明细

> **前端设计理由**：
> - **为什么是 9 个页面而非 1 个 Dashboard**：评测工作流天然分为"配置 → 执行 → 查看 → 对比"四个阶段，独立页面降低单页复杂度。模型管理、数据集管理、Prompt 管理是低频操作（配置一次用多次），不需要和评测向导挤在一起。
> - **对比看板独立成页**：A/B 模型对比是选型决策的核心需求。独立页面支持多任务多指标横向对比，结合 Bootstrap CI 和 Welch's t-test 显著性标注，比单看数字更直观。
> - **新建评测用五步向导**：
>   - **第一步 选被测模型**：从 `model_configs` 中选择 `purpose='target'` 的模型
- **第二步 选 Judge 模型**：从 `model_configs` 中选择 `purpose='judge'` 的模型。系统预置 **DeepSeek** 作为默认 Judge 模型推荐，默认配置为 `api_base=https://api.deepseek.com`、`model_name=deepseek-chat`。用户首次启动时如果未配置任何 Judge 模型，系统可自动创建该预置配置。如果用户已配置其他 Judge 模型，则展示已配置的列表供选择。
>   - **第三步 选数据集**：根据被测模型的 `model_type` 过滤可用数据集，展示数据集元信息和预览
>   - **第四步 选指标与 Prompt 模板**：选择指标插件后，如果指标 `requires_judge=True`，联动展示可用的 Judge Prompt 模板列表（如 `chat_quality.yaml`、`chat_hallucination.yaml`）
>   - **第五步 确认提交**：汇总所有选择，显示预估样本数和耗时，确认后提交任务
> - **每步前置校验**：如选了 Code 模型则只展示 Code 数据集；未选 Judge 模型时，LLM-as-Judge 指标不可选；自动采样超过 10000 条时给出提示。
> - **任务看板显示当前节点**：LangGraph 的 `current_node` 字段在这里发挥作用。用户可以看到"正在加载数据集"→"正在调用模型"→"正在评分"的实时进度，缓解等待焦虑。
> - **报告看板支持多任务对比**：模型选型时的核心需求是"A 模型和 B 模型谁更好"。通过多选任务生成对比图表（并列柱状图或雷达图），比单看数字更直观。
> - **ECharts 而非 D3**：ECharts 配置化程度高，常见的柱状图/雷达图/折线图只需 JSON 配置即可，不需要写 SVG 操作。对于个人工具来说开发效率优先。

---

## 10. 技术栈

| 层级 | 技术选型 |
|------|---------|
| 前端 | React 19 + TypeScript + TailwindCSS 4 + ECharts 6 + React Router 7 |
| 后端框架 | FastAPI (Python 3.11+) + Pydantic 2 |
| 评测编排 | LangGraph (StateGraph) + AsyncSqliteSaver Checkpointing |
| 模型调用 | LangChain + 自定义适配器 (Factory 模式) |
| 数据集加载 | Datasets (HuggingFace) |
| 数据库 | SQLite + SQLAlchemy 2 (ORM) |
| 统计分析 | Bootstrap CI (1000 resamples) + Welch's t-test + Cohen's d |
| 指标计算 | scikit-learn, rouge-score, sacrebleu, numpy, 自定义实现 |
| 容器化 | Docker Compose (backend Uvicorn + frontend Nginx) |
| 部署 | Uvicorn 本地启动 / Docker Compose 一键部署 |

> **技术栈选型理由**：
> - **React + TypeScript**：React 的组件化适合表单密集的管理界面；TypeScript 在编译期捕获 API 字段错误，避免前后端契约不一致（FastAPI 自动生成 OpenAPI，配合 `openapi-typescript` 可以生成前端类型）。
> - **TailwindCSS**：原子化 CSS 不需要维护庞大的样式文件，适合快速搭建后台管理界面。对个人项目来说，写 `<div className="flex gap-4 p-6">` 比维护 `.task-card { ... }` 更高效。
> - **FastAPI**：Python 生态中异步支持最好的 Web 框架，与 SQLAlchemy、Pydantic 深度集成。自动生成 Swagger UI，调试 API 不需要额外工具。
> - **LangGraph + LangChain**：LangGraph 是 LangChain 的扩展，已有 LangChain 经验可以平滑迁移。LangChain 提供了统一的 LLM 调用抽象（`ChatOpenAI`、`Ollama` 等），正好作为适配器层的底层实现。
> - **SQLAlchemy**：ORM 层屏蔽 SQLite 与 PostgreSQL 的语法差异。未来如果数据量增长需要迁移到 PostgreSQL，只需改连接字符串，模型定义无需变动。
> - **HuggingFace Datasets**：内置缓存机制，第二次加载同一数据集时从本地磁盘读取，避免重复下载。支持流式加载（`streaming=True`），大数据集不需要全部载入内存。
> - **Uvicorn**：ASGI 服务器，支持异步请求处理。评测任务在后台线程/进程执行，HTTP 接口保持响应，前端轮询不会阻塞。

---

## 11. 目录结构

```
model-eval-harness/
├── backend/
│   ├── main.py                    # FastAPI 入口（CORS + 路由注册 + 表创建）
│   ├── requirements.txt
│   ├── Dockerfile
│   └── app/
│       ├── api/
│       │   ├── models.py          # 模型配置接口
│       │   ├── tasks.py           # 任务接口 + EvalTaskCreate
│       │   ├── results.py         # 结果接口 + 报告计算 + 模型定价
│       │   ├── metrics.py         # 指标插件接口
│       │   ├── datasets.py        # 数据集管理接口
│       │   └── judge_prompts.py   # Judge Prompt 模板接口
│       ├── core/
│       │   ├── harness_graph.py   # LangGraph StateGraph 定义 + run_evaluation
│       │   ├── nodes.py           # 7 个流水线节点实现
│       │   ├── state.py           # HarnessState TypedDict
│       │   └── statistics.py      # Bootstrap CI, Welch's t-test, Cohen's d
│       ├── models/
│       │   ├── adapter.py         # BaseModelAdapter 抽象类
│       │   ├── factory.py         # 适配器工厂 (create_adapter)
│       │   ├── openai_adapter.py  # OpenAI 兼容 API 适配器
│       │   ├── ollama_adapter.py  # Ollama 本地模型适配器
│       │   ├── vllm_adapter.py    # vLLM 部署适配器
│       │   ├── sd_webui_adapter.py # SD WebUI 文生图适配器
│       │   └── known_models.py    # 已知模型元信息
│       ├── datasets/
│       │   ├── loader.py          # 数据集加载器
│       │   └── registry.py        # 数据集注册表
│       ├── metrics/
│       │   ├── base.py            # BaseMetric 抽象类 (含 applicable_to_all)
│       │   ├── registry.py        # 指标自动发现与注册 (importlib)
│       │   ├── normalize.py       # 分数归一化 [0, 100]
│       │   ├── judge_utils.py     # Judge 评分工具 + 模板映射
│       │   └── builtin/           # 34 个内置指标 (7 类别)
│       │       ├── general/       # 17 个通用指标
│       │       ├── chat/          # 2 个 Chat 指标
│       │       ├── code/          # 3 个 Code 指标
│       │       ├── embedding/     # 3 个 Embedding 指标
│       │       ├── multimodal/    # 1 个多模态指标
│       │       ├── judge/         # 5 个 Judge 指标
│       │       └── quality/       # 2 个质量指标
│       ├── db/
│       │   ├── database.py        # SQLAlchemy 引擎 (DATABASE_URL env)
│       │   └── models.py          # ORM 模型 (4 张表)
│       ├── schemas/
│       │   └── schemas.py         # Pydantic 模型 (EvalReportResponse 含 6 聚合字段)
│       └── report/                # 报告生成模块
├── frontend/
│   ├── src/
│   │   ├── pages/
│   │   │   ├── Dashboard.tsx      # 首页仪表盘
│   │   │   ├── ModelManager.tsx   # 模型配置管理
│   │   │   ├── Wizard.tsx         # 五步评测向导
│   │   │   ├── TaskBoard.tsx      # 任务看板
│   │   │   ├── SampleViewer.tsx   # 样本详情查看
│   │   │   ├── ReportBoard.tsx    # 报告看板
│   │   │   ├── CompareBoard.tsx   # A/B 对比看板
│   │   │   ├── DatasetManager.tsx # 数据集管理
│   │   │   └── PromptManager.tsx  # Prompt 模板管理
│   │   ├── components/
│   │   │   ├── Button.tsx         # 通用按钮
│   │   │   ├── Card.tsx           # 卡片容器
│   │   │   ├── Badge.tsx          # 状态标签
│   │   │   ├── Toast.tsx          # 消息提示
│   │   │   ├── EmptyState.tsx     # 空状态占位
│   │   │   ├── ErrorBoundary.tsx  # 错误边界
│   │   │   └── ParticleBackground.tsx  # 背景粒子动画
│   │   ├── api/
│   │   │   └── client.ts          # Axios API 客户端
│   │   ├── types/
│   │   │   └── index.ts           # TypeScript 类型定义
│   │   ├── App.tsx                # 应用入口 + 路由
│   │   └── main.tsx
│   ├── package.json
│   └── vite.config.ts
├── judge_prompts/                 # LLM-as-Judge Prompt 模板
│   ├── builtin/                   # 内置模板
│   └── custom/                    # 用户自定义模板
├── data/                          # SQLite 数据库、checkpoints、CSV 导出
├── datasets_cache/                # 数据集缓存目录
├── datasets_uploads/              # 用户上传数据集
├── docs/
│   └── architecture.md            # 本文档
├── docker-compose.yml             # Docker Compose 编排
└── README.md
```

> **目录结构设计理由**：
> - **前后端分离目录**：`backend/` 和 `frontend/` 完全隔离，可以独立部署（如后端用 Docker，前端用 Nginx），也可以独立版本控制。
> - **`backend/app/` 按职责分包**：不是按"层"分包（如 `controllers/`、`services/`、`dao/`），而是按"领域"分包（`datasets/`、`metrics/`、`models/`）。这是因为每个领域（如指标插件）都有自己的内部层级（registry/base/builtin），按领域组织更符合插件化扩展的需求。
> - **`core/` 目录的特殊地位**：`harness_graph.py`、`nodes.py`、`state.py` 是系统的"心脏"，单独放在 `core/` 下与其他业务模块区分。任何对 LangGraph 流水线的修改都集中在这里，降低维护时的查找成本。
> - **`metrics/custom/` 保留目录**：`.gitignore` 只忽略里面的 `.py` 文件，但保留目录本身。用户克隆项目后 `custom/` 目录已存在，直接丢文件进去即可。
> - **`data/` 与 `datasets_cache/` 分离**：`data/` 存系统产生的数据（数据库、CSV、报告图片），`datasets_cache/` 存下载的原始数据集。分离后清理缓存不会误删评测结果，备份时也可以只备份 `data/`。

---

## 12. 关键设计决策

### 12.1 为什么用 LangGraph？
- 评测流水线天然是**有状态的多步骤流程**，LangGraph 的 StateGraph 非常适合建模
- 内置**持久化与重试机制**，任务中断后可恢复
- 未来扩展分支逻辑（如按模型类别路由）非常方便
- 与 LangChain 生态无缝衔接，已有经验可复用

### 12.2 为什么 SQLite？
- 个人工具场景，单机零配置
- 评测记录规模可控（万级以下）
- 部署简单，无需额外依赖

### 12.3 插件化指标如何工作？
1. 系统启动时扫描 `metrics/builtin/` 和 `metrics/custom/`
2. 通过继承 `BaseMetric` 自动注册到 `MetricRegistry`
3. 前端通过 `/api/metrics` 获取可用指标列表
4. 创建任务时传入指标 ID 列表，评分节点动态加载执行

### 12.4 LLM-as-Judge 与报告分析的设计

**为什么需要独立的 Judge 模型配置？**
- LLM-as-Judge 要求 Judge 模型能力**强于**被测模型，否则评分无意义。因此被测模型和 Judge 模型通常是不同的端点（如被测是自研 7B 模型，Judge 是 GPT-4）。
- 如果不独立配置，用户每次换被测模型都要重新改 Judge 的 API 地址，操作繁琐且容易出错。
- 独立配置后，Judge 模型可以一次配置多次复用，甚至可以同时评测多个被测模型时共用同一个 Judge。

**LLM-as-Judge 的实现方式**
- 指标插件中标记 `requires_judge = True`，`score` 节点在执行前统一初始化 Judge 客户端并注入。
- 统一注入而非各指标自行调用，避免重复创建连接池，也便于统一控制 Judge 模型的调用频率和重试策略。
- Judge 模型的调用结果（如评分理由）也存入 `eval_results.scores` JSON 中，便于追溯"为什么给这个分数"。

**Judge 模型与被测模型的隔离约束**
- **强制校验**：创建评测任务时，系统校验 `judge_model_config` 与 `model_config` 不能指向同一个模型端点（比较 `api_base + model_name`）。如果相同，任务创建失败并提示错误。
- **为什么强制而非仅警告**：LLM 自我评测的偏见是系统性的（模型对自己生成的内容有固有偏好），一旦发生，整个评测结果失去公信力。作为评测平台，必须从机制上杜绝这种风险。
- **多任务复用 Judge 的场景**：用户配置了 3 个被测模型（A、B、C）和 1 个 Judge 模型（GPT-4）。可以分别创建 3 个评测任务，都指向同一个 Judge，这是允许的且是推荐用法。

**报告分析的 LLM 调用**
- `gen_report` 节点汇总所有指标分数后，可选地将分数 JSON + 样本级错误案例传给 Judge 模型，生成定性分析（如"该模型在数学推理上表现优异，但在长文本理解上存在明显幻觉"）。
- 分析文本存入 `eval_reports.analysis_text`，前端在报告看板中展示。这是"数字 + 文字"双维度的报告，比单纯分数更有决策参考价值。
- **格式规范**：analysis_text 存储为纯文本（无 Markdown 符号 `**`/`##`），前端 `renderMarkdown` 函数将 `\n\n` 转为 `<br><br>`（段落分隔）、`\n` 转为 `<br>`（行内换行），确保在任何显示场景下都不会出现不可控的空行。

---

## 13. LangGraph Checkpointing 与容错机制

### 13.1 Checkpointing 与进度更新设计

LangGraph 编译图时注入 SQLite Checkpointer，每个节点执行完成后自动持久化当前 State：

```python
from langgraph.checkpoint.sqlite import SqliteSaver

checkpointer = SqliteSaver.from_conn_string("sqlite:///data/checkpoints.db")
graph = harness_graph.compile(checkpointer=checkpointer)
```

- 任务执行过程中，每个节点完成后 State 自动存入 `checkpoints.db`
- 进程崩溃或服务重启后，通过 `thread_id`（即 `task_id`）恢复到上一个 checkpoint
- 前端轮询时，从 checkpoint 中读取 `current_node` 展示进度

**进度实时更新机制**

`call_model` 节点是耗时最长的节点（批量调用 API），需要细粒度进度反馈：

```python
# call_model 节点内部实现
async def call_model(state: HarnessState):
    total = len(state["dataset"])
    predictions = []

    for i, sample in enumerate(state["dataset"]):
        # 调用模型 API
        pred = await model_adapter.predict([sample])
        predictions.append(pred[0])

        # 每完成 10 条或每 5 秒更新一次进度到业务数据库
        if (i + 1) % 10 == 0 or i == total - 1:
            progress = int((i + 1) / total * 100)
            await update_task_progress(state["task_id"], progress)

    return {"predictions": predictions, "current_node": "parse_result"}
```

- **进度更新频率**：每完成 10 条样本或每 5 秒写一次 `eval_tasks.progress`，避免过于频繁的数据库写入
- **前端轮询**：每 3 秒轮询一次 `GET /api/tasks/{task_id}`，获取 `status` + `progress` + `current_node`
- **为什么不用 WebSocket**：个人工具场景下，HTTP 轮询足够简单。WebSocket 增加了连接管理和重连复杂度，收益有限。

> **设计理由**：
> - 评测任务可能耗时数十分钟（如跑 1000 条 GSM8K），任何一步失败都不应从头重来。
> - LangGraph 的 Checkpointer 与业务数据库（`eval_*` 表）分工不同：Checkpointer 存中间态用于恢复，业务库存最终结果用于查询。两者互补，不冗余。
> - 使用 SQLite Checkpointer（而非 Memory Checkpointer），确保进程重启后 checkpoint 不丢失。
> - **进度更新在业务库而非 checkpoint**：checkpoint 是 LangGraph 内部机制，前端不直接读取。业务库的 `progress` 字段是前端展示的数据源，解耦内部机制与外部接口。

### 13.2 错误处理与重试策略

| 节点 | 常见错误 | 重试策略 | 超时配置 |
|------|---------|---------|----------|
| `load_data` | 数据集下载失败、格式不兼容 | 不重试，直接进入 `error_handler` | 120s |
| `call_model` | API 超时、429 限流、鉴权失败 | 限流自动退避重试最多 3 次；鉴权失败不重试 | 单条 60s，总量 = 样本数 × 60s |
| `parse_result` | 输出格式异常（如模型返回空值） | 不重试，标记该条为 `parse_error` 跳过 | 10s |
| `score` | 指标计算异常（如分母为零） | 不重试，标记该指标为 `error` 跳过 | 300s |
| `gen_report` | LLM 分析调用失败 | 不重试，`analysis_text` 置空，报告只含数字 | 60s |
| `persist` | 数据库写入失败 | 重试 1 次 | 10s |

> **设计理由**：
> - **`call_model` 是唯一需要自动重试的节点**：API 限流（429）和临时超时是常态，自动退避重试对用户透明。但鉴权失败（401/403）说明配置有误，重试无意义。
> - **其他节点不重试**：数据/格式/逻辑错误不会因重试而修复，直接标记错误跳过比无限重试更合理。parse_error 的样本仍会记录到 `eval_results`，只是 `scores` 为空。
> - **超时配置可调**：默认值通过 `dataset_config` 或 `model_config` 的 `extra_params` 传入，用户可在前端配置。

---

## 14. Prompt 模板管理

### 14.1 设计背景

LLM-as-Judge 需要评分 prompt 模板，例如：
- Chat 质量评分："请对以下回答从准确性、完整性、表达清晰度三个维度打 1-5 分..."
- 文生图质量评分："请评估以下图片是否准确还原了提示词中的场景..."
- 推理步骤评分："请检查以下推理过程中的每一步是否正确..."

不同评测场景的 prompt 模板不同，且模板需要持续优化。

### 14.2 模板存储设计

```
judge_prompts/
├── chat_quality.yaml          # Chat 质量评分
├── chat_hallucination.yaml    # Chat 幻觉检测
├── code_correctness.yaml      # 代码正确性评分
├── image_quality.yaml         # 文生图质量评分
├── reasoning_steps.yaml       # 推理步骤评分
└── custom/                    # 用户自定义 prompt 模板
```

每个模板 YAML 格式：

```yaml
id: chat_quality
name: "Chat 回答质量评分"
applicable_model_types: [chat]
requires_judge: true
system_prompt: |
  你是一个专业的回答质量评估专家...
user_prompt_template: |
  问题：{{question}}
  参考答案：{{reference}}
  模型回答：{{prediction}}
  请从以下维度评分...
score_schema:
  accuracy: {type: int, min: 1, max: 5}
  completeness: {type: int, min: 1, max: 5}
  clarity: {type: int, min: 1, max: 5}
```

> **设计理由**：
> - **YAML 而非 Python 代码**：Prompt 模板是内容而非逻辑，用 YAML 声明式定义让非工程师也能修改（如产品经理调整评分标准）。Python 代码需要重启服务才能生效，YAML 可以热加载。
> - **模板与指标解耦**：`judge_llm.py` 指标插件只负责调用 Judge 模型，具体用什么 prompt 由模板决定。同一个指标插件可以搭配不同模板，产生不同评分维度。
> - **`custom/` 目录**：与指标插件类似，用户可以在 `custom/` 下放自己的 prompt 模板，系统启动时自动发现。
> - **`score_schema` 定义**：约束 Judge 输出的分数格式，解析时校验。如果 Judge 返回的分数超出范围，标记为解析失败。

### 14.3 模板与指标的关系

```
judge_llm.py (指标插件)
    │
    ├── 模板: chat_quality.yaml → 输出 {accuracy: 4, completeness: 3, clarity: 5}
    ├── 模板: chat_hallucination.yaml → 输出 {hallucination_score: 2}
    └── 模板: reasoning_steps.yaml → 输出 {step_accuracy: 3}
```

- 一个指标插件可以搭配多个模板
- 创建评测任务时，用户选择指标 + 模板组合
- 前端通过 `GET /api/metrics/{id}/schemas` 返回该指标可用的模板列表

---

## 15. 数据采样与批处理策略

### 15.1 采样策略

创建评测任务时，`dataset_config` 支持以下采样配置：

```python
class DatasetConfig:
    name: str
    split: str                   # train/test/validation
    sample_strategy: str         # "all" / "random" / "stratified"
    sample_size: Optional[int]   # 抽样数量，None 表示全量
    seed: int                    # 随机种子，确保可复现
```

| 策略 | 说明 | 适用场景 |
|------|------|----------|
| `all` | 跑完全部样本 | 小数据集（<500 条）或最终正式评测 |
| `random` | 随机抽取 N 条 | 快速验证、初步对比 |
| `stratified` | 按类别分层抽样 | 确保各子维度均有覆盖 |

### 自动采样上限

系统内置采样上限：**单次评测最多跑 10000 条样本**。若数据集超过 10000 条，自动启用采样：

```python
MAX_SAMPLE_SIZE = 10000

if dataset_size > MAX_SAMPLE_SIZE:
    # 自动启用 stratified 采样，确保各维度覆盖
    sample_strategy = "stratified"
    sample_size = MAX_SAMPLE_SIZE
```

- 用户可在前端看到"数据集共 N 条，已自动采样 10000 条"的提示
- 如果需要跑全量（>10000 条），用户可手动关闭上限（高级设置），但不建议

> **设计理由**：
> - **MMLU 有 14000+ 道题**，全部跑完可能需要数小时。10000 条是覆盖度和耗时之间的平衡点，对于绝大多数评测场景已足够统计显著。
> - 超过 10000 条的收益递减：统计学上，当样本量 > 10000 时，增加样本对置信区间的收窄效果已经很小，但时间成本线性增长。
> - 自动采样而非禁止：用户不需要手动计算该抽多少，系统自动处理。
> - **`seed` 固定**：确保同一配置多次运行抽取的是同一批样本，评测结果可对比。这是评测公信力的基础。
> - **`stratified` 分层抽样**：MMLU 覆盖 57 个学科，随机抽样可能导致某些学科零覆盖。分层抽样确保每个学科至少有 N 条样本。

### 15.2 批处理与限流

```python
class ModelConfig:
    # ...
    extra_params: Dict  # 包含以下字段
    # batch_size: int = 1           # 每次并发调用量（默认串行）
    # requests_per_minute: int = 60  # API 调用频率上限
    # retry_on_rate_limit: bool = True  # 限流时自动退避
```

- **默认 `batch_size=1`（串行调用）**：最安全，不会触发 API 限流
- 用户可在模型配置中调大 `batch_size`，适配高吞吐端点（如本地 vLLM）
- `requests_per_minute` 用于自动限流，避免云 API 返回 429

> **设计理由**：
> - **串行作为默认**：云 API（如 OpenAI）有严格的限流策略，并发请求容易触发 429。串行最稳受，用户确认端点能力后再调大。
> - **限流参数放在 `extra_params` 而非硬编码**：不同 API 的限流阈值不同（OpenAI Tier 1 是 3 RPM，Tier 5 是 10000 RPM），必须可配置。
> - **文生图模型天然慢**：一张图生成需要 5-30 秒，即使 batch_size=1 也很慢，并发反而可能导致 GPU OOM。

---

## 补充修正（API 接口与任务控制）

### 补充 API 接口

```
# 数据集管理接口
GET    /api/datasets                     # 列出所有可用数据集（含元信息）
GET    /api/datasets/{name}              # 获取单个数据集详情
GET    /api/datasets/{name}/configs      # 获取需子集选择的数据集可用配置列表
GET    /api/datasets/{name}/samples      # 分页获取数据集样本
POST   /api/datasets/upload              # 上传自定义数据集
DELETE /api/datasets/{name}              # 删除上传的数据集

# 模型连通性测试
POST   /api/models/{id}/test              # 测试模型 API 连通性（发送一条测试请求）

# 任务控制
POST   /api/tasks/{task_id}/cancel        # 取消正在运行的评测任务

# Judge prompt 模板接口
GET    /api/judge-prompts                 # 列出所有可用 prompt 模板
GET    /api/judge-prompts/{id}            # 获取模板详情
```

### 任务取消的实现机制

评测任务在后台线程/进程中异步执行，取消机制通过 **共享取消标志** 实现：

```python
# 全局任务取消标志字典
cancel_flags: Dict[str, asyncio.Event] = {}

# 取消任务接口
@app.post("/api/tasks/{task_id}/cancel")
async def cancel_task(task_id: str):
    if task_id in cancel_flags:
        cancel_flags[task_id].set()  # 设置取消标志
        return {"status": "cancelling"}
    return {"status": "not_found"}

# call_model 节点中检查取消标志
async def call_model(state: HarnessState):
    task_id = state["task_id"]
    cancel_event = cancel_flags.get(task_id)

    for i, sample in enumerate(state["dataset"]):
        if cancel_event and cancel_event.is_set():
            raise TaskCancelledError(f"Task {task_id} cancelled by user")
        # ... 调用模型
```

- **取消是协作式而非强制式**：`call_model` 节点在每次 API 调用前检查取消标志，完成当前调用后退出循环。不会强制中断正在进行的 HTTP 请求（避免模型服务端出现孤儿请求）。
- **取消后状态**：任务状态更新为 `cancelled`，已完成的样本结果保留在数据库中，已生成的 checkpoint 保留。用户可以选择"重新运行"从断点恢复，或"删除任务"清理数据。
- **为什么不用 `asyncio.CancelledError`**：`asyncio.CancelledError` 会中断当前协程，但模型 API 调用可能正在等待响应，强制取消会导致连接异常。协作式取消更优雅。

> **设计理由**：
> - 评测任务可能持续数十分钟，用户中途发现配置错误是常见场景。
> - 协作式取消保证数据一致性：已完成的样本已持久化，不会丢失；未完成的样本不写入数据库。
> - 取消后保留 checkpoint，支持"继续运行"（从断点恢复）而非只能"重新运行"（从头开始），提升用户体验。

> **补充接口理由**：
> - **数据集列表**：前端"新建评测"第二步需要展示可用数据集供用户选择，没有这个接口前端无法获取数据集信息。
> - **数据集预览**：用户选择数据集前需要了解数据长什么样（字段、内容），避免选了才发现格式不对。
> - **模型连通性测试**：配置完 API 后立即验证，避免跑 10 分钟评测后才发现 API Key 写错了。发送一条简单请求（如"hello"），成功返回 200，失败返回错误详情。
> - **取消任务**：评测是长时间运行的后台任务，用户可能误操作或中途发现问题。取消后 LangGraph 停止执行，已完成的节点结果保留在 checkpoint 中。
> - **Judge prompt 模板接口**：前端在"新建评测"向导中需要展示可用的 prompt 模板供用户选择。

---

## 16. 分数归一化

### 16.1 归一化模块 (normalize.py)

不同指标的原始分数量纲差异巨大（Accuracy 是 0~1，Cosine Similarity 是 -1~1，Judge 是 1~5 分制），需要统一归一化到 [0, 100] 区间后才能直接对比和加权平均。

归一化规则：

| 指标类型 | 原始值域 | 转换公式 | 示例 |
|----------|---------|---------|------|
| 越高越好的 [0,1] 指标 | [0, 1] | `value * 100` | accuracy, f1, bleu, rouge |
| 越低越好的 [0,1] 指标 | [0, 1] | `(1 - value) * 100` | wer, cer, self_bleu, ece |
| 双极性 [-1,1] 指标 | [-1, 1] | `((value + 1) / 2) * 100` | cosine_similarity, spearman_rho |
| Judge 1-5 分制 | [1, 5] | `((value - 1) / 4) * 100` | judge_coherence 等 |
| Length Ratio | (0, +∞) | `(1 - abs(1 - value)) * 100` | length_ratio |
| 效率指标 | — | 不做归一化 (返回 None) | latency, token, cost |

```python
# 关键词驱动的自动分类
LOWER_IS_BETTER_KEYS = {"edit_distance", "cer", "wer", "repetition", "mse", "self_bleu", "contradiction_rate", "ece"}
BIPOLAR_KEYS = {"cosine_similarity", "spearman_rho", "pearson_r", "pearson_correlation"}

def normalize_score(name: str, value: float) -> Optional[float]:
    # 效率指标不做归一化
    # Judge 1-5 分制 → ((value - 1) / 4) * 100
    # 越低越好 → (1 - value) * 100
    # 双极性 → ((value + 1) / 2) * 100
    # length_ratio → (1 - abs(1 - value)) * 100
    # 默认 → value * 100
```

> **设计理由**：归一化是所有下游计算（聚合分数、A/B 对比、报告看板）的基础。统一放在 `normalize.py` 中避免各模块重复实现。关键词驱动而非枚举驱动，新增指标时只要命名遵循约定就能自动获得正确的归一化行为。

---

## 17. 统计分析

### 17.1 统计模块 (core/statistics.py)

评测结果的自然可变性要求用统计方法量化"模型 A 比模型 B 好"这一主张的可靠性。

**Bootstrap 置信区间**：
- 1000 次有放回重采样
- 固定随机种子 (seed=42) 保证可复现
- 输出 95% CI lower/upper 边界
- 样本量 < 5 时退化为均值

**Welch's t-test**：
- 不假设等方差的两样本 t 检验
- Welch-Satterthwaite 自由度近似
- 大样本 (df > 30) 用正态近似计算 p 值
- 小样本用 Abramowitz & Stegun 查表级近似
- 输出：t_statistic, p_value, significant_005, significant_001, cohen_d

**效应量 (Cohen's d)**：
- `d = (mean_a - mean_b) / pooled_std`
- 使用加权合并标准差
- |d| < 0.2 可忽略, 0.2~0.5 小, 0.5~0.8 中, > 0.8 大

### 17.2 A/B 对比

`compute_statistical_report()` 函数接收两个模型的逐样本分数，输出结构化对比报告：

```python
{
    "metrics": {
        "accuracy": {
            "mean_a": 0.85, "mean_b": 0.78,
            "ci_a": [0.82, 0.88], "ci_b": [0.75, 0.81],
            "t_test": {"t_statistic": 3.2, "p_value": 0.002, "significant_005": true},
            "winner": "A"  # 仅在 α=0.05 显著时判定胜者
        }
    },
    "summary": {"A_wins": 6, "B_wins": 2, "ties": 3, "overall_winner": "A"}
}
```

胜者判定规则：仅在 Welch's t-test 达到 α=0.05 显著性水平时宣告"A"或"B"胜出，否则为"tie"。避免因随机波动误判模型优劣。

---

## 18. 报告计算

### 18.1 聚合字段

`gen_report` 节点产出以下聚合字段，通过 `results.py` 的 `_compute_aggregate_fields()` 计算：

| 字段 | 计算方式 | 说明 |
|------|---------|------|
| model_info | 从 known_models.py 按 model_name 自动匹配填充（7 项固定参数） | 被测模型参数展示 |
| quality_score | 非资源类指标归一化分数的加权平均 | 综合质量 (0-100) |
| efficiency_score | 资源类指标 (latency/token/cost) 映射到 0-100 | 综合效率 |
| inter_rater_reliability | exp(-avg_ci_width * 6.0) 映射到 0-1 | 评分一致性 |
| latency_ms | 从 EvalResult.parsed_result.metadata 聚合 | 总延迟 |
| total_tokens | 从 metadata 聚合 prompt + completion tokens | 总 Token 消耗 |
| total_cost_estimate | tokens × 模型定价查询 | 总费用估算 |

### 18.2 导出格式

系统支持三种导出格式，覆盖不同使用场景：

| 格式 | 路径 | 内容 |
|------|------|------|
| CSV | `GET /api/tasks/{task_id}/export/csv` | 10 列：sample_id, input, prediction, reference, scores, latency_ms, prompt_tokens, completion_tokens, total_tokens, output |
| JSON | `GET /api/tasks/{task_id}/export/json` | 逐样本含完整元数据（延迟/Token/输出）+ task_info（模型参数、适配器类型、API 地址） |
| Markdown | `GET /api/tasks/{task_id}/report/markdown` | 模型参数 + 多指标分类（通用/代码/Judge/效率等）+ 评分者间信度 + LLM 定性分析 + 逐样本详情（前 20 条含延迟/Token） |

### 18.3 模型定价

系统内置 12+ 主流模型的定价表（USD / 1K tokens），按 key 长度降序排列以避免子串误匹配：

```
claude-3.5-sonnet → $3.00/$15.00
deepseek-reasoner → $0.55/$2.19
gpt-4-turbo → $10.00/$30.00
gpt-4o → $2.50/$10.00
gpt-4 → $30.00/$60.00
gpt-3.5-turbo → $0.50/$1.50
...
```

费用估算公式：`cost = prompt_tokens/1000 * input_price + completion_tokens/1000 * output_price`

---

## 19. Docker 部署

### 19.1 docker-compose.yml

两个服务编排，无需 `version` 字段（Compose V2 规范）：

```yaml
services:
  backend:
    build: ./backend
    ports: ["8000:8000"]
    volumes: [./data:/app/data, ./datasets_cache:/app/datasets_cache, ...]
    environment:
      - DATABASE_URL=sqlite:///./data/harness.db
    healthcheck:
      test: curl http://localhost:8000/health
      interval: 30s

  frontend:
    build: ./frontend
    ports: ["80:80"]
    depends_on:
      backend:
        condition: service_healthy
```

数据持久化通过 bind mount 实现：`./data`（SQLite + checkpoints）、`./datasets_cache`、`./datasets_uploads`、`./judge_prompts` 均映射到宿主机目录。

### 19.2 数据库路径

`DATABASE_URL` 优先级：环境变量 > 自动推导（4 级 dirname 找到项目根目录下的 `data/harness.db`）。Docker 和本地开发使用不同路径但结构一致。

---

## 20. 未来扩展方向

- [ ] 分布式评测（接入 Celery / Ray）
- [ ] 多模态评测增强（视频、音频）
- [ ] 评测结果对接 MLflow / WandB
- [ ] 人工标注与反馈闭环
- [ ] A/B 测试与模型迭代对比
- [ ] CI/CD 流水线集成（自动评测）
- [ ] Few-shot 示例配置（few_shot_examples 已预留）
- [ ] 自定义适配器热加载
