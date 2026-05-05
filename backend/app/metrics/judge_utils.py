import json
import os
import re
import yaml
from typing import Dict, Any, List, Optional
from backend.app.models.openai_adapter import OpenAIAdapter

# Judge Prompt 模板目录（支持环境变量覆盖，默认从本文件向上 4 层到项目根目录）
JUDGE_PROMPTS_DIR = os.environ.get(
    "JUDGE_PROMPTS_DIR",
    os.path.join(
        os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))), "judge_prompts"
    ),
)

# Judge 指标类 metric_id 到 YAML 模板 id 的映射
JUDGE_METRIC_TO_TEMPLATE = {
    "judge_coherence": "chat_quality",      # 连贯性 → 对话质量（含 relevance/fluency）
    "judge_helpfulness": "chat_quality",   # 有用性 → 对话质量
    "judge_factuality": "factuality",       # 事实性 → 事实性评估模板
    "judge_overall": "chat_quality",        # 综合评价 → 对话质量
    "judge_safety": "safety_evaluation",    # 安全性 → 安全性评估模板
}


def _load_yaml_template(template_id: str) -> Optional[Dict[str, Any]]:
    """从 judge_prompts 目录加载 YAML 模板"""
    for subdir in ["builtin", "custom"]:
        dir_path = os.path.join(JUDGE_PROMPTS_DIR, subdir)
        if not os.path.exists(dir_path):
            continue
        for filename in os.listdir(dir_path):
            if not filename.endswith((".yaml", ".yml")):
                continue
            filepath = os.path.join(dir_path, filename)
            try:
                with open(filepath, "r", encoding="utf-8") as f:
                    data = yaml.safe_load(f)
                if isinstance(data, dict) and data.get("id") == template_id:
                    return data
                elif isinstance(data, list):
                    for item in data:
                        if isinstance(item, dict) and item.get("id") == template_id:
                            return item
            except Exception:
                continue
    return None


def _get_field(data: dict, keys: list) -> str:
    """从字典中按优先级提取字段"""
    for k in keys:
        if k in data:
            val = data[k]
            if isinstance(val, list):
                return "\n".join(str(v) for v in val)
            return str(val)
    return ""


# 标准模板变量定义（变量名 → 描述）
TEMPLATE_VARIABLE_REGISTRY = {
    "question": "用户输入/问题内容",
    "answer": "模型生成的回答",
    "reference": "参考答案/标准答案",
    "context": "上下文信息（如 RAG 检索的文档）",
    "instruction": "指令/任务描述",
    "input": "原始输入文本",
    "output": "期望的输出格式说明",
}


def extract_template_variables(template: dict) -> list:
    """从模板的 user_prompt_template 中提取 {{变量}} 名"""
    user_tpl = template.get("user_prompt_template", "")
    # 优先使用模板中显式声明的 variables 字段
    declared = template.get("variables")
    if isinstance(declared, list) and declared:
        return declared
    # 自动提取 {{var}} 占位符
    import re as _re
    return sorted(set(_re.findall(r'\{\{(\w+)\}\}', user_tpl)))


def _render_template(template: dict, question: str, answer: str, reference: str = "") -> tuple:
    """渲染 YAML 模板，返回 (system_prompt, user_prompt)"""
    user_tpl = template.get("user_prompt_template", "")
    # 构建变量替换映射
    var_map = {
        "question": question,
        "answer": answer,
        "reference": reference,
    }
    # 执行替换
    rendered = user_tpl
    for var_name, var_value in var_map.items():
        rendered = rendered.replace("{{" + var_name + "}}", var_value)
    # 检查未替换的变量
    import re as _re
    remaining = _re.findall(r'\{\{(\w+)\}\}', rendered)
    if remaining:
        # 用空字符串替换剩余变量，避免原样输出占位符
        for var in remaining:
            rendered = rendered.replace("{{" + var + "}}", "")
    return template.get("system_prompt", ""), rendered


def _parse_judge_output(output: str, schema: dict = None) -> Optional[Dict[str, Any]]:
    """解析 Judge 模型返回的 JSON 评分"""
    output = output.strip()
    if output.startswith("```"):
        match = re.search(r"```(?:json)?\s*(.*?)```", output, re.DOTALL)
        if match:
            output = match.group(1).strip()

    try:
        data = json.loads(output)
        if isinstance(data, dict):
            return data
    except Exception:
        pass

    # 回退：正则提取数字
    result = {}
    if schema:
        for key in schema.keys():
            pattern = rf'"{key}"\s*:\s*([0-9.]+|"[^"]*")'
            match = re.search(pattern, output)
            if match:
                val = match.group(1).strip('"')
                try:
                    result[key] = float(val) if "." in val else int(val)
                except ValueError:
                    result[key] = val
    else:
        # 无 schema 时提取单个分数
        numbers = re.findall(r"\b(\d+(?:\.\d+)?)\b", output)
        for num_str in numbers:
            val = float(num_str)
            if 1 <= val <= 5:
                result["score"] = val
                break

    return result if result else None


async def call_judge(judge_config: Dict[str, Any], system: str, prompt: str) -> str:
    """调用 Judge 模型获取输出"""
    adapter = OpenAIAdapter(
        api_base=judge_config.get("api_base"),
        api_key=judge_config.get("api_key"),
        model_name=judge_config.get("model_name"),
    )
    result = await adapter.predict([{"prompt": prompt, "system": system}])
    return result[0].get("output", "") if result else ""


def extract_score(output: str, min_val: float = 1.0, max_val: float = 5.0) -> Optional[float]:
    """从 Judge 输出中提取分数"""
    output = output.strip()

    # 尝试 JSON 解析
    if output.startswith("```"):
        match = re.search(r"```(?:json)?\s*(.*?)```", output, re.DOTALL)
        if match:
            output = match.group(1).strip()

    try:
        data = json.loads(output)
        if isinstance(data, dict):
            for k in ["score", "rating", "分数", "评分"]:
                if k in data:
                    return float(data[k])
        elif isinstance(data, (int, float)):
            return float(data)
    except Exception:
        pass

    # 正则提取数字
    numbers = re.findall(r"\b(\d+(?:\.\d+)?)\b", output)
    for num_str in numbers:
        val = float(num_str)
        if min_val <= val <= max_val:
            return val

    return None


def build_judge_prompt(dimension: str, criteria: str, question: str, answer: str, reference: str = "") -> str:
    """构建 Judge 评分 Prompt（回退方法，优先使用 YAML 模板）"""
    ref_section = f"\n参考答案：{reference}\n" if reference else ""
    return f"""请你作为专业的评测专家，对以下模型的回答进行评分。

评测维度：{dimension}
评分标准：{criteria}
评分范围：1-5 分（1=很差，3=一般，5=优秀）

用户问题：{question}{ref_section}
模型回答：{answer}

请只输出一个 JSON 对象，格式如下：
{{"score": 分数, "reason": "简要理由"}}
"""


async def run_judge_metric(
    parsed_results: List[Dict[str, Any]],
    judge_config: Dict[str, Any],
    dimension: str,
    criteria: str,
    sample_limit: int = 20,
    template_id: Optional[str] = None,
) -> Dict[str, float]:
    """通用 Judge 指标计算逻辑（优先使用 YAML 模板，回退到硬编码 prompt）"""
    if not parsed_results:
        return {dimension: 0.0}

    eval_samples = parsed_results[:sample_limit]

    # 尝试加载 YAML 模板
    template = None
    effective_template_id = template_id
    if not effective_template_id:
        # 通过调用栈推断 metric_id → template_id 映射
        # 由调用方显式传入更可靠
        pass

    if effective_template_id:
        template = _load_yaml_template(effective_template_id)

    # 如果找到了模板，走 YAML 路径（多维评分）
    if template:
        return await _run_with_template(eval_samples, judge_config, template, dimension)

    # 回退到硬编码 prompt 路径（单维评分）
    scores = []
    for item in eval_samples:
        pred = str(item.get("output", "")).strip()
        ref = item.get("reference", {})

        question = str(ref.get("question", ref.get("prompt", ref.get("instruction", ref.get("input", ""))))).strip()
        reference = str(ref.get("answer", ref.get("label", ref.get("output", "")))).strip()

        if not pred:
            continue

        prompt = build_judge_prompt(dimension, criteria, question, pred, reference)
        system = "你是一位严谨的模型评测专家。请严格按 JSON 格式输出评分结果。"

        try:
            output = await call_judge(judge_config, system, prompt)
            score = extract_score(output)
            if score is not None:
                scores.append(score)
        except Exception:
            continue

    if not scores:
        return {dimension: 0.0}

    return {
        dimension: round(sum(scores) / len(scores), 2),
        f"{dimension}_count": len(scores),
    }


async def _run_with_template(
    eval_samples: List[Dict[str, Any]],
    judge_config: Dict[str, Any],
    template: Dict[str, Any],
    fallback_dimension: str,
) -> Dict[str, float]:
    """使用 YAML 模板进行多维 Judge 评分"""
    schema = template.get("score_schema", {})
    # 需要评分的维度（排除 comment 等非数值维度）
    numeric_dims = {k: v for k, v in schema.items() if isinstance(v, dict) and v.get("type") in ("integer", "float", "number")}

    dim_scores: Dict[str, List[float]] = {dim: [] for dim in numeric_dims}

    for item in eval_samples:
        pred = str(item.get("output", "")).strip()
        ref = item.get("reference", {})

        question = _get_field(ref, ["question", "prompt", "instruction", "input", "text", "problem"])
        reference = _get_field(ref, ["answer", "label", "output", "completion", "canonical_solution", "references", "solution"])

        if not pred:
            continue

        system, prompt = _render_template(template, question, pred, reference)

        try:
            output = await call_judge(judge_config, system, prompt)
            parsed = _parse_judge_output(output, schema)
            if parsed:
                for dim in numeric_dims:
                    val = parsed.get(dim)
                    if isinstance(val, (int, float)):
                        dim_scores[dim].append(float(val))
        except Exception:
            continue

    # 汇总各维度平均分
    result = {}
    any_score = False
    for dim, vals in dim_scores.items():
        if vals:
            result[dim] = round(sum(vals) / len(vals), 2)
            any_score = True
        else:
            result[dim] = 0.0

    if not any_score:
        return {fallback_dimension: 0.0}

    # 同时保留一个综合分（所有维度的平均）
    all_vals = [v for vals in dim_scores.values() for v in vals]
    if all_vals:
        result[f"{fallback_dimension}_overall"] = round(sum(all_vals) / len(all_vals), 2)
        result[f"{fallback_dimension}_count"] = len(eval_samples)

    return result
