import { api, toQuery } from "./client";
import type { SeedanceTask, CreateSeedanceBody } from "@/lib/types";

export const createSeedanceTask = (body: CreateSeedanceBody) =>
  api.post<SeedanceTask>("/seedance/tasks", body);

export const listSeedanceTasks = (params?: {
  page?: number;
  page_size?: number;
  status?: string;
}) => api.get<{ total: number; items: SeedanceTask[] }>(
  `/seedance/tasks${toQuery(params as Record<string, unknown>)}`,
);

export const getSeedanceTask = (id: number) =>
  api.get<SeedanceTask>(`/seedance/tasks/${id}`);

export const deleteSeedanceTask = (id: number) =>
  api.del<{ message: string }>(`/seedance/tasks/${id}`);

export const cancelSeedanceTask = (id: number) =>
  api.post<{ message: string }>(`/seedance/tasks/${id}/cancel`);
