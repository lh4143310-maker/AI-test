"""
指标分数归一化共享模块

将不同量纲的指标分数归一化到 [0, 100] 区间，供 results.py 和 nodes.py 共用。

指标分类：
- 越高越好的 [0,1] 指标：accuracy, f1, bleu, rouge, meteor, exact_match, etc.
- 越高越好的 [-1,1] 指标：cosine_similarity, spearman_rho, pearson_r
- 越低越好的 [0,1] 指标：self_bleu, contradiction_rate, ece, repetition, wer, cer, etc.
- Judge 1-5 分制：judge_* 前缀
- 效率指标（不做归一化）：latency, token, cost
"""
from typing import Optional


# 越低越好的指标关键词（值域 [0, 1]，反转后 ×100）
LOWER_IS_BETTER_KEYS = {
    "edit_distance", "cer", "wer", "repetition", "mse",
    "self_bleu", "contradiction_rate", "ece",
}

# 值域 [-1, 1] 越高越好的指标关键词（映射到 [0, 100]）
BIPOLAR_KEYS = {
    "cosine_similarity", "spearman_rho", "pearson_r",
    "pearson_correlation",
}


def normalize_score(name: str, value: float) -> Optional[float]:
    """将不同量纲的指标分数归一化到 [0, 100] 区间

    Args:
        name: 指标键名（如 "accuracy", "self_bleu", "spearman_rho"）
        value: 原始分数

    Returns:
        归一化后的 [0, 100] 分数，或 None（效率指标不做归一化）
    """
    # 效率指标不做归一化
    if "latency" in name or "token" in name or "cost" in name:
        return None

    # Judge 1-5 分制
    if name.startswith("judge_"):
        return ((value - 1) / 4) * 100

    # 越低越好的 [0, 1] 指标 → 反转
    if any(k in name for k in LOWER_IS_BETTER_KEYS):
        return max(0, (1 - value) * 100)

    # 值域 [-1, 1] 的双极性指标 → 线性映射到 [0, 100]
    if any(k in name for k in BIPOLAR_KEYS):
        return ((value + 1) / 2) * 100

    # length_ratio：越接近 1 越好
    if "length_ratio" in name:
        return max(0, (1 - abs(1 - value)) * 100)

    # 默认：值域 [0, 1] 越高越好
    return max(0, min(1, value)) * 100
