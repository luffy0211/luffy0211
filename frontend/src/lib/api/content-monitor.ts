import { api, toQuery } from "./client";
import type { ContentStats, ContentListResponse, HotContentResponse, ContentTrendsResponse } from "@/lib/types";
import type { BrowserMode } from "@/lib/types";

export const getContentStats = () => api.get<ContentStats>("/content-monitor/stats");

export const listContents = (params?: { platform?: string; status?: string; limit?: number; offset?: number }) =>
  api.get<ContentListResponse>(`/content-monitor/contents${toQuery(params as Record<string, unknown>)}`);

export const listHotContents = () => api.get<HotContentResponse>("/content-monitor/hot-contents");

export const triggerContentSnapshot = (browserMode: BrowserMode = "foreground") =>
  api.post<{ total_snapshots: number }>("/content-monitor/snapshot", {
    browser_mode: browserMode,
  });

export const getContentTrends = (days = 7) =>
  api.get<ContentTrendsResponse>(`/content-monitor/trends${toQuery({ days })}`);
