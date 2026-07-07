export interface RiskAudit {
  timestamp: string;
  login_states: Record<string, { exists: boolean; age_hours: number | null; healthy: boolean }>;
  operation_frequency: Record<string, { ok: boolean; current: number; limit: number | null; remaining: number }>;
  captcha_alerts: { alerts: number; details: unknown[] };
  store_limit: { store_count: number; limit: number; ok: boolean };
}

export interface HotProduct {
  product_id: number;
  title: string;
  total_7d: number;
  platforms: Record<string, number>;
}

export interface DelistCandidate {
  product_id: number;
  title: string;
  listed_at: string | null;
  total_7d: number;
  platforms: Record<string, number>;
}

export interface MonitoredProduct {
  product_id: number;
  title: string;
  sale_title: string;
  listed_at: string | null;
  platform_product_id: string;
  listing_count: number;
  listing_platforms: {
    listing_id: number;
    shop_account_id: number;
    platform: string;
    platform_label: string;
    account_name: string;
    shop_name: string;
    sale_title: string;
    sale_price: string;
    platform_product_id: string;
    listed_at: string | null;
  }[];
}

export interface DailyBatchResult {
  snapshots: { products_count: number; snapshots_count: number };
  hot_triggered: number;
  delisted: number;
  archived: number;
  fallback: number;
}

export interface TaskFailure {
  id: number;
  user_id: number | null;
  task_id: number | null;
  task_item_id: number | null;
  task_type: string;
  platform: string;
  shop_account_id: number | null;
  shop_account_name: string;
  operator_name: string;
  product_id: number | null;
  product_title: string;
  status: string;
  failure_category: string;
  failure_detail: string;
  retry_count: number;
  retry_result: string;
  owner: string;
  manual_minutes: number;
  screenshot_path: string;
  log_ref: string;
  next_action: string;
  high_value: boolean;
  notified: boolean;
  fixed_at: string | null;
  created_at: string | null;
}

export interface FailureLedgerQuery {
  page?: number;
  page_size?: number;
  days?: number;
  status?: string;
  platform?: string;
  failure_category?: string;
}

export interface FailureLedgerResponse {
  total: number;
  items: TaskFailure[];
}

export interface FailureLedgerWindow {
  days: number;
  start_at: string;
  end_at: string;
}

export interface FailureLedgerSummary {
  window: FailureLedgerWindow;
  total: number;
  high_value: number;
  notified: number;
  fix_rpc: number;
  manual_recover: number;
  by_category: Record<string, number>;
  by_platform: Record<string, number>;
  by_next_action: Record<string, number>;
  top_items: TaskFailure[];
}

export interface FailureLedgerSummaryQuery {
  days?: number;
  status?: string;
  platform?: string;
  failure_category?: string;
}
