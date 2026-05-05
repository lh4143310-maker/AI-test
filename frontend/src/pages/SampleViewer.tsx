import { useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { getResults } from '../api/client';

interface SampleResult {
  sample_id: string;
  input: string;
  prediction: string;
  reference: string;
  scores: string;
}

export default function SampleViewer() {
  const [searchParams] = useSearchParams();
  const taskId = searchParams.get('task') || '';
  const [results, setResults] = useState<SampleResult[]>([]);
  const [loading, setLoading] = useState(false);
  const [sortBy, setSortBy] = useState<'id' | 'score'>('id');
  const [sortDir, setSortDir] = useState<'asc' | 'desc'>('asc');
  const [filter, setFilter] = useState<'all' | 'low' | 'error'>('all');
  const [page, setPage] = useState(0);
  const PAGE_SIZE = 20;

  useEffect(() => {
    if (!taskId) return;
    setLoading(true);
    getResults(taskId).then(r => setResults(r.data || [])).catch(() => setResults([])).finally(() => setLoading(false));
  }, [taskId]);

  // 解析分数
  const parseScores = (s: string): Record<string, any> => {
    try { return JSON.parse(s || '{}'); } catch { return {}; }
  };

  // 计算综合分
  const avgScore = (s: string): number | null => {
    const scores = parseScores(s);
    const vals = Object.values(scores).flatMap(v => {
      if (typeof v === 'number') return [v];
      if (typeof v === 'object' && v !== null) {
        return Object.values(v as any).filter((x: any) => typeof x === 'number') as number[];
      }
      return [];
    }) as number[];
    return vals.length > 0 ? vals.reduce((a, b) => a + b, 0) / vals.length : null;
  };

  // 过滤
  let filtered = results;
  if (filter === 'low') {
    filtered = results.filter(r => {
      const s = avgScore(r.scores);
      return s !== null && s < 0.5;
    });
  } else if (filter === 'error') {
    filtered = results.filter(r => !r.prediction || r.prediction.trim() === '');
  }

  // 排序
  const sorted = [...filtered].sort((a, b) => {
    if (sortBy === 'score') {
      const sa = avgScore(a.scores) ?? -1;
      const sb = avgScore(b.scores) ?? -1;
      return sortDir === 'asc' ? sa - sb : sb - sa;
    }
    return sortDir === 'asc' ? parseInt(a.sample_id) - parseInt(b.sample_id) : parseInt(b.sample_id) - parseInt(a.sample_id);
  });

  // 分页
  const totalPages = Math.ceil(sorted.length / PAGE_SIZE);
  const paged = sorted.slice(page * PAGE_SIZE, (page + 1) * PAGE_SIZE);

  const scoreColor = (v: number | null) => {
    if (v === null) return 'text-slate-300';
    if (v >= 0.8) return 'text-emerald-600';
    if (v >= 0.6) return 'text-cyan-600';
    if (v >= 0.4) return 'text-amber-600';
    return 'text-rose-600';
  };

  const diffHighlight = (pred: string, ref: string) => {
    if (!pred || !ref) return { predHtml: pred || '-', refHtml: ref || '-' };
    // 简单差异高亮：按行对比
    const predLines = pred.split('\n');
    const refLines = ref.split('\n');
    const predHtml = predLines.map(l => {
      const isDiff = !refLines.includes(l);
      return isDiff ? `<span class="bg-amber-100 text-amber-800">${l}</span>` : l;
    }).join('\n');
    return { predHtml, refHtml: ref };
  };

  if (!taskId) {
    return (
      <div className="space-y-6">
        <h1 className="text-3xl font-black text-slate-800 tracking-tight"><span className="neon-text">逐样本审查</span></h1>
        <p className="text-sm text-slate-500">请从报告看板选择一个任务查看详细样本</p>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="fade-in-up">
        <h1 className="text-3xl font-black text-slate-800 tracking-tight"><span className="neon-text">逐样本审查</span></h1>
        <p className="text-sm text-slate-500 mt-1">任务 {taskId.slice(0, 8)}... 的详细样本结果</p>
      </div>

      {/* 控制栏 */}
      <div className="relative rounded-2xl glass-panel top-accent p-4 overflow-hidden fade-in-up flex flex-wrap items-center gap-3">
        <span className="text-xs font-bold text-slate-500">排序：</span>
        <button onClick={() => setSortBy('id')} className={`px-3 py-1.5 rounded-lg text-xs font-bold transition-all ${sortBy === 'id' ? 'bg-cyan-100 text-cyan-700' : 'bg-slate-100 text-slate-500 hover:bg-slate-200'}`}>样本ID</button>
        <button onClick={() => setSortBy('score')} className={`px-3 py-1.5 rounded-lg text-xs font-bold transition-all ${sortBy === 'score' ? 'bg-cyan-100 text-cyan-700' : 'bg-slate-100 text-slate-500 hover:bg-slate-200'}`}>分数</button>
        <button onClick={() => setSortDir(sortDir === 'asc' ? 'desc' : 'asc')} className="px-3 py-1.5 rounded-lg text-xs font-bold bg-slate-100 text-slate-500 hover:bg-slate-200 transition-all">
          {sortDir === 'asc' ? '↑ 升序' : '↓ 降序'}
        </button>

        <span className="text-xs font-bold text-slate-500 ml-3">过滤：</span>
        <button onClick={() => setFilter('all')} className={`px-3 py-1.5 rounded-lg text-xs font-bold transition-all ${filter === 'all' ? 'bg-blue-100 text-blue-700' : 'bg-slate-100 text-slate-500 hover:bg-slate-200'}`}>全部</button>
        <button onClick={() => setFilter('low')} className={`px-3 py-1.5 rounded-lg text-xs font-bold transition-all ${filter === 'low' ? 'bg-amber-100 text-amber-700' : 'bg-slate-100 text-slate-500 hover:bg-slate-200'}`}>低分 (&lt;0.5)</button>
        <button onClick={() => setFilter('error')} className={`px-3 py-1.5 rounded-lg text-xs font-bold transition-all ${filter === 'error' ? 'bg-rose-100 text-rose-700' : 'bg-slate-100 text-slate-500 hover:bg-slate-200'}`}>空输出</button>

        <span className="ml-auto text-xs text-slate-400">共 {results.length} 条样本{filter !== 'all' ? `（当前筛选 ${filtered.length} 条）` : ''}</span>
      </div>

      {loading ? (
        <div className="text-center py-20 text-slate-400">加载中...</div>
      ) : (
        <>
          {/* 样本列表 */}
          <div className="space-y-3">
            {paged.map((r, i) => {
              const scores = parseScores(r.scores);
              const avg = avgScore(r.scores);
              const { predHtml } = diffHighlight(r.prediction, r.reference);
              return (
                <div key={r.sample_id || i} className="relative rounded-2xl glass-panel p-5 overflow-hidden border border-slate-100">
                  <div className="flex items-center gap-3 mb-3">
                    <span className="text-xs font-bold text-slate-400 bg-slate-100 px-2.5 py-1 rounded-lg">#{r.sample_id}</span>
                    <span className={`text-sm font-black ${scoreColor(avg)}`}>
                      {avg !== null ? avg.toFixed(3) : 'N/A'}
                    </span>
                    {!r.prediction && <span className="text-[10px] font-bold text-rose-500 bg-rose-50 px-2 py-0.5 rounded-full">空输出</span>}
                  </div>

                  <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
                    {/* 输入 */}
                    <div>
                      <div className="text-[10px] font-bold text-slate-400 uppercase tracking-wider mb-1.5">输入</div>
                      <div className="text-xs text-slate-600 bg-slate-50 rounded-lg p-3 max-h-[120px] overflow-y-auto whitespace-pre-wrap font-mono">
                        {r.input || '-'}
                      </div>
                    </div>

                    {/* 预测 */}
                    <div>
                      <div className="text-[10px] font-bold text-slate-400 uppercase tracking-wider mb-1.5">模型预测</div>
                      <div className="text-xs text-slate-600 bg-cyan-50 rounded-lg p-3 max-h-[120px] overflow-y-auto whitespace-pre-wrap font-mono"
                        dangerouslySetInnerHTML={{ __html: predHtml }} />
                    </div>

                    {/* 参考答案 */}
                    <div>
                      <div className="text-[10px] font-bold text-slate-400 uppercase tracking-wider mb-1.5">参考答案</div>
                      <div className="text-xs text-slate-600 bg-emerald-50 rounded-lg p-3 max-h-[120px] overflow-y-auto whitespace-pre-wrap font-mono">
                        {r.reference || '-'}
                      </div>
                    </div>
                  </div>

                  {/* 逐样本分数 */}
                  {Object.keys(scores).length > 0 && (
                    <div className="mt-3 flex flex-wrap gap-2">
                      {Object.entries(scores).map(([k, v]) => (
                        <span key={k} className="text-[10px] font-mono bg-slate-100 text-slate-600 px-2 py-1 rounded-lg">
                          {k}: {typeof v === 'number' ? v.toFixed(3) : JSON.stringify(v)}
                        </span>
                      ))}
                    </div>
                  )}
                </div>
              );
            })}
          </div>

          {/* 分页 */}
          {totalPages > 1 && (
            <div className="flex items-center justify-center gap-2 py-4">
              <button onClick={() => setPage(Math.max(0, page - 1))} disabled={page === 0}
                className="px-3 py-1.5 rounded-lg text-xs font-bold bg-slate-100 text-slate-500 hover:bg-slate-200 disabled:opacity-40 transition-all">上一页</button>
              <span className="text-xs text-slate-400">{page + 1} / {totalPages}</span>
              <button onClick={() => setPage(Math.min(totalPages - 1, page + 1))} disabled={page >= totalPages - 1}
                className="px-3 py-1.5 rounded-lg text-xs font-bold bg-slate-100 text-slate-500 hover:bg-slate-200 disabled:opacity-40 transition-all">下一页</button>
            </div>
          )}
        </>
      )}
    </div>
  );
}
