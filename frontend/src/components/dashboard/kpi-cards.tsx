"use client";

import {
  Package,
  CloudDownload,
  CloudUpload,
  Clock,
  Loader2,
} from "lucide-react";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { useDashboardStats } from "@/hooks/use-dashboard";
import { ErrorState } from "@/components/jvlang/state-views";

const ICONS = [Package, CloudDownload, CloudUpload, Clock];
const LABELS = ["商品总数", "今日采集", "今日上架", "待处理任务"];

export function KpiCards() {
  const { data, isLoading, isError, error } = useDashboardStats();

  if (isLoading) {
    return (
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
        {Array.from({ length: 4 }).map((_, i) => (
          <Skeleton key={i} className="h-[108px]" />
        ))}
      </div>
    );
  }

  if (isError) {
    return <ErrorState title="仪表盘统计加载失败" error={error} />;
  }

  const values = [
    data?.total_products ?? 0,
    data?.today_crawl ?? 0,
    data?.today_upload ?? 0,
    data?.pending_tasks ?? 0,
  ];

  return (
    <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
      {LABELS.map((label, i) => {
        const Icon = ICONS[i];
        const value = values[i];
        const highlight = i === 3 && value > 0;
        return (
          <Card
            key={label}
            className="transition-shadow hover:shadow-md"
          >
            <CardContent className="p-5">
              <div className="flex items-center justify-between mb-2">
                <span className="text-xs text-slate-500 font-medium">{label}</span>
                <span className="h-7 w-7 rounded-md bg-brand-50 flex items-center justify-center text-brand-700">
                  <Icon className="h-3.5 w-3.5" />
                </span>
              </div>
              <div className="text-3xl font-semibold tracking-tight text-slate-950 leading-none">
                {value}
              </div>
              {highlight && (
                <div className="mt-2 flex items-center gap-1 text-xs text-brand-600 font-medium">
                  <Loader2 className="h-3 w-3 animate-spin" /> 后台排队执行中
                </div>
              )}
            </CardContent>
          </Card>
        );
      })}
    </div>
  );
}
