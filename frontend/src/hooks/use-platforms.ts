import { useQuery } from "@tanstack/react-query";
import { listPlatforms, triggerLogin, triggerLogout } from "@/lib/api/platforms";
import { useMutation, useQueryClient } from "@tanstack/react-query";

export function usePlatforms(verify = false) {
  return useQuery({
    queryKey: ["platforms", { verify }],
    queryFn: () => listPlatforms(verify),
    staleTime: 30_000,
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
