import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { listModels, listDatasets, listMetrics, listPrompts, createTask, getDatasetConfigs } from '../api/client';

const STEPS = ['选择被测模型', '选择 Judge 模型', '选择数据集', '选择指标与 Prompt', '确认提交'];

export default function Wizard() {
  const [step, setStep] = useState(0);
  const navigate = useNavigate();

  const [targetModels, setTargetModels] = useState<any[]>([]);
  const [judgeModels, setJudgeModels] = useState<any[]>([]);
  const [datasets, setDatasets] = useState<any[]>([]);
  const [metrics, setMetrics] = useState<any[]>([]);
  const [prompts, setPrompts] = useState<any[]>([]);

  const [selTarget, setSelTarget] = useState<number | null>(null);
  const [selJudge, setSelJudge] = useState<number | null>(null);
  const [selDataset, setSelDataset] = useState('');
  const [datasetSplits, setDatasetSplits] = useState<string[]>(['test']);
  const [datasetSplit, setDatasetSplit] = useState('test');
  const [sampleStrategy, setSampleStrategy] = useState('all');
  const [sampleSize, setSampleSize] = useState<number | undefined>(undefined);
  const [selMetrics, setSelMetrics] = useState<string[]>([]);
  const [selPrompts, setSelPrompts] = useState<string[]>([]);
  const [enableAnalysis, setEnableAnalysis] = useState(false);
  const [fewShotEnabled, setFewShotEnabled] = useState(false);
  const [fewShotExamples, setFewShotExamples] = useState<{user: string; assistant: string}[]>([{user: '', assistant: ''}]);
  const [submitting, setSubmitting] = useState(false);
  const [selSubset, setSelSubset] = useState('');
  const [subsetConfigs, setSubsetConfigs] = useState<string[]>([]);

  useEffect(() => {
    listModels('target').then(r => setTargetModels(r.data));
    listModels('judge').then(r => setJudgeModels(r.data));
  }, []);

  useEffect(() => {
    if (step === 2 && selTarget) {
      const m = targetModels.find(x => x.id === selTarget);
      if (m) listDatasets(m.model_type).then(r => {
        const data = r.data || [];
        setDatasets(data);
        const cur = data.find((d: any) => d.name === selDataset);
        if (cur && !cur.applicable) setSelDataset('');
      });
    }
  }, [step, selTarget]);

  useEffect(() => {
    if (step === 3 && selTarget) {
      const m = targetModels.find(x => x.id === selTarget);
      if (m) {
        listMetrics(m.model_type).then(r => {
          const data = r.data || [];
          setMetrics(data);
          const ids = new Set(data.filter((x: any) => x.applicable).map((x: any) => x.metric_id));
          setSelMetrics(prev => prev.filter(id => ids.has(id)));
        });
        listPrompts(m.model_type).then(r => setPrompts(r.data));
      }
    }
  }, [step, selTarget]);

  const toggleMetric = (id: string) => setSelMetrics(p => p.includes(id) ? p.filter(x => x !== id) : [...p, id]);
  const togglePrompt = (id: string) => setSelPrompts(p => p.includes(id) ? p.filter(x => x !== id) : [...p, id]);

  const handleSubmit = async () => {
    if (!selTarget || !selDataset || selMetrics.length === 0) return;
    setSubmitting(true);
    try {
      await createTask({
        model_config_id: selTarget, judge_model_config_id: selJudge,
        dataset_config: { name: selDataset, subset: selSubset || undefined, split: datasetSplit, sample_config: { sample_strategy: sampleStrategy, sample_size: sampleSize, seed: 42 } },
        metric_plugins: selMetrics, judge_prompt_templates: selPrompts, enable_llm_analysis: enableAnalysis,
        few_shot_config: fewShotEnabled && fewShotExamples.some(e => e.user.trim() && e.assistant.trim())
          ? { enabled: true, examples: fewShotExamples.filter(e => e.user.trim() && e.assistant.trim()), strategy: 'prepend' }
          : null,
      });
      alert('评测任务已创建！');
      navigate('/tasks');
    } catch (e: any) { alert(`创建失败: ${e.response?.data?.detail || e.message}`); }
    finally { setSubmitting(false); }
  };

  const canNext = () => {
    if (step === 0) return selTarget !== null;
    if (step === 1) return true;
    if (step === 2) return selDataset !== '';
    if (step === 3) return selMetrics.length > 0;
    return true;
  };

  const stepIndicator = (i: number) => {
    const isActive = i === step;
    const isDone = i < step;
    return (
      <div className={`w-10 h-10 rounded-full flex items-center justify-center text-sm font-bold transition-all duration-500 ${
        isActive ? 'bg-gradient-to-br from-cyan-500 to-blue-600 text-white shadow-lg shadow-cyan-500/30 scale-110' :
        isDone    ? 'bg-cyan-50 text-cyan-600 border border-cyan-200' :
                     'bg-slate-200 text-slate-400 border border-slate-300'
      }`}>
        {isDone ? <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 13l4 4L19 7" /></svg> : i + 1}
      </div>
    );
  };

  const cardCls = (active: boolean, disabled = false) => `p-5 rounded-2xl border-2 transition-all duration-300 ${
    disabled ? 'border-slate-200 bg-slate-50 opacity-50 cursor-not-allowed' :
    active   ? 'border-cyan-200 bg-cyan-50 shadow-lg shadow-cyan-500/10 cursor-pointer' :
               'border-slate-200 bg-white hover:border-cyan-300 hover:bg-cyan-50 cursor-pointer'
  }`;

  return (
    <div className="space-y-6">
      <div className="fade-in-up">
        <h1 className="text-3xl font-black text-slate-800 tracking-tight"><span className="neon-text">评测向导</span></h1>
        <p className="text-sm text-slate-500 mt-1">五步完成模型评测配置</p>
      </div>

      {/* 步骤条 */}
      <div className="relative rounded-2xl glass-panel top-accent p-5 overflow-x-auto fade-in-up" style={{ animationDelay: '0.1s' }}>
        <div className="flex items-center gap-1 min-w-max">
          {STEPS.map((s, i) => (
            <div key={i} className="flex items-center gap-2 shrink-0">
              {stepIndicator(i)}
              <span className={`text-sm font-bold whitespace-nowrap transition-colors duration-300 ${i === step ? 'text-cyan-600 neon-text' : i < step ? 'text-cyan-500/70' : 'text-slate-400'}`}>{s}</span>
              {i < STEPS.length - 1 && (
                <div className="flex items-center gap-1 mx-2">
                  <div className={`w-5 h-0.5 rounded-full transition-colors duration-500 ${i < step ? 'bg-cyan-500/60' : 'bg-slate-200'}`} />
                  {i < step && <div className="w-2 h-2 rounded-full bg-cyan-400" style={{ animation: 'blink-dot 1s ease-in-out infinite' }} />}
                </div>
              )}
            </div>
          ))}
        </div>
      </div>

      {/* 步骤内容 */}
      <div className="relative rounded-2xl glass-panel top-accent p-6 overflow-hidden fade-in-up" style={{ animationDelay: '0.15s' }}>
        {step === 0 && (
          <div className="space-y-4">
            <h2 className="text-lg font-bold text-slate-700 flex items-center gap-2">
              <span className="w-1.5 h-5 bg-cyan-400 rounded-full" />
              选择被测模型
            </h2>
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
              {targetModels.map(m => (
                <div key={m.id} onClick={() => setSelTarget(m.id)} className={cardCls(selTarget === m.id)}>
                  <div className="font-bold text-slate-700">{m.name}</div>
                  <div className="text-xs text-slate-500 mt-1.5 font-medium">{m.model_type} · {m.adapter_type}</div>
                  <div className="text-xs text-slate-400 truncate mt-1 font-mono">{m.api_base}</div>
                </div>
              ))}
              {targetModels.length === 0 && (
                <div className="col-span-full text-center py-12">
                  <div className="w-12 h-12 rounded-2xl bg-slate-100 border border-slate-200 flex items-center justify-center mx-auto mb-3">
                    <svg className="w-5 h-5 text-slate-300" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 11H5m14 0a2 2 0 012 2v6a2 2 0 01-2 2H5a2 2 0 01-2-2v-6a2 2 0 012-2m14 0V9a2 2 0 00-2-2M5 11V9a2 2 0 012-2m0 0V5a2 2 0 012-2h6a2 2 0 012 2v2M7 7h10" /></svg>
                  </div>
                  <p className="text-sm text-slate-400">请先前往「模型管理」添加被测模型</p>
                </div>
              )}
            </div>
          </div>
        )}

        {step === 1 && (
          <div className="space-y-4">
            <h2 className="text-lg font-bold text-slate-700 flex items-center gap-2">
              <span className="w-1.5 h-5 bg-cyan-400 rounded-full" />
              选择 Judge 模型（可选）
            </h2>
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
              {judgeModels.map(m => (
                <div key={m.id} onClick={() => setSelJudge(m.id)} className={cardCls(selJudge === m.id)}>
                  <div className="font-bold text-slate-700">{m.name}</div>
                  <div className="text-xs text-slate-500 mt-1.5 font-medium">{m.model_type} · {m.adapter_type}</div>
                </div>
              ))}
              <div onClick={() => setSelJudge(null)} className={cardCls(selJudge === null)}>
                <div className="font-bold text-slate-600">不使用 Judge 模型</div>
                <div className="text-xs text-slate-400 mt-1.5">仅使用自动指标，跳过 LLM-as-Judge</div>
              </div>
              {judgeModels.length === 0 && (
                <div className="col-span-full text-center py-12">
                  <p className="text-sm text-slate-400">暂无 Judge 模型配置，可选择「不使用」或先前往「模型管理」添加</p>
                </div>
              )}
            </div>
          </div>
        )}

        {step === 2 && (
          <div className="space-y-5">
            <h2 className="text-lg font-bold text-slate-700 flex items-center gap-2">
              <span className="w-1.5 h-5 bg-cyan-400 rounded-full" />
              选择数据集
            </h2>
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
              {datasets.map(d => (
                <div
                  key={d.name}
                  onClick={() => { if (!d.applicable) return; setSelDataset(d.name); const s = d.splits || ['test']; setDatasetSplits(s); setDatasetSplit(s[0] || 'test'); setSelSubset(''); setSubsetConfigs([]); if (d.requires_subset) { getDatasetConfigs(d.name).then(r => { const configs = r.data?.configs || []; setSubsetConfigs(configs); if (configs.length > 0) setSelSubset(configs[0]); }).catch(() => {}); } }}
                  className={cardCls(selDataset === d.name, !d.applicable)}
                >
                  <div className="flex items-center justify-between">
                    <div className={`font-bold ${d.applicable ? 'text-slate-700' : 'text-slate-400'}`}>{d.name}</div>
                    {!d.applicable && <span className="text-[10px] text-slate-400 bg-slate-100 px-2 py-0.5 rounded-full border border-slate-200 font-bold">不适用</span>}
                  </div>
                  <div className={`text-xs mt-1.5 leading-relaxed ${d.applicable ? 'text-slate-500' : 'text-slate-400'}`}>{d.description}</div>
                  <div className={`text-xs mt-2 font-mono ${d.applicable ? 'text-slate-400' : 'text-slate-400'}`}>来源: {d.source} · splits: {(d.splits || []).join('/')}</div>
                  {!d.applicable && d.model_types && <div className="text-xs text-slate-400 mt-1.5">适用于: {d.model_types.join(', ')}</div>}
                </div>
              ))}
              {datasets.length === 0 && <div className="col-span-full text-center py-12"><p className="text-sm text-slate-400">暂无可用的数据集</p></div>}
            </div>
            {subsetConfigs.length > 0 && (
              <div className="p-4 bg-amber-50 border border-amber-200 rounded-xl">
                <label className="block text-[11px] font-bold text-amber-700 mb-1.5 uppercase tracking-wider">
                  ⚠ 此数据集需要选择子集（如学科）
                </label>
                <select className="w-full px-3.5 py-2.5 bg-white border border-amber-300 rounded-xl text-sm text-slate-700 focus:outline-none focus:ring-2 focus:ring-amber-500/20 focus:border-amber-500/40"
                  value={selSubset} onChange={e => setSelSubset(e.target.value)}>
                  {subsetConfigs.map(c => <option key={c} value={c}>{c}</option>)}
                </select>
              </div>
            )}
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 pt-5 border-t border-slate-200">
              <div><label className="block text-[11px] font-bold text-slate-400 mb-1.5 uppercase tracking-wider">数据切分</label><select className="w-full px-3.5 py-2.5 bg-white border border-slate-200 rounded-xl text-sm text-slate-700 focus:outline-none focus:ring-2 focus:ring-cyan-500/20 focus:border-cyan-500/40" value={datasetSplit} onChange={e => setDatasetSplit(e.target.value)}>{datasetSplits.map(s => <option key={s} value={s}>{s}</option>)}</select></div>
              <div><label className="block text-[11px] font-bold text-slate-400 mb-1.5 uppercase tracking-wider">采样策略</label><select className="w-full px-3.5 py-2.5 bg-white border border-slate-200 rounded-xl text-sm text-slate-700 focus:outline-none focus:ring-2 focus:ring-cyan-500/20 focus:border-cyan-500/40" value={sampleStrategy} onChange={e => setSampleStrategy(e.target.value)}><option value="all">全部</option><option value="random">随机采样</option><option value="stratified">分层采样</option></select></div>
              <div><label className="block text-[11px] font-bold text-slate-400 mb-1.5 uppercase tracking-wider">采样数量（留空则上限10000）</label><input type="number" className="w-full px-3.5 py-2.5 bg-white border border-slate-200 rounded-xl text-sm text-slate-700 placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-cyan-500/20 focus:border-cyan-500/40" value={sampleSize || ''} onChange={e => setSampleSize(e.target.value ? parseInt(e.target.value) : undefined)} placeholder="例如：1000" /></div>
            </div>
          </div>
        )}

        {step === 3 && (
          <div className="space-y-5">
            <h2 className="text-lg font-bold text-slate-700 flex items-center gap-2">
              <span className="w-1.5 h-5 bg-cyan-400 rounded-full" />
              选择指标与 Prompt 模板
            </h2>
            <div>
              <h3 className="text-[11px] font-bold text-slate-400 mb-3 uppercase tracking-wider">指标插件（至少选一个）</h3>
              {(() => {
                // 按 subcategory 分组品质指标，其他大类单独显示
                const subCatNames: Record<string, string> = {
                  lexical: '文本匹配 (辅助)', accuracy: '准确性', judge: 'LLM-as-Judge 评估',
                  reasoning: '推理深度', diversity: '多样性', robustness: '鲁棒性',
                  calibration: '校准', code: '代码评估', semantic: '语义相似度', multimodal: '多模态',
                };
                const topCatNames: Record<string, string> = {
                  correctness: '📊 正确性指标',
                  similarity: '📏 文本相似度',
                  quality: '📝 文本质量',
                  semantic: '🔤 语义相似度',
                  multimodal: '🖼️ 多模态',
                  rag: '🔍 RAG 检索增强',
                  safety: '🛡️ 安全护栏',
                  efficiency: '⚡ 效率指标（独立维度）',
                  general: '📋 通用指标',
                };
                const grouped: Record<string, any[]> = {};
                metrics.forEach(m => {
                  const topCat = m.category || 'quality';
                  const sub = (m as any).subcategory || '';
                  // 品质指标按子类分组
                  const key = topCat === 'quality' && sub ? `quality::${sub}` : topCat;
                  (grouped[key] = grouped[key] || []).push(m);
                });
                Object.keys(grouped).forEach(k => { grouped[k].sort((a, b) => (a.name || a.metric_id).localeCompare(b.name || b.metric_id)); });
                const order = [
                  'correctness',
                  'similarity',
                  'quality::lexical', 'quality::accuracy', 'quality::judge',
                  'quality::reasoning', 'quality::diversity', 'quality::robustness', 'quality::calibration',
                  'quality::code', 'quality::semantic', 'quality::multimodal',
                  'quality',
                  'semantic',
                  'multimodal',
                  'rag', 'safety', 'efficiency', 'general',
                ];
                return (
                  <div className="space-y-5">
                    {order.filter(cat => grouped[cat]?.length > 0).map(cat => {
                      const isQualitySub = cat.startsWith('quality::');
                      const subKey = isQualitySub ? cat.split('::')[1] : '';
                      const label = isQualitySub ? (subCatNames[subKey] || subKey) : (topCatNames[cat] || cat);
                      const isEfficiency = cat === 'efficiency';
                      return (
                      <div key={cat}>
                        <h4 className={`text-xs font-bold mb-2 uppercase tracking-wider flex items-center gap-2 ${isEfficiency ? 'text-amber-600' : 'text-cyan-600'}`}>
                          <span className={`w-1.5 h-1.5 rounded-full ${isEfficiency ? 'bg-amber-500' : 'bg-cyan-500'}`} />
                          {label}
                          {isEfficiency && <span className="text-[9px] text-amber-400 font-normal lowercase tracking-normal">(不与品质混合评分)</span>}
                        </h4>
                        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
                          {grouped[cat].map(m => (
                            <label key={m.metric_id} className={`flex items-start gap-3 p-4 rounded-2xl border-2 transition-all ${
                              m.applicable
                                ? selMetrics.includes(m.metric_id) ? 'border-cyan-200 bg-cyan-50 shadow-sm shadow-cyan-500/10 cursor-pointer' : 'border-slate-200 bg-white hover:border-cyan-300 cursor-pointer'
                                : 'border-slate-200 bg-slate-50 opacity-50 cursor-not-allowed'
                            }`}>
                              <input type="checkbox" className="mt-1 w-4 h-4 text-cyan-500 rounded border-slate-300 bg-white focus:ring-cyan-500 disabled:opacity-30" checked={selMetrics.includes(m.metric_id)} onChange={() => m.applicable && toggleMetric(m.metric_id)} disabled={!m.applicable} />
                              <div className="flex-1 min-w-0">
                                <div className="flex items-center justify-between">
                                  <div className={`text-sm font-bold ${m.applicable ? 'text-slate-700' : 'text-slate-400'}`}>{m.name || m.metric_id}</div>
                                  {!m.applicable && <span className="text-[10px] text-slate-400 bg-slate-100 px-2 py-0.5 rounded-full border border-slate-200 font-bold shrink-0 ml-2">不适用</span>}
                                </div>
                                <div className={`text-xs mt-0.5 whitespace-pre-line ${m.applicable ? 'text-slate-500' : 'text-slate-400'}`}>{m.description || '无描述'}</div>
                                <div className="flex items-center gap-2 mt-1.5 flex-wrap">
                                  {m.requires_judge && <span className={`text-[10px] px-2 py-0.5 rounded-full border font-bold ${m.applicable ? 'text-purple-600 bg-purple-50 border-purple-200' : 'text-slate-400 bg-slate-100 border-slate-200'}`}>需要 Judge</span>}
                                  {!m.applicable && m.applicable_model_types && <span className="text-[10px] text-slate-400">适用于: {m.applicable_model_types.join(', ')}</span>}
                                </div>
                              </div>
                            </label>
                          ))}
                        </div>
                      </div>
                    );
                    })}
                    {metrics.length === 0 && <p className="text-slate-400 text-sm py-8 text-center">暂无可用的指标插件</p>}
                  </div>
                );
              })()}
            </div>
            {prompts.length > 0 && (
              <div className="pt-5 border-t border-slate-200">
                <h3 className="text-[11px] font-bold text-slate-400 mb-3 uppercase tracking-wider">Judge Prompt 模板（可选）</h3>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  {prompts.map(p => (
                    <label key={p.id} className={`flex items-start gap-3 p-4 rounded-2xl border-2 transition-all cursor-pointer ${
                      selPrompts.includes(p.id) ? 'border-cyan-200 bg-cyan-50 shadow-sm shadow-cyan-500/10' : 'border-slate-200 bg-white hover:border-cyan-300'
                    }`}>
                      <input type="checkbox" className="mt-1 w-4 h-4 text-cyan-500 rounded border-slate-300 bg-white focus:ring-cyan-500" checked={selPrompts.includes(p.id)} onChange={() => togglePrompt(p.id)} />
                      <div>
                        <div className="text-sm font-bold text-slate-700">{p.name}</div>
                        <div className="text-xs text-slate-500 mt-0.5">{p.description || ''}</div>
                      </div>
                    </label>
                  ))}
                </div>
              </div>
            )}
            <label className={`flex items-center gap-3 pt-2 p-4 rounded-2xl border-2 transition-all cursor-pointer ${
              enableAnalysis ? 'border-cyan-200 bg-cyan-50 shadow-sm shadow-cyan-500/10' : 'border-slate-200 bg-white hover:border-cyan-300'
            }`}>
              <input type="checkbox" className="w-4 h-4 text-cyan-500 rounded border-slate-300 bg-white focus:ring-cyan-500" checked={enableAnalysis} onChange={e => setEnableAnalysis(e.target.checked)} />
              <span className="text-sm font-bold text-slate-600">启用 LLM 分析报告（需要 Judge 模型）</span>
            </label>

            {/* Few-shot 配置 */}
            <div className={`rounded-2xl border-2 transition-all ${fewShotEnabled ? 'border-cyan-200 bg-cyan-50/50' : 'border-slate-200 bg-white'}`}>
              <label className="flex items-center gap-3 p-4 cursor-pointer">
                <input type="checkbox" className="w-4 h-4 text-cyan-500 rounded border-slate-300 bg-white focus:ring-cyan-500" checked={fewShotEnabled} onChange={e => setFewShotEnabled(e.target.checked)} />
                <span className="text-sm font-bold text-slate-600">启用 Few-shot 提示</span>
                <span className="text-xs text-slate-400 ml-auto">在评测 prompt 前注入示例</span>
              </label>
              {fewShotEnabled && (
                <div className="px-4 pb-4 space-y-3">
                  {fewShotExamples.map((ex, i) => (
                    <div key={i} className="grid grid-cols-[1fr_1fr_auto] gap-2 items-start">
                      <div>
                        <label className="block text-[10px] font-bold text-slate-400 mb-1 uppercase">User {i + 1}</label>
                        <textarea rows={2} className="w-full px-3 py-2 bg-white border border-slate-200 rounded-lg text-xs text-slate-700 placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-cyan-500/20 focus:border-cyan-500/40 resize-none" placeholder="示例问题..." value={ex.user} onChange={e => { const n = [...fewShotExamples]; n[i] = {...n[i], user: e.target.value}; setFewShotExamples(n); }} />
                      </div>
                      <div>
                        <label className="block text-[10px] font-bold text-slate-400 mb-1 uppercase">Assistant {i + 1}</label>
                        <textarea rows={2} className="w-full px-3 py-2 bg-white border border-slate-200 rounded-lg text-xs text-slate-700 placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-cyan-500/20 focus:border-cyan-500/40 resize-none" placeholder="示例回答..." value={ex.assistant} onChange={e => { const n = [...fewShotExamples]; n[i] = {...n[i], assistant: e.target.value}; setFewShotExamples(n); }} />
                      </div>
                      <button onClick={() => setFewShotExamples(fewShotExamples.filter((_, j) => j !== i))} className="mt-5 p-1.5 text-slate-400 hover:text-rose-500 hover:bg-rose-50 rounded-lg transition-all" title="删除">
                        <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" /></svg>
                      </button>
                    </div>
                  ))}
                  <button onClick={() => setFewShotExamples([...fewShotExamples, {user: '', assistant: ''}])} className="text-xs font-bold text-cyan-600 hover:text-cyan-700 flex items-center gap-1 transition-colors">
                    <svg className="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 4v16m8-8H4" /></svg>
                    添加示例
                  </button>
                </div>
              )}
            </div>
          </div>
        )}

        {step === 4 && (
          <div className="space-y-5">
            <h2 className="text-lg font-bold text-slate-700 flex items-center gap-2">
              <span className="w-1.5 h-5 bg-cyan-400 rounded-full" />
              确认配置
            </h2>
            <div className="bg-slate-100 rounded-2xl p-5 space-y-3 text-sm border border-slate-200">
              {[
                { label: '被测模型', value: targetModels.find(m => m.id === selTarget)?.name || '-' },
                { label: 'Judge 模型', value: judgeModels.find(m => m.id === selJudge)?.name || '不使用' },
                { label: '数据集', value: `${selDataset} (${datasetSplit})` },
                { label: '采样策略', value: `${sampleStrategy} ${sampleSize ? `(${sampleSize}条)` : ''}` },
                { label: '指标', value: selMetrics.join(', ') || '-' },
                { label: 'Prompt 模板', value: selPrompts.join(', ') || '无' },
                { label: 'Few-shot', value: fewShotEnabled ? `${fewShotExamples.filter(e => e.user.trim()).length} 个示例` : '关闭' },
                { label: 'LLM 分析', value: enableAnalysis ? '启用' : '关闭' },
              ].map(item => (
                <div key={item.label} className="flex gap-2">
                  <span className="font-bold text-slate-400 w-24 shrink-0">{item.label}</span>
                  <span className="text-slate-700 font-medium">{item.value}</span>
                </div>
              ))}
            </div>
            <button
              onClick={handleSubmit}
              disabled={submitting}
              className="w-full sm:w-auto inline-flex items-center justify-center gap-2.5 px-8 py-3.5 bg-gradient-to-r from-cyan-500 to-blue-600 text-white rounded-xl text-sm font-bold shadow-lg shadow-cyan-500/25 hover:shadow-cyan-500/40 hover:scale-[1.02] active:scale-[0.98] disabled:opacity-50 transition-all"
            >
              {submitting ? (
                <svg className="animate-spin w-4 h-4" fill="none" viewBox="0 0 24 24"><circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" /><path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z" /></svg>
              ) : (
                <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M13 10V3L4 14h7v7l9-11h-7z" /></svg>
              )}
              {submitting ? '提交中...' : '确认并启动评测'}
            </button>
          </div>
        )}
      </div>

      {/* 导航按钮 */}
      <div className="flex justify-between fade-in-up" style={{ animationDelay: '0.2s' }}>
        <button onClick={() => setStep(Math.max(0, step - 1))} disabled={step === 0} className="inline-flex items-center gap-2 px-5 py-2.5 border border-slate-200 rounded-xl text-sm font-bold text-slate-500 bg-white hover:bg-slate-50 hover:text-slate-700 disabled:opacity-30 transition-all">
          <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M15 19l-7-7 7-7" /></svg>
          上一步
        </button>
        {step < STEPS.length - 1 && (
          <button onClick={() => setStep(Math.min(STEPS.length - 1, step + 1))} disabled={!canNext()} className="inline-flex items-center gap-2 px-5 py-2.5 bg-gradient-to-r from-cyan-500 to-blue-600 text-white rounded-xl text-sm font-bold shadow-md shadow-cyan-500/20 hover:shadow-cyan-500/35 disabled:opacity-30 transition-all">
            下一步
            <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 5l7 7-7 7" /></svg>
          </button>
        )}
      </div>
    </div>
  );
}
