import { api } from "./client";
import type {
  NoteHistoryItem,
  NoteImageGenResult,
  NoteCopyGenResult,
  NoteDraftResult,
  NotePublishBody,
  NoteRepublishBody,
  NoteTaskStatus,
} from "@/lib/types";

export const generateImages = (
  productId: number,
  refImageBase64?: string,
  force = false,
) =>
  api.post<NoteImageGenResult>("/notes/generate-images", {
    product_id: productId,
    ref_image_base64: refImageBase64 || "",
    force,
  });

export const generateCopy = (
  productId: number,
  platform: string,
  force = false,
) =>
  api.post<NoteCopyGenResult>("/notes/generate-copy", {
    product_id: productId,
    platform,
    force,
  });

export const getDraft = (productId: number, platform = "xhs") =>
  api.get<NoteDraftResult>(`/notes/draft/${productId}?platform=${encodeURIComponent(platform)}`);

export const publishNote = (body: NotePublishBody) =>
  api.post<{ success: boolean; task_id: string; message: string }>(
    "/notes/publish",
    body,
  );

export const republishNote = ({ contentId, ...body }: NoteRepublishBody) =>
  api.post<{ success: boolean; task_id: string; message: string }>(
    `/notes/history/${contentId}/republish`,
    body,
  );

export const getStatus = (taskId: string) =>
  api.get<NoteTaskStatus>(`/notes/status/${taskId}`);

export const getHistory = () =>
  api.get<{ items: NoteHistoryItem[]; total: number }>("/notes/history");
