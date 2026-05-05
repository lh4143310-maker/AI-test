from typing import List, Dict, Any
from backend.app.metrics.base import BaseMetric
import numpy as np


class CosineSimilarityMetric(BaseMetric):
    @property
    def metric_id(self) -> str:
        return "cosine_similarity"

    @property
    def name(self) -> str:
        return "余弦相似度"

    @property
    def description(self) -> str:
        return """计算两个句子 Embedding 向量的余弦相似度，并求与人工标注的 Pearson 相关系数。
公式：CosSim = (A·B) / (||A|| × ||B||)
值域：[-1, 1]，越接近 1 越相似"""

    @property
    def category(self) -> str:
        return "semantic"

    @property
    def applicable_model_types(self) -> List[str]:
        return ["embedding"]

    @property
    def applicable_to_all(self) -> bool:
        return True

    def compute(self, parsed_results: List[Dict[str, Any]]) -> Dict[str, float]:
        if not parsed_results:
            return {"cosine_similarity": 0.0, "pearson_correlation": 0.0}

        similarities = []
        labels = []

        for item in parsed_results:
            metadata = item.get("metadata", {})
            emb1 = metadata.get("embedding")
            emb2 = metadata.get("embedding2")
            ref = item.get("reference", {})
            label = ref.get("label")

            # 优先使用 metadata 中的两个 embedding（Embedding 模型评测方式）
            if emb1 and emb2:
                try:
                    a = np.array(emb1, dtype=float)
                    b = np.array(emb2, dtype=float)
                    sim = np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-10)
                    similarities.append(float(sim))
                    if label is not None:
                        labels.append(float(label))
                except Exception:
                    continue
                continue

            # 回退：使用 pred embedding vs reference embedding（传统方式）
            pred_vec = metadata.get("embedding")
            ref_vec = ref.get("embedding")
            if pred_vec is not None and ref_vec is not None:
                try:
                    a = np.array(pred_vec, dtype=float)
                    b = np.array(ref_vec, dtype=float)
                    sim = np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-10)
                    similarities.append(float(sim))
                    if label is not None:
                        labels.append(float(label))
                except Exception:
                    continue

        avg_sim = sum(similarities) / len(similarities) if similarities else 0.0

        # 计算 Pearson 相关系数（模型计算的相似度 vs 人工标注的相似度）
        pearson = 0.0
        if len(similarities) == len(labels) and len(labels) > 1:
            try:
                x = np.array(similarities)
                y = np.array(labels)
                corr = np.corrcoef(x, y)[0, 1]
                pearson = float(corr) if not np.isnan(corr) else 0.0
            except Exception:
                pearson = 0.0

        return {
            "cosine_similarity": round(avg_sim, 4),
            "pearson_correlation": round(pearson, 4) if labels else 0.0,
        }
