import { useEffect, useState } from 'react';
import { listModels, createModel, updateModel, deleteModel, testModel } from '../api/client';

interface ModelInfo {
  parameters?: string;
  context_window?: string;
  developer?: string;
  release_date?: string;
  architecture?: string;
  knowledge_cutoff?: string;
  languages?: string;
}

interface ModelConfig {
  id: number;
  name: string;
  model_type: string;
  purpose: string;
  adapter_type: string;
  api_base: string | null;
  api_key: string | null;
  model_name: string | null;
  model_info: ModelInfo | null;
  created_at: string;
}

const MODEL_TYPES = ['chat', 'reason', 'code', 'embedding', 'multimodal'];
const ADAPTER_TYPES = ['openai_api', 'ollama', 'vllm', 'huggingface', 'sd_webui'];

export default function ModelManager() {
  const [models, setModels] = useState<ModelConfig[]>([]);
  const [loading, setLoading] = useState(false);
  const [showForm, setShowForm] = useState(false);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [filterPurpose, setFilterPurpose] = useState('');
  const [filterModelType, setFilterModelType] = useState('');
  const [form, setForm] = useState({
    name: '', model_type: 'chat', purpose: 'target', adapter_type: 'openai_api',
    api_base: '', api_key: '', model_name: '',
    parameters: '', context_window: '', developer: '', release_date: '', architecture: '', knowledge_cutoff: '', languages: '',
  });

  const fetchModels = async () => {
    const res = await listModels(filterPurpose || undefined);
    setModels(res.data);
  };

  useEffect(() => { fetchModels(); }, [filterPurpose]);

  const filteredModels = filterModelType ? models.filter(m => m.model_type === filterModelType) : models;

  const handleSave = async () => {
    try {
      const { parameters, context_window, developer, release_date, architecture, knowledge_cutoff, languages, ...rest } = form as any;
      // 构建 model_info 对象（只包含非空字段）
      const modelInfoFields: Record<string, string> = {};
      if (parameters) modelInfoFields.parameters = parameters;
      if (context_window) modelInfoFields.context_window = context_window;
      if (developer) modelInfoFields.developer = developer;
      if (release_date) modelInfoFields.release_date = release_date;
      if (architecture) modelInfoFields.architecture = architecture;
      if (knowledge_cutoff) modelInfoFields.knowledge_cutoff = knowledge_cutoff;
      if (languages) modelInfoFields.languages = languages;
      const payload = { ...rest, extra_params: {}, model_info: Object.keys(modelInfoFields).length > 0 ? modelInfoFields : undefined };
      if (editingId !== null) { await updateModel(editingId, payload); setEditingId(null); }
      else { await createModel(payload); }
      setShowForm(false);
      setForm({ name: '', model_type: 'chat', purpose: 'target', adapter_type: 'openai_api', api_base: '', api_key: '', model_name: '', parameters: '', context_window: '', developer: '', release_date: '', architecture: '', knowledge_cutoff: '', languages: '' });
      fetchModels();
    } catch (e: any) { alert(`保存失败: ${e.response?.data?.detail || e.message}`); }
  };

  const handleEdit = (m: ModelConfig) => {
    setEditingId(m.id);
    const info = m.model_info || {};
    setForm({
      name: m.name, model_type: m.model_type, purpose: m.purpose, adapter_type: m.adapter_type,
      api_base: m.api_base || '', api_key: m.api_key || '', model_name: m.model_name || '',
      parameters: info.parameters || '', context_window: info.context_window || '', developer: info.developer || '',
      release_date: info.release_date || '', architecture: info.architecture || '',
      knowledge_cutoff: info.knowledge_cutoff || '', languages: info.languages || '',
    });
    setShowForm(true);
  };

  const handleCancelForm = () => {
    setShowForm(false); setEditingId(null);
    setForm({ name: '', model_type: 'chat', purpose: 'target', adapter_type: 'openai_api', api_base: '', api_key: '', model_name: '', parameters: '', context_window: '', developer: '', release_date: '', architecture: '', knowledge_cutoff: '', languages: '' });
  };

  const handleDelete = async (id: number) => {
    if (!confirm('确定删除？')) return;
    await deleteModel(id); fetchModels();
  };

  const handleTest = async (id: number) => {
    setLoading(true);
    try { const res = await testModel(id); alert(`连通性测试成功！\n响应: ${res.data.response}`); }
    catch (e: any) { alert(`失败: ${e.response?.data?.detail || e.message}`); }
    finally { setLoading(false); }
  };

  const inputCls = "w-full px-3.5 py-2.5 bg-white border border-slate-200 rounded-xl text-sm text-slate-700 placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-cyan-500/20 focus:border-cyan-500/40 transition-all";

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between fade-in-up">
        <div>
          <h1 className="text-3xl font-black text-slate-800 tracking-tight"><span className="neon-text">模型管理</span></h1>
          <p className="text-sm text-slate-500 mt-1">管理被测模型与 Judge 模型配置</p>
        </div>
        <button
          onClick={() => showForm ? handleCancelForm() : setShowForm(true)}
          className={`inline-flex items-center gap-2 px-5 py-2.5 rounded-xl text-sm font-bold transition-all ${
            showForm
              ? 'bg-white border border-slate-200 text-slate-500 hover:text-slate-700'
              : 'bg-gradient-to-r from-cyan-500 to-blue-600 text-white shadow-lg shadow-cyan-500/20 hover:shadow-cyan-500/35 hover:scale-[1.02] active:scale-[0.98]'
          }`}
        >
          {showForm ? (
            <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" /></svg>
          ) : (
            <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 4v16m8-8H4" /></svg>
          )}
          {showForm ? '取消' : '添加模型'}
        </button>
      </div>

      {/* 筛选器 */}
      <div className="flex items-center gap-4 fade-in-up" style={{ animationDelay: '0.1s' }}>
        <div className="flex items-center gap-2">
          <span className="text-[11px] font-bold text-slate-400 uppercase tracking-wider">用途</span>
          <select value={filterPurpose} onChange={e => setFilterPurpose(e.target.value)} className="px-3 py-2 bg-white border border-slate-200 rounded-xl text-sm text-slate-700 focus:outline-none focus:ring-2 focus:ring-cyan-500/20 focus:border-cyan-500/40">
            <option value="" className="bg-white">全部</option>
            <option value="target" className="bg-white">被测模型</option>
            <option value="judge" className="bg-white">Judge 模型</option>
          </select>
        </div>
        <div className="flex items-center gap-2">
          <span className="text-[11px] font-bold text-slate-400 uppercase tracking-wider">类型</span>
          <select value={filterModelType} onChange={e => setFilterModelType(e.target.value)} className="px-3 py-2 bg-white border border-slate-200 rounded-xl text-sm text-slate-700 focus:outline-none focus:ring-2 focus:ring-cyan-500/20 focus:border-cyan-500/40">
            <option value="" className="bg-white">全部</option>
            {MODEL_TYPES.map(t => <option key={t} value={t} className="bg-white">{t}</option>)}
          </select>
        </div>
        {(filterPurpose || filterModelType) && (
          <button onClick={() => { setFilterPurpose(''); setFilterModelType(''); }} className="text-xs font-bold text-slate-400 hover:text-slate-600 transition-colors">清除筛选</button>
        )}
      </div>

      {/* 表单 */}
      {showForm && (
        <div className="relative rounded-2xl glass-panel top-accent p-6 overflow-hidden fade-in-scale">
          <div className="absolute inset-0 bg-circuit opacity-10 pointer-events-none" />
          <div className="relative z-10 space-y-5">
            <div className="flex items-center gap-2.5 mb-1">
              <div className="w-8 h-8 rounded-lg bg-cyan-50 border border-cyan-200 flex items-center justify-center">
                <svg className="w-4 h-4 text-cyan-600" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 6v6m0 0v6m0-6h6m-6 0H6" /></svg>
              </div>
              <h2 className="text-base font-bold text-slate-700">{editingId !== null ? '编辑模型配置' : '新建模型配置'}</h2>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div><label className="block text-[11px] font-bold text-slate-400 mb-1.5 uppercase tracking-wider">名称</label><input className={inputCls} value={form.name} onChange={e => setForm({ ...form, name: e.target.value })} placeholder="例如：DeepSeek-V3" /></div>
              <div><label className="block text-[11px] font-bold text-slate-400 mb-1.5 uppercase tracking-wider">用途</label><select className={inputCls} value={form.purpose} onChange={e => setForm({ ...form, purpose: e.target.value })}><option value="target">被测模型</option><option value="judge">Judge 模型</option></select></div>
              <div><label className="block text-[11px] font-bold text-slate-400 mb-1.5 uppercase tracking-wider">模型类型</label><select className={inputCls} value={form.model_type} onChange={e => setForm({ ...form, model_type: e.target.value })}>{MODEL_TYPES.map(t => <option key={t} value={t}>{t}</option>)}</select></div>
              <div><label className="block text-[11px] font-bold text-slate-400 mb-1.5 uppercase tracking-wider">适配器</label><select className={inputCls} value={form.adapter_type} onChange={e => setForm({ ...form, adapter_type: e.target.value })}>{ADAPTER_TYPES.map(t => <option key={t} value={t}>{t}</option>)}</select></div>
              <div><label className="block text-[11px] font-bold text-slate-400 mb-1.5 uppercase tracking-wider">API Base</label><input className={inputCls} value={form.api_base} onChange={e => setForm({ ...form, api_base: e.target.value })} placeholder="https://api.example.com/v1" /></div>
              <div><label className="block text-[11px] font-bold text-slate-400 mb-1.5 uppercase tracking-wider">API Key</label><input className={inputCls} type="password" value={form.api_key} onChange={e => setForm({ ...form, api_key: e.target.value })} placeholder="sk-..." /></div>
              <div className="sm:col-span-2"><label className="block text-[11px] font-bold text-slate-400 mb-1.5 uppercase tracking-wider">模型名称</label><input className={inputCls} value={form.model_name} onChange={e => setForm({ ...form, model_name: e.target.value })} placeholder="例如：deepseek-chat" /></div>
              {editingId !== null && (() => {
                const m = models.find(x => x.id === editingId);
                const info = m?.model_info;
                if (!info) return null;
                const fields = [
                  { k: 'parameters', l: '参数量' }, { k: 'context_window', l: '上下文窗口' }, { k: 'developer', l: '开发商' },
                  { k: 'release_date', l: '发布日期' }, { k: 'architecture', l: '架构' }, { k: 'knowledge_cutoff', l: '知识截止' }, { k: 'languages', l: '支持语言' },
                ];
                const hasAny = fields.some(f => (info as any)[f.k]);
                if (!hasAny) return null;
                return (
                  <div className="sm:col-span-2">
                    <label className="block text-[11px] font-bold text-slate-400 mb-2 uppercase tracking-wider">自动识别的模型参数</label>
                    <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                      {fields.map(f => { const v = (info as any)[f.k]; if (!v) return null; return (
                        <div key={f.k} className="flex items-center gap-2 bg-slate-100 rounded-lg px-3 py-2 border border-slate-200">
                          <div className="min-w-0"><div className="text-[10px] text-slate-400 font-bold uppercase tracking-wider">{f.l}</div><div className="text-xs text-slate-600 font-medium truncate">{v}</div></div>
                        </div>
                      );})}
                    </div>
                  </div>
                );
              })()}
            </div>
            <div className="flex justify-end pt-2">
              <button onClick={handleSave} className="inline-flex items-center gap-2 px-5 py-2.5 bg-gradient-to-r from-cyan-500 to-blue-600 text-white rounded-xl text-sm font-bold shadow-md shadow-cyan-500/20 hover:shadow-cyan-500/35 hover:scale-[1.02] active:scale-[0.98] transition-all">
                <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 13l4 4L19 7" /></svg>
                {editingId !== null ? '更新配置' : '保存配置'}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* 模型表格 */}
      <div className="relative rounded-2xl glass-panel top-accent overflow-hidden fade-in-up" style={{ animationDelay: '0.2s' }}>
        <div className="overflow-x-auto">
          <table className="min-w-full text-sm">
            <thead>
              <tr className="bg-slate-50">
                <th className="px-5 py-3.5 text-left text-[11px] font-bold text-slate-400 uppercase tracking-wider">名称</th>
                <th className="px-5 py-3.5 text-left text-[11px] font-bold text-slate-400 uppercase tracking-wider">类型</th>
                <th className="px-5 py-3.5 text-left text-[11px] font-bold text-slate-400 uppercase tracking-wider">用途</th>
                <th className="px-5 py-3.5 text-left text-[11px] font-bold text-slate-400 uppercase tracking-wider">适配器</th>
                <th className="px-5 py-3.5 text-left text-[11px] font-bold text-slate-400 uppercase tracking-wider">API Base</th>
                <th className="px-5 py-3.5 text-left text-[11px] font-bold text-slate-400 uppercase tracking-wider">模型名</th>
                <th className="px-5 py-3.5 text-left text-[11px] font-bold text-slate-400 uppercase tracking-wider">操作</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {filteredModels.map((m, i) => (
                <tr key={m.id} className="hover:bg-slate-50 transition-colors" style={{ animation: `fade-in-up 0.3s ease-out ${i * 0.05}s both` }}>
                  <td className="px-5 py-3.5 font-bold text-slate-700">{m.name}</td>
                  <td className="px-5 py-3.5">
                    <span className={`px-2.5 py-1 rounded-lg text-xs font-bold border ${m.model_type === 'multimodal' ? 'bg-purple-50 text-purple-600 border-purple-200' : m.model_type === 'chat' ? 'bg-cyan-50 text-cyan-600 border-cyan-200' : 'bg-slate-100 text-slate-500 border-slate-200'}`}>{m.model_type}</span>
                  </td>
                  <td className="px-5 py-3.5">
                    <span className={`px-2.5 py-1 rounded-lg text-xs font-bold border ${m.purpose === 'judge' ? 'bg-purple-50 text-purple-600 border-purple-200' : 'bg-cyan-50 text-cyan-600 border-cyan-200'}`}>
                      {m.purpose === 'judge' ? 'Judge' : '被测'}
                    </span>
                  </td>
                  <td className="px-5 py-3.5 text-slate-400 font-mono text-xs">{m.adapter_type}</td>
                  <td className="px-5 py-3.5 text-slate-400 truncate max-w-[200px] text-xs font-mono">{m.api_base}</td>
                  <td className="px-5 py-3.5 text-slate-700 font-semibold text-xs">{m.model_name}</td>
                  <td className="px-5 py-3.5 text-left whitespace-nowrap space-x-1.5">
                    <button onClick={() => handleEdit(m)} className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-cyan-50 text-cyan-600 text-xs font-bold hover:bg-cyan-100 transition-colors border border-cyan-200">
                      <svg className="w-3 h-3" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M11 5H6a2 2 0 00-2 2v11a2 2 0 002 2h11a2 2 0 002-2v-5m-1.414-9.414a2 2 0 112.828 2.828L11.828 15H9v-2.828l8.586-8.586z" /></svg>编辑
                    </button>
                    <button onClick={() => handleTest(m.id)} disabled={loading} className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-emerald-50 text-emerald-600 text-xs font-bold hover:bg-emerald-100 transition-colors border border-emerald-200">
                      <svg className="w-3 h-3" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M13 10V3L4 14h7v7l9-11h-7z" /></svg>测试
                    </button>
                    <button onClick={() => handleDelete(m.id)} className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-rose-50 text-rose-600 text-xs font-bold hover:bg-rose-100 transition-colors border border-rose-200">
                      <svg className="w-3 h-3" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16" /></svg>删除
                    </button>
                  </td>
                </tr>
              ))}
              {filteredModels.length === 0 && (
                <tr>
                  <td colSpan={7} className="px-5 py-14 text-center">
                    <div className="w-12 h-12 rounded-2xl bg-slate-100 border border-slate-200 flex items-center justify-center mx-auto mb-3">
                      <svg className="w-5 h-5 text-slate-300" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 11H5m14 0a2 2 0 012 2v6a2 2 0 01-2 2H5a2 2 0 01-2-2v-6a2 2 0 012-2m14 0V9a2 2 0 00-2-2M5 11V9a2 2 0 012-2m0 0V5a2 2 0 012-2h6a2 2 0 012 2v2M7 7h10" /></svg>
                    </div>
                    <p className="text-sm text-slate-400">暂无模型配置，请先添加</p>
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
