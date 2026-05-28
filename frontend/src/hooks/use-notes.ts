import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  generateCopy,
  generateImages,
  getHistory,
  getStatus,
  publishNote,
} from "@/lib/api/notes";
import type { NotePublishBody } from "@/lib/types";

export function useNoteHistory() {
  return useQuery({
    queryKey: ["notes", "history"],
    queryFn: () => getHistory(),
  });
}

export function useNoteStatus(taskId: string | null) {
  return useQuery({
    queryKey: ["notes", "status", taskId],
    queryFn: () => getStatus(taskId!),
    enabled: !!taskId,
    refetchInterval: (q) => {
      const status = q.state.data?.status;
      return status && ["pending", "running"].includes(status) ? 3_000 : false;
    },
  });
}

export function useGenerateImages() {
  return useMutation({
    mutationFn: ({
      productId,
      refImageBase64,
    }: {
      productId: number;
      refImageBase64?: string;
    }) => generateImages(productId, refImageBase64),
  });
}

export function useGenerateCopy() {
  return useMutation({
    mutationFn: (productId: number) => generateCopy(productId),
  });
}

export function usePublishNote() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: NotePublishBody) => publishNote(body),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["notes", "history"] }),
  });
}
