from typing import List, Dict, Any


BUILTIN_DATASETS: List[Dict[str, Any]] = [
    {
        "name": "mmlu",
        "source": "cais/mmlu",
        "subset": "all",
        "version": "main",
        "license": "MIT",
        "model_types": ["chat", "reason"],
        "splits": ["test", "validation"],
        "answer_format": "choices_index",
        "description": "Massive Multitask Language Understanding，涵盖 57 个学科的多选题评测"
    },
    {
        "name": "gsm8k",
        "source": "openai/gsm8k",
        "version": "main",
        "license": "MIT",
        "model_types": ["reason"],
        "splits": ["test", "train"],
        "description": "Grade School Math 8K，小学数学应用题推理评测"
    },
    {
        "name": "humaneval",
        "source": "openai_humaneval",
        "version": "main",
        "license": "MIT",
        "model_types": ["code"],
        "splits": ["test"],
        "description": "HumanEval Code Generation Benchmark，Python 函数级代码生成评测"
    },
    {
        "name": "mbpp",
        "source": "mbpp",
        "version": "main",
        "license": "MIT",
        "model_types": ["code"],
        "splits": ["test"],
        "description": "Mostly Basic Python Problems，基础 Python 编程题评测"
    },
    {
        "name": "c-eval",
        "source": "ceval/ceval-exam",
        "version": "main",
        "license": "MIT",
        "model_types": ["chat", "reason"],
        "splits": ["test", "validation"],
        "requires_subset": True,
        "answer_format": "choices_index",
        "description": "C-Eval 中文多学科考试评测，需指定学科 subset"
    },
    {
        "name": "truthful_qa",
        "source": "truthful_qa",
        "subset": "multiple_choice",
        "version": "main",
        "license": "MIT",
        "model_types": ["chat", "reason"],
        "splits": ["validation"],
        "description": "TruthfulQA，评估模型回答的真实性与避免幻觉能力"
    },
    {
        "name": "boolq",
        "source": "google/boolq",
        "version": "main",
        "license": "MIT",
        "model_types": ["chat", "reason"],
        "splits": ["train", "validation"],
        "description": "BoolQ，自然语言是/否问题理解评测"
    },
    {
        "name": "winogrande",
        "source": "winogrande",
        "subset": "winogrande_debiased",
        "version": "main",
        "license": "MIT",
        "model_types": ["chat", "reason"],
        "splits": ["train", "validation"],
        "answer_format": "option_12",
        "description": "WinoGrande 代词消解与常识推理评测（二选一）"
    },
    {
        "name": "squad",
        "source": "squad",
        "version": "main",
        "license": "MIT",
        "model_types": ["chat", "reason"],
        "splits": ["train", "validation"],
        "description": "SQuAD 阅读理解评测，基于段落抽取式问答"
    },
    {
        "name": "coco",
        "source": "yerevann/coco-karpathy",
        "version": "main",
        "license": "MIT",
        "model_types": ["multimodal"],
        "splits": ["test", "validation", "train"],
        "description": "COCO Caption Dataset，图像描述生成评测"
    },
    {
        "name": "laion",
        "source": "laion/laion400m",
        "version": "main",
        "license": "MIT",
        "model_types": ["multimodal"],
        "splits": ["train"],
        "description": "LAION-400M 大规模图文对数据集，适用于文生图/图生文评测"
    },
    {
        "name": "stsb",
        "source": "glue",
        "subset": "stsb",
        "version": "main",
        "license": "MIT",
        "model_types": ["embedding"],
        "splits": ["train", "validation", "test"],
        "description": "Semantic Textual Similarity Benchmark，语义相似度评测"
    },
    {
        "name": "mnli",
        "source": "glue",
        "subset": "mnli",
        "version": "main",
        "license": "MIT",
        "model_types": ["embedding"],
        "splits": ["train", "validation_matched", "validation_mismatched"],
        "description": "Multi-Genre NLI，多类型自然语言推理评测"
    },
]


def list_datasets() -> List[Dict[str, Any]]:
    return BUILTIN_DATASETS


def get_dataset_info(name: str) -> Dict[str, Any]:
    for ds in BUILTIN_DATASETS:
        if ds["name"] == name:
            return ds
    return {}


def list_datasets_for_model_type(model_type: str) -> List[Dict[str, Any]]:
    return [ds for ds in BUILTIN_DATASETS if model_type in ds["model_types"]]
