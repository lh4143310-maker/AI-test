from typing import List, Dict, Any, Set
from backend.app.metrics.base import BaseMetric


class JaccardSimilarityMetric(BaseMetric):
    """Jaccard 相似度：基于词集合的交集与并集之比"""

    @property
    def metric_id(self) -> str:
        return "jaccard_similarity"

    @property
    def name(self) -> str:
        return "Jaccard 相似度"

    @property
    def description(self) -> str:
        return """基于词集合的交集与并集之比。
公式：Jaccard = |A ∩ B| / |A ∪ B|
值域：[0, 1]，越接近 1 越相似"""

    @property
    def category(self) -> str:
        return "similarity"

    @property
    def applicable_model_types(self) -> List[str]:
        return ["chat", "reason", "multimodal"]

    @property
    def applicable_to_all(self) -> bool:
        return True

    def compute(self, parsed_results: List[Dict[str, Any]]) -> Dict[str, float]:
        if not parsed_results:
            return {"jaccard": 0.0}

        scores = []
        for item in parsed_results:
            pred = str(item.get("output", "")).strip().lower()
            ref = item.get("reference", {})
            answer = str(ref.get("answer", ref.get("label", ref.get("output", "")))).strip().lower()

            pred_set: Set[str] = set(pred.split())
            answer_set: Set[str] = set(answer.split())

            if not pred_set and not answer_set:
                scores.append(1.0)
                continue

            intersection = len(pred_set & answer_set)
            union = len(pred_set | answer_set)
            scores.append(intersection / union if union > 0 else 0.0)

        return {"jaccard": round(sum(scores) / len(scores), 4)}
