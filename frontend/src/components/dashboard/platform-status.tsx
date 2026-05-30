"use client";

import { ShieldCheck, CheckCircle2, XCircle } from "lucide-react";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { usePlatforms } from "@/hooks/use-platforms";
import { cn } from "@/lib/utils";
import { EmptyState, ErrorState } from "@/components/jvlang/state-views";

export function PlatformStatus() {
  const { data, isLoading, isError, error } = usePlatforms();

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2 text-sm">
          <ShieldCheck className="h-4 w-4 text-brand-500" /> 平台状态
        </CardTitle>
      </CardHeader>
      <CardContent>
        {isLoading ? (
          <div className="space-y-2">
            {Array.from({ length: 5 }).map((_, i) => (
              <Skeleton key={i} className="h-9" />
            ))}
          </div>
        ) : isError ? (
          <ErrorState title="平台状态加载失败" error={error} className="min-h-32" />
        ) : !data || data.length === 0 ? (
          <EmptyState title="暂无平台" description="设备管理绑定平台后会显示登录状态。" />
        ) : (
          <ul className="space-y-2">
            {data.map((p) => (
              <li
                key={p.code}
                className="flex items-center justify-between rounded-md border border-border bg-card px-3 py-2"
              >
                <span className="text-sm font-medium text-slate-700">{p.name}</span>
                <span
                  className={cn(
                    "inline-flex items-center gap-1.5 text-xs font-medium",
                    p.login_active ? "text-success" : "text-slate-400",
                  )}
                >
                  <span
                    className={cn(
                      "h-1.5 w-1.5 rounded-full",
                      p.login_active ? "bg-green-500 animate-pulse-dot" : "bg-slate-300",
                    )}
                  />
                  {p.login_active ? (
                    <>
                      <CheckCircle2 className="h-3 w-3" /> 已登录
                    </>
                  ) : (
                    <>
                      <XCircle className="h-3 w-3" /> 未登录
                    </>
                  )}
                </span>
              </li>
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}
