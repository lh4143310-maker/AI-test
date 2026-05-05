from typing import List, Dict, Any
from backend.app.metrics.base import BaseMetric
from backend.app.metrics import normalize_reference_answer


class F1ScoreMetric(BaseMetric):
    @property
    def metric_id(self) -> str:
        return "f1_score"

    @property
    def name(self) -> str:
        return "F1 分数"

    @property
    def description(self) -> str:
        return """精确率和召回率的调和平均数，综合衡量准确性和完整性。
公式：F1 = 2 × (P × R) / (P + R)
值域：[0, 1]，越接近 1 越好"""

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
            return {"precision": 0.0, "recall": 0.0, "f1": 0.0}

        tp = fp = fn = 0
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
            fn += len(answer_words - pred_words)

        precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1 = 2 * precision * recall / (precision + recall) if (precision + recall) > 0 else 0.0

        return {
            "precision": round(precision, 4),
            "recall": round(recall, 4),
            "f1": round(f1, 4),
        }
