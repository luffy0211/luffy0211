export interface KpiData {
  efficiency: {
    total_products: number;
    listed_count: number;
    hot_count: number;
    delisted_count: number;
    hot_rate: number;
    hot_rate_target: number;
  };
  business: {
    month_gmv: number;
    month_gmv_target: number;
    return_rate: number;
    return_rate_target: number;
    avg_order_value: number;
    avg_order_value_target: number;
    sell_through_rate: number;
    sell_through_target: number;
  };
  platform_health: Record<
    string,
    { score?: number; target?: number | string; status: string }
  >;
}
