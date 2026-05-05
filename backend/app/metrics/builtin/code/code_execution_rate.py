"""
代码执行率指标（code_execution_rate）

比 pass@k 更细粒度的代码评测指标：
- 统计生成的代码能跑过所有测试用例的样本比例
- pass@k 当前是"能跑过任一测试即算通过"，而 code_execution_rate 更严格

同时报告：
- execution_rate：能成功执行的样本比例（不抛异常）
- full_pass_rate：跑过全部测试用例的样本比例
- avg_pass_ratio：平均通过的测试用例比例
"""
from typing import List, Dict, Any
from backend.app.metrics.base import BaseMetric


class CodeExecutionRateMetric(BaseMetric):
    """代码执行率：更细粒度的代码评测指标"""

    @property
    def metric_id(self) -> str:
        return "code_execution_rate"

    @property
    def name(self) -> str:
        return "代码执行率"

    @property
    def description(self) -> str:
        return """代码执行率：比 pass@k 更细粒度的代码评测。
execution_rate：能成功执行的样本比例
full_pass_rate：跑过全部测试用例的样本比例
avg_pass_ratio：平均通过的测试用例比例"""

    @property
    def category(self) -> str:
        return "code"

    @property
    def applicable_model_types(self) -> List[str]:
        return ["code"]

    @property
    def applicable_to_all(self) -> bool:
        return True

    def compute(self, parsed_results: List[Dict[str, Any]], _judge_config=None) -> Dict[str, float]:
        if not parsed_results:
            return {"execution_rate": 0.0, "full_pass_rate": 0.0}

        total = 0
        executed = 0
        full_pass = 0
        pass_ratios = []

        for item in parsed_results:
            metadata = item.get("metadata", {})
            ref = item.get("reference", {})

            # 获取执行结果
            # pass_at_k.py 的 _run_test() 会把结果写入 metadata
            exec_result = metadata.get("test_result")
            if exec_result is None:
                # 回退：从 output 字段推断
                output = str(item.get("output", "")).strip()
                if not output:
                    total += 1
                    continue

                # 尝试执行代码
                exec_result = self._try_execute(output, ref)

            total += 1

            if exec_result is None:
                continue

            # 解析执行结果
            if isinstance(exec_result, dict):
                passed = exec_result.get("passed", 0)
                total_tests = exec_result.get("total", 0)
                error = exec_result.get("error")

                if error is None and total_tests > 0:
                    executed += 1
                    ratio = passed / total_tests
                    pass_ratios.append(ratio)
                    if passed == total_tests:
                        full_pass += 1
                elif error is None:
                    executed += 1
                    pass_ratios.append(1.0)
                    full_pass += 1
            elif isinstance(exec_result, bool):
                if exec_result:
                    executed += 1
                    full_pass += 1
                    pass_ratios.append(1.0)
                else:
                    executed += 1
                    pass_ratios.append(0.0)

        if total == 0:
            return {"execution_rate": 0.0, "full_pass_rate": 0.0}

        avg_pass = sum(pass_ratios) / len(pass_ratios) if pass_ratios else 0.0

        return {
            "execution_rate": round(executed / total, 4),
            "full_pass_rate": round(full_pass / total, 4),
            "avg_pass_ratio": round(avg_pass, 4),
            "n_samples": total,
            "n_executed": executed,
            "n_full_pass": full_pass,
        }

    def _try_execute(self, code: str, ref: dict) -> dict:
        """尝试执行代码并返回测试结果（受资源限制的沙箱）"""
        test_code = ref.get("test", ref.get("test_code", ref.get("tests", "")))
        if not test_code:
            return None

        import subprocess
        import tempfile
        import os

        # 拼接代码
        full_code = self._build_code(code, test_code)

        with tempfile.NamedTemporaryFile(mode='w', suffix='.py', delete=False, encoding='utf-8') as f:
            f.write(full_code)
            temp_path = f.name

        # 沙箱限制（Linux 可用 resource 模块，Windows 回退到仅 timeout）
        preexec_fn = None
        try:
            import resource as _resource
            def _set_limits():
                _resource.setrlimit(_resource.RLIMIT_CPU, (5, 5))
                _resource.setrlimit(_resource.RLIMIT_AS, (512 * 1024 * 1024, 512 * 1024 * 1024))
                _resource.setrlimit(_resource.RLIMIT_NPROC, (0, 0))
            preexec_fn = _set_limits
        except ImportError:
            pass

        try:
            result = subprocess.run(
                ['python', temp_path],
                capture_output=True, text=True, timeout=5,
                preexec_fn=preexec_fn,
            )
            if result.returncode == 0:
                return {"passed": 1, "total": 1, "error": None}
            else:
                return {"passed": 0, "total": 1, "error": result.stderr[:200]}
        except subprocess.TimeoutExpired:
            return {"passed": 0, "total": 1, "error": "timeout"}
        except Exception as e:
            return None
        finally:
            try:
                os.unlink(temp_path)
            except Exception:
                pass

    def _build_code(self, code: str, test_code: str) -> str:
        """拼接模型输出和测试代码"""
        # 如果代码以 def/class 开头，说明是函数定义
        lines = code.strip().split('\n')
        first_line = lines[0].strip() if lines else ""

        if first_line.startswith(('def ', 'class ')):
            # 替换 pass 占位符
            body = code.replace('pass', '    pass') if 'pass' in code and code.strip().endswith('pass') else code
            return f"{body}\n\n{test_code}"
        else:
            return f"{code}\n\n{test_code}"
