import { api, toQuery } from "./client";
import type { BrowserMode, SelectionTask, SelectionTaskListResponse, Product } from "@/lib/types";

function requirePositiveId(id: number, label: string) {
  if (!Number.isInteger(id) || id <= 0) {
    throw new Error(`${label}无效`);
  }
}

export const createSelectionTask = (body?: {
  max_items?: number;
  browser_mode?: BrowserMode;
}) =>
  api.post<SelectionTask>("/selection/tasks", {
    max_items: body?.max_items ?? 0,
    browser_mode: body?.browser_mode ?? "foreground",
  });

export const listSelectionTasks = (params?: {
  page?: number;
  page_size?: number;
  status?: string;
}) => api.get<SelectionTaskListResponse>(
  `/selection/tasks${toQuery(params as Record<string, unknown>)}`,
);

export const getSelectionTask = (id: number) => {
  requirePositiveId(id, "选品任务 ID");
  return api.get<SelectionTask>(`/selection/tasks/${id}`);
};

export const deleteSelectionTask = (id: number) => {
  requirePositiveId(id, "选品任务 ID");
  return api.del<{ message: string }>(`/selection/tasks/${id}`);
};

export const cancelSelectionTask = (id: number) => {
  requirePositiveId(id, "选品任务 ID");
  return api.post<{ message: string }>(`/selection/tasks/${id}/cancel`);
};

export const getSelectionTaskProducts = (taskId: number) => {
  requirePositiveId(taskId, "选品任务 ID");
  return api.get<Product[]>(`/selection/tasks/${taskId}/products`);
};
