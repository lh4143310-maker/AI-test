import os
import random
from typing import List, Dict, Any

# 优先使用国内镜像加载 HuggingFace 数据集
os.environ["HF_ENDPOINT"] = "https://hf-mirror.com"

from datasets import load_dataset

CACHE_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))), "datasets_cache")
os.makedirs(CACHE_DIR, exist_ok=True)

MAX_SAMPLE_SIZE = 10000


def load_and_sample_dataset(name: str, split: str = "test", sample_config: Dict[str, Any] = None, subset: str = None) -> List[Dict[str, Any]]:
    """加载数据集并按配置采样"""
    sample_config = sample_config or {}
    sample_strategy = sample_config.get("sample_strategy", "all")
    sample_size = sample_config.get("sample_size")
    seed = sample_config.get("seed", 42)

    # 加载数据集（支持 subset，如 glue/stsb）
    if subset:
        ds = load_dataset(name, subset, split=split, cache_dir=CACHE_DIR)
    else:
        ds = load_dataset(name, split=split, cache_dir=CACHE_DIR)
    total = len(ds)

    # 自动采样上限
    if total > MAX_SAMPLE_SIZE and sample_strategy == "all":
        sample_strategy = "stratified"
        sample_size = MAX_SAMPLE_SIZE

    # 采样
    if sample_size is not None and sample_size < total:
        # 用户指定了 sample_size，按指定数量采样
        if sample_strategy == "stratified":
            indices = _stratified_sample(ds, sample_size, seed)
        else:
            random.seed(seed)
            indices = random.sample(range(total), sample_size)
    elif sample_strategy == "all":
        indices = list(range(total))
    elif sample_strategy == "random":
        random.seed(seed)
        indices = random.sample(range(total), min(sample_size or total, total))
    elif sample_strategy == "stratified":
        indices = _stratified_sample(ds, sample_size or min(total, MAX_SAMPLE_SIZE), seed)
    else:
        indices = list(range(min(sample_size or total, total)))

    # 转换为 List[Dict]
    results = []
    for idx in indices:
        item = ds[idx]
        # 把 numpy 类型转为原生 Python 类型
        item = {k: (v.item() if hasattr(v, "item") else v) for k, v in item.items()}
        results.append(item)

    return results


def _stratified_sample(ds, sample_size: int, seed: int) -> List[int]:
    """简单分层采样：按数据集已有字段分层"""
    random.seed(seed)
    total = len(ds)

    # 尝试按 'subject' 或 'category' 字段分层（常见评测数据集结构）
    stratify_key = None
    if "subject" in ds.features:
        stratify_key = "subject"
    elif "category" in ds.features:
        stratify_key = "category"
    elif "task" in ds.features:
        stratify_key = "task"

    if stratify_key is None:
        # 无法分层，退化为随机采样
        return random.sample(range(total), min(sample_size, total))

    # 按层分组
    groups = {}
    for i in range(total):
        key = str(ds[i][stratify_key])
        groups.setdefault(key, []).append(i)

    # 每层按比例采样
    indices = []
    per_group = max(1, sample_size // len(groups))
    for group_indices in groups.values():
        n = min(per_group, len(group_indices))
        indices.extend(random.sample(group_indices, n))

    # 如果还不够，随机补充
    if len(indices) < sample_size:
        remaining = [i for i in range(total) if i not in indices]
        need = sample_size - len(indices)
        indices.extend(random.sample(remaining, min(need, len(remaining))))

    return indices[:sample_size]
