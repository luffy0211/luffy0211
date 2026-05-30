"use client";

import { useState } from "react";
import { Activity, ChevronDown, ChevronRight } from "lucide-react";
import { useRecentActivities } from "@/hooks/use-dashboard";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { EmptyState, ErrorState } from "@/components/jvlang/state-views";
import { TaskTypeBadge, TaskStatusBadge } from "@/components/tasks/task-status-badge";
import { formatRelativeTime } from "@/lib/format";

export function RecentActivities() {
  const { data, isLoading, isError, error } = useRecentActivities();
  const [expanded, setExpanded] = useState<number | null>(null);

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2 text-sm">
          <Activity className="h-4 w-4 text-brand-500" /> 最近活动
        </CardTitle>
      </CardHeader>
      <CardContent>
        {isLoading ? (
          <div className="space-y-2">
            {Array.from({ length: 4 }).map((_, i) => (
              <Skeleton key={i} className="h-10" />
            ))}
          </div>
        ) : isError ? (
          <ErrorState title="最近活动加载失败" error={error} className="min-h-32" />
        ) : !data || data.length === 0 ? (
          <EmptyState title="暂无任务记录" description="采集、上架或选品任务执行后会出现在这里。" />
        ) : (
          <ul className="divide-y divide-border -mx-1">
            {data.map((a) => {
              const isExpanded = expanded === a.id;
              const hasErrors = (a.errors || []).length > 0;
              return (
                <li key={a.id} className="px-1 py-2.5">
                  <div
                    className={hasErrors ? "cursor-pointer" : ""}
                    onClick={() => hasErrors && setExpanded(isExpanded ? null : a.id)}
                  >
                    <div className="flex items-center gap-2 text-sm">
                      <span className="text-xs text-slate-500 w-20 shrink-0">
                        {formatRelativeTime(a.finished_at || a.started_at || a.created_at)}
                      </span>
                      <TaskTypeBadge type={a.type} />
                      <span className="text-slate-700">
                        {a.status === "running" && "执行中"}
                        {a.status === "pending" && "等待中"}
                        {(a.status === "completed" || a.status === "done") && (
                          <>成功 {a.success_items} / 失败 {a.failed_items}</>
                        )}
                        {a.status === "failed" && "执行失败"}
                        {a.status === "cancelled" && "已取消"}
                      </span>
                      <TaskStatusBadge status={a.status} />
                      {hasErrors && (
                        <span className="ml-auto inline-flex items-center gap-1 text-xs text-danger">
                          {(a.errors || []).length} 错误
                          {isExpanded ? <ChevronDown className="h-3 w-3" /> : <ChevronRight className="h-3 w-3" />}
                        </span>
                      )}
                    </div>
                    {hasErrors && isExpanded && (
                      <div className="mt-2 ml-22 space-y-1">
                        {(a.errors || []).map((err, i) => (
                          <div
                            key={i}
                            className="text-xs text-danger bg-danger-bg border border-red-100 rounded px-2 py-1"
                          >
                            {err}
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                </li>
              );
            })}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}
