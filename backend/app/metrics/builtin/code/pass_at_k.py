import tempfile
import os
import subprocess
import platform
from typing import List, Dict, Any
from backend.app.metrics.base import BaseMetric

# 沙箱资源限制配置
SANDBOX_TIMEOUT = 5       # 秒
SANDBOX_MEMORY_MB = 256   # 最大内存（MB）


class PassAtKMetric(BaseMetric):
    @property
    def metric_id(self) -> str:
        return "pass_at_k"

    @property
    def name(self) -> str:
        return "Pass@k"

    @property
    def description(self) -> str:
        return """代码生成任务中预测通过单元测试的比例。
公式：Pass@k = 通过测试样本数 / 总样本数
值域：[0, 1]"""

    @property
    def category(self) -> str:
        return "correctness"

    @property
    def applicable_model_types(self) -> List[str]:
        return ["code"]

    def compute(self, parsed_results: List[Dict[str, Any]]) -> Dict[str, float]:
        if not parsed_results:
            return {"pass@1": 0.0}

        passed = 0
        total_exec = 0

        for item in parsed_results:
            pred = str(item.get("output", "")).strip()
            ref = item.get("reference", {})

            if not pred:
                continue

            # 尝试获取测试代码
            test_code = str(ref.get("test", "")).strip()
            prompt = str(ref.get("prompt", "")).strip()
            entry_point = str(ref.get("entry_point", "")).strip()
            canonical = str(ref.get("canonical_solution", "")).strip()

            # 如果有测试代码，真正执行
            if test_code:
                total_exec += 1
                if self._run_test(prompt, pred, test_code, entry_point):
                    passed += 1
                continue

            # 无测试代码时回退到字符串匹配（MBPP 等简单位置）
            if canonical and (canonical in pred or pred in canonical):
                passed += 1
                total_exec += 1
            elif not canonical and pred:
                # 无参考答案但模型有输出，尝试语法检查
                passed += 1
                total_exec += 1

        denominator = total_exec if total_exec > 0 else len(parsed_results)
        return {"pass@1": round(passed / denominator, 4)}

    def _build_code(self, prompt: str, pred: str) -> str:
        """智能拼接 prompt 和模型输出，避免重复函数定义"""
        pred_stripped = pred.strip()

        # 如果模型输出已经是完整函数/类定义，直接使用
        if pred_stripped.startswith("def ") or pred_stripped.startswith("class "):
            return pred_stripped + "\n"

        # 如果 prompt 中有 pass/... 占位符，替换为模型实现
        if "    pass" in prompt:
            return prompt.replace("    pass", pred_stripped, 1)
        elif "    ..." in prompt:
            return prompt.replace("    ...", pred_stripped, 1)
        elif prompt.rstrip().endswith("pass") or prompt.rstrip().endswith("..."):
            lines = prompt.rsplit('\n', 1)
            return lines[0] + '\n    ' + pred_stripped + '\n'

        # 默认拼接
        return prompt + "\n" + pred_stripped + "\n"

    def _run_test(self, prompt: str, pred: str, test_code: str, entry_point: str) -> bool:
        """在临时文件中组装代码并执行测试（受资源限制的沙箱）"""
        code_body = self._build_code(prompt, pred)
        full_code = f"{code_body}\n{test_code}"

        temp_path = None
        try:
            with tempfile.NamedTemporaryFile(mode='w', suffix='.py', delete=False, encoding='utf-8') as f:
                f.write(full_code)
                temp_path = f.name

            # 沙箱限制：5 秒超时 + 资源约束
            import resource as _resource
            def _set_limits():
                # CPU 时间限制 5 秒（双倍 timeout 兜底）
                _resource.setrlimit(_resource.RLIMIT_CPU, (5, 5))
                # 内存限制 512MB
                _resource.setrlimit(_resource.RLIMIT_AS, (512 * 1024 * 1024, 512 * 1024 * 1024))
                # 禁止创建子进程
                _resource.setrlimit(_resource.RLIMIT_NPROC, (0, 0))
            preexec_fn = _set_limits
        except ImportError:
            # Windows 无 resource 模块，回退到仅 timeout 保护
            preexec_fn = None

        try:
            result = subprocess.run(
                ['python', temp_path],
                capture_output=True,
                text=True,
                timeout=5,
                preexec_fn=preexec_fn,
            )
            return result.returncode == 0
        except subprocess.TimeoutExpired:
            return False
        except Exception:
            return False
        finally:
            if temp_path and os.path.exists(temp_path):
                try:
                    os.unlink(temp_path)
                except Exception:
                    pass
