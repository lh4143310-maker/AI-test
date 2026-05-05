import json
import io
import csv
import math
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse, PlainTextResponse
from sqlalchemy.orm import Session
from typing import List, Optional, Dict

from backend.app.db.database import get_db
from backend.app.db import models as db_models
from backend.app.schemas.schemas import EvalResultResponse, EvalReportResponse, CompareRequest, ScoreDetail
from backend.app.core.statistics import bootstrap_ci, welch_t_test, compute_statistical_report
from backend.app.metrics.normalize import normalize_score as _normalize_score

# ---- Model pricing lookup (USD per 1K tokens) ----
# 按 key 长度降序，确保 "gpt-4-turbo" 优先于 "gpt-4" 等更具体的匹配
_MODEL_PRICING: Dict[str, Dict[str, float]] = {
    "claude-3.5-sonnet": {"prompt": 0.003, "completion": 0.015},
    "claude-3-opus": {"prompt": 0.015, "completion": 0.075},
    "claude-3-sonnet": {"prompt": 0.003, "completion": 0.015},
    "claude-3-haiku": {"prompt": 0.00025, "completion": 0.00125},
    "deepseek-reasoner": {"prompt": 0.00055, "completion": 0.00219},
    "deepseek-chat": {"prompt": 0.00027, "completion": 0.00110},
    "deepseek-v3": {"prompt": 0.00027, "completion": 0.00110},
    "gpt-4-turbo": {"prompt": 0.01, "completion": 0.03},
    "gpt-3.5-turbo": {"prompt": 0.0015, "completion": 0.002},
    "gpt-4o": {"prompt": 0.0025, "completion": 0.01},
    "gpt-3.5": {"prompt": 0.0015, "completion": 0.002},
    "gpt-4": {"prompt": 0.03, "completion": 0.06},
    "llama": {"prompt": 0.0002, "completion": 0.0002},
    "qwen": {"prompt": 0.0002, "completion": 0.0002},
    "gemini": {"prompt": 0.000125, "completion": 0.000375},
}
_DEFAULT_PRICE = {"prompt": 0.001, "completion": 0.001}


def _lookup_price(model_name: str) -> Dict[str, float]:
    """根据模型名查找近似价格"""
    if not model_name:
        return _DEFAULT_PRICE
    name_lower = model_name.lower()
    for key, price in _MODEL_PRICING.items():
        if key in name_lower:
            return price
    return _DEFAULT_PRICE

router = APIRouter(prefix="/api/tasks", tags=["results"])




def _compute_score_details(overall_scores_str: str) -> list:
    """解析 overall_scores JSON，计算 score_details（含置信区间和归一化分数）"""
    if not overall_scores_str:
        return []

    try:
        overall = json.loads(overall_scores_str)
    except Exception:
        return []

    # 兼容新旧格式
    scores = overall.get("scores", overall) if isinstance(overall, dict) else overall
    cis = overall.get("confidence_intervals", {}) if isinstance(overall, dict) else {}

    details = []

    def walk(prefix: str, obj):
        if isinstance(obj, (int, float)):
            name = prefix or "score"
            value = float(obj)
            ci = cis.get(name, {})
            normalized = _normalize_score(name, value)
            details.append(ScoreDetail(
                name=name,
                value=round(value, 4),
                ci_lower=ci.get("ci_lower"),
                ci_upper=ci.get("ci_upper"),
                normalized=round(normalized, 1) if normalized is not None else None,
            ))
        elif isinstance(obj, dict) and "error" not in obj:
            for k, v in obj.items():
                walk(f"{prefix}.{k}" if prefix else k, v)

    if isinstance(scores, dict):
        for k, v in scores.items():
            walk(k, v)

    return details


@router.get("/{task_id}/results", response_model=List[EvalResultResponse])
def get_results(task_id: str, db: Session = Depends(get_db)):
    results = db.query(db_models.EvalResult).filter(db_models.EvalResult.task_id == task_id).all()
    return results


@router.get("/{task_id}/report", response_model=EvalReportResponse)
def get_report(task_id: str, db: Session = Depends(get_db)):
    report = db.query(db_models.EvalReport).filter(db_models.EvalReport.task_id == task_id).first()
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")

    # 关联查询任务和模型配置，获取 model_info
    task = db.query(db_models.EvalTask).filter(db_models.EvalTask.task_id == task_id).first()
    model_info = None
    model_name_for_pricing = ""
    if task and task.model_config_id:
        model_config = db.query(db_models.ModelConfig).filter(db_models.ModelConfig.id == task.model_config_id).first()
        if model_config:
            model_name_for_pricing = model_config.model_name or ""
            if model_config.model_info:
                try:
                    model_info = json.loads(model_config.model_info) if isinstance(model_config.model_info, str) else model_config.model_info
                except Exception:
                    pass

    response = EvalReportResponse.model_validate(report)
    response.model_info = model_info

    # 解析 overall_scores 并计算 score_details（含置信区间和归一化分数）
    score_details = _compute_score_details(report.overall_scores)
    response.score_details = score_details

    # ---- 计算 6 个聚合字段 ----
    _compute_aggregate_fields(response, score_details, task_id, model_name_for_pricing, db)

    return response


def _compute_aggregate_fields(
    response: EvalReportResponse,
    score_details: list,
    task_id: str,
    model_name: str,
    db: Session,
) -> None:
    """计算 quality_score, efficiency_score, inter_rater_reliability, latency_ms, total_tokens, total_cost_estimate"""

    # --- 1. 品质得分 (quality_score): 所有非资源类指标的平均归一化分数 ---
    # 排除效率/资源相关指标 (latency, token, cost, repetition, self_bleu 等)
    _EFFICIENCY_KEYWORDS = {"latency", "token", "cost", "time", "memory", "param"}
    quality_dims = [d for d in score_details
                    if d.normalized is not None
                    and not any(kw in d.name.lower() for kw in _EFFICIENCY_KEYWORDS)]
    if quality_dims:
        response.quality_score = round(
            sum(d.normalized for d in quality_dims) / len(quality_dims), 1
        )

    # --- 2. 效率得分 (efficiency_score): 资源类指标的反向归一化 ---
    efficiency_items = []
    for d in score_details:
        if d.normalized is not None and any(kw in d.name.lower() for kw in _EFFICIENCY_KEYWORDS):
            efficiency_items.append(d.normalized)
    # 如果无效率指标，从实际 metadata 计算（latency/token）
    if not efficiency_items:
        efficiency_items = _compute_efficiency_from_metadata(task_id, db)
    if efficiency_items:
        response.efficiency_score = round(
            sum(efficiency_items) / len(efficiency_items), 1
        )

    # --- 3. Judge 可靠性 (inter_rater_reliability): 基于 CI 平均宽度 ---
    cis = [d for d in score_details if d.ci_lower is not None and d.ci_upper is not None]
    if cis:
        avg_ci_width = sum(d.ci_upper - d.ci_lower for d in cis) / len(cis)
        # CI 宽度映射到可靠性：[0, 1] 范围内，宽度 0 → 可靠性 1，宽度 ≥0.5 → 可靠性 0
        # 使用指数衰减：reliability = exp(-avg_ci_width * k)，k ≈ 6 使 width=0.5 时 reliability≈0.05
        response.inter_rater_reliability = round(math.exp(-avg_ci_width * 6.0), 4)

    # --- 4/5/6. latency / tokens / cost: 从逐样本 metadata 聚合 ---
    _compute_resource_metrics(response, task_id, model_name, db)


def _compute_efficiency_from_metadata(task_id: str, db: Session) -> List[float]:
    """从 EvalResult.parsed_result 的 metadata 中计算效率分数"""
    results = db.query(db_models.EvalResult).filter(
        db_models.EvalResult.task_id == task_id
    ).all()
    if not results:
        return []

    latencies = []
    tokens_list = []
    for r in results:
        try:
            parsed = json.loads(r.parsed_result) if r.parsed_result else {}
            meta = parsed.get("metadata", {})
            lat = meta.get("latency")
            tok = meta.get("total_tokens")
            if isinstance(lat, (int, float)) and lat > 0:
                latencies.append(float(lat) * 1000)  # 秒 → 毫秒
            if isinstance(tok, (int, float)) and tok > 0:
                tokens_list.append(float(tok))
        except Exception:
            continue

    efficiency_items = []
    if latencies:
        avg_lat = sum(latencies) / len(latencies)
        # 延迟越低越好：500ms → 100分，5000ms → 0分，线性映射
        lat_score = max(0.0, min(100.0, 100.0 - (avg_lat - 500) / 45.0))
        efficiency_items.append(lat_score)
    if tokens_list:
        avg_tok = sum(tokens_list) / len(tokens_list)
        # Token 越少越好：100 tokens → 100分，2000 tokens → 0分
        tok_score = max(0.0, min(100.0, 100.0 - (avg_tok - 100) / 19.0))
        efficiency_items.append(tok_score)

    return efficiency_items


def _compute_resource_metrics(
    response: EvalReportResponse,
    task_id: str,
    model_name: str,
    db: Session,
) -> None:
    """从 EvalResult.parsed_result 聚合 latency/token/cost"""
    results = db.query(db_models.EvalResult).filter(
        db_models.EvalResult.task_id == task_id
    ).all()
    if not results:
        return

    latencies = []
    total_prompt = 0
    total_completion = 0
    total_tok = 0

    for r in results:
        try:
            parsed = json.loads(r.parsed_result) if r.parsed_result else {}
            meta = parsed.get("metadata", {})
            lat = meta.get("latency")
            if isinstance(lat, (int, float)) and lat > 0:
                latencies.append(float(lat) * 1000)  # 秒 → 毫秒
            pt = meta.get("prompt_tokens", 0)
            ct = meta.get("completion_tokens", 0)
            tt = meta.get("total_tokens", 0)
            if isinstance(pt, (int, float)):
                total_prompt += int(pt)
            if isinstance(ct, (int, float)):
                total_completion += int(ct)
            if isinstance(tt, (int, float)):
                total_tok += int(tt)
        except Exception:
            continue

    if latencies:
        response.latency_ms = round(sum(latencies) / len(latencies), 1)

    # 如果 metadata 含 total_tokens 就用它，否则用 prompt+completion
    token_count = total_tok if total_tok > 0 else (total_prompt + total_completion)
    if token_count > 0:
        response.total_tokens = token_count

    # 估算成本
    if token_count > 0 and model_name:
        price = _lookup_price(model_name)
        cost = (total_prompt / 1000) * price["prompt"] + (total_completion / 1000) * price["completion"]
        response.total_cost_estimate = round(cost, 4)


@router.get("/{task_id}/export/csv")
def export_csv(task_id: str, db: Session = Depends(get_db)):
    """导出逐样本评测结果为 CSV，含延迟、Token 等元数据"""
    results = db.query(db_models.EvalResult).filter(db_models.EvalResult.task_id == task_id).all()
    if not results:
        raise HTTPException(status_code=404, detail="No results found")

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["sample_id", "input", "prediction", "reference", "scores",
                     "latency_ms", "prompt_tokens", "completion_tokens", "total_tokens", "output"])
    for r in results:
        latency_ms = ""
        prompt_tok = ""
        completion_tok = ""
        total_tok = ""
        output_text = ""
        try:
            parsed = json.loads(r.parsed_result) if r.parsed_result else {}
            meta = parsed.get("metadata", {})
            lat = meta.get("latency")
            if isinstance(lat, (int, float)):
                latency_ms = str(round(lat * 1000, 1))
            pt = meta.get("prompt_tokens")
            if isinstance(pt, (int, float)):
                prompt_tok = str(int(pt))
            ct = meta.get("completion_tokens")
            if isinstance(ct, (int, float)):
                completion_tok = str(int(ct))
            tt = meta.get("total_tokens")
            if isinstance(tt, (int, float)):
                total_tok = str(int(tt))
            out = parsed.get("output")
            if out:
                output_text = str(out)
        except Exception:
            pass
        writer.writerow([r.sample_id, r.input, r.prediction, r.reference, r.scores,
                         latency_ms, prompt_tok, completion_tok, total_tok, output_text])

    output.seek(0)
    return StreamingResponse(
        io.BytesIO(output.getvalue().encode("utf-8-sig")),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename={task_id}_results.csv"}
    )


@router.get("/{task_id}/export/json")
def export_json(task_id: str, db: Session = Depends(get_db)):
    """导出评测结果为 JSON 格式（含逐样本分数、汇总分数、置信区间）"""
    results = db.query(db_models.EvalResult).filter(db_models.EvalResult.task_id == task_id).all()
    report = db.query(db_models.EvalReport).filter(db_models.EvalReport.task_id == task_id).first()
    task = db.query(db_models.EvalTask).filter(db_models.EvalTask.task_id == task_id).first()

    if not results and not report:
        raise HTTPException(status_code=404, detail="No results found")

    # 组装导出数据
    export_data = {
        "task_id": task_id,
        "task_info": {
            "dataset_name": task.dataset_name if task else "",
            "dataset_source": task.dataset_source if task else "",
            "status": task.status if task else "",
            "created_at": str(task.created_at) if task and task.created_at else None,
        },
        "samples": [],
        "overall_scores": None,
        "confidence_intervals": None,
    }

    # 逐样本结果（含元数据）
    for r in results:
        sample = {
            "sample_id": r.sample_id,
            "input": r.input,
            "prediction": r.prediction,
            "reference": r.reference,
        }
        try:
            sample["scores"] = json.loads(r.scores) if r.scores else {}
        except Exception:
            sample["scores"] = r.scores
        # 提取逐样本元数据（延迟、Token）
        try:
            parsed = json.loads(r.parsed_result) if r.parsed_result else {}
            meta = parsed.get("metadata", {})
            lat = meta.get("latency")
            if isinstance(lat, (int, float)):
                sample["latency_ms"] = round(lat * 1000, 1)
            pt = meta.get("prompt_tokens")
            if isinstance(pt, (int, float)):
                sample["prompt_tokens"] = int(pt)
            ct = meta.get("completion_tokens")
            if isinstance(ct, (int, float)):
                sample["completion_tokens"] = int(ct)
            tt = meta.get("total_tokens")
            if isinstance(tt, (int, float)):
                sample["total_tokens"] = int(tt)
            # 模型原始输出
            output = parsed.get("output")
            if output:
                sample["output"] = output
        except Exception:
            pass
        export_data["samples"].append(sample)

    # 汇总分数和置信区间
    if report and report.overall_scores:
        try:
            overall = json.loads(report.overall_scores)
            if isinstance(overall, dict):
                export_data["overall_scores"] = overall.get("scores", overall)
                export_data["confidence_intervals"] = overall.get("confidence_intervals")
            else:
                export_data["overall_scores"] = overall
        except Exception:
            export_data["overall_scores"] = report.overall_scores

    # 模型信息
    if task and task.model_config_id:
        model = db.query(db_models.ModelConfig).filter(db_models.ModelConfig.id == task.model_config_id).first()
        if model:
            export_data["task_info"]["model_name"] = model.name
            export_data["task_info"]["model_type"] = model.model_type
            export_data["task_info"]["adapter_type"] = model.adapter_type or ""
            export_data["task_info"]["api_base"] = model.api_base or ""
            if model.model_info:
                try:
                    export_data["task_info"]["model_info"] = json.loads(model.model_info) if isinstance(model.model_info, str) else model.model_info
                except Exception:
                    pass

    return export_data


def _build_narrative_analysis(
    md: List[str],
    score_details: list,
    quality_score,
    efficiency_score,
    report,
    model_name: str,
    dataset_name: str,
    avg_latency_ms,
    token_count,
    cost_est,
    general_dims: list,
    code_dims: list,
    judge_dims: list,
    embed_dims: list,
    quality_dims_list: list,
    eff_dims: list,
    sample_count: int,
):
    """生成详细文字分析章节"""
    md.append("## 详细文字分析")
    md.append("")

    # 计算综合均分
    all_normalized = [d.normalized for d in score_details if d.normalized is not None]
    overall_avg = round(sum(all_normalized) / len(all_normalized), 1) if all_normalized else None
    top3_all = sorted([d for d in score_details if d.normalized is not None], key=lambda x: -(x.normalized or 0))[:3]
    bottom3_all = sorted([d for d in score_details if d.normalized is not None], key=lambda x: (x.normalized or 0))[:3]

    # 可靠性
    irr = report.inter_rater_reliability if report else None
    irr_text = ""
    if irr is not None:
        pct = irr * 100
        if irr >= 0.7:
            irr_text = f"Judge 评分一致性为 **{pct:.0f}%**，评分高度可信。"
        elif irr >= 0.5:
            irr_text = f"Judge 评分一致性为 **{pct:.0f}%**，评分具有一定参考价值。"
        else:
            irr_text = f"Judge 评分一致性为 **{pct:.0f}%**，一致性偏低，建议关注 Judge 模型质量。"

    # 整体概述
    md.append("### 整体表现")
    md.append("")
    md.append(
        f"本次评测对 **{model_name}** 在 **{dataset_name}** 数据集上进行了多维度全面衡量，"
        f"共采集 {sample_count} 条样本，使用 {len(all_normalized)} 项有效指标。"
        f"综合均分为 **{overall_avg} 分**（满分 100 分）。"
    )
    if quality_score is not None and efficiency_score is not None:
        md.append(
            f"其中品质维度 **{quality_score:.1f} 分**，"
            f"效率维度 **{efficiency_score:.1f} 分**。"
        )
    if irr_text:
        md.append(irr_text)
    md.append("")

    # 亮点与短板
    if top3_all:
        md.append(f"**亮点指标**：{', '.join(f'`{d.name}`（{d.normalized:.1f} 分）' for d in top3_all)}")
        md.append("")
    if bottom3_all:
        md.append(f"**短板指标**：{', '.join(f'`{d.name}`（{d.normalized:.1f} 分）' for d in bottom3_all)}")
        md.append("")

    # 通用指标分析
    if general_dims:
        gen_avg = round(sum(d.normalized for d in general_dims) / len(general_dims), 1)
        gen_top = sorted(general_dims, key=lambda x: -(x.normalized or 0))[:3]
        gen_low = sorted(general_dims, key=lambda x: (x.normalized or 0))[:3]
        md.append("### 通用指标")
        md.append("")
        md.append(
            f"通用指标共 {len(general_dims)} 项，均分 **{gen_avg} 分**。"
        )
        if gen_top:
            md.append(f"其中 {', '.join(f'**{d.name}**（{d.normalized:.1f} 分）' for d in gen_top)} 等表现突出；")
        if gen_low:
            md.append(f"{', '.join(f'**{d.name}**（{d.normalized:.1f} 分）' for d in gen_low)} 等方面相对薄弱。")
        md.append("")

    # 代码指标分析
    if code_dims:
        code_avg = round(sum(d.normalized for d in code_dims) / len(code_dims), 1)
        md.append("### 代码能力")
        md.append("")
        md.append(f"代码指标共 {len(code_dims)} 项，均分 **{code_avg} 分**。")
        for d in sorted(code_dims, key=lambda x: -(x.normalized or 0)):
            md.append(f"- **{d.name}**：{d.normalized:.1f} 分（原始值 {d.value:.4f})")
        md.append("")

    # Judge 评分分析
    if judge_dims:
        judge_avg = round(sum(d.normalized for d in judge_dims) / len(judge_dims), 1)
        md.append("### Judge 评分")
        md.append("")
        md.append(f"Judge 评分共 {len(judge_dims)} 项（1-5 分制归一化），均分 **{judge_avg} 分**。")
        for d in sorted(judge_dims, key=lambda x: -(x.normalized or 0)):
            md.append(f"- **{d.name}**：{d.normalized:.1f} 分（原始值 {d.value:.4f})")
        md.append("")

    # 向量相似度
    if embed_dims:
        embed_avg = round(sum(d.normalized for d in embed_dims) / len(embed_dims), 1)
        md.append("### 向量相似度")
        md.append("")
        md.append(f"向量相似度共 {len(embed_dims)} 项，均分 **{embed_avg} 分**。")
        for d in sorted(embed_dims, key=lambda x: -(x.normalized or 0)):
            md.append(f"- **{d.name}**：{d.normalized:.1f} 分（原始值 {d.value:.4f})")
        md.append("")

    # 质量诊断
    if quality_dims_list:
        md.append("### 质量诊断")
        md.append("")
        for d in sorted(quality_dims_list, key=lambda x: -(x.normalized or 0)):
            md.append(f"- **{d.name}**：{d.normalized:.1f} 分（原始值 {d.value:.4f})")
        md.append("")

    # 效率分析
    md.append("### 效率与成本")
    md.append("")
    if avg_latency_ms is not None:
        latency_label = "🟢 极低" if avg_latency_ms < 500 else ("🟡 中等" if avg_latency_ms < 1500 else "🔴 偏高")
        md.append(f"- **平均延迟**：{avg_latency_ms:.0f} ms {latency_label}")
    if token_count and token_count > 0:
        avg_tok = round(token_count / sample_count) if sample_count > 0 else None
        if avg_tok:
            md.append(f"- **Token 消耗**：总计 {token_count:,}，平均每条 {avg_tok:,} Token")
        else:
            md.append(f"- **Token 消耗**：总计 {token_count:,}")
    if cost_est is not None:
        md.append(f"- **估算成本**：\\${cost_est:.4f}")
    if eff_dims:
        for d in sorted(eff_dims, key=lambda x: -(x.normalized or 0)):
            md.append(f"- **{d.name}**：{d.normalized:.1f} 分（原始值 {d.value:.4f})")
    md.append("")

    # 改进建议
    md.append("### 改进建议")
    md.append("")
    suggestions = []
    if bottom3_all:
        weak_names = [d.name for d in bottom3_all]
        if any(k in ' '.join(weak_names).lower() for k in ('bleu', 'rouge', 'chrf', 'meteor')):
            suggestions.append("- 文本生成质量的 BLEU/ROUGE 等指标偏低，建议在训练中增加高质量文本语料或调整解码策略（如 beam search 宽度、长度惩罚等）。")
        if any(k in ' '.join(weak_names).lower() for k in ('wer', 'cer', 'edit')):
            suggestions.append("- 字符/词错误率偏高，建议检查模型的分词器配置或对特定语言场景进行微调。")
        if any(k in ' '.join(weak_names).lower() for k in ('judge',)):
            suggestions.append("- Judge 评分偏低，可能反映模型在连贯性、事实性等方面存在不足，建议结合 RAG 或强化学习进行针对性优化。")
        if any(k in ' '.join(weak_names).lower() for k in ('pass_at', 'code_exec', 'syntax')):
            suggestions.append("- 代码生成能力有提升空间，建议增加代码语料训练或集成代码语法校验后处理。")
    if efficiency_score is not None and efficiency_score < 50:
        suggestions.append("- 推理效率偏低，建议使用模型量化、KV-cache 优化或更高效的推理框架（如 vLLM）降低延迟。")
    if not suggestions:
        suggestions.append("- 当前表现整体良好。建议持续关注模型在新数据集上的泛化能力，并定期进行回归评测。")
    for s in suggestions:
        md.append(s)
        md.append("")

    md.append("---")
    md.append("")


def _build_compare_narrative(md: List[str], reports_data: list, stat_report):
    """生成模型对比的详细文字分析"""
    if len(reports_data) < 2:
        return

    md.append("### 对比总结")
    md.append("")

    model_names = [rd['model_name'] for rd in reports_data]
    md.append(f"本次对比涉及 {len(reports_data)} 个模型：{', '.join(f'**{n}**' for n in model_names)}。")
    md.append("")

    # 计算各模型均分
    scores_info = []
    for rd in reports_data:
        details = [d for d in rd['score_details'] if d.normalized is not None]
        avg = round(sum(d.normalized for d in details) / len(details), 1) if details else None
        top3 = sorted(details, key=lambda x: -(x.normalized or 0))[:3]
        bottom3 = sorted(details, key=lambda x: (x.normalized or 0))[:3]
        scores_info.append({
            "name": rd['model_name'],
            "avg": avg,
            "count": len(details),
            "top3": top3,
            "bottom3": bottom3,
            "latency": rd.get('avg_latency_ms'),
            "tokens": rd.get('total_tokens'),
            "samples": rd.get('sample_count'),
        })

    # 排序
    ranked = sorted(scores_info, key=lambda x: -(x['avg'] or 0))

    md.append("### 综合排名")
    md.append("")
    for i, si in enumerate(ranked):
        medal = "🥇" if i == 0 else ("🥈" if i == 1 else ("🥉" if i == 2 else f"{i+1}."))
        md.append(f"{medal} **{si['name']}** — 均分 **{si['avg']}**（{si['count']} 项指标）")
    md.append("")

    # 逐模型分析
    for si in scores_info:
        md.append(f"### {si['name']}")
        md.append("")
        if si['avg'] is not None:
            md.append(f"综合均分 **{si['avg']} 分**（{si['count']} 项指标）。")
        if si['top3']:
            md.append(f"**优势指标**：{', '.join(f'`{d.name}`（{d.normalized:.1f} 分）' for d in si['top3'])}")
        if si['bottom3']:
            md.append(f"**待改进指标**：{', '.join(f'`{d.name}`（{d.normalized:.1f} 分）' for d in si['bottom3'])}")
        if si['latency'] is not None:
            md.append(f"平均延迟：{si['latency']:.0f} ms")
        if si['tokens'] and si['tokens'] > 0 and si['samples']:
            avg_tok = round(si['tokens'] / si['samples'])
            md.append(f"Token 消耗：总计 {si['tokens']:,}，平均每条 {avg_tok:,} Token")
        md.append("")

    # 对比亮点
    if len(reports_data) >= 2:
        md.append("### 对比亮点")
        md.append("")
        best = ranked[0]
        worst = ranked[-1]
        diff = (best['avg'] or 0) - (worst['avg'] or 0)
        if diff > 0:
            md.append(f"- **{best['name']}** 以 **{best['avg']} 分** 领先 **{worst['name']}**（{worst['avg']} 分），优势为 **{diff:.1f} 分**。")

        # 找到各指标最优模型
        all_metrics = set()
        for rd in reports_data:
            for d in rd['score_details']:
                if d.normalized is not None:
                    all_metrics.add(d.name)
        win_counts = {rd['model_name']: 0 for rd in reports_data}
        for mname in all_metrics:
            best_val = -1
            best_model = ""
            for rd in reports_data:
                d = next((x for x in rd['score_details'] if x.name == mname), None)
                if d and d.normalized is not None and d.normalized > best_val:
                    best_val = d.normalized
                    best_model = rd['model_name']
            if best_model:
                win_counts[best_model] = win_counts.get(best_model, 0) + 1

        win_parts = [f"**{m}**（{c} 项）" for m, c in sorted(win_counts.items(), key=lambda x: -x[1])]
        if win_parts:
            md.append(f"- 各指标最优分布：{', '.join(win_parts)}")
        md.append("")

    # 统计显著性结论
    if stat_report:
        md.append("### 统计显著性结论")
        md.append("")
        a_name = reports_data[0]['model_name']
        b_name = reports_data[1]['model_name']
        sig_metrics = []
        for k, mc in (stat_report.get("metrics") or {}).items():
            if mc.get("t_test", {}).get("significant_005") and mc.get("winner") != 'tie':
                winner_name = a_name if mc["winner"] == 'A' else b_name
                sig_metrics.append(f"`{k}` → {winner_name}（p={mc['t_test']['p_value']:.4f}）")
        if sig_metrics:
            md.append(f"在 α=0.05 水平上具有统计学显著差异的指标共 {len(sig_metrics)} 项：")
            for sm in sig_metrics[:10]:
                md.append(f"- {sm}")
        else:
            md.append("本次对比未检测到具有统计学显著差异的指标（α=0.05）。")
        md.append("")

    md.append("---")
    md.append("")


@router.get("/{task_id}/report/markdown")
def export_markdown_report(task_id: str, db: Session = Depends(get_db)):
    """生成综合 Markdown 评测报告，含维度分类、雷达图数据、效率分析等"""
    report = db.query(db_models.EvalReport).filter(db_models.EvalReport.task_id == task_id).first()
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")

    task = db.query(db_models.EvalTask).filter(db_models.EvalTask.task_id == task_id).first()
    results = db.query(db_models.EvalResult).filter(db_models.EvalResult.task_id == task_id).all()

    # --- 基础信息 ---
    model_name = "Unknown"
    model_type = "chat"
    model_info_dict = {}
    adapter_type = ""
    api_base = ""
    model_full_name = ""
    if task and task.model_config_id:
        mc = db.query(db_models.ModelConfig).filter(db_models.ModelConfig.id == task.model_config_id).first()
        if mc:
            model_name = mc.name or "Unknown"
            model_type = mc.model_type or "chat"
            adapter_type = mc.adapter_type or ""
            api_base = mc.api_base or ""
            model_full_name = mc.model_name or ""
            if mc.model_info:
                try:
                    model_info_dict = json.loads(mc.model_info) if isinstance(mc.model_info, str) else mc.model_info
                except Exception:
                    pass

    dataset_name = task.dataset_name if task else ""
    dataset_source = task.dataset_source if task else ""
    task_status = task.status if task else ""
    created_at = task.created_at.isoformat() if task and task.created_at else ""

    # --- 计算 score_details ---
    score_details = _compute_score_details(report.overall_scores)

    # 计算聚合字段
    quality_dims = [d for d in score_details if d.normalized is not None
                    and not any(kw in d.name.lower() for kw in {"latency", "token", "cost", "time", "memory", "param"})]
    quality_score = round(sum(d.normalized for d in quality_dims) / len(quality_dims), 1) if quality_dims else None

    eff_items = _compute_efficiency_from_metadata(task_id, db)
    efficiency_score = round(sum(eff_items) / len(eff_items), 1) if eff_items else None

    # 计算 inter-rater reliability（基于 CI 宽度）
    cis_for_irr = [d for d in score_details if d.ci_lower is not None and d.ci_upper is not None]
    inter_rater = None
    if cis_for_irr:
        avg_ci_width = sum(d.ci_upper - d.ci_lower for d in cis_for_irr) / len(cis_for_irr)
        inter_rater = round(math.exp(-avg_ci_width * 6.0), 4)

    # 资源指标
    latencies, total_prompt, total_completion, total_tok = [], 0, 0, 0
    for r in results:
        try:
            parsed = json.loads(r.parsed_result) if r.parsed_result else {}
            meta = parsed.get("metadata", {})
            lat = meta.get("latency")
            if isinstance(lat, (int, float)) and lat > 0:
                latencies.append(float(lat) * 1000)
            pt = meta.get("prompt_tokens", 0)
            ct = meta.get("completion_tokens", 0)
            tt = meta.get("total_tokens", 0)
            if isinstance(pt, (int, float)): total_prompt += int(pt)
            if isinstance(ct, (int, float)): total_completion += int(ct)
            if isinstance(tt, (int, float)): total_tok += int(tt)
        except Exception:
            continue
    avg_latency_ms = round(sum(latencies) / len(latencies), 1) if latencies else None
    token_count = total_tok if total_tok > 0 else (total_prompt + total_completion)
    cost_est = None
    if token_count > 0 and model_full_name:
        price = _lookup_price(model_full_name)
        cost_est = round((total_prompt / 1000) * price["prompt"] + (total_completion / 1000) * price["completion"], 4)

    # --- 维度分类 ---
    GENERAL_KEYS = {"accuracy", "f1_score", "exact_match", "precision", "recall", "chrf", "meteor", "bleu", "rouge",
                    "edit_distance", "cer", "wer", "jaccard", "length_ratio", "repetition", "distinct", "self_bleu"}
    CODE_KEYS = {"pass_at_k", "code_execution", "syntax_valid"}
    JUDGE_KEYS = {"judge_coherence", "judge_factuality", "judge_helpfulness", "judge_overall", "judge_safety"}
    EMBED_KEYS = {"cosine_similarity", "pearson", "spearman"}
    QUALITY_KEYS = {"ece", "hallucination", "contradiction"}
    EFF_KEYS = {"avg_latency", "token_usage"}

    def _match(sd_name: str, keys: set) -> bool:
        return any(k in sd_name.lower() for k in keys)

    def _fmt_section(sd_list, title: str, lines: list):
        if not sd_list:
            return
        lines.append(f"### {title}")
        lines.append("")
        lines.append("| 指标 | 原始值 | 归一化 (0-100) | 95% CI |")
        lines.append("|------|:------:|:------:|:------:|")
        for d in sorted(sd_list, key=lambda x: -(x.normalized or 0)):
            norm = f"{d.normalized:.1f}" if d.normalized is not None else "—"
            ci = f"[{d.ci_lower:.3f}, {d.ci_upper:.3f}]" if (d.ci_lower is not None and d.ci_upper is not None) else "—"
            lines.append(f"| {d.name} | {d.value:.4f} | {norm} | {ci} |")
        lines.append("")

    # --- 构建 Markdown ---
    md: List[str] = []
    md.append(f"# Harness 模型评测报告")
    md.append("")
    md.append(f"> **评测时间**: {created_at[:19] if created_at else '—'}")
    md.append(f"> **评测平台**: Harness v1.0（基于 LangGraph 调度引擎）")
    md.append(f"> **任务 ID**: `{task_id}`")
    md.append("")

    # 一、模型信息
    md.append("---")
    md.append("")
    md.append("## 一、被测模型")
    md.append("")
    md.append(f"| 属性 | 值 |")
    md.append(f"|------|----|")
    md.append(f"| 模型名称 | {model_name} |")
    if model_full_name:
        md.append(f"| API 模型名 | `{model_full_name}` |")
    md.append(f"| 模型类型 | {model_type} |")
    md.append(f"| 适配器 | {adapter_type or 'openai_api'} |")
    if api_base:
        md.append(f"| API Base | {api_base} |")
    info_labels = [("parameters", "参数量"), ("context_window", "上下文窗口"), ("developer", "开发商"),
                   ("architecture", "架构"), ("release_date", "发布日期"), ("knowledge_cutoff", "知识截止"),
                   ("languages", "支持语言")]
    for key, label in info_labels:
        if model_info_dict.get(key):
            md.append(f"| {label} | {model_info_dict[key]} |")
    md.append("")

    # 二、数据集
    md.append("## 二、评测数据集")
    md.append("")
    md.append(f"| 属性 | 值 |")
    md.append(f"|------|----|")
    md.append(f"| 数据集名称 | {dataset_name} |")
    md.append(f"| 数据源 | {dataset_source} |")
    md.append(f"| 样本数 | {len(results)} |")
    md.append(f"| 任务状态 | {task_status} |")
    md.append("")

    # 二点五：详细文字分析
    general_dims = [d for d in score_details if _match(d.name, GENERAL_KEYS) and d.normalized is not None]
    code_dims = [d for d in score_details if _match(d.name, CODE_KEYS) and d.normalized is not None]
    judge_dims = [d for d in score_details if _match(d.name, JUDGE_KEYS) and d.normalized is not None]
    embed_dims = [d for d in score_details if _match(d.name, EMBED_KEYS) and d.normalized is not None]
    quality_dims_list = [d for d in score_details if _match(d.name, QUALITY_KEYS) and d.normalized is not None]
    eff_dims = [d for d in score_details if _match(d.name, EFF_KEYS) and d.normalized is not None]

    # 构建 report 包装对象以传入 inter_rater_reliability
    class _ReportWrapper:
        def __init__(self, irr):
            self.inter_rater_reliability = irr

    _build_narrative_analysis(md, score_details, quality_score, efficiency_score,
                              _ReportWrapper(inter_rater), model_name, dataset_name,
                              avg_latency_ms, token_count, cost_est,
                              general_dims, code_dims, judge_dims, embed_dims,
                              quality_dims_list, eff_dims, len(results))

    # 三、综合得分
    if quality_score is not None or efficiency_score is not None:
        md.append("## 三、综合得分")
        md.append("")
        md.append("| 维度 | 得分 | 说明 |")
        md.append("|------|:----:|------|")
        if quality_score is not None:
            md.append(f"| **Quality Score** | **{quality_score:.1f}** | 所有非效率类指标的归一化平均（`results.py:Q148`） |")
        if efficiency_score is not None:
            md.append(f"| **Efficiency Score** | **{efficiency_score:.1f}** | 延迟 + Token 消耗的反向归一化（`results.py:Q200-Q211`） |")
        if avg_latency_ms is not None:
            md.append(f"| 平均延迟 | {avg_latency_ms:.0f} ms | — |")
        if token_count > 0:
            md.append(f"| Token 总量 | {token_count:,} | — |")
        if cost_est is not None:
            price = _lookup_price(model_full_name)
            md.append(f"| 估算费用 | \\${cost_est:.4f} | prompt={total_prompt:,} × \\${price['prompt']}/K + completion={total_completion:,} × \\${price['completion']}/K |")
        md.append("")

    md.append("## 四、各维度得分")
    md.append("")
    _fmt_section(general_dims, "通用指标（General）", md)
    _fmt_section(code_dims, "代码指标（Code）", md)
    _fmt_section(judge_dims, "Judge 评分（1-5 分制归一化）", md)
    _fmt_section(embed_dims, "向量相似度（Embedding）", md)
    _fmt_section(quality_dims_list, "质量诊断（Quality）", md)
    _fmt_section(eff_dims, "效率指标（Efficiency）", md)

    # 五、雷达图数据（JSON block 供前端渲染）
    radar_categories = []
    radar_general, radar_judge, radar_code, radar_embed = [], [], [], []
    for d in score_details:
        if d.normalized is None:
            continue
        if _match(d.name, GENERAL_KEYS):
            radar_general.append({"name": d.name, "value": round(d.normalized, 1)})
        elif _match(d.name, JUDGE_KEYS):
            radar_judge.append({"name": d.name, "value": round(d.normalized, 1)})
        elif _match(d.name, CODE_KEYS):
            radar_code.append({"name": d.name, "value": round(d.normalized, 1)})
        elif _match(d.name, EMBED_KEYS):
            radar_embed.append({"name": d.name, "value": round(d.normalized, 1)})

    all_radar_items = radar_general + radar_judge + radar_code + radar_embed
    if all_radar_items:
        radar_names = [it["name"] for it in all_radar_items]
        radar_values = [it["value"] for it in all_radar_items]
        md.append("## 五、雷达图数据")
        md.append("")
        md.append("```json")
        md.append(json.dumps({"labels": radar_names, "values": radar_values}, ensure_ascii=False))
        md.append("```")
        md.append("")

    # 六、LLM 分析
    if report.analysis_text:
        md.append("## 六、LLM 定性分析")
        md.append("")
        md.append(report.analysis_text)
        md.append("")

    # 七、逐样本结果（前 20 条摘要，含元数据）
    if results:
        md.append("## 七、逐样本结果（前 20 条）")
        md.append("")
        for i, r in enumerate(results[:20]):
            inp = (r.input or "")[:120]
            pred = (r.prediction or "")[:120]
            md.append(f"**样本 {i+1}** (ID: `{r.sample_id}`)")
            md.append(f"- 输入: {inp}{'...' if len(r.input or '') > 120 else ''}")
            md.append(f"- 预测: {pred}{'...' if len(r.prediction or '') > 120 else ''}")
            if r.reference:
                ref = str(r.reference)[:80]
                md.append(f"- 参考: {ref}")
            # 元数据（延迟、Token）
            try:
                parsed = json.loads(r.parsed_result) if r.parsed_result else {}
                meta = parsed.get("metadata", {})
                lat = meta.get("latency")
                if isinstance(lat, (int, float)):
                    md.append(f"- 延迟: {lat * 1000:.0f} ms")
                pt = meta.get("prompt_tokens")
                ct = meta.get("completion_tokens")
                if isinstance(pt, (int, float)) and isinstance(ct, (int, float)):
                    md.append(f"- Token: prompt={int(pt)}, completion={int(ct)}")
                out = parsed.get("output")
                if out:
                    output_str = str(out)[:100]
                    md.append(f"- 输出: {output_str}{'...' if len(str(out)) > 100 else ''}")
            except Exception:
                pass
            try:
                scores_obj = json.loads(r.scores) if r.scores else {}
                key_scores = []
                for sk, sv in scores_obj.items():
                    if isinstance(sv, dict):
                        for ssk, ssv in sv.items():
                            if isinstance(ssv, (int, float)):
                                key_scores.append(f"{sk}.{ssk}={ssv:.4f}")
                    elif isinstance(sv, (int, float)):
                        key_scores.append(f"{sk}={sv:.4f}")
                if key_scores:
                    md.append(f"- 分数: {', '.join(key_scores[:5])}")
            except Exception:
                pass
            md.append("")

    # 八、归一化说明
    md.append("---")
    md.append("")
    md.append("## 附：归一化说明")
    md.append("")
    md.append("- **[0, 1] 越高越好**（accuracy, f1, bleu 等）：`value × 100`")
    md.append("- **[0, 1] 越低越好**（wer, cer, ece 等）：`(1 - value) × 100`")
    md.append("- **[-1, 1] 双极性**（cosine, pearson, spearman）：`(value + 1) / 2 × 100`")
    md.append("- **Judge 1-5 分制**：`(value - 1) / 4 × 100`")
    md.append("- **Length Ratio**：`(1 - |1 - value|) × 100`")
    md.append("- **延迟**：`max(0, min(100, 100 - (avg_ms - 500) / 45))`")
    md.append("- **Token**：`max(0, min(100, 100 - (avg_tok - 100) / 19))`")
    md.append("")
    md.append(f"> 归一化逻辑见 `backend/app/metrics/normalize.py` | 费用估算见 `backend/app/api/results.py:_lookup_price()`")

    full_md = "\n".join(md)
    return PlainTextResponse(
        content=full_md,
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename={task_id}_report.md"}
    )


# 报告对比（放在 /api/reports 前缀下）
compare_router = APIRouter(prefix="/api/reports", tags=["reports"])


@compare_router.post("/compare")
def compare_reports(data: CompareRequest, db: Session = Depends(get_db)):
    """多任务横向对比（含显著性检验）"""
    result = []
    all_per_sample_scores = {}  # task_id -> per_sample_scores

    for tid in data.task_ids[:10]:
        report = db.query(db_models.EvalReport).filter(db_models.EvalReport.task_id == tid).first()
        if not report:
            continue
        task = db.query(db_models.EvalTask).filter(db_models.EvalTask.task_id == tid).first()
        model_name = "Unknown"
        if task and task.model_config_id:
            model = db.query(db_models.ModelConfig).filter(db_models.ModelConfig.id == task.model_config_id).first()
            if model:
                model_name = model.name

        # 获取逐样本分数
        eval_results = db.query(db_models.EvalResult).filter(db_models.EvalResult.task_id == tid).all()
        per_sample = []
        for r in eval_results:
            try:
                sample_scores = json.loads(r.scores) if r.scores else {}
                per_sample.append(sample_scores)
            except Exception:
                per_sample.append({})
        all_per_sample_scores[tid] = per_sample

        response = EvalReportResponse.model_validate(report)
        score_details = _compute_score_details(report.overall_scores)
        response.score_details = score_details
        result.append({
            "task_id": tid,
            "dataset_name": task.dataset_name if task else "",
            "model_name": model_name,
            **response.model_dump(),
        })

    # 如果只有两个任务，计算显著性检验
    if len(result) == 2 and data.task_ids[0] in all_per_sample_scores and data.task_ids[1] in all_per_sample_scores:
        scores_a = all_per_sample_scores[data.task_ids[0]]
        scores_b = all_per_sample_scores[data.task_ids[1]]
        if scores_a and scores_b:
            stat_report = compute_statistical_report(scores_a, scores_b)
            result.append({"statistical_comparison": stat_report})

    return result


@compare_router.post("/compare/markdown")
def export_compare_markdown(data: CompareRequest, db: Session = Depends(get_db)):
    """生成模型对比 Markdown 报告，含对比表格、文字分析、统计显著性"""
    md: List[str] = []
    md.append("# Harness 模型对比报告")
    md.append("")
    md.append(f"> **对比模型数**: {len(data.task_ids)}")
    md.append(f"> **评测平台**: Harness v1.0")
    md.append("")
    md.append("---")
    md.append("")

    # 收集所有数据
    reports_data = []
    all_per_sample = {}

    for tid in data.task_ids[:10]:
        report = db.query(db_models.EvalReport).filter(db_models.EvalReport.task_id == tid).first()
        if not report:
            continue
        task = db.query(db_models.EvalTask).filter(db_models.EvalTask.task_id == tid).first()
        if not task:
            continue

        model_name = "Unknown"
        model_full_name = ""
        model_type = "chat"
        model_info_dict = {}
        adapter_type = ""
        api_base = ""
        if task.model_config_id:
            model = db.query(db_models.ModelConfig).filter(db_models.ModelConfig.id == task.model_config_id).first()
            if model:
                model_name = model.name
                model_full_name = model.model_name or ""
                model_type = model.model_type or "chat"
                adapter_type = model.adapter_type or ""
                api_base = model.api_base or ""
                if model.model_info:
                    try:
                        model_info_dict = json.loads(model.model_info) if isinstance(model.model_info, str) else model.model_info
                    except Exception:
                        pass

        score_details = _compute_score_details(report.overall_scores)

        # 效率数据
        eval_results = db.query(db_models.EvalResult).filter(db_models.EvalResult.task_id == tid).all()
        per_sample = []
        latencies, total_tok = [], 0
        for r in eval_results:
            try:
                parsed = json.loads(r.parsed_result) if r.parsed_result else {}
                meta = parsed.get("metadata", {})
                lat = meta.get("latency")
                if isinstance(lat, (int, float)) and lat > 0:
                    latencies.append(float(lat) * 1000)
                tt = meta.get("total_tokens", 0)
                if isinstance(tt, (int, float)):
                    total_tok += int(tt)

                sample_scores = json.loads(r.scores) if r.scores else {}
                per_sample.append(sample_scores)
            except Exception:
                per_sample.append({})
        all_per_sample[tid] = per_sample
        avg_lat = round(sum(latencies) / len(latencies), 1) if latencies else None

        reports_data.append({
            "task_id": tid,
            "model_name": model_name,
            "model_full_name": model_full_name,
            "model_type": model_type,
            "model_info": model_info_dict,
            "adapter_type": adapter_type,
            "api_base": api_base,
            "dataset_name": task.dataset_name or "",
            "score_details": score_details,
            "sample_count": len(eval_results),
            "avg_latency_ms": avg_lat,
            "total_tokens": total_tok,
            "report": report,
        })

    if len(reports_data) < 2:
        raise HTTPException(status_code=400, detail="需要至少 2 个有效任务")

    # 计算统计显著性（2 模型时）
    stat_report = None
    if len(reports_data) == 2:
        tids = [r["task_id"] for r in reports_data]
        if tids[0] in all_per_sample and tids[1] in all_per_sample:
            scores_a = all_per_sample[tids[0]]
            scores_b = all_per_sample[tids[1]]
            if scores_a and scores_b:
                stat_report = compute_statistical_report(scores_a, scores_b)

    # --- 一、参测模型汇总 ---
    md.append("## 一、参测模型")
    md.append("")
    info_labels = [("parameters", "参数量"), ("context_window", "上下文窗口"), ("developer", "开发商"),
                   ("architecture", "架构"), ("release_date", "发布日期"), ("knowledge_cutoff", "知识截止"),
                   ("languages", "支持语言")]
    for rd in reports_data:
        md.append(f"### {rd['model_name']}")
        md.append("")
        md.append(f"| 属性 | 值 |")
        md.append(f"|------|----|")
        if rd['model_full_name']:
            md.append(f"| API 模型名 | `{rd['model_full_name']}` |")
        md.append(f"| 模型类型 | {rd['model_type']} |")
        if rd.get('adapter_type'):
            md.append(f"| 适配器 | {rd['adapter_type']} |")
        if rd.get('api_base'):
            md.append(f"| API Base | {rd['api_base']} |")
        # 模型固定参数
        mi = rd.get('model_info', {})
        if isinstance(mi, dict):
            for key, label in info_labels:
                if mi.get(key):
                    md.append(f"| {label} | {mi[key]} |")
        md.append(f"| 数据集 | {rd['dataset_name']} |")
        md.append(f"| 样本数 | {rd['sample_count']} |")
        if rd['avg_latency_ms'] is not None:
            md.append(f"| 平均延迟 | {rd['avg_latency_ms']:.0f} ms |")
        if rd['total_tokens'] > 0:
            md.append(f"| Token 总量 | {rd['total_tokens']:,} |")
        md.append("")

    # --- 二、归一化得分对比表 ---
    md.append("## 二、归一化得分对比表")
    md.append("")
    md.append("> 所有指标归一化到 0-100，颜色越绿越好")
    md.append("")

    # 收集所有指标名
    all_metric_names = []
    seen = set()
    for rd in reports_data:
        for d in rd["score_details"]:
            if d.normalized is not None and d.name not in seen:
                seen.add(d.name)
                all_metric_names.append(d.name)

    # 表头
    header = "| 指标 |"
    sep = "|------|"
    for rd in reports_data:
        header += f" {rd['model_name']} |"
        sep += ":----:|"
    if stat_report:
        header += " 胜出方 | 显著性 |"
        sep += "------|------|"
    md.append(header)
    md.append(sep)

    for mname in all_metric_names:
        row = f"| `{mname}` |"
        best_val = -1
        best_idx = -1
        for i, rd in enumerate(reports_data):
            d = next((x for x in rd["score_details"] if x.name == mname), None)
            if d and d.normalized is not None:
                row += f" **{d.normalized:.1f}** |"
                if d.normalized > best_val:
                    best_val = d.normalized
                    best_idx = i
            else:
                row += " — |"

        if stat_report and len(reports_data) == 2:
            # 查找统计结果
            metric_key = None
            for k in (stat_report.get("metrics") or {}).keys():
                if mname == k or mname.endswith('.' + k) or k.endswith('.' + mname):
                    metric_key = k
                    break
            if metric_key and metric_key in (stat_report.get("metrics") or {}):
                mc = stat_report["metrics"][metric_key]
                winner_label = "持平" if mc.get("winner") == 'tie' else (reports_data[0]['model_name'] if mc["winner"] == 'A' else reports_data[1]['model_name'])
                sig_mark = ""
                if mc.get("t_test", {}).get("significant_001"):
                    sig_mark = "**"
                elif mc.get("t_test", {}).get("significant_005"):
                    sig_mark = "*"
                row += f" {winner_label} | p={mc['t_test']['p_value']:.4f}{sig_mark} |"
            else:
                row += " — | — |"
        md.append(row)
    md.append("")

    # --- 三、详细文字分析 ---
    md.append("## 三、详细文字分析")
    md.append("")
    _build_compare_narrative(md, reports_data, stat_report)

    # --- 四、统计显著性分析 ---
    if stat_report:
        md.append("## 四、统计显著性分析")
        md.append("")
        md.append(f"| 模型 | 显著胜出指标 | 显著劣势指标 | 无显著差异 |")
        md.append(f"|------|:----------:|:----------:|:--------:|")
        summary = stat_report.get("summary", {})
        md.append(f"| {reports_data[0]['model_name']} | {summary.get('A_wins', 0)} | {summary.get('B_wins', 0)} | {summary.get('ties', 0)} |")
        md.append(f"| {reports_data[1]['model_name']} | {summary.get('B_wins', 0)} | {summary.get('A_wins', 0)} | {summary.get('ties', 0)} |")
        md.append("")
        md.append(f"**总体优胜**: {summary.get('overall_winner', 'tie')}")
        md.append("")
        md.append("> Welch's t-test, α=0.05 | * p<0.05 | ** p<0.01")
        md.append("")

    # --- 附：归一化说明 ---
    md.append("---")
    md.append("")
    md.append("## 附：归一化说明")
    md.append("")
    md.append("- **[0, 1] 越高越好**：`value × 100`")
    md.append("- **[0, 1] 越低越好**：`(1 - value) × 100`")
    md.append("- **[-1, 1] 双极性**：`(value + 1) / 2 × 100`")
    md.append("- **Judge 1-5 分制**：`(value - 1) / 4 × 100`")
    md.append("")

    full_md = "\n".join(md)
    return PlainTextResponse(
        content=full_md,
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": "attachment; filename=model_compare_report.md"}
    )


# 趋势分析路由
@compare_router.get("/trend")
def get_trend(
    model_config_id: Optional[int] = None,
    dataset_name: Optional[str] = None,
    db: Session = Depends(get_db),
):
    """获取评测历史趋势数据（同一模型/数据集的得分变化曲线）"""
    query = db.query(db_models.EvalTask).filter(
        db_models.EvalTask.status == "success"
    )
    if model_config_id:
        query = query.filter(db_models.EvalTask.model_config_id == model_config_id)
    if dataset_name:
        query = query.filter(db_models.EvalTask.dataset_name == dataset_name)

    tasks = query.order_by(db_models.EvalTask.created_at.asc()).all()
    if not tasks:
        return []

    trend_data = []
    for t in tasks:
        report = db.query(db_models.EvalReport).filter(db_models.EvalReport.task_id == t.task_id).first()
        if not report or not report.overall_scores:
            continue

        # 获取模型名
        model_name = "Unknown"
        if t.model_config_id:
            model = db.query(db_models.ModelConfig).filter(db_models.ModelConfig.id == t.model_config_id).first()
            if model:
                model_name = model.name

        # 解析分数
        score_details = _compute_score_details(report.overall_scores)

        trend_data.append({
            "task_id": t.task_id,
            "model_name": model_name,
            "dataset_name": t.dataset_name,
            "created_at": t.created_at.isoformat() if t.created_at else None,
            "score_details": [sd.model_dump() for sd in score_details],
            "overall_avg": sum(sd.normalized for sd in score_details if sd.normalized is not None) / max(1, len([sd for sd in score_details if sd.normalized is not None])),
        })

    return trend_data
