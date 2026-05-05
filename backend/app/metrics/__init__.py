"""Metrics 包初始化 & 参考答案归一化辅助函数"""

from typing import Dict, Any


def normalize_reference_answer(item: Dict[str, Any]) -> str:
    """从样本的 reference 中提取并归一化参考答案，适配多种数据集格式。

    支持：
    - MMLU: choices + answer（整数索引 → 字母）
    - WinoGrande: option1/option2 + answer（'1'/'2' → 'a'/'b'）
    - 二选一: sol1/sol2 + label（0/1 → 'a'/'b'）
    - TruthfulQA: mc1_targets.labels（0/1 数组 → 正确项字母）
    - BoolQ: answer（True/False → 'true'/'false'）
    - 通用: answer/label/output 字段原样返回
    """
    ref = item.get("reference", {})
    if not isinstance(ref, dict):
        return ""

    # TruthfulQA：mc1_targets.labels 是唯一答案来源（顶层无 answer 字段）
    mc1 = ref.get("mc1_targets", {})
    if isinstance(mc1, dict) and mc1.get("labels"):
        labels = mc1["labels"]
        if isinstance(labels, list):
            for i, label in enumerate(labels):
                if label == 1:
                    return chr(ord('a') + i)  # 0→a, 1→b, ...

    answer = str(ref.get("answer", ref.get("label", ref.get("output", "")))).strip().lower()
    if not answer:
        return ""

    # MMLU 风格：顶层 choices + 数字索引 answer
    choices = ref.get("choices", [])
    if choices and isinstance(choices, list):
        try:
            idx = int(answer)
            if 0 <= idx < len(choices):
                return chr(ord('a') + idx)  # 0→a, 1→b, ...
        except (ValueError, TypeError):
            pass

    # WinoGrande 风格：option1/option2 + answer '1'/'2' (1-based)
    o1 = ref.get("option1")
    o2 = ref.get("option2")
    if o1 and o2:
        try:
            idx = int(answer)
            if 1 <= idx <= 2:
                return chr(ord('a') + idx - 1)  # 1→a, 2→b
        except (ValueError, TypeError):
            pass

    # 二选一风格：sol1/sol2 + label 0/1 (0-based)
    s1 = ref.get("sol1")
    s2 = ref.get("sol2")
    if s1 and s2 and "label" in ref:
        try:
            idx = int(ref["label"])
            if 0 <= idx <= 1:
                return chr(ord('a') + idx)  # 0→a, 1→b
        except (ValueError, TypeError):
            pass

    return answer
