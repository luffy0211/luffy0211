import { api } from "./client";
import type { Platform } from "@/lib/types";

export const listPlatforms = (verify?: boolean, codes?: string[]) => {
  const params = new URLSearchParams();
  if (verify) params.set("verify", "true");
  if (codes?.length) params.set("codes", codes.join(","));
  const query = params.toString();
  return api.get<Platform[]>(`/platforms${query ? `?${query}` : ""}`);
};
export const triggerLogin = (code: string) => api.post<unknown>(`/platforms/${code}/login`);
export const triggerLogout = (code: string) => api.post<unknown>(`/platforms/${code}/logout`);
