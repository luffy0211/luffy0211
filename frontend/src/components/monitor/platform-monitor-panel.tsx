"use client";

import { useMemo, useState, type ComponentType } from "react";
import {
  Activity,
  AlertTriangle,
  BarChart3,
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
  useIgnorePlatformSalesListing,
  usePlatformMonitorDebug,
  usePlatformMonitorPlatforms,
  usePlatformMonitorReconcile,
  usePlatformContents,
  usePlatformOverview,
  usePlatformProducts,
  useRestorePlatformSalesListing,
  useTriggerPlatformContentSnapshot,
  useTriggerPlatformSalesSnapshot,
  useXhsNoteMetrics,
} from "@/hooks/use-platform-monitor";
import { Checkbox } from "@/components/ui/checkbox";
import { toast } from "@/lib/toast";
import type {
  PlatformCard,
  PlatformContentRow,
  PlatformDailyPoint,
  PlatformMonitorDebugResponse,
  PlatformMonitorPlatformDefinition,
  PlatformMonitorReconcileResponse,
  PlatformProductRow,
  PlatformSnapshotTriggerResponse,
  XhsNoteMetricRow,
} from "@/lib/types";
import { cn } from "@/lib/utils";

const DAY_OPTIONS = [7, 14, 30];
const PRIMARY_PLATFORM = "xhs";
const HIDDEN_PLATFORM_CODES = new Set(["taobao"]);

function contentLabelForPlatform(platform: string): string {
  return platform === "xhs" ? "笔记" : "图文";
}

const FALLBACK_PLATFORM_SECTIONS: PlatformMonitorPlatformDefinition[] = [
  {
    code: PRIMARY_PLATFORM,
    label: "小红书",
    state: "live",
    summary: "销量、笔记热度、内容与商品承接",
    capabilities: ["shop_account", "listing", "sales_monitor", "content_publish", "content_monitor"],
    primary: true,
  },
  { code: "doudian", label: "抖店", state: "live", summary: "商品销量、图文热度与商品承接", capabilities: ["shop_account", "listing", "sales_monitor", "content_publish", "content_monitor"], primary: false },
  { code: "pinduoduo", label: "拼多多", state: "partial", summary: "商品销量、库存与上架承接", capabilities: ["shop_account", "listing", "sales_monitor"], primary: false },
  { code: "shipinhao", label: "视频号", state: "partial", summary: "商品销量、库存与视频号小店承接", capabilities: ["shop_account", "listing", "sales_monitor", "content_publish"], primary: false },
  { code: "qianniu", label: "千牛", state: "partial", summary: "店铺商品与订单表现", capabilities: ["shop_account", "listing", "sales_monitor"], primary: false },
];

export function getVisiblePlatformSections(
  items: PlatformMonitorPlatformDefinition[] = FALLBACK_PLATFORM_SECTIONS,
): PlatformMonitorPlatformDefinition[] {
  return items.filter((item) => !HIDDEN_PLATFORM_CODES.has(item.code));
}

function fmtNumber(value?: number | null): string {
  return new Intl.NumberFormat("zh-CN").format(value ?? 0);
}

function fmtDate(value?: string | null): string {
  if (!value) return "-";
  return value.slice(0, 10);
}

function fmtTime(value?: number | null): string {
  if (!value) return "-";
  return new Intl.DateTimeFormat("zh-CN", {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hour12: false,
  }).format(new Date(value));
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

function PlatformDebugPanel({
  debug,
  platformLabel,
  contentLabel,
  onSales,
  onContent,
  salesBusy,
  contentBusy,
  canTriggerSales,
  canTriggerContent,
  salesMessage,
  contentMessage,
  runInBackground,
  onRunInBackgroundChange,
}: {
  debug?: PlatformMonitorDebugResponse;
  platformLabel: string;
  contentLabel: string;
  onSales: () => void;
  onContent: () => void;
  salesBusy: boolean;
  contentBusy: boolean;
  canTriggerSales: boolean;
  canTriggerContent: boolean;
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
  const notesLabel = !canTriggerContent
    ? `${contentLabel}未接入`
    : notes?.ready
    ? `${contentLabel}热度已接入`
    : notesPartial
      ? notes.contents_with_match_key > 0
        ? "等待热度采集"
        : "缺标题"
      : `等待${contentLabel}发布`;

  return (
    <div className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
      <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
        <div>
          <div className="text-sm font-semibold text-slate-900">{platformLabel}采集联调</div>
          <div className="mt-1 text-xs text-slate-500">
            页面只展示已落库的数据；这里用来判断采集、匹配、落库是哪一段没通
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <label className="flex h-8 items-center gap-2 text-xs text-slate-600">
            <Checkbox checked={runInBackground} onCheckedChange={(c) => onRunInBackgroundChange(!!c)} />
            后台执行
          </label>
          {canTriggerSales ? (
            <button
              type="button"
              onClick={onSales}
              disabled={salesBusy}
              className="inline-flex h-8 items-center gap-2 rounded-md border border-slate-200 px-3 text-sm text-slate-700 hover:bg-slate-50 disabled:opacity-60"
            >
              <RefreshCw className={cn("h-4 w-4", salesBusy && "animate-spin")} />
              同步销量
            </button>
          ) : null}
          {canTriggerContent ? (
            <button
              type="button"
              onClick={onContent}
              disabled={contentBusy}
              className="inline-flex h-8 items-center gap-2 rounded-md border border-slate-200 px-3 text-sm text-slate-700 hover:bg-slate-50 disabled:opacity-60"
            >
              <RefreshCw className={cn("h-4 w-4", contentBusy && "animate-spin")} />
              同步{contentLabel}热度
            </button>
          ) : null}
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
            <div className="text-sm font-medium text-slate-900">{contentLabel}热度</div>
            <span className={cn("rounded-full border px-2 py-0.5 text-xs", statusTone(!!notes?.ready, notesPartial))}>
              {notesLabel}
            </span>
          </div>
          {canTriggerContent ? (
            <>
              <div className="mt-3 grid grid-cols-3 gap-2 text-xs text-slate-500">
                <div>
                  <div>已发{contentLabel}</div>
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
            </>
          ) : (
            <div className="mt-3 rounded-md bg-white px-3 py-3 text-xs leading-5 text-slate-500">
              当前平台先接入商品和销量监控，{contentLabel}热度暂不触发采集。
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

function reconcileStatusClass(status: PlatformMonitorReconcileResponse["checks"][number]["status"]): string {
  if (status === "ok") return "border-emerald-200 bg-emerald-50 text-emerald-700";
  if (status === "warn") return "border-amber-200 bg-amber-50 text-amber-700";
  return "border-rose-200 bg-rose-50 text-rose-700";
}

function reconcileStatusText(status: PlatformMonitorReconcileResponse["checks"][number]["status"]): string {
  if (status === "ok") return "正常";
  if (status === "warn") return "需关注";
  return "阻断";
}

function PlatformReconcilePanel({
  data,
  platformLabel,
  contentLabel,
  hasContentMonitor,
}: {
  data?: PlatformMonitorReconcileResponse;
  platformLabel: string;
  contentLabel: string;
  hasContentMonitor: boolean;
}) {
  const checks = data?.checks ?? [];
  return (
    <div className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
      <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
        <div>
          <div className="text-sm font-semibold text-slate-900">{platformLabel}数据对账</div>
          <div className="mt-1 text-xs text-slate-500">
            {hasContentMonitor
              ? `检查店铺、上架、销量快照、发布记录和${contentLabel}热度是否能串成同一条业务链路`
              : "检查店铺、上架和销量快照是否能串成同一条业务链路"}
          </div>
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
    return def.state === "live" ? "真实数据" : "部分数据";
  }
  if (def.state === "live") return "待数据";
  if (def.state === "partial") return "部分接入";
  return "待接入";
}

function PlatformSectionGrid({
  definitions,
  cards,
  selectedCode,
  onSelect,
}: {
  definitions: PlatformMonitorPlatformDefinition[];
  cards: PlatformCard[];
  selectedCode: string;
  onSelect: (platform: string) => void;
}) {
  const cardMap = useMemo(() => new Map(cards.map((card) => [card.platform, card])), [cards]);
  return (
    <div className="rounded-lg border border-slate-200 bg-white p-3 shadow-sm">
      <div className="mb-3 flex items-center justify-between gap-3">
        <div className="text-sm font-semibold text-slate-900">已接入平台</div>
        <div className="text-xs text-slate-500">{fmtNumber(definitions.length)} 个入口</div>
      </div>
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-5">
      {definitions.map((item) => {
        const card = cardMap.get(item.code);
        const hasData = !!card && (card.listing_count > 0 || card.sales_7d > 0 || card.views > 0 || card.published_count > 0);
        const selectable = item.state !== "placeholder";
        const active = item.primary || hasData || selectable;
        const selected = selectedCode === item.code;
        const hasContentMonitor = item.capabilities.includes("content_monitor");
        return (
        <div
          role={selectable ? "button" : undefined}
          tabIndex={selectable ? 0 : -1}
          key={item.code}
          onClick={() => {
            if (selectable) onSelect(item.code);
          }}
          onKeyDown={(event) => {
            if (selectable && (event.key === "Enter" || event.key === " ")) {
              event.preventDefault();
              onSelect(item.code);
            }
          }}
          className={cn(
            "min-h-[112px] rounded-md border px-3 py-3 text-left transition-colors",
            selected
              ? "border-brand-400 bg-brand-50 ring-1 ring-brand-300"
              : active
                ? "border-brand-200 bg-brand-50 hover:border-brand-300"
                : "border-transparent bg-slate-50",
            selectable && !active && "hover:border-slate-200",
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
          <div className="mt-2 min-h-10 text-xs leading-5 text-slate-500">{item.summary}</div>
          {card ? (
            <div className="mt-2 grid grid-cols-3 gap-2 text-[11px] text-slate-500">
              <span>上架 {fmtNumber(card.listing_count)}</span>
              <span>销量 {fmtNumber(card.sales_7d)}</span>
              <span>{hasContentMonitor ? `浏览 ${fmtNumber(card.views)}` : `库存 ${fmtNumber(card.stock)}`}</span>
            </div>
          ) : null}
        </div>
        );
      })}
      </div>
    </div>
  );
}

function TrendPanel({
  points,
  platformLabel,
  contentLabel,
  hasContentMonitor,
}: {
  points: PlatformDailyPoint[];
  platformLabel: string;
  contentLabel: string;
  hasContentMonitor: boolean;
}) {
  const maxSales = Math.max(1, ...points.map((p) => p.sales_7d));
  const maxViews = Math.max(1, ...points.map((p) => p.views));
  return (
    <div className="rounded-lg border border-slate-200 bg-white p-4">
      <div className="mb-4 flex items-center justify-between gap-3">
        <div>
          <div className="text-sm font-semibold text-slate-900">{platformLabel}每日变化</div>
          <div className="mt-1 text-xs text-slate-500">
            {hasContentMonitor ? `销量快照、${contentLabel}浏览、互动与发布节奏` : "销量快照与商品承接节奏"}
          </div>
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
          {hasContentMonitor ? (
            <>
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
            </>
          ) : null}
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
  contentLabel,
  hasContentMonitor,
  showIgnored,
  onToggleShowIgnored,
  onIgnore,
  onRestore,
  busyProductId,
}: {
  rows: PlatformProductRow[];
  platformLabel: string;
  contentLabel: string;
  hasContentMonitor: boolean;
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
              <th className="px-3 py-2 text-right font-medium">{hasContentMonitor ? contentLabel : "库存"}</th>
              <th className="px-3 py-2 text-right font-medium">7日销量</th>
              <th className="px-3 py-2 text-right font-medium">30日销量</th>
              {hasContentMonitor ? <th className="px-3 py-2 text-right font-medium">浏览</th> : null}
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
                <td className="px-3 py-3 text-right text-slate-700">
                  {hasContentMonitor ? fmtNumber(row.content_count) : fmtNumber(row.stock)}
                </td>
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
                {hasContentMonitor ? <td className="px-3 py-3 text-right text-slate-700">{fmtNumber(row.views)}</td> : null}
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
                <td colSpan={hasContentMonitor ? 9 : 8} className="px-4 py-10 text-center text-sm text-slate-500">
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

function ContentTable({
  rows,
  platformLabel,
  contentLabel,
}: {
  rows: PlatformContentRow[];
  platformLabel: string;
  contentLabel: string;
}) {
  return (
    <div className="overflow-hidden rounded-lg border border-slate-200 bg-white">
      <div className="flex items-center justify-between border-b border-slate-200 px-4 py-3">
        <div>
          <div className="text-sm font-semibold text-slate-900">{platformLabel}{contentLabel}表现</div>
          <div className="mt-1 text-xs text-slate-500">按{contentLabel}看浏览、互动、收藏和发布状态</div>
        </div>
        <FileText className="h-4 w-4 text-slate-400" />
      </div>
      <div className="overflow-x-auto">
        <table className="w-full min-w-[780px] text-sm">
          <thead className="bg-slate-50 text-xs text-slate-500">
            <tr>
              <th className="px-4 py-2 text-left font-medium">{contentLabel}</th>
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
                  暂无{platformLabel}{contentLabel}监控数据
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function UnsupportedContentPanel({
  platformLabel,
  contentLabel,
}: {
  platformLabel: string;
  contentLabel: string;
}) {
  return (
    <div className="rounded-lg border border-slate-200 bg-white px-4 py-4">
      <div className="flex items-start justify-between gap-4">
        <div>
          <div className="text-sm font-semibold text-slate-900">{platformLabel}{contentLabel}监控未接入</div>
          <div className="mt-1 text-xs text-slate-500">
            当前平台保留商品上架、销量快照和下架判断；{contentLabel}浏览、互动、发布表现暂不展示。
          </div>
        </div>
        <FileText className="h-4 w-4 shrink-0 text-slate-400" />
      </div>
      <div className="mt-4 grid gap-3 xl:grid-cols-3">
        <div className="rounded-md bg-slate-50 px-3 py-3">
          <div className="text-xs text-slate-500">已启用</div>
          <div className="mt-1 text-sm font-medium text-slate-900">商品承接 / 销量同步</div>
        </div>
        <div className="rounded-md bg-slate-50 px-3 py-3">
          <div className="text-xs text-slate-500">暂不展示</div>
          <div className="mt-1 text-sm font-medium text-slate-900">{contentLabel}浏览 / 互动 / 收藏</div>
        </div>
        <div className="rounded-md bg-slate-50 px-3 py-3">
          <div className="text-xs text-slate-500">同步入口</div>
          <div className="mt-1 text-sm font-medium text-slate-900">使用上方平台详情面板</div>
        </div>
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
  const [selectedPlatform, setSelectedPlatform] = useState(PRIMARY_PLATFORM);
  const [showIgnored, setShowIgnored] = useState(false);
  const [busyProductId, setBusyProductId] = useState<number | undefined>();
  const [runInBackground, setRunInBackground] = useState(false);
  const [lastManualRefreshAt, setLastManualRefreshAt] = useState<number | undefined>();
  const activeParams = useMemo(
    () => ({ platform: selectedPlatform, days, limit: 50, include_ignored: showIgnored }),
    [days, selectedPlatform, showIgnored],
  );

  const allOverview = usePlatformOverview({ days });
  const activeOverview = usePlatformOverview({ platform: selectedPlatform, days });
  const platformDefinitions = usePlatformMonitorPlatforms();
  const platformItems = useMemo(
    () => getVisiblePlatformSections(platformDefinitions.data?.items ?? FALLBACK_PLATFORM_SECTIONS),
    [platformDefinitions.data?.items],
  );
  const platformLabelMap = useMemo(
    () => new Map(platformItems.map((item) => [item.code, item.label])),
    [platformItems],
  );
  const activeDefinition = platformItems.find((item) => item.code === selectedPlatform);
  const activePlatformLabel = activeDefinition?.label || platformLabelMap.get(selectedPlatform) || selectedPlatform;
  const activeContentLabel = contentLabelForPlatform(selectedPlatform);
  const activeCapabilities = activeDefinition?.capabilities ?? [];
  const activeIsConnected = activeDefinition?.state !== "placeholder";
  const activeCanTriggerSales = activeIsConnected && activeCapabilities.includes("sales_monitor");
  const activeCanTriggerContent = activeIsConnected && activeCapabilities.includes("content_monitor");
  const showXhsMetricTable = selectedPlatform === "xhs" && activeCanTriggerContent;
  const products = usePlatformProducts(activeParams);
  const contents = usePlatformContents({ ...activeParams, enabled: activeCanTriggerContent });
  const noteMetrics = useXhsNoteMetrics({ limit: 50, matched_only: true, enabled: showXhsMetricTable });
  const debug = usePlatformMonitorDebug(selectedPlatform);
  const reconcile = usePlatformMonitorReconcile(selectedPlatform);
  const triggerActiveSales = useTriggerPlatformSalesSnapshot();
  const triggerContent = useTriggerPlatformContentSnapshot();
  const ignoreSalesListing = useIgnorePlatformSalesListing();
  const restoreSalesListing = useRestorePlatformSalesListing();

  const activeTotals = activeOverview.data?.totals;
  const activeDaily = activeOverview.data?.daily ?? [];
  const latestActiveDaily = activeDaily[activeDaily.length - 1];
  const isFetching =
    allOverview.isFetching ||
    activeOverview.isFetching ||
    platformDefinitions.isFetching ||
    products.isFetching ||
    (activeCanTriggerContent && contents.isFetching) ||
    (showXhsMetricTable && noteMetrics.isFetching) ||
    debug.isFetching ||
    reconcile.isFetching;
  const lastDataUpdatedAt = Math.max(
    allOverview.dataUpdatedAt || 0,
    activeOverview.dataUpdatedAt || 0,
    platformDefinitions.dataUpdatedAt || 0,
    products.dataUpdatedAt || 0,
    activeCanTriggerContent ? contents.dataUpdatedAt || 0 : 0,
    showXhsMetricTable ? noteMetrics.dataUpdatedAt || 0 : 0,
    debug.dataUpdatedAt || 0,
    reconcile.dataUpdatedAt || 0,
  );
  const refreshStatusText = isFetching
    ? "数据刷新中"
    : `最后刷新 ${fmtTime(lastManualRefreshAt || lastDataUpdatedAt)}`;
  const hasError =
    allOverview.isError ||
    activeOverview.isError ||
    platformDefinitions.isError ||
    products.isError ||
    (activeCanTriggerContent && contents.isError) ||
    (showXhsMetricTable && noteMetrics.isError) ||
    debug.isError ||
    reconcile.isError;
  const allPlatformCount = platformItems.length;
  const placeholderItems = useMemo(
    () => platformItems.filter((item) => item.state === "placeholder"),
    [platformItems],
  );
  const salesTriggerResult = triggerActiveSales.data?.result;
  const contentTriggerResult = triggerContent.data?.result;
  const salesMessage = triggerActiveSales.isError
    ? "销量采集触发失败，请看后端日志或 Agent 状态"
    : salesSnapshotMessage(salesTriggerResult, activePlatformLabel, selectedPlatform);
  const unsupportedNotes = contentTriggerResult?.unsupported?.length ?? 0;
  const contentErrors = contentTriggerResult?.errors ?? [];
  const contentMessage = triggerContent.isError
    ? `${activeContentLabel}热度采集触发失败，请看后端日志或 Agent 状态`
    : contentTriggerResult
      ? contentTriggerResult.ok === false
        ? `${activeContentLabel}热度采集未成功：${
            contentErrors
              .map((item) => String(item.error || item.message || item.source || "unknown"))
              .filter(Boolean)
              .join("；") || "请看 Agent 在线、登录态和 content_monitor 日志"
          }`
        : unsupportedNotes > 0
          ? `${activeContentLabel}热度 RPC 暂未接入：${unsupportedNotes} 个平台 unsupported`
          : `${activeContentLabel}热度采集返回：抓取 ${fmtNumber(contentTriggerResult.count ?? 0)} 条，匹配 ${fmtNumber(contentTriggerResult.matched_count ?? contentTriggerResult.snapshots_count ?? 0)} 条，写入 ${fmtNumber(contentTriggerResult.total_snapshots)} 条快照`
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

  async function handleRefresh() {
    const jobs: Array<Promise<unknown>> = [
      allOverview.refetch(),
      activeOverview.refetch(),
      platformDefinitions.refetch(),
      products.refetch(),
      debug.refetch(),
      reconcile.refetch(),
    ];
    if (activeCanTriggerContent) jobs.push(contents.refetch());
    if (showXhsMetricTable) jobs.push(noteMetrics.refetch());
    await Promise.allSettled(jobs);
    setLastManualRefreshAt(Date.now());
    toast.success(`${activePlatformLabel}数据已刷新`);
  }

  return (
    <div className="space-y-5 bg-slate-50/60 p-4 sm:p-6">
      <div className="rounded-lg border border-slate-200 bg-white px-4 py-4 shadow-sm">
        <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
        <div>
          <h1 className="text-xl font-semibold text-slate-900">平台经营监控</h1>
          <div className="mt-1 text-sm text-slate-500">
            已接入 {fmtNumber(allPlatformCount)} 个平台 · 当前查看 {activePlatformLabel} · 最近 {days} 天
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <div className="min-w-[132px] text-right text-xs text-slate-500">{refreshStatusText}</div>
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
            onClick={handleRefresh}
            disabled={isFetching}
            className="inline-flex h-9 items-center gap-2 rounded-md border border-slate-200 bg-white px-3 text-sm text-slate-700 hover:bg-slate-50 disabled:opacity-60"
          >
            <RefreshCw className={cn("h-4 w-4", isFetching && "animate-spin")} />
            {isFetching ? "刷新中" : "刷新"}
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
        selectedCode={selectedPlatform}
        onSelect={setSelectedPlatform}
      />

      <PlatformDebugPanel
        debug={debug.data}
        platformLabel={activePlatformLabel}
        contentLabel={activeContentLabel}
        onSales={() =>
          triggerActiveSales.mutate({
            platform: selectedPlatform,
            browserMode: runInBackground ? "hidden" : "foreground",
          })
        }
        onContent={() =>
          triggerContent.mutate({
            platform: selectedPlatform,
            browserMode: runInBackground ? "hidden" : "foreground",
          })
        }
        salesBusy={triggerActiveSales.isPending}
        contentBusy={triggerContent.isPending}
        canTriggerSales={activeCanTriggerSales}
        canTriggerContent={activeCanTriggerContent}
        salesMessage={salesMessage}
        contentMessage={contentMessage}
        runInBackground={runInBackground}
        onRunInBackgroundChange={setRunInBackground}
      />

      <PlatformReconcilePanel
        data={reconcile.data}
        platformLabel={activePlatformLabel}
        contentLabel={activeContentLabel}
        hasContentMonitor={activeCanTriggerContent}
      />

      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-5">
        <MetricCard
          icon={ShoppingBag}
          label={`${activePlatformLabel}7日销量`}
          value={fmtNumber(activeTotals?.sales_7d)}
          sub={`30日销量 ${fmtNumber(activeTotals?.sales_30d)}`}
        />
        <MetricCard
          icon={TrendingUp}
          label="销量变化"
          value={`${(activeTotals?.sales_delta_7d ?? 0) > 0 ? "+" : ""}${fmtNumber(activeTotals?.sales_delta_7d)}`}
          sub="对比窗口内首个快照"
        />
        {activeCanTriggerContent ? (
          <>
            <MetricCard
              icon={Eye}
              label={`${activeContentLabel}浏览`}
              value={fmtNumber(activeTotals?.views)}
              sub={`互动 ${fmtNumber(activeTotals?.interactions)}`}
            />
            <MetricCard
              icon={FileText}
              label={`已发布${activeContentLabel}`}
              value={fmtNumber(activeTotals?.published_count)}
              sub={`上架商品 ${fmtNumber(activeTotals?.listing_count)}`}
            />
          </>
        ) : (
          <>
            <MetricCard
              icon={Boxes}
              label="上架商品"
              value={fmtNumber(activeTotals?.listing_count)}
              sub="当前平台有效承接商品"
            />
            <MetricCard
              icon={Store}
              label="快照库存"
              value={fmtNumber(latestActiveDaily?.stock)}
              sub="来自最新销量快照"
            />
          </>
        )}
        <MetricCard
          icon={Activity}
          label="平台入口"
          value={fmtNumber(allPlatformCount)}
          sub={`${activePlatformLabel}为当前详细监控平台`}
        />
      </div>

      <div className="grid gap-5 xl:grid-cols-[minmax(0,1.35fr)_minmax(320px,0.65fr)]">
        <TrendPanel
          points={activeDaily}
          platformLabel={activePlatformLabel}
          contentLabel={activeContentLabel}
          hasContentMonitor={activeCanTriggerContent}
        />
        <div className="rounded-lg border border-slate-200 bg-white p-4">
          <div className="flex items-center justify-between gap-3">
            <div>
              <div className="text-sm font-semibold text-slate-900">{activePlatformLabel}闭环检查</div>
              <div className="mt-1 text-xs text-slate-500">
                {activeCanTriggerContent ? `商品、${activeContentLabel}、热度、销量同屏对齐` : "商品、库存、销量同屏对齐"}
              </div>
            </div>
            <Link2 className="h-4 w-4 text-slate-400" />
          </div>
          <div className="mt-4 space-y-3">
            {activeCanTriggerContent ? (
              <>
                <div className="rounded-md bg-slate-50 px-3 py-3">
                  <div className="text-xs text-slate-500">内容生产</div>
                  <div className="mt-1 text-sm font-medium text-slate-900">{fmtNumber(activeTotals?.published_count)} 条{activeContentLabel}</div>
                </div>
                <div className="rounded-md bg-slate-50 px-3 py-3">
                  <div className="text-xs text-slate-500">内容反馈</div>
                  <div className="mt-1 text-sm font-medium text-slate-900">{fmtNumber(activeTotals?.views)} 浏览 / {fmtNumber(activeTotals?.interactions)} 互动</div>
                </div>
              </>
            ) : (
              <div className="rounded-md bg-slate-50 px-3 py-3">
                <div className="text-xs text-slate-500">库存快照</div>
                <div className="mt-1 text-sm font-medium text-slate-900">{fmtNumber(latestActiveDaily?.stock)} 件 / 最新快照</div>
              </div>
            )}
            <div className="rounded-md bg-slate-50 px-3 py-3">
              <div className="text-xs text-slate-500">商品承接</div>
              <div className="mt-1 text-sm font-medium text-slate-900">{fmtNumber(activeTotals?.listing_count)} 个上架商品</div>
            </div>
            <div className="rounded-md bg-slate-50 px-3 py-3">
              <div className="text-xs text-slate-500">销售结果</div>
              <div className="mt-1 text-sm font-medium text-slate-900">{fmtNumber(activeTotals?.sales_7d)} 单 / 7日</div>
            </div>
          </div>
        </div>
      </div>

      <ProductTable
        rows={products.data?.items ?? []}
        platformLabel={activePlatformLabel}
        contentLabel={activeContentLabel}
        hasContentMonitor={activeCanTriggerContent}
        showIgnored={showIgnored}
        onToggleShowIgnored={() => setShowIgnored((value) => !value)}
        onIgnore={handleIgnoreProduct}
        onRestore={handleRestoreProduct}
        busyProductId={busyProductId}
      />
      {activeCanTriggerContent ? (
        <ContentTable
          rows={contents.data?.items ?? []}
          platformLabel={activePlatformLabel}
          contentLabel={activeContentLabel}
        />
      ) : (
        <UnsupportedContentPanel platformLabel={activePlatformLabel} contentLabel={activeContentLabel} />
      )}
      {showXhsMetricTable ? <XhsNoteMetricTable rows={noteMetrics.data?.items ?? []} /> : null}

      {placeholderItems.length > 0 ? (
        <div className="rounded-lg border border-slate-200 bg-white p-4">
          <div className="flex items-center gap-2 text-sm font-semibold text-slate-900">
            <BarChart3 className="h-4 w-4 text-slate-400" />
            后续平台静态区
          </div>
          <div className="mt-3 grid gap-3 md:grid-cols-2 xl:grid-cols-4">
            {placeholderItems.map((item) => (
              <div key={item.code} className="rounded-md border border-dashed border-slate-200 px-3 py-3">
                <div className="text-sm font-medium text-slate-800">{item.label}</div>
                <div className="mt-1 text-xs text-slate-500">{item.summary}</div>
                <div className="mt-3 rounded-full bg-slate-100 px-2 py-1 text-center text-xs text-slate-500">待接入详细看板</div>
              </div>
            ))}
          </div>
        </div>
      ) : null}
    </div>
  );
}
