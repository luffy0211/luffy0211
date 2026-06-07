"use client";

import { useState } from "react";
import {
  BarChart3,
  Package,
  TrendingUp,
  AlertTriangle,
  Loader2,
  RefreshCw,
  Trash2,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { ConfirmDialog } from "@/components/shared/confirm-dialog";
import {
  useHotProducts,
  useDelistCandidates,
  useMonitoredProducts,
  useRemoveMonitored,
  useRunDailyBatch,
} from "@/hooks/use-monitor";
import { toast } from "@/lib/toast";
import { formatDateTime } from "@/lib/format";
import type { MonitoredProduct } from "@/lib/types";

function ListingPlatformBadges({ product }: { product: MonitoredProduct }) {
  const platforms = product.listing_platforms ?? [];
  if (platforms.length === 0) {
    return <span className="text-xs text-slate-400">未记录</span>;
  }

  return (
    <div className="flex flex-wrap justify-end gap-1.5">
      {platforms.map((item) => (
        <span
          key={`${item.platform}-${item.shop_account_id}-${item.listing_id}`}
          className="rounded-full border border-slate-200 bg-slate-50 px-2 py-0.5 text-xs text-slate-700"
          title={item.shop_name || item.account_name || item.platform_label}
        >
          {item.platform_label || item.platform}
        </span>
      ))}
    </div>
  );
}

export function StepMonitor() {
  const [tab, setTab] = useState("listed");
  const [search, setSearch] = useState("");
  const [removeId, setRemoveId] = useState<number | null>(null);
  const [runInBackground, setRunInBackground] = useState(false);

  const hot = useHotProducts();
  const delist = useDelistCandidates();
  const monitored = useMonitoredProducts();
  const remove = useRemoveMonitored();
  const dailyBatch = useRunDailyBatch();

  async function handleBatch() {
    try {
      const r = await dailyBatch.mutateAsync({
        browser_mode: runInBackground ? "hidden" : "foreground",
      });
      toast.success(
        `快照 ${r.snapshots.snapshots_count} · 爆品 ${r.hot_triggered} · 下架 ${r.delisted}`,
      );
      hot.refetch();
      delist.refetch();
      monitored.refetch();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "批量任务失败");
    }
  }

  function handleRefresh() {
    hot.refetch();
    delist.refetch();
    monitored.refetch();
  }

  async function handleRemove() {
    if (!removeId) return;
    try {
      await remove.mutateAsync(removeId);
      toast.success("已移除");
      setRemoveId(null);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "移除失败");
    }
  }

  const listedProducts = (monitored.data || []).filter(
    (p) => !search || (p.title || "").toLowerCase().includes(search.toLowerCase()),
  );

  return (
    <div className="animate-fade-in-up space-y-4">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-3">
          <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-brand-500 to-brand-700 flex items-center justify-center">
            <BarChart3 className="w-4 h-4 text-white" />
          </div>
          <div>
            <h2 className="text-base font-semibold text-slate-800">第四步：监控</h2>
            <p className="text-xs text-muted-foreground mt-0.5">
              查看已上架商品的销量和判定结果
            </p>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <label className="flex items-center gap-2 text-xs text-slate-600">
            <Checkbox checked={runInBackground} onCheckedChange={(c) => setRunInBackground(!!c)} />
            后台执行
          </label>
          <Button size="sm" variant="outline" onClick={handleRefresh}>
            <RefreshCw className="h-3.5 w-3.5" />
            刷新
          </Button>
          <Button size="sm" onClick={handleBatch} disabled={dailyBatch.isPending}>
            {dailyBatch.isPending ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            ) : (
              <RefreshCw className="h-3.5 w-3.5" />
            )}
            {dailyBatch.isPending ? "执行中…" : "触发批量"}
          </Button>
        </div>
      </div>

      <Tabs value={tab} onValueChange={setTab}>
        <TabsList>
          <TabsTrigger value="listed">
            <Package className="h-3.5 w-3.5" />
            已上架 ({monitored.data?.length ?? 0})
          </TabsTrigger>
          <TabsTrigger value="hot">
            <TrendingUp className="h-3.5 w-3.5" />
            爆品 ({hot.data?.length ?? 0})
          </TabsTrigger>
          <TabsTrigger value="delist">
            <AlertTriangle className="h-3.5 w-3.5" />
            下架候选 ({delist.data?.length ?? 0})
          </TabsTrigger>
        </TabsList>

        <TabsContent value="listed" className="mt-3">
          {monitored.isLoading ? (
            <div className="space-y-2">
              {Array.from({ length: 3 }).map((_, i) => (
                <Skeleton key={i} className="h-10" />
              ))}
            </div>
          ) : monitored.isError ? (
            <div className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-700">
              加载失败
            </div>
          ) : (
            <>
              <Input
                className="mb-3 max-w-xs"
                placeholder="搜索商品标题…"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
              />
              {listedProducts.length === 0 ? (
                <div className="rounded-lg border border-border bg-card p-10 text-center space-y-2">
                  <Package className="w-10 h-10 text-slate-300 mx-auto" />
                  <p className="text-sm text-slate-500">
                    {search ? "无匹配商品" : "还没有在售商品"}
                  </p>
                  <p className="text-xs text-slate-400">
                    {search ? "尝试其他关键词" : "完成上架后，商品将出现在这里"}
                  </p>
                </div>
              ) : (
                <div className="rounded-lg border border-border overflow-hidden">
                  <Table>
                    <TableHeader>
                      <TableRow>
                        <TableHead className="w-16">ID</TableHead>
                        <TableHead>商品</TableHead>
                        <TableHead className="w-56 text-right">上架平台</TableHead>
                        <TableHead className="w-44">上架时间</TableHead>
                        <TableHead className="w-24">操作</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {listedProducts.map((p) => (
                        <TableRow key={p.product_id}>
                          <TableCell className="font-mono text-xs text-slate-500">
                            #{p.product_id}
                          </TableCell>
                          <TableCell className="text-sm font-medium text-slate-700 max-w-[300px] truncate">
                            {p.title}
                          </TableCell>
                          <TableCell>
                            <ListingPlatformBadges product={p} />
                          </TableCell>
                          <TableCell className="text-xs text-slate-500">
                            {p.listed_at ? formatDateTime(p.listed_at) : "—"}
                          </TableCell>
                          <TableCell>
                            <Button
                              size="sm"
                              variant="ghost"
                              onClick={() => setRemoveId(p.product_id)}
                              className="text-danger hover:text-danger hover:bg-danger-bg"
                            >
                              <Trash2 className="h-3.5 w-3.5" />
                            </Button>
                          </TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                </div>
              )}
            </>
          )}
        </TabsContent>

        <TabsContent value="hot" className="mt-3">
          {hot.isLoading ? (
            <div className="space-y-2">
              {Array.from({ length: 3 }).map((_, i) => (
                <Skeleton key={i} className="h-10" />
              ))}
            </div>
          ) : hot.isError ? (
            <div className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-700">
              加载失败
            </div>
          ) : (hot.data || []).length === 0 ? (
            <div className="rounded-lg border border-border bg-card p-10 text-center space-y-2">
              <TrendingUp className="w-10 h-10 text-slate-300 mx-auto" />
              <p className="text-sm text-slate-500">暂无爆品</p>
              <p className="text-xs text-slate-400">7日累计销量 ≥ 100 单时自动标记</p>
            </div>
          ) : (
            <div className="rounded-lg border border-emerald-200 overflow-hidden">
              <div className="px-4 py-3 bg-emerald-50 border-b border-emerald-100">
                <h3 className="text-sm font-semibold text-emerald-700 flex items-center gap-2">
                  <TrendingUp className="w-4 h-4" />
                  爆品 · 7日累计 ≥ 100 单
                </h3>
              </div>
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>商品</TableHead>
                    <TableHead className="w-24 text-right">7日销量</TableHead>
                    <TableHead className="w-48">分平台</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {hot.data!.map((h: any) => (
                    <TableRow key={h.product_id}>
                      <TableCell className="text-sm font-medium text-slate-700 max-w-[300px] truncate">
                        {h.title}
                      </TableCell>
                      <TableCell className="text-right">
                        <span className="text-sm font-bold text-emerald-600">
                          {h.total_7d}
                        </span>
                      </TableCell>
                      <TableCell className="text-xs text-slate-500">
                        {Object.entries(h.platforms || {}).map(([k, v]) => (
                          <span key={k} className="mr-2">
                            {k}: {v as number}
                          </span>
                        ))}
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
          )}
        </TabsContent>

        <TabsContent value="delist" className="mt-3">
          {delist.isLoading ? (
            <div className="space-y-2">
              {Array.from({ length: 3 }).map((_, i) => (
                <Skeleton key={i} className="h-10" />
              ))}
            </div>
          ) : delist.isError ? (
            <div className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-700">
              加载失败
            </div>
          ) : (delist.data || []).length === 0 ? (
            <div className="rounded-lg border border-border bg-card p-10 text-center space-y-2">
              <AlertTriangle className="w-10 h-10 text-slate-300 mx-auto" />
              <p className="text-sm text-slate-500">暂无下架候选</p>
              <p className="text-xs text-slate-400">上架超 7 天且 7日累计销量 &lt; 100 单时出现</p>
            </div>
          ) : (
            <div className="rounded-lg border border-red-200 overflow-hidden">
              <div className="px-4 py-3 bg-red-50 border-b border-red-100">
                <h3 className="text-sm font-semibold text-red-600 flex items-center gap-2">
                  <AlertTriangle className="w-4 h-4" />
                  下架候选 · 7日累计 &lt; 100 单
                </h3>
              </div>
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>商品</TableHead>
                    <TableHead className="w-24 text-right">7日销量</TableHead>
                    <TableHead className="w-36">上架时间</TableHead>
                    <TableHead className="w-48">分平台</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {delist.data!.map((d: any) => (
                    <TableRow key={d.product_id}>
                      <TableCell className="text-sm font-medium text-slate-700 max-w-[250px] truncate">
                        {d.title}
                      </TableCell>
                      <TableCell className="text-right">
                        <span className="text-sm font-bold text-red-500">
                          {d.total_7d}
                        </span>
                      </TableCell>
                      <TableCell className="text-xs text-slate-500">
                        {d.listed_at?.slice(0, 10) || "—"}
                      </TableCell>
                      <TableCell className="text-xs text-slate-500">
                        {Object.entries(d.platforms || {}).map(([k, v]) => (
                          <span key={k} className="mr-2">
                            {k}: {v as number}
                          </span>
                        ))}
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
          )}
        </TabsContent>
      </Tabs>

      <ConfirmDialog
        open={removeId !== null}
        onOpenChange={(v) => !v && setRemoveId(null)}
        title="移除监控商品？"
        description="商品会从监控列表中移除"
        destructive
        confirmText="确认移除"
        loading={remove.isPending}
        onConfirm={handleRemove}
      />
    </div>
  );
}
