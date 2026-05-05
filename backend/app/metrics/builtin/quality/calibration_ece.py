"""
Expected Calibration Error (ECE) 指标

将模型输出置信度分桶，计算每个桶内平均置信度与实际准确率之差的加权求和。
公式：ECE = Σ (n_b / n) * |acc_b - conf_b|
值域：[0, 1]，越接近 0 越好（完美校准）

对于分类/问答评测，置信度从模型输出概率提取（如适用），
或者从模型输出的答案格式推断（正确=高置信，错误=低置信）。
"""
from typing import List, Dict, Any, Optional
from backend.app.metrics.base import BaseMetric


class CalibrationECEMetric(BaseMetric):
    """Expected Calibration Error：概率校准误差"""

    @property
    def metric_id(self) -> str:
        return "calibration_ece"

    @property
    def name(self) -> str:
        return "校准误差ECE"

    @property
    def description(self) -> str:
        return """Expected Calibration Error，衡量模型置信度与实际准确率的一致性。
公式：ECE = Σ_b (n_b / n) × |acc_b - conf_b|，共分 10 个桶
值域：[0, 1]，越接近 0 校准越好"""

    @property
    def category(self) -> str:
        return "quality"

    @property
    def applicable_model_types(self) -> List[str]:
        return ["chat", "reason"]

    @property
    def applicable_to_all(self) -> bool:
        return True

    @property
    def requires_judge(self) -> bool:
        return False

    def compute(self, parsed_results: List[Dict[str, Any]], _judge_config=None) -> Dict[str, float]:
        if not parsed_results:
            return {"ece": 0.0, "error": "No data"}

        N_BINS = 10
        bin_correct = [0] * N_BINS
        bin_total = [0] * N_BINS
        bin_conf_sum = [0.0] * N_BINS

        for item in parsed_results:
            ref = item.get("reference", {})
            metadata = item.get("metadata", {})
            extracted = item.get("extracted_answer", "")
            output = str(item.get("output", "")).strip()

            # 获取正确答案
            answer = str(ref.get("answer", ref.get("label", ""))).strip().upper()
            predicted = extracted.upper() if extracted else output.strip().upper()[:10]

            if not answer or not predicted:
                continue

            is_correct = predicted == answer or answer in predicted

            # 获取置信度
            confidence = self._extract_confidence(metadata, output)
            if confidence is None:
                # 没有概率信息时，用启发式：正确=0.9，错误=0.3
                confidence = 0.9 if is_correct else 0.3

            # 分桶
            bin_idx = min(int(confidence * N_BINS), N_BINS - 1)
            bin_total[bin_idx] += 1
            bin_conf_sum[bin_idx] += confidence
            if is_correct:
                bin_correct[bin_idx] += 1

        # 计算 ECE
        total = sum(bin_total)
        if total == 0:
            return {"ece": 0.0}

        ece = 0.0
        for b in range(N_BINS):
            if bin_total[b] == 0:
                continue
            acc_b = bin_correct[b] / bin_total[b]
            conf_b = bin_conf_sum[b] / bin_total[b]
            ece += (bin_total[b] / total) * abs(acc_b - conf_b)

        # 额外返回可靠性信息
        return {
            "ece": round(ece, 4),
            "accuracy": round(sum(bin_correct) / max(1, total), 4),
            "avg_confidence": round(sum(bin_conf_sum) / max(1, total), 4),
            "n_samples": total,
            "well_calibrated": ece < 0.05,
        }

    def _extract_confidence(self, metadata: Dict[str, Any], output: str) -> Optional[float]:
        """尝试从模型输出元数据中提取置信度"""
        # 1. 直接的概率字段
        for key in ["confidence", "probability", "score", "logprob", "prob"]:
            val = metadata.get(key)
            if isinstance(val, (int, float)) and 0 <= val <= 1:
                return float(val)

        # 2. 从 top_logprobs 提取
        logprobs = metadata.get("logprobs")
        if isinstance(logprobs, list) and logprobs:
            try:
                import math
                max_lp = max(logprobs) if isinstance(logprobs[0], (int, float)) else None
                if max_lp is not None:
                    return min(1.0, max(0.0, math.exp(max_lp)))
            except Exception:
                pass

        # 3. 从输出中解析
        if "confidence" in output.lower():
            import re
            match = re.search(r"confidence[:\s]+([0-9.]+)", output, re.IGNORECASE)
            if match:
                try:
                    val = float(match.group(1))
                    if 0 <= val <= 1:
                        return val
                    elif 0 < val <= 100:
                        return val / 100
                except ValueError:
                    pass

        return None
