from typing import List, Dict, Any
from backend.app.metrics.base import BaseMetric
from backend.app.metrics import normalize_reference_answer


class ExactMatchMetric(BaseMetric):
    @property
    def metric_id(self) -> str:
        return "exact_match"

    @property
    def name(self) -> str:
        return "精确匹配"

    @property
    def description(self) -> str:
        return """严格区分大小写和空格的精确匹配率。
公式：EM = 完全匹配样本数 / 总样本数
值域：[0, 1]"""

    @property
    def category(self) -> str:
        return "correctness"

    @property
    def applicable_model_types(self) -> List[str]:
        return ["chat", "reason", "code"]

    @property
    def applicable_to_all(self) -> bool:
        return True

    def compute(self, parsed_results: List[Dict[str, Any]]) -> Dict[str, float]:
        if not parsed_results:
            return {"exact_match": 0.0}

        correct = 0
        for item in parsed_results:
            pred = str(item.get("extracted_answer") or item.get("output", "")).strip()
            answer = normalize_reference_answer(item)
            if pred == answer:
                correct += 1

        return {"exact_match": round(correct / len(parsed_results), 4)}
