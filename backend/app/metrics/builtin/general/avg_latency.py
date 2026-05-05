from typing import List, Dict, Any
from backend.app.metrics.base import BaseMetric


class AvgLatencyMetric(BaseMetric):
    @property
    def metric_id(self) -> str:
        return "avg_latency"

    @property
    def name(self) -> str:
        return "平均响应时长"

    @property
    def description(self) -> str:
        return """模型 API 的平均响应耗时。
公式：Latency = Σ(响应时间) / 样本数
单位：秒，越低越好"""

    @property
    def category(self) -> str:
        return "efficiency"

    @property
    def applicable_model_types(self) -> List[str]:
        return ["chat", "reason", "code", "embedding", "multimodal"]

    @property
    def applicable_to_all(self) -> bool:
        return True

    def compute(self, parsed_results: List[Dict[str, Any]]) -> Dict[str, float]:
        if not parsed_results:
            return {"avg_latency": 0.0}

        latencies = []
        for item in parsed_results:
            metadata = item.get("metadata", {})
            lat = metadata.get("latency")
            if lat is not None:
                latencies.append(float(lat))

        if not latencies:
            return {"avg_latency": 0.0}

        return {"avg_latency": round(sum(latencies) / len(latencies), 3)}
