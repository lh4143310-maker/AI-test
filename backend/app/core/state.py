from typing import TypedDict, List, Dict, Any, Optional


class HarnessState(TypedDict):
    # 配置
    task_id: str
    model_config: Dict[str, Any]       # 被测模型
    judge_model_config: Optional[Dict[str, Any]]  # Judge 模型
    dataset_config: Dict[str, Any]     # 数据集配置
    metric_plugins: List[str]          # 启用的指标插件 ID
    judge_prompt_templates: Optional[List[str]]   # Judge prompt 模板 ID
    few_shot_config: Optional[Dict[str, Any]]     # Few-shot 配置
    enable_llm_analysis: bool          # 是否生成 LLM 分析报告

    # 执行过程
    dataset: List[Dict[str, Any]]      # 加载后的数据样本
    predictions: List[Dict[str, Any]]  # 模型输出结果
    parsed_results: List[Dict[str, Any]]  # 解析后的结构化结果
    scores: Dict[str, Any]             # 各指标评分
    per_sample_scores: Optional[List[Dict[str, Any]]]  # 逐样本分数
    analysis_text: Optional[str]       # LLM 生成的定性分析文本

    # 状态
    current_node: str
    error_message: Optional[str]
    confidence_intervals: Optional[Dict[str, Any]]  # Bootstrap CI 结果，由 node_gen_report 产出
