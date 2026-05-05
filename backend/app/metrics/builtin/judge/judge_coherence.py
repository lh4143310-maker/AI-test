from typing import List, Dict, Any, Optional
from backend.app.metrics.base import BaseMetric
from backend.app.metrics.judge_utils import run_judge_metric


class JudgeCoherenceMetric(BaseMetric):
    """Judge 连贯性评分：评估模型回答是否逻辑通顺、前后一致"""

    @property
    def metric_id(self) -> str:
        return "judge_coherence"

    @property
    def name(self) -> str:
        return "Judge 连贯性"

    @property
    def description(self) -> str:
        return """由 Judge LLM 评估回答的逻辑连贯性和前后一致性。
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
            return {"judge_coherence": 0.0, "error": "Judge model not configured"}

        return await run_judge_metric(
            parsed_results,
            judge_config,
            dimension="连贯性",
            criteria="回答是否逻辑通顺、结构清晰、前后一致，没有自相矛盾或跳跃性表述",
            template_id="chat_quality",
        )
