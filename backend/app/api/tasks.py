import uuid
import json
import asyncio
from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from sqlalchemy.orm import Session
from typing import List

from backend.app.db.database import get_db
from backend.app.db import models as db_models
from backend.app.schemas.schemas import EvalTaskCreate, EvalTaskResponse, WeightConfig
from backend.app.core.harness_graph import run_evaluation
from backend.app.core.nodes import cancel_flags
from backend.app.core.state import HarnessState

router = APIRouter(prefix="/api/tasks", tags=["tasks"])


@router.post("", response_model=EvalTaskResponse)
async def create_task(task_data: EvalTaskCreate, background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    """创建评测任务并触发 LangGraph 流水线"""
    task_id = str(uuid.uuid4())

    # 校验 Judge 模型隔离约束
    model_config = db.query(db_models.ModelConfig).filter(db_models.ModelConfig.id == task_data.model_config_id).first()
    if not model_config:
        raise HTTPException(status_code=404, detail="Model config not found")

    judge_model_config = None
    if task_data.judge_model_config_id:
        judge_model_config = db.query(db_models.ModelConfig).filter(
            db_models.ModelConfig.id == task_data.judge_model_config_id
        ).first()
        if not judge_model_config:
            raise HTTPException(status_code=404, detail="Judge model config not found")

        # Judge/被测模型隔离校验
        if model_config.api_base == judge_model_config.api_base and model_config.model_name == judge_model_config.model_name:
            raise HTTPException(status_code=400, detail="Judge model and target model cannot be the same endpoint")

    # 获取数据集信息
    from backend.app.datasets.registry import get_dataset_info
    ds_info = get_dataset_info(task_data.dataset_config.name)
    if not ds_info:
        raise HTTPException(status_code=404, detail="Dataset not found")

    # 校验 requires_subset 数据集必须提供 subset
    if ds_info.get("requires_subset") and not task_data.dataset_config.subset:
        raise HTTPException(
            status_code=400,
            detail=f"数据集 '{task_data.dataset_config.name}' 需要选择子集（如学科），请在向导中选择 subset"
        )

    # 创建数据库记录
    db_task = db_models.EvalTask(
        task_id=task_id,
        model_config_id=task_data.model_config_id,
        judge_model_config_id=task_data.judge_model_config_id,
        dataset_name=task_data.dataset_config.name,
        dataset_source=ds_info.get("source", ""),
        dataset_version=ds_info.get("version"),
        dataset_sample_config=json.dumps(task_data.dataset_config.sample_config.model_dump()),
        metric_plugins=json.dumps(task_data.metric_plugins),
        judge_prompt_templates=json.dumps(task_data.judge_prompt_templates or []),
        few_shot_config=json.dumps(task_data.few_shot_config.model_dump()) if task_data.few_shot_config else None,
        enable_llm_analysis=1 if task_data.enable_llm_analysis else 0,
        status="pending",
        progress=0,
    )
    db.add(db_task)
    db.commit()
    db.refresh(db_task)

    # 在后台启动 LangGraph 流水线
    background_tasks.add_task(_run_task_background, task_id, task_data, model_config, judge_model_config, ds_info)

    return db_task


async def _run_task_background(task_id: str, task_data: EvalTaskCreate, model_config, judge_model_config, ds_info):
    """后台运行评测任务"""
    # 初始化取消标志
    cancel_flags[task_id] = asyncio.Event()

    initial_state: HarnessState = {
        "task_id": task_id,
        "model_config": {
            "api_base": model_config.api_base,
            "api_key": model_config.api_key,
            "model_name": model_config.model_name,
            "model_type": model_config.model_type,
            "extra_params": json.loads(model_config.extra_params or "{}"),
        },
        "judge_model_config": None,
        "dataset_config": {
            "name": ds_info.get("source", task_data.dataset_config.name),
            "subset": ds_info.get("subset") or task_data.dataset_config.subset,
            "split": task_data.dataset_config.split,
            "sample_config": task_data.dataset_config.sample_config.model_dump(),
        },
        "metric_plugins": task_data.metric_plugins,
        "judge_prompt_templates": task_data.judge_prompt_templates or [],
        "few_shot_config": task_data.few_shot_config.model_dump() if task_data.few_shot_config else None,
        "enable_llm_analysis": task_data.enable_llm_analysis,
        "dataset": [],
        "predictions": [],
        "parsed_results": [],
        "scores": {},
        "analysis_text": None,
        "current_node": "load_data",
        "error_message": None,
    }

    if judge_model_config:
        initial_state["judge_model_config"] = {
            "api_base": judge_model_config.api_base,
            "api_key": judge_model_config.api_key,
            "model_name": judge_model_config.model_name,
        }

    try:
        result = await run_evaluation(initial_state)
    except Exception as e:
        # 更新失败状态（但如果用户已取消则不覆盖）
        from backend.app.db.database import SessionLocal
        db = SessionLocal()
        task = db.query(db_models.EvalTask).filter(db_models.EvalTask.task_id == task_id).first()
        if task and task.status != "cancelled":
            task.status = "failed"
            task.error_message = str(e)
            db.commit()
        db.close()
    finally:
        # 清理取消标志
        cancel_flags.pop(task_id, None)


@router.get("", response_model=List[EvalTaskResponse])
def list_tasks(status: str = None, db: Session = Depends(get_db)):
    query = db.query(db_models.EvalTask)
    if status:
        query = query.filter(db_models.EvalTask.status == status)
    tasks = query.order_by(db_models.EvalTask.created_at.desc()).all()

    # 批量获取模型配置
    model_ids = [t.model_config_id for t in tasks if t.model_config_id]
    configs = {}
    if model_ids:
        for cfg in db.query(db_models.ModelConfig).filter(db_models.ModelConfig.id.in_(model_ids)).all():
            configs[cfg.id] = cfg

    # 组装响应
    result = []
    for t in tasks:
        item = EvalTaskResponse.model_validate(t)
        cfg = configs.get(t.model_config_id)
        if cfg and cfg.model_info:
            try:
                item.model_info = json.loads(cfg.model_info) if isinstance(cfg.model_info, str) else cfg.model_info
            except Exception:
                pass
        result.append(item)
    return result


@router.get("/{task_id}", response_model=EvalTaskResponse)
def get_task(task_id: str, db: Session = Depends(get_db)):
    task = db.query(db_models.EvalTask).filter(db_models.EvalTask.task_id == task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    return task


@router.delete("/{task_id}")
def delete_task(task_id: str, db: Session = Depends(get_db)):
    task = db.query(db_models.EvalTask).filter(db_models.EvalTask.task_id == task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    db.delete(task)
    db.commit()
    return {"message": "Deleted"}


@router.post("/{task_id}/rerun")
async def rerun_task(task_id: str, background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    """重新运行任务"""
    old_task = db.query(db_models.EvalTask).filter(db_models.EvalTask.task_id == task_id).first()
    if not old_task:
        raise HTTPException(status_code=404, detail="Task not found")

    # 创建新任务，复制配置
    new_task_id = str(uuid.uuid4())
    new_task = db_models.EvalTask(
        task_id=new_task_id,
        model_config_id=old_task.model_config_id,
        judge_model_config_id=old_task.judge_model_config_id,
        dataset_name=old_task.dataset_name,
        dataset_source=old_task.dataset_source,
        dataset_version=old_task.dataset_version,
        dataset_sample_config=old_task.dataset_sample_config,
        metric_plugins=old_task.metric_plugins,
        judge_prompt_templates=old_task.judge_prompt_templates,
        few_shot_config=old_task.few_shot_config,
        weight_config=old_task.weight_config,
        enable_llm_analysis=old_task.enable_llm_analysis,
        status="pending",
        progress=0,
    )
    db.add(new_task)
    db.commit()
    db.refresh(new_task)

    # 触发后台执行
    from backend.app.datasets.registry import get_dataset_info
    ds_info = get_dataset_info(old_task.dataset_name)
    if not ds_info:
        raise HTTPException(status_code=404, detail="Original dataset not found")

    model_config = db.query(db_models.ModelConfig).filter(db_models.ModelConfig.id == old_task.model_config_id).first()
    judge_model_config = None
    if old_task.judge_model_config_id:
        judge_model_config = db.query(db_models.ModelConfig).filter(db_models.ModelConfig.id == old_task.judge_model_config_id).first()

    # 从 old_task 重建 EvalTaskCreate（避免脆弱的临时类）
    sample_config_data = json.loads(old_task.dataset_sample_config or '{}')
    from backend.app.schemas.schemas import DatasetSampleConfig, DatasetConfig, FewShotConfig

    few_shot_config = None
    _fsc_raw = getattr(old_task, 'few_shot_config', None)
    if _fsc_raw:
        try:
            few_shot_config = FewShotConfig.model_validate(json.loads(_fsc_raw))
        except Exception:
            pass

    task_data = EvalTaskCreate(
        model_config_id=old_task.model_config_id,
        judge_model_config_id=old_task.judge_model_config_id,
        dataset_config=DatasetConfig(
            name=old_task.dataset_name,
            subset=ds_info.get("subset"),
            split="test",
            sample_config=DatasetSampleConfig(**sample_config_data),
        ),
        metric_plugins=json.loads(old_task.metric_plugins or '[]'),
        judge_prompt_templates=json.loads(old_task.judge_prompt_templates or '[]'),
        few_shot_config=few_shot_config,
        enable_llm_analysis=bool(old_task.enable_llm_analysis),
    )

    background_tasks.add_task(_run_task_background, new_task_id, task_data, model_config, judge_model_config, ds_info)
    return {"new_task_id": new_task_id, "message": "Task rerun started"}


@router.post("/{task_id}/cancel")
def cancel_task(task_id: str, db: Session = Depends(get_db)):
    """取消正在运行的评测任务"""
    task = db.query(db_models.EvalTask).filter(db_models.EvalTask.task_id == task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    if task.status != "running":
        return {"status": "not_running", "message": "Task is not running"}

    if task_id in cancel_flags:
        cancel_flags[task_id].set()
        task.status = "cancelled"
        db.commit()
        return {"status": "cancelling"}
    return {"status": "not_found", "message": "Cancel flag not found"}


@router.get("/{task_id}/weights")
def get_task_weights(task_id: str, db: Session = Depends(get_db)):
    """获取任务的权重配置"""
    task = db.query(db_models.EvalTask).filter(db_models.EvalTask.task_id == task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    if task.weight_config:
        try:
            return json.loads(task.weight_config)
        except Exception:
            pass
    return {"weights": [], "normalize_method": "minmax"}


@router.put("/{task_id}/weights")
def update_task_weights(task_id: str, data: WeightConfig, db: Session = Depends(get_db)):
    """更新任务的权重配置"""
    task = db.query(db_models.EvalTask).filter(db_models.EvalTask.task_id == task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    task.weight_config = json.dumps(data.model_dump())
    db.commit()
    return data
