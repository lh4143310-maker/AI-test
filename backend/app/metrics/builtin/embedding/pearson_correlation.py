"""
Pearson 线性相关系数指标

衡量模型预测的相似度与人工标注的线性相关程度。
与 Spearman 不同，Pearson 检测的是线性关系而非排序一致性。
公式：r = Σ((x-μx)(y-μy)) / √(Σ(x-μx)² × Σ(y-μy)²)
值域：[-1, 1]，越接近 1 线性相关越强

适用场景：STS-B 语义相似度评测（标注分数为连续值时，Pearson 是标准指标）。
"""
from typing import List, Dict, Any
from backend.app.metrics.base import BaseMetric
import numpy as np
from scipy.stats import pearsonr


class PearsonCorrelationMetric(BaseMetric):
    """Pearson 线性相关系数：衡量预测相似度与标注的线性相关"""

    @property
    def metric_id(self) -> str:
        return "pearson_correlation"

    @property
    def name(self) -> str:
        return "Pearson 线性相关"

    @property
    def description(self) -> str:
        return """Pearson 线性相关系数，衡量模型预测相似度与人工标注的线性相关程度。
值域：[-1, 1]，越接近 1 线性相关越强
适用：STS-B 等 Embedding 评测（标注为连续值时）"""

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
            return {"pearson_r": 0.0, "error": "No data"}

        predictions = []
        labels = []

        for item in parsed_results:
            metadata = item.get("metadata", {})
            ref = item.get("reference", {})

            # 获取模型预测的相似度
            pred_sim = metadata.get("similarity")
            if pred_sim is None:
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
            return {"pearson_r": 0.0, "n_pairs": len(predictions)}

        r, p_value = pearsonr(predictions, labels)
        if np.isnan(r):
            r = 0.0

        return {
            "pearson_r": round(float(r), 4),
            "p_value": round(float(p_value), 6),
            "n_pairs": len(predictions),
            "significant_005": p_value < 0.05,
        }
