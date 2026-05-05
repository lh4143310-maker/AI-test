from typing import List, Dict, Any
from backend.app.metrics.base import BaseMetric


def _levenshtein(a: str, b: str) -> int:
    """计算两个字符串的编辑距离"""
    n, m = len(a), len(b)
    if n == 0:
        return m
    if m == 0:
        return n

    # 使用滚动数组优化空间
    prev = list(range(m + 1))
    curr = [0] * (m + 1)

    for i in range(1, n + 1):
        curr[0] = i
        for j in range(1, m + 1):
            cost = 0 if a[i - 1] == b[j - 1] else 1
            curr[j] = min(curr[j - 1] + 1, prev[j] + 1, prev[j - 1] + cost)
        prev, curr = curr, prev

    return prev[m]


class EditDistanceMetric(BaseMetric):
    @property
    def metric_id(self) -> str:
        return "edit_distance"

    @property
    def name(self) -> str:
        return "编辑距离"

    @property
    def description(self) -> str:
        return """预测与参考文本的归一化编辑距离。
公式：NED = Levenshtein距离 / max(预测长度, 参考长度)
值域：[0, 1]，0 表示完全相同"""

    @property
    def category(self) -> str:
        return "similarity"

    @property
    def applicable_model_types(self) -> List[str]:
        return ["chat", "reason", "code", "multimodal"]

    @property
    def applicable_to_all(self) -> bool:
        return True

    def compute(self, parsed_results: List[Dict[str, Any]]) -> Dict[str, float]:
        if not parsed_results:
            return {"edit_distance": 0.0}

        distances = []
        for item in parsed_results:
            pred = str(item.get("output", "")).strip()
            ref = item.get("reference", {})
            answer = str(ref.get("answer", ref.get("label", ref.get("output", "")))).strip()

            if not pred and not answer:
                continue

            dist = _levenshtein(pred, answer)
            max_len = max(len(pred), len(answer), 1)
            distances.append(dist / max_len)

        if not distances:
            return {"edit_distance": 0.0}

        return {"edit_distance": round(sum(distances) / len(distances), 4)}
