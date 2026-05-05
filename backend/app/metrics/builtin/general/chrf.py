from typing import List, Dict, Any, Set
from backend.app.metrics.base import BaseMetric


def _get_char_ngrams(text: str, n: int) -> Set[str]:
    """提取字符级 n-gram"""
    return set(text[i:i + n] for i in range(len(text) - n + 1))


class ChrFMetric(BaseMetric):
    """chrF：字符级 F-score，对中文友好，无需分词"""

    @property
    def metric_id(self) -> str:
        return "chrf"

    @property
    def name(self) -> str:
        return "chrF 评分"

    @property
    def description(self) -> str:
        return """字符级 N-gram F-score（n=1~6），对中文等无空格语言友好。
公式：chrF = (1+β²) × (chrP × chrR) / (β²×chrP + chrR)
值域：[0, 1]"""

    @property
    def category(self) -> str:
        return "similarity"

    @property
    def applicable_model_types(self) -> List[str]:
        return ["chat", "reason", "multimodal"]

    @property
    def applicable_to_all(self) -> bool:
        return True

    def _compute_chrf(self, pred: str, ref: str, max_n: int = 6, beta: float = 3.0) -> float:
        if not pred and not ref:
            return 1.0
        if not pred or not ref:
            return 0.0

        total_precision = 0.0
        total_recall = 0.0
        valid_n = 0

        for n in range(1, max_n + 1):
            pred_ngrams = _get_char_ngrams(pred, n)
            ref_ngrams = _get_char_ngrams(ref, n)

            if not pred_ngrams and not ref_ngrams:
                continue

            common = len(pred_ngrams & ref_ngrams)
            if pred_ngrams:
                total_precision += common / len(pred_ngrams)
            if ref_ngrams:
                total_recall += common / len(ref_ngrams)
            valid_n += 1

        if valid_n == 0:
            return 0.0

        avg_precision = total_precision / valid_n
        avg_recall = total_recall / valid_n

        if avg_precision + avg_recall == 0:
            return 0.0

        # F_beta 分数，beta=3 更重视 recall
        return (1 + beta ** 2) * avg_precision * avg_recall / (beta ** 2 * avg_precision + avg_recall)

    def compute(self, parsed_results: List[Dict[str, Any]]) -> Dict[str, float]:
        if not parsed_results:
            return {"chrf": 0.0}

        scores = []
        for item in parsed_results:
            pred = str(item.get("output", "")).strip().lower()
            ref = item.get("reference", {})
            answer = str(ref.get("answer", ref.get("label", ref.get("output", "")))).strip().lower()
            scores.append(self._compute_chrf(pred, answer))

        return {"chrf": round(sum(scores) / len(scores), 4)}
