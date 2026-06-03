export interface PlatformDailyPoint {
  date: string;
  sales_7d: number;
  sales_30d: number;
  stock: number;
  views: number;
  interactions: number;
  published_count: number;
}

export interface PlatformCard {
  platform: string;
  platform_label: string;
  freshness_state: "fresh" | "partial" | "stale" | "empty";
  latest_snapshot_date: string | null;
  latest_activity_at: string | null;
  listing_count: number;
  published_count: number;
  sales_7d: number;
  sales_30d: number;
  sales_delta_7d: number;
  stock: number;
  views: number;
  interactions: number;
  engagement_rate: number;
}

export interface PlatformMonitorTotals {
  sales_7d: number;
  sales_30d: number;
  sales_delta_7d: number;
  views: number;
  interactions: number;
  published_count: number;
  listing_count: number;
  stale_platforms: number;
}

export interface PlatformOverviewResponse {
  days: number;
  platform: string;
  dates: string[];
  totals: PlatformMonitorTotals;
  daily: PlatformDailyPoint[];
  platforms: PlatformCard[];
}

export interface PlatformMonitorPlatformDefinition {
  code: string;
  label: string;
  state: "live" | "partial" | "placeholder";
  summary: string;
  capabilities: string[];
  primary: boolean;
}

export interface PlatformMonitorPlatformsResponse {
  items: PlatformMonitorPlatformDefinition[];
  primary_platform: string;
}

export interface PlatformProductRow {
  product_id: number;
  title: string;
  price: string;
  source: string;
  status: string;
  listing_count: number;
  content_count: number;
  latest_published_at: string | null;
  latest_sales_date: string | null;
  latest_content_date: string | null;
  sales_status: "synced" | "stale_snapshot" | "not_in_latest_snapshot" | "pending_snapshot" | "delisted" | "not_listed" | "ignored";
  sales_status_label: string;
  ignored_listing_count: number;
  sales_7d: number;
  sales_30d: number;
  sales_delta_7d: number;
  stock: number;
  views: number;
  interactions: number;
  action_hint: string;
}

export interface PlatformProductsResponse {
  items: PlatformProductRow[];
  total: number;
  days: number;
  platform: string;
  include_ignored: boolean;
}

export interface PlatformContentRow {
  id: number;
  product_id: number;
  product_title: string;
  platform: string;
  platform_label: string;
  title: string;
  status: string;
  published_at: string | null;
  created_at: string | null;
  platform_content_id: string;
  views: number;
  likes: number;
  comments: number;
  collects: number;
  shares: number;
  interactions: number;
  engagement_rate: number;
  snapshot_date: string | null;
}

export interface PlatformContentsResponse {
  items: PlatformContentRow[];
  total: number;
  days: number;
  platform: string;
}

export interface XhsNoteMetricRow {
  id: number;
  note_key: string;
  title: string;
  published_at: string;
  ark_views: number;
  creator_views: number;
  views: number;
  likes: number;
  comments: number;
  collects: number;
  shares: number;
  interactions: number;
  status: string;
  pay_gmv: number;
  pay_order_count: number;
  scraped_at: string | null;
  updated_at: string | null;
  content_id: number | null;
  product_id: number | null;
  product_title: string;
  matched: boolean;
  match_status?: "matched" | "unmatched" | "ambiguous";
  match_method?: string;
  match_reason?: string;
}

export interface XhsNoteMetricsResponse {
  items: XhsNoteMetricRow[];
  total: number;
  limit: number;
  offset: number;
}

export interface PlatformMonitorDebugResponse {
  platform: string;
  sales: {
    rpc_method: string;
    listings: number;
    snapshots: number;
    today_snapshots: number;
    latest_snapshot_date: string | null;
    total_listings?: number;
    ignored_listings?: number;
    ready: boolean;
  };
  notes: {
    rpc_method: string;
    contents: number;
    contents_with_remote_id: number;
    contents_with_match_key: number;
    match_strategy: string;
    snapshots: number;
    latest_snapshot_date: string | null;
    ready: boolean;
  };
}

export type XhsMonitorDebugResponse = PlatformMonitorDebugResponse;

export interface XhsReconcileCheck {
  key: string;
  label: string;
  status: "ok" | "warn" | "blocker";
  detail: string;
  count: number | null;
}

export interface PlatformMonitorReconcileResponse {
  platform: string;
  generated_at: string;
  summary: {
    ok: number;
    warn: number;
    blocker: number;
  };
  checks: XhsReconcileCheck[];
  sales: {
    shop_accounts: number;
    total_listings: number;
    ignored_listings: number;
    active_listings: number;
    active_products: number;
    snapshots: number;
    today_snapshots: number;
    latest_snapshot_date: string | null;
    active_without_latest_snapshot: number;
    latest_snapshot_without_active_listing: number;
  };
  notes: {
    published_contents: number;
    contents_with_title: number;
    contents_without_title: number;
    contents_without_active_listing: number;
    snapshots: number;
    latest_snapshot_date: string | null;
    published_without_snapshot: number;
    raw_metrics: number;
    candidate_metrics: number;
    matched_metrics: number;
    match_strategy: string;
  };
}

export type XhsReconcileResponse = PlatformMonitorReconcileResponse;

export interface XhsSnapshotTriggerResponse {
  ok: boolean;
  platform: string;
  result: {
    products_count?: number;
    snapshots_count?: number;
    accounts_count?: number;
    listings_count?: number;
    ignored_listings_count?: number;
    unmatched_listings_count?: number;
    skipped_reason?: string;
    platforms?: Record<string, number>;
    errors?: Array<Record<string, unknown>>;
    unsupported?: Array<Record<string, unknown>>;
    db_save?: Record<string, unknown>;
    total_snapshots?: number;
    matched_count?: number;
    metrics_count?: number;
    ambiguous_count?: number;
    count?: number;
    ok?: boolean;
  };
}

export type PlatformSnapshotTriggerResponse = XhsSnapshotTriggerResponse;

export interface XhsSalesIgnoreResponse {
  ok: boolean;
  product_id: number;
  platform: string;
  ignored_count?: number;
  restored_count?: number;
}
