import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  getContentStats,
  listContents,
  listHotContents,
  triggerContentSnapshot,
  getContentTrends,
} from "@/lib/api/content-monitor";
import type { BrowserMode } from "@/lib/types";

export function useContentStats() {
  return useQuery({
    queryKey: ["content-monitor", "stats"],
    queryFn: () => getContentStats(),
    refetchInterval: 60_000,
  });
}

export function useContentList(params?: { platform?: string; status?: string }) {
  return useQuery({
    queryKey: ["content-monitor", "contents", params],
    queryFn: () => listContents(params),
  });
}

export function useHotContents() {
  return useQuery({
    queryKey: ["content-monitor", "hot"],
    queryFn: () => listHotContents(),
  });
}

export function useTriggerContentSnapshot() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (browserMode: BrowserMode = "foreground") => triggerContentSnapshot(browserMode),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["content-monitor"] }),
  });
}

export function useContentTrends(days = 7) {
  return useQuery({
    queryKey: ["content-monitor", "trends", days],
    queryFn: () => getContentTrends(days),
  });
}
