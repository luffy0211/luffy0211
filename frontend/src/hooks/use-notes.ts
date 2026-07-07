import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  generateCopy,
  generateImages,
  getDraft,
  getHistory,
  getStatus,
  publishNote,
  republishNote,
} from "@/lib/api/notes";
import type { NotePublishBody, NotePublishPlatform, NoteRepublishBody } from "@/lib/types";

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

export function useNoteDraft(productId: number | null, platform: NotePublishPlatform | string = "xhs") {
  return useQuery({
    queryKey: ["notes", "draft", productId, platform],
    queryFn: () => getDraft(productId!, platform),
    enabled: !!productId,
  });
}

export function useGenerateImages() {
  return useMutation({
    mutationFn: ({
      productId,
      refImageBase64,
      force,
    }: {
      productId: number;
      refImageBase64?: string;
      force?: boolean;
    }) => generateImages(productId, refImageBase64, force),
  });
}

export function useGenerateCopy() {
  return useMutation({
    mutationFn: ({
      productId,
      platform,
      force,
    }: {
      productId: number;
      platform: NotePublishPlatform | string;
      force?: boolean;
    }) => generateCopy(productId, platform, force),
  });
}

export function usePublishNote() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: NotePublishBody) => publishNote(body),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["notes", "history"] }),
  });
}

export function useRepublishNote() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: NoteRepublishBody) => republishNote(body),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["notes", "history"] }),
  });
}
