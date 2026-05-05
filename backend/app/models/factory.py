from typing import Dict, Any
from backend.app.models.adapter import BaseModelAdapter
from backend.app.models.openai_adapter import OpenAIAdapter
from backend.app.models.ollama_adapter import OllamaAdapter
from backend.app.models.vllm_adapter import VLLMAdapter
from backend.app.models.sd_webui_adapter import SDWebUIAdapter


def create_adapter(model_config: Dict[str, Any]) -> BaseModelAdapter:
    """根据模型配置动态创建对应的适配器实例"""
    adapter_type = model_config.get("adapter_type", "openai_api")
    api_base = model_config.get("api_base")
    api_key = model_config.get("api_key")
    model_name = model_config.get("model_name")
    extra_params = model_config.get("extra_params", {})
    few_shot_examples = model_config.get("few_shot_examples", [])

    if adapter_type == "ollama":
        return OllamaAdapter(
            api_base=api_base,
            api_key=api_key,
            model_name=model_name,
            extra_params=extra_params,
            few_shot_examples=few_shot_examples,
        )

    if adapter_type == "vllm":
        return VLLMAdapter(
            api_base=api_base,
            api_key=api_key,
            model_name=model_name,
            extra_params=extra_params,
            few_shot_examples=few_shot_examples,
        )

    if adapter_type == "sd_webui":
        return SDWebUIAdapter(
            api_base=api_base,
            api_key=api_key,
            model_name=model_name,
            extra_params=extra_params,
            few_shot_examples=few_shot_examples,
        )

    # 默认使用 OpenAI 兼容适配器（覆盖 openai_api / huggingface 等）
    return OpenAIAdapter(
        api_base=api_base,
        api_key=api_key,
        model_name=model_name,
        extra_params=extra_params,
        few_shot_examples=few_shot_examples,
    )
