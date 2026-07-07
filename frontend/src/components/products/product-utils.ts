import type { Product } from "@/lib/types";

export function priceFen(value: string | null | undefined): number {
  if (!value) return 0;
  // Handle price ranges like "39-59" — take the lower bound
  const cleaned = value.replace(/[^0-9.\-]/g, "");
  const dashIdx = cleaned.indexOf("-");
  const n = parseFloat(dashIdx > 0 ? cleaned.slice(0, dashIdx) : cleaned);
  return Number.isFinite(n) ? n : 0;
}

export function formatPriceYuan(value: string | null | undefined): string {
  const raw = priceFen(value);
  if (raw === 0) return "—";
  // Normalize: 3e3e stores raw yuan or fen; tmall/taobao stores jiao (/10)
  let yuan: number;
  if (raw >= 1000) yuan = raw / 100;       // fen -> yuan (3e3e)
  else if (raw >= 100) yuan = raw / 10;     // jiao -> yuan (tmall/taobao)
  else yuan = raw;                           // already yuan (3e3e small)
  return yuan.toFixed(2);
}

export function getProductTitle(p: Product): string {
  return p.sale_title || p.title || "未命名商品";
}

export function formatPriceDisplay(value: string | null | undefined): string {
  // If the value contains a dash, it's a price range — normalize both ends
  if (value && value.includes("-")) {
    const parts = value.replace(/[^0-9.\-]/g, "").split("-");
    const lo = parseFloat(parts[0]);
    const hi = parseFloat(parts[1] || parts[0]);
    if (!Number.isFinite(lo) || !Number.isFinite(hi)) return formatPriceYuan(value);
    const loYuan = lo >= 1000 ? lo / 100 : lo >= 100 ? lo / 10 : lo;
    const hiYuan = hi >= 1000 ? hi / 100 : hi >= 100 ? hi / 10 : hi;
    return `${loYuan.toFixed(0)}-${hiYuan.toFixed(0)}`;
  }
  return formatPriceYuan(value);
}

export function countImages(s: string | null | undefined): number {
  if (!s || !s.trim()) return 0;
  return s.split(";").filter((x) => x.trim()).length;
}
