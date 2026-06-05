import { useQuery } from "@tanstack/react-query";
import { getAppConfig } from "@/lib/api/app-config";
import { EMPTY_APP_CONFIG, normalizeAppConfig } from "@/lib/app-config";

export function useAppConfig() {
  return useQuery({
    queryKey: ["app-config"],
    queryFn: getAppConfig,
    staleTime: 60_000,
    retry: 1,
  });
}

export function useEffectiveAppConfig() {
  const query = useAppConfig();
  return {
    ...query,
    config: query.data ? normalizeAppConfig(query.data) : EMPTY_APP_CONFIG,
    isConfigReady: query.isSuccess && Boolean(query.data),
  };
}
