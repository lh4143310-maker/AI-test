import time
import asyncio
from typing import List, Dict, Any
from backend.app.models.adapter import BaseModelAdapter
import httpx
import logging

logger = logging.getLogger(__name__)

# 重试配置（与 OpenAIAdapter 对齐）
MAX_RETRIES = 3
RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}
BASE_DELAY = 1.0


class OllamaAdapter(BaseModelAdapter):
    """Ollama 原生 API 适配器（使用 /api/chat），含指数退避重试"""

    @property
    def adapter_type(self) -> str:
        return "ollama"

    async def predict(self, inputs: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        results = []
        client = httpx.AsyncClient(
            base_url=self.api_base or "http://localhost:11434",
            timeout=120.0
        )

        for item in inputs:
            start_time = time.time()
            last_error = None
            for attempt in range(MAX_RETRIES + 1):
                try:
                    messages = self._build_messages(item)
                    payload: Dict[str, Any] = {
                        "model": self.model_name or "llama2",
                        "messages": messages,
                        "stream": False,
                    }

                    # 将 extra_params 映射到 Ollama options
                    options = {}
                    for k, v in self.extra_params.items():
                        if k in ("temperature", "top_p", "top_k", "num_predict", "num_ctx", "seed"):
                            options[k] = v
                        else:
                            payload[k] = v
                    if options:
                        payload["options"] = options

                    response = await client.post("/api/chat", json=payload)

                    # 限流/服务端错误自动重试
                    if response.status_code in RETRYABLE_STATUS_CODES and attempt < MAX_RETRIES:
                        delay = BASE_DELAY * (2 ** attempt)
                        retry_after = response.headers.get("retry-after")
                        if retry_after:
                            try:
                                delay = float(retry_after)
                            except ValueError:
                                pass
                        logger.warning(f"Ollama API error ({response.status_code}), retry {attempt+1}/{MAX_RETRIES} after {delay:.1f}s")
                        await asyncio.sleep(delay)
                        continue

                    response.raise_for_status()
                    data = response.json()
                    content = data.get("message", {}).get("content", "")
                    latency = round(time.time() - start_time, 3)

                    # 映射 Ollama 原生字段到标准 token 元数据
                    # Ollama /api/chat 返回 prompt_eval_count 和 eval_count
                    prompt_tokens = data.get("prompt_eval_count", 0)
                    completion_tokens = data.get("eval_count", 0)

                    results.append({
                        "output": content,
                        "metadata": {
                            "model": self.model_name,
                            "done": data.get("done", False),
                            "latency": latency,
                            "prompt_tokens": prompt_tokens,
                            "completion_tokens": completion_tokens,
                            "total_tokens": prompt_tokens + completion_tokens,
                            "eval_count": completion_tokens,  # 保留兼容
                        }
                    })
                    break  # 成功，跳出重试循环

                except httpx.HTTPStatusError as e:
                    last_error = e
                    if e.response.status_code in RETRYABLE_STATUS_CODES and attempt < MAX_RETRIES:
                        delay = BASE_DELAY * (2 ** attempt)
                        logger.warning(f"Ollama HTTP {e.response.status_code}, retry {attempt+1}/{MAX_RETRIES} after {delay:.1f}s")
                        await asyncio.sleep(delay)
                        continue
                    # 不可重试的 HTTP 错误，提取 API 原始错误信息
                    error_body = ""
                    try:
                        error_body = e.response.text
                    except Exception:
                        pass
                    error_msg = str(e)
                    if error_body:
                        error_msg = f"{error_msg} | API response: {error_body[:500]}"
                    logger.error(f"Fatal HTTP error for Ollama model '{self.model_name}': {error_msg}")
                    results.append({"output": "", "metadata": {"error": error_msg, "http_status": e.response.status_code}})
                    break

                except (httpx.ConnectError, httpx.ReadTimeout, httpx.ConnectTimeout) as e:
                    last_error = e
                    if attempt < MAX_RETRIES:
                        delay = BASE_DELAY * (2 ** attempt)
                        logger.warning(f"Ollama connection error ({type(e).__name__}), retry {attempt+1}/{MAX_RETRIES} after {delay:.1f}s")
                        await asyncio.sleep(delay)
                        continue
                    results.append({"output": "", "metadata": {"error": str(e)}})
                    break

                except Exception as e:
                    results.append({"output": "", "metadata": {"error": str(e)}})
                    break
            else:
                # 所有重试都失败
                results.append({"output": "", "metadata": {"error": f"All {MAX_RETRIES} retries failed: {last_error}"}})

        await client.aclose()
        return results

    def _build_messages(self, item: Dict[str, Any]) -> List[Dict[str, str]]:
        """根据数据集样本构建 ChatCompletion messages（含 few-shot 支持）

        支持的格式：
        - 标准 prompt/question/instruction/messages 字段
        - 多选题：choices（MMLU）、mc1_targets.choices（TruthfulQA）
        - 二选一：option1/option2（WinoGrande）、sol1/sol2（二选一数据集）
        - 阅读理解：passage/context + question（BoolQ/SQuAD）
        - 代码生成：text（MBPP）、prompt（HumanEval）
        """
        messages = []
        system = item.get("system")
        if system:
            messages.append({"role": "system", "content": system})

        # 注入 few-shot 示例
        if self.few_shot_examples:
            for ex in self.few_shot_examples:
                messages.append({"role": "user", "content": ex["user"]})
                messages.append({"role": "assistant", "content": ex["assistant"]})

        # ---- 多选题：提取 choices（支持顶层与嵌套）----
        choices = item.get("choices")
        if not choices:
            mc1 = item.get("mc1_targets", {})
            if isinstance(mc1, dict) and mc1.get("choices"):
                choices = mc1["choices"]

        if choices and isinstance(choices, list) and len(choices) > 0:
            labels = [chr(ord('A') + i) for i in range(len(choices))]
            choice_lines = "\n".join(f"{label}. {choice}" for label, choice in zip(labels, choices))

            question = item.get("question") or item.get("prompt") or item.get("instruction") or ""
            if not question and "messages" in item:
                for msg in reversed(item["messages"]):
                    if msg.get("role") == "user":
                        question = msg.get("content", "")
                        break

            if not system:
                messages.append({
                    "role": "system",
                    "content": (
                        "You are answering a multiple-choice question. "
                        "Respond with ONLY the letter of the correct answer (e.g., 'A', 'B', 'C', 'D'). "
                        "Do not include any explanation or additional text."
                    )
                })

            messages.append({"role": "user", "content": f"{question}\n\n{choice_lines}"})
            return messages

        # ---- 二选一格式：WinoGrande（sentence + option1/option2）----
        option1 = item.get("option1")
        option2 = item.get("option2")
        sentence = item.get("sentence")
        if option1 and option2 and sentence:
            choice_lines = f"A. {option1}\nB. {option2}"
            if not system:
                messages.append({
                    "role": "system",
                    "content": (
                        "You are answering a two-option question. "
                        "Respond with ONLY the letter of the correct option ('A' or 'B'). "
                        "Do not include any explanation or additional text."
                    )
                })
            messages.append({"role": "user", "content": f"{sentence}\n\nWhich option correctly fills the blank?\n\n{choice_lines}"})
            return messages

        # ---- 四选一格式：C-Eval（question + A/B/C/D 独立字段）----
        q_c_eval = item.get("question")
        a_ceval = item.get("A")
        b_ceval = item.get("B")
        c_ceval = item.get("C")
        d_ceval = item.get("D")
        if q_c_eval and a_ceval and b_ceval:
            choice_parts = [f"A. {a_ceval}", f"B. {b_ceval}"]
            if c_ceval:
                choice_parts.append(f"C. {c_ceval}")
            if d_ceval:
                choice_parts.append(f"D. {d_ceval}")
            choice_lines = "\n".join(choice_parts)
            if not system:
                messages.append({
                    "role": "system",
                    "content": (
                        "You are answering a multiple-choice question. "
                        "Respond with ONLY the letter of the correct answer (e.g., 'A', 'B', 'C', 'D'). "
                        "Do not include any explanation or additional text."
                    )
                })
            messages.append({"role": "user", "content": f"{q_c_eval}\n\n{choice_lines}"})
            return messages

        # ---- 二选一格式：goal + sol1/sol2 ----
        goal = item.get("goal")
        sol1 = item.get("sol1")
        sol2 = item.get("sol2")
        if goal and sol1 and sol2:
            choice_lines = f"A. {sol1}\nB. {sol2}"
            if not system:
                messages.append({
                    "role": "system",
                    "content": (
                        "You are answering a two-option question. "
                        "Respond with ONLY the letter of the correct solution ('A' or 'B'). "
                        "Do not include any explanation or additional text."
                    )
                })
            messages.append({"role": "user", "content": f"{goal}\n\nWhich solution is correct?\n\n{choice_lines}"})
            return messages

        # ---- 阅读理解：BoolQ / SQuAD（passage/context + question）----
        passage = item.get("passage") or item.get("context", "")
        question = item.get("question")
        if passage and question:
            # BoolQ 增加系统指令引导 True/False
            answer_field = item.get("answer")
            if isinstance(answer_field, bool) and not system:
                messages.append({
                    "role": "system",
                    "content": (
                        "You are answering a yes/no question based on the provided passage. "
                        "Respond with ONLY 'True' or 'False'. "
                        "Do not include any explanation or additional text."
                    )
                })
            messages.append({"role": "user", "content": f"Passage:\n{passage}\n\nQuestion: {question}"})
            return messages

        if "prompt" in item:
            messages.append({"role": "user", "content": item["prompt"]})
        elif "question" in item:
            messages.append({"role": "user", "content": item["question"]})
        elif "instruction" in item:
            messages.append({"role": "user", "content": item["instruction"]})
        elif "text" in item:
            # MBPP / 代码生成任务
            messages.append({"role": "user", "content": item["text"]})
        elif "messages" in item:
            messages.extend(item["messages"])
        else:
            messages.append({"role": "user", "content": str(item)})

        return messages
