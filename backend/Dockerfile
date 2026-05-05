FROM python:3.11-slim

WORKDIR /app

# 安装系统依赖
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc g++ && \
    rm -rf /var/lib/apt/lists/*

# 复制依赖文件并安装
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 复制后端代码
COPY . .

# 复制 judge_prompts 目录（从项目根目录）
# 通过 volume 挂载或 COPY 指令处理

# 数据目录
RUN mkdir -p /app/data /app/datasets_cache /app/datasets_uploads

# 环境变量
ENV PYTHONPATH=/app/..
ENV PYTHONUNBUFFERED=1

EXPOSE 8000

CMD ["python", "-m", "uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000"]
