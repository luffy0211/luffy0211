import { api, toQuery } from "./client";
import type {
  PlatformContentsResponse,
  PlatformOverviewResponse,
  PlatformProductsResponse,
  XhsMonitorDebugResponse,
  XhsSnapshotTriggerResponse,
} from "@/lib/types";

export interface PlatformMonitorParams {
  platform?: string;
  days?: number;
  limit?: number;
}

export const getPlatformOverview = (params?: PlatformMonitorParams) =>
  api.get<PlatformOverviewResponse>(
    `/platform-monitor/overview${toQuery(params as Record<string, unknown>)}`,
  );

export const getPlatformProducts = (params?: PlatformMonitorParams) =>
  api.get<PlatformProductsResponse>(
    `/platform-monitor/products${toQuery(params as Record<string, unknown>)}`,
  );

export const getPlatformContents = (params?: PlatformMonitorParams) =>
  api.get<PlatformContentsResponse>(
    `/platform-monitor/contents${toQuery(params as Record<string, unknown>)}`,
  );

export const getXhsMonitorDebug = () =>
  api.get<XhsMonitorDebugResponse>("/platform-monitor/debug/xhs");

export const triggerXhsSalesSnapshot = (browserMode: "hidden" | "foreground" = "hidden") =>
  api.post<XhsSnapshotTriggerResponse>("/platform-monitor/debug/xhs/sales-snapshot", {
    browser_mode: browserMode,
  });

export const triggerXhsContentSnapshot = () =>
  api.post<XhsSnapshotTriggerResponse>("/platform-monitor/debug/xhs/content-snapshot");
