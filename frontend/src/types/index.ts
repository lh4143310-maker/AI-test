// ============================================================
// 共享类型定义 — 与后端 Pydantic schemas 保持对齐
// ============================================================

// --- 模型配置 ---
export interface ModelInfo {
  parameters?: string;
  context_window?: string;
  developer?: string;
  release_date?: string;
  architecture?: string;
  knowledge_cutoff?: string;
  languages?: string;
}

export type ModelType = 'chat' | 'reason' | 'code' | 'embedding' | 'multimodal';
export type ModelPurpose = 'target' | 'judge';
export type AdapterType = 'openai_api' | 'ollama' | 'vllm' | 'huggingface' | 'sd_webui';

export interface ModelConfig {
  id: number;
  name: string;
  model_type: ModelType;
  purpose: ModelPurpose;
  adapter_type: AdapterType;
  api_base: string | null;
  api_key: string | null;
  model_name: string | null;
  model_info: ModelInfo | null;
  created_at: string;
}

export interface ModelFormData {
  name: string;
  model_type: ModelType;
  purpose: ModelPurpose;
  adapter_type: AdapterType;
  api_base: string;
  api_key: string;
  model_name: string;
}

// --- 数据集 ---
export interface DatasetMeta {
  name: string;
  source: string;
  subset?: string;
  version?: string;
  license?: string;
  description: string;
  model_types: ModelType[];
  splits: string[];
  applicable: boolean;
  requires_subset: boolean;
}

// --- 指标 ---
export interface MetricMeta {
  metric_id: string;
  name: string;
  description: string;
  category: string;
  applicable: boolean;
  requires_judge: boolean;
  applicable_model_types: ModelType[];
}

// --- Judge Prompt 模板 ---
export interface JudgePrompt {
  id: string;
  name: string;
  description: string;
  applicable_model_types: ModelType[];
  requires_judge: boolean;
}

// --- 评测任务 ---
export type TaskStatus = 'pending' | 'running' | 'success' | 'failed' | 'cancelled';

export interface Task {
  id: number;
  task_id: string;
  model_config_id: number;
  judge_model_config_id: number | null;
  dataset_name: string;
  dataset_source: string;
  status: TaskStatus;
  progress: number;
  current_node: string | null;
  error_message: string | null;
  created_at: string;
  completed_at: string | null;
}

// --- 评测结果 ---
export interface EvalResult {
  sample_id: string;
  input: string;
  prediction: string;
  reference: string;
  scores: string; // JSON string
}

// --- 报告 ---
export interface EvalReport {
  overall_scores: string | null; // JSON string
  analysis_text: string | null;
  generated_at: string;
  model_info?: ModelInfo | null;
}

// --- 创建任务请求 ---
export interface CreateTaskRequest {
  model_config_id: number;
  judge_model_config_id: number | null;
  dataset_config: {
    name: string;
    subset?: string;
    split: string;
    sample_config: {
      sample_strategy: 'all' | 'random' | 'stratified';
      sample_size?: number;
      seed: number;
    };
  };
  metric_plugins: string[];
  judge_prompt_templates: string[];
  enable_llm_analysis: boolean;
}

// --- API 响应 ---
export interface ApiError {
  detail: string;
}
