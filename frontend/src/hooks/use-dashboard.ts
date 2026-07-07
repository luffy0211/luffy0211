import { useQuery } from "@tanstack/react-query";
import { getStats, getRecentActivities } from "@/lib/api/dashboard";

export function useDashboardStats() {
  return useQuery({
    queryKey: ["dashboard", "stats"],
    queryFn: () => getStats(),
    refetchInterval: 30_000,
  });
}

export function useRecentActivities() {
  return useQuery({
    queryKey: ["dashboard", "recent-activities"],
    queryFn: () => getRecentActivities(),
    refetchInterval: 15_000,
  });
}
