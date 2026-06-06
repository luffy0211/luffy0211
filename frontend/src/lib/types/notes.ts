import type { BrowserMode } from "./task";

export type NotePublishPlatform = "xhs" | "doudian" | "qianniu";

export interface NoteTaskStatus {
  task_id: string;
  status: string;
  step: number;
  total: number;
  message: string;
  updated_at: string;
  platform?: NotePublishPlatform | string;
  content_id?: number;
}

export interface NoteHistoryItem {
  id?: number | null;
  content_id?: number | null;
  task_id: string;
  success: boolean;
  status?: string;
  product_id?: number | null;
  shop_account_id?: number | null;
  product_title?: string;
  title: string;
  tags: string[];
  images: string[];
  url: string;
  error: string;
  published_at: string;
  created_at?: string;
  platform?: NotePublishPlatform | string;
  platform_content_id?: string;
}

export interface NoteImageGenResult {
  success: boolean;
  generated: string[];
  failed: number;
  total: number;
  error?: string;
  cached?: boolean;
  updated_at?: string;
}

export interface NoteCopyGenResult {
  success: boolean;
  title: string;
  content: string;
  tags: string[];
  pinned_comment: string;
  title_candidates?: string[];
  facts_used?: string[];
  quality_score?: number;
  quality_reasons?: string[];
  min_quality_score?: number;
  error?: string;
  cached?: boolean;
  updated_at?: string;
}

export interface NoteDraftResult {
  success: boolean;
  images: string[];
  title: string;
  content: string;
  tags: string[];
  pinned_comment: string;
  title_candidates?: string[];
  facts_used?: string[];
  quality_score?: number;
  quality_reasons?: string[];
  min_quality_score?: number;
  updated_at: string;
  error?: string;
}

export interface NotePublishBody {
  platform?: NotePublishPlatform;
  product_id?: number;
  shop_account_id?: number;
  title?: string;
  content?: string;
  tags?: string[];
  images?: string[];
  product_name?: string;
  dry_run?: boolean;
  review_seconds?: number;
  ref_image_base64?: string;
  browser_mode?: BrowserMode;
  copy_quality_score?: number;
}

export interface NoteRepublishBody {
  contentId: number;
  dry_run?: boolean;
  browser_mode?: BrowserMode;
}
