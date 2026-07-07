import {
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import {
  claimDevice,
  deleteDevice,
  getAgentStatus,
  listDevices,
} from "@/lib/api/devices";

export function useDevices() {
  return useQuery({
    queryKey: ["devices"],
    queryFn: () => listDevices(),
    refetchInterval: 15_000,
  });
}

export function useAgentStatus() {
  return useQuery({
    queryKey: ["agent", "status"],
    queryFn: () => getAgentStatus(),
    refetchInterval: 15_000,
  });
}

export function useClaimDevice() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (code: string) => claimDevice(code),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["devices"] });
      qc.invalidateQueries({ queryKey: ["agent"] });
    },
  });
}

export function useDeleteDevice() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (agentId: string) => deleteDevice(agentId),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["devices"] }),
  });
}
