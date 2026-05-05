"""
统计分析工具模块
- Bootstrap 置信区间
- Welch's t-test 显著性检验
- 效应量 (Cohen's d)
"""
import random
import math
from typing import List, Dict, Any, Tuple, Optional


def bootstrap_ci(
    values: List[float],
    n_bootstrap: int = 1000,
    alpha: float = 0.05,
    seed: int = 42,
) -> Tuple[float, float]:
    """Bootstrap 法计算置信区间

    Args:
        values: 样本值列表
        n_bootstrap: Bootstrap 重采样次数
        alpha: 显著性水平（默认 0.05 对应 95% CI）
        seed: 随机种子（保证可复现性）

    Returns:
        (ci_lower, ci_upper) 置信区间下界和上界
    """
    if len(values) < 5:
        m = sum(values) / len(values) if values else 0.0
        return m, m

    rng = random.Random(seed)
    n = len(values)
    means = []
    for _ in range(n_bootstrap):
        sample = [rng.choice(values) for _ in range(n)]
        means.append(sum(sample) / n)

    means.sort()
    lower_idx = int(len(means) * alpha / 2)
    upper_idx = int(len(means) * (1 - alpha / 2))
    return means[lower_idx], means[upper_idx]


def welch_t_test(
    group_a: List[float],
    group_b: List[float],
) -> Dict[str, Any]:
    """Welch's t-test（不假设等方差的两样本 t 检验）

    Args:
        group_a: A 组样本值
        group_b: B 组样本值

    Returns:
        {
            "t_statistic": float,    # t 统计量
            "p_value": float,        # 近似 p 值
            "significant_005": bool, # 是否在 α=0.05 水平显著
            "significant_001": bool, # 是否在 α=0.01 水平显著
            "cohen_d": float,        # Cohen's d 效应量
            "mean_a": float,
            "mean_b": float,
            "diff": float,           # mean_a - mean_b
        }
    """
    n_a = len(group_a)
    n_b = len(group_b)

    if n_a < 2 or n_b < 2:
        return {"error": "Each group needs at least 2 samples"}

    mean_a = sum(group_a) / n_a
    mean_b = sum(group_b) / n_b
    diff = mean_a - mean_b

    # 方差
    var_a = sum((x - mean_a) ** 2 for x in group_a) / (n_a - 1)
    var_b = sum((x - mean_b) ** 2 for x in group_b) / (n_b - 1)

    # Welch's t
    se = math.sqrt(var_a / n_a + var_b / n_b)
    if se == 0:
        return {
            "t_statistic": 0.0,
            "p_value": 1.0,
            "significant_005": False,
            "significant_001": False,
            "cohen_d": 0.0,
            "mean_a": round(mean_a, 4),
            "mean_b": round(mean_b, 4),
            "diff": 0.0,
        }

    t_stat = diff / se

    # Welch-Satterthwaite 自由度
    numerator = (var_a / n_a + var_b / n_b) ** 2
    denominator = (var_a / n_a) ** 2 / (n_a - 1) + (var_b / n_b) ** 2 / (n_b - 1)
    df = numerator / denominator if denominator > 0 else 1.0

    # 近似 p 值（使用正态近似，大样本下 t 分布趋近正态）
    p_value = _approx_p_value(abs(t_stat), df)

    # Cohen's d
    pooled_std = math.sqrt((var_a * (n_a - 1) + var_b * (n_b - 1)) / (n_a + n_b - 2)) if (n_a + n_b) > 2 else 1.0
    cohen_d = diff / pooled_std if pooled_std > 0 else 0.0

    return {
        "t_statistic": round(t_stat, 4),
        "p_value": round(p_value, 6),
        "significant_005": p_value < 0.05,
        "significant_001": p_value < 0.01,
        "cohen_d": round(cohen_d, 4),
        "mean_a": round(mean_a, 4),
        "mean_b": round(mean_b, 4),
        "diff": round(diff, 4),
    }


def _approx_p_value(t_abs: float, df: float) -> float:
    """近似双尾 p 值（使用 Abramowitz & Stegun 近似）"""
    if df <= 0:
        df = 1.0
    x = df / (df + t_abs ** 2)
    # 使用不完全 Beta 函数近似
    # p = I_x(df/2, 1/2) ≈ 用简单的近似公式
    # 对于大 df，t 分布趋近正态分布
    if df > 30:
        # 正态近似
        p = 2.0 * (1.0 - _normal_cdf(abs(t_abs)))
        return min(1.0, p)
    else:
        # 小样本用查表级近似
        # 基于 t 值的分位数近似
        return _t_test_p_approx(t_abs, df)


def _normal_cdf(x: float) -> float:
    """标准正态分布 CDF（Abramowitz & Stegun 近似，最大误差 7.5e-8）"""
    if x < -8:
        return 0.0
    if x > 8:
        return 1.0
    # 误差函数近似
    t = 1.0 / (1.0 + 0.2316419 * abs(x))
    d = 0.3989422804014327  # 1/sqrt(2*pi)
    s = d * math.exp(-x * x / 2.0) * (
        t * (0.319381530 + t * (-0.356563782 + t * (1.781477937 + t * (-1.821255978 + t * 1.330274429))))
    )
    return 1.0 - s if x > 0 else s


def _t_test_p_approx(t_abs: float, df: float) -> float:
    """基于关键分位数表的 t 检验 p 值近似"""
    # 常用 df 对应的关键 t 值（双尾 α=0.05 和 α=0.01）
    critical_005 = {
        1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571,
        6: 2.447, 7: 2.365, 8: 2.306, 9: 2.262, 10: 2.228,
        15: 2.131, 20: 2.086, 25: 2.060, 30: 2.042,
    }
    critical_001 = {
        1: 63.657, 2: 9.925, 3: 5.841, 4: 4.604, 5: 4.032,
        6: 3.707, 7: 3.499, 8: 3.355, 9: 3.250, 10: 3.169,
        15: 2.947, 20: 2.845, 25: 2.787, 30: 2.750,
    }

    # 找最近的 df
    available_dfs = sorted(critical_005.keys())
    nearest_df = min(available_dfs, key=lambda d: abs(d - df))

    c005 = critical_005[nearest_df]
    c001 = critical_001[nearest_df]

    if t_abs >= c001:
        # 非常显著，粗略估计 p 值
        # 在 c001 和 c005 之间线性插值到 0.001
        if t_abs >= c001 * 1.5:
            return 0.001
        return 0.005
    elif t_abs >= c005:
        # 在 0.01 和 0.05 之间
        ratio = (t_abs - c005) / (c001 - c005) if c001 != c005 else 0
        return 0.05 - ratio * 0.04  # 0.05 到 0.01 之间
    else:
        # 不显著
        ratio = t_abs / c005 if c005 > 0 else 0
        return 1.0 - ratio * 0.95  # 粗略线性映射到 0.05-1.0


def compute_statistical_report(
    per_sample_scores_a: List[Dict[str, float]],
    per_sample_scores_b: List[Dict[str, float]],
    metric_ids: List[str] = None,
) -> Dict[str, Any]:
    """计算两个模型之间的统计对比报告

    Args:
        per_sample_scores_a: 模型 A 的逐样本分数 [{metric_id: {value: float}}, ...]
        per_sample_scores_b: 模型 B 的逐样本分数
        metric_ids: 要对比的指标列表（None 则自动提取）

    Returns:
        {
            "metrics": {
                metric_id: {
                    "mean_a": float, "mean_b": float,
                    "ci_a": [lower, upper], "ci_b": [lower, upper],
                    "t_test": {...},
                    "winner": "A" | "B" | "tie"
                }
            },
            "summary": {
                "A_wins": int, "B_wins": int, "ties": int,
                "overall_winner": "A" | "B" | "tie"
            }
        }
    """
    # 提取公共指标
    if metric_ids is None:
        all_metrics = set()
        for s in per_sample_scores_a:
            for k in s.keys():
                all_metrics.add(k)
        for s in per_sample_scores_b:
            for k in s.keys():
                all_metrics.add(k)
        metric_ids = sorted(all_metrics)

    result = {"metrics": {}, "summary": {"A_wins": 0, "B_wins": 0, "ties": 0}}

    for mid in metric_ids:
        # 提取逐样本值
        values_a = []
        for s in per_sample_scores_a:
            score = s.get(mid, {})
            if isinstance(score, dict):
                v = score.get("value", score.get("score"))
                if isinstance(v, (int, float)):
                    values_a.append(float(v))
            elif isinstance(score, (int, float)):
                values_a.append(float(score))

        values_b = []
        for s in per_sample_scores_b:
            score = s.get(mid, {})
            if isinstance(score, dict):
                v = score.get("value", score.get("score"))
                if isinstance(v, (int, float)):
                    values_b.append(float(v))
            elif isinstance(score, (int, float)):
                values_b.append(float(score))

        if not values_a or not values_b:
            continue

        mean_a = sum(values_a) / len(values_a)
        mean_b = sum(values_b) / len(values_b)
        ci_a = bootstrap_ci(values_a)
        ci_b = bootstrap_ci(values_b)

        t_result = welch_t_test(values_a, values_b) if len(values_a) >= 2 and len(values_b) >= 2 else {"error": "insufficient data"}

        # 判断胜者（仅在显著时判胜）
        winner = "tie"
        if "significant_005" in t_result and t_result["significant_005"]:
            winner = "A" if mean_a > mean_b else "B"

        result["metrics"][mid] = {
            "mean_a": round(mean_a, 4),
            "mean_b": round(mean_b, 4),
            "ci_a": [round(ci_a[0], 4), round(ci_a[1], 4)],
            "ci_b": [round(ci_b[0], 4), round(ci_b[1], 4)],
            "t_test": t_result,
            "winner": winner,
        }

        if winner == "A":
            result["summary"]["A_wins"] += 1
        elif winner == "B":
            result["summary"]["B_wins"] += 1
        else:
            result["summary"]["ties"] += 1

    # 综合胜者
    a_w = result["summary"]["A_wins"]
    b_w = result["summary"]["B_wins"]
    result["summary"]["overall_winner"] = "A" if a_w > b_w else ("B" if b_w > a_w else "tie")

    return result
