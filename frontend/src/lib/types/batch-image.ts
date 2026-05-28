export interface BatchImageTask {
  id: number;
  user_id: number;
  status: string;
  error_msg: string;
  progress_pct: number;
  config_json: string;
  result_json: string;
  started_at: string | null;
  finished_at: string | null;
  created_at: string;
}

export interface BatchImageJob {
  cloth: string;
  ref: string;
  name: string;
  ok: boolean;
  output_path: string;
  error?: string;
}

export interface CreateBatchImageBody {
  clothing_folder: string;
  model_path: string;
  ref_folder?: string;
  prompt?: string;
  all_refs?: boolean;
  per_item?: number;
  concurrency?: number;
  retries?: number;
  timeout?: number;
}
