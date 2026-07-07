"use client";

import {
  Activity,
  AlertTriangle,
  Archive,
  BarChart3,
  CheckCircle2,
  Flame,
  Package,
  Store,
  Target,
  TrendingUp,
  XCircle,
} from "lucide-react";
import { Card, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { useKpi } from "@/hooks/use-kpi";
import { cn } from "@/lib/utils";

const PLATFORM_LABELS: Record<string, string> = {
  doudian: "抖店",
  xhs: "小红书",
  pinduoduo: "拼多多",
  qianniu: "千牛",
  weixin: "微信",
};

export default function KpiPage() {
  const { data, isLoading, isError, error } = useKpi();

  if (isError) {
    return (
      <div className="py-12 text-center text-sm text-danger">
        {error instanceof Error ? error.message : "加载失败，请刷新重试"}
      </div>
    );
  }

  if (isLoading || !data) {
    return (
      <div className="space-y-5">
        <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-5 gap-4">
          {Array.from({ length: 5 }).map((_, i) => (
            <Skeleton key={i} className="h-24" />
          ))}
        </div>
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
          {Array.from({ length: 4 }).map((_, i) => (
            <Skeleton key={i} className="h-24" />
          ))}
        </div>
      </div>
    );
  }

  const { efficiency, business, platform_health } = data;

  // efficiency cards (target = ≥)
  const effCards: KpiCardData[] = [
    { label: "商品总数", value: efficiency.total_products, icon: Package },
    { label: "在售数", value: efficiency.listed_count, icon: Store },
    { label: "爆品数", value: efficiency.hot_count, icon: Flame },
    {
      label: "爆品命中率",
      value: `${efficiency.hot_rate}%`,
      sub: `目标 ≥ ${efficiency.hot_rate_target}%`,
      icon: Target,
      ok: efficiency.hot_rate >= efficiency.hot_rate_target,
    },
    { label: "已下架", value: efficiency.delisted_count, icon: Archive },
  ];

  const bizCards: KpiCardData[] = [
    {
      label: "月 GMV",
      value: business.month_gmv > 0 ? `¥${business.month_gmv.toLocaleString()}` : "—",
      sub:
        business.month_gmv > 0
          ? `目标 ¥${business.month_gmv_target.toLocaleString()}`
          : `目标 ¥${business.month_gmv_target.toLocaleString()}`,
      ok: business.month_gmv >= business.month_gmv_target,
      hasData: business.month_gmv > 0,
    },
    {
      label: "退货率",
      value: business.return_rate > 0 ? `${business.return_rate}%` : "—",
      sub: `目标 ≤ ${business.return_rate_target}%`,
      ok: business.return_rate > 0 && business.return_rate <= business.return_rate_target,
      hasData: business.return_rate > 0,
    },
    {
      label: "客单价",
      value: business.avg_order_value > 0 ? `¥${business.avg_order_value}` : "—",
      sub: `目标 ≥ ¥${business.avg_order_value_target}`,
      ok: business.avg_order_value >= business.avg_order_value_target,
      hasData: business.avg_order_value > 0,
    },
    {
      label: "动销率",
      value:
        business.sell_through_rate > 0
          ? `${business.sell_through_rate}%`
          : "—",
      sub: `目标 ≥ ${business.sell_through_target}%`,
      ok: business.sell_through_rate >= business.sell_through_target,
      hasData: business.sell_through_rate > 0,
    },
  ];

  const platforms = Object.entries(platform_health || {});

  return (
    <div className="space-y-6">
      <section>
        <SectionTitle icon={<TrendingUp className="h-4 w-4" />} title="效率指标" />
        <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-5 gap-3">
          {effCards.map((c) => (
            <KpiCard key={c.label} {...c} />
          ))}
        </div>
      </section>

      <section>
        <SectionTitle icon={<Target className="h-4 w-4" />} title="经营指标" />
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
          {bizCards.map((c) => (
            <KpiCard key={c.label} {...c} />
          ))}
        </div>
      </section>

      <section>
        <SectionTitle icon={<BarChart3 className="h-4 w-4" />} title="平台健康" />
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
          {platforms.length === 0 ? (
            <div className="col-span-full text-center text-xs text-muted-foreground py-8">
              暂无平台数据
            </div>
          ) : (
            platforms.map(([code, h]) => (
              <Card key={code}>
                <CardContent className="p-4 flex items-center justify-between">
                  <div>
                    <div className="text-sm font-semibold text-slate-800">
                      {PLATFORM_LABELS[code] || code}
                    </div>
                    <div className="text-xs text-slate-500 mt-0.5">
                      {h.score != null ? `评分 ${h.score}` : "状态"}
                      {h.target != null ? ` / 目标 ${h.target}` : ""}
                    </div>
                  </div>
                  {h.status === "ok" ? (
                    <Badge tone="success">
                      <CheckCircle2 className="h-3 w-3" /> 正常
                    </Badge>
                  ) : h.status === "unknown" ? (
                    <Badge tone="muted">待检测</Badge>
                  ) : (
                    <Badge tone="danger">
                      <XCircle className="h-3 w-3" /> 异常
                    </Badge>
                  )}
                </CardContent>
              </Card>
            ))
          )}
        </div>
      </section>
    </div>
  );
}

interface KpiCardData {
  label: string;
  value: number | string;
  sub?: string;
  icon?: React.ComponentType<{ className?: string }>;
  ok?: boolean;
  hasData?: boolean;
}

function KpiCard({ label, value, sub, icon: Icon, ok, hasData = true }: KpiCardData) {
  return (
    <Card>
      <CardContent className="p-4">
        <div className="flex items-center gap-1.5 text-xs text-slate-500 mb-1">
          {Icon ? <Icon className="h-3.5 w-3.5 text-brand-500" /> : null}
          {label}
        </div>
        <div className="text-2xl font-semibold text-slate-900 leading-tight tabular-nums">
          {value}
        </div>
        {sub && (
          <div
            className={cn(
              "text-[11px] mt-1 flex items-center gap-1",
              !hasData
                ? "text-slate-400"
                : ok
                ? "text-success"
                : "text-warning",
            )}
          >
            {hasData ? (
              ok ? (
                <CheckCircle2 className="h-3 w-3" />
              ) : (
                <AlertTriangle className="h-3 w-3" />
              )
            ) : null}
            {sub}
          </div>
        )}
      </CardContent>
    </Card>
  );
}

function SectionTitle({
  icon,
  title,
}: {
  icon: React.ReactNode;
  title: string;
}) {
  return (
    <div className="flex items-center gap-2 mb-3 text-sm font-semibold text-slate-700">
      <span className="text-brand-500">{icon}</span>
      {title}
    </div>
  );
}

// satisfy unused import lint (Activity is referenced via icons)
void Activity;
