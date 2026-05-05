from typing import List, Dict, Any
from backend.app.metrics.base import BaseMetric


class LengthRatioMetric(BaseMetric):
    @property
    def metric_id(self) -> str:
        return "length_ratio"

    @property
    def name(self) -> str:
        return "长度比率"

    @property
    def description(self) -> str:
        return """预测文本长度与参考文本长度的平均比率。
公式：LR = 平均(预测长度 / 参考长度)
值域：(0, +∞)，接近 1 表示长度匹配"""

    @property
    def category(self) -> str:
        return "quality"

    @property
    def applicable_model_types(self) -> List[str]:
        return ["chat", "reason", "code", "multimodal"]

    @property
    def applicable_to_all(self) -> bool:
        return True

    def compute(self, parsed_results: List[Dict[str, Any]]) -> Dict[str, float]:
        if not parsed_results:
            return {"length_ratio": 0.0}

        ratios = []
        for item in parsed_results:
            pred = str(item.get("output", "")).strip()
            ref = item.get("reference", {})
            answer = str(ref.get("answer", ref.get("label", ref.get("output", "")))).strip()

            pred_len = len(pred)
            ref_len = len(answer)
            if ref_len > 0:
                ratios.append(pred_len / ref_len)
            elif pred_len > 0:
                ratios.append(float("inf"))

        if not ratios:
            return {"length_ratio": 0.0}

        # 过滤掉 inf
        finite_ratios = [r for r in ratios if r != float("inf")]
        if not finite_ratios:
            return {"length_ratio": 999.0}

        return {"length_ratio": round(sum(finite_ratios) / len(finite_ratios), 4)}
