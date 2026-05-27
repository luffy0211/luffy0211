const isLocalDev =
  typeof window !== "undefined" &&
  (window.location.hostname === "localhost" || window.location.hostname === "127.0.0.1");

const API_BASE_RAW = isLocalDev
  ? (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000")
  : (typeof window !== "undefined" ? window.location.origin : "http://localhost:8000");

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
  const headers: Record<string, string> = { ...authHeaders() };
  if (body) headers["Content-Type"] = "application/json";
  const r = await fetch(`${BASE}${path}`, {
    method,
    headers,
    body: body ? JSON.stringify(body) : undefined,
  });

  if (r.status === 401 && retryOn401 && path !== "/auth/login" && !path.startsWith("/auth/refresh")) {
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
  bg_image_url: string;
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
  account_ids?: Record<string, number>;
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

export const generateNoteImages = (productId: number, refImageBase64?: string) =>
  req<{ success: boolean; generated: string[]; failed: number; total: number; error?: string }>("POST", "/notes/generate-images", { product_id: productId, ref_image_base64: refImageBase64 || "" });

export const generateNoteCopy = (productId: number) =>
  req<{ success: boolean; title: string; content: string; tags: string[]; pinned_comment: string; error?: string }>("POST", "/notes/generate-copy", { product_id: productId });

export const publishNote = (body: {
  product_id?: number;
  title?: string;
  content?: string;
  tags?: string[];
  images?: string[];
  product_name?: string;
  dry_run?: boolean;
  review_seconds?: number;
  ref_image_base64?: string;
}) => req<{ success: boolean; task_id: string; message: string }>("POST", "/notes/publish", body);

export const getNoteStatus = (taskId: string) => req<NoteTaskStatus>("GET", `/notes/status/${taskId}`);

export const getNoteHistory = () => req<{ items: NoteHistoryItem[]; total: number }>("GET", "/notes/history");

// ── Selection (3e3e 选品) ──

export interface SelectionTask {
  id: number;
  user_id: number;
  status: string;
  error_msg: string;
  progress_pct: number;
  result_json: string;
  started_at: string | null;
  finished_at: string | null;
  created_at: string;
}

export const createSelectionTask = (max_items?: number) =>
  req<SelectionTask>("POST", "/selection/tasks", { max_items: max_items ?? 0 });

export const getSelectionTasks = (params?: { page?: number; page_size?: number; status?: string }) => {
  const sp = new URLSearchParams();
  if (params?.page) sp.set("page", String(params.page));
  if (params?.page_size) sp.set("page_size", String(params.page_size));
  if (params?.status) sp.set("status", params.status);
  const qs = sp.toString();
  return req<{ total: number; items: SelectionTask[] }>("GET", `/selection/tasks${qs ? `?${qs}` : ""}`);
};

export const getSelectionTask = (id: number) =>
  req<SelectionTask>("GET", `/selection/tasks/${id}`);

export const deleteSelectionTask = (id: number) =>
  req<{ message: string }>("DELETE", `/selection/tasks/${id}`);

export const cancelSelectionTask = (id: number) =>
  req<{ message: string }>("POST", `/selection/tasks/${id}/cancel`);

export const getSelectionTaskProducts = (taskId: number) =>
  req<Product[]>("GET", `/selection/tasks/${taskId}/products`);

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

export const getPricingRules = () =>
  req<PricingRule[]>("GET", "/pricing");

export const savePricingRule = (body: {
  platform_code?: string | null;
  profit_rate?: number;
  fee_rate?: number;
  pre_return_rate?: number;
  post_return_rate?: number;
  shipping_cost?: number;
  payment_fee?: number;
}) => req<PricingRule>("POST", "/pricing", body);

export const applyPricing = (body: { product_ids: number[]; platform_code?: string | null }) =>
  req<{ message: string; updated: number }>("POST", "/pricing/apply", body);

// ── AI ──

export const optimizeTitle = (body: { product_id: number; platform_code: string }) =>
  req<{ product_id: number; original_title: string; optimized_title: string }>("POST", "/ai/optimize-title", body);

export const applyTitle = (body: { product_id: number; optimized_title: string }) =>
  req<{ message: string }>("POST", "/ai/apply-title", body);

// ── AI 图片处理 ──

export const startAIProcess = (productIds: number[], scene: string, preview?: boolean, force?: boolean) =>
  req<{ ok: boolean; task_id: number }>("POST", "/ai/process-images", { product_ids: productIds, scene, preview, force });

export const getAIProcessProgress = (taskId: number) =>
  req<{ ok: boolean; task: { id: number; status: string; progress: { total_products: number; completed_products: number; total_images: number; current_product_title?: string }; result: { success_count: number; failed_count: number; skipped_count: number } } }>("GET", `/ai/process-images/${taskId}`);

export const cancelAIProcess = (taskId: number) =>
  req<{ ok: boolean }>("POST", `/ai/process-images/${taskId}/cancel`);

// ── Selection types (jvlang0211 compatibility) ──

// eslint-disable-next-line @typescript-eslint/no-explicit-any
export type CandidateSummary = any;

// ── KPI ──

export interface KpiData {
  efficiency: { total_products: number; listed_count: number; hot_count: number; delisted_count: number; hot_rate: number; hot_rate_target: number };
  business: { month_gmv: number; month_gmv_target: number; return_rate: number; return_rate_target: number; avg_order_value: number; avg_order_value_target: number; sell_through_rate: number; sell_through_target: number };
  platform_health: Record<string, { score?: number; target?: number | string; status: string }>;
}

export const getKpi = () => req<KpiData>("GET", "/kpi");

// ── Monitor ──

export interface RiskAudit {
  timestamp: string;
  login_states: Record<string, { exists: boolean; age_hours: number | null; healthy: boolean }>;
  operation_frequency: Record<string, { ok: boolean; current: number; limit: number | null; remaining: number }>;
  captcha_alerts: { alerts: number; details: unknown[] };
  store_limit: { store_count: number; limit: number; ok: boolean };
}

export const getRiskAudit = () => req<RiskAudit>("GET", "/monitor/risk-audit");
export const runDailyBatch = () => req<DailyBatchResult>("POST", "/monitor/daily-batch");
export const getHotProducts = () => req<HotProduct[]>("GET", "/monitor/hot-products");
export const getDelistCandidates = () => req<DelistCandidate[]>("GET", "/monitor/delist-candidates");
export const getMonitoredProducts = () => req<MonitoredProduct[]>("GET", "/monitor/monitored-products");
export const removeMonitoredProduct = (id: number) => req<{ok: boolean}>("DELETE", `/monitor/monitored-products/${id}`);

export interface HotProduct { product_id: number; title: string; total_7d: number; platforms: Record<string, number> }
export interface DelistCandidate { product_id: number; title: string; listed_at: string | null; total_7d: number; platforms: Record<string, number> }
export interface MonitoredProduct { product_id: number; title: string; sale_title: string; listed_at: string | null }
export interface DailyBatchResult { snapshots: { products_count: number; snapshots_count: number }; hot_triggered: number; delisted: number; archived: number; fallback: number }

// ── Batch Image Generation ──

export interface BatchImageTask {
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

export interface BatchImageJob {
  cloth: string;
  ref: string;
  name: string;
  ok: boolean;
  output_path: string;
  error?: string;
}

export interface CreateBatchImageBody {
  clothing_folder: string;
  model_path: string;
  ref_folder?: string;
  prompt?: string;
  all_refs?: boolean;
  per_item?: number;
  concurrency?: number;
  retries?: number;
  timeout?: number;
}

export const createBatchImageTask = (body: CreateBatchImageBody) =>
  req<BatchImageTask>("POST", "/batch-image/tasks", body);

export const getBatchImageTasks = (params?: { page?: number; page_size?: number; status?: string }) => {
  const sp = new URLSearchParams();
  if (params?.page) sp.set("page", String(params.page));
  if (params?.page_size) sp.set("page_size", String(params.page_size));
  if (params?.status) sp.set("status", params.status);
  const qs = sp.toString();
  return req<{ total: number; items: BatchImageTask[] }>("GET", `/batch-image/tasks${qs ? `?${qs}` : ""}`);
};

export const getBatchImageTask = (id: number) =>
  req<BatchImageTask>("GET", `/batch-image/tasks/${id}`);

export const deleteBatchImageTask = (id: number) =>
  req<{ message: string }>("DELETE", `/batch-image/tasks/${id}`);

export const cancelBatchImageTask = (id: number) =>
  req<{ message: string }>("POST", `/batch-image/tasks/${id}/cancel`);

// ── Seedance Video Generation ──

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

export const createSeedanceTask = (body: CreateSeedanceBody) =>
  req<SeedanceTask>("POST", "/seedance/tasks", body);

export const getSeedanceTasks = (params?: { page?: number; page_size?: number; status?: string }) => {
  const sp = new URLSearchParams();
  if (params?.page) sp.set("page", String(params.page));
  if (params?.page_size) sp.set("page_size", String(params.page_size));
  if (params?.status) sp.set("status", params.status);
  const qs = sp.toString();
  return req<{ total: number; items: SeedanceTask[] }>("GET", `/seedance/tasks${qs ? `?${qs}` : ""}`);
};

export const getSeedanceTask = (id: number) =>
  req<SeedanceTask>("GET", `/seedance/tasks/${id}`);

export const deleteSeedanceTask = (id: number) =>
  req<{ message: string }>("DELETE", `/seedance/tasks/${id}`);

export const cancelSeedanceTask = (id: number) =>
  req<{ message: string }>("POST", `/seedance/tasks/${id}/cancel`);
