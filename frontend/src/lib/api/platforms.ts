import { api } from "./client";
import type { Platform } from "@/lib/types";

export const listPlatforms = (verify?: boolean) =>
  api.get<Platform[]>(`/platforms${verify ? "?verify=true" : ""}`);
export const triggerLogin = (code: string) => api.post<unknown>(`/platforms/${code}/login`);
export const triggerLogout = (code: string) => api.post<unknown>(`/platforms/${code}/logout`);
