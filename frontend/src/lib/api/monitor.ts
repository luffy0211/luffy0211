import { API_PREFIX, ApiError, AuthExpiredError, api, getToken } from "./client";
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
  FailureLedgerSummary,
  FailureLedgerSummaryQuery,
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
export const getFailureSummary = (params?: FailureLedgerSummaryQuery) =>
  api.get<FailureLedgerSummary>(
    `/monitor/failures/summary${toQuery(params ? { ...params } : undefined)}`,
  );
export async function exportFailures(params?: FailureLedgerSummaryQuery): Promise<Blob> {
  const token = getToken();
  if (!token) throw new AuthExpiredError();

  const response = await fetch(
    `${API_PREFIX}/monitor/failures/export${toQuery(params ? { ...params } : undefined)}`,
    { headers: { Authorization: `Bearer ${token}` } },
  );
  if (!response.ok) {
    const text = await response.text();
    let detail = text;
    try {
      detail = JSON.parse(text).detail || text;
    } catch {}
    throw new ApiError(detail || `HTTP ${response.status}`, response.status);
  }
  return response.blob();
}
