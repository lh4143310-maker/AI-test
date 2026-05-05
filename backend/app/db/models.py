from sqlalchemy import Column, Integer, String, Text, ForeignKey, DateTime, JSON
from sqlalchemy.sql import func
from backend.app.db.database import Base


class ModelConfig(Base):
    __tablename__ = "model_configs"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    model_type = Column(String, nullable=False)  # chat/reason/code/embedding/multimodal
    purpose = Column(String, nullable=False, default="target")  # target/judge
    adapter_type = Column(String, nullable=False)  # openai_api/ollama/vllm/huggingface/sd_webui
    api_base = Column(String, nullable=True)
    api_key = Column(String, nullable=True)
    model_name = Column(String, nullable=True)
    extra_params = Column(Text, nullable=True)  # JSON
    model_info = Column(Text, nullable=True)    # JSON: 参数量、上下文窗口、开发商等固定参数
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class EvalTask(Base):
    __tablename__ = "eval_tasks"

    id = Column(Integer, primary_key=True, index=True)
    task_id = Column(String, unique=True, nullable=False, index=True)
    model_config_id = Column(Integer, ForeignKey("model_configs.id"), nullable=True)
    judge_model_config_id = Column(Integer, ForeignKey("model_configs.id"), nullable=True)
    dataset_name = Column(String, nullable=False)
    dataset_source = Column(String, nullable=False)
    dataset_version = Column(String, nullable=True)
    dataset_sample_config = Column(Text, nullable=True)  # JSON
    metric_plugins = Column(Text, nullable=True)  # JSON array
    judge_prompt_templates = Column(Text, nullable=True)  # JSON array
    enable_llm_analysis = Column(Integer, default=0)
    weight_config = Column(Text, nullable=True)  # JSON: 权重配置
    few_shot_config = Column(Text, nullable=True)  # JSON: Few-shot 配置
    status = Column(String, default="pending")  # pending/running/success/failed/cancelled
    progress = Column(Integer, default=0)
    error_message = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    completed_at = Column(DateTime(timezone=True), nullable=True)


class EvalResult(Base):
    __tablename__ = "eval_results"

    id = Column(Integer, primary_key=True, index=True)
    task_id = Column(String, ForeignKey("eval_tasks.task_id"), nullable=False, index=True)
    sample_id = Column(String, nullable=True)
    input = Column(Text, nullable=True)
    prediction = Column(Text, nullable=True)
    reference = Column(Text, nullable=True)
    parsed_result = Column(Text, nullable=True)  # JSON
    scores = Column(Text, nullable=True)  # JSON


class EvalReport(Base):
    __tablename__ = "eval_reports"

    id = Column(Integer, primary_key=True, index=True)
    task_id = Column(String, ForeignKey("eval_tasks.task_id"), unique=True, nullable=False)
    overall_scores = Column(Text, nullable=True)  # JSON
    analysis_text = Column(Text, nullable=True)
    csv_export_path = Column(String, nullable=True)
    generated_at = Column(DateTime(timezone=True), server_default=func.now())
