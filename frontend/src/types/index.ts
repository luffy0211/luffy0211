export type TaskType = "hero" | "detail" | "replica" | "video";
export type TaskStatus = "collecting" | "planning" | "confirmed" | "generating" | "done" | "failed";

export interface ProductInfo {
  category?: string;
  subcategory?: string;
  age_range?: string;
  gender?: string;
  season?: string;
  main_color?: string;
  accent_colors?: string[];
  material_guess?: string;
  style?: string;
  key_features?: string[];
  recommended_scenes?: string[];
  prompt_en?: string;
}

export interface SuggestionAction {
  type: "plan_adjust" | "regenerate" | "edit" | "manual_only";
  target_type?: "task" | "plan" | "floor" | "variant";
  target_id?: string | number;
  prompt_patch?: string;
  confidence?: number;
}

export interface SuggestionItem {
  id: string;
  scope: "task" | "plan" | "floor" | "variant";
  category: "strategy" | "optimization" | "risk" | "action";
  priority: "high" | "medium" | "low";
  title: string;
  reason: string;
  advice: string;
  applies_to?: {
    plan_ids?: string[];
    floor_ids?: number[];
    variant_ids?: number[];
    task_type?: string;
  };
  action?: SuggestionAction;
}

export interface SuggestionBundle {
  version: 1;
  task_type: "hero" | "detail" | "replica";
  stage: "kickoff" | "readiness" | "planning" | "plan_adjust" | "post_generation_summary";
  summary: string;
  focus: string[];
  suggestions: SuggestionItem[];
}

export interface DynamicReview {
  version: 1;
  task_type: "hero" | "detail" | "replica";
  scope: "variant";
  target?: { floor_id?: number; variant_id?: number };
  overall: {
    score?: number;
    label?: "建议保留" | "建议微调" | "建议重生" | "仅供参考";
    summary: string;
  };
  dimensions: Array<{
    key: string;
    label: string;
    score?: number;
    comment: string;
  }>;
  strengths: string[];
  issues: string[];
  suggestions: SuggestionItem[];
}

export interface MessageMeta {
  readiness?: Record<string, any>;
  plans?: PlansPayload;
  dynamic_suggestions?: SuggestionBundle;
  [key: string]: any;
}

export interface Plan {
  id: string;
  title: string;
  style_desc: string;
  color_scheme: string;
  target_audience?: string;
  copywriting_tone?: string;
  floor_hints?: string[];
  subtitle?: string;
  floor_logic?: string;
  memory_point?: string;
  recommended?: boolean;
  template_usage?: string;
  hero_image_logic?: string;
  selling_points?: string[];
  generation_constraints?: string;
}

export interface PlansPayload {
  plans: Plan[];
  expert_suggestion?: { recommended_id?: string; reasons?: string[] };
  dynamic_suggestions?: SuggestionBundle;
}

export interface Variant {
  id: number;
  image_url: string;
  is_current: boolean;
  quality_score: number | null;
  quality?: (Record<string, any> & { review?: DynamicReview; error?: string; fatal?: boolean }) | null;
  video_url?: string | null;
  duration_sec?: number | null;
  audio_url?: string | null;
}

export interface Floor {
  id: number;
  order: number;
  name: string;
  prompt: string;
  aspect_ratio: string;
  resolution: string;
  media_type?: "image" | "video";
  duration_sec?: number | null;
  scene_brief?: string | null;
  variants: Variant[];
}

export interface Message {
  id?: number;
  role: "user" | "assistant" | "system" | "tool";
  content: string;
  meta?: MessageMeta | null;
  created_at?: string;
}

export interface TaskSettings {
  floors_count?: number;
  aspect_ratio?: string;
  resolution?: string;
  language?: string;
  platform?: string;
  extra?: string;
  product_info?: string;
  reference_ids?: string[];
  hero_mode?: "template_reference" | string;
  hero_selling_points?: string;
  hero_first_image_style?: string;
  hero_model_requirement?: string;
  hero_text_level?: string;
  hero_visual_taboo?: string;
  model_reference_ids?: string[];
  persona_prompt?: string;
}

export interface UserAccount {
  id: number;
  username: string;
  display_name: string;
  role: string;
  created_at: string;
}

export interface ModelProfile {
  id: number;
  owner_user_id: number;
  name: string;
  reference_image_ids: string[];
  persona_prompt?: string | null;
  gender?: string | null;
  age_group?: string | null;
  style_tags: string[];
  is_default: boolean;
  status: "active" | "inactive";
  created_at: string;
  updated_at: string;
}

export interface FlatlayTemplate {
  id: number;
  owner_user_id: number;
  name: string;
  reference_image_ids: string[];
  description?: string | null;
  shoot_type: "flatlay" | "hanger";
  sku_type: "single" | "multi";
  is_default: boolean;
  status: "active" | "inactive";
  created_at: string;
  updated_at: string;
}

export interface LoginResponse {
  token: string;
  user: UserAccount;
}

export interface ModelProfileSnapshot {
  id: number;
  name: string;
  reference_image_ids: string[];
  persona_prompt?: string | null;
  gender?: string | null;
  age_group?: string | null;
  style_tags: string[];
  is_default: boolean;
  created_at: string;
  updated_at: string;
}

export interface DanceTemplate {
  id: string;
  name: string;
  preview_url: string;
}

/** /api/video/status/{task_id} 返回的视频任务状态。
 *  status 与 Task.status 对齐:generating / done / failed。 */
export interface VideoTask {
  status: "generating" | "done" | "failed" | string;
  video_url?: string | null;
  duration_sec?: number | null;
  error?: string | null;
}

export interface Task {
  id: number;
  owner_user_id?: number;
  model_profile_id?: number | null;
  model_profile_snapshot?: ModelProfileSnapshot | null;
  flatlay_template_id?: number | null;
  flatlay_template_snapshot?: FlatlayTemplate | null;
  type: TaskType;
  title: string;
  status: TaskStatus;
  plan_selected: string | null;
  upload_ids: string[];
  settings: TaskSettings;
  product_info: ProductInfo | null;
  plans: PlansPayload | null;
  floors?: Floor[];
  messages?: Message[];
  created_at: string;
  updated_at: string;
}
