import { api } from "./client";

export const optimizeTitle = (productId: number, platformCode: string) =>
  api.post<{ product_id: number; original_title: string; optimized_title: string }>(
    "/ai/optimize-title",
    { product_id: productId, platform_code: platformCode },
  );

export const applyTitle = (productId: number, optimizedTitle: string) =>
  api.post<{ message: string }>("/ai/apply-title", {
    product_id: productId,
    optimized_title: optimizedTitle,
  });

export const startProcessImages = (
  productIds: number[],
  scene: string,
  preview?: boolean,
  force?: boolean,
) =>
  api.post<{ ok: boolean; task_id: number }>("/ai/process-images", {
    product_ids: productIds,
    scene,
    preview,
    force,
  });

export const getProcessProgress = (taskId: number) =>
  api.get<{
    ok: boolean;
    task: {
      id: number;
      status: string;
      progress: {
        total_products: number;
        completed_products: number;
        total_images: number;
        current_product_title?: string;
      };
      result: {
        success_count: number;
        failed_count: number;
        skipped_count: number;
      };
    };
  }>(`/ai/process-images/${taskId}`);

export const cancelProcess = (taskId: number) =>
  api.post<{ ok: boolean }>(`/ai/process-images/${taskId}/cancel`);
