import { useMutation, useQuery, useQueryClient, keepPreviousData } from "@tanstack/react-query";
import {
  cancelSeedanceTask,
  createSeedanceTask,
  deleteSeedanceTask,
  listSeedanceTasks,
} from "@/lib/api/seedance";
import type { CreateSeedanceBody } from "@/lib/types";

const ACTIVE = ["pending", "running"];

export function useSeedanceTasks(params?: {
  page?: number;
  page_size?: number;
  status?: string;
}) {
  return useQuery({
    queryKey: ["seedance", "tasks", params],
    queryFn: () => listSeedanceTasks(params),
    placeholderData: keepPreviousData,
    refetchInterval: (q) => {
      const has = q.state.data?.items?.some((t) => ACTIVE.includes(t.status)) ?? false;
      return has ? 5_000 : false;
    },
  });
}

export function useCreateSeedance() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: CreateSeedanceBody) => createSeedanceTask(body),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["seedance"] }),
  });
}

export function useDeleteSeedance() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: number) => deleteSeedanceTask(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["seedance"] }),
  });
}

export function useCancelSeedance() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: number) => cancelSeedanceTask(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["seedance"] }),
  });
}
