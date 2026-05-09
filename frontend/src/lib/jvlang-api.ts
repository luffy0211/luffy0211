const API_BASE_RAW =
  process.env.NEXT_PUBLIC_API_URL ||
  (typeof window !== "undefined" ? window.location.origin : "http://localhost:8000");
export const API_BASE = API_BASE_RAW.replace(/\/+$/, "");

export const AGENT_DOWNLOAD_URL =
  "https://jvlangai-downloads.oss-cn-hangzhou.aliyuncs.com/jvlang-agent.exe";

export function apiUrl(path: string): string {
  if (!path) return API_BASE;
  if (/^https?:\/\/(127\.0\.0\.1|localhost)(:\d+)?/.test(path)) {
    try {
      const u = new URL(path);
      return `${API_BASE}${u.pathname}${u.search}`;
    } catch { /* fall through */ }
  }
  return `${API_BASE}${path.startsWith("/") ? "" : "/"}${path}`;
}

const BASE = `${API_BASE}/api/jvlang`;

const TOKEN_KEY = "jvlang_auth_token";

function getToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem(TOKEN_KEY);
}

export function setToken(token: string | null) {
  if (typeof window === "undefined") return;
  if (token) localStorage.setItem(TOKEN_KEY, token);
  else localStorage.removeItem(TOKEN_KEY);
}

export function clearToken() { setToken(null); }

function authHeaders(): Record<string, string> {
  const token = getToken();
  return token ? { Authorization: `Bearer ${token}` } : {};
}

function _tokenExpiringSoon(withinSeconds = 60): boolean {
  const token = getToken();
  if (!token) return false;
  try {
    const payload = JSON.parse(atob(token.split(".")[1]));
    if (!payload.exp) return false;
    return payload.exp * 1000 - Date.now() < withinSeconds * 1000;
  } catch {
    return false;
  }
}

let _refreshPromise: Promise<boolean> | null = null;

async function _refreshToken(): Promise<boolean> {
  if (_refreshPromise) return _refreshPromise;

  const refreshTokenStr = typeof window !== "undefined" ? localStorage.getItem("jvlang_refresh_token") : null;
  if (!refreshTokenStr) { _refreshPromise = null; return false; }

  _refreshPromise = (async () => {
    try {
      const r = await fetch(`${BASE}/auth/refresh`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ refresh_token: refreshTokenStr }),
      });
      if (!r.ok) return false;
      const data = await r.json();
      setToken(data.access_token);
      return true;
    } catch {
      return false;
    } finally {
      _refreshPromise = null;
    }
  })();

  return _refreshPromise;
}

async function req<T>(method: string, path: string, body?: unknown, retryOn401 = true): Promise<{ data: T }> {
  // 提前刷新即将过期的 token，避免控制台 401 刷屏
  if (_tokenExpiringSoon()) {
    await _refreshToken();
  }

  const headers: Record<string, string> = { ...authHeaders() };
  if (body) headers["Content-Type"] = "application/json";
  const r = await fetch(`${BASE}${path}`, {
    method,
    headers,
    body: body ? JSON.stringify(body) : undefined,
  });

  if (r.status === 401 && retryOn401 && !path.startsWith("/auth/refresh")) {
    const refreshed = await _refreshToken();
    if (refreshed) {
      const retryHeaders: Record<string, string> = { ...authHeaders() };
      if (body) retryHeaders["Content-Type"] = "application/json";
      const r2 = await fetch(`${BASE}${path}`, {
        method,
        headers: retryHeaders,
        body: body ? JSON.stringify(body) : undefined,
      });
      if (r2.ok) {
        const data = await r2.json();
        return { data };
      }
      const text2 = await r2.text();
      let detail2 = text2;
      try { detail2 = JSON.parse(text2).detail || text2; } catch {}
      throw new Error(detail2 || `HTTP ${r2.status}`);
    }
    // 不在这里清 token/redirect，让 checkAuth 统一处理登出
    // 避免暂时网络抖动导致的意外登出
    throw new Error("登录已过期，请重新登录");
  }

  if (!r.ok) {
    const text = await r.text();
    let detail = text;
    try { detail = JSON.parse(text).detail || text; } catch {}
    throw new Error(detail || `HTTP ${r.status}`);
  }
  const data = await r.json();
  return { data };
}

export interface Product {
  id: number;
  title: string;
  price: string;
  sale_price: string;
  sale_title: string;
  url: string;
  style: string;
  color: string;
  season: string;
  material: string;
  fabric: string;
  safety_level: string;
  height: string;
  gender: string;
  main_images: string;
  sku_images: string;
  oss_image_urls: string;
  source: string;
  status: string;
  crawled_at: string | null;
  created_at: string;
}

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

export interface Platform {
  id: number;
  name: string;
  code: string;
  login_active: boolean;
  last_login: string | null;
}

export interface DashboardStats {
  total_products: number;
  today_crawl: number;
  today_upload: number;
  pending_tasks: number;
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

const toQuery = (params?: Record<string, unknown>) =>
  params ? "?" + new URLSearchParams(Object.entries(params).filter(([, v]) => v !== undefined).map(([k, v]) => [k, String(v)])).toString() : "";

export const getProducts = (params?: Record<string, unknown>) =>
  req<{ total: number; items: Product[] }>("GET", `/products${toQuery(params)}`);

export const deleteProduct = (id: number) => req("DELETE", `/products/${id}`);

export const batchDeleteProducts = (ids: number[]) => req<{ message: string }>("DELETE", "/products", { ids });

export const getTasks = (params?: Record<string, unknown>) =>
  req<{ total: number; items: Task[] }>("GET", `/tasks${toQuery(params)}`);

export const getTask = (id: number) => req<Task>("GET", `/tasks/${id}`);

export const createCrawlTask = (data: {
  urls: string[];
  source?: string;
  schedule_type?: string;
  scheduled_at?: string;
}) => req<Task>("POST", "/tasks/crawl", data);

export const createUploadTask = (data: {
  product_ids: number[];
  platforms: string[];
  account_id?: number;
  schedule_type?: string;
  scheduled_at?: string;
  auto_pricing?: boolean;
  auto_title?: boolean;
}) => req<Task>("POST", "/tasks/upload", data);

export const cancelTask = (id: number) => req("PUT", `/tasks/${id}/cancel`);
export const batchDeleteTasks = (ids: number[]) => req<{ message: string }>("DELETE", "/tasks", { ids });

export const exportTracking = (data?: {
  schedule_type?: string;
  scheduled_at?: string;
  cron_expr?: string;
  account_id?: number;
}) => req<Task>("POST", "/tasks/tracking-export", data || {});

export const afterSaleQuery = (data?: {
  keywords?: string[];
  schedule_type?: string;
  account_id?: number;
}) => req<Task>("POST", "/tasks/after-sale-query", data || {});

export const getDashboardStats = () => req<DashboardStats>("GET", "/dashboard/stats");
export const getRecentActivities = () => req<RecentTask[]>("GET", "/dashboard/recent-activities");

export const getPlatforms = () => req<Platform[]>("GET", "/platforms");
export const triggerLogin = (code: string) => req("POST", `/platforms/${code}/login`);
export const triggerLogout = (code: string) => req("POST", `/platforms/${code}/logout`);

export interface Device {
  agent_id: string;
  machine_name: string;
  bound: boolean;
  bound_at: string | null;
  created_at: string;
}

export interface ShopAccount {
  id: number;
  platform_code: string;
  account_name: string;
  login_active: boolean;
  last_login: string | null;
  created_at: string;
}

export const getShopAccounts = (platformCode?: string) =>
  req<ShopAccount[]>("GET", `/shop-accounts${platformCode ? `?platform_code=${encodeURIComponent(platformCode)}` : ""}`);

export const createShopAccount = (platform_code: string, account_name: string) =>
  req<ShopAccount>("POST", "/shop-accounts", { platform_code, account_name });

export const deleteShopAccount = (id: number) =>
  req("DELETE", `/shop-accounts/${id}`);

export const loginShopAccount = (id: number) =>
  req("POST", `/shop-accounts/${id}/login`);

export const logoutShopAccount = (id: number) =>
  req("POST", `/shop-accounts/${id}/logout`);

export const getDevices = () => req<Device[]>("GET", "/devices");
export const getAgentStatus = () => req<{ connected: boolean; count: number; agent_ids: string[] }>("GET", "/agent/status");
export const claimDevice = (code: string) => req<{ agent_id: string; machine_name: string }>("POST", "/devices/claim", { code });
export const deleteDevice = (agent_id: string) => req("DELETE", `/devices/${agent_id}`);

// ── Auth ──

export interface UserInfo {
  id: number;
  username: string;
  email?: string | null;
  email_verified?: boolean;
  role: string;
  is_active: boolean;
  created_at: string;
}

export const jvlangLogin = (username: string, password: string) =>
  req<{ access_token: string; refresh_token: string; user: UserInfo }>("POST", "/auth/login", { username, password });

export const jvlangRegister = (username: string, email: string, password: string) =>
  req<{ message?: string; access_token?: string; refresh_token?: string; user?: UserInfo }>("POST", "/auth/register", { username, email, password });

export const jvlangVerifyEmail = (email: string, code: string) =>
  req<{ access_token: string; refresh_token: string; user: UserInfo }>("POST", "/auth/verify-email", { email, code });

export const jvlangResendCode = (email: string) =>
  req<{ message: string }>("POST", "/auth/resend-code", { email });

export const jvlangForgotPassword = (email: string) =>
  req<{ message: string }>("POST", "/auth/forgot-password", { email });

export const jvlangResetPassword = (email: string, code: string, newPassword: string) =>
  req<{ message: string }>("POST", "/auth/reset-password", { email, code, new_password: newPassword });

export const jvlangRefresh = (refreshToken: string) =>
  req<{ access_token: string }>("POST", "/auth/refresh", { refresh_token: refreshToken });

export const jvlangMe = () => req<UserInfo>("GET", "/auth/me");

export const getUsers = () => req<UserInfo[]>("GET", "/users");

export const deleteUser = (userId: number) => req("DELETE", `/users/${userId}`);

// ── Pricing ──

export interface PricingRule {
  id: number;
  platform_code: string | null;
  profit_rate: number;
  fee_rate: number;
  pre_return_rate: number;
  post_return_rate: number;
  shipping_cost: number;
  payment_fee: number;
  created_at: string;
}

export const getPricingRules = () => req<PricingRule[]>("GET", "/pricing");

export const savePricingRule = (data: {
  platform_code?: string | null;
  profit_rate: number;
  fee_rate: number;
  pre_return_rate: number;
  post_return_rate: number;
  shipping_cost: number;
  payment_fee: number;
}) => req<PricingRule>("POST", "/pricing", data);

export const deletePricingRule = (id: number) => req("DELETE", `/pricing/${id}`);

export const applyPricing = (data: { product_ids: number[]; platform_code?: string }) =>
  req<{ updated: number; rule: PricingRule }>("POST", "/pricing/apply", data);

// ── AI Title Optimization ──

export const optimizeTitle = (productId: number, platformCode: string) =>
  req<{ product_id: number; original_title: string; optimized_title: string }>(
    "POST", "/ai/optimize-title", { product_id: productId, platform_code: platformCode }
  );

export const applyTitle = (productId: number, optimizedTitle: string) =>
  req<{ message: string; product_id: number }>(
    "POST", "/ai/apply-title", { product_id: productId, optimized_title: optimizedTitle }
  );

// ── Notes ──

export interface NoteTaskStatus {
  task_id: string;
  status: string;
  step: number;
  total: number;
  message: string;
  updated_at: string;
}

export interface NoteHistoryItem {
  task_id: string;
  success: boolean;
  title: string;
  tags: string[];
  images: string[];
  url: string;
  error: string;
  published_at: string;
}

export const publishNote = (body: {
  product_id?: number;
  title?: string;
  content?: string;
  tags?: string[];
  images?: string[];
  product_name?: string;
  dry_run?: boolean;
}) => req<{ success: boolean; task_id: string; message: string }>("POST", "/notes/publish", body);

export const getNoteStatus = (taskId: string) => req<NoteTaskStatus>("GET", `/notes/status/${taskId}`);

export const getNoteHistory = () => req<{ items: NoteHistoryItem[]; total: number }>("GET", "/notes/history");

// ────────── 选品模块类型 ──────────
export type SelectionStrategy = "trend" | "blue_ocean" | "profit" | "season" | "new_arrival";

export interface SelectionTaskCreate {
  platforms: string[];
  gender: "male" | "female" | "unisex";
  age_segment: "xiao" | "da";
  strategy: SelectionStrategy;
}

export interface SelectionTask {
  id: number;
  platforms: string[];
  gender: string;
  age_segment: string;
  strategy: SelectionStrategy;
  strategy_label: string;
  status: "pending" | "crawling" | "scoring" | "llm_analyzing" | "done" | "partial" | "failed";
  progress_pct: number;
  progress_stage?: string;
  candidates_raw_count: number;
  candidates_after_dedup: number;
  candidates_after_filter: number;
  candidates_top_n: number;
  sources_attempted: string[];
  sources_succeeded: string[];
  sources_failed: string[];
  llm_total_cost_rmb: number;
  error_msg?: string;
  started_at: string | null;
  finished_at: string | null;
  created_at: string;
}

export interface CandidateSnapshot {
  title: string;
  source: string;
  source_item_id: string;
  source_url: string;
  main_image_oss_url: string;
  main_image_url: string;
  sku_image_urls: string[];
  cost_price: number | null;
  sale_price: number | null;
  estimated_price: number | null;
  shop_name: string;
  industry_belt: string;
  season: string;
  safety_class: string;
}

export interface CandidateSummary {
  candidate_id: number;
  score_id: number;
  rank: number;
  total_score: number;
  verdict: string;
  snapshot: CandidateSnapshot;
  dimensions_summary: {
    trend_momentum: number;
    blue_ocean: number;
    season_fit: number;
    profit_potential: number;
    compliance_safety: number;
    audience_match: number;
    return_risk: number;
    supply_stability: number;
  };
  key_strengths: string[];
  key_warnings: string[];
  ai_reasoning_brief: string;
}

export interface DimensionDetail {
  score: number;
  weight: number;
  raw: Record<string, any>;
  explanation: string;
  ai_note?: string;
  trend_chart_data?: { date: string; sales: number }[];
  breakdown?: {
    sale_price: number;
    cost_price: number;
    platform_fee: number;
    payment_fee: number;
    shipping_cost: number;
    return_shipping_loss: number;
    return_pack_loss: number;
    success_rate: number;
    net_profit: number;
    profit_margin: number;
  };
}

export interface CandidateDetail {
  candidate_id: number;
  task_id: number;
  rank: number;
  total_score: number;
  verdict: string;
  snapshot: CandidateSnapshot & {
    sku_image_urls: string[];
    detail_image_urls?: string[];
    cost_price: number | null;
    age_range: string;
    gender: string;
    style: string;
    material: string;
    safety_label: boolean;
    shop_age_years: number;
    shop_fans: number;
    is_factory: boolean;
  };
  dimensions: {
    trend_momentum: DimensionDetail;
    blue_ocean: DimensionDetail;
    season_fit: DimensionDetail;
    profit_potential: DimensionDetail;
    compliance_safety: DimensionDetail;
    audience_match: DimensionDetail;
    return_risk: DimensionDetail;
    supply_stability: DimensionDetail;
  };
  rejection_flags: string[];
  ai_reasoning: string;
  key_strengths: string[];
  key_warnings: string[];
  scorer_model: string;
  scorer_version: string;
  scored_at: string;
  is_picked: boolean;
  pick_id: number | null;
}

export interface Pick {
  pick_id: number;
  candidate_id: number;
  product_id: number;
  status: string;
  task_id: number;
  task_strategy: string;
  snapshot_title: string;
  snapshot_main_image: string;
  snapshot_sale_price: number | null;
  snapshot_total_score: number | null;
  needs_detail_fetch: boolean;
  pick_note: string;
  picked_at: string;
  listing_triggered_at: string | null;
}

// ────────── 选品模块 API ──────────
export const jvlangCreateSelectionTask = (body: SelectionTaskCreate) =>
  req<{ task_id: number; status: string; estimated_seconds: number; created_at: string }>("POST", "/selection/tasks", body);

export const jvlangFetchTask = (taskId: number) =>
  req<SelectionTask>("GET", `/selection/tasks/${taskId}`);

export const jvlangFetchTasks = (params: { status?: string; page?: number; page_size?: number } = {}) => {
  return req<{ total: number; items: SelectionTask[] }>("GET", `/selection/tasks${toQuery(params as Record<string,unknown>)}`);
};

export const jvlangDeleteTask = (taskId: number) =>
  req<{ ok: boolean }>("DELETE", `/selection/tasks/${taskId}`);

export const jvlangFetchTaskCandidates = (taskId: number) =>
  req<{ task_id: number; task_status: string; strategy: string; items: CandidateSummary[] }>("GET", `/selection/tasks/${taskId}/candidates`);

export const jvlangFetchCandidate = (candidateId: number) =>
  req<CandidateDetail>("GET", `/selection/candidates/${candidateId}`);

export const jvlangPickCandidate = (body: { candidate_id: number; pick_note?: string }) =>
  req<{ pick_id: number; candidate_id: number; product_id: number; status: string; needs_detail_fetch: boolean; picked_at: string }>("POST", "/selection/picks", body);

export const jvlangFetchPicks = (params: { status?: string; page?: number; page_size?: number } = {}) => {
  return req<{ total: number; items: Pick[] }>("GET", `/selection/picks${toQuery(params as Record<string,unknown>)}`);
};

export const jvlangDeletePick = (pickId: number) =>
  req<{ ok: boolean }>("DELETE", `/selection/picks/${pickId}`);

export const jvlangRefetchPick = (pickId: number) =>
  req<{ pick_id: number; status: string; estimated_seconds: number }>("POST", `/selection/picks/${pickId}/refetch`);

export const jvlangTriggerListing = (pickId: number, body: any) =>
  req<{ pick_id: number; task_id: number; task_type: string; status: string }>("POST", `/selection/picks/${pickId}/listing`, body);

export const jvlangFetchTaxonomy = () =>
  req<{ categories: string[]; seasons: string[]; age_segments: any[]; strategies: any[]; current_season_hint: any }>("GET", "/selection/taxonomy");

export const jvlangFetchSelectionStats = (rangeDays = 30) =>
  req<any>("GET", `/selection/stats?range=${rangeDays}d`);