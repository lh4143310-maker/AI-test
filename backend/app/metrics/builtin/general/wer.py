from typing import List, Dict, Any
from backend.app.metrics.base import BaseMetric


class WERMetric(BaseMetric):
    """Word Error Rate：词错误率"""

    @property
    def metric_id(self) -> str:
        return "wer"

    @property
    def name(self) -> str:
        return "词错误率"

    @property
    def description(self) -> str:
        return """词级错误率，衡量预测与参考文本的词差异。
公式：WER = (插入 + 删除 + 替换) / 参考词数
值域：[0, +∞)，越接近 0 越好"""

    @property
    def category(self) -> str:
        return "similarity"

    @property
    def applicable_model_types(self) -> List[str]:
        return ["chat", "reason", "multimodal"]

    @property
    def applicable_to_all(self) -> bool:
        return True

    def _levenshtein(self, a: List[str], b: List[str]) -> int:
        n, m = len(a), len(b)
        if n == 0:
            return m
        if m == 0:
            return n
        prev = list(range(m + 1))
        curr = [0] * (m + 1)
        for i in range(1, n + 1):
            curr[0] = i
            for j in range(1, m + 1):
                cost = 0 if a[i - 1] == b[j - 1] else 1
                curr[j] = min(curr[j - 1] + 1, prev[j] + 1, prev[j - 1] + cost)
            prev, curr = curr, prev
        return prev[m]

    def compute(self, parsed_results: List[Dict[str, Any]]) -> Dict[str, float]:
        if not parsed_results:
            return {"wer": 0.0}

        wers = []
        for item in parsed_results:
            pred = str(item.get("output", "")).strip()
            ref = item.get("reference", {})
            answer = str(ref.get("answer", ref.get("label", ref.get("output", "")))).strip()

            pred_words = pred.split()
            ref_words = answer.split()

            if not ref_words:
                continue

            dist = self._levenshtein(pred_words, ref_words)
            wers.append(dist / len(ref_words))

        if not wers:
            return {"wer": 0.0}

        return {"wer": round(sum(wers) / len(wers), 4)}
