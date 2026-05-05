from __future__ import annotations
import json
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field, field_validator, field_serializer
from datetime import datetime, timezone, timedelta

# 统一使用东八区时区（Asia/Shanghai）
TZ_SH = timezone(timedelta(hours=8))
TZ_UTC = timezone.utc


class ModelInfo(BaseModel):
    """模型固定参数（参数量、上下文窗口、开发商等）"""
    parameters: Optional[str] = None           # 参数量，如 "7B", "70B", "671B"
    context_window: Optional[str] = None       # 上下文窗口，如 "128K", "32K", "200K"
    developer: Optional[str] = None            # 开发商，如 "OpenAI", "Meta", "DeepSeek"
    release_date: Optional[str] = None         # 发布日期，如 "2024-01"
    architecture: Optional[str] = None         # 架构，如 "Transformer", "MoE"
    knowledge_cutoff: Optional[str] = None     # 知识截止日期，如 "2024-04"
    languages: Optional[str] = None            # 支持语言，如 "en, zh, ja"


class ModelConfigCreate(BaseModel):
    name: str
    model_type: str  # chat/reason/code/embedding/multimodal
    purpose: str = "target"  # target/judge
    adapter_type: str  # openai_api/ollama/vllm/huggingface/sd_webui
    api_base: Optional[str] = None
    api_key: Optional[str] = None
    model_name: Optional[str] = None
    extra_params: Optional[Dict[str, Any]] = None
    model_info: Optional[ModelInfo] = None


class ModelConfigResponse(ModelConfigCreate):
    id: int
    created_at: datetime

    @field_validator("extra_params", mode="before")
    @classmethod
    def parse_extra_params(cls, v):
        if isinstance(v, str):
            return json.loads(v) if v else None
        return v

    @field_validator("model_info", mode="before")
    @classmethod
    def parse_model_info(cls, v):
        if isinstance(v, str):
            return json.loads(v) if v else None
        return v

    @field_serializer("created_at")
    def serialize_created_at(self, value: datetime) -> str:
        if value.tzinfo is None:
            # SQLite func.now() 返回 UTC 时间，先标记为 UTC 再转东八区
            value = value.replace(tzinfo=TZ_UTC).astimezone(TZ_SH)
        return value.isoformat()

    class Config:
        from_attributes = True


class DatasetSampleConfig(BaseModel):
    sample_strategy: str = "all"  # all/random/stratified
    sample_size: Optional[int] = None
    seed: int = 42


class DatasetConfig(BaseModel):
    name: str
    subset: Optional[str] = None
    split: str = "test"
    sample_config: DatasetSampleConfig = Field(default_factory=DatasetSampleConfig)


class EvalTaskCreate(BaseModel):
    model_config_id: int
    judge_model_config_id: Optional[int] = None
    dataset_config: DatasetConfig
    metric_plugins: List[str]
    judge_prompt_templates: Optional[List[str]] = None
    few_shot_config: Optional[FewShotConfig] = None
    enable_llm_analysis: bool = False


class EvalTaskResponse(BaseModel):
    id: int
    task_id: str
    model_config_id: int
    judge_model_config_id: Optional[int]
    dataset_name: str
    dataset_source: str
    dataset_version: Optional[str]
    metric_plugins: Optional[str]
    judge_prompt_templates: Optional[str]
    enable_llm_analysis: int
    status: str
    progress: int
    error_message: Optional[str]
    created_at: Optional[datetime]
    completed_at: Optional[datetime]
    model_info: Optional[ModelInfo] = None

    @field_validator("model_info", mode="before")
    @classmethod
    def parse_model_info(cls, v):
        if isinstance(v, str):
            return json.loads(v) if v else None
        return v

    @field_serializer("created_at", "completed_at")
    def serialize_dt(self, value: Optional[datetime]) -> Optional[str]:
        if value is None:
            return None
        if value.tzinfo is None:
            value = value.replace(tzinfo=TZ_UTC).astimezone(TZ_SH)
        return value.isoformat()

    class Config:
        from_attributes = True


class EvalResultResponse(BaseModel):
    id: int
    task_id: str
    sample_id: Optional[str]
    input: Optional[str]
    prediction: Optional[str]
    reference: Optional[str]
    parsed_result: Optional[str]
    scores: Optional[str]

    class Config:
        from_attributes = True


class ScoreDetail(BaseModel):
    """单个指标的评分详情（含置信区间）"""
    name: str
    value: float
    ci_lower: Optional[float] = None
    ci_upper: Optional[float] = None
    normalized: Optional[float] = None
    category: Optional[str] = None


class EvalReportResponse(BaseModel):
    id: int
    task_id: str
    overall_scores: Optional[str]
    score_details: Optional[List[ScoreDetail]] = None
    analysis_text: Optional[str]
    csv_export_path: Optional[str]
    generated_at: Optional[datetime]
    model_info: Optional[ModelInfo] = None
    # 聚合分数（从前端 ReportBoard 的 6 张卡片需求派生）
    quality_score: Optional[float] = None       # 品质得分：准确性/完整性/有用性维度聚合（0-100）
    efficiency_score: Optional[float] = None     # 效率得分：延迟/Token/成本维度聚合（0-100）
    inter_rater_reliability: Optional[float] = None  # Judge 可靠性：基于 CI 宽度的评分一致性（0-1）
    latency_ms: Optional[float] = None           # 平均延迟（毫秒）
    total_tokens: Optional[int] = None           # Token 总消耗
    total_cost_estimate: Optional[float] = None  # 估算成本（美元）

    @field_validator("model_info", mode="before")
    @classmethod
    def parse_model_info(cls, v):
        if isinstance(v, str):
            return json.loads(v) if v else None
        return v

    @field_serializer("generated_at")
    def serialize_generated_at(self, value: Optional[datetime]) -> Optional[str]:
        if value is None:
            return None
        if value.tzinfo is None:
            value = value.replace(tzinfo=TZ_UTC).astimezone(TZ_SH)
        return value.isoformat()

    class Config:
        from_attributes = True


class MetricInfo(BaseModel):
    metric_id: str
    name: str
    category: str = "general"
    applicable_model_types: List[str]
    applicable_to_all: bool = False
    requires_judge: bool = False
    description: Optional[str] = None
    applicable: bool = True


class DatasetInfo(BaseModel):
    name: str
    source: str
    subset: Optional[str] = None
    version: Optional[str]
    license: Optional[str]
    model_types: List[str]
    splits: List[str]
    description: Optional[str] = None
    applicable: bool = True
    requires_subset: bool = False


class JudgePromptTemplate(BaseModel):
    id: str
    name: str
    description: Optional[str] = None
    version: int = 1
    applicable_model_types: List[str]
    requires_judge: bool
    system_prompt: str
    user_prompt_template: str
    score_schema: Dict[str, Any]
    variables: Optional[List[str]] = None


class JudgePromptVersion(BaseModel):
    version: int
    name: str
    system_prompt: str
    user_prompt_template: str
    score_schema: Dict[str, Any]
    created_at: Optional[str] = None


class JudgePromptDetail(BaseModel):
    id: str
    name: str
    description: Optional[str] = None
    applicable_model_types: List[str]
    requires_judge: bool
    current_version: int = 1
    versions: List[JudgePromptVersion]


class MetricWeight(BaseModel):
    metric_id: str
    weight: float = Field(default=1.0, ge=0.0, le=10.0)


class WeightConfig(BaseModel):
    weights: List[MetricWeight] = []
    normalize_method: str = "minmax"


class CompareRequest(BaseModel):
    task_ids: List[str]
    weight_config: Optional[WeightConfig] = None


class FewShotExample(BaseModel):
    """Few-shot 示例：一个 user-assistant 对"""
    user: str = Field(..., description="用户输入/问题")
    assistant: str = Field(..., description="期望的模型输出")


class FewShotConfig(BaseModel):
    """Few-shot 提示配置"""
    enabled: bool = True
    examples: List[FewShotExample] = Field(default_factory=list, description="Few-shot 示例列表")
    strategy: str = Field(default="prepend", description="注入策略：prepend（前置所有示例）/alternating（交替插入）")
