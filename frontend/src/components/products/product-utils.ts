import type { Product } from "@/lib/types";

export function priceFen(value: string | null | undefined): number {
  if (!value) return 0;
  const n = parseFloat(value);
  return Number.isFinite(n) ? n : 0;
}

export function formatPriceYuan(value: string | null | undefined): string {
  return (priceFen(value) / 10).toFixed(2);
}

export function getProductTitle(p: Product): string {
  return p.sale_title || p.title || "未命名商品";
}

export function countImages(s: string | null | undefined): number {
  if (!s || !s.trim()) return 0;
  return s.split(";").filter((x) => x.trim()).length;
}
