import json
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List

from backend.app.db.database import get_db
from backend.app.db import models as db_models
from backend.app.schemas.schemas import ModelConfigCreate, ModelConfigResponse
from backend.app.models.factory import create_adapter
from backend.app.models.known_models import auto_fill_model_info

router = APIRouter(prefix="/api/models", tags=["models"])


@router.post("", response_model=ModelConfigResponse)
def create_model(config: ModelConfigCreate, db: Session = Depends(get_db)):
    data = config.model_dump()
    if data.get("extra_params") is not None:
        data["extra_params"] = json.dumps(data["extra_params"])

    # 自动获取模型参数（如果用户未提供且能识别出模型）
    if not data.get("model_info") and data.get("model_name"):
        auto_info = auto_fill_model_info(data["model_name"], data.get("adapter_type", ""), data.get("api_base"))
        if auto_info:
            data["model_info"] = json.dumps(auto_info)
    elif data.get("model_info") is not None:
        data["model_info"] = json.dumps(data["model_info"])

    db_model = db_models.ModelConfig(**data)
    db.add(db_model)
    db.commit()
    db.refresh(db_model)
    return db_model


@router.get("", response_model=List[ModelConfigResponse])
def list_models(purpose: str = None, db: Session = Depends(get_db)):
    query = db.query(db_models.ModelConfig)
    if purpose:
        query = query.filter(db_models.ModelConfig.purpose == purpose)
    return query.all()


@router.get("/{model_id}", response_model=ModelConfigResponse)
def get_model(model_id: int, db: Session = Depends(get_db)):
    model = db.query(db_models.ModelConfig).filter(db_models.ModelConfig.id == model_id).first()
    if not model:
        raise HTTPException(status_code=404, detail="Model not found")
    return model


@router.put("/{model_id}", response_model=ModelConfigResponse)
def update_model(model_id: int, config: ModelConfigCreate, db: Session = Depends(get_db)):
    model = db.query(db_models.ModelConfig).filter(db_models.ModelConfig.id == model_id).first()
    if not model:
        raise HTTPException(status_code=404, detail="Model not found")

    data = config.model_dump()

    # 如果 model_name 或 adapter_type 变更，且用户未手动提供 model_info，自动重新获取
    model_name_changed = data.get("model_name") and data.get("model_name") != model.model_name
    adapter_changed = data.get("adapter_type") and data.get("adapter_type") != model.adapter_type
    user_provided_info = data.get("model_info") is not None

    if not user_provided_info and (model_name_changed or adapter_changed):
        auto_info = auto_fill_model_info(data["model_name"], data.get("adapter_type", ""), data.get("api_base"))
        if auto_info:
            data["model_info"] = auto_info

    for key, value in data.items():
        if key == "extra_params" and value is not None:
            value = json.dumps(value)
        if key == "model_info" and value is not None:
            value = json.dumps(value)
        setattr(model, key, value)
    db.commit()
    db.refresh(model)
    return model


@router.delete("/{model_id}")
def delete_model(model_id: int, db: Session = Depends(get_db)):
    model = db.query(db_models.ModelConfig).filter(db_models.ModelConfig.id == model_id).first()
    if not model:
        raise HTTPException(status_code=404, detail="Model not found")
    db.delete(model)
    db.commit()
    return {"message": "Deleted"}


@router.post("/{model_id}/test")
async def test_model(model_id: int, db: Session = Depends(get_db)):
    """测试模型 API 连通性"""
    model = db.query(db_models.ModelConfig).filter(db_models.ModelConfig.id == model_id).first()
    if not model:
        raise HTTPException(status_code=404, detail="Model not found")

    adapter = create_adapter({
        "adapter_type": model.adapter_type,
        "api_base": model.api_base,
        "api_key": model.api_key,
        "model_name": model.model_name,
    })
    try:
        result = await adapter.predict([{"prompt": "Say hello"}])
        return {"status": "ok", "response": result[0].get("output", "")[:100]}
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Connection failed: {str(e)}")
