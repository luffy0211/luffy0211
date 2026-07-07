import { api } from "./client";
import type { DashboardStats, RecentTask } from "@/lib/types";

export const getStats = () => api.get<DashboardStats>("/dashboard/stats");
export const getRecentActivities = () =>
  api.get<RecentTask[]>("/dashboard/recent-activities");
