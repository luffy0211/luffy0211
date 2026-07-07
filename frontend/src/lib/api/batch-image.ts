import { api, toQuery } from "./client";
import type { BatchImageTask, CreateBatchImageBody } from "@/lib/types";

export const createBatchImageTask = (body: CreateBatchImageBody) =>
  api.post<BatchImageTask>("/batch-image/tasks", body);

export const listBatchImageTasks = (params?: {
  page?: number;
  page_size?: number;
  status?: string;
}) => api.get<{ total: number; items: BatchImageTask[] }>(
  `/batch-image/tasks${toQuery(params as Record<string, unknown>)}`,
);

export const getBatchImageTask = (id: number) =>
  api.get<BatchImageTask>(`/batch-image/tasks/${id}`);

export const deleteBatchImageTask = (id: number) =>
  api.del<{ message: string }>(`/batch-image/tasks/${id}`);

export const cancelBatchImageTask = (id: number) =>
  api.post<{ message: string }>(`/batch-image/tasks/${id}/cancel`);
