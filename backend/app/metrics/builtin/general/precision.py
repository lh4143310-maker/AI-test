from typing import List, Dict, Any
from backend.app.metrics.base import BaseMetric
from backend.app.metrics import normalize_reference_answer


class PrecisionMetric(BaseMetric):
    """精确率：预测为正例中实际为正例的比例"""

    @property
    def metric_id(self) -> str:
        return "precision"

    @property
    def name(self) -> str:
        return "精确率"

    @property
    def description(self) -> str:
        return """预测为正例中实际为正例的比例。
公式：Precision = TP / (TP + FP)
值域：[0, 1]"""

    @property
    def category(self) -> str:
        return "correctness"

    @property
    def applicable_model_types(self) -> List[str]:
        return ["chat", "reason"]

    @property
    def applicable_to_all(self) -> bool:
        return True

    def compute(self, parsed_results: List[Dict[str, Any]]) -> Dict[str, float]:
        if not parsed_results:
            return {"precision": 0.0}

        tp = fp = 0
        for item in parsed_results:
            pred = str(item.get("extracted_answer") or item.get("output", "")).strip().lower()
            answer = normalize_reference_answer(item)

            if not pred and not answer:
                continue

            pred_words = set(pred.split())
            answer_words = set(answer.split())

            if not pred_words and not answer_words:
                continue

            common = pred_words & answer_words
            tp += len(common)
            fp += len(pred_words - answer_words)

        precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        return {"precision": round(precision, 4)}
