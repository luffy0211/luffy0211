export interface SeedanceTask {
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

export interface CreateSeedanceBody {
  model_image_path: string;
  dance_video_path: string;
  prompt?: string;
  ratio?: string;
  resolution?: string;
  duration?: number;
  output_dir?: string;
}
