import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  getPlatformContents,
  getPlatformMonitorPlatforms,
  getPlatformOverview,
  getPlatformProducts,
  getXhsMonitorDebug,
  getXhsMonitorReconcile,
  getXhsNoteMetrics,
  ignoreXhsSalesListing,
  restoreXhsSalesListing,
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

export function usePlatformContents(params: PlatformMonitorParams) {
  return useQuery({
    queryKey: ["platform-monitor", "contents", params],
    queryFn: () => getPlatformContents(params),
    refetchInterval: 60_000,
  });
}

export function useXhsMonitorDebug() {
  return useQuery({
    queryKey: ["platform-monitor", "xhs-debug"],
    queryFn: () => getXhsMonitorDebug(),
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

export function useXhsNoteMetrics(params: { limit?: number; offset?: number; matched_only?: boolean }) {
  return useQuery({
    queryKey: ["platform-monitor", "xhs-note-metrics", params],
    queryFn: () => getXhsNoteMetrics(params),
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

export function useIgnoreXhsSalesListing() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ productId, platform = "xhs" }: { productId: number; platform?: string }) =>
      ignoreXhsSalesListing(productId, platform),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["platform-monitor"] }),
  });
}

export function useRestoreXhsSalesListing() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ productId, platform = "xhs" }: { productId: number; platform?: string }) =>
      restoreXhsSalesListing(productId, platform),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["platform-monitor"] }),
  });
}
