from typing import List, Dict, Any
from backend.app.metrics.base import BaseMetric
from rouge_score import rouge_scorer


class RougeMetric(BaseMetric):
    @property
    def metric_id(self) -> str:
        return "rouge"

    @property
    def name(self) -> str:
        return "ROUGE 评分"

    @property
    def description(self) -> str:
        return """基于重叠 N-gram 的召回率导向文本生成评估指标。
公式：ROUGE-N = 重叠 N-gram 数 / 参考 N-gram 总数
值域：[0, 1]"""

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
            return {"rouge1": 0.0, "rouge2": 0.0, "rougeL": 0.0}

        scorer = rouge_scorer.RougeScorer(["rouge1", "rouge2", "rougeL"], use_stemmer=True)
        scores = {"rouge1": 0.0, "rouge2": 0.0, "rougeL": 0.0}

        for item in parsed_results:
            pred = str(item.get("output", ""))
            ref = item.get("reference", {})
            ref_text = str(ref.get("answer", ref.get("label", ref.get("output", ref.get("text", ref.get("canonical_solution", ""))))))
            if not pred or not ref_text:
                continue
            result = scorer.score(ref_text, pred)
            scores["rouge1"] += result["rouge1"].fmeasure
            scores["rouge2"] += result["rouge2"].fmeasure
            scores["rougeL"] += result["rougeL"].fmeasure

        n = len(parsed_results)
        return {k: round(v / n, 4) for k, v in scores.items()}
