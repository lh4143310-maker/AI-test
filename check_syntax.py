"""Check main.py syntax"""
import ast, sys
try:
    with open('backend/app/main.py', 'r', encoding='utf-8') as f:
        source = f.read()
    ast.parse(source)
    print("OK: main.py syntax is valid")
except SyntaxError as e:
    print(f"SYNTAX ERROR: {e}")
    sys.exit(1)
