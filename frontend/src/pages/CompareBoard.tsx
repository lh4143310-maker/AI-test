import { useEffect, useState, useRef } from 'react';
import * as echarts from 'echarts';
import { listTasks, compareReports, getReport, downloadCompareMarkdown } from '../api/client';

interface Task {
  task_id: string; dataset_name: string; status: string; created_at: string; model_config_id: number;
}
interface ScoreDetail {
  name: string; value: number; ci_lower: number | null; ci_upper: number | null; normalized: number | null; category?: string;
}
interface CompareReport {
  task_id: string;
  dataset_name: string;
  model_name: string;
  overall_scores: string | null;
  score_details: ScoreDetail[] | null;
  analysis_text: string | null;
  generated_at: string | null;
  model_info?: any;
}

interface TTestResult {
  t_statistic: number;
  p_value: number;
  significant_005: boolean;
  significant_001: boolean;
  cohen_d: number;
  mean_a: number;
  mean_b: number;
  diff: number;
}
interface MetricComparison {
  mean_a: number; mean_b: number;
  ci_a: number[]; ci_b: number[];
  t_test: TTestResult;
  winner: 'A' | 'B' | 'tie';
}
interface StatisticalComparison {
  metrics: Record<string, MetricComparison>;
  summary: { A_wins: number; B_wins: number; ties: number; overall_winner: string };
}
interface EloRanking {
  model: string; elo: number; wins: number; losses: number; ties: number;
}

// Elo 计算函数
function computeEloRankings(
  reports: CompareReport[],
  K: number = 32,
  BASE_ELO: number = 1000,
): EloRanking[] {
  if (reports.length < 2) return [];
  const elos: Map<string, { elo: number; wins: number; losses: number; ties: number }> = new Map();
  reports.forEach(r => elos.set(r.model_name, { elo: BASE_ELO, wins: 0, losses: 0, ties: 0 }));

  // Pairwise 对比
  for (let i = 0; i < reports.length; i++) {
    for (let j = i + 1; j < reports.length; j++) {
      const a = reports[i], b = reports[j];
      const aDetails = a.score_details || [];
      const bDetails = b.score_details || [];
      const aScore = aDetails.reduce((s, d) => s + (d.normalized ?? 0), 0) / (aDetails.length || 1);
      const bScore = bDetails.reduce((s, d) => s + (d.normalized ?? 0), 0) / (bDetails.length || 1);

      const ea = a.model_name, eb = b.model_name;
      const eaElo = elos.get(ea)!, ebElo = elos.get(eb)!;

      const expectedA = 1 / (1 + Math.pow(10, (ebElo.elo - eaElo.elo) / 400));
      let scoreA: number;
      if (Math.abs(aScore - bScore) < 2) scoreA = 0.5; // tie threshold
      else scoreA = aScore > bScore ? 1 : 0;

      eaElo.elo = Math.round(eaElo.elo + K * (scoreA - expectedA));
      ebElo.elo = Math.round(ebElo.elo + K * ((1 - scoreA) - (1 - expectedA)));

      if (scoreA === 1) { eaElo.wins++; ebElo.losses++; }
      else if (scoreA === 0) { eaElo.losses++; ebElo.wins++; }
      else { eaElo.ties++; ebElo.ties++; }
    }
  }

  return Array.from(elos.entries())
    .map(([model, d]) => ({ model, ...d }))
    .sort((a, b) => b.elo - a.elo);
}

export default function CompareBoard() {
  const [tasks, setTasks] = useState<Task[]>([]);
  const [selected, setSelected] = useState<string[]>([]);
  const [reports, setReports] = useState<CompareReport[]>([]);
  const [stats, setStats] = useState<StatisticalComparison | null>(null);
  const [eloRankings, setEloRankings] = useState<EloRanking[]>([]);
  const [loading, setLoading] = useState(false);
  const chartRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    listTasks().then(r => {
      const done = r.data.filter((t: Task) => ['success', 'failed', 'cancelled'].includes(t.status));
      setTasks(done);
    });
  }, []);

  const toggleTask = (id: string) => {
    setSelected(prev => prev.includes(id) ? prev.filter(x => x !== id) : prev.length < 5 ? [...prev, id] : prev);
  };

  const runCompare = async () => {
    if (selected.length < 2) return;
    setLoading(true);
    try {
      // 使用 compareReports API 获取完整对比数据
      const resp = await compareReports(selected);
      const data = resp.data as any[];
      const reportItems: CompareReport[] = [];
      let statComp: StatisticalComparison | null = null;

      for (const item of data) {
        if (item.statistical_comparison) {
          statComp = item.statistical_comparison;
        } else {
          reportItems.push({
            task_id: item.task_id || '',
            dataset_name: item.dataset_name || '',
            model_name: item.model_name || 'Unknown',
            overall_scores: item.overall_scores || null,
            score_details: item.score_details || null,
            analysis_text: item.analysis_text || null,
            generated_at: item.generated_at || null,
            model_info: item.model_info,
          });
        }
      }

      setReports(reportItems);
      setStats(statComp);
      setEloRankings(computeEloRankings(reportItems));
    } catch { /* */ }
    finally { setLoading(false); }
  };

  useEffect(() => {
    if (!chartRef.current || reports.length < 2) return;

    const allMetrics = new Set<string>();
    reports.forEach(r => {
      (r.score_details || []).forEach(d => {
        if (d.normalized !== undefined && d.normalized !== null) allMetrics.add(d.name);
      });
    });
    const metricNames = Array.from(allMetrics);

    const chart = echarts.init(chartRef.current);

    const colors = ['#06b6d4', '#3b82f6', '#8b5cf6', '#10b981', '#f59e0b'];
    const series = reports.map((r, i) => ({
      name: `${r.model_name} · ${r.dataset_name}`,
      type: 'radar' as const,
      data: [{
        value: metricNames.map(m => {
          const d = (r.score_details || []).find(x => x.name === m);
          return d?.normalized ?? 0;
        }),
        name: `${r.model_name}`,
      }],
      symbol: 'circle' as const,
      symbolSize: 6,
      lineStyle: { color: colors[i % colors.length], width: 2 },
      areaStyle: { color: colors[i % colors.length], opacity: 0.08 },
      itemStyle: { color: colors[i % colors.length] },
    }));

    chart.setOption({
      tooltip: {
        trigger: 'item',
        backgroundColor: 'rgba(255,255,255,0.95)',
        borderColor: '#e2e8f0',
        textStyle: { color: '#1e293b', fontSize: 12 },
      },
      legend: {
        bottom: 0,
        textStyle: { color: '#64748b', fontSize: 11 },
        data: reports.map((r, i) => `${r.model_name} · ${r.dataset_name}`),
      },
      radar: {
        center: ['50%', '48%'],
        radius: '65%',
        indicator: metricNames.map(m => ({ name: m, max: 100 })),
        axisName: { color: '#64748b', fontSize: 10, fontFamily: 'monospace' },
        splitArea: { areaStyle: { color: ['#f8fafc', '#f1f5f9'] } },
        splitLine: { lineStyle: { color: '#e2e8f0' } },
        axisLine: { lineStyle: { color: '#e2e8f0' } },
      },
      series,
    });

    chart.resize();
    return () => chart.dispose();
  }, [reports]);

  // Compute comparison table
  const buildComparisonTable = () => {
    const allMetrics = new Set<string>();
    reports.forEach(r => (r.score_details || []).forEach(d => allMetrics.add(d.name)));
    return Array.from(allMetrics).map(metric => {
      const row: any = { metric };
      reports.forEach((r, i) => {
        const d = (r.score_details || []).find(x => x.name === metric);
        row[`m${i}`] = d;
      });
      return row;
    });
  };

  const scoreColor = (v: number) => v >= 80 ? 'text-emerald-600' : v >= 60 ? 'text-cyan-600' : v >= 40 ? 'text-amber-600' : 'text-rose-600';

  const modelA = reports[0]?.model_name || 'Model A';
  const modelB = reports[1]?.model_name || 'Model B';

  return (
    <div className="space-y-6">
      <div className="fade-in-up">
        <h1 className="text-3xl font-black text-slate-800 tracking-tight"><span className="neon-text">模型对比</span></h1>
        <p className="text-sm text-slate-500 mt-1">横向对比多个模型在同一数据集上的表现</p>
      </div>

      {/* Task Selector */}
      <div className="relative rounded-2xl glass-panel top-accent p-5 overflow-hidden fade-in-up" style={{ animationDelay: '0.1s' }}>
        <div className="flex items-center justify-between mb-4">
          <h2 className="text-sm font-bold text-slate-700">选择任务（2-5个）</h2>
          <button
            onClick={runCompare}
            disabled={selected.length < 2 || loading}
            className="inline-flex items-center gap-2 px-5 py-2.5 bg-gradient-to-r from-cyan-500 to-blue-600 text-white rounded-xl text-sm font-bold shadow-md shadow-cyan-500/20 hover:shadow-cyan-500/35 disabled:opacity-40 transition-all"
          >
            {loading ? '分析中...' : `开始对比 (${selected.length})`}
          </button>
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3 max-h-[300px] overflow-y-auto">
          {tasks.map(t => {
            const isSelected = selected.includes(t.task_id);
            return (
              <button
                key={t.task_id}
                onClick={() => toggleTask(t.task_id)}
                className={`text-left p-4 rounded-xl border-2 transition-all ${
                  isSelected
                    ? 'border-cyan-200 bg-cyan-50 shadow-sm shadow-cyan-500/10'
                    : 'border-slate-200 bg-white hover:border-cyan-300'
                }`}
              >
                <div className="font-bold text-slate-700 text-sm">{t.dataset_name}</div>
                <div className="text-xs text-slate-400 mt-1.5 font-mono">{t.task_id.slice(0, 8)}</div>
                <div className="text-[10px] text-slate-400 mt-1">{new Date(t.created_at).toLocaleString('zh-CN', { timeZone: 'Asia/Shanghai', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' })}</div>
              </button>
            );
          })}
          {tasks.length === 0 && (
            <div className="col-span-full py-10 text-center">
              <p className="text-sm text-slate-400">暂无已完成的任务可供对比</p>
            </div>
          )}
        </div>
      </div>

      {/* Comparison Results */}
      {reports.length >= 2 && (
        <>
          {/* Elo Ranking (3+ models) */}
          {eloRankings.length >= 2 && (
            <div className="relative rounded-2xl glass-panel top-accent p-6 overflow-hidden fade-in-up" style={{ animationDelay: '0.1s' }}>
              <div className="flex items-center justify-between mb-4">
                <h3 className="text-sm font-bold text-slate-700">Elo 排名（Pairwise 对比）</h3>
                <button
                  onClick={() => downloadCompareMarkdown(selected)}
                  className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-gradient-to-r from-amber-500 to-orange-600 text-white text-xs font-bold shadow-md shadow-amber-500/20 hover:shadow-amber-500/35 transition-all"
                >
                  <svg className="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" /></svg>
                  导出对比报告
                </button>
              </div>
              <p className="text-[11px] text-slate-400 mb-3">基于所有指标归一化得分的 pairwise 对比，初始 Elo = 1000</p>
              <div className="space-y-2">
                {eloRankings.map((r, i) => (
                  <div key={r.model} className="flex items-center gap-4 p-3 rounded-xl bg-white border border-slate-100">
                    <span className={`text-lg font-black w-8 text-center ${i === 0 ? 'text-amber-500' : i === 1 ? 'text-slate-400' : 'text-amber-700'}`}>
                      #{i + 1}
                    </span>
                    <div className="flex-1">
                      <div className="text-sm font-bold text-slate-700">{r.model}</div>
                      <div className="text-[10px] text-slate-400">
                        {r.wins}胜 {r.losses}负 {r.ties}平
                      </div>
                    </div>
                    <div className="text-right">
                      <div className="text-lg font-black text-cyan-600">{r.elo}</div>
                      <div className="text-[10px] text-slate-400">Elo</div>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Radar Chart */}
          <div className="relative rounded-2xl glass-panel top-accent p-6 overflow-hidden fade-in-up" style={{ animationDelay: '0.15s' }}>
            <h3 className="text-sm font-bold text-slate-700 mb-4">多维雷达图对比</h3>
            <div ref={chartRef} style={{ width: '100%', height: 420 }} />
          </div>

          {/* Score Table */}
          <div className="relative rounded-2xl glass-panel top-accent overflow-hidden fade-in-up" style={{ animationDelay: '0.2s' }}>
            <div className="px-6 py-4 border-b border-slate-200 flex items-center justify-between">
              <div>
                <h3 className="text-sm font-bold text-slate-700">归一化得分对比表</h3>
                <p className="text-[11px] text-slate-400 mt-0.5">所有指标归一化到 0-100 区间，颜色越绿越好</p>
              </div>
              <button
                onClick={() => downloadCompareMarkdown(selected)}
                className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-gradient-to-r from-amber-500 to-orange-600 text-white text-xs font-bold shadow-md shadow-amber-500/20 hover:shadow-amber-500/35 transition-all shrink-0"
              >
                <svg className="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" /></svg>
                导出对比报告
              </button>
            </div>
            <div className="overflow-x-auto">
              <table className="min-w-full text-sm">
                <thead>
                  <tr className="bg-slate-50">
                    <th className="px-5 py-3 text-left text-[11px] font-bold text-slate-400 uppercase tracking-wider">指标</th>
                    {reports.map((r, i) => (
                      <th key={i} className="px-5 py-3 text-left text-[11px] font-bold text-slate-500 uppercase tracking-wider">
                        <span className="block">{r.model_name}</span>
                        <span className="text-[10px] text-slate-400 font-normal">{r.dataset_name}</span>
                      </th>
                    ))}
                    {stats && reports.length === 2 && (
                      <th className="px-5 py-3 text-left text-[11px] font-bold text-rose-500 uppercase tracking-wider">显著性</th>
                    )}
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {buildComparisonTable().map(row => {
                    // 查找统计对比结果
                    const metricKey = Object.keys(stats?.metrics || {}).find(k =>
                      row.metric === k || row.metric.endsWith('.' + k) || k.endsWith('.' + row.metric)
                    );
                    const mc = metricKey ? stats?.metrics[metricKey] : null;

                    return (
                      <tr key={row.metric} className="hover:bg-slate-50 transition-colors">
                        <td className="px-5 py-3 text-slate-700 font-bold text-xs font-mono">{row.metric}</td>
                        {reports.map((_, i) => {
                          const d = row[`m${i}`];
                          if (!d) return <td key={i} className="px-5 py-3 text-slate-300">-</td>;
                          const isBest = reports.every((r2, j) => i === j || !row[`m${j}`] || (d.normalized ?? 0) >= ((row[`m${j}`]?.normalized ?? 0) - 0.01));
                          return (
                            <td key={i} className={`px-5 py-3 ${isBest ? 'bg-emerald-50/50' : ''}`}>
                              <div className={`text-lg font-black tabular-nums ${scoreColor(d.normalized ?? 0)}`}>
                                {d.normalized?.toFixed(1) ?? '-'}
                              </div>
                              <div className="text-[10px] text-slate-400 font-mono mt-0.5">
                                raw: {d.value?.toFixed(4)}
                              </div>
                              {d.ci_lower != null && d.ci_upper != null && (
                                <div className="text-[9px] text-slate-400 font-mono mt-0.5">
                                  95% CI: [{d.ci_lower.toFixed(3)}, {d.ci_upper.toFixed(3)}]
                                </div>
                              )}
                            </td>
                          );
                        })}
                        {stats && reports.length === 2 && (
                          <td className="px-5 py-3">
                            {mc ? (
                              <div className="space-y-1">
                                <div className="flex items-center gap-1.5">
                                  {mc.winner === 'tie' ? (
                                    <span className="text-[10px] font-bold text-slate-400 bg-slate-100 px-2 py-0.5 rounded-full">持平</span>
                                  ) : (
                                    <span className={`text-[10px] font-bold ${mc.winner === 'A' ? 'text-cyan-600 bg-cyan-50' : 'text-blue-600 bg-blue-50'} px-2 py-0.5 rounded-full`}>
                                      {mc.winner === 'A' ? modelA : modelB} 胜
                                    </span>
                                  )}
                                </div>
                                <div className="text-[9px] text-slate-400 font-mono">
                                  p={mc.t_test.p_value.toFixed(4)}
                                  {mc.t_test.significant_005 && <span className="text-emerald-500 ml-1">*</span>}
                                  {mc.t_test.significant_001 && <span className="text-rose-500">**</span>}
                                </div>
                                <div className="text-[9px] text-slate-400 font-mono">
                                  d={mc.t_test.cohen_d.toFixed(2)}
                                  {Math.abs(mc.t_test.cohen_d) >= 0.8 && <span className="text-amber-500 ml-1">大效应</span>}
                                  {Math.abs(mc.t_test.cohen_d) >= 0.5 && Math.abs(mc.t_test.cohen_d) < 0.8 && <span className="text-cyan-500 ml-1">中效应</span>}
                                  {Math.abs(mc.t_test.cohen_d) < 0.5 && Math.abs(mc.t_test.cohen_d) >= 0.2 && <span className="text-slate-400 ml-1">小效应</span>}
                                </div>
                              </div>
                            ) : (
                              <span className="text-[10px] text-slate-300">-</span>
                            )}
                          </td>
                        )}
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>

          {/* Statistical Summary (2-model) */}
          {stats && reports.length === 2 && (
            <div className="relative rounded-2xl glass-panel top-accent p-6 overflow-hidden fade-in-up" style={{ animationDelay: '0.22s' }}>
              <h3 className="text-sm font-bold text-slate-700 mb-4">统计显著性分析</h3>
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
                <div className="p-4 rounded-xl bg-cyan-50 border border-cyan-100">
                  <div className="text-xs text-cyan-600 font-bold">{modelA} 显著胜出</div>
                  <div className="text-2xl font-black text-cyan-700 mt-1">{stats.summary.A_wins}</div>
                  <div className="text-[10px] text-cyan-400 mt-0.5">个指标</div>
                </div>
                <div className="p-4 rounded-xl bg-blue-50 border border-blue-100">
                  <div className="text-xs text-blue-600 font-bold">{modelB} 显著胜出</div>
                  <div className="text-2xl font-black text-blue-700 mt-1">{stats.summary.B_wins}</div>
                  <div className="text-[10px] text-blue-400 mt-0.5">个指标</div>
                </div>
                <div className="p-4 rounded-xl bg-slate-50 border border-slate-200">
                  <div className="text-xs text-slate-500 font-bold">无显著差异</div>
                  <div className="text-2xl font-black text-slate-600 mt-1">{stats.summary.ties}</div>
                  <div className="text-[10px] text-slate-400 mt-0.5">个指标</div>
                </div>
              </div>
              <div className="mt-3 text-[11px] text-slate-400">
                Welch's t-test, α=0.05 | * p&lt;0.05, ** p&lt;0.01 | Cohen's d: 小(0.2), 中(0.5), 大(0.8)
              </div>
            </div>
          )}

          {/* Model Summary Cards */}
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4 fade-in-up" style={{ animationDelay: '0.25s' }}>
            {reports.map((r, i) => {
              const details = r.score_details || [];
              const avgNorm = details.length > 0 ? details.reduce((s, d) => s + (d.normalized ?? 0), 0) / details.length : 0;
              return (
                <div key={i} className="relative rounded-2xl glass-panel top-accent p-5">
                  <div className="text-xs font-bold text-slate-500 mb-3">{r.model_name}</div>
                  <div className="space-y-2.5">
                    <div className="flex items-center justify-between">
                      <span className="text-xs text-slate-400">综合得分</span>
                      <span className={`text-xs font-bold font-mono ${scoreColor(avgNorm)}`}>{avgNorm.toFixed(1)}</span>
                    </div>
                    <div className="flex items-center justify-between">
                      <span className="text-xs text-slate-400">数据集</span>
                      <span className="text-xs font-bold font-mono text-slate-700">{r.dataset_name}</span>
                    </div>
                    <div className="flex items-center justify-between">
                      <span className="text-xs text-slate-400">指标数</span>
                      <span className="text-xs font-bold font-mono text-slate-700">{details.length}</span>
                    </div>
                    {eloRankings.length > 0 && (() => {
                      const elo = eloRankings.find(e => e.model === r.model_name);
                      return elo ? (
                        <div className="flex items-center justify-between">
                          <span className="text-xs text-slate-400">Elo</span>
                          <span className="text-xs font-bold font-mono text-cyan-600">{elo.elo}</span>
                        </div>
                      ) : null;
                    })()}
                  </div>
                </div>
              );
            })}
          </div>
        </>
      )}

      {reports.length < 2 && selected.length >= 2 && (
        <div className="relative rounded-2xl glass-panel top-accent p-16 text-center overflow-hidden fade-in-up">
          <div className="w-16 h-16 rounded-2xl bg-slate-100 border border-slate-200 flex items-center justify-center mx-auto mb-5">
            <svg className="w-7 h-7 text-slate-300" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 19v-6a2 2 0 00-2-2H5a2 2 0 00-2 2v6a2 2 0 002 2h2a2 2 0 002-2zm0 0V9a2 2 0 012-2h2a2 2 0 012 2v10m-6 0a2 2 0 002 2h2a2 2 0 002-2m0 0V5a2 2 0 012-2h2a2 2 0 012 2v14a2 2 0 01-2 2h-2a2 2 0 01-2-2z" /></svg>
          </div>
          <p className="text-sm text-slate-400">选择 2-5 个已完成任务，点击「开始对比」</p>
        </div>
      )}
    </div>
  );
}
