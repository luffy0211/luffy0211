"use client";

import { useState } from "react";
import { Eye, Flame, Loader2, Shield, Trash2, TrendingDown, Zap } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { ConfirmDialog } from "@/components/shared/confirm-dialog";
import { EmptyState, ErrorState } from "@/components/jvlang/state-views";
import { FailureLedgerPanel } from "@/components/monitor/failure-ledger-panel";
import {
  useDelistCandidates,
  useHotProducts,
  useMonitoredProducts,
  useRemoveMonitored,
  useRiskAudit,
  useRunDailyBatch,
} from "@/hooks/use-monitor";
import { formatDate } from "@/lib/format";
import { toast } from "@/lib/toast";
import type { MonitoredProduct } from "@/lib/types";

const PLATFORM_LABELS: Record<string, string> = {
  doudian: "抖店",
  xhs: "小红书",
  pinduoduo: "拼多多",
  qianniu: "千牛",
  shipinhao: "视频号",
  weixin: "微信",
};

function platformBreakdown(platforms: Record<string, number>): string {
  return Object.entries(platforms)
    .map(([p, c]) => `${PLATFORM_LABELS[p] || p}:${c}`)
    .join(" · ");
}

function ListingPlatformBadges({ product }: { product: MonitoredProduct }) {
  const platforms = product.listing_platforms ?? [];
  if (platforms.length === 0) {
    return <span className="text-xs text-slate-400">未记录</span>;
  }

  return (
    <div className="flex flex-wrap gap-1.5">
      {platforms.map((item) => (
        <Badge
          key={`${item.platform}-${item.shop_account_id}-${item.listing_id}`}
          tone="muted"
          className="rounded-full px-2 py-0.5 text-[11px] font-normal"
          title={item.shop_name || item.account_name || item.platform_label}
        >
          {item.platform_label || PLATFORM_LABELS[item.platform] || item.platform}
        </Badge>
      ))}
    </div>
  );
}

export default function MonitorPage() {
  const { data: hot, isLoading: hotLoading, isError: hotError, error: hotErr } = useHotProducts();
  const { data: delist, isLoading: delistLoading, isError: delistError, error: delistErr } = useDelistCandidates();
  const { data: monitored, isLoading: monitoredLoading, isError: monitoredError, error: monitoredErr } = useMonitoredProducts();
  const { data: risk, isLoading: riskLoading, isError: riskError, error: riskErr } = useRiskAudit();
  const runBatch = useRunDailyBatch();
  const remove = useRemoveMonitored();
  const [confirmRemoveId, setConfirmRemoveId] = useState<number | null>(null);
  const [runInBackground, setRunInBackground] = useState(false);

  return (
    <div className="space-y-5">
      <div className="flex items-center gap-2">
        <Button
          size="sm"
          onClick={async () => {
            try {
              const r = await runBatch.mutateAsync({
                browser_mode: runInBackground ? "hidden" : "foreground",
              });
              toast.success(
                `批量任务完成：${r.snapshots.snapshots_count} 快照，${r.hot_triggered} 爆品，${r.delisted} 下架，${r.archived} 归档`,
              );
            } catch (err) {
              toast.error(err instanceof Error ? err.message : "执行失败");
            }
          }}
          disabled={runBatch.isPending}
        >
          {runBatch.isPending ? (
            <Loader2 className="h-3 w-3 animate-spin" />
          ) : (
            <Zap className="h-3 w-3" />
          )}
          执行每日批量任务
        </Button>
        <label className="flex items-center gap-2 text-xs text-slate-600">
          <Checkbox checked={runInBackground} onCheckedChange={(c) => setRunInBackground(!!c)} />
          后台执行
        </label>
      </div>

      <FailureLedgerPanel />

      {/* 监控列表 */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-sm">
            <Eye className="h-4 w-4 text-brand-500" /> 监控列表
            <span className="text-xs text-slate-400 font-normal">
              ({monitored?.length ?? 0})
            </span>
          </CardTitle>
        </CardHeader>
        <CardContent>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead className="w-20">商品</TableHead>
                <TableHead>上线标题</TableHead>
                <TableHead className="w-52">上架平台</TableHead>
                <TableHead className="w-32">上架日期</TableHead>
                <TableHead className="w-16" />
              </TableRow>
            </TableHeader>
            <TableBody>
              {monitoredLoading ? (
                <TableRow>
                  <TableCell colSpan={5}>
                    <Skeleton className="h-9" />
                  </TableCell>
                </TableRow>
              ) : monitoredError ? (
                <TableRow>
                  <TableCell colSpan={5}>
                    <ErrorState title="监控列表加载失败" error={monitoredErr} className="min-h-20" />
                  </TableCell>
                </TableRow>
              ) : (
                (monitored ?? []).map((p) => (
                  <TableRow key={p.product_id}>
                    <TableCell className="font-mono text-xs text-slate-500">
                      #{p.product_id}
                    </TableCell>
                    <TableCell className="text-xs text-slate-700 truncate max-w-[480px]">
                      {p.sale_title || p.title}
                    </TableCell>
                    <TableCell>
                      <ListingPlatformBadges product={p} />
                    </TableCell>
                    <TableCell className="text-xs text-slate-500">
                      {formatDate(p.listed_at)}
                    </TableCell>
                    <TableCell>
                      <Button
                        size="sm"
                        variant="ghost"
                        onClick={() => setConfirmRemoveId(p.product_id)}
                        className="text-slate-400 hover:text-danger hover:bg-danger-bg"
                        title="从监控中移除"
                      >
                        <Trash2 className="h-3 w-3" />
                      </Button>
                    </TableCell>
                  </TableRow>
                ))
              )}
              {!monitoredLoading && !monitoredError && (monitored?.length ?? 0) === 0 && (
                <TableRow>
                  <TableCell colSpan={5} className="h-16 text-center text-xs text-muted-foreground">
                    暂无上架商品被监控
                  </TableCell>
                </TableRow>
              )}
            </TableBody>
          </Table>
        </CardContent>
      </Card>

      {/* 风控自检 */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-sm">
            <Shield className="h-4 w-4 text-brand-500" /> 风控自检
            {risk?.timestamp && (
              <span className="text-[11px] text-slate-400 font-normal">
                {new Date(risk.timestamp).toLocaleString("zh-CN")}
              </span>
            )}
          </CardTitle>
        </CardHeader>
        <CardContent className="text-xs space-y-3">
          {riskLoading ? (
            <Skeleton className="h-32" />
          ) : riskError ? (
            <ErrorState title="风控自检加载失败" error={riskErr} className="min-h-32" />
          ) : !risk ? (
            <EmptyState title="风控自检暂无数据" description="接口未返回可展示的自检结果。" className="min-h-32" />
          ) : (
            <>
              {risk.captcha_alerts.alerts > 0 && (
                <Alert tone="warning">
                  <AlertTitle>风险预警</AlertTitle>
                  <AlertDescription>
                    检测到 {risk.captcha_alerts.alerts} 次验证码触发
                  </AlertDescription>
                </Alert>
              )}

              <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                <div className="rounded-md border border-border bg-card p-3">
                  <div className="text-slate-500 mb-2">登录态检测</div>
                  <div className="space-y-1">
                    {Object.entries(risk.login_states).map(([code, s]) => (
                      <div key={code} className="flex items-center justify-between">
                        <span className="text-slate-600">
                          {PLATFORM_LABELS[code] || code}
                        </span>
                        {s.exists && s.healthy ? (
                          <span className="text-success">{s.age_hours?.toFixed(1)}h</span>
                        ) : s.exists ? (
                          <span className="text-warning">{s.age_hours?.toFixed(1)}h</span>
                        ) : (
                          <span className="text-danger">未登录</span>
                        )}
                      </div>
                    ))}
                  </div>
                </div>

                <div className="rounded-md border border-border bg-card p-3">
                  <div className="text-slate-500 mb-2">操作频率</div>
                  <div className="space-y-1">
                    {Object.entries(risk.operation_frequency).map(([code, f]) => (
                      <div key={code} className="flex items-center justify-between">
                        <span className="text-slate-600">
                          {PLATFORM_LABELS[code] || code}
                        </span>
                        <span className={f.ok ? "text-success" : "text-danger"}>
                          {f.current}
                          {f.limit ? `/${f.limit}` : ""}
                          {f.limit ? " 次/h" : ""}
                        </span>
                      </div>
                    ))}
                  </div>
                </div>

                <div className="rounded-md border border-border bg-card p-3">
                  <div className="text-slate-500 mb-2">拼多多店铺</div>
                  <div
                    className={
                      risk.store_limit.ok
                        ? "text-base font-semibold text-success"
                        : "text-base font-semibold text-danger"
                    }
                  >
                    {risk.store_limit.store_count} / {risk.store_limit.limit} 店
                  </div>
                </div>
              </div>
            </>
          )}
        </CardContent>
      </Card>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        {/* 爆品 */}
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-sm">
              <Flame className="h-4 w-4 text-danger" /> 爆品
              <span className="text-xs text-slate-400 font-normal">7 日 ≥100 单</span>
              {hot && hot.length > 0 && (
                <Badge tone="danger" className="text-[10px]">
                  {hot.length}
                </Badge>
              )}
            </CardTitle>
          </CardHeader>
          <CardContent>
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>商品</TableHead>
                  <TableHead className="w-20 text-right">7 日</TableHead>
                  <TableHead className="w-44">分平台</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {hotLoading ? (
                  <TableRow>
                    <TableCell colSpan={3}>
                      <Skeleton className="h-9" />
                    </TableCell>
                  </TableRow>
                ) : hotError ? (
                  <TableRow>
                    <TableCell colSpan={3}>
                      <ErrorState title="爆品数据加载失败" error={hotErr} className="min-h-20" />
                    </TableCell>
                  </TableRow>
                ) : (
                  (hot ?? []).map((h) => (
                    <TableRow key={h.product_id}>
                      <TableCell className="text-xs">
                        <span className="font-mono text-slate-400 mr-1">
                          #{h.product_id}
                        </span>
                        <span className="text-slate-700 truncate inline-block max-w-[200px] align-middle">
                          {h.title}
                        </span>
                      </TableCell>
                      <TableCell className="text-xs font-semibold text-danger tabular-nums text-right">
                        {h.total_7d}
                      </TableCell>
                      <TableCell className="text-[11px] text-slate-500 truncate">
                        {platformBreakdown(h.platforms)}
                      </TableCell>
                    </TableRow>
                  ))
                )}
                {!hotLoading && !hotError && (hot?.length ?? 0) === 0 && (
                  <TableRow>
                    <TableCell colSpan={3} className="h-16 text-center text-xs text-muted-foreground">
                      暂无爆品
                    </TableCell>
                  </TableRow>
                )}
              </TableBody>
            </Table>
          </CardContent>
        </Card>

        {/* 下架候选 */}
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-sm">
              <TrendingDown className="h-4 w-4 text-warning" /> 下架候选
              <span className="text-xs text-slate-400 font-normal">7 日 &lt;100 单</span>
            </CardTitle>
          </CardHeader>
          <CardContent>
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>商品</TableHead>
                  <TableHead className="w-20 text-right">7 日</TableHead>
                  <TableHead className="w-28">上架日期</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {delistLoading ? (
                  <TableRow>
                    <TableCell colSpan={3}>
                      <Skeleton className="h-9" />
                    </TableCell>
                  </TableRow>
                ) : delistError ? (
                  <TableRow>
                    <TableCell colSpan={3}>
                      <ErrorState title="下架候选加载失败" error={delistErr} className="min-h-20" />
                    </TableCell>
                  </TableRow>
                ) : (
                  (delist ?? []).map((d) => (
                    <TableRow key={d.product_id}>
                      <TableCell className="text-xs">
                        <span className="font-mono text-slate-400 mr-1">
                          #{d.product_id}
                        </span>
                        <span className="text-slate-700 truncate inline-block max-w-[200px] align-middle">
                          {d.title}
                        </span>
                      </TableCell>
                      <TableCell className="text-xs font-semibold text-danger tabular-nums text-right">
                        {d.total_7d}
                      </TableCell>
                      <TableCell className="text-xs text-slate-500">
                        {formatDate(d.listed_at)}
                      </TableCell>
                    </TableRow>
                  ))
                )}
                {!delistLoading && !delistError && (delist?.length ?? 0) === 0 && (
                  <TableRow>
                    <TableCell colSpan={3} className="h-16 text-center text-xs text-muted-foreground">
                      暂无下架候选
                    </TableCell>
                  </TableRow>
                )}
              </TableBody>
            </Table>
          </CardContent>
        </Card>
      </div>

      <ConfirmDialog
        open={confirmRemoveId !== null}
        onOpenChange={(v) => !v && setConfirmRemoveId(null)}
        title={`从监控中移除 #${confirmRemoveId}？`}
        description="移除后不再追踪该商品的销量数据"
        destructive
        confirmText="确认移除"
        loading={remove.isPending}
        onConfirm={async () => {
          if (!confirmRemoveId) return;
          try {
            await remove.mutateAsync(confirmRemoveId);
            toast.success(`已移除 #${confirmRemoveId}`);
            setConfirmRemoveId(null);
          } catch (err) {
            toast.error(err instanceof Error ? err.message : "移除失败");
          }
        }}
      />
    </div>
  );
}
