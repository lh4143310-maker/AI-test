from typing import List, Dict, Any
from backend.app.metrics.base import BaseMetric
from backend.app.metrics import normalize_reference_answer


class RecallMetric(BaseMetric):
    """召回率：实际为正例中被正确预测的比例"""

    @property
    def metric_id(self) -> str:
        return "recall"

    @property
    def name(self) -> str:
        return "召回率"

    @property
    def description(self) -> str:
        return """实际为正例中被正确预测的比例。
公式：Recall = TP / (TP + FN)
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
            return {"recall": 0.0}

        tp = fn = 0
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
            fn += len(answer_words - pred_words)

        recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        return {"recall": round(recall, 4)}
