import { api } from "./client";
import { toQuery } from "./client";
import type {
  RiskAudit,
  HotProduct,
  DelistCandidate,
  MonitoredProduct,
  DailyBatchResult,
  BrowserMode,
  FailureLedgerQuery,
  FailureLedgerResponse,
} from "@/lib/types";

export const getRiskAudit = () => api.get<RiskAudit>("/monitor/risk-audit");
export const runDailyBatch = (body?: { browser_mode?: BrowserMode }) =>
  api.post<DailyBatchResult>("/monitor/daily-batch", {
    browser_mode: body?.browser_mode ?? "foreground",
  });
export const listHotProducts = () => api.get<HotProduct[]>("/monitor/hot-products");
export const listDelistCandidates = () =>
  api.get<DelistCandidate[]>("/monitor/delist-candidates");
export const listMonitoredProducts = () =>
  api.get<MonitoredProduct[]>("/monitor/monitored-products");
export const removeMonitoredProduct = (id: number) =>
  api.del<{ ok: boolean }>(`/monitor/monitored-products/${id}`);
export const listFailures = (params?: FailureLedgerQuery) =>
  api.get<FailureLedgerResponse>(
    `/monitor/failures${toQuery(params ? { ...params } : undefined)}`,
  );
