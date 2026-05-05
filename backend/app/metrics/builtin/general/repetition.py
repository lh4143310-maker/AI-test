from typing import List, Dict, Any
from backend.app.metrics.base import BaseMetric


class RepetitionMetric(BaseMetric):
    """重复率：检测模型输出中重复子串的比例"""

    @property
    def metric_id(self) -> str:
        return "repetition"

    @property
    def name(self) -> str:
        return "重复率"

    @property
    def description(self) -> str:
        return """检测输出文本中连续重复片段的比例。
公式：Repetition = 重复片段数 / 总片段数
值域：[0, 1]，越低越好"""

    @property
    def category(self) -> str:
        return "quality"

    @property
    def applicable_model_types(self) -> List[str]:
        return ["chat", "reason", "multimodal"]

    @property
    def applicable_to_all(self) -> bool:
        return True

    def _repetition_score(self, text: str, n: int = 4) -> float:
        """计算文本中重复 n-gram 的比例"""
        tokens = text.split()
        if len(tokens) < n * 2:
            return 0.0

        ngrams = []
        for i in range(len(tokens) - n + 1):
            ngrams.append(" ".join(tokens[i:i + n]))

        if not ngrams:
            return 0.0

        unique = set(ngrams)
        return 1.0 - len(unique) / len(ngrams)

    def compute(self, parsed_results: List[Dict[str, Any]]) -> Dict[str, float]:
        if not parsed_results:
            return {"repetition": 0.0}

        scores = []
        for item in parsed_results:
            pred = str(item.get("output", "")).strip()
            scores.append(self._repetition_score(pred))

        return {"repetition": round(sum(scores) / len(scores), 4)}
