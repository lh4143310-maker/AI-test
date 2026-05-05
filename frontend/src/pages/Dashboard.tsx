import { useEffect, useState, useRef } from 'react';
import { Link } from 'react-router-dom';
import { listTasks, listModels } from '../api/client';

interface Task {
  task_id: string; status: string; model_config_id: number; dataset_name: string; progress: number; created_at: string;
}
interface ModelConfig { id: number; name: string; model_name: string; }

function useCountUp(target: number, duration = 800) {
  const [value, setValue] = useState(0);
  const frameRef = useRef(0);
  useEffect(() => {
    if (target === 0) { setValue(0); return; }
    const start = performance.now();
    const animate = (now: number) => {
      const elapsed = now - start;
      const progress = Math.min(elapsed / duration, 1);
      const eased = 1 - Math.pow(1 - progress, 3);
      setValue(Math.round(eased * target));
      if (progress < 1) frameRef.current = requestAnimationFrame(animate);
    };
    frameRef.current = requestAnimationFrame(animate);
    return () => cancelAnimationFrame(frameRef.current);
  }, [target, duration]);
  return value;
}

export default function Dashboard() {
  const [tasks, setTasks] = useState<Task[]>([]);
  const [models, setModels] = useState<ModelConfig[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    (async () => {
      try { const [t, m] = await Promise.all([listTasks(), listModels()]); setTasks(t.data || []); setModels(m.data || []); }
      catch { /* */ }
      finally { setLoading(false); }
    })();
  }, []);

  const stats = {
    pending: tasks.filter(t => t.status === 'pending').length,
    running: tasks.filter(t => t.status === 'running').length,
    success: tasks.filter(t => t.status === 'success').length,
    failed: tasks.filter(t => t.status === 'failed').length,
    cancelled: tasks.filter(t => t.status === 'cancelled').length,
  };
  const recentTasks = tasks.slice(0, 5);

  const cPending = useCountUp(stats.pending), cRunning = useCountUp(stats.running), cSuccess = useCountUp(stats.success);
  const cFailed = useCountUp(stats.failed), cCancelled = useCountUp(stats.cancelled), cModels = useCountUp(models.length);

  const badge = (s: string) => {
    const m: Record<string, string> = {
      pending: 'bg-amber-50 text-amber-600 border border-amber-200',
      running: 'bg-cyan-50 text-cyan-600 border border-cyan-200',
      success: 'bg-emerald-50 text-emerald-600 border border-emerald-200',
      failed: 'bg-rose-50 text-rose-600 border border-rose-200',
      cancelled: 'bg-slate-100 text-slate-500 border border-slate-200',
    };
    return `inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-[11px] font-bold ${m[s] || m.pending}`;
  };
  const sl: Record<string, string> = { pending: '等待', running: '运行中', success: '成功', failed: '失败', cancelled: '已取消' };

  const dotEl = (s: string) => {
    if (s === 'running') return <span className="w-1.5 h-1.5 rounded-full bg-cyan-500" style={{ animation: 'status-blink 1s ease-in-out infinite' }} />;
    if (s === 'pending') return <span className="w-1.5 h-1.5 rounded-full bg-amber-500" style={{ animation: 'status-blink 1.5s ease-in-out infinite' }} />;
    if (s === 'success') return <span className="w-1.5 h-1.5 rounded-full bg-emerald-500" />;
    if (s === 'failed') return <span className="w-1.5 h-1.5 rounded-full bg-rose-500" />;
    return null;
  };

  const cards = [
    { label: '等待中', value: cPending,   glow: '', dot: 'bg-amber-500' },
    { label: '运行中', value: cRunning,   glow: 'glow-cyan', dot: 'bg-cyan-500' },
    { label: '成功',   value: cSuccess,   glow: 'glow-green', dot: 'bg-emerald-500' },
    { label: '失败',   value: cFailed,    glow: 'glow-red', dot: 'bg-rose-500' },
    { label: '已取消', value: cCancelled, glow: '', dot: 'bg-slate-400' },
  ];

  return (
    <div className="space-y-8">
      <div className="fade-in-up">
        <h1 className="text-3xl font-black text-slate-800 tracking-tight"><span className="neon-text">仪表盘</span></h1>
        <p className="text-sm text-slate-500 mt-1 tracking-wide flex items-center gap-2">
          Harness 评测平台实时概览
          <span className="inline-flex items-center gap-1.5 text-[11px] text-cyan-500 font-mono">
            <span className="w-1.5 h-1.5 rounded-full bg-cyan-500" style={{ animation: 'status-blink 1.2s ease-in-out infinite' }} />LIVE
          </span>
        </p>
      </div>

      <div className="grid grid-cols-2 md:grid-cols-5 gap-4">
        {cards.map((c, i) => (
          <div key={c.label} className="group relative rounded-2xl glass-panel p-5 card-lift overflow-hidden fade-in-up" style={{ animation: `fade-in-up 0.5s ease-out ${(i + 1) * 0.1}s both` }}>
            {c.glow && c.value > 0 && <div className={`absolute inset-0 rounded-2xl ${c.glow} pointer-events-none`} />}
            <div className="relative z-10">
              <div className="flex items-center justify-between mb-3">
                <span className={`w-2 h-2 rounded-full ${c.dot}`} />
                <span className="text-[10px] font-bold text-slate-400 uppercase tracking-[0.15em]">{c.label}</span>
              </div>
              <div className={`text-4xl font-black text-slate-800 tracking-tight tabular-nums ${c.glow === 'glow-cyan' && c.value > 0 ? 'neon-text' : ''}`}>
                {loading ? <span className="text-slate-300">-</span> : c.value}
              </div>
            </div>
          </div>
        ))}
      </div>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
        <div className="md:col-span-1 group relative rounded-2xl glass-panel top-accent p-6 card-lift overflow-hidden fade-in-up" style={{ animation: 'fade-in-up 0.5s ease-out 0.2s both' }}>
          <div className="absolute inset-0 bg-circuit opacity-20 pointer-events-none" />
          <div className="relative z-10">
            <div className="flex items-center gap-3 mb-2">
              <div className="w-10 h-10 rounded-xl bg-cyan-50 border border-cyan-200 flex items-center justify-center">
                <svg className="w-5 h-5 text-cyan-500" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 11H5m14 0a2 2 0 012 2v6a2 2 0 01-2 2H5a2 2 0 01-2-2v-6a2 2 0 012-2m14 0V9a2 2 0 00-2-2M5 11V9a2 2 0 012-2m0 0V5a2 2 0 012-2h6a2 2 0 012 2v2M7 7h10" /></svg>
              </div>
              <h3 className="text-sm font-bold text-slate-700">已配置模型</h3>
            </div>
            <div className="text-5xl font-black text-cyan-600 neon-text tabular-nums">{loading ? <span className="text-slate-300">-</span> : cModels}</div>
            <p className="text-xs text-slate-400 mt-1">被测模型 & Judge 模型</p>
            <Link to="/models" className="inline-flex items-center gap-1.5 mt-5 text-xs font-bold text-cyan-600 hover:text-cyan-500 transition-colors group/link">
              管理模型 <svg className="w-3 h-3 group-hover/link:translate-x-0.5 transition-transform" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 5l7 7-7 7" /></svg>
            </Link>
          </div>
        </div>

        <div className="md:col-span-2 relative rounded-2xl glass-panel top-accent p-6 overflow-hidden fade-in-up" style={{ animation: 'fade-in-up 0.5s ease-out 0.3s both' }}>
          <div className="absolute inset-0 bg-data-dots opacity-15 pointer-events-none" />
          <h3 className="text-sm font-bold text-slate-700 mb-5 relative z-10">快速入口</h3>
          <div className="flex flex-wrap gap-3 relative z-10">
            <Link to="/wizard" className="inline-flex items-center gap-2.5 rounded-xl bg-gradient-to-r from-cyan-500 to-blue-600 px-6 py-3.5 text-sm font-bold text-white shadow-md shadow-cyan-500/20 hover:shadow-cyan-500/30 hover:scale-[1.03] active:scale-[0.98] transition-all">
              <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M13 10V3L4 14h7v7l9-11h-7z" /></svg>发起评测
            </Link>
            <Link to="/tasks" className="inline-flex items-center gap-2.5 rounded-xl bg-white border border-slate-200 px-6 py-3.5 text-sm font-bold text-slate-600 hover:bg-slate-50 hover:border-cyan-300 hover:text-cyan-600 transition-all">
              <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 5H7a2 2 0 00-2 2v12a2 2 0 002 2h10a2 2 0 002-2V7a2 2 0 00-2-2h-2M9 5a2 2 0 002 2h2a2 2 0 002-2M9 5a2 2 0 012-2h2a2 2 0 012 2" /></svg>任务看板
            </Link>
            <Link to="/reports" className="inline-flex items-center gap-2.5 rounded-xl bg-white border border-slate-200 px-6 py-3.5 text-sm font-bold text-slate-600 hover:bg-slate-50 hover:border-cyan-300 hover:text-cyan-600 transition-all">
              <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 19v-6a2 2 0 00-2-2H5a2 2 0 00-2 2v6a2 2 0 002 2h2a2 2 0 002-2zm0 0V9a2 2 0 012-2h2a2 2 0 012 2v10m-6 0a2 2 0 002 2h2a2 2 0 002-2m0 0V5a2 2 0 012-2h2a2 2 0 012 2v14a2 2 0 01-2 2h-2a2 2 0 01-2-2z" /></svg>查看报告
            </Link>
          </div>
        </div>
      </div>

      <div className="relative rounded-2xl glass-panel top-accent overflow-hidden fade-in-up" style={{ animation: 'fade-in-up 0.5s ease-out 0.4s both' }}>
        <div className="px-6 py-5 border-b border-slate-100 flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <div className="w-7 h-7 rounded-lg bg-cyan-50 border border-cyan-200 flex items-center justify-center">
              <svg className="w-3.5 h-3.5 text-cyan-500" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 8v4l3 3m6-3a9 9 0 11-18 0 9 9 0 0118 0z" /></svg>
            </div>
            <h3 className="text-sm font-bold text-slate-700">最近任务</h3>
          </div>
          <Link to="/tasks" className="text-xs font-bold text-cyan-600 hover:text-cyan-500 transition-colors group">
            查看全部 <svg className="w-3 h-3 inline ml-1 group-hover:translate-x-0.5 transition-transform" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 5l7 7-7 7" /></svg>
          </Link>
        </div>

        {recentTasks.length === 0 ? (
          <div className="px-6 py-14 text-center">
            <div className="w-14 h-14 rounded-2xl bg-slate-100 border border-slate-200 flex items-center justify-center mx-auto mb-4">
              <svg className="w-6 h-6 text-slate-300" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 5H7a2 2 0 00-2 2v12a2 2 0 002 2h10a2 2 0 002-2V7a2 2 0 00-2-2h-2M9 5a2 2 0 002 2h2a2 2 0 002-2M9 5a2 2 0 012-2h2a2 2 0 012 2" /></svg>
            </div>
            <p className="text-sm text-slate-400">{loading ? '加载中...' : '暂无评测任务，快去发起一次评测吧'}</p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="bg-slate-50">
                  <th className="px-6 py-3.5 text-left text-[11px] font-bold text-slate-400 uppercase tracking-wider">数据集</th>
                  <th className="px-6 py-3.5 text-left text-[11px] font-bold text-slate-400 uppercase tracking-wider">状态</th>
                  <th className="px-6 py-3.5 text-left text-[11px] font-bold text-slate-400 uppercase tracking-wider">进度</th>
                  <th className="px-6 py-3.5 text-left text-[11px] font-bold text-slate-400 uppercase tracking-wider">创建时间</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {recentTasks.map((t, i) => (
                  <tr key={t.task_id} className="hover:bg-slate-50 transition-colors" style={{ animation: `fade-in-up 0.35s ease-out ${i * 0.08}s both` }}>
                    <td className="px-6 py-3.5 text-slate-700 font-semibold">{t.dataset_name}</td>
                    <td className="px-6 py-3.5"><span className={badge(t.status)}>{dotEl(t.status)}{sl[t.status] || t.status}</span></td>
                    <td className="px-6 py-3.5">
                      <div className="flex items-center gap-2.5">
                        <div className="w-24 bg-slate-200 rounded-full h-1.5 overflow-hidden">
                          <div className={`h-1.5 rounded-full transition-all duration-500 ${
                            t.status === 'running' ? 'progress-shimmer' : t.status === 'success' ? 'bg-emerald-500' : t.status === 'failed' || t.status === 'cancelled' ? 'bg-slate-300' : 'bg-cyan-500'
                          }`} style={{ width: `${t.progress}%` }} />
                        </div>
                        <span className="text-xs text-slate-400 font-mono tabular-nums">{t.progress}%</span>
                      </div>
                    </td>
                    <td className="px-6 py-3.5 text-slate-400 text-xs font-mono">{new Date(t.created_at).toLocaleString('zh-CN', { timeZone: 'Asia/Shanghai', year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: false })}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
