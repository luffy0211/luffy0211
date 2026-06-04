import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  getPlatformContents,
  getPlatformMonitorDebug,
  getPlatformMonitorPlatforms,
  getPlatformMonitorReconcile,
  getPlatformOverview,
  getPlatformProducts,
  getXhsMonitorDebug,
  getXhsMonitorReconcile,
  getXhsNoteMetrics,
  ignorePlatformSalesListing,
  ignoreXhsSalesListing,
  restorePlatformSalesListing,
  restoreXhsSalesListing,
  triggerPlatformContentSnapshot,
  triggerPlatformSalesSnapshot,
  triggerXhsContentSnapshot,
  triggerXhsSalesSnapshot,
  type PlatformMonitorParams,
} from "@/lib/api/platform-monitor";
import type { BrowserMode } from "@/lib/types";

export function usePlatformOverview(params: PlatformMonitorParams) {
  return useQuery({
    queryKey: ["platform-monitor", "overview", params],
    queryFn: () => getPlatformOverview(params),
    refetchInterval: 60_000,
  });
}

export function usePlatformMonitorPlatforms() {
  return useQuery({
    queryKey: ["platform-monitor", "platforms"],
    queryFn: () => getPlatformMonitorPlatforms(),
    refetchInterval: 60_000,
  });
}

export function usePlatformProducts(params: PlatformMonitorParams) {
  return useQuery({
    queryKey: ["platform-monitor", "products", params],
    queryFn: () => getPlatformProducts(params),
    refetchInterval: 60_000,
  });
}

export function usePlatformContents(params: PlatformMonitorParams & { enabled?: boolean }) {
  const { enabled = true, ...queryParams } = params;
  return useQuery({
    queryKey: ["platform-monitor", "contents", queryParams],
    queryFn: () => getPlatformContents(queryParams),
    enabled,
    refetchInterval: enabled ? 60_000 : false,
  });
}

export function useXhsMonitorDebug() {
  return useQuery({
    queryKey: ["platform-monitor", "xhs-debug"],
    queryFn: () => getXhsMonitorDebug(),
    refetchInterval: 60_000,
  });
}

export function usePlatformMonitorDebug(platform: string) {
  return useQuery({
    queryKey: ["platform-monitor", "debug", platform],
    queryFn: () => getPlatformMonitorDebug(platform),
    enabled: !!platform,
    refetchInterval: 60_000,
  });
}

export function useXhsMonitorReconcile() {
  return useQuery({
    queryKey: ["platform-monitor", "xhs-reconcile"],
    queryFn: () => getXhsMonitorReconcile(),
    refetchInterval: 60_000,
  });
}

export function usePlatformMonitorReconcile(platform: string) {
  return useQuery({
    queryKey: ["platform-monitor", "reconcile", platform],
    queryFn: () => getPlatformMonitorReconcile(platform),
    enabled: !!platform,
    refetchInterval: 60_000,
  });
}

export function useXhsNoteMetrics(params: { limit?: number; offset?: number; matched_only?: boolean; enabled?: boolean }) {
  const { enabled = true, ...queryParams } = params;
  return useQuery({
    queryKey: ["platform-monitor", "xhs-note-metrics", queryParams],
    queryFn: () => getXhsNoteMetrics(queryParams),
    enabled,
    refetchInterval: 60_000,
  });
}

export function useTriggerXhsSalesSnapshot() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (browserMode: BrowserMode = "foreground") => triggerXhsSalesSnapshot(browserMode),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["platform-monitor"] }),
  });
}

export function useTriggerPlatformSalesSnapshot() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({
      platform,
      browserMode = "foreground",
    }: {
      platform: string;
      browserMode?: BrowserMode;
    }) => triggerPlatformSalesSnapshot(platform, browserMode),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["platform-monitor"] }),
  });
}

export function useTriggerXhsContentSnapshot() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (browserMode: BrowserMode = "foreground") => triggerXhsContentSnapshot(browserMode),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["platform-monitor"] }),
  });
}

export function useTriggerPlatformContentSnapshot() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({
      platform,
      browserMode = "foreground",
    }: {
      platform: string;
      browserMode?: BrowserMode;
    }) => triggerPlatformContentSnapshot(platform, browserMode),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["platform-monitor"] }),
  });
}

export function useIgnoreXhsSalesListing() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (productId: number) => ignoreXhsSalesListing(productId),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["platform-monitor"] }),
  });
}

export function useIgnorePlatformSalesListing() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ productId, platform }: { productId: number; platform: string }) =>
      ignorePlatformSalesListing(productId, platform),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["platform-monitor"] }),
  });
}

export function useRestoreXhsSalesListing() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (productId: number) => restoreXhsSalesListing(productId),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["platform-monitor"] }),
  });
}

export function useRestorePlatformSalesListing() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ productId, platform }: { productId: number; platform: string }) =>
      restorePlatformSalesListing(productId, platform),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["platform-monitor"] }),
  });
}
