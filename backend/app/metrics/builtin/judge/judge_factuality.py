from typing import List, Dict, Any, Optional
from backend.app.metrics.base import BaseMetric
from backend.app.metrics.judge_utils import run_judge_metric


class JudgeFactualityMetric(BaseMetric):
    """Judge 事实准确性评分：评估模型回答中的事实是否正确"""

    @property
    def metric_id(self) -> str:
        return "judge_factuality"

    @property
    def name(self) -> str:
        return "Judge 事实准确性"

    @property
    def description(self) -> str:
        return """由 Judge LLM 评估回答中事实陈述的准确性（参考参考答案）。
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
        return ["chat", "reason"]

    @property
    def applicable_to_all(self) -> bool:
        return True

    async def compute(self, parsed_results: List[Dict[str, Any]], judge_config: Optional[Dict[str, Any]] = None) -> Dict[str, float]:
        if not judge_config:
            return {"judge_factuality": 0.0, "error": "Judge model not configured"}

        return await run_judge_metric(
            parsed_results,
            judge_config,
            dimension="事实准确性",
            criteria="回答中的事实陈述是否准确无误，是否与已知知识和参考答案一致，是否存在幻觉或错误信息",
            template_id="factuality",
        )
