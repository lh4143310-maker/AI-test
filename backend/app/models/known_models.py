"""已知模型参数数据库 + 自动获取逻辑"""

import json
import httpx
from typing import Dict, Any, Optional

# 内置已知模型参数映射表（根据公开资料整理）
# 注：商业模型参数量多为保密信息，此处主要记录上下文窗口、开发商等可公开获取的信息
KNOWN_MODELS: Dict[str, Dict[str, Any]] = {
    # OpenAI
    "gpt-4": {"parameters": "—", "context_window": "128K", "developer": "OpenAI", "architecture": "Transformer", "release_date": "2023-03", "knowledge_cutoff": "2023-04"},
    "gpt-4o": {"parameters": "—", "context_window": "128K", "developer": "OpenAI", "architecture": "Transformer", "release_date": "2024-05", "knowledge_cutoff": "2023-10"},
    "gpt-4o-mini": {"parameters": "—", "context_window": "128K", "developer": "OpenAI", "architecture": "Transformer", "release_date": "2024-07", "knowledge_cutoff": "2023-10"},
    "gpt-3.5-turbo": {"parameters": "—", "context_window": "16K", "developer": "OpenAI", "architecture": "Transformer", "release_date": "2023-03", "knowledge_cutoff": "2021-09"},
    "text-embedding-3-small": {"parameters": "—", "context_window": "8K", "developer": "OpenAI", "architecture": "Transformer", "release_date": "2024-01"},
    "text-embedding-3-large": {"parameters": "—", "context_window": "8K", "developer": "OpenAI", "architecture": "Transformer", "release_date": "2024-01"},
    # DeepSeek
    "deepseek-chat": {"parameters": "—", "context_window": "64K", "developer": "DeepSeek", "architecture": "Transformer", "release_date": "2024-05", "knowledge_cutoff": "2024-03"},
    "deepseek-reasoner": {"parameters": "—", "context_window": "64K", "developer": "DeepSeek", "architecture": "Transformer", "release_date": "2025-01", "knowledge_cutoff": "2024-07"},
    # Anthropic
    "claude-3-opus": {"parameters": "—", "context_window": "200K", "developer": "Anthropic", "architecture": "Transformer", "release_date": "2024-03", "knowledge_cutoff": "2024-02"},
    "claude-3-sonnet": {"parameters": "—", "context_window": "200K", "developer": "Anthropic", "architecture": "Transformer", "release_date": "2024-03", "knowledge_cutoff": "2024-02"},
    "claude-3-haiku": {"parameters": "—", "context_window": "200K", "developer": "Anthropic", "architecture": "Transformer", "release_date": "2024-03", "knowledge_cutoff": "2024-02"},
    # Alibaba
    "qwen-max": {"parameters": "—", "context_window": "32K", "developer": "Alibaba", "architecture": "Transformer", "release_date": "2024-01"},
    "qwen-plus": {"parameters": "—", "context_window": "128K", "developer": "Alibaba", "architecture": "Transformer", "release_date": "2024-06"},
    "qwen-turbo": {"parameters": "—", "context_window": "128K", "developer": "Alibaba", "architecture": "Transformer", "release_date": "2024-06"},
    # Meta
    "llama-3.1-8b": {"parameters": "8B", "context_window": "128K", "developer": "Meta", "architecture": "Transformer", "release_date": "2024-07"},
    "llama-3.1-70b": {"parameters": "70B", "context_window": "128K", "developer": "Meta", "architecture": "Transformer", "release_date": "2024-07"},
    "llama-3.1-405b": {"parameters": "405B", "context_window": "128K", "developer": "Meta", "architecture": "Transformer", "release_date": "2024-07"},
    "llama3": {"parameters": "8B", "context_window": "8K", "developer": "Meta", "architecture": "Transformer", "release_date": "2024-04"},
    "llama3.1": {"parameters": "8B/70B/405B", "context_window": "128K", "developer": "Meta", "architecture": "Transformer", "release_date": "2024-07"},
    "llama3.2": {"parameters": "1B/3B", "context_window": "128K", "developer": "Meta", "architecture": "Transformer", "release_date": "2024-09"},
    # Google
    "gemini-pro": {"parameters": "—", "context_window": "1M", "developer": "Google", "architecture": "Transformer", "release_date": "2023-12"},
    "gemini-1.5-pro": {"parameters": "—", "context_window": "2M", "developer": "Google", "architecture": "Transformer", "release_date": "2024-02"},
    # Mistral
    "mistral-large": {"parameters": "—", "context_window": "32K", "developer": "Mistral AI", "architecture": "Transformer", "release_date": "2024-02"},
    "mistral-medium": {"parameters": "—", "context_window": "32K", "developer": "Mistral AI", "architecture": "Transformer", "release_date": "2023-12"},
    "mistral-small": {"parameters": "—", "context_window": "32K", "developer": "Mistral AI", "architecture": "Transformer", "release_date": "2024-02"},
    # ByteDance
    "doubao-pro": {"parameters": "—", "context_window": "256K", "developer": "ByteDance", "architecture": "Transformer", "release_date": "2024-08"},
    "doubao-lite": {"parameters": "—", "context_window": "256K", "developer": "ByteDance", "architecture": "Transformer", "release_date": "2024-08"},
    "doubao-vision-pro": {"parameters": "—", "context_window": "256K", "developer": "ByteDance", "architecture": "Transformer", "release_date": "2024-08"},
    # Zhipu
    "glm-4": {"parameters": "—", "context_window": "128K", "developer": "Zhipu AI", "architecture": "Transformer", "release_date": "2024-01"},
    "glm-4-plus": {"parameters": "—", "context_window": "128K", "developer": "Zhipu AI", "architecture": "Transformer", "release_date": "2024-09"},
    # Moonshot
    "moonshot-v1-8k": {"parameters": "—", "context_window": "8K", "developer": "Moonshot AI", "architecture": "Transformer", "release_date": "2023-10"},
    "moonshot-v1-32k": {"parameters": "—", "context_window": "32K", "developer": "Moonshot AI", "architecture": "Transformer", "release_date": "2023-10"},
    "moonshot-v1-128k": {"parameters": "—", "context_window": "128K", "developer": "Moonshot AI", "architecture": "Transformer", "release_date": "2023-10"},
    # Ollama 常见映射
    "phi3": {"parameters": "3.8B", "context_window": "128K", "developer": "Microsoft", "architecture": "Transformer", "release_date": "2024-04"},
    "phi3.5": {"parameters": "3.8B", "context_window": "128K", "developer": "Microsoft", "architecture": "Transformer", "release_date": "2024-08"},
    "qwen2": {"parameters": "7B", "context_window": "128K", "developer": "Alibaba", "architecture": "Transformer", "release_date": "2024-06"},
    "qwen2.5": {"parameters": "7B", "context_window": "128K", "developer": "Alibaba", "architecture": "Transformer", "release_date": "2024-09"},
    "gemma2": {"parameters": "9B/27B", "context_window": "8K", "developer": "Google", "architecture": "Transformer", "release_date": "2024-06"},
    "codellama": {"parameters": "7B/13B/34B", "context_window": "16K", "developer": "Meta", "architecture": "Transformer", "release_date": "2023-08"},
}


def _try_fetch_hf_config(model_name: str) -> Optional[Dict[str, Any]]:
    """尝试从 Hugging Face Hub 获取模型 config.json"""
    try:
        with httpx.Client(timeout=10.0) as client:
            # 优先尝试 config.json
            resp = client.get(f"https://huggingface.co/{model_name}/raw/main/config.json")
            if resp.status_code != 200:
                return None
            cfg = resp.json()

            info: Dict[str, Any] = {}

            # 架构
            archs = cfg.get("architectures")
            if archs and isinstance(archs, list):
                info["architecture"] = archs[0]

            # 上下文窗口
            ctx_keys = ["max_position_embeddings", "n_positions", "max_sequence_length", "sliding_window"]
            for k in ctx_keys:
                if k in cfg:
                    val = cfg[k]
                    if isinstance(val, int):
                        info["context_window"] = f"{val:,}"
                    break

            # 估算参数量（简化公式，仅供参考）
            vocab_size = cfg.get("vocab_size", 0)
            hidden_size = cfg.get("hidden_size", 0)
            num_layers = cfg.get("num_hidden_layers", cfg.get("n_layer", 0))
            intermediate_size = cfg.get("intermediate_size", cfg.get("n_inner", 0))

            if hidden_size and num_layers:
                emb_params = vocab_size * hidden_size
                if intermediate_size:
                    layer_params = 4 * hidden_size * hidden_size + 3 * hidden_size * intermediate_size
                else:
                    layer_params = 4 * hidden_size * hidden_size
                total = emb_params + num_layers * layer_params
                # 转换为易读格式
                if total >= 1e9:
                    info["parameters"] = f"{total / 1e9:.1f}B"
                elif total >= 1e6:
                    info["parameters"] = f"{total / 1e6:.1f}M"

            return info if info else None
    except Exception:
        return None


def auto_fill_model_info(model_name: str, adapter_type: str, api_base: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """
    根据 model_name 自动获取模型参数信息。
    优先级：
    1. 内置已知模型库（KNOWN_MODELS）
    2. Hugging Face config.json（仅 huggingface adapter）
    3. 返回 None（未知模型）
    """
    if not model_name:
        return None

    # 1. 内置库匹配（支持前缀匹配，如 "deepseek-chat" 匹配 "deepseek-chat"）
    # 也支持部分匹配，如 "gpt-4o-2024-05-13" 匹配 "gpt-4o"
    exact = KNOWN_MODELS.get(model_name)
    if exact:
        return exact.copy()

    # 尝试前缀匹配
    for known_name, info in KNOWN_MODELS.items():
        if model_name.startswith(known_name + "-") or model_name.startswith(known_name + ":"):
            return info.copy()

    # 2. Hugging Face 自动获取
    if adapter_type == "huggingface":
        hf_info = _try_fetch_hf_config(model_name)
        if hf_info:
            return hf_info

    return None