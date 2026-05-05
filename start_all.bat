@echo off
chcp 65001 > nul
title Harness 评测平台 - 启动脚本
echo ========================================
echo   Harness 评测平台 - 启动检查与修复
echo ========================================
echo.

cd /d "%~dp0"

echo [1/5] 检查 Python 环境...
python --version >nul 2>&1
if %errorlevel% neq 0 (
    echo   [错误] 未找到 Python，请先安装 Python 3.10+
    pause
    exit /b 1
)
echo   Python 环境正常

echo.
echo [2/5] 检查并安装 openpyxl...
python -c "import openpyxl" 2>nul
if %errorlevel% neq 0 (
    echo   正在安装 openpyxl...
    pip install openpyxl --break-system-packages
)
echo   openpyxl 就绪

echo.
echo [3/5] 检查 main.py 语法...
python diagnose.py
if %errorlevel% neq 0 (
    echo.
    echo   [错误] main.py 语法检查失败！请查看上方错误信息。
    pause
    exit /b 1
)

echo.
echo [4/5] 终止旧进程...
taskkill /f /im "node.exe" /fi "WINDOWTITLE eq *vite*" 2>nul
taskkill /f /im "python.exe" /fi "WINDOWTITLE eq *uvicorn*" 2>nul
timeout /t 2 /nobreak >nul
echo   旧进程已清理

echo.
echo [5/5] 启动服务...
echo.
echo   启动后端 (http://localhost:8000)...
start "Harness Backend" cmd /c "cd /d %~dp0backend && python -m uvicorn app.main:app --reload --port 8000"
timeout /t 3 /nobreak >nul
echo   启动前端 (http://localhost:5173)...
start "Harness Frontend" cmd /c "cd /d %~dp0frontend && npm run dev"
timeout /t 2 /nobreak >nul

echo.
echo ========================================
echo   启动完成！
echo   后端: http://localhost:8000/docs
echo   前端: http://localhost:5173
echo.
echo   如果页面仍然空白：
echo   1. 打开浏览器开发者工具 (F12) 查看 Console 标签页
echo   2. 查看 Network 标签页，检查 API 请求是否成功
echo   3. 确认两个窗口都已启动且没有报错
echo ========================================
echo.
pause
