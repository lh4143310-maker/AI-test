from typing import List, Dict, Any, Set
from backend.app.metrics.base import BaseMetric


def _get_ngrams(tokens: List[str], n: int) -> Set[str]:
    """提取 n-gram 集合"""
    return set(" ".join(tokens[i:i + n]) for i in range(len(tokens) - n + 1))


class DistinctNMetric(BaseMetric):
    @property
    def metric_id(self) -> str:
        return "distinct_n"

    @property
    def name(self) -> str:
        return "词汇多样性"

    @property
    def description(self) -> str:
        return """衡量生成文本中不同 N-gram 的比例。
公式：Distinct-n = 不同 n-gram 数 / 总 n-gram 数
值域：[0, 1]，越高表示多样性越好"""

    @property
    def category(self) -> str:
        return "quality"

    @property
    def applicable_model_types(self) -> List[str]:
        return ["chat", "reason", "multimodal"]

    @property
    def applicable_to_all(self) -> bool:
        return True

    def compute(self, parsed_results: List[Dict[str, Any]]) -> Dict[str, float]:
        if not parsed_results:
            return {"distinct_1": 0.0, "distinct_2": 0.0}

        all_tokens: List[str] = []
        for item in parsed_results:
            pred = str(item.get("output", "")).strip()
            tokens = pred.split()
            all_tokens.extend(tokens)

        total = len(all_tokens)
        if total == 0:
            return {"distinct_1": 0.0, "distinct_2": 0.0}

        unigrams = set(all_tokens)
        distinct_1 = len(unigrams) / total

        if total < 2:
            return {"distinct_1": round(distinct_1, 4), "distinct_2": 0.0}

        bigrams = _get_ngrams(all_tokens, 2)
        distinct_2 = len(bigrams) / (total - 1)

        return {
            "distinct_1": round(distinct_1, 4),
            "distinct_2": round(distinct_2, 4),
        }
