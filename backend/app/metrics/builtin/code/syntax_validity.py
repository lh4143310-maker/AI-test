from typing import List, Dict, Any
from backend.app.metrics.base import BaseMetric
import ast


class SyntaxValidityMetric(BaseMetric):
    """语法有效性：检测 Python 代码是否能通过 AST 解析"""

    @property
    def metric_id(self) -> str:
        return "syntax_validity"

    @property
    def name(self) -> str:
        return "语法有效性"

    @property
    def description(self) -> str:
        return """Python 代码通过 AST 编译的通过率。
公式：SV = 语法正确样本数 / 总样本数
值域：[0, 1]"""

    @property
    def category(self) -> str:
        return "correctness"

    @property
    def applicable_model_types(self) -> List[str]:
        return ["code"]

    def compute(self, parsed_results: List[Dict[str, Any]]) -> Dict[str, float]:
        if not parsed_results:
            return {"syntax_validity": 0.0}

        valid = 0
        for item in parsed_results:
            pred = str(item.get("output", "")).strip()
            if not pred:
                continue

            try:
                ast.parse(pred)
                valid += 1
            except SyntaxError:
                pass

        return {"syntax_validity": round(valid / len(parsed_results), 4)}
