import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { listTasks, cancelTask, deleteTask, rerunTask } from '../api/client';

interface Task {
  id: number;
  task_id: string;
  model_config_id: number;
  judge_model_config_id: number | null;
  dataset_name: string;
  dataset_source: string;
  status: string;
  progress: number;
  error_message: string | null;
  created_at: string;
  completed_at: string | null;
}

const STATUS_CFG: Record<string, { label: string; glow: string; border: string; dot: string; accent: string }> = {
  pending:   { label: '等待中', glow: '', border: 'border-amber-200', dot: 'bg-amber-500', accent: 'bg-amber-500/60' },
  running:   { label: '运行中', glow: 'glow-cyan', border: 'border-cyan-200', dot: 'bg-cyan-500', accent: 'progress-shimmer' },
  success:   { label: '成功',   glow: 'glow-green', border: 'border-emerald-200', dot: 'bg-emerald-500', accent: 'bg-emerald-500' },
  failed:    { label: '失败',   glow: 'glow-red', border: 'border-rose-200', dot: 'bg-rose-500', accent: 'bg-rose-500/60' },
  cancelled: { label: '已取消', glow: '', border: 'border-slate-200', dot: 'bg-slate-400', accent: 'bg-slate-300' },
};

export default function TaskBoard() {
  const [tasks, setTasks] = useState<Task[]>([]);
  const [filter, setFilter] = useState('');
  const navigate = useNavigate();

  const fetchTasks = async () => {
    const res = await listTasks(filter || undefined);
    setTasks(res.data);
  };

  useEffect(() => {
    fetchTasks();
    const interval = setInterval(fetchTasks, 3000);
    return () => clearInterval(interval);
  }, [filter]);

  const onCancel = async (id: string) => { if (!confirm('确定取消？')) return; await cancelTask(id); fetchTasks(); };
  const onDelete = async (id: string) => { if (!confirm('确定删除？')) return; await deleteTask(id); fetchTasks(); };
  const onRerun  = async (id: string) => {
    if (!confirm('确定重跑？')) return;
    try { await rerunTask(id); alert('已重新提交'); fetchTasks(); }
    catch (e: any) { alert(`失败: ${e.response?.data?.detail || e.message}`); }
  };

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between fade-in-up">
        <div>
          <h1 className="text-3xl font-black text-slate-800 tracking-tight"><span className="neon-text">任务看板</span></h1>
          <p className="text-sm text-slate-500 mt-1">实时监控评测任务状态</p>
        </div>
        <div className="flex items-center gap-3">
          <div className="relative">
            <select className="appearance-none pl-9 pr-8 py-2.5 bg-white border border-slate-200 rounded-xl text-sm font-semibold text-slate-700 focus:outline-none focus:ring-2 focus:ring-cyan-500/20 focus:border-cyan-500/40 cursor-pointer hover:border-cyan-500/20 transition-colors" value={filter} onChange={e => setFilter(e.target.value)}>
              <option value="" className="bg-white">全部状态</option>
              <option value="pending" className="bg-white">等待中</option>
              <option value="running" className="bg-white">运行中</option>
              <option value="success" className="bg-white">成功</option>
              <option value="failed" className="bg-white">失败</option>
              <option value="cancelled" className="bg-white">已取消</option>
            </select>
            <svg className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M3 4a1 1 0 011-1h16a1 1 0 011 1v2.586a1 1 0 01-.293.707l-6.414 6.414a1 1 0 00-.293.707V17l-4 4v-6.586a1 1 0 00-.293-.707L3.293 7.293A1 1 0 013 6.586V4z" /></svg>
            <svg className="w-4 h-4 text-slate-400 absolute right-2.5 top-1/2 -translate-y-1/2 pointer-events-none" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 9l-7 7-7-7" /></svg>
          </div>
          {filter && <button onClick={() => setFilter('')} className="text-xs font-bold text-slate-400 hover:text-slate-600 transition-colors">清除</button>}
        </div>
      </div>

      <div className="grid grid-cols-1 gap-4">
        {tasks.map((t, i) => {
          const cfg = STATUS_CFG[t.status] || STATUS_CFG.pending;
          return (
            <div key={t.task_id} className={`relative rounded-2xl glass-panel top-accent p-5 card-lift overflow-hidden ${cfg.glow}`} style={{ animation: `fade-in-up 0.4s ease-out ${i * 0.06}s both` }}>
              <div className={`absolute left-0 top-0 bottom-0 w-1 ${cfg.accent} rounded-l-2xl`} />
              <div className="flex flex-col sm:flex-row sm:items-center gap-4 pl-1">
                <div className="flex-1 min-w-0">
                  <div className="flex items-center gap-2.5 mb-2 flex-wrap">
                    <span className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg text-xs font-bold ${cfg.border} ${t.status === 'running' ? 'bg-cyan-50 text-cyan-600' : t.status === 'success' ? 'bg-emerald-50 text-emerald-600' : t.status === 'failed' ? 'bg-rose-50 text-rose-600' : 'bg-slate-100 text-slate-500'}`}>
                      <span className={`w-1.5 h-1.5 rounded-full ${cfg.dot}`} style={t.status === 'running' ? { animation: 'status-blink 1s ease-in-out infinite' } : t.status === 'pending' ? { animation: 'status-blink 1.5s ease-in-out infinite' } : {}} />
                      {cfg.label}
                    </span>
                    <span className="text-[11px] text-slate-400 font-mono tracking-wide">{t.task_id.slice(0, 8)}</span>
                    <span className="text-[11px] text-slate-400">{new Date(t.created_at).toLocaleString('zh-CN', { timeZone: 'Asia/Shanghai', year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: false })}</span>
                  </div>
                  <div className="text-sm text-slate-500 mb-3">
                    数据集: <span className="font-bold text-slate-700">{t.dataset_name}</span>
                    <span className="mx-1.5 text-slate-400">·</span>
                    来源: <span className="text-slate-400">{t.dataset_source}</span>
                  </div>
                  {t.error_message && (
                    <div className="text-xs text-rose-600 mb-3 truncate bg-rose-50 px-3 py-1.5 rounded-lg border border-rose-200 inline-block">{t.error_message}</div>
                  )}
                  <div className="mt-1">
                    <div className="w-full bg-slate-200 rounded-full h-2 overflow-hidden">
                      <div className={`h-2 rounded-full transition-all duration-500 ${cfg.accent}`} style={{ width: `${t.progress}%` }} />
                    </div>
                    <div className="text-xs text-slate-400 mt-1.5 font-mono tabular-nums">{t.progress}%</div>
                  </div>
                </div>
                <div className="flex items-center gap-2 shrink-0 self-end sm:self-center">
                  {t.status === 'running' && (
                    <button onClick={() => onCancel(t.task_id)} className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl border border-slate-200 text-slate-500 text-xs font-bold bg-slate-100 hover:bg-slate-200 hover:text-slate-600 transition-colors">
                      <svg className="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" /></svg>取消
                    </button>
                  )}
                  {(t.status === 'success' || t.status === 'failed' || t.status === 'cancelled') && (
                    <button onClick={() => navigate(`/reports?task=${t.task_id}`)} className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-gradient-to-r from-cyan-500 to-blue-600 text-white text-xs font-bold shadow-md shadow-cyan-500/20 hover:shadow-cyan-500/35 transition-all">
                      <svg className="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 19v-6a2 2 0 00-2-2H5a2 2 0 00-2 2v6a2 2 0 002 2h2a2 2 0 002-2zm0 0V9a2 2 0 012-2h2a2 2 0 012 2v10m-6 0a2 2 0 002 2h2a2 2 0 002-2m0 0V5a2 2 0 012-2h2a2 2 0 012 2v14a2 2 0 01-2 2h-2a2 2 0 01-2-2z" /></svg>查看报告
                    </button>
                  )}
                  <button onClick={() => onRerun(t.task_id)} className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl border border-cyan-200 text-cyan-600 text-xs font-bold bg-cyan-50 hover:bg-cyan-100 transition-colors">
                    <svg className="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M4 4v5h.582m15.356 2A8.001 8.001 0 004.582 9m0 0H9m11 11v-5h-.581m0 0a8.003 8.003 0 01-15.357-2m15.357 2H15" /></svg>重跑
                  </button>
                  <button onClick={() => onDelete(t.task_id)} className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl border border-rose-200 text-rose-600 text-xs font-bold bg-rose-50 hover:bg-rose-100 transition-colors">
                    <svg className="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16" /></svg>删除
                  </button>
                </div>
              </div>
            </div>
          );
        })}
        {tasks.length === 0 && (
          <div className="relative rounded-2xl glass-panel top-accent p-16 text-center overflow-hidden fade-in-up">
            <div className="absolute inset-0 bg-circuit opacity-10 pointer-events-none" />
            <div className="w-16 h-16 rounded-2xl bg-slate-100 border border-slate-200 flex items-center justify-center mx-auto mb-5 relative z-10">
              <svg className="w-7 h-7 text-slate-300" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 5H7a2 2 0 00-2 2v12a2 2 0 002 2h10a2 2 0 002-2V7a2 2 0 00-2-2h-2M9 5a2 2 0 002 2h2a2 2 0 002-2M9 5a2 2 0 012-2h2a2 2 0 012 2" /></svg>
            </div>
            <p className="text-sm text-slate-400 font-medium relative z-10">暂无评测任务</p>
            <p className="text-xs text-slate-400 mt-1.5 relative z-10">前往「评测向导」创建新任务</p>
          </div>
        )}
      </div>
    </div>
  );
}
