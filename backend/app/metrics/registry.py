import os
import importlib
import inspect
from typing import Dict, List, Type
from backend.app.metrics.base import BaseMetric

METRICS_BUILTIN_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "builtin")
METRICS_CUSTOM_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "custom")


class MetricRegistry:
    def __init__(self):
        self._metrics: Dict[str, BaseMetric] = {}
        self._discover_metrics()

    def _discover_metrics(self):
        """扫描 builtin 和 custom 目录，自动注册指标插件"""
        # 扫描 builtin 子目录
        for category in ["general", "chat", "code", "embedding", "multimodal", "judge", "quality"]:
            category_dir = os.path.join(METRICS_BUILTIN_DIR, category)
            if not os.path.exists(category_dir):
                continue
            self._scan_dir(category_dir, f"backend.app.metrics.builtin.{category}")

        # 扫描 custom 目录
        if os.path.exists(METRICS_CUSTOM_DIR):
            self._scan_dir(METRICS_CUSTOM_DIR, "backend.app.metrics.custom")

    def _scan_dir(self, directory: str, package: str):
        for filename in os.listdir(directory):
            if not filename.endswith(".py") or filename.startswith("_"):
                continue
            module_name = filename[:-3]
            try:
                module = importlib.import_module(f"{package}.{module_name}")
                for name, obj in inspect.getmembers(module):
                    if inspect.isclass(obj) and issubclass(obj, BaseMetric) and obj is not BaseMetric:
                        metric_instance = obj()
                        self._metrics[metric_instance.metric_id] = metric_instance
            except Exception as e:
                print(f"Failed to load metric module {module_name}: {e}")

    def get_metric(self, metric_id: str) -> BaseMetric:
        return self._metrics.get(metric_id)

    def list_metrics(self) -> List[Dict]:
        return [
            {
                "metric_id": m.metric_id,
                "name": getattr(m, "name", m.metric_id),
                "description": getattr(m, "description", ""),
                "category": m.category,
                "applicable_model_types": m.applicable_model_types,
                "applicable_to_all": m.applicable_to_all,
                "requires_judge": m.requires_judge,
            }
            for m in self._metrics.values()
        ]

    def get_metrics_for_model_type(self, model_type: str) -> List[BaseMetric]:
        return [
            m for m in self._metrics.values()
            if model_type in m.applicable_model_types or m.applicable_to_all
        ]


# 全局单例
metric_registry = MetricRegistry()
