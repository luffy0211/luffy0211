export interface PricingRule {
  id: number;
  platform_code: string | null;
  profit_rate: number;
  fee_rate: number;
  pre_return_rate: number;
  post_return_rate: number;
  shipping_cost: number;
  payment_fee: number;
  created_at: string;
}

export interface SavePricingRuleBody {
  platform_code?: string | null;
  profit_rate?: number;
  fee_rate?: number;
  pre_return_rate?: number;
  post_return_rate?: number;
  shipping_cost?: number;
  payment_fee?: number;
}
