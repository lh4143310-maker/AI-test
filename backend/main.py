import sys
from pathlib import Path
# 将项目根目录加入 sys.path，以支持 backend 包导入
# 去重：避免与 PYTHONPATH 环境变量叠加导致重复
_project_root = str(Path(__file__).parent.parent.resolve())
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.app.db.database import engine, Base
from backend.app.api import models, tasks, results, metrics, datasets, judge_prompts

# 创建数据库表
Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="LLM Evaluation Harness",
    description="基于 LangGraph 的大模型评测调度底座",
    version="0.1.0",
)

# CORS 配置
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 注册路由（注意顺序：results 的路由如 /{task_id}/results 应在 tasks 的 /{task_id} 之前注册）
app.include_router(results.router)
app.include_router(results.compare_router)
app.include_router(models.router)
app.include_router(tasks.router)
app.include_router(metrics.router)
app.include_router(datasets.router)
app.include_router(judge_prompts.router)


@app.get("/")
def root():
    return {"message": "LLM Evaluation Harness API is running"}


@app.get("/health")
def health_check():
    return {"status": "ok"}
