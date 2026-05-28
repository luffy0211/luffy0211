import { api } from "./client";
import type {
  RiskAudit,
  HotProduct,
  DelistCandidate,
  MonitoredProduct,
  DailyBatchResult,
} from "@/lib/types";

export const getRiskAudit = () => api.get<RiskAudit>("/monitor/risk-audit");
export const runDailyBatch = () => api.post<DailyBatchResult>("/monitor/daily-batch");
export const listHotProducts = () => api.get<HotProduct[]>("/monitor/hot-products");
export const listDelistCandidates = () =>
  api.get<DelistCandidate[]>("/monitor/delist-candidates");
export const listMonitoredProducts = () =>
  api.get<MonitoredProduct[]>("/monitor/monitored-products");
export const removeMonitoredProduct = (id: number) =>
  api.del<{ ok: boolean }>(`/monitor/monitored-products/${id}`);
