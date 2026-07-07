"use client";

import { useState } from "react";
import { BarChart3, Eye, Flame, Heart, Loader2, MessageCircle, TrendingUp } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Checkbox } from "@/components/ui/checkbox";
import { Skeleton } from "@/components/ui/skeleton";
import { EmptyState, ErrorState } from "@/components/jvlang/state-views";
import {
  useContentStats,
  useContentList,
  useHotContents,
  useTriggerContentSnapshot,
  useContentTrends,
} from "@/hooks/use-content-monitor";
import { cn } from "@/lib/utils";
import { toast } from "@/lib/toast";
import type { ContentItem } from "@/lib/types";

const PLATFORM_LABELS: Record<string, string> = {
  doudian: "抖店", xhs: "小红书", qianniu: "千牛",
  pinduoduo: "拼多多", shipinhao: "视频号",
};

const PLATFORM_COLORS: Record<string, string> = {
  doudian: "bg-slate-900", xhs: "bg-red-600", qianniu: "bg-orange-600",
  pinduoduo: "bg-red-500", shipinhao: "bg-green-500",
};

const STATUS_LABELS: Record<string, string> = {
  pending: "待生成", scheduled: "已排期", published: "已发布", failed: "失败",
  dry_run: "演练", review: "待确认",
};

export function ContentMonitorPanel() {
  const [filterStatus, setFilterStatus] = useState("");
  const [runInBackground, setRunInBackground] = useState(false);
  const { data: stats, isLoading: statsLoading, isError: statsError, error: statsErr } = useContentStats();
  const { data: contentList, isLoading: contentLoading, isError: contentError, error: contentErr } = useContentList(
    filterStatus ? { status: filterStatus } : undefined,
  );
  const { data: hotContents, isError: hotError, error: hotErr } = useHotContents();
  const triggerSnapshot = useTriggerContentSnapshot();
  const { data: trends, isError: trendsError, error: trendsErr } = useContentTrends(7);

  const items: ContentItem[] = contentList?.items ?? [];
  const hotItems = hotContents?.items ?? [];
  const hotCount = hotContents?.total ?? hotItems.length;

  // Group by product
  const byProduct: Record<number, { title: string; items: ContentItem[] }> = {};
  for (const item of items) {
    if (!byProduct[item.product_id]) {
      byProduct[item.product_id] = { title: item.product_title, items: [] };
    }
    byProduct[item.product_id].items.push(item);
  }

  return (
    <div className="space-y-5">
      {(hotError || trendsError) && (
        <ErrorState
          title="部分内容监控数据加载失败"
          error={hotError ? hotErr : trendsErr}
          className="min-h-16"
        />
      )}

      {/* Overview cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
        {statsLoading ? (
          Array.from({ length: 5 }).map((_, i) => <Skeleton key={i} className="h-20" />)
        ) : statsError ? (
          <div className="sm:col-span-2 lg:col-span-5">
            <ErrorState title="内容统计加载失败" error={statsErr} className="min-h-20" />
          </div>
        ) : (
          <>
            <Card className="shadow-card">
              <CardContent className="p-4">
                <div className="text-xs text-slate-400 mb-1">总浏览</div>
                <div className="text-xl font-bold text-slate-800">
                  {(stats?.total_views ?? 0).toLocaleString()}
                </div>
              </CardContent>
            </Card>
            <Card className="shadow-card">
              <CardContent className="p-4">
                <div className="text-xs text-slate-400 mb-1">总互动</div>
                <div className="text-xl font-bold text-slate-800">
                  {(stats?.total_interactions ?? 0).toLocaleString()}
                </div>
              </CardContent>
            </Card>
            <Card className="shadow-card">
              <CardContent className="p-4">
                <div className="text-xs text-slate-400 mb-1">平均互动率</div>
                <div className="text-xl font-bold text-slate-800">
                  {((stats?.avg_engagement_rate ?? 0) * 100).toFixed(1)}%
                </div>
              </CardContent>
            </Card>
            <Card className={cn("shadow-card", hotCount > 0 && "ring-1 ring-red-200")}>
              <CardContent className="p-4">
                <div className="text-xs text-slate-400 mb-1 flex items-center gap-1">
                  <Flame className="h-3 w-3 text-red-500" />
                  爆款内容
                </div>
                <div className="text-xl font-bold text-red-600">{hotCount}</div>
              </CardContent>
            </Card>
            <Card className="shadow-card">
              <CardContent className="p-4">
                <div className="text-xs text-slate-400 mb-1">本周新增</div>
                <div className="text-xl font-bold text-green-600">
                  +{stats?.new_this_week ?? 0}
                </div>
              </CardContent>
            </Card>
          </>
        )}
      </div>

      {/* Toolbar */}
      <div className="flex items-center justify-between">
        <div className="inline-flex items-center gap-1 rounded-md bg-secondary p-1">
          {["", "published", "scheduled", "failed"].map((s) => (
            <button
              key={s}
              onClick={() => setFilterStatus(s)}
              className={cn(
                "px-3 py-1 rounded-sm text-xs font-medium transition-all",
                filterStatus === s
                  ? "bg-card text-foreground shadow-card"
                  : "text-muted-foreground hover:text-foreground",
              )}
            >
              {s === "" ? "全部" : STATUS_LABELS[s]}
            </button>
          ))}
        </div>
        <Button
          size="sm"
          variant="ghost"
          onClick={async () => {
            try {
              const r = await triggerSnapshot.mutateAsync(runInBackground ? "hidden" : "foreground");
              toast.success(`快照完成: ${r.total_snapshots} 条`);
            } catch (err) {
              toast.error(err instanceof Error ? err.message : "快照失败");
            }
          }}
          disabled={triggerSnapshot.isPending}
          className="text-xs text-slate-400 hover:text-slate-700"
        >
          {triggerSnapshot.isPending ? (
            <Loader2 className="h-3 w-3 animate-spin" />
          ) : (
            <TrendingUp className="h-3 w-3" />
          )}
          手动快照
        </Button>
        <label className="flex items-center gap-2 text-xs text-slate-600">
          <Checkbox checked={runInBackground} onCheckedChange={(c) => setRunInBackground(!!c)} />
          后台执行
        </label>
      </div>

      {/* Hot contents alert */}
      {hotCount > 0 && (
        <div className="rounded-lg border border-red-200 bg-red-50 p-4">
          <div className="flex items-center gap-2 mb-3">
            <Flame className="h-4 w-4 text-red-500" />
            <span className="text-sm font-semibold text-red-700">爆款内容 — 建议追加发布</span>
          </div>
          <div className="space-y-1.5">
            {hotItems.slice(0, 5).map((h) => (
              <div key={h.content_id} className="flex items-center justify-between text-sm">
                <span className="text-red-800 truncate flex-1">
                  {h.title} <span className="text-red-400">@{PLATFORM_LABELS[h.platform] || h.platform}</span>
                </span>
                <span className="text-red-500 shrink-0 ml-4">
                  {h.views.toLocaleString()} 浏览 · {(h.engagement_rate * 100).toFixed(1)}% 互动率
                </span>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Content list by product */}
      {contentLoading ? (
        <div className="space-y-2">
          {Array.from({ length: 3 }).map((_, i) => <Skeleton key={i} className="h-16" />)}
        </div>
      ) : contentError ? (
        <ErrorState title="图文内容加载失败" error={contentErr} />
      ) : Object.keys(byProduct).length === 0 ? (
        <EmptyState title="暂无图文内容" description="发布笔记或内容后会在这里汇总平台表现。" />
      ) : (
        <div className="space-y-3">
          {Object.entries(byProduct).map(([pid, { title, items: productItems }]) => (
            <Card key={pid} className="shadow-card overflow-hidden">
              <CardHeader className="py-2 px-3 bg-secondary/30">
                <CardTitle className="text-sm font-semibold text-slate-700 truncate">
                  {title || `商品 #${pid}`}
                </CardTitle>
              </CardHeader>
              <CardContent className="p-0">
                {productItems.map((item) => (
                  <div
                    key={item.id}
                    className={cn(
                      "flex items-center gap-3 px-3 py-2 border-t border-border text-sm",
                      item.status === "failed" && "bg-red-50/50",
                    )}
                  >
                    <div className={cn("h-2 w-2 rounded-full shrink-0", PLATFORM_COLORS[item.platform] || "bg-slate-400")} />
                    <span className="text-xs font-medium w-14 shrink-0">
                      {PLATFORM_LABELS[item.platform] || item.platform}
                    </span>
                    <div className="flex-1 min-w-0">
                      <div className="truncate text-slate-600">{item.title}</div>
                      {(item.error_msg || item.platform_content_id) && (
                        <div className={cn(
                          "truncate text-[11px]",
                          item.error_msg ? "text-red-500" : "text-slate-400",
                        )}>
                          {item.error_msg || `内容ID: ${item.platform_content_id}`}
                        </div>
                      )}
                    </div>
                    {item.status === "published" ? (
                      item.snapshot ? (
                        <div className="flex items-center gap-3 text-xs text-slate-400 shrink-0">
                          <span className="flex items-center gap-1"><Eye className="h-3 w-3" />{item.snapshot.views.toLocaleString()}</span>
                          <span className="flex items-center gap-1"><Heart className="h-3 w-3" />{item.snapshot.likes}</span>
                          <span className="flex items-center gap-1"><MessageCircle className="h-3 w-3" />{item.snapshot.comments}</span>
                          {item.snapshot.engagement_rate >= 0.05 && (
                            <Badge tone="danger" className="h-4 text-[10px]">爆款</Badge>
                          )}
                        </div>
                      ) : (
                        <span className="text-xs text-slate-300">暂无数据</span>
                      )
                    ) : (
                      <Badge tone="outline" className="text-[10px] h-5 shrink-0">
                        {STATUS_LABELS[item.status] || item.status}
                      </Badge>
                    )}
                  </div>
                ))}
              </CardContent>
            </Card>
          ))}
        </div>
      )}

      {/* Simple trends */}
      {trends && Object.keys(trends.trends).length > 0 && (
        <Card className="shadow-card">
          <CardHeader className="py-2 px-3">
            <CardTitle className="text-sm font-semibold text-slate-700 flex items-center gap-2">
              <BarChart3 className="h-4 w-4" />
              近 7 天趋势
            </CardTitle>
          </CardHeader>
          <CardContent className="p-3">
            <div className="flex items-end gap-1 h-24">
              {Object.entries(trends.trends).map(([date, platforms]) => {
                const totalViews = Object.values(platforms).reduce((s: number, p) => s + (p as { views: number }).views, 0);
                const maxH = 80;
                const maxViews = Math.max(...Object.values(trends.trends).flatMap((p) =>
                  Object.values(p as Record<string, { views: number }>).map((d) => d.views)
                ), 1);
                const h = Math.max(4, (totalViews / maxViews) * maxH);
                return (
                  <div key={date} className="flex-1 flex flex-col items-center gap-1 min-w-0">
                    <div className="w-full bg-brand-100 rounded-t" style={{ height: h }} title={`${totalViews.toLocaleString()} 浏览`} />
                    <span className="text-[9px] text-slate-400">{date.slice(5)}</span>
                  </div>
                );
              })}
            </div>
            <div className="flex flex-wrap gap-3 mt-3">
              {Object.keys(PLATFORM_LABELS).map((p) => (
                <div key={p} className="flex items-center gap-1 text-[11px] text-slate-400">
                  <div className={cn("h-1.5 w-1.5 rounded-full", PLATFORM_COLORS[p] || "bg-slate-400")} />
                  {PLATFORM_LABELS[p]}
                </div>
              ))}
            </div>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
