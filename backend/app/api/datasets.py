import os
import json
import uuid
from fastapi import APIRouter, HTTPException, UploadFile, File, Form
from typing import List

from backend.app.datasets.registry import list_datasets, get_dataset_info, list_datasets_for_model_type
from backend.app.schemas.schemas import DatasetInfo

router = APIRouter(prefix="/api/datasets", tags=["datasets"])

# 上传数据集存储目录
UPLOAD_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))), "datasets_uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)

META_FILE = os.path.join(UPLOAD_DIR, "_uploaded_meta.json")


def _load_uploaded_meta() -> List[dict]:
    if os.path.exists(META_FILE):
        with open(META_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return []


def _save_uploaded_meta(meta: List[dict]):
    with open(META_FILE, "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)


def _get_all_datasets() -> List[dict]:
    """合并内置数据集和上传数据集"""
    builtin = list_datasets()
    uploaded = _load_uploaded_meta()
    return builtin + uploaded


@router.get("", response_model=List[DatasetInfo])
def get_datasets(model_type: str = None):
    """列出所有数据集（内置 + 上传），标记是否适用于指定模型类型"""
    all_datasets = _get_all_datasets()
    return [
        DatasetInfo(
            name=ds["name"],
            source=ds.get("source", ds["name"]),
            subset=ds.get("subset"),
            version=ds.get("version", "uploaded"),
            license=ds.get("license", "private"),
            model_types=ds.get("model_types", ["chat", "reason", "code", "embedding", "multimodal"]),
            splits=ds.get("splits", ["test"]),
            description=ds.get("description", "用户上传的自定义数据集"),
            applicable=(model_type is None or model_type in ds.get("model_types", [])),
            requires_subset=ds.get("requires_subset", False),
        )
        for ds in all_datasets
    ]


@router.get("/{name}")
def get_dataset(name: str):
    """获取单个数据集的详细信息"""
    ds = get_dataset_info(name)
    if not ds:
        # 尝试从上传数据集中查找
        for uploaded in _load_uploaded_meta():
            if uploaded["name"] == name:
                return uploaded
        raise HTTPException(status_code=404, detail="Dataset not found")
    return ds


@router.post("/upload")
async def upload_dataset(
    file: UploadFile = File(...),
    name: str = Form(...),
    model_types: str = Form("chat,reason,code,embedding,multimodal"),
    description: str = Form(""),
):
    """上传自定义数据集文件（支持 .json, .jsonl, .csv）"""
    ext = os.path.splitext(file.filename or "")[1].lower()
    if ext not in (".json", ".jsonl", ".csv"):
        raise HTTPException(status_code=400, detail="仅支持 .json, .jsonl, .csv 格式")

    # 保存文件
    file_id = str(uuid.uuid4())
    save_path = os.path.join(UPLOAD_DIR, f"{file_id}{ext}")
    content = await file.read()
    with open(save_path, "wb") as f:
        f.write(content)

    # 解析样本数
    sample_count = 0
    try:
        text = content.decode("utf-8")
        if ext == ".jsonl":
            sample_count = sum(1 for line in text.strip().split("\n") if line.strip())
        elif ext == ".json":
            data = json.loads(text)
            sample_count = len(data) if isinstance(data, list) else 1
        elif ext == ".csv":
            lines = text.strip().split("\n")
            sample_count = max(0, len(lines) - 1)  # 去掉表头
    except Exception:
        sample_count = 0

    # 保存元数据
    meta = _load_uploaded_meta()
    # 如果同名已存在，先删除旧文件
    meta = [m for m in meta if m["name"] != name]
    meta.append({
        "name": name,
        "source": name,
        "version": "uploaded",
        "license": "private",
        "model_types": [t.strip() for t in model_types.split(",") if t.strip()],
        "splits": ["test"],
        "description": description or f"用户上传数据集，{sample_count} 条样本",
        "file_path": save_path,
        "original_name": file.filename,
        "format": ext.lstrip("."),
        "sample_count": sample_count,
    })
    _save_uploaded_meta(meta)

    return {"name": name, "sample_count": sample_count, "message": "上传成功"}


@router.delete("/{name}")
def delete_dataset(name: str):
    """删除上传的自定义数据集"""
    meta = _load_uploaded_meta()
    found = None
    for m in meta:
        if m["name"] == name:
            found = m
            break
    if not found:
        raise HTTPException(status_code=404, detail="Dataset not found")

    # 删除文件
    if os.path.exists(found.get("file_path", "")):
        os.remove(found["file_path"])

    meta = [m for m in meta if m["name"] != name]
    _save_uploaded_meta(meta)
    return {"message": "删除成功"}


@router.get("/{name}/samples")
def get_dataset_samples(name: str, split: str = "test", limit: int = 10, offset: int = 0):
    """获取数据集样本预览"""
    # 先从上传数据集中查找
    meta_list = _load_uploaded_meta()
    meta = None
    for m in meta_list:
        if m["name"] == name:
            meta = m
            break

    if meta:
        file_path = meta.get("file_path")
        if not file_path or not os.path.exists(file_path):
            raise HTTPException(status_code=404, detail="数据集文件不存在")
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                if meta.get("format") == "jsonl":
                    lines = [line.strip() for line in f if line.strip()]
                    samples = [json.loads(line) for line in lines[offset:offset + limit]]
                elif meta.get("format") == "json":
                    data = json.load(f)
                    if isinstance(data, list):
                        samples = data[offset:offset + limit]
                    else:
                        samples = [data]
                elif meta.get("format") == "csv":
                    import csv
                    reader = csv.DictReader(f)
                    rows = list(reader)
                    samples = rows[offset:offset + limit]
                else:
                    samples = []
            return {"samples": samples, "total": meta.get("sample_count", 0)}
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"解析数据集失败: {str(e)}")

    # 内置数据集
    ds = get_dataset_info(name)
    if not ds:
        raise HTTPException(status_code=404, detail="Dataset not found")
    try:
        from backend.app.datasets.loader import load_and_sample_dataset
        data = load_and_sample_dataset(ds["source"], split=split)
        total = len(data)
        samples = data[offset:offset + limit]
        # 把 numpy 等类型转为原生 Python 类型
        clean_samples = []
        for item in samples:
            clean_item = {k: (v.item() if hasattr(v, "item") else v) for k, v in item.items()}
            clean_samples.append(clean_item)
        return {"samples": clean_samples, "total": total}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"加载数据集失败: {str(e)}")


@router.get("/{name}/configs")
def get_dataset_configs(name: str):
    """获取需要子集选择的数据集可用配置列表（如 C-Eval 的学科）"""
    ds = get_dataset_info(name)
    if not ds:
        raise HTTPException(status_code=404, detail="Dataset not found")
    if not ds.get("requires_subset"):
        return {"configs": [], "message": "此数据集无需选择子集"}

    try:
        from datasets import get_dataset_config_names
        configs = get_dataset_config_names(ds["source"])
        return {"configs": configs}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取配置失败: {str(e)}")
