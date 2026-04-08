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

export function getFullUrl(path: string): string {
  if (path.startsWith("http")) return path;
  return `${API_BASE}${path}`;
}
