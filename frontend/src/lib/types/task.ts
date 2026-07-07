export type BrowserMode = "foreground" | "hidden";

export interface TaskItem {
  id: number;
  product_id: number | null;
  platform: string;
  url: string;
  status: string;
  error_msg: string;
}

export interface Task {
  id: number;
  type: string;
  status: string;
  schedule_type: string;
  cron_expr: string;
  scheduled_at: string | null;
  started_at: string | null;
  finished_at: string | null;
  config_json: string;
  result_json: string;
  created_at: string;
  items: TaskItem[];
}

export interface TaskListResponse {
  total: number;
  items: Task[];
}

export interface TaskQueryParams {
  page?: number;
  page_size?: number;
  type?: string;
  status?: string;
}

export interface CreateCrawlTaskBody {
  urls: string[];
  source?: string;
  browser_mode?: BrowserMode;
  schedule_type?: string;
  scheduled_at?: string;
}

export interface CreateUploadTaskBody {
  product_ids: number[];
  platforms: string[];
  account_ids?: Record<string, number>;
  browser_mode?: BrowserMode;
  workflow_source?: "hot" | "manual";
  schedule_type?: string;
  scheduled_at?: string;
  auto_pricing?: boolean;
  auto_title?: boolean;
  manual_prices?: Record<string, Record<string, Record<string, number>>>;
}

export interface RecentTask {
  id: number;
  type: string;
  status: string;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
  total_items: number;
  success_items: number;
  failed_items: number;
  errors: string[];
}
