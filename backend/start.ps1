# 启动 LLM Evaluation Harness 后端服务
$scriptPath = Split-Path -Parent $MyInvocation.MyCommand.Definition
$env:PYTHONPATH = $scriptPath
. $scriptPath\.venv\Scripts\python.exe -m uvicorn main:app --host 0.0.0.0 --port 8000 --reload
