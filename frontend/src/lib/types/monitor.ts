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
}

export interface DailyBatchResult {
  snapshots: { products_count: number; snapshots_count: number };
  hot_triggered: number;
  delisted: number;
  archived: number;
  fallback: number;
}
