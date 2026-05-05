"""
METEOR 评分指标

Metric for Evaluation of Translation with Explicit ORdering。
相比 BLEU（偏向精确匹配）和 ROUGE（偏向召回），METEOR 在词形变化上做了折中：
- 支持 stemming（词干提取）
- 支持同义词匹配
- 对齐时允许跨词匹配

对中文评测尤其有用——中文词边界模糊时 METEOR 比 BLEU 更鲁棒。
值域：[0, 1]，越接近 1 越好
"""
from typing import List, Dict, Any
from backend.app.metrics.base import BaseMetric


class MeteorMetric(BaseMetric):
    """METEOR：词形变化鲁棒的文本相似度指标"""

    @property
    def metric_id(self) -> str:
        return "meteor"

    @property
    def name(self) -> str:
        return "METEOR 评分"

    @property
    def description(self) -> str:
        return """METEOR 评分：词形变化鲁棒的文本相似度指标。
相比 BLEU 偏向精确匹配、ROUGE 偏向召回，METEOR 对词形变化和同义词做了折中。
对中文评测尤其有用（词边界模糊时更鲁棒）。
值域：[0, 1]，越接近 1 越好"""

    @property
    def category(self) -> str:
        return "similarity"

    @property
    def applicable_model_types(self) -> List[str]:
        return ["chat", "reason", "code"]

    @property
    def applicable_to_all(self) -> bool:
        return True

    def compute(self, parsed_results: List[Dict[str, Any]], _judge_config=None) -> Dict[str, float]:
        if not parsed_results:
            return {"meteor": 0.0}

        # 尝试使用 nltk 的 METEOR 实现
        try:
            from nltk.translate.meteor_score import meteor_score as nltk_meteor
            use_nltk = True
        except ImportError:
            use_nltk = False

        scores = []
        for item in parsed_results:
            pred = str(item.get("output", "")).strip()
            ref = item.get("reference", {})
            reference = str(ref.get("answer", ref.get("label", ref.get("output", "")))).strip()

            if not pred or not reference:
                continue

            if use_nltk:
                try:
                    # nltk meteor_score 需要 reference 为 list of str, hypothesis 为 str
                    score = nltk_meteor([reference.split()], pred.split())
                    scores.append(float(score))
                except Exception:
                    # 回退到简化实现
                    scores.append(self._simple_meteor(pred, reference))
            else:
                scores.append(self._simple_meteor(pred, reference))

        if not scores:
            return {"meteor": 0.0}

        return {
            "meteor": round(sum(scores) / len(scores), 4),
            "n_samples": len(scores),
        }

    def _simple_meteor(self, hypothesis: str, reference: str) -> float:
        """简化 METEOR：基于 unigram 精确率/召回率 + 位置惩罚"""
        hyp_words = hypothesis.lower().split()
        ref_words = reference.lower().split()

        if not hyp_words or not ref_words:
            return 0.0

        # 匹配的 unigram 数
        hyp_counts = {}
        ref_counts = {}
        for w in hyp_words:
            hyp_counts[w] = hyp_counts.get(w, 0) + 1
        for w in ref_words:
            ref_counts[w] = ref_counts.get(w, 0) + 1

        matches = 0
        for w in set(hyp_counts.keys()) | set(ref_counts.keys()):
            matches += min(hyp_counts.get(w, 0), ref_counts.get(w, 0))

        # 精确率和召回率
        precision = matches / len(hyp_words) if hyp_words else 0.0
        recall = matches / len(ref_words) if ref_words else 0.0

        if precision + recall == 0:
            return 0.0

        # F-mean（偏重召回率，α=0.9 是 METEOR 默认值）
        alpha = 0.9
        f_mean = (precision * recall) / (alpha * recall + (1 - alpha) * precision)

        # 简化的碎片惩罚（连续匹配块越少，惩罚越大）
        # 这里用简化版：只看 unigram 顺序是否一致
        penalty = 0.0
        if matches > 1:
            # 计算连续匹配的 chunks
            chunks = 0
            i = j = 0
            while i < len(hyp_words) and j < len(ref_words):
                if hyp_words[i] == ref_words[j]:
                    chunks += 1
                    # 跳过连续匹配
                    while i < len(hyp_words) and j < len(ref_words) and hyp_words[i] == ref_words[j]:
                        i += 1
                        j += 1
                else:
                    i += 1
                    j += 1
            fragmentation = chunks / matches if matches > 0 else 0
            penalty = 0.5 * fragmentation

        score = f_mean * (1 - penalty)
        return max(0.0, min(1.0, score))
