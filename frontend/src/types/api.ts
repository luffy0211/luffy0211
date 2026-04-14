export interface ApiResponse<T = any> {
  success?: boolean;
  data?: T;
  error?: string;
}

export interface UploadResponse {
  id: string;
  url: string;
}

export interface TryOnResponse {
  id: string;
  url: string;
}

export interface JimengComposeResponse {
  url: string;
  style: string;
}

export interface JimengWhiteResponse {
  url: string;
}

export interface JimengRembgResponse {
  url: string;
}

export interface JimengSkuWhiteResponse {
  url: string;
}

export interface ComposeMainResponse {
  batch_id: string;
  main_images: string[];
}

export interface JimengMainResponse {
  main_images: string[];
}

export interface ComposeMainLayoutResponse {
  batch_id: string;
  main_images: string[];
}

export interface ComposeHeroSideResponse {
  batch_id: string;
  hero_images: string[];
}

export interface ComposeHeroMainResponse {
  batch_id: string;
  hero_images: string[];
}

export interface TextTemplateGenerateResponse {
  url: string;
  template_id: string;
}

export interface TextTemplateListResponse {
  templates: TextTemplate[];
}

export interface TextTemplate {
  id: string;
  name: string;
  preview_url?: string;
  description?: string;
}

export interface TextTemplateApplyResponse {
  url: string;
}

export interface DownloadZipResponse extends Blob {}

export interface HealthResponse {
  status: string;
}

// Progress tracking types
export interface ProgressUpdate {
  current: number;
  total: number;
  status: string;
  sku_id?: string;
  step?: string;
  estimated_remaining?: number;
}

export interface SkuProgress {
  sku_id: string;
  status: "pending" | "processing" | "completed" | "failed";
  current_step: string;
  progress: number;
  error?: string;
  result?: {
    tryon_url?: string;
    scene_urls?: string[];
    white_bg_url?: string;
    main_images?: string[];
  };
}

export interface BatchProgress {
  batch_id: string;
  total_skus: number;
  completed_skus: number;
  failed_skus: number;
  skus: SkuProgress[];
  overall_progress: number;
  estimated_remaining?: number;
}

// ── Dance Video Types ──

export interface DanceGenerateResponse {
  task_id: string;
  status: string;
  message: string;
}

export interface DanceTaskStatusResponse {
  task_id: string;
  status: string;
  progress: number;
  video_url: string | null;
  error: string | null;
}

export interface DanceTemplateItem {
  id: string;
  name: string;
  preview_url: string;
  video_url: string;
  duration: number;
  description: string;
}

export interface DanceMusicItem {
  id: string;
  name: string;
  url: string;
  duration: number;
  description: string;
}
