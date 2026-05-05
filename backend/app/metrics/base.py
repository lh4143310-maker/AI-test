from abc import ABC, abstractmethod
from typing import List, Dict, Any, Optional


class BaseMetric(ABC):
    @property
    @abstractmethod
    def metric_id(self) -> str:
        """指标唯一标识符"""
        pass

    @property
    @abstractmethod
    def applicable_model_types(self) -> List[str]:
        """适用的模型类别列表（不含 "all" 魔法值）"""
        pass

    @property
    def applicable_to_all(self) -> bool:
        """该指标是否适用于所有模型类型（独立于 applicable_model_types）"""
        return False

    @property
    def requires_judge(self) -> bool:
        """该指标是否需要调用 Judge LLM（默认 False）"""
        return False

    @property
    def category(self) -> str:
        """指标分类：correctness / similarity / semantic / efficiency / quality / multimodal / judge"""
        return "general"

    @abstractmethod
    def compute(self, parsed_results: List[Dict[str, Any]], judge_config: Optional[Dict[str, Any]] = None) -> Dict[str, float]:
        """
        计算指标分数
        parsed_results: 解析后的结果列表，每项包含 output, metadata, reference
        judge_config: Judge 模型配置（requires_judge=True 时使用）
        返回: {指标名: 分数}
        """
        pass
