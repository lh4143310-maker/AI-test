"""Harness 诊断脚本 — 检查语法、导入、API 端点"""
import sys, os

print("=" * 60)
print("Harness 诊断工具")
print("=" * 60)

# 1. 语法检查
print("\n[1/4] 检查 main.py 语法...")
try:
    import ast
    with open(os.path.join(os.path.dirname(__file__), 'backend', 'app', 'main.py'), 'r', encoding='utf-8') as f:
        source = f.read()
    ast.parse(source)
    print("   ✅ main.py 语法正确")
except SyntaxError as e:
    print(f"   ❌ 语法错误: {e}")
    sys.exit(1)

# 2. 检查 openpyxl
print("\n[2/4] 检查依赖...")
try:
    import openpyxl
    print("   ✅ openpyxl 已安装")
except ImportError:
    print("   ⚠️  openpyxl 未安装，运行: pip install openpyxl")

try:
    import fastapi
    print("   ✅ fastapi 已安装")
except ImportError:
    print("   ❌ fastapi 未安装")

try:
    import uvicorn
    print("   ✅ uvicorn 已安装")
except ImportError:
    print("   ❌ uvicorn 未安装")

# 3. 尝试导入 main 模块
print("\n[3/4] 尝试导入 main 模块...")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'backend'))
try:
    from app import main as main_module
    print(f"   ✅ main 模块导入成功 (version: {main_module.app.version})")
except Exception as e:
    print(f"   ❌ 导入失败: {type(e).__name__}: {e}")
    import traceback
    traceback.print_exc()
    sys.exit(1)

# 4. 检查关键端点
print("\n[4/4] 检查关键数据...")
print(f"   - prompts_db 条目: {len(main_module.prompts_db)}")
for pid in main_module.prompts_db:
    p = main_module.prompts_db[pid]
    print(f"     * {pid}: v{p['current_version']}, {len(p['versions'])} 个版本")
print(f"   - 预置数据集: {len(main_module._PRETTY_DATASETS)}")
print(f"   - 预置指标: {len(main_module._PRETTY_METRICS)}")
print(f"   - 预置模型: {len(main_module.models_db)}")
print(f"   - 上传数据集: {len(main_module.uploaded_datasets_db)}")
print(f"   - 测试是否可正常访问: _now_iso() = {main_module._now_iso()}")

print("\n" + "=" * 60)
print("✅ 诊断通过！后端应该可以正常启动")
print("   启动命令: cd backend && uvicorn app.main:app --reload --port 8000")
print("=" * 60)
