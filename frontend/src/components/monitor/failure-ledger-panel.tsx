"use client";

import { useMemo, useState } from "react";
import {
  AlertTriangle,
  Bell,
  CheckCircle2,
  ChevronDown,
  RefreshCw,
  RotateCcw,
  Wrench,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { EmptyState, ErrorState } from "@/components/jvlang/state-views";
import { useFailures } from "@/hooks/use-monitor";
import type { FailureLedgerQuery, TaskFailure } from "@/lib/types";
import { cn } from "@/lib/utils";

const ALL = "all";
const DEFAULT_PAGE_SIZE = 50;

const PLATFORM_OPTIONS = [
  { value: ALL, label: "全部平台" },
  { value: "doudian", label: "抖店" },
  { value: "xhs", label: "小红书" },
  { value: "qianniu", label: "千牛" },
  { value: "pinduoduo", label: "拼多多" },
  { value: "shipinhao", label: "视频号" },
  { value: "taobao", label: "淘宝/天猫" },
  { value: "weixin", label: "微信" },
];

const STATUS_OPTIONS = [
  { value: ALL, label: "全部状态" },
  { value: "failed", label: "待处理" },
  { value: "fixed", label: "已修复" },
];

const CATEGORY_OPTIONS = [
  { value: ALL, label: "全部原因" },
  { value: "agent_offline", label: "Agent 离线" },
  { value: "login_state", label: "登录态" },
  { value: "unknown_field", label: "未知字段" },
  { value: "sku_fill", label: "规格填写" },
  { value: "submit_blocked", label: "提交受阻" },
  { value: "image_upload", label: "图片上传" },
  { value: "content_publish", label: "内容发布" },
  { value: "monitor_match", label: "监控匹配" },
  { value: "unknown", label: "未归类" },
];

const PLATFORM_LABELS = new Map(PLATFORM_OPTIONS.map((item) => [item.value, item.label]));
const STATUS_LABELS = new Map(STATUS_OPTIONS.map((item) => [item.value, item.label]));
const CATEGORY_LABELS = new Map(CATEGORY_OPTIONS.map((item) => [item.value, item.label]));

function selectValue(value: string): string {
  return value === ALL ? "" : value;
}

function categoryTone(category: string): "danger" | "warning" | "info" | "muted" {
  if (category === "agent_offline" || category === "login_state") return "danger";
  if (category === "unknown_field" || category === "submit_blocked") return "warning";
  if (category === "content_publish" || category === "monitor_match") return "info";
  return "muted";
}

function retryLabel(row: TaskFailure): string {
  if (row.retry_result === "success") return "重试成功";
  if (row.retry_result === "failed") return `重试失败 ${row.retry_count} 次`;
  if (row.retry_count > 0) return `已重试 ${row.retry_count} 次`;
  return "未重试";
}

function nextActionLabel(value: string): string {
  if (value === "manual_recover") return "人工恢复";
  if (value === "fix_rpc") return "修 RPC";
  if (value === "check_material") return "查素材";
  if (value === "check_data") return "查数据";
  if (value === "retry") return "重试";
  return value || "-";
}

function formatTime(value: string | null): string {
  if (!value) return "-";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return new Intl.DateTimeFormat("zh-CN", {
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  }).format(date);
}

function platformLabel(platform: string): string {
  return PLATFORM_LABELS.get(platform) || platform || "-";
}

function categoryLabel(category: string): string {
  return CATEGORY_LABELS.get(category) || category || "未归类";
}

function statusLabel(status: string): string {
  return STATUS_LABELS.get(status) || status || "-";
}

function SummaryItem({
  label,
  value,
  sub,
  tone = "default",
}: {
  label: string;
  value: number;
  sub: string;
  tone?: "default" | "danger";
}) {
  return (
    <div className="rounded-md border border-slate-200 bg-slate-50/70 px-3 py-3">
      <div className="text-xs text-slate-500">{label}</div>
      <div className={cn("mt-1 text-xl font-semibold", tone === "danger" ? "text-danger" : "text-slate-900")}>
        {value}
      </div>
      <div className="mt-1 text-[11px] text-slate-500">{sub}</div>
    </div>
  );
}

function FilterSelect({
  label,
  value,
  options,
  onChange,
}: {
  label: string;
  value: string;
  options: Array<{ value: string; label: string }>;
  onChange: (value: string) => void;
}) {
  return (
    <label className="relative w-full sm:w-[140px]">
      <span className="sr-only">{label}</span>
      <select
        aria-label={label}
        value={value}
        onChange={(event) => onChange(event.target.value)}
        className="h-8 w-full appearance-none rounded-md border border-input bg-card px-3 py-1 pr-8 text-sm text-slate-700 shadow-none focus:border-ring focus:outline-none focus:ring-2 focus:ring-ring disabled:cursor-not-allowed disabled:opacity-50"
      >
        {options.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </select>
      <ChevronDown className="pointer-events-none absolute right-2.5 top-2 h-4 w-4 text-slate-400" />
    </label>
  );
}

function FailureRow({ row }: { row: TaskFailure }) {
  return (
    <TableRow>
      <TableCell className="w-24 text-xs text-slate-500">{formatTime(row.created_at)}</TableCell>
      <TableCell className="w-36">
        <div className="text-xs font-medium text-slate-800">{platformLabel(row.platform)}</div>
        <div className="mt-1 max-w-[140px] truncate text-[11px] text-slate-500">
          {row.shop_account_name || (row.shop_account_id ? `账号 #${row.shop_account_id}` : "-")}
        </div>
      </TableCell>
      <TableCell className="min-w-[220px]">
        <div className="text-xs font-medium text-slate-800">
          {row.product_title || (row.product_id ? `商品 #${row.product_id}` : "批量任务")}
        </div>
        <div className="mt-1 text-[11px] text-slate-500">
          {row.task_type || "任务"} {row.task_id ? `#${row.task_id}` : ""}
        </div>
      </TableCell>
      <TableCell className="min-w-[260px]">
        <div className="flex flex-wrap items-center gap-1.5">
          <Badge tone={categoryTone(row.failure_category)}>{categoryLabel(row.failure_category)}</Badge>
          {row.high_value ? <Badge tone="danger">高价值</Badge> : null}
        </div>
        <div className="mt-2 max-w-[360px] break-words text-xs leading-5 text-slate-600">
          {row.failure_detail || "-"}
        </div>
      </TableCell>
      <TableCell className="w-40">
        <div className="flex items-center gap-1.5 text-xs text-slate-700">
          {row.next_action === "fix_rpc" ? (
            <Wrench className="h-3.5 w-3.5 text-warning" />
          ) : (
            <RotateCcw className="h-3.5 w-3.5 text-slate-400" />
          )}
          {nextActionLabel(row.next_action)}
        </div>
        <div className="mt-1 text-[11px] text-slate-500">{retryLabel(row)}</div>
      </TableCell>
      <TableCell className="w-24">
        <Badge tone={row.status === "fixed" ? "success" : "warning"}>{statusLabel(row.status)}</Badge>
        <div className="mt-2 flex items-center gap-1 text-[11px] text-slate-500">
          {row.notified ? (
            <>
              <Bell className="h-3.5 w-3.5 text-success" />
              已通知
            </>
          ) : row.high_value ? (
            <>
              <AlertTriangle className="h-3.5 w-3.5 text-danger" />
              未通知
            </>
          ) : (
            <>
              <CheckCircle2 className="h-3.5 w-3.5 text-slate-400" />
              普通
            </>
          )}
        </div>
      </TableCell>
    </TableRow>
  );
}

export function FailureLedgerPanel() {
  const [status, setStatus] = useState("failed");
  const [platform, setPlatform] = useState(ALL);
  const [category, setCategory] = useState(ALL);
  const params = useMemo<FailureLedgerQuery>(
    () => ({
      page: 1,
      page_size: DEFAULT_PAGE_SIZE,
      status: selectValue(status),
      platform: selectValue(platform),
      failure_category: selectValue(category),
    }),
    [category, platform, status],
  );
  const failures = useFailures(params);
  const rows = failures.data?.items ?? [];
  const highValueCount = rows.filter((row) => row.high_value).length;
  const notifiedCount = rows.filter((row) => row.notified).length;
  const fixRpcCount = rows.filter((row) => row.next_action === "fix_rpc").length;

  return (
    <Card data-testid="failure-ledger-panel">
      <CardHeader className="gap-3 sm:flex-row sm:items-center sm:justify-between">
        <CardTitle className="flex items-center gap-2 text-sm">
          <AlertTriangle className="h-4 w-4 text-warning" />
          失败台账
          <span className="text-xs font-normal text-slate-400">({failures.data?.total ?? 0})</span>
        </CardTitle>
        <div className="flex flex-wrap items-center gap-2">
          <FilterSelect label="状态筛选" value={status} options={STATUS_OPTIONS} onChange={setStatus} />
          <FilterSelect label="平台筛选" value={platform} options={PLATFORM_OPTIONS} onChange={setPlatform} />
          <FilterSelect label="原因筛选" value={category} options={CATEGORY_OPTIONS} onChange={setCategory} />
          <Button
            type="button"
            size="sm"
            variant="outline"
            onClick={() => failures.refetch()}
            disabled={failures.isFetching}
          >
            <RefreshCw className={cn("h-3.5 w-3.5", failures.isFetching && "animate-spin")} />
            刷新
          </Button>
        </div>
      </CardHeader>
      <CardContent className="space-y-4">
        <div className="grid gap-3 sm:grid-cols-3">
          <SummaryItem label="高价值告警" value={highValueCount} sub="Agent 离线、登录态等立即处理" tone="danger" />
          <SummaryItem label="飞书通知" value={notifiedCount} sub="当前页已触达负责人" />
          <SummaryItem label="待修 RPC" value={fixRpcCount} sub="未知字段、提交受阻、规格填写" />
        </div>

        {failures.isLoading ? (
          <div className="space-y-2">
            <Skeleton className="h-9" />
            <Skeleton className="h-9" />
            <Skeleton className="h-9" />
          </div>
        ) : failures.isError ? (
          <ErrorState title="失败台账加载失败" error={failures.error} className="min-h-24" />
        ) : rows.length === 0 ? (
          <EmptyState
            title="暂无失败记录"
            description="当前筛选下没有待处理失败。上线内测时这里应该每天清零复盘。"
            className="min-h-28"
          />
        ) : (
          <Table className="min-w-[980px]">
            <TableHeader>
              <TableRow>
                <TableHead>时间</TableHead>
                <TableHead>平台/账号</TableHead>
                <TableHead>商品/任务</TableHead>
                <TableHead>失败原因</TableHead>
                <TableHead>下一步</TableHead>
                <TableHead>状态</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {rows.map((row) => (
                <FailureRow key={row.id} row={row} />
              ))}
            </TableBody>
          </Table>
        )}
      </CardContent>
    </Card>
  );
}
