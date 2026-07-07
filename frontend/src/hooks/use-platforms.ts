import { useQuery } from "@tanstack/react-query";
import { listPlatforms, triggerLogin, triggerLogout } from "@/lib/api/platforms";
import { useMutation, useQueryClient } from "@tanstack/react-query";

interface UsePlatformsOptions {
  enabled?: boolean;
  includeHidden?: boolean;
}

export function usePlatforms(verify = false, codes?: string[], options?: UsePlatformsOptions) {
  return useQuery({
    queryKey: ["platforms", { verify, codes, includeHidden: options?.includeHidden ?? false }],
    queryFn: () => listPlatforms(verify, codes, options?.includeHidden ?? false),
    staleTime: 30_000,
    enabled: options?.enabled ?? true,
  });
}

export function useTriggerLogin() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (code: string) => triggerLogin(code),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["platforms"] }),
  });
}

export function useTriggerLogout() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (code: string) => triggerLogout(code),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["platforms"] }),
  });
}
