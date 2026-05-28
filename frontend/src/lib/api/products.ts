import { api, toQuery } from "./client";
import type { ProductListResponse, ProductQueryParams } from "@/lib/types";

export const listProducts = (params?: ProductQueryParams) =>
  api.get<ProductListResponse>(`/products${toQuery(params as Record<string, unknown>)}`);

export const deleteProduct = (id: number) => api.del<unknown>(`/products/${id}`);

export const batchDeleteProducts = (ids: number[]) =>
  api.del<{ message: string }>("/products", { ids });
