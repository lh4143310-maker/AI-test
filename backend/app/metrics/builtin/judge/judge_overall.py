from typing import List, Dict, Any, Optional
from backend.app.metrics.base import BaseMetric
from backend.app.metrics.judge_utils import run_judge_metric


class JudgeOverallMetric(BaseMetric):
    """Judge 综合评分：从整体上评估模型回答的质量"""

    @property
    def metric_id(self) -> str:
        return "judge_overall"

    @property
    def name(self) -> str:
        return "Judge 综合评分"

    @property
    def description(self) -> str:
        return """由 Judge LLM 对回答进行整体质量综合评估。
评分：1-5 分制，5 分最佳
值域：[1, 5]"""

    @property
    def category(self) -> str:
        return "judge"

    @property
    def requires_judge(self) -> bool:
        return True

    @property
    def applicable_model_types(self) -> List[str]:
        return ["chat", "reason", "multimodal"]

    @property
    def applicable_to_all(self) -> bool:
        return True

    async def compute(self, parsed_results: List[Dict[str, Any]], judge_config: Optional[Dict[str, Any]] = None) -> Dict[str, float]:
        if not judge_config:
            return {"judge_overall": 0.0, "error": "Judge model not configured"}

        return await run_judge_metric(
            parsed_results,
            judge_config,
            dimension="综合质量",
            criteria="从整体上综合评估回答的质量，包括准确性、完整性、表达清晰度、对用户需求的满足程度等各个方面",
            template_id="chat_quality",
        )
