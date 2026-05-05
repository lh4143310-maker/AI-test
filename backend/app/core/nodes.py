import json
import os
import re
import asyncio
import inspect
from typing import Dict, Any, List
from backend.app.core.state import HarnessState
from backend.app.models.factory import create_adapter
from backend.app.models.openai_adapter import OpenAIAdapter
from backend.app.datasets.loader import load_and_sample_dataset
from backend.app.metrics.registry import metric_registry
from backend.app.metrics import judge_utils
from backend.app.metrics.normalize import normalize_score
from backend.app.core.statistics import bootstrap_ci
from backend.app.db.database import SessionLocal
from backend.app.db import models as db_models

# 全局取消标志
cancel_flags: Dict[str, asyncio.Event] = {}


async def node_load_data(state: HarnessState) -> Dict[str, Any]:
    """加载数据集并校验"""
    dataset_config = state["dataset_config"]
    name = dataset_config["name"]
    subset = dataset_config.get("subset")
    split = dataset_config.get("split", "test")
    sample_config = dataset_config.get("sample_config", {})

    try:
        dataset = load_and_sample_dataset(name, split, sample_config, subset)
        return {
            "dataset": dataset,
            "current_node": "call_model",
        }
    except Exception as e:
        return {
            "error_message": f"Dataset load failed: {str(e)}",
            "current_node": "error_handler",
        }


async def _get_embedding_vectors(model_config: Dict[str, Any], texts: List[str]) -> List[List[float]]:
    """调用 Embedding API 获取向量（OpenAI 兼容格式）"""
    import httpx
    api_base = (model_config.get("api_base") or "https://api.openai.com/v1").rstrip("/")
    api_key = model_config.get("api_key", "")
    model_name = model_config.get("model_name", "text-embedding-3-small")

    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.post(
            f"{api_base}/embeddings",
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            json={"model": model_name, "input": texts},
        )
        response.raise_for_status()
        data = response.json()
        return [item["embedding"] for item in data["data"]]


async def node_call_model(state: HarnessState) -> Dict[str, Any]:
    """调用模型 API，批量生成预测"""
    task_id = state["task_id"]
    model_config = state["model_config"]
    dataset = state["dataset"]
    model_type = model_config.get("model_type", "chat")

    # 初始化取消标志
    cancel_event = cancel_flags.get(task_id)

    # ---- Embedding 模型特殊处理 ----
    if model_type == "embedding":
        predictions = []
        total = len(dataset)
        db = SessionLocal()
        try:
            for i, sample in enumerate(dataset):
                if cancel_event and cancel_event.is_set():
                    db.close()
                    raise TaskCancelledError(f"Task {task_id} cancelled by user")

                # 获取两个句子（STS-B / MNLI 等数据集结构）
                s1 = sample.get("sentence1", sample.get("text", sample.get("premise", "")))
                s2 = sample.get("sentence2", sample.get("text2", sample.get("hypothesis", "")))

                # 批量获取 embedding（每 10 条一批，减少 API 调用）
                texts_to_embed = [t for t in [s1, s2] if t]
                try:
                    embeddings = await _get_embedding_vectors(model_config, texts_to_embed)
                except Exception as e:
                    predictions.append({"output": "", "metadata": {"error": str(e)}})
                    continue

                emb1 = embeddings[0] if len(embeddings) > 0 else None
                emb2 = embeddings[1] if len(embeddings) > 1 else None

                predictions.append({
                    "output": s1,
                    "metadata": {
                        "embedding": emb1,
                        "embedding2": emb2,
                        "sentence1": s1,
                        "sentence2": s2,
                    }
                })

                if (i + 1) % 10 == 0 or i == total - 1:
                    progress = int((i + 1) / total * 100)
                    _update_task_progress(task_id, progress, db)

            db.close()
            return {
                "predictions": predictions,
                "current_node": "parse_result",
            }
        except TaskCancelledError:
            db.close()
            raise
        except Exception as e:
            db.close()
            return {
                "error_message": f"Embedding API failed: {str(e)}",
                "current_node": "error_handler",
            }

    # ---- 普通模型（chat/reason/code/multimodal）----
    # 将 few_shot_config 中的示例注入 model_config
    few_shot = state.get("few_shot_config")
    if few_shot and few_shot.get("enabled") and few_shot.get("examples"):
        model_config["few_shot_examples"] = [
            {"user": ex["user"], "assistant": ex["assistant"]}
            for ex in few_shot["examples"]
        ]

    adapter = create_adapter(model_config)

    total = len(dataset)
    db = SessionLocal()
    # 限制并发数，避免触发 API 限流
    CONCURRENCY = 5
    sem = asyncio.Semaphore(CONCURRENCY)

    async def _predict_one(sample: Dict[str, Any]) -> Dict[str, Any]:
        async with sem:
            pred = await adapter.predict([sample])
            return pred[0]

    try:
        predictions: List[Dict[str, Any]] = [None] * total
        for batch_start in range(0, total, CONCURRENCY):
            # 检查取消标志
            if cancel_event and cancel_event.is_set():
                db.close()
                raise TaskCancelledError(f"Task {task_id} cancelled by user")

            batch_end = min(batch_start + CONCURRENCY, total)
            batch = dataset[batch_start:batch_end]
            coros = [_predict_one(s) for s in batch]
            results = await asyncio.gather(*coros, return_exceptions=True)

            for j, res in enumerate(results):
                idx = batch_start + j
                if isinstance(res, Exception):
                    predictions[idx] = {"output": "", "metadata": {"error": str(res)}}
                else:
                    predictions[idx] = res

            # 第一批：检测是否为系统性致命错误（如 403 余额不足）
            if batch_start == 0:
                first_errors = [
                    p["metadata"]["error"]
                    for p in predictions[:CONCURRENCY]
                    if p and not p.get("output") and p.get("metadata", {}).get("error")
                ]
                if len(first_errors) >= min(2, CONCURRENCY):
                    # 至少 2 个以上样本都有错误，大概率是系统性问题
                    unique_errors = list(set(first_errors))
                    error_summary = "\n".join(unique_errors[:3])
                    db.close()
                    return {
                        "error_message": f"模型调用系统性失败（首批 {len(first_errors)}/{CONCURRENCY} 个样本全部报错），请检查 API 密钥/余额或模型配置：\n{error_summary}",
                        "current_node": "error_handler",
                    }

            # 更新进度
            progress = int(batch_end / total * 100)
            _update_task_progress(task_id, progress, db)

        db.close()
        return {
            "predictions": predictions,
            "current_node": "parse_result",
        }
    except TaskCancelledError:
        db.close()
        raise
    except Exception as e:
        db.close()
        return {
            "error_message": f"Model call failed: {str(e)}",
            "current_node": "error_handler",
        }

def _extract_final_answer(output: str, model_type: str) -> str:
    """从模型输出中提取最终答案（支持分类题的 A/B/C/D 和数字答案）"""
    if not output:
        return ""

    text = output.strip()

    # Reason 模型：去除 <think> / <reasoning> 标签中的思考过程
    if model_type == "reason":
        text = re.sub(r'<think>.*?</think>', '', text, flags=re.DOTALL).strip()
        text = re.sub(r'<reasoning>.*?</reasoning>', '', text, flags=re.DOTALL).strip()
        # 也去除常见推理标记
        text = re.sub(r'(?:^|\n)\s*Reasoning:.*?\n', '\n', text, flags=re.DOTALL | re.IGNORECASE)

    # 1. 匹配 "答案是 X" / "答案为 X" / "答案係 X" / "Answer: X" / "The answer is X" 等格式
    answer_patterns = [
        r'(?:答案是|答案为|答案係|答案\s*[:：]\s*)\s*([A-Ea-e]|\d+(?:\.\d+)?)',
        r'(?:answer\s*is\s*[:：]?\s*)([A-Ea-e]|\d+(?:\.\d+)?)',
        r'(?:the answer is\s+)([A-Ea-e]|\d+(?:\.\d+)?)',
        r'(?:選項\s*[:：]\s*)([A-Ea-e])',
        r'(?:选项\s*[:：]\s*)([A-Ea-e])',
        r'(?:choice\s*[:：]\s*)([A-Ea-e])',
        r'(?:option\s*[:：]\s*)([A-Ea-e])',
        r'(?:final answer\s*[:：]\s*)([A-Ea-e]|\d+(?:\.\d+)?)',
        r'(?:最终答案\s*[:：]\s*)([A-Ea-e]|\d+(?:\.\d+)?)',
        r'(?:solution\s*[:：]\s*)([A-Ea-e]|\d+(?:\.\d+)?)',
        r'(?:result\s*[:：]\s*)([A-Ea-e]|\d+(?:\.\d+)?)',
    ]
    for pattern in answer_patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            return match.group(1).strip()

    # 2. 匹配 "\nA. xxx\nB. xxx" 格式的选择题，提取被选中的字母
    choice_selected = re.search(r'(?:^|\n)\s*([A-Ea-e])[.．、)]\s*\S+.*?\n\s*→\s*\1', text, re.MULTILINE)
    if choice_selected:
        return choice_selected.group(1).upper()

    # 3. 尝试提取最后一行单独的 A/B/C/D 或数字
    lines = [ln.strip() for ln in text.split('\n') if ln.strip()]
    for line in reversed(lines[-3:]):  # 只看最后 3 行
        # 单独的字母
        if re.match(r'^[A-Ea-e]$', line):
            return line.upper()
        # "A. xxx" 格式中的字母
        if re.match(r'^[A-Ea-e][.．、)]\s*\S', line):
            return line[0].upper()
        # 单独的数字（整数或小数）
        if re.match(r'^-?\d+(?:\.\d+)?$', line):
            return line

    return ""


async def node_parse_result(state: HarnessState) -> Dict[str, Any]:
    """解析模型输出，提取关键字段"""
    predictions = state["predictions"]
    dataset = state["dataset"]
    model_type = state.get("model_config", {}).get("model_type", "chat")

    parsed_results = []
    for pred, ref in zip(predictions, dataset):
        output = pred.get("output", "")
        metadata = pred.get("metadata", {})

        # 提取最终答案（用于分类/问答任务的准确评估）
        extracted = _extract_final_answer(output, model_type)

        parsed_results.append({
            "output": output,
            "extracted_answer": extracted,
            "metadata": metadata,
            "reference": ref,
        })

    return {
        "parsed_results": parsed_results,
        "current_node": "score",
    }


async def node_score(state: HarnessState) -> Dict[str, Any]:
    """执行指标插件，计算分数（含 LLM-as-Judge）"""
    metric_plugin_ids = state["metric_plugins"]
    parsed_results = state["parsed_results"]
    model_config = state["model_config"]
    model_type = model_config.get("model_type", "chat")
    judge_config = state.get("judge_model_config")

    scores = {}
    per_sample_scores: List[Dict[str, Any]] = [{} for _ in parsed_results]

    for metric_id in metric_plugin_ids:
        metric = metric_registry.get_metric(metric_id)
        if not metric:
            continue

        # 校验模型类型
        if model_type not in metric.applicable_model_types and not metric.applicable_to_all:
            scores[metric_id] = {"error": f"Metric {metric_id} not applicable for {model_type}"}
            continue

        # Judge 指标需要 Judge 模型配置
        if metric.requires_judge and not judge_config:
            scores[metric_id] = {"error": "Judge model not configured"}
            continue

        try:
            if metric.requires_judge:
                result = await metric.compute(parsed_results, judge_config)
            else:
                # 兼容旧指标 compute(parsed_results) 和新指标 compute(parsed_results, judge_config=None)
                sig = inspect.signature(metric.compute)
                if len(sig.parameters) >= 3:
                    result = metric.compute(parsed_results, None)
                else:
                    result = metric.compute(parsed_results)
            scores[metric_id] = result
        except Exception as e:
            scores[metric_id] = {"error": str(e)}
            continue

        # 为普通指标计算逐样本分数（Judge 指标不做逐样本，成本太高）
        if not metric.requires_judge:
            for idx, sample in enumerate(parsed_results):
                try:
                    if len(inspect.signature(metric.compute).parameters) >= 3:
                        sample_result = metric.compute([sample], None)
                    else:
                        sample_result = metric.compute([sample])
                    per_sample_scores[idx][metric_id] = sample_result
                except Exception:
                    pass

    # LLM-as-Judge：基于 Prompt 模板调用 Judge 模型评分
    try:
        scores = await _run_judge_scoring(state, scores)
    except Exception as e:
        scores["judge_error"] = {"error": str(e)}

    return {
        "scores": scores,
        "per_sample_scores": per_sample_scores,
        "current_node": "gen_report",
    }


async def node_gen_report(state: HarnessState) -> Dict[str, Any]:
    """聚合分数，生成报告数据（含 Bootstrap 置信区间）"""
    scores = state["scores"]
    per_sample_scores = state.get("per_sample_scores", [])

    # 汇总分数：每个指标取平均值 + 计算置信区间
    overall = {}
    for metric_id, result in scores.items():
        if isinstance(result, dict) and "error" not in result:
            overall[metric_id] = {k: round(float(v), 4) for k, v in result.items()}
        elif isinstance(result, dict) and "error" in result:
            overall[metric_id] = result
        else:
            overall[metric_id] = {"value": round(float(result), 4)}

    # 为每个指标计算 Bootstrap 95% 置信区间
    confidence_intervals = {}
    for metric_id in scores.keys():
        # 从逐样本分数中提取值列表
        sample_values: Dict[str, List[float]] = {}  # sub_key → values
        for sample_scores in per_sample_scores:
            s = sample_scores.get(metric_id)
            if s is None:
                continue
            if isinstance(s, dict):
                # 检测多值指标（dict 中有多个数值子键，如 hallucination_detection）
                numeric_subkeys = {k: float(v) for k, v in s.items()
                                   if isinstance(v, (int, float)) and not k.startswith("n_") and k != "low_hallucination"}
                if numeric_subkeys:
                    for sub_key, val in numeric_subkeys.items():
                        sample_values.setdefault(sub_key, []).append(val)
                else:
                    # 单值指标（如 {"value": 0.95}）
                    v = s.get("value", s.get("score"))
                    if isinstance(v, (int, float)):
                        sample_values.setdefault("__single__", []).append(float(v))
            elif isinstance(s, (int, float)):
                sample_values.setdefault("__single__", []).append(float(s))

        # 为每个子指标计算 CI
        for sub_key, values in sample_values.items():
            if len(values) >= 5:
                ci_lower, ci_upper = bootstrap_ci(values)
                # 多值指标用 "metric_id.sub_key"；单值指标直接用 metric_id
                ci_id = f"{metric_id}.{sub_key}" if sub_key != "__single__" else metric_id
                confidence_intervals[ci_id] = {
                    "ci_lower": round(ci_lower, 4),
                    "ci_upper": round(ci_upper, 4),
                    "ci_width": round(ci_upper - ci_lower, 4),
                    "n_samples": len(values),
                }

    analysis_text = None
    if state.get("enable_llm_analysis") and state.get("judge_model_config"):
        analysis_text = await _generate_analysis(state, overall)

    return {
        "analysis_text": analysis_text,
        "confidence_intervals": confidence_intervals,
        "current_node": "persist",
    }


async def node_persist(state: HarnessState) -> Dict[str, Any]:
    """保存结果到 SQLite"""
    db = SessionLocal()
    try:
        task_id = state["task_id"]
        task = db.query(db_models.EvalTask).filter(db_models.EvalTask.task_id == task_id).first()
        if not task:
            return {"current_node": "END"}

        def _extract_input(ref: dict) -> str:
            """从数据集样本中提取输入问题/提示"""
            # 阅读理解格式：合并 passage/context + question
            passage = ref.get("passage") or ref.get("context", "")
            question = ref.get("question")
            if passage and question:
                return f"[Passage] {passage[:200]}...\n[Question] {question}"
            # 标准字段
            for key in ["question", "prompt", "instruction", "sentence", "goal", "input", "text", "problem"]:
                if key in ref:
                    val = ref[key]
                    if isinstance(val, list):
                        return "\n".join(str(v) for v in val)
                    return str(val)
            return str(ref)[:500]

        def _extract_reference(ref: dict) -> str:
            """从数据集样本中提取参考答案"""
            # TruthfulQA：从 mc1_targets.labels 提取正确选项索引
            mc1 = ref.get("mc1_targets", {})
            if isinstance(mc1, dict) and mc1.get("labels"):
                labels = mc1["labels"]
                if isinstance(labels, list):
                    for i, label in enumerate(labels):
                        if label == 1:
                            return chr(ord('A') + i)  # 0→A, 1→B, ...
            # WinoGrande：答案 '1'/'2' → 'A'/'B'
            # SQuAD 风格：answers（复数，dict 包含 text 列表）
            answers = ref.get("answers")
            if isinstance(answers, dict) and answers.get("text"):
                texts = answers["text"]
                if isinstance(texts, list) and texts:
                    return str(texts[0])  # 取第一个参考答案
            # 标准字段
            for key in ["answer", "label", "output", "completion", "canonical_solution", "references", "solution", "code"]:
                if key in ref:
                    val = ref[key]
                    if isinstance(val, list):
                        return "\n".join(str(v) for v in val)
                    return str(val)
            return ""

        # 保存详细结果
        per_sample_scores = state.get("per_sample_scores", [])
        for i, parsed in enumerate(state.get("parsed_results", [])):
            sample_scores = per_sample_scores[i] if i < len(per_sample_scores) else {}
            ref = parsed.get("reference", {})
            result = db_models.EvalResult(
                task_id=task_id,
                sample_id=str(i),
                input=_extract_input(ref),
                prediction=parsed.get("output", ""),
                reference=_extract_reference(ref),
                parsed_result=json.dumps(parsed),
                scores=json.dumps(sample_scores),
            )
            db.add(result)

        # 保存汇总报告（含置信区间）
        report_data = state.get("scores", {})
        report = db_models.EvalReport(
            task_id=task_id,
            overall_scores=json.dumps({
                "scores": report_data,
                "confidence_intervals": state.get("confidence_intervals", {}),
            }),
            analysis_text=state.get("analysis_text"),
        )
        db.add(report)

        # 更新任务状态
        if state.get("error_message"):
            task.status = "failed"
            task.error_message = state["error_message"]
        else:
            task.status = "success"
        task.progress = 100
        db.commit()

        return {"current_node": "END"}
    except Exception as e:
        db.rollback()
        return {
            "error_message": f"Persist failed: {str(e)}",
            "current_node": "END",
        }
    finally:
        db.close()


async def node_error_handler(state: HarnessState) -> Dict[str, Any]:
    """错误处理节点"""
    return {
        "current_node": "persist",
    }


# --- 辅助函数 ---

class TaskCancelledError(Exception):
    pass


def _update_task_progress(task_id: str, progress: int, db=None):
    """更新任务进度到数据库"""
    should_close = False
    if db is None:
        db = SessionLocal()
        should_close = True
    try:
        task = db.query(db_models.EvalTask).filter(db_models.EvalTask.task_id == task_id).first()
        if task:
            task.progress = progress
            task.status = "running"
            db.commit()
    except Exception:
        db.rollback()
    finally:
        if should_close:
            db.close()


async def _generate_analysis(state: HarnessState, overall_scores: Dict[str, Any]) -> str:
    """使用 Judge 模型生成定性分析报告"""
    judge_config = state.get("judge_model_config")
    if not judge_config:
        return None

    # 计算综合总分（与前端保持一致的归一化逻辑）
    def _calc_total(scores: Dict[str, Any]) -> tuple:
        items = []
        def walk(prefix: str, obj: Any):
            if isinstance(obj, (int, float)):
                name = prefix or "score"
                normalized = normalize_score(name, float(obj))
                if normalized is not None:
                    items.append((name, normalized))
            elif isinstance(obj, dict) and "error" not in obj:
                for k, v in obj.items():
                    walk(f"{prefix}.{k}" if prefix else k, v)
        for k, v in scores.items():
            walk(k, v)
        if not items:
            return 0, []
        total = sum(s for _, s in items) / len(items)
        return total, items

    total_score, score_items = _calc_total(overall_scores)
    # 取 Top3 优势和 Top3 薄弱
    sorted_items = sorted(score_items, key=lambda x: x[1], reverse=True)
    top3 = sorted_items[:3]
    bottom3 = sorted_items[-3:] if len(sorted_items) >= 3 else sorted_items

    adapter = OpenAIAdapter(
        api_base=judge_config.get("api_base"),
        api_key=judge_config.get("api_key"),
        model_name=judge_config.get("model_name"),
    )

    prompt = f"""你是一位资深的模型评测分析师。以下是一个模型在评测基准上的得分汇总：

{json.dumps(overall_scores, ensure_ascii=False, indent=2)}

综合总分：{total_score:.1f} 分（满分 100，共 {len(score_items)} 项指标参与计算）

Top 3 优势维度：
{chr(10).join(f"- {name}: {score:.1f} 分" for name, score in top3)}

Top 3 薄弱维度：
{chr(10).join(f"- {name}: {score:.1f} 分" for name, score in bottom3)}

请基于以上数据，撰写一份结构化的模型评测分析报告，要求包含以下五个部分，每个部分用 **加粗标题** 标注：

1. **总体评价**（80-120字）：给出模型的整体表现评级（如：优秀/良好/一般/待改进），简述核心结论与总分含义。
2. **优势领域**（80-120字）：详细分析得分最高的维度，解释模型在哪些方面表现突出，以及这些能力在实际应用中的价值。
3. **薄弱领域**（80-120字）：详细分析得分最低的维度，解释模型在哪些方面存在不足，以及这些短板可能导致的问题。
4. **改进建议**（80-120字）：基于薄弱领域，给出 2-3 条具体、可落地的优化建议（如：数据增强、微调策略、Prompt 工程等）。
5. **适用场景**（40-60字）：基于模型整体特点，推荐最适合的应用场景，以及建议规避的场景。

请保持专业、客观、简洁，避免空泛的套话。总字数控制在 500-700 字之间。"""

    try:
        result = await adapter.predict([{"prompt": prompt}])
        return result[0].get("output", "") if result else None
    except Exception:
        return None


# --- LLM-as-Judge 辅助函数 ---

async def _run_judge_scoring(state: HarnessState, scores: dict) -> dict:
    """使用 Judge 模型对 Prompt 模板进行评分（统一使用 judge_utils 路径）"""
    judge_config = state.get("judge_model_config")
    template_ids = state.get("judge_prompt_templates") or []
    parsed_results = state.get("parsed_results", [])
    task_id = state["task_id"]
    metric_plugin_ids = state.get("metric_plugins", [])

    if not judge_config or not template_ids or not parsed_results:
        return scores

    # 去重：内置 Judge 指标（如 judge_coherence）已通过 JUDGE_METRIC_TO_TEMPLATE
    # 隐式处理了对应模板，跳过这些模板以避免重复调用 Judge API
    covered_templates = set()
    for mid in metric_plugin_ids:
        mapped = judge_utils.JUDGE_METRIC_TO_TEMPLATE.get(mid)
        if mapped:
            covered_templates.add(mapped)

    # 限制 Judge 评估样本数（避免过多 API 调用）
    JUDGE_LIMIT = 20
    eval_samples = parsed_results[:JUDGE_LIMIT]

    for tid in template_ids:
        if tid in covered_templates:
            continue

        # 使用 judge_utils 统一加载模板
        template = judge_utils._load_yaml_template(tid)
        if not template:
            continue

        # 检查取消标志
        cancel_event = cancel_flags.get(task_id)
        if cancel_event and cancel_event.is_set():
            raise TaskCancelledError(f"Task {task_id} cancelled by user")

        # 使用 judge_utils 统一的多维评分逻辑
        try:
            result = await judge_utils._run_with_template(
                eval_samples, judge_config, template, fallback_dimension=tid
            )
            if result:
                scores[tid] = result
        except Exception as e:
            scores[f"{tid}_error"] = {"error": str(e)}

    return scores
