const BASE =
  (process.env.NEXT_PUBLIC_API_URL || (typeof window !== "undefined" ? window.location.origin : "")) +
  "/api/luffy";

async function req<T>(method: string, path: string, body?: unknown): Promise<{ data: T }> {
  const r = await fetch(`${BASE}${path}`, {
    method,
    headers: body ? { "Content-Type": "application/json" } : {},
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!r.ok) throw new Error(`${r.status}`);
  const data = await r.json();
  return { data };
}

export interface Product {
  id: number;
  title: string;
  price: string;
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
  schedule_type?: string;
  scheduled_at?: string;
}) => req<Task>("POST", "/tasks/upload", data);

export const cancelTask = (id: number) => req("PUT", `/tasks/${id}/cancel`);

export const getDashboardStats = () => req<DashboardStats>("GET", "/dashboard/stats");
export const getRecentActivities = () => req<RecentTask[]>("GET", "/dashboard/recent-activities");

export const getPlatforms = () => req<Platform[]>("GET", "/platforms");
export const triggerLogin = (code: string) => req("POST", `/platforms/${code}/login`);

export interface Device {
  agent_id: string;
  machine_name: string;
  bound: boolean;
  bound_at: string | null;
  created_at: string;
}

export const getDevices = () => req<Device[]>("GET", "/devices");
export const claimDevice = (code: string) => req<{ agent_id: string; machine_name: string }>("POST", "/devices/claim", { code });
export const deleteDevice = (agent_id: string) => req("DELETE", `/devices/${agent_id}`);
