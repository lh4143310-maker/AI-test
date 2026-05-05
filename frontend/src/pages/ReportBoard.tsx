import { useEffect, useState, useRef } from 'react';
import { useSearchParams, useNavigate } from 'react-router-dom';
import * as echarts from 'echarts';
import { listTasks, getReport, getResults, exportCSV, exportJSON, exportMarkdown, getTaskWeights, updateTaskWeights, getTrend } from '../api/client';

function renderMarkdown(text: string): string {
  const esc = (s: string) => s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
  let t = esc(text || '');
  // 行内格式
  t = t.replace(/\*\*(.+?)\*\*/g, '<strong class="text-slate-800">$1</strong>');
  t = t.replace(/\*(.+?)\*/g, '<em>$1</em>');
  t = t.replace(/`(.+?)`/g, '<code class="bg-slate-100 px-1 rounded text-xs font-mono text-cyan-600">$1</code>');
  // 将连续空行转为段落分隔，单换行转为行内换行
  t = t.replace(/\n{3,}/g, '\n\n');
  t = t.replace(/\n\n/g, '<br><br>');
  t = t.replace(/\n/g, '<br>');
  return t;
}

interface ModelInfo {
  parameters?: string; context_window?: string; developer?: string;
  release_date?: string; architecture?: string; knowledge_cutoff?: string; languages?: string;
}

interface Task {
  task_id: string; dataset_name: string; status: string; created_at: string; model_info?: ModelInfo | null;
}

interface ScoreDetail {
  name: string; value: number; ci_lower: number | null; ci_upper: number | null; normalized: number | null;
}

interface Report {
  overall_scores: string | null;
  score_details: ScoreDetail[] | null;
  analysis_text: string | null;
  generated_at: string;
  model_info?: ModelInfo | null;
  quality_score: number | null;
  efficiency_score: number | null;
  inter_rater_reliability: number | null;
  latency_ms: number | null;
  total_tokens: number | null;
  total_cost_estimate: number | null;
}

interface Result {
  sample_id: string; input: string; prediction: string; reference: string; scores: string;
}

interface WeightItem { metric_id: string; weight: number; }

export default function ReportBoard() {
  const [searchParams, setSearchParams] = useSearchParams();
  const navigate = useNavigate();
  const [tasks, setTasks] = useState<Task[]>([]);
  const [selectedTask, setSelectedTask] = useState<string>(searchParams.get('task') || '');
  const [report, setReport] = useState<Report | null>(null);
  const [results, setResults] = useState<Result[]>([]);
  const radarRef = useRef<HTMLDivElement>(null);

  // Weight config
  const [weights, setWeights] = useState<WeightItem[]>([]);
  const [showWeights, setShowWeights] = useState(false);
  const [trendData, setTrendData] = useState<any[]>([]);
  const trendChartRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    listTasks().then(r => {
      const done = r.data.filter((t: Task) => ['success', 'failed', 'cancelled'].includes(t.status));
      setTasks(done);
      // 页面首次加载时自动选中第一个任务
      if (done.length > 0 && !searchParams.get('task')) {
        const firstId = done[0].task_id;
        setSelectedTask(firstId);
        setSearchParams({ task: firstId });
      }
    });
  }, []);

  useEffect(() => {
    if (!selectedTask) return;
    getReport(selectedTask).then(r => setReport(r.data)).catch(() => setReport(null));
    getResults(selectedTask).then(r => setResults(r.data)).catch(() => setResults([]));
    getTaskWeights(selectedTask).then(r => {
      setWeights(r.data?.weights || []);
    }).catch(() => setWeights([]));

    // 加载趋势数据（同数据集的历史得分）
    const task = tasks.find(t => t.task_id === selectedTask);
    if (task?.dataset_name) {
      getTrend(undefined, task.dataset_name).then(r => setTrendData(r.data || [])).catch(() => setTrendData([]));
    }
  }, [selectedTask, tasks]);

  // 雷达图渲染（多维度综合视图）
  useEffect(() => {
    if (!radarRef.current || !report?.score_details?.length) return;
    const details = report.score_details.filter(d => d.normalized != null);
    if (details.length < 3) return;

    // 指标名中文映射
    const NAME_CN: Record<string, string> = {
      accuracy: '准确率', f1: 'F1 分数', exact_match: '完全匹配', precision: '精确率', recall: '召回率',
      chrf: 'chrF', meteor: 'METEOR', bleu: 'BLEU', rouge: 'ROUGE',
      edit_distance: '编辑距离', cer: '字符错误率', wer: '词错误率', jaccard: 'Jaccard', length_ratio: '长度比',
      repetition: '重复度', distinct: '多样性', self_bleu: 'Self-BLEU',
      judge_coherence: '连贯性', judge_factuality: '事实性', judge_helpfulness: '有用性', judge_overall: '综合质量', judge_safety: '安全性',
      pass_at: 'Pass@k', code_execution: '代码执行', syntax_valid: '语法有效性',
      cosine_similarity: '余弦相似度', pearson_correlation: 'Pearson相关性', spearman_correlation: 'Spearman相关性',
      ece: '校准误差', hallucination: '幻觉率', contradiction: '矛盾率',
      avg_latency: '平均延迟', latency_p50: 'P50延迟', latency_p95: 'P95延迟', latency_p99: 'P99延迟',
      response_length: '回复长度', total_tokens: 'Token消耗', cost_estimate: '估算成本',
    };
    const cnName = (name: string) => {
      const lower = name.toLowerCase();
      for (const [key, cn] of Object.entries(NAME_CN)) {
        if (lower.includes(key)) return cn;
      }
      return name;
    };

    // 分类体系：按维度归类所有指标
    const CATEGORIES: { tag: string; keys: string[] }[] = [
      { tag: '通用文本', keys: ['accuracy', 'f1', 'exact_match', 'precision', 'recall'] },
      { tag: '生成质量', keys: ['chrf', 'meteor', 'bleu', 'rouge', 'repetition', 'distinct', 'self_bleu'] },
      { tag: '错误率', keys: ['edit_distance', 'cer', 'wer', 'jaccard', 'length_ratio'] },
      { tag: 'Judge 评分', keys: ['judge_coherence', 'judge_factuality', 'judge_helpfulness', 'judge_overall', 'judge_safety'] },
      { tag: '代码能力', keys: ['pass_at', 'code_execution', 'syntax_valid'] },
      { tag: '语义相似度', keys: ['cosine_similarity', 'pearson_correlation', 'spearman_correlation'] },
      { tag: '质量诊断', keys: ['ece', 'hallucination', 'contradiction'] },
      { tag: '效率', keys: ['avg_latency', 'latency_p50', 'latency_p95', 'latency_p99', 'total_tokens', 'cost_estimate', 'response_length'] },
    ];

    const match = (name: string, keys: string[]) => keys.some(k => name.toLowerCase().includes(k));

    // 按分类归组，每类内按归一化得分降序
    const grouped: { tag: string; items: typeof details }[] = [];
    const ungrouped: typeof details = [];
    for (const d of details) {
      let placed = false;
      for (const cat of CATEGORIES) {
        if (match(d.name, cat.keys)) {
          let group = grouped.find(g => g.tag === cat.tag);
          if (!group) { group = { tag: cat.tag, items: [] }; grouped.push(group); }
          group.items.push(d);
          placed = true;
          break;
        }
      }
      if (!placed) ungrouped.push(d);
    }

    // 逐组选出最优指标，均匀覆盖所有分类
    const MAX_AXES = 12;
    const selected: typeof details = [];
    const usedTags = new Set<string>();

    // 先每组至少选 2 个（够 2 个的话）
    for (const g of grouped) {
      const sorted = [...g.items].sort((a, b) => (b.normalized ?? 0) - (a.normalized ?? 0));
      const pick = sorted.slice(0, 2);
      selected.push(...pick);
      usedTags.add(g.tag);
    }

    // 如果还不够 12 个，从每类继续补充
    if (selected.length < MAX_AXES) {
      for (const g of grouped) {
        if (selected.length >= MAX_AXES) break;
        const sorted = [...g.items].sort((a, b) => (b.normalized ?? 0) - (a.normalized ?? 0));
        for (const d of sorted) {
          if (selected.length >= MAX_AXES) break;
          if (!selected.includes(d)) selected.push(d);
        }
      }
    }

    // 如果还是没有（比如没有分类的指标），补齐未分类的
    if (selected.length < MAX_AXES && ungrouped.length > 0) {
      const extra = ungrouped.sort((a, b) => (b.normalized ?? 0) - (a.normalized ?? 0)).slice(0, MAX_AXES - selected.length);
      selected.push(...extra);
      if (extra.length > 0) usedTags.add('其他');
    }

    if (selected.length < 3) return;

    // 构建动态副标题
    const tagOrder = CATEGORIES.map(c => c.tag).filter(t => usedTags.has(t));
    if (usedTags.has('其他')) tagOrder.push('其他');
    const subtitleText = tagOrder.join(' · ');

    // 更新 JSX 副标题（通过 data 属性）
    const subtitleEl = radarRef.current.parentElement?.querySelector('.radar-subtitle') as HTMLElement | null;
    if (subtitleEl) subtitleEl.textContent = subtitleText;

    const indicator: { name: string; max: number }[] = selected.map(d => ({
      name: cnName(d.name), max: 100,
    }));
    const flatValues = selected.map(d => d.normalized ?? 0);

    const chart = echarts.init(radarRef.current);
    chart.setOption({
      tooltip: {
        trigger: 'item',
        backgroundColor: 'rgba(255,255,255,0.95)',
        borderColor: '#e2e8f0',
        textStyle: { color: '#1e293b', fontSize: 12 },
      },
      legend: { bottom: 0, data: ['得分'], textStyle: { color: '#64748b', fontSize: 11 } },
      radar: {
        center: ['50%', '45%'],
        radius: '65%',
        indicator,
        axisName: { color: '#64748b', fontSize: 9, borderRadius: 3, padding: [2, 4] },
        shape: 'polygon',
        splitNumber: 5,
        axisLine: { lineStyle: { color: 'rgba(148,163,184,0.3)' } },
        splitLine: { lineStyle: { color: 'rgba(148,163,184,0.2)' } },
        splitArea: { areaStyle: { color: ['rgba(6,182,212,0.02)', 'rgba(6,182,212,0.04)'] } },
      },
      series: [{
        type: 'radar',
        name: '得分',
        data: [{ value: flatValues, name: modelInfo?.developer || '模型' }],
        symbol: 'circle',
        symbolSize: 6,
        lineStyle: { color: '#06b6d4', width: 2 },
        areaStyle: { color: 'rgba(6,182,212,0.12)' },
        itemStyle: { color: '#06b6d4' },
      }],
    });
    chart.resize();
    return () => chart.dispose();
  }, [report]);

  // 趋势图渲染
  useEffect(() => {
    if (!trendChartRef.current || trendData.length < 2) return;

    const chart = echarts.init(trendChartRef.current);
    const colors = ['#06b6d4', '#3b82f6', '#8b5cf6', '#10b981', '#f59e0b', '#ef4444'];

    // 按模型分组
    const modelMap = new Map<string, any[]>();
    trendData.forEach(d => {
      const list = modelMap.get(d.model_name) || [];
      list.push(d);
      modelMap.set(d.model_name, list);
    });

    const series = Array.from(modelMap.entries()).map(([name, points], i) => ({
      name,
      type: 'line' as const,
      data: points.map(p => [p.created_at, Math.round(p.overall_avg * 10) / 10]),
      smooth: true,
      symbol: 'circle' as const,
      symbolSize: 8,
      lineStyle: { color: colors[i % colors.length], width: 2.5 },
      itemStyle: { color: colors[i % colors.length] },
    }));

    chart.setOption({
      tooltip: {
        trigger: 'axis',
        backgroundColor: 'rgba(255,255,255,0.95)',
        borderColor: '#e2e8f0',
        textStyle: { color: '#1e293b', fontSize: 12 },
        formatter: (params: any) => {
          if (!params?.length) return '';
          const t = params[0];
          const date = new Date(t.value[0]).toLocaleString('zh-CN', { timeZone: 'Asia/Shanghai', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' });
          let html = `<strong>${date}</strong><br/>`;
          params.forEach((p: any) => {
            html += `${p.marker} ${p.seriesName}: <strong>${p.value[1]}</strong><br/>`;
          });
          return html;
        },
      },
      legend: { bottom: 0, textStyle: { color: '#64748b', fontSize: 11 } },
      grid: { left: '3%', right: '5%', bottom: '12%', top: '8%', containLabel: true },
      xAxis: {
        type: 'time',
        axisLabel: { color: '#64748b', fontSize: 10, formatter: '{MM}/{dd} {HH}:{mm}' },
        axisLine: { lineStyle: { color: '#e2e8f0' } },
      },
      yAxis: {
        type: 'value', min: 0, max: 100,
        axisLabel: { color: '#64748b', fontSize: 10 },
        splitLine: { lineStyle: { color: '#e2e8f0', type: 'dashed' } },
      },
      series,
    });

    chart.resize();
    return () => chart.dispose();
  }, [trendData]);

  const handleSelectTask = (id: string) => { setSelectedTask(id); setSearchParams({ task: id }); };

  const scoreDetails = report?.score_details || [];

  // Compute weighted total
  const computeWeightedTotal = () => {
    const sd = scoreDetails.filter(d => d.normalized != null);
    if (sd.length === 0) return { total: 0, count: 0 };
    if (weights.length > 0) {
      const wmap = new Map(weights.map(w => [w.metric_id, w.weight]));
      let weighted = 0, totalW = 0;
      sd.forEach(d => {
        const w = wmap.get(d.name) ?? 1.0;
        weighted += (d.normalized ?? 0) * w;
        totalW += w;
      });
      return { total: totalW > 0 ? weighted / totalW : 0, count: sd.length, weighted: true };
    }
    const total = sd.reduce((s, d) => s + (d.normalized ?? 0), 0) / sd.length;
    return { total, count: sd.length, weighted: false };
  };

  const totalResult = computeWeightedTotal();
  const currentTask = tasks.find(t => t.task_id === selectedTask);
  const modelInfo: ModelInfo | null = report?.model_info || currentTask?.model_info || null;

  const infoFields = [
    { key: 'parameters', label: '参数量' }, { key: 'context_window', label: '上下文窗口' },
    { key: 'developer', label: '开发商' }, { key: 'release_date', label: '发布日期' },
    { key: 'architecture', label: '架构' }, { key: 'knowledge_cutoff', label: '知识截止' },
    { key: 'languages', label: '支持语言' },
  ];

  const scoreColor = (v: number) => v >= 80 ? 'text-emerald-600 neon-text' : v >= 60 ? 'text-cyan-600' : v >= 40 ? 'text-amber-600' : 'text-rose-600';
  const scoreBg = (v: number) => v >= 80 ? 'border-emerald-200 bg-emerald-50' : v >= 60 ? 'border-cyan-200 bg-cyan-50' : v >= 40 ? 'border-amber-200 bg-amber-50' : 'border-rose-200 bg-rose-50';

  const handleSaveWeights = async () => {
    if (!selectedTask) return;
    try {
      await updateTaskWeights(selectedTask, { weights, normalize_method: 'minmax' });
    } catch { /* */ }
    setShowWeights(false);
  };

  return (
    <div className="space-y-6">
      <div className="fade-in-up">
        <h1 className="text-3xl font-black text-slate-800 tracking-tight"><span className="neon-text">报告看板</span></h1>
        <p className="text-sm text-slate-500 mt-1">查看已完成任务的评测报告与详细结果</p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* 任务列表 */}
        <div className="lg:col-span-1 relative rounded-2xl glass-panel top-accent overflow-hidden fade-in-up" style={{ animationDelay: '0.1s' }}>
          <div className="px-5 py-4 border-b border-slate-200 flex items-center gap-2.5">
            <div className="w-7 h-7 rounded-lg bg-cyan-50 border border-cyan-200 flex items-center justify-center">
              <svg className="w-3.5 h-3.5 text-cyan-600" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 5H7a2 2 0 00-2 2v12a2 2 0 002 2h10a2 2 0 002-2V7a2 2 0 00-2-2h-2M9 5a2 2 0 002 2h2a2 2 0 002-2M9 5a2 2 0 012-2h2a2 2 0 012 2" /></svg>
            </div>
            <span className="text-sm font-bold text-slate-600">已完成任务</span>
          </div>
          <div className="max-h-[600px] overflow-y-auto">
            {tasks.map(t => (
              <button key={t.task_id} onClick={() => handleSelectTask(t.task_id)}
                className={`w-full text-left px-5 py-3.5 border-b border-slate-100 text-sm transition-all ${
                  selectedTask === t.task_id ? 'bg-cyan-50 border-l-2 border-l-cyan-500' : 'hover:bg-slate-50'
                }`}
              >
                <div className="font-bold text-slate-700">{t.dataset_name}</div>
                <div className="text-xs text-slate-400 mt-1 font-mono">{t.task_id.slice(0, 8)} · {new Date(t.created_at).toLocaleString('zh-CN', { timeZone: 'Asia/Shanghai', year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: false })}</div>
              </button>
            ))}
            {tasks.length === 0 && (
              <div className="px-5 py-12 text-center">
                <div className="w-10 h-10 rounded-xl bg-slate-100 border border-slate-200 flex items-center justify-center mx-auto mb-3">
                  <svg className="w-4 h-4 text-slate-300" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 5H7a2 2 0 00-2 2v12a2 2 0 002 2h10a2 2 0 002-2V7a2 2 0 00-2-2h-2M9 5a2 2 0 002 2h2a2 2 0 002-2M9 5a2 2 0 012-2h2a2 2 0 012 2" /></svg>
                </div>
                <p className="text-xs text-slate-400">暂无已完成的任务</p>
              </div>
            )}
          </div>
        </div>

        {/* 报告详情 */}
        <div className="lg:col-span-2 space-y-5 fade-in-up" style={{ animationDelay: '0.15s' }}>
          {!selectedTask && (
            <div className="relative rounded-2xl glass-panel top-accent p-16 text-center overflow-hidden">
              <div className="absolute inset-0 bg-circuit opacity-10 pointer-events-none" />
              <div className="w-16 h-16 rounded-2xl bg-slate-100 border border-slate-200 flex items-center justify-center mx-auto mb-5 relative z-10">
                <svg className="w-7 h-7 text-slate-300" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 19v-6a2 2 0 00-2-2H5a2 2 0 00-2 2v6a2 2 0 002 2h2a2 2 0 002-2zm0 0V9a2 2 0 012-2h2a2 2 0 012 2v10m-6 0a2 2 0 002 2h2a2 2 0 002-2m0 0V5a2 2 0 012-2h2a2 2 0 012 2v14a2 2 0 01-2 2h-2a2 2 0 01-2-2z" /></svg>
              </div>
              <p className="text-sm text-slate-400 font-medium relative z-10">请从左侧选择一个任务查看报告</p>
            </div>
          )}

          {selectedTask && (<>
            {/* 报告头部 */}
            <div className="relative flex items-center justify-between rounded-2xl glass-panel top-accent p-5 overflow-hidden">
              <div>
                <h2 className="text-lg font-bold text-slate-700">评测报告</h2>
                {report?.generated_at && <p className="text-[11px] text-slate-400 font-mono mt-0.5">生成时间: {new Date(report.generated_at).toLocaleString('zh-CN')}</p>}
              </div>
              <div className="flex items-center gap-2">
                <button onClick={() => setShowWeights(!showWeights)} className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl border border-slate-200 text-slate-500 text-xs font-bold bg-white hover:bg-slate-50 transition-colors">
                  <svg className="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 6V4m0 2a2 2 0 100 4m0-4a2 2 0 110 4m-6 8a2 2 0 100-4m0 4a2 2 0 110-4m0 4v2m0-6V4m6 6v10m6-2a2 2 0 100-4m0 4a2 2 0 110-4m0 4v2m0-6V4" /></svg>权重
                </button>
                <a href={exportCSV(selectedTask)} download className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-gradient-to-r from-cyan-500 to-blue-600 text-white text-xs font-bold shadow-md shadow-cyan-500/20 hover:shadow-cyan-500/35 transition-all">
                  <svg className="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M4 16v1a3 3 0 003 3h10a3 3 0 003-3v-1m-4-4l-4 4m0 0l-4-4m4 4V4" /></svg>
                  导出 CSV
                </a>
                <a href={exportJSON(selectedTask)} download className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-gradient-to-r from-emerald-500 to-teal-600 text-white text-xs font-bold shadow-md shadow-emerald-500/20 hover:shadow-emerald-500/35 transition-all">
                  <svg className="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M4 16v1a3 3 0 003 3h10a3 3 0 003-3v-1m-4-4l-4 4m0 0l-4-4m4 4V4" /></svg>
                  导出 JSON
                </a>
                <a href={exportMarkdown(selectedTask)} download className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-gradient-to-r from-amber-500 to-orange-600 text-white text-xs font-bold shadow-md shadow-amber-500/20 hover:shadow-amber-500/35 transition-all">
                  <svg className="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" /></svg>
                  导出 Markdown
                </a>
                <button onClick={() => navigate(`/samples?task=${selectedTask}`)} className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-gradient-to-r from-violet-500 to-purple-600 text-white text-xs font-bold shadow-md shadow-violet-500/20 hover:shadow-violet-500/35 transition-all">
                  <svg className="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M15 12a3 3 0 11-6 0 3 3 0 016 0z" /><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M2.458 12C3.732 7.943 7.523 5 12 5c4.478 0 8.268 2.943 9.542 7-1.274 4.057-5.064 7-9.542 7-4.477 0-8.268-2.943-9.542-7z" /></svg>
                  审查样本
                </button>
              </div>
            </div>

            {/* Weight Config Panel */}
            {showWeights && (
              <div className="relative rounded-2xl glass-panel top-accent p-5 overflow-hidden fade-in-scale">
                <h3 className="text-sm font-bold text-slate-700 mb-3">指标权重配置</h3>
                <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 gap-3 mb-4">
                  {scoreDetails.map(d => {
                    const w = weights.find(x => x.metric_id === d.name)?.weight ?? 1.0;
                    return (
                      <div key={d.name} className="flex items-center justify-between bg-slate-50 rounded-lg px-3 py-2 border border-slate-200">
                        <span className="text-xs text-slate-600 truncate mr-2 font-mono" title={d.name}>{d.name}</span>
                        <input
                          type="number"
                          min={0}
                          max={10}
                          step={0.5}
                          value={w}
                          onChange={e => {
                            const v = parseFloat(e.target.value) || 0;
                            setWeights(prev => {
                              const copy = [...prev.filter(x => x.metric_id !== d.name)];
                              if (v !== 1.0) copy.push({ metric_id: d.name, weight: v });
                              return copy;
                            });
                          }}
                          className="w-16 text-xs text-center bg-white border border-slate-200 rounded-lg px-2 py-1 text-slate-700 focus:outline-none focus:ring-2 focus:ring-cyan-500/20 focus:border-cyan-500/40"
                        />
                      </div>
                    );
                  })}
                </div>
                <button onClick={handleSaveWeights} className="inline-flex items-center gap-2 px-4 py-2 bg-gradient-to-r from-cyan-500 to-blue-600 text-white rounded-lg text-xs font-bold shadow-sm">
                  <svg className="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 13l4 4L19 7" /></svg>保存权重
                </button>
              </div>
            )}

            {/* 模型参数 */}
            {modelInfo && infoFields.some(f => (modelInfo as any)[f.key]) && (
              <div className="relative rounded-2xl glass-panel top-accent p-5 overflow-hidden">
                <div className="flex items-center gap-2.5 mb-3">
                  <div className="w-7 h-7 rounded-lg bg-cyan-50 border border-cyan-200 flex items-center justify-center">
                    <svg className="w-3.5 h-3.5 text-cyan-600" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M13 16h-1v-4h-1m1-4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" /></svg>
                  </div>
                  <h3 className="text-sm font-bold text-slate-600">被测模型参数</h3>
                </div>
                <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 gap-3">
                  {infoFields.map(f => { const v = (modelInfo as any)[f.key]; if (!v) return null; return (
                    <div key={f.key} className="flex items-center gap-2 bg-slate-100 rounded-lg px-3 py-2 border border-slate-200">
                      <div className="min-w-0"><div className="text-[10px] text-slate-400 font-bold uppercase tracking-wider">{f.label}</div><div className="text-xs text-slate-600 font-medium truncate">{v}</div></div>
                    </div>
                  );})}
                </div>
              </div>
            )}

            {/* 报告总结段落 */}
            {selectedTask && tasks.find(t => t.task_id === selectedTask) && (
              (() => {
                const task = tasks.find(t => t.task_id === selectedTask)!;
                const datasetName = task.dataset_name || '未知数据集';
                const sampleCount = results.length;
                const modelName = modelInfo?.developer || '未知模型';
                const top3 = scoreDetails.slice(0, 8).filter(d => d.normalized != null).sort((a, b) => (b.normalized ?? 0) - (a.normalized ?? 0)).slice(0, 3);
                const bottom3 = scoreDetails.slice(0, 8).filter(d => d.normalized != null).sort((a, b) => (a.normalized ?? 0) - (b.normalized ?? 0)).slice(0, 3);
                const avgMs = report?.latency_ms?.toFixed(0) ?? '-';
                const costEst = report?.total_cost_estimate?.toFixed(4) ?? '-';
                const tokens = report?.total_tokens?.toLocaleString() ?? '-';
                const reliability = report?.inter_rater_reliability != null ? (report.inter_rater_reliability * 100).toFixed(0) + '%' : '暂无';
                const overallScore = totalResult.total;
                return (
                  <div className="relative rounded-2xl glass-panel top-accent p-6 overflow-hidden">
                    <div className="flex items-center gap-2.5 mb-4">
                      <div className="w-7 h-7 rounded-lg bg-indigo-50 border border-indigo-200 flex items-center justify-center">
                        <svg className="w-3.5 h-3.5 text-indigo-500" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" /></svg>
                      </div>
                      <h3 className="text-sm font-bold text-slate-600">评测总结</h3>
                    </div>
                    <div className="text-sm text-slate-600 leading-relaxed space-y-2">
                      <p>本次评测对 <strong className="text-slate-800">{modelName}</strong> 在 <strong className="text-slate-800">{datasetName}</strong> 数据集上进行了多维度全面衡量。共采集 <strong className="text-slate-800">{sampleCount} 条样本</strong>，综合得分 <strong className={`font-black text-lg ${scoreColor(overallScore)}`}>{overallScore.toFixed(1)} 分</strong>（满分 100）。</p>
                      <p>品质维度得分 <strong className={`font-bold ${scoreColor(report?.quality_score ?? 0)}`}>{report?.quality_score?.toFixed(1) ?? '-'} 分</strong>，效率维度得分 <strong className={`font-bold ${scoreColor(report?.efficiency_score ?? 0)}`}>{report?.efficiency_score?.toFixed(1) ?? '-'} 分</strong>。Judge 评分一致性为 <strong className="text-slate-800">{reliability}</strong>，{report?.inter_rater_reliability != null ? (report.inter_rater_reliability >= 0.7 ? '评分高度可信。' : report.inter_rater_reliability >= 0.5 ? '评分具有一定参考价值。' : '评分一致性偏低，建议关注 Judge 模型质量。') : '暂无 Judge 评分数据。'}</p>
                      {top3.length > 0 && (
                        <p>指标层面，<strong className="text-emerald-600">{top3.map(d => d.name).join('、')}</strong> 等维度表现突出{(top3[0]?.normalized != null ? `（分别达到 ${top3.map(d => d.normalized?.toFixed(1)).join('、')} 分）` : '')}。{bottom3.length > 0 && <>但 <strong className="text-amber-600">{bottom3.map(d => d.name).join('、')}</strong> 等方面仍有改进空间。建议在高阶推理与深度语义理解方向持续优化，同时关注 Token 效率与推理延迟的平衡。</>}</p>
                      )}
                      <p className="text-slate-400 text-xs">本次评测共消耗 {tokens} 个 Token，估算成本 ${costEst}，平均单次推理延迟 {avgMs} ms。</p>
                    </div>
                  </div>
                );
              })()
            )}

            {/* 品质得分 + 效率得分 + 可靠性 */}
            {totalResult.count > 0 && (
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
                {/* 品质得分 */}
                <div className={`relative rounded-2xl ${scoreBg(report?.quality_score ?? 0)} border p-5 overflow-hidden flex flex-col items-center justify-center`}>
                  <div className="text-[11px] text-slate-400 font-bold uppercase tracking-widest mb-1.5">品质得分</div>
                  <div className={`text-5xl font-black tracking-tight ${scoreColor(report?.quality_score ?? 0)}`}>{report?.quality_score?.toFixed(1) ?? '-'}</div>
                  <div className="text-xs text-slate-400 mt-1">准确性 · 完整性 · 有用性</div>
                </div>
                {/* 效率得分 */}
                <div className={`relative rounded-2xl ${scoreBg(report?.efficiency_score ?? 0)} border p-5 overflow-hidden flex flex-col items-center justify-center`}>
                  <div className="text-[11px] text-slate-400 font-bold uppercase tracking-widest mb-1.5">效率得分</div>
                  <div className={`text-5xl font-black tracking-tight ${scoreColor(report?.efficiency_score ?? 0)}`}>{report?.efficiency_score?.toFixed(1) ?? '-'}</div>
                  <div className="text-xs text-slate-400 mt-1">延迟 · Token · 成本</div>
                </div>
                {/* 常规综合 */}
                <div className={`relative rounded-2xl ${scoreBg(totalResult.total)} border p-5 overflow-hidden flex flex-col items-center justify-center`}>
                  <div className="text-[11px] text-slate-400 font-bold uppercase tracking-widest mb-1.5">常规综合{totalResult.weighted ? '(加权)' : ''}</div>
                  <div className={`text-5xl font-black tracking-tight ${scoreColor(totalResult.total)}`}>{totalResult.total.toFixed(1)}</div>
                  <div className="text-xs text-slate-400 mt-1">满分 100 · {totalResult.count} 项指标</div>
                </div>
                {/* Inter-rater reliability */}
                <div className={`relative rounded-2xl ${report?.inter_rater_reliability != null ? (report.inter_rater_reliability >= 0.7 ? 'bg-emerald-50 border-emerald-200' : report.inter_rater_reliability >= 0.5 ? 'bg-amber-50 border-amber-200' : 'bg-rose-50 border-rose-200') : 'glass-panel top-accent border'} p-5 overflow-hidden flex flex-col items-center justify-center`}>
                  <div className="text-[11px] text-slate-400 font-bold uppercase tracking-widest mb-1.5">Judge 可靠性</div>
                  <div className={`text-3xl font-black tracking-tight ${report?.inter_rater_reliability != null ? (report.inter_rater_reliability >= 0.7 ? 'text-emerald-600' : report.inter_rater_reliability >= 0.5 ? 'text-amber-600' : 'text-rose-600') : 'text-slate-300'}`}>
                    {report?.inter_rater_reliability != null ? `${(report.inter_rater_reliability * 100).toFixed(0)}%` : '-'}
                  </div>
                  <div className="text-xs text-slate-400 mt-1">评分一致性</div>
                </div>
              </div>
            )}

            {/* Efficiency raw cards */}
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
              {report?.latency_ms != null && (
                <div className="relative rounded-2xl glass-panel top-accent p-5 flex flex-col items-center justify-center">
                  <div className="text-[11px] text-slate-400 font-bold uppercase tracking-widest mb-1.5">平均延迟</div>
                  <div className={`text-3xl font-black tabular-nums ${report.latency_ms < 500 ? 'text-emerald-600' : report.latency_ms < 1500 ? 'text-cyan-600' : 'text-amber-600'}`}>{report.latency_ms.toFixed(0)}</div>
                  <div className="text-xs text-slate-400 mt-1">ms</div>
                </div>
              )}
              {report?.total_tokens != null && (
                <div className="relative rounded-2xl glass-panel top-accent p-5 flex flex-col items-center justify-center">
                  <div className="text-[11px] text-slate-400 font-bold uppercase tracking-widest mb-1.5">Token 总量</div>
                  <div className="text-3xl font-black text-slate-700 tabular-nums">{report.total_tokens.toLocaleString()}</div>
                  <div className="text-xs text-slate-400 mt-1">总消耗</div>
                </div>
              )}
              {report?.total_cost_estimate != null && (
                <div className="relative rounded-2xl glass-panel top-accent p-5 flex flex-col items-center justify-center">
                  <div className="text-[11px] text-slate-400 font-bold uppercase tracking-widest mb-1.5">估算成本</div>
                  <div className="text-3xl font-black text-amber-600 tabular-nums">${report.total_cost_estimate.toFixed(4)}</div>
                  <div className="text-xs text-slate-400 mt-1">30 条样本</div>
                </div>
              )}
            </div>

            {/* 评测历史趋势 */}
            {trendData.length >= 2 && (
              <div className="relative rounded-2xl glass-panel top-accent p-6 overflow-hidden">
                <div className="flex items-center gap-2.5 mb-3">
                  <div className="w-7 h-7 rounded-lg bg-teal-50 border border-teal-200 flex items-center justify-center">
                    <svg className="w-3.5 h-3.5 text-teal-600" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M13 7h8m0 0v8m0-8l-8 8-4-4-6 6" /></svg>
                  </div>
                  <h3 className="text-sm font-bold text-slate-600">评测历史趋势</h3>
                  <span className="text-[10px] text-slate-400">同一数据集上不同模型的得分变化</span>
                </div>
                <div ref={trendChartRef} style={{ width: '100%', height: 280 }} />
              </div>
            )}

            {/* LLM 分析 */}
            {report?.analysis_text && (
              <div className="relative rounded-2xl glass-panel top-accent p-6 overflow-hidden">
                <div className="flex items-center gap-2.5 mb-3">
                  <div className="w-7 h-7 rounded-lg bg-purple-50 border border-purple-200 flex items-center justify-center">
                    <svg className="w-3.5 h-3.5 text-purple-600" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9.663 17h4.673M12 3v1m6.364 1.636l-.707.707M21 12h-1M4 12H3m3.343-5.657l-.707-.707m2.828 9.9a5 5 0 117.072 0l-.548.547A3.374 3.374 0 0014 18.469V19a2 2 0 11-4 0v-.531c0-.895-.356-1.754-.988-2.386l-.548-.547z" /></svg>
                  </div>
                  <h3 className="text-sm font-bold text-slate-600">LLM 定性分析</h3>
                </div>
                <div className="text-sm text-slate-600 whitespace-pre-wrap leading-relaxed bg-slate-100 rounded-xl p-4 border border-slate-200"
                  dangerouslySetInnerHTML={{ __html: renderMarkdown(report.analysis_text || '') }}
                />
              </div>
            )}

            {/* 雷达图：多维度综合视图 */}
            {report?.score_details && report.score_details.filter(d => d.normalized != null).length >= 3 && (
              <div className="relative rounded-2xl glass-panel top-accent p-6 overflow-hidden">
                <div className="flex items-center gap-2.5 mb-4">
                  <div className="w-7 h-7 rounded-lg bg-sky-50 border border-sky-200 flex items-center justify-center">
                    <svg className="w-3.5 h-3.5 text-sky-600" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M11 3.055A9.001 9.001 0 1020.945 13H11V3.055z" /><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M20.488 9H15V3.512A9.025 9.025 0 0120.488 9z" /></svg>
                  </div>
                  <h3 className="text-sm font-bold text-slate-600">多维度雷达图</h3>
                  <span className="radar-subtitle text-[10px] text-slate-400">综合质量 · Judge · 代码能力</span>
                </div>
                <div ref={radarRef} style={{ width: '100%', height: 380 }} />
              </div>
            )}

            {/* 详细结果 */}
            {results.length > 0 && (
              (() => {
                const shown = results.slice(0, 10);
                return (
              <div className="relative rounded-2xl glass-panel top-accent overflow-hidden">
                <div className="px-5 py-4 border-b border-slate-200 flex items-center gap-2.5">
                  <svg className="w-4 h-4 text-slate-400" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M4 6h16M4 10h16M4 14h16M4 18h16" /></svg>
                  <span className="text-sm font-bold text-slate-600">详细结果（显示前 {shown.length} 条，共 {results.length} 条样本）</span>
                </div>
                <div className="overflow-x-auto max-h-[500px] overflow-y-auto">
                  <table className="min-w-full text-xs">
                    <thead className="sticky top-0 z-10">
                      <tr className="bg-white/90 backdrop-blur-sm">
                        <th className="px-4 py-3 text-left text-[11px] font-bold text-slate-400 uppercase tracking-wider">样本ID</th>
                        <th className="px-4 py-3 text-left text-[11px] font-bold text-slate-400 uppercase tracking-wider">输入</th>
                        <th className="px-4 py-3 text-left text-[11px] font-bold text-slate-400 uppercase tracking-wider">预测</th>
                        <th className="px-4 py-3 text-left text-[11px] font-bold text-slate-400 uppercase tracking-wider">分数</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {shown.map((r, i) => (
                        <tr key={i} className="hover:bg-slate-50 transition-colors">
                          <td className="px-4 py-3 text-slate-400 font-mono text-[11px]">{r.sample_id}</td>
                          <td className="px-4 py-3 text-slate-600 max-w-[200px] break-words leading-relaxed" dangerouslySetInnerHTML={{ __html: renderMarkdown(r.input) }} />
                          <td className="px-4 py-3 text-slate-600 max-w-[200px] break-words leading-relaxed" dangerouslySetInnerHTML={{ __html: renderMarkdown(r.prediction) }} />
                          <td className="px-4 py-3 text-slate-400">
                            {(() => {
                              try {
                                const s = JSON.parse(r.scores);
                                const lines: string[] = [];
                                const fmt = (prefix: string, obj: any) => {
                                  if (typeof obj === 'number') { lines.push(`${prefix}: ${obj.toFixed(4)}`); }
                                  else if (obj && typeof obj === 'object' && !obj.error) { Object.entries(obj).forEach(([sk, sv]: [string, any]) => fmt(prefix ? `${prefix}.${sk}` : sk, sv)); }
                                };
                                Object.entries(s).forEach(([k, v]) => fmt(k, v));
                                return <div className="space-y-0.5">{lines.map((l, idx) => <div key={idx} className="text-[11px] font-mono">{l}</div>)}</div>;
                              } catch { return <span className="text-[11px] font-mono">{r.scores}</span>; }
                            })()}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
                );
              })()
            )}
          </>)}
        </div>
      </div>
    </div>
  );
}
