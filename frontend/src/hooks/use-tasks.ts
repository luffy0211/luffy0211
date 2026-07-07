import {
  useMutation,
  useQuery,
  useQueryClient,
  keepPreviousData,
} from "@tanstack/react-query";
import {
  listTasks,
  createCrawlTask,
  createUploadTask,
  cancelTask,
  batchDeleteTasks,
  exportTracking,
  exportUnmarkedTracking,
  afterSaleQuery,
} from "@/lib/api/tasks";
import type {
  TaskQueryParams,
  CreateCrawlTaskBody,
  CreateUploadTaskBody,
} from "@/lib/types";

const ACTIVE = ["pending", "running"];

export function useTasks(params: TaskQueryParams) {
  return useQuery({
    queryKey: ["tasks", params],
    queryFn: () => listTasks(params),
    placeholderData: keepPreviousData,
    staleTime: 5_000,
    refetchInterval: (query) => {
      const data = query.state.data;
      const hasActive =
        data?.items?.some((t) => ACTIVE.includes(t.status)) ?? false;
      return hasActive ? 3_000 : false;
    },
  });
}

export function useCreateCrawlTask() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: CreateCrawlTaskBody) => createCrawlTask(body),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["tasks"] });
      qc.invalidateQueries({ queryKey: ["dashboard"] });
    },
  });
}

export function useCreateUploadTask() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: CreateUploadTaskBody) => createUploadTask(body),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["tasks"] });
      qc.invalidateQueries({ queryKey: ["dashboard"] });
    },
  });
}

export function useCancelTask() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: number) => cancelTask(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["tasks"] }),
  });
}

export function useBatchDeleteTasks() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (ids: number[]) => batchDeleteTasks(ids),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["tasks"] }),
  });
}

export function useExportTracking() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body?: Parameters<typeof exportTracking>[0]) => exportTracking(body),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["tasks"] }),
  });
}

export function useExportUnmarkedTracking() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body?: Parameters<typeof exportUnmarkedTracking>[0]) => exportUnmarkedTracking(body),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["tasks"] }),
  });
}

export function useAfterSaleQuery() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body?: Parameters<typeof afterSaleQuery>[0]) => afterSaleQuery(body),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["tasks"] }),
  });
}
