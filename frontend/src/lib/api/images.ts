import { API_PREFIX, getToken } from "./client";

export function productImageUrl(productId: number): string {
  const token = getToken();
  return `${API_PREFIX}/products/images/${productId}${token ? `?token=${encodeURIComponent(token)}` : ""}`;
}
