import { useQuery } from "@tanstack/react-query";
import { getKpi } from "@/lib/api/kpi";

export function useKpi() {
  return useQuery({
    queryKey: ["kpi"],
    queryFn: () => getKpi(),
    refetchInterval: 60_000,
  });
}
