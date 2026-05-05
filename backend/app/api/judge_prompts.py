import os
import yaml
from datetime import datetime
from fastapi import APIRouter, HTTPException
from typing import List, Dict, Any

from backend.app.schemas.schemas import (
    JudgePromptTemplate, JudgePromptDetail, JudgePromptVersion
)
from backend.app.metrics.judge_utils import extract_template_variables, TEMPLATE_VARIABLE_REGISTRY

router = APIRouter(prefix="/api/judge-prompts", tags=["judge_prompts"])

PROMPTS_BUILTIN_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))),
    "judge_prompts", "builtin"
)
PROMPTS_CUSTOM_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))),
    "judge_prompts", "custom"
)


def _load_prompt_templates() -> List[Dict[str, Any]]:
    """扫描 builtin 和 custom 目录加载 YAML Prompt 模板"""
    templates = []
    for directory in [PROMPTS_BUILTIN_DIR, PROMPTS_CUSTOM_DIR]:
        if not os.path.exists(directory):
            continue
        for filename in os.listdir(directory):
            if not filename.endswith(".yaml") and not filename.endswith(".yml"):
                continue
            filepath = os.path.join(directory, filename)
            try:
                with open(filepath, "r", encoding="utf-8") as f:
                    data = yaml.safe_load(f)
                if isinstance(data, dict) and "id" in data:
                    templates.append(data)
                elif isinstance(data, list):
                    for item in data:
                        if isinstance(item, dict) and "id" in item:
                            templates.append(item)
            except Exception as e:
                print(f"Failed to load prompt template {filename}: {e}")
    return templates


def _save_prompt_template(data: Dict[str, Any]):
    """保存 Prompt 模板到 custom 目录"""
    os.makedirs(PROMPTS_CUSTOM_DIR, exist_ok=True)
    filepath = os.path.join(PROMPTS_CUSTOM_DIR, f"{data['id']}.yaml")
    with open(filepath, "w", encoding="utf-8") as f:
        yaml.dump(data, f, allow_unicode=True, sort_keys=False)


def _build_detail(t: Dict[str, Any]) -> Dict[str, Any]:
    """把原始模板数据包装成前端期望的 PromptFull 格式"""
    version = t.get("version", 1)
    return {
        "id": t["id"],
        "name": t.get("name", t["id"]),
        "description": t.get("description") or t.get("name", t["id"]),
        "applicable_model_types": t.get("applicable_model_types", []),
        "requires_judge": t.get("requires_judge", True),
        "current_version": version,
        "versions": [{
            "version": version,
            "name": t.get("name", t["id"]),
            "system_prompt": t.get("system_prompt", ""),
            "user_prompt_template": t.get("user_prompt_template", ""),
            "score_schema": t.get("score_schema", {}),
            "created_at": datetime.now().isoformat(),
        }]
    }


@router.get("", response_model=List[JudgePromptTemplate])
def list_prompt_templates(model_type: str = None):
    """列出所有 Judge Prompt 模板，可按模型类型过滤"""
    templates = _load_prompt_templates()
    if model_type:
        templates = [
            t for t in templates
            if model_type in t.get("applicable_model_types", []) or "all" in t.get("applicable_model_types", [])
        ]
    return [
        JudgePromptTemplate(
            id=t["id"],
            name=t.get("name", t["id"]),
            description=t.get("description") or t.get("name", t["id"]),
            version=t.get("version", 1),
            applicable_model_types=t.get("applicable_model_types", []),
            requires_judge=t.get("requires_judge", True),
            system_prompt=t.get("system_prompt", ""),
            user_prompt_template=t.get("user_prompt_template", ""),
            score_schema=t.get("score_schema", {}),
            variables=extract_template_variables(t),
        )
        for t in templates
    ]


@router.get("/{template_id}", response_model=JudgePromptDetail)
def get_prompt_template(template_id: str):
    """获取单个 Prompt 模板详情（包含版本历史）"""
    templates = _load_prompt_templates()
    for t in templates:
        if t.get("id") == template_id:
            return _build_detail(t)
    raise HTTPException(status_code=404, detail="Prompt template not found")


@router.get("/{template_id}/versions")
def get_prompt_versions(template_id: str):
    """获取 Prompt 模板版本列表"""
    detail = get_prompt_template(template_id)
    return detail["versions"]


@router.post("", response_model=JudgePromptDetail)
def create_prompt_template(data: Dict[str, Any]):
    """创建新的 Prompt 模板"""
    if not data.get("id") or not data.get("name"):
        raise HTTPException(status_code=400, detail="id and name are required")
    # 检查是否已存在
    templates = _load_prompt_templates()
    for t in templates:
        if t.get("id") == data["id"]:
            raise HTTPException(status_code=409, detail="Prompt template already exists")
    data.setdefault("version", 1)
    data.setdefault("requires_judge", True)
    data.setdefault("applicable_model_types", ["chat"])
    _save_prompt_template(data)
    return _build_detail(data)


@router.post("/{template_id}/versions")
def create_prompt_version(template_id: str, data: Dict[str, Any]):
    """为现有 Prompt 模板创建新版本"""
    templates = _load_prompt_templates()
    existing = None
    for t in templates:
        if t.get("id") == template_id:
            existing = t
            break
    if not existing:
        raise HTTPException(status_code=404, detail="Prompt template not found")

    # 更新字段
    if data.get("system_prompt"):
        existing["system_prompt"] = data["system_prompt"]
    if data.get("user_prompt_template"):
        existing["user_prompt_template"] = data["user_prompt_template"]
    if data.get("score_schema"):
        existing["score_schema"] = data["score_schema"]
    existing["version"] = existing.get("version", 1) + 1
    existing["name"] = data.get("name", existing.get("name", template_id))

    _save_prompt_template(existing)
    return _build_detail(existing)


@router.get("/variables/registry")
def get_variable_registry():
    """获取模板变量注册表（所有可用变量及其描述）"""
    return {
        "variables": [
            {"name": k, "description": v}
            for k, v in TEMPLATE_VARIABLE_REGISTRY.items()
        ],
        "usage": "在 user_prompt_template 中使用 {{变量名}} 语法引用变量，"
                 "系统会自动从数据集样本中提取对应字段的值。"
                 "标准变量：question/answer/reference/context/instruction/input/output"
    }


@router.get("/variables/usage")
def get_template_variable_usage():
    """扫描所有模板，报告各模板使用的变量"""
    templates = _load_prompt_templates()
    result = []
    for t in templates:
        vars_found = extract_template_variables(t)
        result.append({
            "template_id": t["id"],
            "template_name": t.get("name", t["id"]),
            "variables": [
                {"name": v, "description": TEMPLATE_VARIABLE_REGISTRY.get(v, "自定义变量")}
                for v in vars_found
            ],
        })
    return result
