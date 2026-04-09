const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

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

export async function downloadZip(imageUrls: string[]): Promise<Blob> {
  const res = await fetch(`${API_BASE}/api/download-zip`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(imageUrls),
  });
  if (!res.ok) throw new Error(`downloadZip failed: ${res.statusText}`);
  return res.blob();
}

export async function jimengCompose(params: {
  tryon_image_url: string;
  ref_image_url: string;
  clothing_desc?: string;
  pose?: string;
}): Promise<{ url: string; pose: string }> {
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

export function getFullUrl(path: string): string {
  if (path.startsWith("http")) return path;
  return `${API_BASE}${path}`;
}
