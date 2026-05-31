import { api, toQuery } from "./client";
import type {
  PlatformContentsResponse,
  PlatformOverviewResponse,
  PlatformProductsResponse,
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
