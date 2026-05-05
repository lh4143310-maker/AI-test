"""
幻觉检测指标（基于 NLI 的自动化方案）

用 NLI 模型逐句判断模型输出是否与参考答案矛盾，不需要 Judge API 调用。
输出 contradiction_rate（矛盾句比例）和 entailment_rate（蕴含句比例）。

实现策略：
1. 优先尝试使用 transformers + NLI 模型（如 DeBERTa-v3-base-mnli）
2. 回退到基于关键词重叠的启发式方法

优点：不需要 GPU，CPU 就能跑；不需要调 Judge API，大幅降低评测成本。
"""
from typing import List, Dict, Any
from backend.app.metrics.base import BaseMetric


class HallucinationDetectionMetric(BaseMetric):
    """幻觉检测：基于 NLI 的自动化事实一致性检测"""

    @property
    def metric_id(self) -> str:
        return "hallucination_detection"

    @property
    def name(self) -> str:
        return "幻觉检测"

    @property
    def description(self) -> str:
        return """基于 NLI 的自动化幻觉检测，逐句判断模型输出是否与参考答案矛盾。
输出 contradiction_rate（矛盾句比例）和 entailment_rate（蕴含句比例）。
不需要 Judge API 调用，CPU 即可运行。"""

    @property
    def category(self) -> str:
        return "quality"

    @property
    def applicable_model_types(self) -> List[str]:
        return ["chat", "reason"]

    @property
    def applicable_to_all(self) -> bool:
        return True

    def compute(self, parsed_results: List[Dict[str, Any]], _judge_config=None) -> Dict[str, float]:
        if not parsed_results:
            return {"contradiction_rate": 0.0, "entailment_rate": 0.0}

        # 尝试加载 NLI 模型
        nli_pipeline = self._load_nli_pipeline()

        total_claims = 0
        contradictions = 0
        entailments = 0

        for item in parsed_results:
            pred = str(item.get("output", "")).strip()
            ref = item.get("reference", {})
            reference = str(ref.get("answer", ref.get("label", ref.get("output", "")))).strip()

            if not pred or not reference:
                continue

            # 将输出分割为句子
            claims = self._split_claims(pred)
            if not claims:
                continue

            for claim in claims:
                total_claims += 1
                if nli_pipeline is not None:
                    label = self._nli_classify(nli_pipeline, claim, reference)
                else:
                    label = self._heuristic_classify(claim, reference)

                if label == "contradiction":
                    contradictions += 1
                elif label == "entailment":
                    entailments += 1

        if total_claims == 0:
            return {"contradiction_rate": 0.0, "entailment_rate": 0.0}

        contra_rate = contradictions / total_claims
        entail_rate = entailments / total_claims

        return {
            "contradiction_rate": round(contra_rate, 4),
            "entailment_rate": round(entail_rate, 4),
            "neutral_rate": round(1.0 - contra_rate - entail_rate, 4),
            "n_claims": total_claims,
            "n_contradictions": contradictions,
            "low_hallucination": contra_rate < 0.1,  # 矛盾率 < 10% 视为低幻觉
        }

    def _load_nli_pipeline(self):
        """尝试加载 NLI pipeline（transformers text-classification）

        使用 text-classification pipeline 加载 NLI 模型，
        输入格式为 [CLS] premise [SEP] hypothesis [SEP]，
        即 (reference, claim) 对，模型判断三者关系：
        entailment / contradiction / neutral。
        """
        try:
            from transformers import pipeline
            # 使用 text-classification pipeline（NLI 本质是文本分类任务）
            # DeBERTa-v3-base-mnli-fever-nli 的标签为
            #   label_0=entailment, label_1=neutral, label_2=contradiction
            nli = pipeline(
                "text-classification",
                model="MoritzLaurer/DeBERTa-v3-base-mnli-fever-nli",
                device=-1,  # 强制 CPU
                top_k=3,    # 返回所有三个标签的概率
            )
            return nli
        except Exception:
            return None

    def _nli_classify(self, nli_pipeline, claim: str, reference: str) -> str:
        """使用 NLI 模型判断 claim 与 reference 的关系

        NLI 推理的正确输入：
        - premise = reference（参考答案，已知为真）
        - hypothesis = claim（模型输出的断言）
        判断 hypothesis 在 premise 条件下是否成立。
        """
        try:
            # text-classification pipeline: 传元组 (premise, hypothesis) 作为序列对
            result = nli_pipeline((reference, claim))
            # result 是 list of dicts: [{"label": "entailment", "score": 0.92}, ...]
            # 取概率最高的标签
            best = max(result, key=lambda x: x["score"])
            label = best["label"]
            # 模型标签可能带前缀（如 LABEL_0），统一映射
            label_map = {
                "entailment": "entailment",
                "contradiction": "contradiction",
                "neutral": "neutral",
                "LABEL_0": "entailment",
                "LABEL_1": "neutral",
                "LABEL_2": "contradiction",
            }
            return label_map.get(label, "neutral")
        except Exception:
            return self._heuristic_classify(claim, reference)

    def _heuristic_classify(self, claim: str, reference: str) -> str:
        """启发式分类：基于词重叠度判断"""
        claim_words = set(claim.lower().split())
        ref_words = set(reference.lower().split())

        if not claim_words:
            return "neutral"

        # 重叠率
        overlap = len(claim_words & ref_words) / max(len(claim_words), 1)

        # 高重叠 → 蕴含；极低重叠 + 否定词 → 矛盾；其他 → 中性
        negation_words = {"不", "没", "没有", "并非", "不是", "never", "not", "no", "none", "nothing", "nobody", "neither", "nor"}
        has_negation = bool(claim_words & negation_words)

        if overlap > 0.5:
            return "entailment"
        elif overlap < 0.15 and has_negation:
            return "contradiction"
        elif overlap < 0.1:
            return "contradiction"
        else:
            return "neutral"

    def _split_claims(self, text: str) -> List[str]:
        """将文本分割为独立断言/句子"""
        import re
        # 按句号、感叹号、问号分句
        sentences = re.split(r'[。！？.!?\n]+', text)
        # 过滤过短的句子（< 5 字符通常不是有效断言）
        return [s.strip() for s in sentences if len(s.strip()) >= 5]
