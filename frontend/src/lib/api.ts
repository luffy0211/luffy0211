import type { Task, TaskSettings, TaskType, Plan, UserAccount, LoginResponse, ModelProfile, FlatlayTemplate, DanceTemplate, VideoTask } from "@/types";

const API_BASE_RAW =
  process.env.NEXT_PUBLIC_API_URL ||
  (typeof window !== "undefined" ? window.location.origin : "http://localhost:8000");
const API_BASE = API_BASE_RAW.replace(/\/+$/, "");  // 去掉末尾 /

export function apiUrl(path: string): string {
  if (!path) return API_BASE;
  // 把本地地址重写为当前 origin（修复公网访问时 DB 存的 127.0.0.1 地址导致的 Mixed Content）
  if (/^https?:\/\/(127\.0\.0\.1|localhost)(:\d+)?/.test(path)) {
    try {
      const u = new URL(path);
      return `${API_BASE}${u.pathname}${u.search}`;
    } catch { /* fall through */ }
  }
  if (path.startsWith("http")) return path;
  return `${API_BASE}${path.startsWith("/") ? path : `/${path}`}`;
}

const TOKEN_KEY = "ecom_auth_token";

export function getAuthToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(TOKEN_KEY);
}

export function setAuthToken(token: string | null): void {
  if (typeof window === "undefined") return;
  if (token) window.localStorage.setItem(TOKEN_KEY, token);
  else window.localStorage.removeItem(TOKEN_KEY);
}

function authHeaders(): Record<string, string> {
  const token = getAuthToken();
  return token ? { Authorization: `Bearer ${token}` } : {};
}

export class ApiError extends Error {
  status: number;
  body: string;
  constructor(status: number, body: string, message?: string) {
    super(message || body || `HTTP ${status}`);
    this.name = "ApiError";
    this.status = status;
    this.body = body;
  }
  /** 友好展示:DMX/Qwen 上游错误时抽出中文提示,避免把整串 JSON 糊到 alert 里 */
  get friendly(): string {
    const b = this.body || "";
    if (/insufficient_user_quota|余额不足|配额/.test(b)) return "上游 API 额度不足,请联系管理员充值";
    if (/rate.?limit|429/.test(b)) return "调用过于频繁,请稍候再试";
    if (this.status === 504) return "上游服务响应超时,请重试";
    if (this.status >= 500) return `服务异常 (${this.status}),请稍后重试`;
    // 截断 200 字符,避免把 html/stack 全糊出来
    return b.slice(0, 200) || `HTTP ${this.status}`;
  }
}

async function fetchJson<T>(url: string, init?: RequestInit, timeoutMs = 60000): Promise<T> {
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), timeoutMs);
  try {
    const r = await fetch(apiUrl(url), {
      ...init,
      signal: init?.signal ?? ctrl.signal,
      headers: { "Content-Type": "application/json", ...authHeaders(), ...(init?.headers || {}) },
    });
    if (!r.ok) {
      const text = await r.text();
      throw new ApiError(r.status, text);
    }
    return r.json();
  } finally {
    clearTimeout(timer);
  }
}

export async function uploadImage(file: File, category: string = "skus"): Promise<{ id: string; url: string }> {
  const fd = new FormData();
  fd.append("file", file);
  const r = await fetch(apiUrl(`/api/upload?category=${category}`), { method: "POST", body: fd, headers: authHeaders() });
  if (!r.ok) throw new Error(await r.text());
  return r.json();
}

export async function uploadVideo(file: File): Promise<{ id: string; url: string }> {
  const fd = new FormData();
  fd.append("file", file);
  const r = await fetch(apiUrl("/api/upload/video"), { method: "POST", body: fd, headers: authHeaders() });
  if (!r.ok) throw new Error(await r.text());
  return r.json();
}

export async function login(username: string, password: string): Promise<LoginResponse> {
  const r = await fetchJson<LoginResponse>("/api/auth/login", {
    method: "POST",
    body: JSON.stringify({ username, password }),
  });
  setAuthToken(r.token);
  return r;
}

export async function register(
  username: string,
  password: string,
  displayName: string,
  inviteCode: string,
): Promise<LoginResponse> {
  return fetchJson<LoginResponse>("/api/auth/register", {
    method: "POST",
    body: JSON.stringify({ username, password, display_name: displayName, invite_code: inviteCode }),
  });
}

export async function logout(): Promise<void> {
  try {
    await fetchJson("/api/auth/logout", { method: "POST" });
  } finally {
    setAuthToken(null);
  }
}

export async function me(): Promise<{ user: UserAccount }> {
  return fetchJson("/api/auth/me");
}

export async function listModelProfiles(): Promise<{ profiles: ModelProfile[] }> {
  return fetchJson("/api/model-profiles");
}

export async function createModelProfile(payload: {
  name: string;
  reference_image_ids: string[];
  persona_prompt?: string;
  gender?: string;
  age_group?: string;
  style_tags?: string[];
  is_default?: boolean;
}): Promise<ModelProfile> {
  return fetchJson("/api/model-profiles", { method: "POST", body: JSON.stringify(payload) });
}

export async function updateModelProfile(id: number, patch: Partial<ModelProfile>): Promise<ModelProfile> {
  return fetchJson(`/api/model-profiles/${id}`, { method: "PATCH", body: JSON.stringify(patch) });
}

export async function deleteModelProfile(id: number): Promise<void> {
  await fetchJson(`/api/model-profiles/${id}`, { method: "DELETE" });
}

export async function listFlatlayTemplates(): Promise<{ templates: FlatlayTemplate[] }> {
  return fetchJson("/api/flatlay-templates");
}

export async function createFlatlayTemplate(payload: {
  name: string;
  reference_image_ids: string[];
  description?: string;
  shoot_type?: "flatlay" | "hanger";
  sku_type?: "single" | "multi";
  is_default?: boolean;
}): Promise<FlatlayTemplate> {
  return fetchJson("/api/flatlay-templates", { method: "POST", body: JSON.stringify(payload) });
}

export async function updateFlatlayTemplate(id: number, patch: Partial<FlatlayTemplate>): Promise<FlatlayTemplate> {
  return fetchJson(`/api/flatlay-templates/${id}`, { method: "PATCH", body: JSON.stringify(patch) });
}

export async function deleteFlatlayTemplate(id: number): Promise<void> {
  await fetchJson(`/api/flatlay-templates/${id}`, { method: "DELETE" });
}

export async function listTasks(q?: string): Promise<{ tasks: Task[] }> {
  const qs = q ? `?q=${encodeURIComponent(q)}` : "";
  return fetchJson(`/api/tasks${qs}`);
}

export async function createTask(payload: {
  type: TaskType;
  title?: string;
  upload_ids: string[];
  settings?: TaskSettings;
  model_profile_id?: number | null;
  model_mode?: "auto" | "none";
  flatlay_template_id?: number | null;
  flatlay_mode?: "auto" | "none";
}): Promise<Task> {
  return fetchJson("/api/tasks", { method: "POST", body: JSON.stringify(payload) });
}

export async function getTask(id: number): Promise<Task> {
  return fetchJson(`/api/tasks/${id}`);
}

export async function updateTask(id: number, patch: any): Promise<Task> {
  return fetchJson(`/api/tasks/${id}`, { method: "PATCH", body: JSON.stringify(patch) });
}

export async function deleteTask(id: number): Promise<void> {
  await fetchJson(`/api/tasks/${id}`, { method: "DELETE" });
}

export async function copyTask(id: number): Promise<Task> {
  return fetchJson(`/api/tasks/${id}/copy`, { method: "POST" });
}

export async function setCurrentVariant(taskId: number, variantId: number): Promise<void> {
  await fetchJson(`/api/tasks/${taskId}/variant/${variantId}/current`, { method: "PATCH" });
}

export async function reorderFloors(taskId: number, floorIds: number[]): Promise<void> {
  await fetchJson(`/api/tasks/${taskId}/floors/reorder`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ floor_ids: floorIds }),
  });
}

export async function agentChat(
  taskId: number,
  message: string,
  onDelta: (delta: string) => void,
  signal?: AbortSignal,
): Promise<void> {
  // Retry with exponential backoff on transient network errors.
  // User abort (signal) is not retried. HTTP 4xx is not retried.
  const MAX_RETRIES = 3;
  let attempt = 0;
  let receivedAny = false;
  while (true) {
    try {
      const r = await fetch(apiUrl("/api/agent/chat"), {
        method: "POST",
        headers: { "Content-Type": "application/json", ...authHeaders() },
        body: JSON.stringify({ task_id: taskId, message, resume: receivedAny }),
        signal,
      });
      if (!r.ok || !r.body) {
        const text = await r.text();
        const err = new Error(text || `HTTP ${r.status}`) as Error & { status?: number };
        err.status = r.status;
        throw err;
      }
      const reader = r.body.getReader();
      const dec = new TextDecoder();
      let buf = "";
      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        buf += dec.decode(value, { stream: true });
        const parts = buf.split("\n\n");
        buf = parts.pop() || "";
        for (const p of parts) {
          const line = p.trim();
          if (!line.startsWith("data:")) continue;
          const data = line.slice(5).trim();
          if (data === "[DONE]") return;
          try {
            const obj = JSON.parse(data);
            if (obj.delta) {
              receivedAny = true;
              onDelta(obj.delta);
            }
          } catch {
            /* ignore */
          }
        }
      }
      return;
    } catch (err) {
      // User-initiated abort: surface immediately, no retry
      if (signal?.aborted || (err as Error)?.name === "AbortError") throw err;
      // Client error (4xx): no retry
      const status = (err as { status?: number })?.status;
      if (typeof status === "number" && status >= 400 && status < 500) throw err;
      // 已经收到过内容的话,重试会导致重复文本 → 直接抛错让用户看到部分结果
      if (receivedAny) throw err;
      attempt += 1;
      if (attempt > MAX_RETRIES) throw err;
      const backoff = Math.min(8000, 500 * 2 ** (attempt - 1));
      console.warn(`[agentChat] transient error, retry ${attempt}/${MAX_RETRIES} in ${backoff}ms:`, (err as Error)?.message);
      await new Promise((r) => setTimeout(r, backoff));
    }
  }
}

export async function generatePlans(taskId: number, requirements: string = ""): Promise<{ ready: boolean; plans: Plan[]; readiness?: any }> {
  const r = await fetchJson<{ ok: boolean; ready?: boolean; plans: Plan[]; readiness?: any }>("/api/agent/plan", {
    method: "POST",
    body: JSON.stringify({ task_id: taskId, requirements }),
  });
  return { ready: r.ready !== false, plans: r.plans || [], readiness: r.readiness };
}

export async function adjustPlans(taskId: number, basePlanId: string, feedback: string): Promise<Plan[]> {
  const r = await fetchJson<{ ok: boolean; plans: Plan[] }>("/api/agent/plan/adjust", {
    method: "POST",
    body: JSON.stringify({ task_id: taskId, base_plan_id: basePlanId, feedback }),
  });
  return r.plans;
}

export async function confirmPlan(taskId: number, planId: string): Promise<void> {
  await fetchJson("/api/agent/confirm", {
    method: "POST",
    body: JSON.stringify({ task_id: taskId, plan_id: planId }),
  });
}

export async function planFloors(taskId: number, floorsCount: number): Promise<void> {
  await fetchJson("/api/generate/plan-floors", {
    method: "POST",
    body: JSON.stringify({ task_id: taskId, floors_count: floorsCount }),
  });
}

export async function generateAll(taskId: number, model?: string): Promise<{ ok: number; failed: number }> {
  return fetchJson("/api/generate/all", {
    method: "POST",
    body: JSON.stringify({ task_id: taskId, model }),
  });
}

/** 安全启动生成:先后端做 DMX preflight,通过才进入 generating 状态;失败抛错 */
export async function startGeneration(taskId: number, model?: string): Promise<{ ok: boolean; started: boolean; message: string }> {
  return fetchJson("/api/generate/start", {
    method: "POST",
    body: JSON.stringify({ task_id: taskId, model }),
  });
}

export async function regenerateFloor(floorId: number, extraPrompt?: string, model?: string) {
  return fetchJson("/api/generate/regenerate", {
    method: "POST",
    body: JSON.stringify({ floor_id: floorId, extra_prompt: extraPrompt, model }),
  });
}

export async function editVariant(variantId: number, instruction: string) {
  return fetchJson("/api/generate/edit", {
    method: "POST",
    body: JSON.stringify({ variant_id: variantId, instruction }),
  });
}

// ── Video (Seedance 2.0) ─────────────────────────────────────────

/** 提交视频任务 → 后端创建 Task(type='video', status='generating') 并启动 Seedance,
 *  立即返回项目 task_id(int)。前端用 listTasks/getTask 跟踪状态。 */
export async function submitVideo(payload: {
  image_url: string;
  prompt?: string;
  aspect_ratio?: string;
  duration?: number;
  quality?: "basic" | "high" | string;
  title?: string;
}): Promise<{ task_id: number; status: string }> {
  return fetchJson("/api/video/generate", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

/** 单独查询某个视频 Task 的状态(也可以直接用 getTask 拿完整 floors+variants)。 */
export async function getVideoStatus(taskId: number | string): Promise<VideoTask> {
  return fetchJson(`/api/video/status/${taskId}`);
}

export async function listDanceTemplates(): Promise<DanceTemplate[]> {
  return fetchJson("/api/video/templates");
}

/** 提交分镜脚本视频任务 → LLM+TTS+Seedance+FFmpeg 完整 pipeline */
export async function submitStoryboard(payload: {
  image_url: string;
  product_info: string;
  selling_points: string;
  n_scenes?: number;
  total_duration?: number;
  title?: string;
}): Promise<{ task_id: number; status: string }> {
  return fetchJson("/api/video/storyboard", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

/** 列出预存舞蹈动作模板（AnimateAnyone template_id） */
export async function listAnimateDanceTemplates(): Promise<DanceTemplate[]> {
  return fetchJson("/api/video/dance-templates");
}

/** 从参考视频提取骨架模板，返回 template_id */
export async function extractDanceTemplate(payload: {
  video_url: string;
  name?: string;
}): Promise<{ template_id: string }> {
  return fetchJson("/api/video/extract-template", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

/** 提交动作驱动视频任务（AnimateAnyone） */
export async function submitAnimate(payload: {
  image_url: string;
  template_id: string;
  video_ratio?: string;
  title?: string;
}): Promise<{ task_id: number; status: string }> {
  return fetchJson("/api/video/animate", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}
