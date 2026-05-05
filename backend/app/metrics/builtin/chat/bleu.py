from typing import List, Dict, Any
from backend.app.metrics.base import BaseMetric
from sacrebleu import sentence_bleu


class BleuMetric(BaseMetric):
    @property
    def metric_id(self) -> str:
        return "bleu"

    @property
    def name(self) -> str:
        return "BLEU 评分"

    @property
    def description(self) -> str:
        return """基于修正 N-gram 精确度的机器翻译/文本生成质量指标。
公式：BLEU = BP × exp(Σ wₙ × log pₙ)
值域：[0, 1]，越接近 1 越好"""

    @property
    def category(self) -> str:
        return "similarity"

    @property
    def applicable_model_types(self) -> List[str]:
        return ["chat", "multimodal"]

    @property
    def applicable_to_all(self) -> bool:
        return True

    def compute(self, parsed_results: List[Dict[str, Any]]) -> Dict[str, float]:
        if not parsed_results:
            return {"bleu": 0.0}

        total = 0.0
        count = 0
        for item in parsed_results:
            pred = str(item.get("output", ""))
            ref = item.get("reference", {})
            ref_text = str(ref.get("answer", ref.get("label", ref.get("output", ref.get("text", ref.get("canonical_solution", ""))))))
            if not pred or not ref_text:
                continue
            score = sentence_bleu(pred, [ref_text])
            total += score.score / 100.0
            count += 1

        return {"bleu": round(total / count, 4) if count > 0 else 0.0}
