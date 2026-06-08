import { api, toQuery } from "./client";
import type {
  BrowserMode,
  Task,
  TaskListResponse,
  TaskQueryParams,
  CreateCrawlTaskBody,
  CreateUploadTaskBody,
} from "@/lib/types";

export const listTasks = (params?: TaskQueryParams) =>
  api.get<TaskListResponse>(`/tasks${toQuery(params as Record<string, unknown>)}`);

export const getTask = (id: number) => api.get<Task>(`/tasks/${id}`);

export const createCrawlTask = (body: CreateCrawlTaskBody) =>
  api.post<Task>("/tasks/crawl", body);

export const createUploadTask = (body: CreateUploadTaskBody) =>
  api.post<Task>("/tasks/upload", body);

export const cancelTask = (id: number) => api.put<unknown>(`/tasks/${id}/cancel`);

export const batchDeleteTasks = (ids: number[]) =>
  api.del<{ message: string }>("/tasks", { ids });

export const exportTracking = (body?: {
  schedule_type?: string;
  scheduled_at?: string;
  cron_expr?: string;
  account_id?: number;
  account_name?: string;
  browser_mode?: BrowserMode;
}) => api.post<Task>("/tasks/tracking-export", body || {});

export const exportUnmarkedTracking = (body?: {
  schedule_type?: string;
  scheduled_at?: string;
  cron_expr?: string;
  account_id?: number;
  account_name?: string;
  browser_mode?: BrowserMode;
}) => api.post<Task>("/tasks/tracking-export-unmarked", body || {});

export const afterSaleQuery = (body?: {
  keywords?: string[];
  schedule_type?: string;
  account_id?: number;
  account_name?: string;
  browser_mode?: BrowserMode;
}) => api.post<Task>("/tasks/after-sale-query", body || {});
