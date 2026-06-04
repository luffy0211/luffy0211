"use client";

import { useMemo, useState, type ComponentType } from "react";
import {
  Activity,
  AlertTriangle,
  Boxes,
  CheckCircle2,
  Eye,
  FileText,
  LineChart,
  Link2,
  RefreshCw,
  RotateCcw,
  ShoppingBag,
  Store,
  TrendingUp,
} from "lucide-react";
import {
  useIgnoreXhsSalesListing,
  usePlatformMonitorPlatforms,
  usePlatformContents,
  usePlatformOverview,
  usePlatformProducts,
  useRestoreXhsSalesListing,
  useTriggerPlatformSalesSnapshot,
  useTriggerXhsContentSnapshot,
  useTriggerXhsSalesSnapshot,
  useXhsMonitorDebug,
  useXhsMonitorReconcile,
  useXhsNoteMetrics,
} from "@/hooks/use-platform-monitor";
import { Checkbox } from "@/components/ui/checkbox";
import { toast } from "@/lib/toast";
import type {
  PlatformCard,
  PlatformContentRow,
  PlatformDailyPoint,
  PlatformMonitorPlatformDefinition,
  PlatformProductRow,
  PlatformSnapshotTriggerResponse,
  XhsNoteMetricRow,
  XhsReconcileResponse,
} from "@/lib/types";
import { cn } from "@/lib/utils";

const DAY_OPTIONS = [7, 14, 30];
const PRIMARY_PLATFORM = "xhs";

const FALLBACK_PLATFORM_SECTIONS: PlatformMonitorPlatformDefinition[] = [
  {
    code: PRIMARY_PLATFORM,
    label: "小红书",
    state: "live",
    summary: "销量、笔记热度、内容与商品承接",
    capabilities: ["shop_account", "listing", "sales_monitor", "content_publish", "content_monitor"],
    primary: true,
  },
  { code: "doudian", label: "抖店", state: "partial", summary: "商品销量与活动表现", capabilities: ["shop_account", "listing", "sales_monitor"], primary: false },
  { code: "pinduoduo", label: "拼多多", state: "placeholder", summary: "价格、销量与库存变化", capabilities: ["shop_account", "listing"], primary: false },
  { code: "shipinhao", label: "视频号", state: "partial", summary: "短视频内容与商品转化", capabilities: ["shop_account", "listing", "sales_monitor", "content_publish"], primary: false },
  { code: "qianniu", label: "千牛", state: "partial", summary: "店铺商品与订单表现", capabilities: ["shop_account", "listing", "sales_monitor"], primary: false },
  { code: "taobao", label: "淘宝/天猫", state: "placeholder", summary: "货盘、流量与销售变化", capabilities: ["shop_account", "listing", "sales_monitor"], primary: false },
];

function fmtNumber(value?: number | null): string {
  return new Intl.NumberFormat("zh-CN").format(value ?? 0);
}

function fmtDate(value?: string | null): string {
  if (!value) return "-";
  return value.slice(0, 10);
}

function changeClass(value: number): string {
  if (value > 0) return "text-emerald-700";
  if (value < 0) return "text-rose-700";
  return "text-slate-500";
}

function salesStatusClass(status: PlatformProductRow["sales_status"]): string {
  if (status === "synced") return "border-emerald-200 bg-emerald-50 text-emerald-700";
  if (status === "not_in_latest_snapshot" || status === "delisted") {
    return "border-amber-200 bg-amber-50 text-amber-700";
  }
  if (status === "ignored") return "border-slate-200 bg-slate-100 text-slate-600";
  if (status === "stale_snapshot") return "border-orange-200 bg-orange-50 text-orange-700";
  return "border-slate-200 bg-slate-50 text-slate-600";
}

function MetricCard({
  icon: Icon,
  label,
  value,
  sub,
}: {
  icon: ComponentType<{ className?: string }>;
  label: string;
  value: string;
  sub: string;
}) {
  return (
    <div className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
      <div className="flex items-center justify-between gap-3">
        <div className="min-w-0">
          <div className="text-xs text-slate-500">{label}</div>
          <div className="mt-1 text-2xl font-semibold text-slate-900">{value}</div>
        </div>
        <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-md bg-slate-50 text-slate-600 ring-1 ring-slate-200">
          <Icon className="h-4 w-4" />
        </div>
      </div>
      <div className="mt-3 text-xs text-slate-500">{sub}</div>
    </div>
  );
}

function statusTone(ok: boolean, partial = false): string {
  if (ok) return "border-emerald-200 bg-emerald-50 text-emerald-700";
  if (partial) return "border-amber-200 bg-amber-50 text-amber-700";
  return "border-slate-200 bg-slate-50 text-slate-600";
}

function salesSnapshotMessage(
  result?: PlatformSnapshotTriggerResponse["result"],
  platformLabel = "平台",
  platformCode = "platform",
): string {
  if (!result) return "";
  const productsCount = result.products_count ?? 0;
  const snapshotsCount = result.snapshots_count ?? 0;
  const accountsCount = result.accounts_count ?? 0;
  const listingsCount = result.listings_count ?? 0;
  const ignoredCount = result.ignored_listings_count ?? 0;
  const unmatchedCount = result.unmatched_listings_count ?? Math.max(0, listingsCount - snapshotsCount);
  const prefix = `${platformLabel}销量采集返回：账号 ${fmtNumber(accountsCount)} 个，监控 ${fmtNumber(listingsCount)} 个，忽略 ${fmtNumber(ignoredCount)} 个，抓取 ${fmtNumber(productsCount)} 个，匹配 ${fmtNumber(snapshotsCount)} 个，当前未出现 ${fmtNumber(unmatchedCount)} 个`;

  if (result.skipped_reason === "no_accounts") {
    return `${prefix}。没有可用的${platformLabel}店铺账号`;
  }
  if (result.skipped_reason === "no_listings") {
    return `${prefix}。账号存在，但没有已上架商品记录`;
  }
  if (result.skipped_reason === "rpc_no_products") {
    return `${prefix}。已触发 Agent，但未返回商品，请看 Agent 在线、登录态和 ${platformCode}_monitor 日志`;
  }
  if (result.skipped_reason === "no_matches") {
    return `${prefix}。Agent 抓到商品，但没有按商品ID或标题匹配到系统上架记录`;
  }
  return prefix;
}

function XhsDebugPanel({
  debug,
  onSales,
  onContent,
  salesBusy,
  contentBusy,
  salesMessage,
  contentMessage,
  runInBackground,
  onRunInBackgroundChange,
}: {
  debug?: {
    sales: {
      listings: number;
      total_listings?: number;
      ignored_listings?: number;
      snapshots: number;
      today_snapshots: number;
      latest_snapshot_date: string | null;
      ready: boolean;
    };
    notes: {
      contents: number;
      contents_with_remote_id: number;
      contents_with_match_key: number;
      match_strategy: string;
      snapshots: number;
      latest_snapshot_date: string | null;
      ready: boolean;
    };
  };
  onSales: () => void;
  onContent: () => void;
  salesBusy: boolean;
  contentBusy: boolean;
  salesMessage?: string;
  contentMessage?: string;
  runInBackground: boolean;
  onRunInBackgroundChange: (value: boolean) => void;
}) {
  const sales = debug?.sales;
  const notes = debug?.notes;
  const salesPartial = !!sales && sales.listings > 0 && sales.snapshots === 0;
  const notesPartial = !!notes && notes.contents > 0 && notes.snapshots === 0;
  const salesLabel = sales?.ready
    ? "销量已接入"
    : salesPartial
      ? "有商品待采集"
      : "等待商品上架";
  const notesLabel = notes?.ready
    ? "笔记热度已接入"
    : notesPartial
      ? notes.contents_with_match_key > 0
        ? "等待热度采集"
        : "缺标题"
      : "等待笔记发布";

  return (
    <div className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
      <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
        <div>
          <div className="text-sm font-semibold text-slate-900">小红书采集联调</div>
          <div className="mt-1 text-xs text-slate-500">
            页面只展示已落库的数据；这里用来判断采集、匹配、落库是哪一段没通
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <label className="flex h-8 items-center gap-2 text-xs text-slate-600">
            <Checkbox checked={runInBackground} onCheckedChange={(c) => onRunInBackgroundChange(!!c)} />
            后台执行
          </label>
          <button
            type="button"
            onClick={onSales}
            disabled={salesBusy}
            className="inline-flex h-8 items-center gap-2 rounded-md border border-slate-200 px-3 text-sm text-slate-700 hover:bg-slate-50 disabled:opacity-60"
          >
            <RefreshCw className={cn("h-4 w-4", salesBusy && "animate-spin")} />
            同步销量
          </button>
          <button
            type="button"
            onClick={onContent}
            disabled={contentBusy}
            className="inline-flex h-8 items-center gap-2 rounded-md border border-slate-200 px-3 text-sm text-slate-700 hover:bg-slate-50 disabled:opacity-60"
          >
            <RefreshCw className={cn("h-4 w-4", contentBusy && "animate-spin")} />
            同步笔记热度
          </button>
        </div>
      </div>
      <div className="mt-4 grid gap-3 md:grid-cols-2">
        <div className="rounded-md border border-slate-200 bg-slate-50/40 p-3">
          <div className="flex items-center justify-between gap-2">
            <div className="text-sm font-medium text-slate-900">商品销量</div>
            <span className={cn("rounded-full border px-2 py-0.5 text-xs", statusTone(!!sales?.ready, salesPartial))}>
              {salesLabel}
            </span>
          </div>
          <div className="mt-3 grid grid-cols-3 gap-2 text-xs text-slate-500">
            <div>
              <div>上架商品</div>
              <div className="mt-1 text-sm font-semibold text-slate-900">{fmtNumber(sales?.listings)}</div>
            </div>
            <div>
              <div>快照数</div>
              <div className="mt-1 text-sm font-semibold text-slate-900">{fmtNumber(sales?.snapshots)}</div>
            </div>
            <div>
              <div>最新快照</div>
              <div className="mt-1 text-sm font-semibold text-slate-900">{fmtDate(sales?.latest_snapshot_date)}</div>
            </div>
          </div>
          {(sales?.ignored_listings ?? 0) > 0 ? (
            <div className="mt-3 flex items-center gap-1.5 text-xs text-slate-500">
              <CheckCircle2 className="h-3.5 w-3.5 text-slate-400" />
              已忽略 {fmtNumber(sales?.ignored_listings)} 个确认下架商品
            </div>
          ) : null}
          {salesMessage ? <div className="mt-3 text-xs text-slate-500">{salesMessage}</div> : null}
        </div>
        <div className="rounded-md border border-slate-200 bg-slate-50/40 p-3">
          <div className="flex items-center justify-between gap-2">
            <div className="text-sm font-medium text-slate-900">笔记热度</div>
            <span className={cn("rounded-full border px-2 py-0.5 text-xs", statusTone(!!notes?.ready, notesPartial))}>
              {notesLabel}
            </span>
          </div>
          <div className="mt-3 grid grid-cols-3 gap-2 text-xs text-slate-500">
            <div>
              <div>已发笔记</div>
              <div className="mt-1 text-sm font-semibold text-slate-900">{fmtNumber(notes?.contents)}</div>
            </div>
            <div>
              <div>可匹配标题</div>
              <div className="mt-1 text-sm font-semibold text-slate-900">{fmtNumber(notes?.contents_with_match_key)}</div>
            </div>
            <div>
              <div>热度快照</div>
              <div className="mt-1 text-sm font-semibold text-slate-900">{fmtNumber(notes?.snapshots)}</div>
            </div>
          </div>
          {contentMessage ? <div className="mt-3 text-xs text-slate-500">{contentMessage}</div> : null}
        </div>
      </div>
    </div>
  );
}

function reconcileStatusClass(status: XhsReconcileResponse["checks"][number]["status"]): string {
  if (status === "ok") return "border-emerald-200 bg-emerald-50 text-emerald-700";
  if (status === "warn") return "border-amber-200 bg-amber-50 text-amber-700";
  return "border-rose-200 bg-rose-50 text-rose-700";
}

function reconcileStatusText(status: XhsReconcileResponse["checks"][number]["status"]): string {
  if (status === "ok") return "正常";
  if (status === "warn") return "需关注";
  return "阻断";
}

function XhsReconcilePanel({ data }: { data?: XhsReconcileResponse }) {
  const checks = data?.checks ?? [];
  return (
    <div className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
      <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
        <div>
          <div className="text-sm font-semibold text-slate-900">小红书数据对账</div>
          <div className="mt-1 text-xs text-slate-500">检查店铺、上架、销量快照、发布记录和笔记热度是否能串成同一条业务链路</div>
        </div>
        <div className="flex flex-wrap gap-2 text-xs">
          <span className="rounded-full border border-emerald-200 bg-emerald-50 px-2 py-1 text-emerald-700">正常 {fmtNumber(data?.summary.ok)}</span>
          <span className="rounded-full border border-amber-200 bg-amber-50 px-2 py-1 text-amber-700">关注 {fmtNumber(data?.summary.warn)}</span>
          <span className="rounded-full border border-rose-200 bg-rose-50 px-2 py-1 text-rose-700">阻断 {fmtNumber(data?.summary.blocker)}</span>
        </div>
      </div>
      <div className="mt-4 grid gap-2 md:grid-cols-3">
        {checks.map((item) => (
          <div key={item.key} className="rounded-md border border-slate-200 bg-slate-50/50 p-3">
            <div className="flex items-center justify-between gap-2">
              <div className="text-sm font-medium text-slate-900">{item.label}</div>
              <span className={cn("shrink-0 rounded-full border px-2 py-0.5 text-xs", reconcileStatusClass(item.status))}>
                {reconcileStatusText(item.status)}
              </span>
            </div>
            <div className="mt-2 text-xs leading-5 text-slate-500">{item.detail}</div>
          </div>
        ))}
        {checks.length === 0 ? (
          <div className="rounded-md border border-slate-200 bg-slate-50 px-3 py-8 text-center text-sm text-slate-500 md:col-span-3">
            暂无对账结果
          </div>
        ) : null}
      </div>
    </div>
  );
}

function platformStateLabel(def: PlatformMonitorPlatformDefinition, card?: PlatformCard): string {
  if (card && (card.listing_count > 0 || card.sales_7d > 0 || card.views > 0 || card.published_count > 0)) {
    return def.primary ? "真实数据" : "部分数据";
  }
  if (def.state === "live") return "待数据";
  if (def.state === "partial") return "部分接入";
  return "待接入";
}

function PlatformSectionGrid({
  definitions,
  cards,
  selectedPlatform,
  onSelectPlatform,
  onTriggerSales,
  salesPendingPlatform,
  salesMessagePlatform,
  salesMessage,
}: {
  definitions: PlatformMonitorPlatformDefinition[];
  cards: PlatformCard[];
  selectedPlatform: string;
  onSelectPlatform: (platform: string) => void;
  onTriggerSales?: (platform: string) => void;
  salesPendingPlatform?: string;
  salesMessagePlatform?: string;
  salesMessage?: string;
}) {
  const cardMap = useMemo(() => new Map(cards.map((card) => [card.platform, card])), [cards]);
  return (
    <div className="rounded-lg border border-slate-200 bg-white p-2 shadow-sm">
      <div className="grid gap-2 md:grid-cols-3 xl:grid-cols-6">
      {definitions.map((item) => {
        const card = cardMap.get(item.code);
        const hasData = !!card && (card.listing_count > 0 || card.sales_7d > 0 || card.views > 0 || card.published_count > 0);
        const selected = selectedPlatform === item.code;
        const active = selected || item.primary || hasData;
        const canTriggerSales =
          !item.primary && item.state !== "placeholder" && item.capabilities.includes("sales_monitor");
        const salesBusy = salesPendingPlatform === item.code;
        return (
        <div
          key={item.code}
          role="button"
          tabIndex={0}
          onClick={() => onSelectPlatform(item.code)}
          onKeyDown={(event) => {
            if (event.key === "Enter" || event.key === " ") {
              event.preventDefault();
              onSelectPlatform(item.code);
            }
          }}
          className={cn(
            "cursor-pointer rounded-md border px-3 py-2.5 outline-none transition-colors",
            active ? "border-brand-200 bg-brand-50" : "border-transparent bg-slate-50",
            selected && "ring-2 ring-brand-500/25",
          )}
        >
          <div className="flex items-center justify-between gap-2">
            <div className="flex min-w-0 items-center gap-2">
              <Store className={cn("h-4 w-4 shrink-0", active ? "text-brand-600" : "text-slate-400")} />
              <span className="truncate text-sm font-semibold text-slate-900">{item.label}</span>
            </div>
            <span
              className={cn(
                "shrink-0 rounded-full border px-2 py-0.5 text-xs",
                active
                  ? "border-emerald-200 bg-emerald-50 text-emerald-700"
                  : "border-slate-200 bg-slate-50 text-slate-500",
              )}
            >
              {platformStateLabel(item, card)}
            </span>
          </div>
          <div className="mt-1 truncate text-xs text-slate-500">{item.summary}</div>
          {card ? (
            <div className="mt-2 grid grid-cols-3 gap-1 text-[11px] text-slate-500">
              <span>上架 {fmtNumber(card.listing_count)}</span>
              <span>销量 {fmtNumber(card.sales_7d)}</span>
              <span>浏览 {fmtNumber(card.views)}</span>
            </div>
          ) : null}
          {canTriggerSales ? (
            <button
              type="button"
              onClick={(event) => {
                event.stopPropagation();
                onTriggerSales?.(item.code);
              }}
              disabled={salesBusy}
              className="mt-2 inline-flex h-7 w-full items-center justify-center gap-1.5 rounded-md border border-slate-200 bg-white px-2 text-xs text-slate-700 hover:bg-slate-50 disabled:opacity-60"
            >
              <RefreshCw className={cn("h-3.5 w-3.5", salesBusy && "animate-spin")} />
              同步销量
            </button>
          ) : null}
          {salesMessagePlatform === item.code && salesMessage ? (
            <div className="mt-2 rounded-md bg-white/70 px-2 py-1.5 text-[11px] leading-4 text-slate-600">
              {salesMessage}
            </div>
          ) : null}
        </div>
        );
      })}
      </div>
    </div>
  );
}

function TrendPanel({ points, platformLabel }: { points: PlatformDailyPoint[]; platformLabel: string }) {
  const maxSales = Math.max(1, ...points.map((p) => p.sales_7d));
  const maxViews = Math.max(1, ...points.map((p) => p.views));
  return (
    <div className="rounded-lg border border-slate-200 bg-white p-4">
      <div className="mb-4 flex items-center justify-between gap-3">
        <div>
          <div className="text-sm font-semibold text-slate-900">{platformLabel}每日变化</div>
          <div className="mt-1 text-xs text-slate-500">销量快照、内容浏览、互动与发布节奏</div>
        </div>
        <LineChart className="h-4 w-4 text-slate-400" />
      </div>
      {points.length === 0 ? (
        <div className="flex h-40 items-center justify-center rounded-md bg-slate-50 text-sm text-slate-500">
          暂无趋势数据
        </div>
      ) : (
        <div className="grid grid-cols-[54px_1fr] gap-x-3 gap-y-3">
          <div className="pt-1 text-xs text-slate-500">销量</div>
          <div className="flex h-24 items-end gap-1">
            {points.map((point) => (
              <div key={`sales-${point.date}`} className="flex min-w-0 flex-1 flex-col items-center justify-end">
                <div
                  className="w-full rounded-t bg-brand-500"
                  style={{ height: `${Math.max(4, (point.sales_7d / maxSales) * 88)}px` }}
                  title={`${point.date} 销量 ${point.sales_7d}`}
                />
              </div>
            ))}
          </div>
          <div className="pt-1 text-xs text-slate-500">热度</div>
          <div className="flex h-20 items-end gap-1">
            {points.map((point) => (
              <div key={`views-${point.date}`} className="flex min-w-0 flex-1 flex-col items-center justify-end">
                <div
                  className="w-full rounded-t bg-emerald-500"
                  style={{ height: `${Math.max(4, (point.views / maxViews) * 72)}px` }}
                  title={`${point.date} 浏览 ${point.views}`}
                />
              </div>
            ))}
          </div>
          <div />
          <div
            className="grid gap-1 text-[11px] text-slate-400"
            style={{ gridTemplateColumns: `repeat(${points.length}, minmax(0, 1fr))` }}
          >
            {points.map((point) => (
              <div key={`date-${point.date}`} className="truncate text-center">
                {point.date.slice(5)}
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

function ProductTable({
  rows,
  platformLabel,
  showIgnored,
  onToggleShowIgnored,
  onIgnore,
  onRestore,
  busyProductId,
}: {
  rows: PlatformProductRow[];
  platformLabel: string;
  showIgnored: boolean;
  onToggleShowIgnored: () => void;
  onIgnore: (productId: number) => void;
  onRestore: (productId: number) => void;
  busyProductId?: number;
}) {
  return (
    <div className="overflow-hidden rounded-lg border border-slate-200 bg-white shadow-sm">
      <div className="flex flex-col gap-3 border-b border-slate-200 px-4 py-3 lg:flex-row lg:items-center lg:justify-between">
        <div>
          <div className="text-sm font-semibold text-slate-900">{platformLabel}商品闭环</div>
          <div className="mt-1 text-xs text-slate-500">默认只看仍需监控的上架商品；确认下架后会从同步范围里移除</div>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={onToggleShowIgnored}
            className={cn(
              "inline-flex h-8 items-center gap-2 rounded-md border px-3 text-xs font-medium transition-colors",
              showIgnored
                ? "border-slate-300 bg-slate-900 text-white"
                : "border-slate-200 bg-white text-slate-600 hover:bg-slate-50",
            )}
          >
            {showIgnored ? "隐藏已忽略" : "显示已忽略"}
          </button>
          <Boxes className="h-4 w-4 text-slate-400" />
        </div>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full min-w-[980px] text-sm">
          <thead className="bg-slate-50 text-xs text-slate-500">
            <tr>
              <th className="px-4 py-2 text-left font-medium">商品</th>
              <th className="px-3 py-2 text-right font-medium">上架</th>
              <th className="px-3 py-2 text-right font-medium">笔记</th>
              <th className="px-3 py-2 text-right font-medium">7日销量</th>
              <th className="px-3 py-2 text-right font-medium">30日销量</th>
              <th className="px-3 py-2 text-right font-medium">浏览</th>
              <th className="px-3 py-2 text-left font-medium">判断</th>
              <th className="px-4 py-2 text-left font-medium">更新</th>
              <th className="px-4 py-2 text-right font-medium">操作</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {rows.map((row) => (
              <tr key={row.product_id} className={cn("hover:bg-slate-50", row.sales_status === "ignored" && "bg-slate-50/70")}>
                <td className="max-w-[300px] px-4 py-3">
                  <div className="truncate font-medium text-slate-900">{row.title || `商品 ${row.product_id}`}</div>
                  <div className="mt-1 flex flex-wrap items-center gap-1.5 text-xs text-slate-500">
                    <span>#{row.product_id}</span>
                    <span>·</span>
                    <span>{row.source || "-"}</span>
                    {row.ignored_listing_count > 0 ? <span className="text-slate-400">忽略 {row.ignored_listing_count}</span> : null}
                  </div>
                </td>
                <td className="px-3 py-3 text-right text-slate-700">{fmtNumber(row.listing_count)}</td>
                <td className="px-3 py-3 text-right text-slate-700">{fmtNumber(row.content_count)}</td>
                <td className="px-3 py-3 text-right">
                  <span className="font-medium text-slate-900">{fmtNumber(row.sales_7d)}</span>
                  {row.sales_delta_7d !== 0 ? (
                    <span className={cn("ml-2 text-xs", changeClass(row.sales_delta_7d))}>
                      {row.sales_delta_7d > 0 ? "+" : ""}
                      {fmtNumber(row.sales_delta_7d)}
                    </span>
                  ) : null}
                </td>
                <td className="px-3 py-3 text-right text-slate-700">{fmtNumber(row.sales_30d)}</td>
                <td className="px-3 py-3 text-right text-slate-700">{fmtNumber(row.views)}</td>
                <td className="px-3 py-3">
                  <div className="flex flex-wrap gap-1.5">
                    <span className="rounded-full bg-slate-100 px-2 py-1 text-xs text-slate-700">{row.action_hint}</span>
                    {row.sales_status !== "synced" ? (
                      <span className={cn("rounded-full border px-2 py-1 text-xs", salesStatusClass(row.sales_status))}>
                        {row.sales_status_label}
                      </span>
                    ) : null}
                  </div>
                </td>
                <td className="px-4 py-3 text-xs text-slate-500">
                  <div>{fmtDate(row.latest_sales_date || row.latest_content_date)}</div>
                  {row.sales_status === "synced" ? (
                    <div className="mt-1 text-emerald-700">{row.sales_status_label}</div>
                  ) : null}
                </td>
                <td className="px-4 py-3 text-right">
                  {row.sales_status === "not_in_latest_snapshot" ? (
                    <button
                      type="button"
                      onClick={() => onIgnore(row.product_id)}
                      disabled={busyProductId === row.product_id}
                      className="inline-flex h-8 items-center gap-1.5 rounded-md border border-amber-200 bg-amber-50 px-2.5 text-xs font-medium text-amber-800 hover:bg-amber-100 disabled:opacity-60"
                    >
                      <AlertTriangle className="h-3.5 w-3.5" />
                      确认下架
                    </button>
                  ) : row.sales_status === "ignored" ? (
                    <button
                      type="button"
                      onClick={() => onRestore(row.product_id)}
                      disabled={busyProductId === row.product_id}
                      className="inline-flex h-8 items-center gap-1.5 rounded-md border border-slate-200 bg-white px-2.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-60"
                    >
                      <RotateCcw className="h-3.5 w-3.5" />
                      恢复监控
                    </button>
                  ) : (
                    <span className="text-xs text-slate-400">-</span>
                  )}
                </td>
              </tr>
            ))}
            {rows.length === 0 && (
              <tr>
                <td colSpan={9} className="px-4 py-10 text-center text-sm text-slate-500">
                  暂无{platformLabel}商品监控数据
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function ContentTable({ rows, platformLabel }: { rows: PlatformContentRow[]; platformLabel: string }) {
  return (
    <div className="overflow-hidden rounded-lg border border-slate-200 bg-white">
      <div className="flex items-center justify-between border-b border-slate-200 px-4 py-3">
        <div>
          <div className="text-sm font-semibold text-slate-900">{platformLabel}内容表现</div>
          <div className="mt-1 text-xs text-slate-500">按笔记看浏览、互动、收藏和发布状态</div>
        </div>
        <FileText className="h-4 w-4 text-slate-400" />
      </div>
      <div className="overflow-x-auto">
        <table className="w-full min-w-[780px] text-sm">
          <thead className="bg-slate-50 text-xs text-slate-500">
            <tr>
              <th className="px-4 py-2 text-left font-medium">笔记</th>
              <th className="px-3 py-2 text-right font-medium">浏览</th>
              <th className="px-3 py-2 text-right font-medium">互动</th>
              <th className="px-3 py-2 text-right font-medium">收藏</th>
              <th className="px-3 py-2 text-left font-medium">状态</th>
              <th className="px-4 py-2 text-left font-medium">发布</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {rows.map((row) => (
              <tr key={row.id} className="hover:bg-slate-50">
                <td className="max-w-[340px] px-4 py-3">
                  <div className="truncate font-medium text-slate-900">{row.title || `内容 ${row.id}`}</div>
                  <div className="mt-1 truncate text-xs text-slate-500">{row.product_title || `商品 ${row.product_id}`}</div>
                </td>
                <td className="px-3 py-3 text-right text-slate-700">{fmtNumber(row.views)}</td>
                <td className="px-3 py-3 text-right text-slate-700">{fmtNumber(row.interactions)}</td>
                <td className="px-3 py-3 text-right text-slate-700">{fmtNumber(row.collects)}</td>
                <td className="px-3 py-3">
                  <span className="rounded-full bg-slate-100 px-2 py-1 text-xs text-slate-700">{row.status}</span>
                </td>
                <td className="px-4 py-3 text-xs text-slate-500">{fmtDate(row.published_at || row.created_at)}</td>
              </tr>
            ))}
            {rows.length === 0 && (
              <tr>
                <td colSpan={6} className="px-4 py-10 text-center text-sm text-slate-500">
                  暂无{platformLabel}内容监控数据
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function XhsNoteMetricTable({ rows }: { rows: XhsNoteMetricRow[] }) {
  return (
    <div className="overflow-hidden rounded-lg border border-slate-200 bg-white">
      <div className="flex items-center justify-between border-b border-slate-200 px-4 py-3">
        <div>
          <div className="text-sm font-semibold text-slate-900">小红书笔记表现</div>
          <div className="mt-1 text-xs text-slate-500">来自千帆后台和创作者中心，按标题与发布记录匹配</div>
        </div>
        <FileText className="h-4 w-4 text-slate-400" />
      </div>
      <div className="overflow-x-auto">
        <table className="w-full min-w-[980px] text-sm">
          <thead className="bg-slate-50 text-xs text-slate-500">
            <tr>
              <th className="px-4 py-2 text-left font-medium">笔记</th>
              <th className="px-3 py-2 text-right font-medium">千帆浏览</th>
              <th className="px-3 py-2 text-right font-medium">创作者浏览</th>
              <th className="px-3 py-2 text-right font-medium">点赞</th>
              <th className="px-3 py-2 text-right font-medium">评论</th>
              <th className="px-3 py-2 text-right font-medium">收藏</th>
              <th className="px-3 py-2 text-right font-medium">分享</th>
              <th className="px-3 py-2 text-right font-medium">支付订单</th>
              <th className="px-3 py-2 text-left font-medium">状态</th>
              <th className="px-4 py-2 text-left font-medium">最近抓取</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {rows.map((row) => (
              <tr key={row.id} className="hover:bg-slate-50">
                <td className="max-w-[320px] px-4 py-3">
                  <div className="truncate font-medium text-slate-900">{row.title || `笔记 ${row.id}`}</div>
                  <div className="mt-1 flex flex-wrap items-center gap-1.5 text-xs text-slate-500">
                    <span>{row.published_at || "-"}</span>
                    {row.product_title ? (
                      <>
                        <span>·</span>
                        <span className="truncate">{row.product_title}</span>
                      </>
                    ) : null}
                    {!row.matched ? <span className="text-amber-700">未匹配发布记录</span> : null}
                  </div>
                </td>
                <td className="px-3 py-3 text-right text-slate-700">{fmtNumber(row.ark_views)}</td>
                <td className="px-3 py-3 text-right text-slate-700">{fmtNumber(row.creator_views)}</td>
                <td className="px-3 py-3 text-right text-slate-700">{fmtNumber(row.likes)}</td>
                <td className="px-3 py-3 text-right text-slate-700">{fmtNumber(row.comments)}</td>
                <td className="px-3 py-3 text-right text-slate-700">{fmtNumber(row.collects)}</td>
                <td className="px-3 py-3 text-right text-slate-700">{fmtNumber(row.shares)}</td>
                <td className="px-3 py-3 text-right text-slate-700">{fmtNumber(row.pay_order_count)}</td>
                <td className="px-3 py-3">
                  <span className="rounded-full bg-slate-100 px-2 py-1 text-xs text-slate-700">{row.status || "-"}</span>
                </td>
                <td className="px-4 py-3 text-xs text-slate-500">{fmtDate(row.scraped_at || row.updated_at)}</td>
              </tr>
            ))}
            {rows.length === 0 && (
              <tr>
                <td colSpan={10} className="px-4 py-10 text-center text-sm text-slate-500">
                  暂无小红书笔记监控数据
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}

export function PlatformMonitorPanel() {
  const [days, setDays] = useState(14);
  const [showIgnored, setShowIgnored] = useState(false);
  const [busyProductId, setBusyProductId] = useState<number | undefined>();
  const [runInBackground, setRunInBackground] = useState(false);
  const [syncingPlatform, setSyncingPlatform] = useState<string | undefined>();
  const [platformSalesPlatform, setPlatformSalesPlatform] = useState<string | undefined>();
  const [selectedPlatform, setSelectedPlatform] = useState(PRIMARY_PLATFORM);
  const selectedParams = useMemo(
    () => ({ platform: selectedPlatform, days, limit: 50, include_ignored: showIgnored }),
    [selectedPlatform, days, showIgnored],
  );

  const allOverview = usePlatformOverview({ days });
  const selectedOverview = usePlatformOverview({ platform: selectedPlatform, days });
  const platformDefinitions = usePlatformMonitorPlatforms();
  const products = usePlatformProducts(selectedParams);
  const contents = usePlatformContents(selectedParams);
  const noteMetrics = useXhsNoteMetrics({ limit: 50, matched_only: true });
  const debug = useXhsMonitorDebug();
  const reconcile = useXhsMonitorReconcile();
  const triggerSales = useTriggerXhsSalesSnapshot();
  const triggerPlatformSales = useTriggerPlatformSalesSnapshot();
  const triggerContent = useTriggerXhsContentSnapshot();
  const ignoreSalesListing = useIgnoreXhsSalesListing();
  const restoreSalesListing = useRestoreXhsSalesListing();

  const platformItems = platformDefinitions.data?.items ?? FALLBACK_PLATFORM_SECTIONS;
  const platformLabelMap = useMemo(
    () => new Map(platformItems.map((item) => [item.code, item.label])),
    [platformItems],
  );
  const selectedDefinition = platformItems.find((item) => item.code === selectedPlatform);
  const selectedLabel = selectedDefinition?.label || platformLabelMap.get(selectedPlatform) || selectedPlatform;
  const selectedTotals = selectedOverview.data?.totals;
  const selectedDaily = selectedOverview.data?.daily ?? [];
  const hasXhsDetails = selectedPlatform === PRIMARY_PLATFORM;
  const hasContentPanel = !!selectedDefinition?.capabilities.some((capability) =>
    capability === "content_publish" || capability === "content_monitor"
  );
  const isLoading =
    allOverview.isLoading ||
    selectedOverview.isLoading ||
    platformDefinitions.isLoading ||
    products.isLoading ||
    contents.isLoading ||
    (hasXhsDetails && (noteMetrics.isLoading || debug.isLoading || reconcile.isLoading));
  const hasError =
    allOverview.isError ||
    selectedOverview.isError ||
    platformDefinitions.isError ||
    products.isError ||
    contents.isError ||
    (hasXhsDetails && (noteMetrics.isError || debug.isError || reconcile.isError));
  const allPlatformCount = platformItems.length;
  const salesTriggerResult = triggerSales.data?.result;
  const platformSalesTriggerResult = triggerPlatformSales.data?.result;
  const platformSalesTriggerPlatform = platformSalesPlatform;
  const contentTriggerResult = triggerContent.data?.result;
  const salesMessage = triggerSales.isError
    ? "销量采集触发失败，请看后端日志或 Agent 状态"
    : salesSnapshotMessage(salesTriggerResult, "小红书", "xhs");
  const platformSalesMessage = triggerPlatformSales.isError
    ? "平台销量采集触发失败，请看后端日志或 Agent 状态"
    : salesSnapshotMessage(
        platformSalesTriggerResult,
        platformLabelMap.get(platformSalesTriggerPlatform || "") || platformSalesTriggerPlatform || "平台",
        platformSalesTriggerPlatform || "platform",
      );
  const unsupportedNotes = contentTriggerResult?.unsupported?.length ?? 0;
  const contentErrors = contentTriggerResult?.errors ?? [];
  const contentMessage = triggerContent.isError
    ? "笔记热度采集触发失败，请看后端日志或 Agent 状态"
    : contentTriggerResult
      ? contentTriggerResult.ok === false
        ? `笔记热度采集未成功：${
            contentErrors
              .map((item) => String(item.error || item.message || item.source || "unknown"))
              .filter(Boolean)
              .join("；") || "请看 Agent 在线、登录态和 content_monitor 日志"
          }`
        : unsupportedNotes > 0
          ? `笔记热度 RPC 暂未接入：${unsupportedNotes} 个平台 unsupported`
          : `笔记热度采集返回：抓取 ${fmtNumber(contentTriggerResult.count ?? 0)} 篇，匹配 ${fmtNumber(contentTriggerResult.matched_count ?? 0)} 篇，写入 ${fmtNumber(contentTriggerResult.total_snapshots)} 条快照`
      : "";

  async function handleIgnoreProduct(productId: number) {
    setBusyProductId(productId);
    try {
      const result = await ignoreSalesListing.mutateAsync({ productId, platform: selectedPlatform });
      toast.success(`已确认下架，忽略 ${fmtNumber(result.ignored_count ?? 0)} 条上架记录`);
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "确认下架失败");
    } finally {
      setBusyProductId(undefined);
    }
  }

  async function handleRestoreProduct(productId: number) {
    setBusyProductId(productId);
    try {
      const result = await restoreSalesListing.mutateAsync({ productId, platform: selectedPlatform });
      toast.success(`已恢复监控 ${fmtNumber(result.restored_count ?? 0)} 条上架记录`);
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "恢复监控失败");
    } finally {
      setBusyProductId(undefined);
    }
  }

  async function handleTriggerPlatformSales(platform: string) {
    setPlatformSalesPlatform(platform);
    setSyncingPlatform(platform);
    try {
      const result = await triggerPlatformSales.mutateAsync({
        platform,
        browserMode: runInBackground ? "hidden" : "foreground",
      });
      setPlatformSalesPlatform(result.platform);
      const label = platformLabelMap.get(result.platform) || result.platform;
      toast.success(`${label}销量同步已返回`);
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "平台销量采集触发失败");
    } finally {
      setSyncingPlatform(undefined);
    }
  }

  return (
    <div className="space-y-5 bg-slate-50/60 p-4 sm:p-6">
      <div className="rounded-lg border border-slate-200 bg-white px-4 py-4 shadow-sm">
        <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
        <div>
          <h1 className="text-xl font-semibold text-slate-900">平台经营监控</h1>
          <div className="mt-1 text-sm text-slate-500">
            全平台入口 · 当前查看 {selectedLabel} · 最近 {days} 天
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <div className="flex rounded-md border border-slate-200 bg-white p-1">
            {DAY_OPTIONS.map((option) => (
              <button
                key={option}
                type="button"
                onClick={() => setDays(option)}
                className={cn(
                  "h-8 rounded px-3 text-sm transition-colors",
                  days === option ? "bg-brand-600 text-white" : "text-slate-600 hover:bg-slate-100",
                )}
              >
                {option}天
              </button>
            ))}
          </div>
          <button
            type="button"
            onClick={() => {
              allOverview.refetch();
              selectedOverview.refetch();
              platformDefinitions.refetch();
              products.refetch();
              contents.refetch();
              if (hasXhsDetails) {
                noteMetrics.refetch();
                debug.refetch();
                reconcile.refetch();
              }
            }}
            className="inline-flex h-9 items-center gap-2 rounded-md border border-slate-200 bg-white px-3 text-sm text-slate-700 hover:bg-slate-50"
          >
            <RefreshCw className={cn("h-4 w-4", isLoading && "animate-spin")} />
            刷新
          </button>
        </div>
      </div>
      </div>

      {hasError && (
        <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">
          平台监控数据加载失败，请确认后端已包含 platform-monitor 路由。
        </div>
      )}

      <PlatformSectionGrid
        definitions={platformItems}
        cards={allOverview.data?.platforms ?? []}
        selectedPlatform={selectedPlatform}
        onSelectPlatform={setSelectedPlatform}
        onTriggerSales={handleTriggerPlatformSales}
        salesPendingPlatform={syncingPlatform}
        salesMessagePlatform={platformSalesTriggerPlatform}
        salesMessage={platformSalesMessage}
      />

      {hasXhsDetails ? (
        <>
          <XhsDebugPanel
            debug={debug.data}
            onSales={() => triggerSales.mutate(runInBackground ? "hidden" : "foreground")}
            onContent={() => triggerContent.mutate(runInBackground ? "hidden" : "foreground")}
            salesBusy={triggerSales.isPending}
            contentBusy={triggerContent.isPending}
            salesMessage={salesMessage}
            contentMessage={contentMessage}
            runInBackground={runInBackground}
            onRunInBackgroundChange={setRunInBackground}
          />

          <XhsReconcilePanel data={reconcile.data} />
        </>
      ) : null}

      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-5">
        <MetricCard
          icon={ShoppingBag}
          label={`${selectedLabel}7日销量`}
          value={fmtNumber(selectedTotals?.sales_7d)}
          sub={`30日销量 ${fmtNumber(selectedTotals?.sales_30d)}`}
        />
        <MetricCard
          icon={TrendingUp}
          label="销量变化"
          value={`${(selectedTotals?.sales_delta_7d ?? 0) > 0 ? "+" : ""}${fmtNumber(selectedTotals?.sales_delta_7d)}`}
          sub="对比窗口内首个快照"
        />
        <MetricCard
          icon={Eye}
          label="内容浏览"
          value={fmtNumber(selectedTotals?.views)}
          sub={`互动 ${fmtNumber(selectedTotals?.interactions)}`}
        />
        <MetricCard
          icon={FileText}
          label="已发布内容"
          value={fmtNumber(selectedTotals?.published_count)}
          sub={`上架商品 ${fmtNumber(selectedTotals?.listing_count)}`}
        />
        <MetricCard
          icon={Activity}
          label="平台入口"
          value={fmtNumber(allPlatformCount)}
          sub={`${selectedLabel}为当前详细监控平台`}
        />
      </div>

      <div className="grid gap-5 xl:grid-cols-[minmax(0,1.35fr)_minmax(320px,0.65fr)]">
        <TrendPanel points={selectedDaily} platformLabel={selectedLabel} />
        <div className="rounded-lg border border-slate-200 bg-white p-4">
          <div className="flex items-center justify-between gap-3">
            <div>
              <div className="text-sm font-semibold text-slate-900">{selectedLabel}闭环检查</div>
              <div className="mt-1 text-xs text-slate-500">商品、内容、热度、销量同屏对齐</div>
            </div>
            <Link2 className="h-4 w-4 text-slate-400" />
          </div>
          <div className="mt-4 space-y-3">
            <div className="rounded-md bg-slate-50 px-3 py-3">
              <div className="text-xs text-slate-500">内容生产</div>
              <div className="mt-1 text-sm font-medium text-slate-900">{fmtNumber(selectedTotals?.published_count)} 条内容</div>
            </div>
            <div className="rounded-md bg-slate-50 px-3 py-3">
              <div className="text-xs text-slate-500">内容反馈</div>
              <div className="mt-1 text-sm font-medium text-slate-900">{fmtNumber(selectedTotals?.views)} 浏览 / {fmtNumber(selectedTotals?.interactions)} 互动</div>
            </div>
            <div className="rounded-md bg-slate-50 px-3 py-3">
              <div className="text-xs text-slate-500">商品承接</div>
              <div className="mt-1 text-sm font-medium text-slate-900">{fmtNumber(selectedTotals?.listing_count)} 个上架商品</div>
            </div>
            <div className="rounded-md bg-slate-50 px-3 py-3">
              <div className="text-xs text-slate-500">销售结果</div>
              <div className="mt-1 text-sm font-medium text-slate-900">{fmtNumber(selectedTotals?.sales_7d)} 单 / 7日</div>
            </div>
          </div>
        </div>
      </div>

      <ProductTable
        rows={products.data?.items ?? []}
        platformLabel={selectedLabel}
        showIgnored={showIgnored}
        onToggleShowIgnored={() => setShowIgnored((value) => !value)}
        onIgnore={handleIgnoreProduct}
        onRestore={handleRestoreProduct}
        busyProductId={busyProductId}
      />
      {hasContentPanel ? <ContentTable rows={contents.data?.items ?? []} platformLabel={selectedLabel} /> : null}
      {hasXhsDetails ? <XhsNoteMetricTable rows={noteMetrics.data?.items ?? []} /> : null}
    </div>
  );
}
