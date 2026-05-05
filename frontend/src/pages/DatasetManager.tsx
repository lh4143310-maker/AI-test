import { useEffect, useState, useRef } from 'react';
import { listDatasets, uploadDataset, getDatasetSamples, deleteDataset } from '../api/client';

interface DatasetMeta {
  name: string; source: string; version?: string; license?: string;
  description: string; model_types: string[]; splits: string[]; applicable: boolean;
}

export default function DatasetManager() {
  const [datasets, setDatasets] = useState<DatasetMeta[]>([]);
  const [loading, setLoading] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);

  // Upload form
  const [uploadName, setUploadName] = useState('');
  const [uploadDesc, setUploadDesc] = useState('');
  const [uploadTypes, setUploadTypes] = useState<string[]>(['chat']);
  const [uploadSplit, setUploadSplit] = useState('test');
  const [uploadFile, setUploadFile] = useState<File | null>(null);
  const [uploading, setUploading] = useState(false);
  const [uploadMsg, setUploadMsg] = useState('');

  // Preview
  const [previewName, setPreviewName] = useState<string | null>(null);
  const [previewSamples, setPreviewSamples] = useState<any[]>([]);
  const [previewTotal, setPreviewTotal] = useState(0);
  const [previewLoading, setPreviewLoading] = useState(false);

  useEffect(() => { listDatasets().then(r => setDatasets(r.data)); }, []);

  const refresh = () => listDatasets().then(r => setDatasets(r.data));

  const handleUpload = async () => {
    if (!uploadFile || !uploadName.trim()) return;
    setUploading(true);
    setUploadMsg('');
    try {
      const fd = new FormData();
      fd.append('file', uploadFile);
      fd.append('name', uploadName);
      fd.append('description', uploadDesc);
      fd.append('model_types', uploadTypes.join(','));
      fd.append('split', uploadSplit);
      const r = await uploadDataset(fd);
      setUploadMsg(`上传成功！共 ${r.data.sample_count} 条样本`);
      setUploadName(''); setUploadDesc(''); setUploadFile(null);
      if (fileRef.current) fileRef.current.value = '';
      refresh();
    } catch (e: any) {
      setUploadMsg(`上传失败: ${e.response?.data?.detail || e.message}`);
    } finally { setUploading(false); }
  };

  const handlePreview = async (name: string) => {
    setPreviewName(name);
    setPreviewLoading(true);
    try {
      const r = await getDatasetSamples(name, 'test', 30, 0);
      setPreviewSamples(r.data.samples || []);
      setPreviewTotal(r.data.total || 0);
    } catch { setPreviewSamples([]); setPreviewTotal(0); }
    finally { setPreviewLoading(false); }
  };

  const handleDelete = async (name: string) => {
    if (!confirm(`确定要删除数据集「${name}」吗？`)) return;
    try {
      await deleteDataset(name);
      refresh();
      if (previewName === name) setPreviewName(null);
    } catch (e: any) { alert(`删除失败: ${e.response?.data?.detail || e.message}`); }
  };

  const modelTypeLabel = (t: string) =>
    ({ chat: '对话', reason: '推理', code: '代码', embedding: '嵌入', multimodal: '多模态' } as Record<string, string>)[t] || t;

  const typeBadgeCls = (t: string) => {
    const m: Record<string, string> = {
      chat: 'bg-cyan-50 text-cyan-600 border-cyan-200',
      reason: 'bg-purple-50 text-purple-600 border-purple-200',
      code: 'bg-emerald-50 text-emerald-600 border-emerald-200',
      embedding: 'bg-amber-50 text-amber-600 border-amber-200',
      multimodal: 'bg-rose-50 text-rose-600 border-rose-200',
    };
    return m[t] || 'bg-slate-50 text-slate-500 border-slate-200';
  };

  const isUploaded = (ds: DatasetMeta) => ds.source.includes('用户上传') || ds.source.includes('手动上传');

  return (
    <div className="space-y-6">
      <div className="fade-in-up">
        <h1 className="text-3xl font-black text-slate-800 tracking-tight"><span className="neon-text">数据集管理</span></h1>
        <p className="text-sm text-slate-500 mt-1">管理评测数据集，支持 Excel / CSV / JSON / JSONL 上传</p>
      </div>

      {/* Upload Section */}
      <div className="relative rounded-2xl glass-panel top-accent p-5 overflow-hidden fade-in-up" style={{ animationDelay: '0.1s' }}>
        <h2 className="text-sm font-bold text-slate-700 mb-4 flex items-center gap-2">
          <span className="w-1.5 h-4 bg-cyan-400 rounded-full" />
          上传新数据集
        </h2>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
          <div>
            <label className="block text-[11px] font-bold text-slate-400 mb-1.5 uppercase tracking-wider">数据集名称</label>
            <input className="w-full px-3.5 py-2.5 bg-white border border-slate-200 rounded-xl text-sm text-slate-700 placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-cyan-500/20 focus:border-cyan-500/40 transition-all" value={uploadName} onChange={e => setUploadName(e.target.value)} placeholder="例如：自定义客服对话测试集" />
          </div>
          <div>
            <label className="block text-[11px] font-bold text-slate-400 mb-1.5 uppercase tracking-wider">选择文件</label>
            <input ref={fileRef} type="file" accept=".csv,.xlsx,.xls,.json,.jsonl" className="w-full px-3.5 py-2.5 bg-white border border-slate-200 rounded-xl text-sm text-slate-700 file:mr-3 file:py-1.5 file:px-3 file:rounded-lg file:border-0 file:text-xs file:font-bold file:bg-cyan-50 file:text-cyan-600 hover:file:bg-cyan-100 transition-all" onChange={e => setUploadFile(e.target.files?.[0] || null)} />
            <p className="text-[10px] text-slate-400 mt-1">支持 .csv / .xlsx / .xls / .json / .jsonl，列名需包含 input/question + reference/answer</p>
          </div>
          <div>
            <label className="block text-[11px] font-bold text-slate-400 mb-1.5 uppercase tracking-wider">描述（可选）</label>
            <input className="w-full px-3.5 py-2.5 bg-white border border-slate-200 rounded-xl text-sm text-slate-700 placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-cyan-500/20 focus:border-cyan-500/40 transition-all" value={uploadDesc} onChange={e => setUploadDesc(e.target.value)} placeholder="简要描述此数据集" />
          </div>
        </div>
        <div className="flex items-center gap-4 mt-4 flex-wrap">
          <div>
            <label className="block text-[11px] font-bold text-slate-400 mb-1.5 uppercase tracking-wider">适用模型类型</label>
            <div className="flex gap-1.5">
              {['chat', 'reason', 'code'].map(t => (
                <button key={t} onClick={() => setUploadTypes(p => p.includes(t) ? p.filter(x => x !== t) : [...p, t])}
                  className={`text-[10px] px-2.5 py-1.5 rounded-full border font-bold transition-all ${
                    uploadTypes.includes(t) ? 'bg-cyan-500 text-white border-cyan-500' : 'bg-white text-slate-400 border-slate-200 hover:border-cyan-300'
                  }`}>{modelTypeLabel(t)}</button>
              ))}
            </div>
          </div>
          <div>
            <label className="block text-[11px] font-bold text-slate-400 mb-1.5 uppercase tracking-wider">数据切分</label>
            <select className="px-3.5 py-2.5 bg-white border border-slate-200 rounded-xl text-sm text-slate-700 focus:outline-none focus:ring-2 focus:ring-cyan-500/20 focus:border-cyan-500/40" value={uploadSplit} onChange={e => setUploadSplit(e.target.value)}>
              <option value="test">test</option>
              <option value="train">train</option>
              <option value="validation">validation</option>
            </select>
          </div>
          <div className="self-end">
            <button onClick={handleUpload} disabled={uploading || !uploadName.trim() || !uploadFile}
              className="inline-flex items-center gap-2 px-5 py-2.5 bg-gradient-to-r from-cyan-500 to-blue-600 text-white rounded-xl text-sm font-bold shadow-md shadow-cyan-500/20 hover:shadow-cyan-500/35 disabled:opacity-40 transition-all">
              {uploading ? '上传中...' : '上传数据集'}
            </button>
          </div>
        </div>
        {uploadMsg && (
          <div className={`mt-3 p-3 rounded-xl text-sm font-medium border ${uploadMsg.includes('失败') ? 'bg-rose-50 text-rose-600 border-rose-200' : 'bg-emerald-50 text-emerald-600 border-emerald-200'}`}>
            {uploadMsg}
          </div>
        )}
      </div>

      {/* Datasets List */}
      <div className="relative rounded-2xl glass-panel top-accent p-5 overflow-hidden fade-in-up" style={{ animationDelay: '0.15s' }}>
        <h2 className="text-sm font-bold text-slate-700 mb-4 flex items-center gap-2">
          <span className="w-1.5 h-4 bg-cyan-400 rounded-full" />
          数据集列表 ({datasets.length})
        </h2>
        <div className="overflow-x-auto">
          <table className="min-w-full text-sm">
            <thead>
              <tr className="bg-slate-50">
                <th className="px-4 py-3 text-left text-[11px] font-bold text-slate-400 uppercase tracking-wider">名称</th>
                <th className="px-4 py-3 text-left text-[11px] font-bold text-slate-400 uppercase tracking-wider">来源</th>
                <th className="px-4 py-3 text-left text-[11px] font-bold text-slate-400 uppercase tracking-wider">模型类型</th>
                <th className="px-4 py-3 text-left text-[11px] font-bold text-slate-400 uppercase tracking-wider">描述</th>
                <th className="px-4 py-3 text-right text-[11px] font-bold text-slate-400 uppercase tracking-wider">操作</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {datasets.map(ds => (
                <tr key={ds.name} className={`hover:bg-slate-50 transition-colors ${isUploaded(ds) ? 'bg-cyan-50/30' : ''}`}>
                  <td className="px-4 py-3">
                    <span className="font-bold text-slate-700">{ds.name}</span>
                    {isUploaded(ds) && <span className="ml-2 text-[10px] bg-cyan-100 text-cyan-600 px-1.5 py-0.5 rounded-full border border-cyan-200 font-bold">自定义</span>}
                  </td>
                  <td className="px-4 py-3 text-xs text-slate-400 font-mono max-w-[180px] truncate">{ds.source}</td>
                  <td className="px-4 py-3">
                    <div className="flex gap-1 flex-wrap">
                      {ds.model_types.map(t => (
                        <span key={t} className={`text-[10px] px-1.5 py-0.5 rounded-full border font-bold ${typeBadgeCls(t)}`}>{modelTypeLabel(t)}</span>
                      ))}
                    </div>
                  </td>
                  <td className="px-4 py-3 text-xs text-slate-500 max-w-[250px] truncate">{ds.description}</td>
                  <td className="px-4 py-3 text-right">
                    <div className="flex items-center justify-end gap-1.5">
                      <button onClick={() => handlePreview(ds.name)} className="text-[10px] px-2 py-1.5 rounded-lg border border-cyan-200 text-cyan-600 bg-cyan-50 hover:bg-cyan-100 font-bold transition-all">预览</button>
                      {isUploaded(ds) && (
                        <button onClick={() => handleDelete(ds.name)} className="text-[10px] px-2 py-1.5 rounded-lg border border-rose-200 text-rose-500 bg-rose-50 hover:bg-rose-100 font-bold transition-all">删除</button>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
              {datasets.length === 0 && (
                <tr><td colSpan={5} className="px-4 py-12 text-center text-sm text-slate-400">暂无数据集</td></tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Preview Panel */}
      {previewName && (
        <div className="relative rounded-2xl glass-panel top-accent p-5 overflow-hidden fade-in-up">
          <div className="flex items-center justify-between mb-4">
            <h3 className="text-sm font-bold text-slate-700 flex items-center gap-2">
              <span className="w-1.5 h-4 bg-cyan-400 rounded-full" />
              预览: {previewName}
              <span className="text-xs text-slate-400 font-normal">({previewTotal} 条样本)</span>
            </h3>
            <button onClick={() => { setPreviewName(null); setPreviewSamples([]); }} className="text-xs text-slate-400 hover:text-slate-600 font-bold">关闭</button>
          </div>
          {previewLoading ? (
            <div className="text-center py-8 text-sm text-slate-400">加载中...</div>
          ) : previewSamples.length === 0 ? (
            <div className="text-center py-8 text-sm text-slate-400">暂无样本数据或为内置模拟数据集</div>
          ) : (
            <div className="overflow-x-auto max-h-[400px] overflow-y-auto">
              <table className="min-w-full text-sm">
                <thead>
                  <tr className="bg-slate-50 sticky top-0">
                    <th className="px-4 py-2.5 text-left text-[10px] font-bold text-slate-400 uppercase tracking-wider">#</th>
                    <th className="px-4 py-2.5 text-left text-[10px] font-bold text-slate-400 uppercase tracking-wider">Input</th>
                    <th className="px-4 py-2.5 text-left text-[10px] font-bold text-slate-400 uppercase tracking-wider">Reference</th>
                    <th className="px-4 py-2.5 text-left text-[10px] font-bold text-slate-400 uppercase tracking-wider">Context</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {previewSamples.map((s, i) => (
                    <tr key={i} className="hover:bg-slate-50">
                      <td className="px-4 py-2.5 text-xs text-slate-400 font-mono">{i + 1}</td>
                      <td className="px-4 py-2.5 text-xs text-slate-700 max-w-[300px] font-mono whitespace-pre-wrap">{s.input}</td>
                      <td className="px-4 py-2.5 text-xs text-slate-600 max-w-[300px] font-mono whitespace-pre-wrap">{s.reference}</td>
                      <td className="px-4 py-2.5 text-xs text-slate-400 max-w-[200px] font-mono whitespace-pre-wrap">{s.context || '-'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
