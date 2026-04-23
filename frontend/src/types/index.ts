export type TaskType = "hero" | "detail" | "replica";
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

export interface Plan {
  id: string;
  title: string;
  style_desc: string;
  color_scheme: string;
  target_audience?: string;
  copywriting_tone?: string;
  floor_hints?: string[];
}

export interface Variant {
  id: number;
  image_url: string;
  is_current: boolean;
  quality_score: number | null;
}

export interface Floor {
  id: number;
  order: number;
  name: string;
  prompt: string;
  aspect_ratio: string;
  resolution: string;
  variants: Variant[];
}

export interface Message {
  id: number;
  role: "user" | "assistant" | "system" | "tool";
  content: string;
  created_at: string;
}

export interface TaskSettings {
  floors_count?: number;
  aspect_ratio?: string;
  resolution?: string;
  language?: string;
  platform?: string;
  extra?: string;
}

export interface Task {
  id: number;
  type: TaskType;
  title: string;
  status: TaskStatus;
  plan_selected: string | null;
  upload_ids: string[];
  settings: TaskSettings;
  product_info: ProductInfo | null;
  plans: { plans: Plan[] } | null;
  floors?: Floor[];
  messages?: Message[];
  created_at: string;
  updated_at: string;
}
