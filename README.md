# Harness — 大模型评测调度平台

基于 LangGraph 的本地化大模型评测调度平台，支持多类型模型（Chat、Reason、Code、Embedding、多模态、文生图）的标准化评测。采用插件化指标机制，通过可视化 Web 界面完成模型配置、任务调度、结果评分与报告生成。

## 技术栈

| 层级 | 技术 |
|------|------|
| 前端 | React 19 + TypeScript + TailwindCSS 4 + ECharts 6 + React Router 7 |
| 后端 | FastAPI (Python 3.11+) + SQLAlchemy 2 + Pydantic 2 |
| 评测编排 | LangGraph (StateGraph) + LangChain |
| 数据库 | SQLite（零配置单机部署） |
| 统计分析 | Bootstrap CI + Welch's t-test + Cohen's d |
| 指标计算 | NumPy, scikit-learn, rouge-score, sacrebleu, 自定义实现 |
| 容器化 | Docker Compose（backend + nginx 前端） |

## 快速开始

### 环境要求

- Python 3.11+
- Node.js 20+
- Docker & Docker Compose（可选，容器化部署）

### 本地开发

**1. 安装后端依赖**

```bash
cd backend
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt --break-system-packages
```

**2. 启动后端**

```bash
cd backend
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

API 文档自动生成：http://localhost:8000/docs

**3. 安装前端并启动**

```bash
cd frontend
npm install
npm run dev
```

前端开发服务器：http://localhost:5173

前端支持配置 API 地址：

```bash
# frontend/.env
VITE_API_BASE=http://localhost:8000
```

### Docker 部署

```bash
docker compose up -d
```

- Backend：http://localhost:8000
- Frontend（Nginx）：http://localhost:80

持久化卷：`./data`（数据库 + checkpoints + 导出）、`./datasets_cache`（数据集缓存）、`./judge_prompts`（Prompt 模板）

## 核心功能

### 多模型适配

通过统一适配器接口支持 5 种模型接入：

| 适配器 | 说明 |
|--------|------|
| OpenAIAdapter | OpenAI 兼容 API（GPT、Claude、Gemini、通义千问等） |
| OllamaAdapter | 本地模型零配置启动 |
| VLLMAdapter | 本地 vLLM 高吞吐部署 |
| SDWebUIAdapter | Stable Diffusion WebUI 文生图 |
| 自定义适配器 | 继承 `BaseModelAdapter` 扩展 |

### 评测流水线

基于 LangGraph StateGraph 的 7 节点流水线，支持 Checkpoint 持久化与任务中断恢复：

```
load_data → call_model → parse_result → score → gen_report → persist → END
              ↳ error_handler（任意节点失败）→ persist
```

### 指标插件体系

内置 **34 个**评测指标，覆盖 7 大类别，支持用户自定义（放入 `metrics/custom/` 自动注册）：

| 类别 | 数量 | 典型指标 |
|------|------|----------|
| General（通用） | 17 | accuracy, f1, exact_match, precision, recall, wer, cer, chrf, meteor, edit_distance, jaccard, distinct_n, self_bleu, repetition, length_ratio, avg_latency, token_usage |
| Chat | 2 | bleu, rouge |
| Code | 3 | pass_at_k, code_execution_rate, syntax_validity |
| Embedding | 3 | cosine_similarity, pearson_correlation, spearman_correlation |
| Multimodal | 1 | image_similarity (CLIP / SSIM / LPIPS) |
| Judge（LLM-as-Judge） | 5 | coherence, factuality, helpfulness, overall, safety |
| Quality | 2 | calibration_ece, hallucination_detection |

所有分数通过 `normalize.py` 统一归一化到 [0, 100] 区间（越低越好反转、双极性映射、Judge 1-5 分制转换）。

### 统计分析与对比

- **Bootstrap 置信区间**：1000 次重采样，95% CI
- **Welch's t-test**：双样本显著性检验（α=0.05 / α=0.01）
- **Cohen's d 效应量**：衡量差异的实际大小
- **A/B 对比看板**：多任务多指标对比，自动判定显著胜者

### 报告看板

- **被测模型参数**：parameters（参数规模）、context_window（上下文窗口）、developer、architecture、knowledge_cutoff、languages 等 7 项固定参数自动展示（由 known_models.py 匹配填充）
- 综合质量分数（quality_score）与效率分数（efficiency_score）
- 评分者间信度（inter-rater reliability，基于 CI 宽度）
- Token 消耗与费用估算（支持 12+ 主流模型定价）
- 延迟分析（latency_ms）
- LLM 定性分析报告（可选，通过 Judge 模型生成，纯文本格式无 Markdown 符号）
- 多格式导出：CSV（10 列含延迟/Token/输出）、JSON（逐样本完整元数据）、Markdown（含模型参数、多指标分类、逐样本详情）

### 前端页面

| 页面 | 功能 |
|------|------|
| Dashboard | 首页仪表盘，概览模型与任务 |
| ModelManager | 模型配置增删改查 |
| Wizard | 五步评测向导（选模型 → Judge → 数据集 → 指标 → 确认） |
| TaskBoard | 任务列表，实时轮询状态与节点进度 |
| SampleViewer | 单样本输入/输出/评分详情 |
| ReportBoard | 报告看板，柱状图可视化 |
| CompareBoard | A/B 多任务对比 |
| DatasetManager | 数据集浏览与预览 |
| PromptManager | Judge Prompt 模板管理 |

## 项目结构

```
Harness/
├── backend/
│   ├── main.py                    # FastAPI 入口
│   ├── requirements.txt
│   ├── Dockerfile
│   └── app/
│       ├── api/                   # REST API 路由
│       │   ├── models.py          # 模型配置 CRUD
│       │   ├── tasks.py           # 评测任务调度
│       │   ├── results.py         # 结果查询与报告
│       │   ├── metrics.py         # 指标列表
│       │   ├── datasets.py        # 数据集管理
│       │   └── judge_prompts.py   # Prompt 模板
│       ├── core/                  # 核心引擎
│       │   ├── harness_graph.py   # LangGraph StateGraph
│       │   ├── nodes.py           # 流水线节点实现
│       │   ├── state.py           # HarnessState
│       │   └── statistics.py      # Bootstrap CI, t-test
│       ├── models/                # 模型适配器
│       │   ├── adapter.py         # 抽象基类
│       │   ├── factory.py         # 工厂方法
│       │   ├── openai_adapter.py
│       │   ├── ollama_adapter.py
│       │   ├── vllm_adapter.py
│       │   └── sd_webui_adapter.py
│       ├── metrics/               # 指标插件系统
│       │   ├── base.py            # BaseMetric 抽象类
│       │   ├── registry.py        # 自动发现与注册
│       │   ├── normalize.py       # 分数归一化
│       │   ├── judge_utils.py     # Judge 评分
│       │   └── builtin/           # 34 个内置指标
│       ├── datasets/              # 数据集加载
│       ├── db/                    # SQLAlchemy ORM + SQLite
│       ├── schemas/               # Pydantic 模型
│       └── report/                # 报告生成（聚合字段计算）
├── frontend/
│   ├── src/
│   │   ├── pages/                 # 9 个页面
│   │   ├── components/            # 通用组件（Button, Card, Toast, ErrorBoundary 等）
│   │   ├── api/                   # API 客户端
│   │   └── types/                 # TypeScript 类型
│   ├── package.json
│   └── vite.config.ts
├── judge_prompts/                 # LLM-as-Judge Prompt 模板
├── data/                          # 运行时数据（数据库, checkpoints, CSV）
├── datasets_cache/                # 数据集缓存
├── datasets_uploads/              # 用户上传数据集
├── docs/
│   └── architecture.md            # 系统架构设计文档
└── docker-compose.yml
```

## API 接口

| 资源 | 接口 | 说明 |
|------|------|------|
| 模型 | `GET/POST /api/models` | 列表与创建 |
| | `GET/PUT/DELETE /api/models/{id}` | 单个操作 |
| | `POST /api/models/{id}/test` | 连通性测试 |
| 任务 | `GET/POST /api/tasks` | 列表与创建 |
| | `GET/DELETE /api/tasks/{task_id}` | 详情与删除 |
| | `POST /api/tasks/{task_id}/rerun` | 重新运行 |
| | `POST /api/tasks/{task_id}/cancel` | 取消任务 |
| | `GET/PUT /api/tasks/{task_id}/weights` | 指标权重配置 |
| 结果 | `GET /api/tasks/{task_id}/results` | 详细结果（逐样本） |
| | `GET /api/tasks/{task_id}/report` | 汇总报告 |
| | `GET /api/tasks/{task_id}/export/csv` | CSV 导出（含延迟/Token/输出） |
| | `GET /api/tasks/{task_id}/export/json` | JSON 导出（含逐样本元数据） |
| | `GET /api/tasks/{task_id}/report/markdown` | Markdown 报告导出 |
| 对比 | `POST /api/reports/compare` | A/B 统计对比（Bootstrap + t-test） |
| | `POST /api/reports/compare/markdown` | 对比报告 Markdown 导出 |
| 趋势 | `GET /api/reports/trend` | 评测趋势数据 |
| 指标 | `GET /api/metrics` | 指标列表（按模型类型过滤） |
| 数据集 | `GET /api/datasets` | 数据集列表 |
| | `GET /api/datasets/{name}/samples` | 数据预览（分页） |
| Prompt | `GET /api/judge-prompts` | 模板列表 |

## 设计要点

- **零配置部署**：SQLite 单文件数据库，无需 PostgreSQL/MySQL
- **模型参数自动填充**：创建模型配置时，系统根据 model_name 从 known_models.py 自动匹配并填充 parameters、context_window、developer 等 7 项固定参数，不支持手动输入以确保数据可靠性
- **插件化扩展**：指标和数据集通过 importlib 目录扫描自动注册
- **可复现评测**：固定随机种子、Bootstrap 可复现、版本标注的数据集
- **错误不中断**：失败任务保留完整 State，可从中断点恢复
- **Judge 隔离校验**：强制检测被测模型与 Judge 模型不能指向同一端点
- **统计分析内置**：无需外部工具即可完成 CI + 显著性检验 + 效应量
- **多格式导出**：CSV（逐样本 10 列）、JSON（含完整元数据）、Markdown（含模型参数与多指标分类）

## 详细文档

系统架构设计（含设计理由、数据模型、容错机制、采样策略等）：[docs/architecture.md](docs/architecture.md)
