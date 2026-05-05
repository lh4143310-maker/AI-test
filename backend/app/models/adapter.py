from abc import ABC, abstractmethod
from typing import List, Dict, Any, Optional


class BaseModelAdapter(ABC):
    def __init__(self, api_base: str = None, api_key: str = None, model_name: str = None, extra_params: Dict[str, Any] = None, few_shot_examples: List[Dict[str, str]] = None):
        self.api_base = api_base
        self.api_key = api_key
        self.model_name = model_name
        self.extra_params = extra_params or {}
        self.few_shot_examples = few_shot_examples or []

    @abstractmethod
    async def predict(self, inputs: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        统一预测接口。
        输入: List[Dict]，每个 Dict 包含数据集样本
        输出: List[Dict]，每个 Dict 包含 {"output": ..., "metadata": {...}}
        """
        pass

    @property
    @abstractmethod
    def adapter_type(self) -> str:
        pass
