import { api, toQuery } from "./client";
import type { SelectionTask, SelectionTaskListResponse, Product } from "@/lib/types";

export const createSelectionTask = (max_items?: number) =>
  api.post<SelectionTask>("/selection/tasks", { max_items: max_items ?? 0 });

export const listSelectionTasks = (params?: {
  page?: number;
  page_size?: number;
  status?: string;
}) => api.get<SelectionTaskListResponse>(
  `/selection/tasks${toQuery(params as Record<string, unknown>)}`,
);

export const getSelectionTask = (id: number) =>
  api.get<SelectionTask>(`/selection/tasks/${id}`);

export const deleteSelectionTask = (id: number) =>
  api.del<{ message: string }>(`/selection/tasks/${id}`);

export const cancelSelectionTask = (id: number) =>
  api.post<{ message: string }>(`/selection/tasks/${id}/cancel`);

export const getSelectionTaskProducts = (taskId: number) =>
  api.get<Product[]>(`/selection/tasks/${taskId}/products`);
