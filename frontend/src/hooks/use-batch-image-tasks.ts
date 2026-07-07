import { useMutation, useQuery, useQueryClient, keepPreviousData } from "@tanstack/react-query";
import {
  cancelBatchImageTask,
  createBatchImageTask,
  deleteBatchImageTask,
  listBatchImageTasks,
} from "@/lib/api/batch-image";
import type { CreateBatchImageBody } from "@/lib/types";

const ACTIVE = ["pending", "running"];

export function useBatchImageTasks(params?: {
  page?: number;
  page_size?: number;
  status?: string;
}) {
  return useQuery({
    queryKey: ["batch-image", "tasks", params],
    queryFn: () => listBatchImageTasks(params),
    placeholderData: keepPreviousData,
    refetchInterval: (q) => {
      const has = q.state.data?.items?.some((t) => ACTIVE.includes(t.status)) ?? false;
      return has ? 5_000 : false;
    },
  });
}

export function useCreateBatchImage() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: CreateBatchImageBody) => createBatchImageTask(body),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["batch-image"] }),
  });
}

export function useDeleteBatchImage() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: number) => deleteBatchImageTask(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["batch-image"] }),
  });
}

export function useCancelBatchImage() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: number) => cancelBatchImageTask(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["batch-image"] }),
  });
}
