from fastapi import APIRouter
from typing import List

from backend.app.metrics.registry import metric_registry
from backend.app.schemas.schemas import MetricInfo

router = APIRouter(prefix="/api/metrics", tags=["metrics"])


@router.get("", response_model=List[MetricInfo])
def list_metrics(model_type: str = None):
    """列出所有已注册的指标插件，标记是否适用于指定模型类型"""
    all_metrics = metric_registry.list_metrics()
    return [
        MetricInfo(
            metric_id=m["metric_id"],
            name=m.get("name", m["metric_id"]),
            category=m.get("category", "general"),
            applicable_model_types=m.get("applicable_model_types", []),
            applicable_to_all=m.get("applicable_to_all", False),
            requires_judge=m.get("requires_judge", False),
            description=m.get("description"),
            applicable=(model_type is None or model_type in m.get("applicable_model_types", []) or m.get("applicable_to_all", False)),
        )
        for m in all_metrics
    ]


@router.get("/{metric_id}")
def get_metric(metric_id: str):
    """获取单个指标插件的详细信息"""
    metric = metric_registry.get_metric(metric_id)
    if not metric:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="Metric not found")
    return {
        "metric_id": metric.metric_id,
        "name": getattr(metric, "name", metric.metric_id),
        "description": getattr(metric, "description", None),
        "applicable_model_types": metric.applicable_model_types,
        "requires_judge": metric.requires_judge,
        "schema": getattr(metric, "score_schema", None),
    }
