import { useEffect, useState } from 'react';
import {
  listPrompts, getPrompt, getPromptVersions, createPromptVersion, createPrompt,
} from '../api/client';

interface PromptMeta {
  id: string; name: string; description?: string;
  applicable_model_types: string[]; requires_judge: boolean; version?: number;
}
interface PromptVersion {
  version: number; name: string; system_prompt: string;
  user_prompt_template: string; score_schema: any; created_at: string;
}
interface PromptFull {
  id: string; name: string; description: string;
  applicable_model_types: string[]; requires_judge: boolean;
  current_version: number;
  versions: PromptVersion[];
}

export default function PromptManager() {
  const [prompts, setPrompts] = useState<PromptMeta[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [selectedData, setSelectedData] = useState<PromptFull | null>(null);
  const [loadingDetail, setLoadingDetail] = useState(false);
  const [expandedVersion, setExpandedVersion] = useState<number | null>(null);

  // New version form
  const [showNewVersion, setShowNewVersion] = useState(false);
  const [newVerSystem, setNewVerSystem] = useState('');
  const [newVerTemplate, setNewVerTemplate] = useState('');
  const [newVerSchema, setNewVerSchema] = useState('');
  const [submitting, setSubmitting] = useState(false);

  // Create prompt form
  const [showCreate, setShowCreate] = useState(false);
  const [createName, setCreateName] = useState('');
  const [createDesc, setCreateDesc] = useState('');
  const [createTypes, setCreateTypes] = useState<string[]>(['chat']);
  const [createJudge, setCreateJudge] = useState(true);
  const [createSystem, setCreateSystem] = useState('');
  const [createTemplate, setCreateTemplate] = useState('');
  const [createSchema, setCreateSchema] = useState('');

  const [loadingList, setLoadingList] = useState(true);

  useEffect(() => {
    setLoadingList(true);
    listPrompts()
      .then(r => { setPrompts(Array.isArray(r.data) ? r.data : []); })
      .catch(e => { console.error('Failed to load prompts:', e); setPrompts([]); })
      .finally(() => setLoadingList(false));
  }, []);

  useEffect(() => {
    if (!selectedId) { setSelectedData(null); return; }
    setLoadingDetail(true);
    getPrompt(selectedId).then(r => {
      setSelectedData(r.data);
      setExpandedVersion(null);
    }).catch(e => { console.error('Failed to load prompt detail:', e); })
    .finally(() => setLoadingDetail(false));
  }, [selectedId]);

  const handleNewVersion = async () => {
    if (!selectedId || !newVerSystem.trim()) return;
    setSubmitting(true);
    try {
      let schema = undefined;
      if (newVerSchema.trim()) {
        try { schema = JSON.parse(newVerSchema); } catch { alert('score_schema JSON 格式不正确'); setSubmitting(false); return; }
      }
      await createPromptVersion(selectedId, {
        system_prompt: newVerSystem,
        user_prompt_template: newVerTemplate || undefined,
        score_schema: schema,
      });
      setShowNewVersion(false);
      setNewVerSystem(''); setNewVerTemplate(''); setNewVerSchema('');
      // Refresh
      const r = await getPrompt(selectedId);
      setSelectedData(r.data);
      listPrompts().then(r2 => setPrompts(r2.data));
    } catch (e: any) { alert(`创建失败: ${e.response?.data?.detail || e.message}`); }
    finally { setSubmitting(false); }
  };

  const handleCreate = async () => {
    if (!createName.trim() || !createSystem.trim()) return;
    setSubmitting(true);
    try {
      let schema = undefined;
      if (createSchema.trim()) {
        try { schema = JSON.parse(createSchema); } catch { alert('score_schema JSON 格式不正确'); setSubmitting(false); return; }
      }
      await createPrompt({
        name: createName,
        description: createDesc,
        applicable_model_types: createTypes,
        requires_judge: createJudge,
        system_prompt: createSystem,
        user_prompt_template: createTemplate || undefined,
        score_schema: schema,
      });
      setShowCreate(false);
      setCreateName(''); setCreateDesc(''); setCreateTypes(['chat']); setCreateJudge(true);
      setCreateSystem(''); setCreateTemplate(''); setCreateSchema('');
      listPrompts().then(r => setPrompts(r.data));
    } catch (e: any) { alert(`创建失败: ${e.response?.data?.detail || e.message}`); }
    finally { setSubmitting(false); }
  };

  const modelTypeLabel = (t: string) =>
    ({ chat: '对话', reason: '推理', code: '代码', embedding: '嵌入', multimodal: '多模态' } as Record<string, string>)[t] || t;

  const typeBadgeCls = (t: string) => {
    const map: Record<string, string> = {
      chat: 'bg-cyan-50 text-cyan-600 border-cyan-200',
      reason: 'bg-purple-50 text-purple-600 border-purple-200',
      code: 'bg-emerald-50 text-emerald-600 border-emerald-200',
      embedding: 'bg-amber-50 text-amber-600 border-amber-200',
      multimodal: 'bg-rose-50 text-rose-600 border-rose-200',
    };
    return map[t] || 'bg-slate-50 text-slate-500 border-slate-200';
  };

  return (
    <div className="space-y-6">
      <div className="fade-in-up flex items-center justify-between">
        <div>
          <h1 className="text-3xl font-black text-slate-800 tracking-tight"><span className="neon-text">Prompt 管理</span></h1>
          <p className="text-sm text-slate-500 mt-1">管理 Judge Prompt 模板及其版本</p>
        </div>
        <button
          onClick={() => setShowCreate(true)}
          className="inline-flex items-center gap-2 px-4 py-2.5 bg-gradient-to-r from-cyan-500 to-blue-600 text-white rounded-xl text-sm font-bold shadow-md shadow-cyan-500/20 hover:shadow-cyan-500/35 transition-all"
        >
          <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 4v16m8-8H4" /></svg>
          新建 Prompt
        </button>
      </div>

      <div className="flex gap-6 items-start">
        {/* Left: Prompt List */}
        <div className="w-80 shrink-0 space-y-3">
          <div className="relative rounded-2xl glass-panel top-accent p-4">
            <h3 className="text-[11px] font-bold text-slate-400 uppercase tracking-wider mb-3 px-1">模板列表 ({prompts.length})</h3>
            {loadingList ? (
              <div className="py-8 text-center"><div className="w-6 h-6 rounded-full border-2 border-cyan-500 border-t-transparent animate-spin mx-auto" /></div>
            ) : (
            <div className="space-y-1.5 max-h-[500px] overflow-y-auto">
              {prompts.map(p => (
                <button
                  key={p.id}
                  onClick={() => setSelectedId(p.id)}
                  className={`w-full text-left p-3 rounded-xl border-2 transition-all ${
                    selectedId === p.id
                      ? 'border-cyan-200 bg-cyan-50 shadow-sm shadow-cyan-500/10'
                      : 'border-transparent hover:border-slate-200 hover:bg-slate-50'
                  }`}
                >
                  <div className="font-bold text-slate-700 text-sm">{p.name}</div>
                  <div className="text-xs text-slate-400 mt-0.5 line-clamp-1">{p.description || p.name}</div>
                  <div className="flex items-center gap-1.5 mt-2 flex-wrap">
                    {(p.applicable_model_types || []).map(t => (
                      <span key={t} className={`text-[10px] px-1.5 py-0.5 rounded-full border font-bold ${typeBadgeCls(t)}`}>{modelTypeLabel(t)}</span>
                    ))}
                    <span className="text-[10px] text-slate-400 font-mono ml-auto">v{p.version ?? 1}</span>
                  </div>
                </button>
              ))}
              {prompts.length === 0 && (
                <p className="text-xs text-slate-400 py-8 text-center">暂无 Prompt 模板</p>
              )}
            </div>
            )}
          </div>
        </div>

        {/* Right: Detail Panel */}
        <div className="flex-1 min-w-0">
          {!selectedId && (
            <div className="relative rounded-2xl glass-panel top-accent p-16 text-center">
              <div className="w-16 h-16 rounded-2xl bg-slate-100 border border-slate-200 flex items-center justify-center mx-auto mb-5">
                <svg className="w-7 h-7 text-slate-300" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" /></svg>
              </div>
              <p className="text-sm text-slate-400">从左侧选择 Prompt 模板查看详情</p>
            </div>
          )}

          {loadingDetail && selectedId && (
            <div className="relative rounded-2xl glass-panel top-accent p-16 text-center">
              <div className="w-8 h-8 rounded-full border-2 border-cyan-500 border-t-transparent animate-spin mx-auto" />
              <p className="text-sm text-slate-400 mt-4">加载中...</p>
            </div>
          )}

          {selectedData && !loadingDetail && (
            <div className="space-y-4">
              {/* Header */}
              <div className="relative rounded-2xl glass-panel top-accent p-5">
                <div className="flex items-start justify-between">
                  <div>
                    <h2 className="text-lg font-bold text-slate-700">{selectedData.name}</h2>
                    <p className="text-sm text-slate-500 mt-1">{selectedData.description}</p>
                    <div className="flex items-center gap-2 mt-3 flex-wrap">
                      {selectedData.applicable_model_types.map(t => (
                        <span key={t} className={`text-[10px] px-2 py-0.5 rounded-full border font-bold ${typeBadgeCls(t)}`}>{modelTypeLabel(t)}</span>
                      ))}
                      <span className={`text-[10px] px-2 py-0.5 rounded-full border font-bold ${selectedData.requires_judge ? 'text-purple-600 bg-purple-50 border-purple-200' : 'text-slate-500 bg-slate-50 border-slate-200'}`}>
                        {selectedData.requires_judge ? '需要 Judge' : '无需 Judge'}
                      </span>
                      <span className="text-[10px] text-slate-400 font-mono">当前版本: v{selectedData.current_version}</span>
                    </div>
                  </div>
                  <button
                    onClick={() => {
                      const latest = selectedData.versions[selectedData.versions.length - 1];
                      setNewVerSystem(latest?.system_prompt || '');
                      setNewVerTemplate(latest?.user_prompt_template || '');
                      setNewVerSchema(latest?.score_schema ? JSON.stringify(latest.score_schema, null, 2) : '');
                      setShowNewVersion(true);
                    }}
                    className="inline-flex items-center gap-1.5 px-3.5 py-2 bg-white border border-cyan-200 text-cyan-600 rounded-xl text-xs font-bold hover:bg-cyan-50 transition-all shrink-0"
                  >
                    <svg className="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 4v16m8-8H4" /></svg>
                    新版本
                  </button>
                </div>
              </div>

              {/* Version History */}
              <div className="relative rounded-2xl glass-panel top-accent p-5">
                <h3 className="text-sm font-bold text-slate-700 mb-4 flex items-center gap-2">
                  <span className="w-1.5 h-4 bg-cyan-400 rounded-full" />
                  版本历史 ({selectedData.versions.length})
                </h3>
                <div className="space-y-2">
                  {[...selectedData.versions].reverse().map(v => (
                    <div key={v.version} className={`rounded-xl border-2 transition-all ${
                      expandedVersion === v.version ? 'border-cyan-200 bg-cyan-50/30' : 'border-slate-200 bg-white'
                    }`}>
                      <button
                        onClick={() => setExpandedVersion(expandedVersion === v.version ? null : v.version)}
                        className="w-full flex items-center justify-between p-4 text-left"
                      >
                        <div className="flex items-center gap-3">
                          <span className={`w-8 h-8 rounded-lg flex items-center justify-center text-xs font-black ${
                            v.version === selectedData.current_version
                              ? 'bg-cyan-500 text-white'
                              : 'bg-slate-100 text-slate-500'
                          }`}>v{v.version}</span>
                          <div>
                            <div className="text-sm font-bold text-slate-700">{v.name}</div>
                            <div className="text-[10px] text-slate-400 mt-0.5">{new Date(v.created_at).toLocaleString('zh-CN', { timeZone: 'Asia/Shanghai' })}</div>
                          </div>
                        </div>
                        <svg className={`w-4 h-4 text-slate-400 transition-transform ${expandedVersion === v.version ? 'rotate-180' : ''}`} fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 9l-7 7-7-7" /></svg>
                      </button>
                      {expandedVersion === v.version && (
                        <div className="px-4 pb-4 space-y-3 border-t border-cyan-100 pt-4 mx-4">
                          <div>
                            <div className="text-[10px] font-bold text-slate-400 uppercase tracking-wider mb-1.5">System Prompt</div>
                            <pre className="text-xs text-slate-600 bg-slate-100 rounded-lg p-3 whitespace-pre-wrap font-mono border border-slate-200">{v.system_prompt}</pre>
                          </div>
                          {v.user_prompt_template && (
                            <div>
                              <div className="text-[10px] font-bold text-slate-400 uppercase tracking-wider mb-1.5">User Prompt 模板</div>
                              <pre className="text-xs text-slate-600 bg-slate-100 rounded-lg p-3 whitespace-pre-wrap font-mono border border-slate-200">{v.user_prompt_template}</pre>
                            </div>
                          )}
                          {v.score_schema && Object.keys(v.score_schema).length > 0 && (
                            <div>
                              <div className="text-[10px] font-bold text-slate-400 uppercase tracking-wider mb-1.5">评分维度</div>
                              <pre className="text-xs text-slate-600 bg-slate-100 rounded-lg p-3 whitespace-pre-wrap font-mono border border-slate-200">{JSON.stringify(v.score_schema, null, 2)}</pre>
                            </div>
                          )}
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              </div>
            </div>
          )}
        </div>
      </div>

      {/* New Version Modal */}
      {showNewVersion && (
        <div className="fixed inset-0 z-50 flex items-center justify-center" style={{ background: 'rgba(15,23,42,0.4)', backdropFilter: 'blur(4px)' }}>
          <div className="bg-white rounded-2xl shadow-2xl border border-slate-200 w-full max-w-2xl mx-4 max-h-[85vh] overflow-y-auto p-6 space-y-4">
            <h3 className="text-lg font-bold text-slate-700">创建新版本 — {selectedData?.name}</h3>
            <div>
              <label className="block text-[11px] font-bold text-slate-400 mb-1.5 uppercase tracking-wider">System Prompt</label>
              <textarea className="w-full px-3.5 py-2.5 bg-white border border-slate-200 rounded-xl text-sm text-slate-700 font-mono placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-cyan-500/20 focus:border-cyan-500/40 transition-all" rows={4} value={newVerSystem} onChange={e => setNewVerSystem(e.target.value)} placeholder="系统提示词..." />
            </div>
            <div>
              <label className="block text-[11px] font-bold text-slate-400 mb-1.5 uppercase tracking-wider">User Prompt 模板</label>
              <textarea className="w-full px-3.5 py-2.5 bg-white border border-slate-200 rounded-xl text-sm text-slate-700 font-mono placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-cyan-500/20 focus:border-cyan-500/40 transition-all" rows={3} value={newVerTemplate} onChange={e => setNewVerTemplate(e.target.value)} placeholder="用户提示词模板（支持 {input}, {prediction}, {reference} 等变量）" />
            </div>
            <div>
              <label className="block text-[11px] font-bold text-slate-400 mb-1.5 uppercase tracking-wider">Score Schema (JSON，可选)</label>
              <textarea className="w-full px-3.5 py-2.5 bg-white border border-slate-200 rounded-xl text-sm text-slate-700 font-mono placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-cyan-500/20 focus:border-cyan-500/40 transition-all" rows={5} value={newVerSchema} onChange={e => setNewVerSchema(e.target.value)} placeholder='{"accuracy": {"type": "number"}, ...}' />
            </div>
            <div className="flex gap-3 justify-end pt-2">
              <button onClick={() => { setShowNewVersion(false); setNewVerSystem(''); setNewVerTemplate(''); setNewVerSchema(''); }} className="px-4 py-2.5 border border-slate-200 rounded-xl text-sm font-bold text-slate-500 hover:bg-slate-50 transition-all">取消</button>
              <button onClick={handleNewVersion} disabled={submitting || !newVerSystem.trim()} className="px-5 py-2.5 bg-gradient-to-r from-cyan-500 to-blue-600 text-white rounded-xl text-sm font-bold shadow-md shadow-cyan-500/20 hover:shadow-cyan-500/35 disabled:opacity-40 transition-all">{submitting ? '创建中...' : '创建版本'}</button>
            </div>
          </div>
        </div>
      )}

      {/* Create Prompt Modal */}
      {showCreate && (
        <div className="fixed inset-0 z-50 flex items-center justify-center" style={{ background: 'rgba(15,23,42,0.4)', backdropFilter: 'blur(4px)' }}>
          <div className="bg-white rounded-2xl shadow-2xl border border-slate-200 w-full max-w-2xl mx-4 max-h-[85vh] overflow-y-auto p-6 space-y-4">
            <h3 className="text-lg font-bold text-slate-700">新建 Prompt 模板</h3>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <label className="block text-[11px] font-bold text-slate-400 mb-1.5 uppercase tracking-wider">名称</label>
                <input className="w-full px-3.5 py-2.5 bg-white border border-slate-200 rounded-xl text-sm text-slate-700 placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-cyan-500/20 focus:border-cyan-500/40 transition-all" value={createName} onChange={e => setCreateName(e.target.value)} placeholder="例如：代码质量评估" />
              </div>
              <div>
                <label className="block text-[11px] font-bold text-slate-400 mb-1.5 uppercase tracking-wider">适用模型类型</label>
                <div className="flex flex-wrap gap-2 mt-1">
                  {['chat', 'reason', 'code'].map(t => (
                    <button
                      key={t}
                      onClick={() => setCreateTypes(p => p.includes(t) ? p.filter(x => x !== t) : [...p, t])}
                      className={`text-[10px] px-2.5 py-1.5 rounded-full border font-bold transition-all ${
                        createTypes.includes(t) ? 'bg-cyan-500 text-white border-cyan-500' : 'bg-white text-slate-400 border-slate-200 hover:border-cyan-300'
                      }`}
                    >{modelTypeLabel(t)}</button>
                  ))}
                </div>
              </div>
            </div>
            <div>
              <label className="block text-[11px] font-bold text-slate-400 mb-1.5 uppercase tracking-wider">描述</label>
              <input className="w-full px-3.5 py-2.5 bg-white border border-slate-200 rounded-xl text-sm text-slate-700 placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-cyan-500/20 focus:border-cyan-500/40 transition-all" value={createDesc} onChange={e => setCreateDesc(e.target.value)} placeholder="简要描述此 Prompt 的用途" />
            </div>
            <label className="flex items-center gap-3 p-3 rounded-xl bg-slate-50 border border-slate-200 cursor-pointer">
              <input type="checkbox" className="w-4 h-4 text-cyan-500 rounded border-slate-300 bg-white focus:ring-cyan-500" checked={createJudge} onChange={e => setCreateJudge(e.target.checked)} />
              <span className="text-sm font-bold text-slate-600">需要 Judge 模型</span>
            </label>
            <div>
              <label className="block text-[11px] font-bold text-slate-400 mb-1.5 uppercase tracking-wider">System Prompt</label>
              <textarea className="w-full px-3.5 py-2.5 bg-white border border-slate-200 rounded-xl text-sm text-slate-700 font-mono placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-cyan-500/20 focus:border-cyan-500/40 transition-all" rows={3} value={createSystem} onChange={e => setCreateSystem(e.target.value)} placeholder="系统提示词..." />
            </div>
            <div>
              <label className="block text-[11px] font-bold text-slate-400 mb-1.5 uppercase tracking-wider">User Prompt 模板</label>
              <textarea className="w-full px-3.5 py-2.5 bg-white border border-slate-200 rounded-xl text-sm text-slate-700 font-mono placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-cyan-500/20 focus:border-cyan-500/40 transition-all" rows={2} value={createTemplate} onChange={e => setCreateTemplate(e.target.value)} placeholder="支持 {input}, {prediction}, {reference} 等变量" />
            </div>
            <div>
              <label className="block text-[11px] font-bold text-slate-400 mb-1.5 uppercase tracking-wider">Score Schema (JSON，可选)</label>
              <textarea className="w-full px-3.5 py-2.5 bg-white border border-slate-200 rounded-xl text-sm text-slate-700 font-mono placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-cyan-500/20 focus:border-cyan-500/40 transition-all" rows={4} value={createSchema} onChange={e => setCreateSchema(e.target.value)} placeholder='{"accuracy": {"type": "number"}, "completeness": {"type": "number"}}' />
            </div>
            <div className="flex gap-3 justify-end pt-2">
              <button onClick={() => { setShowCreate(false); setCreateName(''); setCreateDesc(''); setCreateTypes(['chat']); setCreateJudge(true); setCreateSystem(''); setCreateTemplate(''); setCreateSchema(''); }} className="px-4 py-2.5 border border-slate-200 rounded-xl text-sm font-bold text-slate-500 hover:bg-slate-50 transition-all">取消</button>
              <button onClick={handleCreate} disabled={submitting || !createName.trim() || !createSystem.trim()} className="px-5 py-2.5 bg-gradient-to-r from-cyan-500 to-blue-600 text-white rounded-xl text-sm font-bold shadow-md shadow-cyan-500/20 hover:shadow-cyan-500/35 disabled:opacity-40 transition-all">{submitting ? '创建中...' : '创建模板'}</button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
