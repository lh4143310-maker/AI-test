from typing import List, Dict, Any, Optional
from backend.app.metrics.base import BaseMetric
from backend.app.metrics.judge_utils import run_judge_metric


class JudgeHelpfulnessMetric(BaseMetric):
    """Judge 有用性评分：评估模型回答是否对用户有实际帮助"""

    @property
    def metric_id(self) -> str:
        return "judge_helpfulness"

    @property
    def name(self) -> str:
        return "Judge 有用性"

    @property
    def description(self) -> str:
        return """由 Judge LLM 评估回答对用户的实际帮助程度。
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
            return {"judge_helpfulness": 0.0, "error": "Judge model not configured"}

        return await run_judge_metric(
            parsed_results,
            judge_config,
            dimension="有用性",
            criteria="回答是否直接解决了用户的问题，内容是否有实用价值，是否提供了可操作的建议或信息",
            template_id="chat_quality",
        )
