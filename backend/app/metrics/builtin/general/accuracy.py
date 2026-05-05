from typing import List, Dict, Any
from backend.app.metrics.base import BaseMetric
from backend.app.metrics import normalize_reference_answer


class AccuracyMetric(BaseMetric):
    @property
    def metric_id(self) -> str:
        return "accuracy"

    @property
    def name(self) -> str:
        return "准确率"

    @property
    def description(self) -> str:
        return """分类/问答任务中预测答案与参考答案完全匹配的样本比例。
公式：Accuracy = 正确预测数 / 总样本数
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
            return {"accuracy": 0.0}

        correct = 0
        for item in parsed_results:
            pred = str(item.get("extracted_answer") or item.get("output", "")).strip().lower()
            answer = normalize_reference_answer(item)
            if pred == answer:
                correct += 1

        return {"accuracy": round(correct / len(parsed_results), 4)}
