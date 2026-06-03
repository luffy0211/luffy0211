import { api, toQuery } from "./client";
import type {
  BrowserMode,
  PlatformContentsResponse,
  PlatformMonitorDebugResponse,
  PlatformMonitorReconcileResponse,
  PlatformOverviewResponse,
  PlatformProductsResponse,
  PlatformMonitorPlatformsResponse,
  PlatformSnapshotTriggerResponse,
  XhsMonitorDebugResponse,
  XhsNoteMetricsResponse,
  XhsReconcileResponse,
  XhsSalesIgnoreResponse,
  XhsSnapshotTriggerResponse,
} from "@/lib/types";

export interface PlatformMonitorParams {
  platform?: string;
  days?: number;
  limit?: number;
  include_ignored?: boolean;
}

export const getPlatformOverview = (params?: PlatformMonitorParams) =>
  api.get<PlatformOverviewResponse>(
    `/platform-monitor/overview${toQuery(params as Record<string, unknown>)}`,
  );

export const getPlatformMonitorPlatforms = () =>
  api.get<PlatformMonitorPlatformsResponse>("/platform-monitor/platforms");

export const getPlatformProducts = (params?: PlatformMonitorParams) =>
  api.get<PlatformProductsResponse>(
    `/platform-monitor/products${toQuery(params as Record<string, unknown>)}`,
  );

export const getPlatformContents = (params?: PlatformMonitorParams) =>
  api.get<PlatformContentsResponse>(
    `/platform-monitor/contents${toQuery(params as Record<string, unknown>)}`,
  );

export const getPlatformMonitorDebug = (platform: string) =>
  api.get<PlatformMonitorDebugResponse>(
    `/platform-monitor/debug/${encodeURIComponent(platform)}`,
  );

export const getXhsMonitorDebug = () =>
  api.get<XhsMonitorDebugResponse>("/platform-monitor/debug/xhs");

export const getPlatformMonitorReconcile = (platform: string) =>
  api.get<PlatformMonitorReconcileResponse>(
    `/platform-monitor/debug/${encodeURIComponent(platform)}/reconcile`,
  );

export const getXhsMonitorReconcile = () =>
  api.get<XhsReconcileResponse>("/platform-monitor/debug/xhs/reconcile");

export const getXhsNoteMetrics = (params?: { limit?: number; offset?: number; matched_only?: boolean }) =>
  api.get<XhsNoteMetricsResponse>(
    `/xhs-note-monitor/metrics${toQuery(params as Record<string, unknown>)}`,
  );

export const triggerXhsSalesSnapshot = (browserMode: BrowserMode = "foreground") =>
  api.post<XhsSnapshotTriggerResponse>("/platform-monitor/debug/xhs/sales-snapshot", {
    browser_mode: browserMode,
  });

export const triggerPlatformSalesSnapshot = (
  platform: string,
  browserMode: BrowserMode = "foreground",
) =>
  api.post<PlatformSnapshotTriggerResponse>(
    `/platform-monitor/debug/${encodeURIComponent(platform)}/sales-snapshot`,
    {
      browser_mode: browserMode,
    },
  );

export const triggerPlatformContentSnapshot = (
  platform: string,
  browserMode: BrowserMode = "foreground",
) =>
  api.post<PlatformSnapshotTriggerResponse>(
    `/platform-monitor/debug/${encodeURIComponent(platform)}/content-snapshot`,
    {
      browser_mode: browserMode,
    },
  );

export const triggerXhsContentSnapshot = (browserMode: BrowserMode = "foreground") =>
  api.post<XhsSnapshotTriggerResponse>("/platform-monitor/debug/xhs/content-snapshot", {
    browser_mode: browserMode,
  });

export const ignorePlatformSalesListing = (productId: number, platform: string) =>
  api.post<XhsSalesIgnoreResponse>(`/platform-monitor/products/${productId}/sales-ignore`, {
    platform,
    reason: "confirmed_missing",
  });

export const ignoreXhsSalesListing = (productId: number) =>
  ignorePlatformSalesListing(productId, "xhs");

export const restorePlatformSalesListing = (productId: number, platform: string) =>
  api.del<XhsSalesIgnoreResponse>(
    `/platform-monitor/products/${productId}/sales-ignore?platform=${encodeURIComponent(platform)}`,
  );

export const restoreXhsSalesListing = (productId: number) =>
  restorePlatformSalesListing(productId, "xhs");
