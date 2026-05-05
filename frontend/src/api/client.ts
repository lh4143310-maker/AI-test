import axios from 'axios';

const API_BASE = import.meta.env.VITE_API_BASE || 'http://localhost:8000';

export const client = axios.create({
  baseURL: API_BASE,
  headers: { 'Content-Type': 'application/json' },
});

// Models
export const listModels = (purpose?: string) => client.get('/api/models', { params: { purpose } });
export const createModel = (data: any) => client.post('/api/models', data);
export const updateModel = (id: number, data: any) => client.put(`/api/models/${id}`, data);
export const deleteModel = (id: number) => client.delete(`/api/models/${id}`);
export const testModel = (id: number) => client.post(`/api/models/${id}/test`);

// Datasets
export const listDatasets = (modelType?: string) => client.get('/api/datasets', { params: { model_type: modelType } });
export const uploadDataset = (formData: FormData) =>
  client.post('/api/datasets/upload', formData); // axios auto-sets Content-Type with boundary for FormData
export const getDatasetSamples = (name: string, split?: string, limit?: number, offset?: number) =>
  client.get(`/api/datasets/${encodeURIComponent(name)}/samples`, { params: { split, limit, offset } });
export const getDatasetConfigs = (name: string) => client.get(`/api/datasets/${encodeURIComponent(name)}/configs`);
export const deleteDataset = (name: string) => client.delete(`/api/datasets/${encodeURIComponent(name)}`);

// Metrics
export const listMetrics = (modelType?: string) => client.get('/api/metrics', { params: { model_type: modelType } });

// Judge Prompts (with versioning)
export const listPrompts = (modelType?: string) => client.get('/api/judge-prompts', { params: { model_type: modelType } });
export const getPrompt = (promptId: string) => client.get(`/api/judge-prompts/${promptId}`);
export const getPromptVersions = (promptId: string) => client.get(`/api/judge-prompts/${promptId}/versions`);
export const createPrompt = (data: any) => client.post('/api/judge-prompts', data);
export const createPromptVersion = (promptId: string, data: any) => client.post(`/api/judge-prompts/${promptId}/versions`, data);

// Tasks
export const listTasks = (status?: string) => client.get('/api/tasks', { params: { status } });
export const createTask = (data: any) => client.post('/api/tasks', data);
export const getTask = (taskId: string) => client.get(`/api/tasks/${taskId}`);
export const cancelTask = (taskId: string) => client.post(`/api/tasks/${taskId}/cancel`);
export const rerunTask = (taskId: string) => client.post(`/api/tasks/${taskId}/rerun`);
export const deleteTask = (taskId: string) => client.delete(`/api/tasks/${taskId}`);

// Weights
export const getTaskWeights = (taskId: string) => client.get(`/api/tasks/${taskId}/weights`);
export const updateTaskWeights = (taskId: string, data: any) => client.put(`/api/tasks/${taskId}/weights`, data);

// Results
export const getResults = (taskId: string) => client.get(`/api/tasks/${taskId}/results`);
export const getReport = (taskId: string) => client.get(`/api/tasks/${taskId}/report`);
export const exportCSV = (taskId: string) => `${API_BASE}/api/tasks/${taskId}/export/csv`;
export const exportJSON = (taskId: string) => `${API_BASE}/api/tasks/${taskId}/export/json`;
export const exportMarkdown = (taskId: string) => `${API_BASE}/api/tasks/${taskId}/report/markdown`;

// Compare
export const compareReports = (taskIds: string[], weightConfig?: any) =>
  client.post('/api/reports/compare', { task_ids: taskIds, weight_config: weightConfig });

// Compare Markdown 导出（POST 触发下载）
export const downloadCompareMarkdown = async (taskIds: string[]) => {
  const resp = await client.post('/api/reports/compare/markdown', { task_ids: taskIds }, { responseType: 'blob' });
  const url = window.URL.createObjectURL(new Blob([resp.data], { type: 'text/markdown; charset=utf-8' }));
  const a = document.createElement('a');
  a.href = url;
  a.download = 'model_compare_report.md';
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  window.URL.revokeObjectURL(url);
};

// Trend
export const getTrend = (modelConfigId?: number, datasetName?: string) =>
  client.get('/api/reports/trend', { params: { model_config_id: modelConfigId, dataset_name: datasetName } });
