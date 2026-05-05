import { BrowserRouter, Routes, Route, Link, useLocation } from 'react-router-dom';
import ParticleBackground from './components/ParticleBackground';
import ErrorBoundary from './components/ErrorBoundary';
import Dashboard from './pages/Dashboard';
import ModelManager from './pages/ModelManager';
import Wizard from './pages/Wizard';
import TaskBoard from './pages/TaskBoard';
import ReportBoard from './pages/ReportBoard';
import CompareBoard from './pages/CompareBoard';
import PromptManager from './pages/PromptManager';
import DatasetManager from './pages/DatasetManager';
import SampleViewer from './pages/SampleViewer';

const NAV_LINKS = [
  { to: '/', label: '首页', icon: (
    <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M3 12l2-2m0 0l7-7 7 7M5 10v10a1 1 0 001 1h3m10-11l2 2m-2-2v10a1 1 0 01-1 1h-3m-6 0a1 1 0 001-1v-4a1 1 0 011-1h2a1 1 0 011 1v4a1 1 0 001 1m-6 0h6" /></svg>
  )},
  { to: '/models', label: '模型管理', icon: (
    <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 11H5m14 0a2 2 0 012 2v6a2 2 0 01-2 2H5a2 2 0 01-2-2v-6a2 2 0 012-2m14 0V9a2 2 0 00-2-2M5 11V9a2 2 0 012-2m0 0V5a2 2 0 012-2h6a2 2 0 012 2v2M7 7h10" /></svg>
  )},
  { to: '/wizard', label: '评测向导', icon: (
    <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M13 10V3L4 14h7v7l9-11h-7z" /></svg>
  )},
  { to: '/tasks', label: '任务看板', icon: (
    <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 5H7a2 2 0 00-2 2v12a2 2 0 002 2h10a2 2 0 002-2V7a2 2 0 00-2-2h-2M9 5a2 2 0 002 2h2a2 2 0 002-2M9 5a2 2 0 012-2h2a2 2 0 012 2" /></svg>
  )},
  { to: '/reports', label: '报告看板', icon: (
    <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 19v-6a2 2 0 00-2-2H5a2 2 0 00-2 2v6a2 2 0 002 2h2a2 2 0 002-2zm0 0V9a2 2 0 012-2h2a2 2 0 012 2v10m-6 0a2 2 0 002 2h2a2 2 0 002-2m0 0V5a2 2 0 012-2h2a2 2 0 012 2v14a2 2 0 01-2 2h-2a2 2 0 01-2-2z" /></svg>
  )},
  { to: '/compare', label: '模型对比', icon: (
    <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 19v-6a2 2 0 00-2-2H5a2 2 0 00-2 2v6a2 2 0 002 2h2a2 2 0 002-2zm0 0V9a2 2 0 012-2h2a2 2 0 012 2v10m-6 0a2 2 0 002 2h2a2 2 0 002-2m0 0V5a2 2 0 012-2h2a2 2 0 012 2v14a2 2 0 01-2 2h-2a2 2 0 01-2-2z" /></svg>
  )},
  { to: '/prompts', label: 'Prompt', icon: (
    <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" /></svg>
  )},
  { to: '/datasets', label: '数据集', icon: (
    <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M4 7v10c0 2 1.5 3 3.5 3h9c2 0 3.5-1 3.5-3V7c0-2-1.5-3-3.5-3h-9C5.5 4 4 5 4 7z" /><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M4 7l8 5 8-5" /></svg>
  )},
  { to: '/samples', label: '样本审查', icon: (
    <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M15 12a3 3 0 11-6 0 3 3 0 016 0z" /><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M2.458 12C3.732 7.943 7.523 5 12 5c4.478 0 8.268 2.943 9.542 7-1.274 4.057-5.064 7-9.542 7-4.477 0-8.268-2.943-9.542-7z" /></svg>
  )},
];

function Nav() {
  const loc = useLocation();
  return (
    <nav className="sticky top-0 z-50 border-b border-slate-200/60" style={{ background: 'rgba(255,255,255,0.8)', backdropFilter: 'blur(12px)' }}>
      <div className="absolute top-0 left-0 right-0 h-px bg-gradient-to-r from-transparent via-cyan-400/30 to-transparent" />
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
        <div className="flex h-16 items-center justify-between">
          <Link to="/" className="flex items-center gap-3 group">
            <div className="relative">
              <div className="w-10 h-10 rounded-xl bg-gradient-to-br from-cyan-400 to-blue-600 flex items-center justify-center text-white font-black text-lg shadow-md shadow-cyan-500/20 group-hover:shadow-cyan-500/30 transition-shadow">H</div>
              <svg className="absolute -inset-1.5 w-[52px] h-[52px] -z-10 opacity-25" viewBox="0 0 52 52" style={{ animation: 'spin-slow 8s linear infinite' }}>
                <circle cx="26" cy="26" r="24" fill="none" stroke="url(#logoGradLt)" strokeWidth="1.5" strokeDasharray="8 4" />
                <defs><linearGradient id="logoGradLt" x1="0" y1="0" x2="1" y2="1"><stop offset="0%" stopColor="#06b6d4" /><stop offset="100%" stopColor="#3b82f6" /></linearGradient></defs>
              </svg>
            </div>
            <div>
              <span className="font-black text-slate-800 text-lg tracking-tight neon-text">Harness</span>
              <span className="block text-[10px] text-cyan-500/60 tracking-[0.2em] uppercase font-bold leading-none">Eval Platform</span>
            </div>
          </Link>
          <div className="flex gap-1">
            {NAV_LINKS.map(l => {
              const active = loc.pathname === l.to;
              return (
                <Link key={l.to} to={l.to}
                  className={`relative flex items-center gap-1.5 px-3.5 py-2 rounded-lg text-sm font-semibold transition-all duration-300 ${
                    active ? 'text-cyan-600 bg-cyan-50' : 'text-slate-500 hover:text-slate-700 hover:bg-slate-100'
                  }`}
                >
                  {active && <span className="absolute bottom-0 left-1/2 -translate-x-1/2 w-8 h-0.5 bg-gradient-to-r from-cyan-400 to-blue-500 rounded-full shadow-sm shadow-cyan-400/20" />}
                  {l.icon}
                  <span className="hidden sm:inline">{l.label}</span>
                </Link>
              );
            })}
          </div>
        </div>
      </div>
    </nav>
  );
}

export default function App() {
  return (
    <BrowserRouter>
      <ParticleBackground />
      <div className="fixed inset-0 -z-[5] pointer-events-none">
        <div className="absolute inset-0 bg-[radial-gradient(ellipse_70%_60%_at_50%_-10%,rgba(6,182,212,0.04),transparent)]" />
        <div className="absolute inset-0 bg-[radial-gradient(ellipse_60%_50%_at_80%_80%,rgba(59,130,246,0.03),transparent)]" />
      </div>
      <Nav />
      <main className="min-h-screen relative">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
          <ErrorBoundary>
            <Routes>
              <Route path="/" element={<Dashboard />} />
              <Route path="/models" element={<ModelManager />} />
              <Route path="/wizard" element={<Wizard />} />
              <Route path="/tasks" element={<TaskBoard />} />
              <Route path="/reports" element={<ReportBoard />} />
              <Route path="/compare" element={<CompareBoard />} />
              <Route path="/prompts" element={<PromptManager />} />
              <Route path="/datasets" element={<DatasetManager />} />
              <Route path="/samples" element={<SampleViewer />} />
            </Routes>
          </ErrorBoundary>
        </div>
      </main>
    </BrowserRouter>
  );
}
