import os
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base

# 优先从环境变量读取（Docker / 生产部署兼容），否则回退到本地路径
DATABASE_URL = os.environ.get("DATABASE_URL")

if not DATABASE_URL:
    # 本地开发：数据库放在项目根目录下的 data/ 文件夹
    # database.py 位于 backend/app/db/，向上 4 级到达项目根目录
    PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    DATABASE_DIR = os.path.join(PROJECT_ROOT, "data")
    os.makedirs(DATABASE_DIR, exist_ok=True)
    DATABASE_URL = f"sqlite:///{os.path.join(DATABASE_DIR, 'harness.db')}"

engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
