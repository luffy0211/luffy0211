import { api } from "./client";
import type { PricingRule, SavePricingRuleBody } from "@/lib/types";

export const listPricingRules = () => api.get<PricingRule[]>("/pricing");

export const savePricingRule = (body: SavePricingRuleBody) =>
  api.post<PricingRule>("/pricing", body);

export const deletePricingRule = (id: number) =>
  api.del<unknown>(`/pricing/${id}`);

export const applyPricing = (body: {
  product_ids: number[];
  platform_code?: string | null;
}) => api.post<{ message: string; updated: number }>("/pricing/apply", body);
