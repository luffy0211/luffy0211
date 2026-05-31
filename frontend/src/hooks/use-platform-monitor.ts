import { useQuery } from "@tanstack/react-query";
import {
  getPlatformContents,
  getPlatformOverview,
  getPlatformProducts,
  type PlatformMonitorParams,
} from "@/lib/api/platform-monitor";

export function usePlatformOverview(params: PlatformMonitorParams) {
  return useQuery({
    queryKey: ["platform-monitor", "overview", params],
    queryFn: () => getPlatformOverview(params),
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
