from typing import List, Dict, Any
from backend.app.models.openai_adapter import OpenAIAdapter


class VLLMAdapter(OpenAIAdapter):
    """vLLM 适配器。

    vLLM 的 OpenAI 兼容 API 与标准 OpenAI API 基本一致，
    此适配器继承 OpenAIAdapter，仅做 adapter_type 标识，
    便于后续扩展 vLLM 特有的参数处理（如 guided decoding、logprobs 等）。
    """

    @property
    def adapter_type(self) -> str:
        return "vllm"
