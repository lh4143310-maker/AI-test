"""
Spearman 秩相关系数指标

衡量模型预测的相似度排序与人工标注排序的一致性。
公式：ρ = 1 - (6 × Σd²) / (n × (n² - 1))  （无秩次相同时的简化公式）
实际使用 scipy.stats.spearmanr 计算精确值。
值域：[-1, 1]，越接近 1 排序一致性越强

适用场景：STS-B 语义相似度评测、MNLI 蕴含关系评测等需要衡量排序一致性的任务。
"""
from typing import List, Dict, Any
from backend.app.metrics.base import BaseMetric
import numpy as np
from scipy.stats import spearmanr


class SpearmanCorrelationMetric(BaseMetric):
    """Spearman 秩相关系数：衡量预测排序与标注排序的一致性"""

    @property
    def metric_id(self) -> str:
        return "spearman_correlation"

    @property
    def name(self) -> str:
        return "Spearman 秩相关"

    @property
    def description(self) -> str:
        return """Spearman 秩相关系数，衡量模型预测的相似度排序与人工标注排序的一致性。
值域：[-1, 1]，越接近 1 排序一致性越强
适用：STS-B / MNLI 等 Embedding 评测"""

    @property
    def category(self) -> str:
        return "semantic"

    @property
    def applicable_model_types(self) -> List[str]:
        return ["embedding"]

    @property
    def applicable_to_all(self) -> bool:
        return True

    def compute(self, parsed_results: List[Dict[str, Any]], _judge_config=None) -> Dict[str, float]:
        if not parsed_results:
            return {"spearman_rho": 0.0, "error": "No data"}

        predictions = []
        labels = []

        for item in parsed_results:
            metadata = item.get("metadata", {})
            ref = item.get("reference", {})

            # 获取模型预测的相似度分数
            # 1. 直接从 metadata 获取（cosine_similarity 等）
            pred_sim = metadata.get("similarity")
            if pred_sim is None:
                # 2. 从两个 embedding 计算余弦相似度
                emb1 = metadata.get("embedding")
                emb2 = metadata.get("embedding2")
                if emb1 is not None and emb2 is not None:
                    try:
                        a = np.array(emb1, dtype=float)
                        b = np.array(emb2, dtype=float)
                        pred_sim = float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-10))
                    except Exception:
                        continue
                else:
                    continue

            # 获取人工标注分数
            label = ref.get("label", ref.get("score", ref.get("similarity_score")))
            if label is None:
                continue

            try:
                predictions.append(float(pred_sim))
                labels.append(float(label))
            except (ValueError, TypeError):
                continue

        if len(predictions) < 2:
            return {"spearman_rho": 0.0, "n_pairs": len(predictions)}

        rho, p_value = spearmanr(predictions, labels)
        if np.isnan(rho):
            rho = 0.0

        return {
            "spearman_rho": round(float(rho), 4),
            "p_value": round(float(p_value), 6),
            "n_pairs": len(predictions),
            "significant_005": p_value < 0.05,
        }
