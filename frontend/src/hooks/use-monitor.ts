import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  getFailureSummary,
  getRiskAudit,
  listFailures,
  listDelistCandidates,
  listHotProducts,
  listMonitoredProducts,
  removeMonitoredProduct,
  runDailyBatch,
} from "@/lib/api/monitor";
import type { FailureLedgerQuery, FailureLedgerSummaryQuery } from "@/lib/types";

export function useRiskAudit() {
  return useQuery({
    queryKey: ["monitor", "risk-audit"],
    queryFn: () => getRiskAudit(),
    refetchInterval: 60_000,
  });
}

export function useHotProducts() {
  return useQuery({
    queryKey: ["monitor", "hot-products"],
    queryFn: () => listHotProducts(),
  });
}

export function useDelistCandidates() {
  return useQuery({
    queryKey: ["monitor", "delist-candidates"],
    queryFn: () => listDelistCandidates(),
  });
}

export function useMonitoredProducts() {
  return useQuery({
    queryKey: ["monitor", "monitored"],
    queryFn: () => listMonitoredProducts(),
  });
}

export function useFailures(params: FailureLedgerQuery) {
  return useQuery({
    queryKey: ["monitor", "failures", params],
    queryFn: () => listFailures(params),
    refetchInterval: 60_000,
  });
}

export function useFailureSummary(params: FailureLedgerSummaryQuery) {
  return useQuery({
    queryKey: ["monitor", "failures", "summary", params],
    queryFn: () => getFailureSummary(params),
    refetchInterval: 60_000,
  });
}

export function useRunDailyBatch() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body?: Parameters<typeof runDailyBatch>[0]) => runDailyBatch(body),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["monitor"] }),
  });
}

export function useRemoveMonitored() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: number) => removeMonitoredProduct(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["monitor"] }),
  });
}
