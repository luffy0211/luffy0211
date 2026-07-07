import { API_PREFIX, getToken } from "./client";

export function notifyStreamUrl(): string {
  const token = getToken();
  return `${API_PREFIX}/notify/stream${token ? `?token=${encodeURIComponent(token)}` : ""}`;
}
