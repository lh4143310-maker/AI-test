from typing import List, Dict, Any
from backend.app.metrics.base import BaseMetric


class TokenUsageMetric(BaseMetric):
    @property
    def metric_id(self) -> str:
        return "token_usage"

    @property
    def name(self) -> str:
        return "Token 使用量"

    @property
    def description(self) -> str:
        return """评测过程中消耗的总 Token 数量。
公式：TokenUsage = Σ(PromptTokens + CompletionTokens)
值域：[0, +∞)，越低成本越低"""

    @property
    def category(self) -> str:
        return "efficiency"

    @property
    def applicable_model_types(self) -> List[str]:
        return ["chat", "reason", "code", "embedding", "multimodal"]

    @property
    def applicable_to_all(self) -> bool:
        return True

    def compute(self, parsed_results: List[Dict[str, Any]]) -> Dict[str, float]:
        if not parsed_results:
            return {"prompt_tokens": 0.0, "completion_tokens": 0.0, "total_tokens": 0.0}

        prompt_tokens = 0
        completion_tokens = 0
        total_tokens = 0

        for item in parsed_results:
            metadata = item.get("metadata", {})
            prompt_tokens += metadata.get("prompt_tokens", 0)
            completion_tokens += metadata.get("completion_tokens", 0)
            total_tokens += metadata.get("total_tokens", 0)

        return {
            "prompt_tokens": float(prompt_tokens),
            "completion_tokens": float(completion_tokens),
            "total_tokens": float(total_tokens),
        }
