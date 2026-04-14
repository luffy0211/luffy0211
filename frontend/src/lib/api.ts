const API_BASE = process.env.NEXT_PUBLIC_API_URL || (typeof window !== 'undefined' ? window.location.origin : "http://localhost:8000");

/** Return the API base URL (for use in components that need to build URLs) */
export function getApiBase(): string {
  return API_BASE;
}

export async function uploadFile(file: File, category: string = "skus"): Promise<{ id: string; url: string }> {
  const form = new FormData();
  form.append("file", file);
  const res = await fetch(`${API_BASE}/api/upload?category=${category}`, { method: "POST", body: form });
  if (!res.ok) throw new Error(`upload failed: ${res.statusText}`);
  return res.json();
}

export async function removeBg(file: File): Promise<{ id: string; url: string }> {
  const form = new FormData();
  form.append("file", file);
  const res = await fetch(`${API_BASE}/api/remove-bg`, { method: "POST", body: form });
  if (!res.ok) throw new Error(`removeBg failed: ${res.statusText}`);
  return res.json();
}

export async function tryOn(
  modelImageUrl: string,
  garmentImageUrl: string,
  category: string
): Promise<{ id: string; url: string }> {
  const res = await fetch(`${API_BASE}/api/try-on`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      model_image_url: modelImageUrl,
      garment_image_url: garmentImageUrl,
      category,
    }),
  });
  if (!res.ok) throw new Error(`tryOn failed: ${res.statusText}`);
  return res.json();
}

export async function composeBatch(params: {
  tryon_image_urls: string[];
  transparent_image_urls: string[];
  background_url: string;
}): Promise<{
  batch_id: string;
  main_images: string[];
  white_bg: string | null;
  sku_images: string[];
}> {
  const res = await fetch(`${API_BASE}/api/compose-batch`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(params),
  });
  if (!res.ok) throw new Error(`composeBatch failed: ${res.statusText}`);
  return res.json();
}

export async function downloadZip(imageUrls: string[], labels?: string[]): Promise<Blob> {
  const res = await fetch(`${API_BASE}/api/download-zip`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ image_urls: imageUrls, labels: labels ?? [] }),
  });
  if (!res.ok) throw new Error(`downloadZip failed: ${res.statusText}`);
  return res.blob();
}

export async function jimengCompose(params: {
  tryon_image_url: string;
  ref_image_url: string;
  model_image_url?: string;
  clothing_desc?: string;
  category?: string;
  style?: string;
}): Promise<{ url: string; style: string }> {
  const res = await fetch(`${API_BASE}/api/jimeng/compose`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(params),
  });
  if (!res.ok) {
    const detail = await res.text();
    throw new Error(`jimengCompose failed: ${detail}`);
  }
  return res.json();
}

export async function jimengWhite(params: {
  tryon_image_url: string;
  clothing_desc?: string;
}): Promise<{ url: string }> {
  const res = await fetch(`${API_BASE}/api/jimeng/white`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(params),
  });
  if (!res.ok) {
    const detail = await res.text();
    throw new Error(`jimengWhite failed: ${detail}`);
  }
  return res.json();
}

export async function jimengRembg(imageUrl: string): Promise<{ url: string }> {
  const res = await fetch(`${API_BASE}/api/jimeng/rembg`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ image_url: imageUrl }),
  });
  if (!res.ok) {
    const detail = await res.text();
    throw new Error(`jimengRembg failed: ${detail}`);
  }
  return res.json();
}

export async function jimengSkuWhite(imageUrl: string): Promise<{ url: string }> {
  const res = await fetch(`${API_BASE}/api/jimeng/sku-white`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ image_url: imageUrl }),
  });
  if (!res.ok) {
    const detail = await res.text();
    throw new Error(`jimengSkuWhite failed: ${detail}`);
  }
  return res.json();
}

export async function composeWhiteBg(
  transparentImageUrl: string
): Promise<{ url: string }> {
  const res = await fetch(`${API_BASE}/api/compose`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      transparent_image_url: transparentImageUrl,
      background_urls: [],
      tryon_image_url: "",
      sku_name: "sku",
    }),
  });
  if (!res.ok) throw new Error(`composeWhiteBg failed: ${res.statusText}`);
  const data = await res.json();
  const whiteBg = data.images?.find((img: { type: string }) => img.type === "white_bg");
  return { url: whiteBg?.url ?? data.images?.[0]?.url };
}

export async function composeMain(params: {
  tryon_image_urls: string[];
  background_url: string;
  count?: number;
}): Promise<{ batch_id: string; main_images: string[] }> {
  const res = await fetch(`${API_BASE}/api/compose-main`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(params),
  });
  if (!res.ok) throw new Error(`composeMain failed: ${res.statusText}`);
  return res.json();
}

export async function jimengMain(params: {
  tryon_image_url: string;
  ref_image_url: string;
  clothing_desc?: string;
  category?: string;
  num_people?: number;
  count?: number;
}): Promise<{ main_images: string[] }> {
  const res = await fetch(`${API_BASE}/api/jimeng/main`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(params),
  });
  if (!res.ok) {
    const detail = await res.text();
    throw new Error(`jimengMain failed: ${detail}`);
  }
  return res.json();
}

export async function composeMainLayout(params: {
  scene_image_urls: string[];
  count?: number;
  size_w?: number;
  size_h?: number;
}): Promise<{ batch_id: string; main_images: string[] }> {
  const res = await fetch(`${API_BASE}/api/compose-main-layout`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(params),
  });
  if (!res.ok) {
    const detail = await res.text();
    throw new Error(`composeMainLayout failed: ${detail}`);
  }
  return res.json();
}

export async function composeHeroSide(params: {
  scene_image_urls: string[];
  count?: number;
  size_w?: number;
  size_h?: number;
}): Promise<{ batch_id: string; main_images: string[] }> {
  const res = await fetch(`${API_BASE}/api/compose-hero-side`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(params),
  });
  if (!res.ok) {
    const detail = await res.text();
    throw new Error(`composeHeroSide failed: ${detail}`);
  }
  return res.json();
}

export async function composeHeroMain(params: {
  scene_image_urls: string[];
  model_image_url?: string;
  clothing_desc?: string;
  category?: string;
  count?: number;
}): Promise<{ main_images: string[] }> {
  const res = await fetch(`${API_BASE}/api/jimeng/hero-main`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(params),
  });
  if (!res.ok) {
    const detail = await res.text();
    throw new Error(`composeHeroMain failed: ${detail}`);
  }
  return res.json();
}

export async function regenerateHero(params: {
  scene_image_urls: string[];
  model_image_url?: string;
  clothing_desc?: string;
  index: number;
}): Promise<{ url: string; index: number }> {
  const res = await fetch(`${API_BASE}/api/jimeng/hero-regenerate`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(params),
  });
  if (!res.ok) {
    const detail = await res.text();
    throw new Error(`regenerateHero failed: ${detail}`);
  }
  return res.json();
}

export async function splitScene(params: {
  image_url: string;
  parent_id: string;
  parent_label: string;
}): Promise<{
  crops: Array<{ id: string; url: string; label: string; row: number; col: number }>;
  grid: { rows: number; cols: number };
}> {
  const res = await fetch(`${API_BASE}/api/upload/split-scene`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(params),
  });
  if (!res.ok) throw new Error(`splitScene failed: ${res.statusText}`);
  return res.json();
}

export async function composeSceneHero(params: {
  scene_image_urls: string[];
  count?: number;
}): Promise<{ batch_id: string; main_images: string[] }> {
  const res = await fetch(`${API_BASE}/api/compose-scene-hero`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(params),
  });
  if (!res.ok) {
    const detail = await res.text();
    throw new Error(`composeSceneHero failed: ${detail}`);
  }
  return res.json();
}

export function getFullUrl(path: string): string {
  if (path.startsWith("http")) return path;
  return `${API_BASE}${path}`;
}

// ── Dance Video API ──

export async function generateDanceVideo(params: {
  image_url: string;
  dance_template_id: string;
  music_id?: string | null;
  duration?: number;
  aspect_ratio?: string;
  quality?: string;
  prompt?: string;
}): Promise<{ task_id: string; status: string; message: string }> {
  const res = await fetch(`${API_BASE}/api/dance/generate`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(params),
  });
  if (!res.ok) {
    const detail = await res.text();
    throw new Error(`generateDanceVideo failed: ${detail}`);
  }
  return res.json();
}

export async function getDanceTaskStatus(taskId: string): Promise<{
  task_id: string;
  status: string;
  progress: number;
  video_url: string | null;
  error: string | null;
}> {
  const res = await fetch(`${API_BASE}/api/dance/status/${taskId}`);
  if (!res.ok) throw new Error(`getDanceTaskStatus failed: ${res.statusText}`);
  return res.json();
}

export async function getDanceTemplates(): Promise<
  Array<{
    id: string;
    name: string;
    preview_url: string;
    video_url: string;
    duration: number;
    description: string;
  }>
> {
  const res = await fetch(`${API_BASE}/api/dance/templates`);
  if (!res.ok) throw new Error(`getDanceTemplates failed: ${res.statusText}`);
  return res.json();
}

export async function getDanceMusic(): Promise<
  Array<{
    id: string;
    name: string;
    url: string;
    duration: number;
    description: string;
  }>
> {
  const res = await fetch(`${API_BASE}/api/dance/music`);
  if (!res.ok) throw new Error(`getDanceMusic failed: ${res.statusText}`);
  return res.json();
}

export async function uploadDanceTemplate(file: File, name?: string): Promise<{ id: string; name: string; preview_url: string; video_url: string }> {
  const form = new FormData();
  form.append("file", file);
  if (name) form.append("name", name);
  const res = await fetch(`${API_BASE}/api/dance/upload-template`, { method: "POST", body: form });
  if (!res.ok) throw new Error(`uploadDanceTemplate failed: ${res.statusText}`);
  return res.json();
}

export async function uploadDanceMusic(file: File, name?: string): Promise<{ id: string; name: string; url: string }> {
  const form = new FormData();
  form.append("file", file);
  if (name) form.append("name", name);
  const res = await fetch(`${API_BASE}/api/dance/upload-music`, { method: "POST", body: form });
  if (!res.ok) throw new Error(`uploadDanceMusic failed: ${res.statusText}`);
  return res.json();
}

export async function overlayText(params: {
  image_url: string;
  texts: string[];
  position?: string;
  font_size?: number;
  offset_x?: number;
  offset_y?: number;
  abs_x?: number;
  abs_y?: number;
}): Promise<{ url: string }> {
  const res = await fetch(`${API_BASE}/api/overlay-text`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(params),
  });
  if (!res.ok) {
    const detail = await res.text();
    throw new Error(`overlayText failed: ${detail}`);
  }
  return res.json();
}

export async function applyTemplate(params: {
  main_image_url: string;
  template_url: string;
  position_x?: number;
  position_y?: number;
  scale?: number;
}): Promise<{ success: boolean; url?: string; error?: string }> {
  const res = await fetch(`${API_BASE}/api/text-template/apply`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(params),
  });
  if (!res.ok) {
    const detail = await res.text();
    throw new Error(`applyTemplate failed: ${detail}`);
  }
  return res.json();
}
