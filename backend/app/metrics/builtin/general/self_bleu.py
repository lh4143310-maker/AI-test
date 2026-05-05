"""
Self-BLEU 多样性指标

用模型自身的多个生成结果互相计算 BLEU，衡量生成多样性。
Self-BLEU 越低，说明生成结果之间差异越大（多样性越好）。
公式：对每个生成结果，以其他所有生成结果作为参考计算 BLEU，取平均。
值域：[0, 1]，越接近 0 多样性越好

比 distinct_n 更敏感——当模型输出"安全"到每句话都差不多时，Self-BLEU 能检测出。
"""
from typing import List, Dict, Any
from backend.app.metrics.base import BaseMetric


class SelfBleuMetric(BaseMetric):
    """Self-BLEU：衡量模型生成结果的内部多样性"""

    @property
    def metric_id(self) -> str:
        return "self_bleu"

    @property
    def name(self) -> str:
        return "Self-BLEU 多样性"

    @property
    def description(self) -> str:
        return """Self-BLEU：用模型自身的多个生成结果互相计算 BLEU。
值域：[0, 1]，越接近 0 多样性越好（生成结果之间差异越大）
比 distinct_n 更敏感——能检测出模型输出高度相似的情况"""

    @property
    def category(self) -> str:
        return "similarity"

    @property
    def applicable_model_types(self) -> List[str]:
        return ["chat", "reason", "code", "multimodal"]

    @property
    def applicable_to_all(self) -> bool:
        return True

    def compute(self, parsed_results: List[Dict[str, Any]], _judge_config=None) -> Dict[str, float]:
        if len(parsed_results) < 2:
            return {"self_bleu": 0.0, "error": "Need at least 2 samples"}

        # 提取所有模型输出
        outputs = []
        for item in parsed_results:
            output = str(item.get("output", "")).strip()
            if output:
                outputs.append(output)

        if len(outputs) < 2:
            return {"self_bleu": 0.0, "n_samples": len(outputs)}

        # 计算每对输出的 n-gram 重叠度（简化 Self-BLEU）
        try:
            from sacrebleu.metrics import BLEU
            bleu = BLEU(effective_order=True)
        except ImportError:
            # 回退：用简单的 n-gram 重叠计算
            return self._simple_self_bleu(outputs)

        scores = []
        for i, hyp in enumerate(outputs):
            # 参考集 = 除了当前样本外的所有其他输出
            refs = [outputs[j] for j in range(len(outputs)) if j != i]
            try:
                # sacrebleu 需要 references 为 List[List[str]]
                result = bleu.sentence_score(hyp, [refs])
                scores.append(result.score / 100.0)  # 归一化到 [0, 1]
            except Exception:
                continue

        avg_self_bleu = sum(scores) / len(scores) if scores else 0.0
        return {
            "self_bleu": round(avg_self_bleu, 4),
            "n_samples": len(outputs),
            "diversity_good": avg_self_bleu < 0.3,  # Self-BLEU < 0.3 表示多样性良好
        }

    def _simple_self_bleu(self, outputs: List[str]) -> Dict[str, float]:
        """不依赖 sacrebleu 的简化 Self-BLEU（基于 n-gram 重叠）"""
        scores = []
        for i, hyp in enumerate(outputs):
            hyp_tokens = hyp.split()
            if not hyp_tokens:
                continue
            # 计算与其他输出的 unigram/bigram 重叠
            overlap_scores = []
            for j, ref in enumerate(outputs):
                if j == i:
                    continue
                ref_tokens = ref.split()
                if not ref_tokens:
                    continue
                # Unigram overlap
                hyp_set = set(hyp_tokens)
                ref_set = set(ref_tokens)
                overlap = len(hyp_set & ref_set) / max(len(hyp_set | ref_set), 1)
                overlap_scores.append(overlap)
            if overlap_scores:
                scores.append(sum(overlap_scores) / len(overlap_scores))

        avg = sum(scores) / len(scores) if scores else 0.0
        return {
            "self_bleu": round(avg, 4),
            "n_samples": len(outputs),
            "approximate": True,
        }
