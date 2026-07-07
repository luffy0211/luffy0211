import {
  useMutation,
  useQuery,
  useQueryClient,
  keepPreviousData,
} from "@tanstack/react-query";
import {
  cancelSelectionTask,
  createSelectionTask,
  deleteSelectionTask,
  getSelectionTask,
  getSelectionTaskProducts,
  listSelectionTasks,
} from "@/lib/api/selection";
import { ApiError } from "@/lib/api/client";

const ACTIVE = ["pending", "running"];

export function shouldRetrySelectionTask(failureCount: number, error: unknown) {
  return !(error instanceof ApiError && error.status === 404) && failureCount < 2;
}

export function useSelectionTasks(params?: {
  page?: number;
  page_size?: number;
  status?: string;
}) {
  return useQuery({
    queryKey: ["selection", "tasks", params],
    queryFn: () => listSelectionTasks(params),
    placeholderData: keepPreviousData,
    refetchInterval: (query) => {
      const data = query.state.data;
      const hasActive = data?.items?.some((t) => ACTIVE.includes(t.status)) ?? false;
      return hasActive ? 3_000 : false;
    },
  });
}

export function useSelectionTask(id: number | null) {
  const enabled = Number.isInteger(id) && (id ?? 0) > 0;
  return useQuery({
    queryKey: ["selection", "task", id],
    queryFn: () => getSelectionTask(id!),
    enabled,
    retry: shouldRetrySelectionTask,
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      return status && ACTIVE.includes(status) ? 3_000 : false;
    },
  });
}

export function useSelectionTaskProducts(taskId: number | null, enabledWhenReady = true) {
  const enabled = enabledWhenReady && Number.isInteger(taskId) && (taskId ?? 0) > 0;
  return useQuery({
    queryKey: ["selection", "task", taskId, "products"],
    queryFn: () => getSelectionTaskProducts(taskId!),
    enabled,
  });
}

export function useCreateSelectionTask() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body?: Parameters<typeof createSelectionTask>[0]) =>
      createSelectionTask(body),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["selection", "tasks"] }),
  });
}

export function useCancelSelectionTask() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: number) => cancelSelectionTask(id),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["selection", "tasks"] });
      qc.invalidateQueries({ queryKey: ["selection", "task"] });
    },
  });
}

export function useDeleteSelectionTask() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: number) => deleteSelectionTask(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["selection", "tasks"] }),
  });
}
