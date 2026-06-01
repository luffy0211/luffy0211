"use client";

import { Fragment, useMemo, useState } from "react";
import type { ReactNode } from "react";
import Link from "next/link";
import { ChevronDown, ChevronRight, Copy, Check, ExternalLink } from "lucide-react";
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
import { Skeleton } from "@/components/ui/skeleton";
import { Progress } from "@/components/ui/progress";
import { Badge } from "@/components/ui/badge";
import { TaskStatusBadge, TaskTypeBadge, getTaskProgress } from "./task-status-badge";
import { ConfirmDialog } from "@/components/shared/confirm-dialog";
import { formatDateTime } from "@/lib/format";
import { useBatchDeleteTasks, useCancelTask } from "@/hooks/use-tasks";
import { toast } from "@/lib/toast";
import { cn } from "@/lib/utils";
import type { Task } from "@/lib/types";

interface Props {
  tasks: Task[];
  isLoading: boolean;
  total: number;
  page: number;
  pageSize: number;
  onPageChange: (p: number) => void;
}

type JsonRecord = Record<string, unknown>;

interface FailureHint {
  title: string;
  description: string;
  actionHref?: string;
  actionLabel?: string;
}

function parseJsonRecord(json: string): JsonRecord {
  try {
    const parsed = JSON.parse(json || "{}");
    return parsed && typeof parsed === "object" && !Array.isArray(parsed)
      ? (parsed as JsonRecord)
      : {};
  } catch {
    return {};
  }
}

function asText(value: unknown): string {
  if (typeof value === "string") return value;
  if (typeof value === "number") return String(value);
  return "";
}

function browserMode(taskType: string, config: JsonRecord): "foreground" | "hidden" {
  if (config.browser_mode === "foreground") return "foreground";
  if (config.browser_mode === "hidden") return "hidden";
  return taskType === "upload" ? "foreground" : "hidden";
}

function accountLabel(config: JsonRecord): string {
  const directName = asText(config.account_name);
  if (directName) return directName;

  const directId = asText(config.account_id);
  if (directId) return `#${directId}`;

  if (config.account_ids && typeof config.account_ids === "object" && !Array.isArray(config.account_ids)) {
    const entries = Object.entries(config.account_ids as Record<string, unknown>);
    if (entries.length > 0) {
      return entries
        .map(([platform, id]) => `${platform} #${asText(id) || "-"}`)
        .join(" / ");
    }
  }

  return "自动分配";
}

function scheduleLabel(task: Task): string {
  if (task.schedule_type === "once" && task.scheduled_at) {
    return `定时 ${formatDateTime(task.scheduled_at)}`;
  }
  if (task.schedule_type === "cron" && task.cron_expr) return `周期 ${task.cron_expr}`;
  return "立即执行";
}

function formatDuration(ms: number): string {
  const totalSeconds = Math.max(0, Math.floor(ms / 1000));
  const hours = Math.floor(totalSeconds / 3600);
  const minutes = Math.floor((totalSeconds % 3600) / 60);
  const seconds = totalSeconds % 60;

  if (hours > 0) return `${hours}h ${minutes}m`;
  if (minutes > 0) return `${minutes}m ${seconds}s`;
  return `${seconds}s`;
}

function taskRuntime(task: Task): string {
  const start = task.started_at || (task.status === "pending" ? "" : task.created_at);
  if (!start) return "-";

  const startTime = new Date(start).getTime();
  if (!Number.isFinite(startTime)) return "-";

  if (!task.finished_at) return "运行中";

  const end = new Date(task.finished_at).getTime();
  if (!Number.isFinite(end)) return "-";

  return formatDuration(end - startTime);
}

function errorSummary(task: Task, result: JsonRecord): string {
  const resultError = asText(result.error);
  const itemError = task.items?.find((item) => item.error_msg)?.error_msg || "";
  return resultError || itemError || "";
}

function taskFailed(task: Task, result: JsonRecord): boolean {
  return task.status === "failed" || result.ok === false || Boolean(errorSummary(task, result));
}

function taskFailureHint(task: Task, result: JsonRecord): FailureHint | null {
  if (!taskFailed(task, result)) return null;

  const error = errorSummary(task, result);
  const normalized = error.toLowerCase();

  if (
    normalized.includes("本地代理未连接") ||
    normalized.includes("agent") && (normalized.includes("offline") || normalized.includes("未连接"))
  ) {
    return {
      title: "Agent 未在线",
      description: "任务没有拿到本机 Agent，请先确认当前电脑的 Agent 已连接，再重新执行任务。",
      actionHref: "/jvlang/platforms",
      actionLabel: "查看 Agent",
    };
  }

  if (
    normalized.includes("登录态") ||
    normalized.includes("未登录") ||
    normalized.includes("重新登录") ||
    normalized.includes("login required") ||
    normalized.includes("login page") ||
    normalized.includes("passport") ||
    normalized.includes("扫码") ||
    normalized.includes("订单管理")
  ) {
    return {
      title: "店铺登录态可能已失效",
      description: "请到账号管理重新登录这个店铺，登录完成后再重新创建任务。",
      actionHref: "/jvlang/accounts",
      actionLabel: "去重新登录",
    };
  }

  if (
    normalized.includes("target page") ||
    normalized.includes("browser has been closed") ||
    normalized.includes("context or browser has been closed")
  ) {
    return {
      title: "浏览器被关闭或会话中断",
      description: "请重新执行任务；如果连续出现，先到账号管理重新登录对应店铺。",
      actionHref: "/jvlang/accounts",
      actionLabel: "检查登录态",
    };
  }

  return null;
}

function ExecutionModeBadge({ mode }: { mode: "foreground" | "hidden" }) {
  if (mode === "foreground") {
    return <Badge tone="warning">前台监控</Badge>;
  }
  return <Badge tone="muted">后台执行</Badge>;
}

export function TaskTable({
  tasks,
  isLoading,
  total,
  page,
  pageSize,
  onPageChange,
}: Props) {
  const [expanded, setExpanded] = useState<Set<number>>(new Set());
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [confirmDelete, setConfirmDelete] = useState(false);

  const cancel = useCancelTask();
  const batchDelete = useBatchDeleteTasks();

  const totalPages = Math.max(1, Math.ceil(total / pageSize));
  function toggleExpand(id: number) {
    setExpanded((p) => {
      const n = new Set(p);
      if (n.has(id)) n.delete(id);
      else n.add(id);
      return n;
    });
  }

  function toggleSelect(id: number) {
    setSelected((p) => {
      const n = new Set(p);
      if (n.has(id)) n.delete(id);
      else n.add(id);
      return n;
    });
  }

  async function handleCancel(id: number) {
    try {
      await cancel.mutateAsync(id);
      toast.success("已取消");
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "取消失败");
    }
  }

  async function handleConfirmDelete() {
    try {
      await batchDelete.mutateAsync(Array.from(selected));
      toast.success(`已删除 ${selected.size} 个任务`);
      setSelected(new Set());
      setConfirmDelete(false);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "删除失败");
    }
  }

  return (
    <div className="space-y-3">
      {selected.size > 0 && (
        <div className="flex items-center gap-3 px-3 py-2 rounded-md bg-brand-50 border border-brand-100">
          <span className="text-xs font-medium text-brand-700">
            已选 {selected.size} 个任务
          </span>
          <Button
            size="sm"
            variant="destructive"
            onClick={() => setConfirmDelete(true)}
          >
            批量删除
          </Button>
          <Button size="sm" variant="ghost" onClick={() => setSelected(new Set())}>
            取消
          </Button>
        </div>
      )}

      <div className="rounded-lg border border-border bg-card overflow-hidden">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead className="w-10" />
              <TableHead className="w-10" />
              <TableHead className="w-16">ID</TableHead>
              <TableHead className="w-24">类型</TableHead>
              <TableHead className="w-28">执行模式</TableHead>
              <TableHead className="w-36">账号</TableHead>
              <TableHead>进度</TableHead>
              <TableHead className="w-24">状态</TableHead>
              <TableHead className="w-28">耗时</TableHead>
              <TableHead className="w-44">创建时间</TableHead>
              <TableHead className="w-32">操作</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {isLoading && tasks.length === 0
              ? Array.from({ length: 5 }).map((_, i) => (
                  <TableRow key={i}>
                    <TableCell colSpan={11}>
                      <Skeleton className="h-9" />
                    </TableCell>
                  </TableRow>
                ))
              : tasks.map((t) => {
                  const isExpanded = expanded.has(t.id);
                  const config = parseJsonRecord(t.config_json);
                  const result = parseJsonRecord(t.result_json);
                  const mode = browserMode(t.type, config);
                  const progress = getTaskProgress(t);
                  const total = t.items?.length ?? 0;
                  const done = (t.items ?? []).filter((i) =>
                    ["completed", "done", "failed", "cancelled"].includes(i.status),
                  ).length;
                  const canCancel = ["pending", "running"].includes(t.status);
                  const expandable = true;
                  return (
                    <Fragment key={t.id}>
                      <TableRow
                        data-state={selected.has(t.id) ? "selected" : undefined}
                      >
                        <TableCell>
                          <Checkbox
                            checked={selected.has(t.id)}
                            onCheckedChange={() => toggleSelect(t.id)}
                          />
                        </TableCell>
                        <TableCell>
                          <button
                            onClick={() => toggleExpand(t.id)}
                            className="text-slate-400 hover:text-slate-700"
                            disabled={!expandable}
                          >
                            {isExpanded ? (
                              <ChevronDown className="h-4 w-4" />
                            ) : (
                              <ChevronRight className="h-4 w-4" />
                            )}
                          </button>
                        </TableCell>
                        <TableCell className="font-mono text-xs text-slate-500">
                          #{t.id}
                        </TableCell>
                        <TableCell>
                          <TaskTypeBadge type={t.type} />
                        </TableCell>
                        <TableCell>
                          <ExecutionModeBadge mode={mode} />
                        </TableCell>
                        <TableCell className="max-w-[160px] truncate text-xs text-slate-600">
                          {accountLabel(config)}
                        </TableCell>
                        <TableCell>
                          {total > 0 ? (
                            <div className="flex items-center gap-2">
                              <Progress value={progress} className="w-32" />
                              <span className="text-xs text-slate-500 tabular-nums">
                                {done}/{total}
                              </span>
                            </div>
                          ) : (
                            <TaskSummary task={t} />
                          )}
                        </TableCell>
                        <TableCell>
                          <TaskStatusBadge status={t.status} />
                        </TableCell>
                        <TableCell className="text-xs text-slate-500 tabular-nums">
                          {taskRuntime(t)}
                        </TableCell>
                        <TableCell className="text-xs text-slate-500">
                          {formatDateTime(t.created_at)}
                        </TableCell>
                        <TableCell>
                          <div className="flex items-center gap-1">
                            {canCancel && (
                              <Button
                                size="sm"
                                variant="outline"
                                onClick={() => handleCancel(t.id)}
                                disabled={cancel.isPending}
                              >
                                取消
                              </Button>
                            )}
                          </div>
                        </TableCell>
                      </TableRow>
                      {isExpanded && (
                        <TaskMetaRow
                          task={t}
                          config={config}
                          result={result}
                          runtime={taskRuntime(t)}
                        />
                      )}
                      {isExpanded && total > 0 && (
                        <TableRow className="bg-secondary/30 hover:bg-secondary/30">
                          <TableCell colSpan={11} className="py-2">
                            <ul className="space-y-1 max-h-48 overflow-auto">
                              {t.items.map((it) => (
                                <li
                                  key={it.id}
                                  className="flex items-center gap-2 text-xs"
                                >
                                  <span className="text-slate-400 w-16 shrink-0">
                                    {it.platform || "—"}
                                  </span>
                                  <TaskStatusBadge status={it.status} />
                                  <span
                                    className={cn(
                                      "truncate flex-1",
                                      it.error_msg ? "text-danger" : "text-slate-700",
                                    )}
                                  >
                                    {it.error_msg || it.url}
                                  </span>
                                </li>
                              ))}
                            </ul>
                          </TableCell>
                        </TableRow>
                      )}
                      {isExpanded && t.type === "tracking-export" && (
                        <TrackingResultRow resultJson={t.result_json} />
                      )}
                      {isExpanded && t.type === "after-sale-query" && (
                        <AfterSaleResultRow resultJson={t.result_json} />
                      )}
                    </Fragment>
                  );
                })}
            {!isLoading && tasks.length === 0 && (
              <TableRow>
                <TableCell colSpan={11} className="h-24 text-center text-xs text-muted-foreground">
                  暂无任务
                </TableCell>
              </TableRow>
            )}
          </TableBody>
        </Table>
        {totalPages > 1 && (
          <div className="flex items-center justify-between px-3 py-2 border-t border-border bg-secondary/30">
            <span className="text-xs text-slate-500">第 {page} / {totalPages} 页</span>
            <div className="flex items-center gap-1">
              <Button
                variant="outline"
                size="sm"
                disabled={page <= 1}
                onClick={() => onPageChange(page - 1)}
              >
                上一页
              </Button>
              <Button
                variant="outline"
                size="sm"
                disabled={page >= totalPages}
                onClick={() => onPageChange(page + 1)}
              >
                下一页
              </Button>
            </div>
          </div>
        )}
      </div>

      <ConfirmDialog
        open={confirmDelete}
        onOpenChange={setConfirmDelete}
        title={`删除 ${selected.size} 个任务？`}
        destructive
        confirmText="确认删除"
        loading={batchDelete.isPending}
        onConfirm={handleConfirmDelete}
      />
    </div>
  );
}

function TaskMetaRow({
  task,
  config,
  result,
  runtime,
}: {
  task: Task;
  config: JsonRecord;
  result: JsonRecord;
  runtime: string;
}) {
  const mode = browserMode(task.type, config);
  const error = errorSummary(task, result);
  const failureHint = taskFailureHint(task, result);
  const keywords = Array.isArray(config.keywords)
    ? config.keywords.map(asText).filter(Boolean).join(" ")
    : "";
  const platforms = Array.isArray(config.platforms)
    ? config.platforms.map(asText).filter(Boolean).join(" / ")
    : "";

  return (
    <TableRow className="bg-secondary/30 hover:bg-secondary/30">
      <TableCell colSpan={11} className="py-3">
        <div className="grid grid-cols-2 lg:grid-cols-5 gap-3 text-xs">
          <MetaItem label="执行模式">
            <ExecutionModeBadge mode={mode} />
          </MetaItem>
          <MetaItem label="店铺账号">{accountLabel(config)}</MetaItem>
          <MetaItem label="执行计划">{scheduleLabel(task)}</MetaItem>
          <MetaItem label="已耗时">{runtime}</MetaItem>
          <MetaItem label="Agent">在线代理自动分配</MetaItem>
          {platforms && <MetaItem label="平台">{platforms}</MetaItem>}
          {keywords && <MetaItem label="退款姓名">{keywords}</MetaItem>}
          {(failureHint || error) && (
            <div className="col-span-2 lg:col-span-5">
              <FailureHintBox hint={failureHint} error={error} />
            </div>
          )}
        </div>
      </TableCell>
    </TableRow>
  );
}

function FailureHintBox({
  hint,
  error,
}: {
  hint: FailureHint | null;
  error: string;
}) {
  return (
    <div className="rounded-md border border-red-100 bg-danger-bg px-3 py-2 text-danger">
      <div className="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between">
        <div className="min-w-0">
          <div className="font-medium">
            {hint?.title || "任务执行失败"}
          </div>
          {hint?.description && (
            <div className="mt-0.5 text-[11px] leading-relaxed text-red-700">
              {hint.description}
            </div>
          )}
          {error && (
            <div className="mt-1 max-h-16 overflow-auto break-words font-mono text-[11px] leading-relaxed text-red-600">
              {error}
            </div>
          )}
        </div>
        {hint?.actionHref && hint.actionLabel && (
          <Button
            asChild
            size="sm"
            variant="outline"
            className="h-7 shrink-0 border-red-200 bg-white text-red-700 hover:bg-red-50"
          >
            <Link href={hint.actionHref}>
              {hint.actionLabel}
              <ExternalLink className="h-3 w-3" />
            </Link>
          </Button>
        )}
      </div>
    </div>
  );
}

function MetaItem({
  label,
  children,
}: {
  label: string;
  children: ReactNode;
}) {
  return (
    <div className="rounded-md border border-border bg-card px-3 py-2 min-w-0">
      <div className="mb-1 text-[11px] text-slate-400">{label}</div>
      <div className="truncate text-slate-700">{children}</div>
    </div>
  );
}

function TrackingResultRow({ resultJson }: { resultJson: string }) {
  const [copied, setCopied] = useState(false);

  const sorted = useMemo(() => {
    let numbers: string[] = [];
    try {
      const r = JSON.parse(resultJson || "{}");
      numbers = r.tracking_numbers || [];
    } catch {
      return [] as string[];
    }
    const yt: string[] = [];
    const other: string[] = [];
    for (const n of numbers) {
      if (/^YT/i.test(n)) yt.push(n);
      else other.push(n);
    }
    return [...yt, ...other];
  }, [resultJson]);

  if (sorted.length === 0) return null;

  async function handleCopy() {
    try {
      await navigator.clipboard.writeText(sorted.join("\n"));
      setCopied(true);
      toast.success(`已复制 ${sorted.length} 个单号`);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      setCopied(false);
    }
  }

  return (
    <TableRow className="bg-secondary/30 hover:bg-secondary/30">
      <TableCell colSpan={11} className="py-2">
        <div className="flex items-start gap-2">
          <p className="text-xs text-slate-700 font-mono break-all flex-1">
            {sorted.join("  ")}
          </p>
          <Button
            size="sm"
            variant="outline"
            className="shrink-0 h-7 text-xs"
            onClick={handleCopy}
          >
            {copied ? (
              <>
                <Check className="h-3 w-3 text-green-600" />
                已复制
              </>
            ) : (
              <>
                <Copy className="h-3 w-3" />
                复制
              </>
            )}
          </Button>
        </div>
      </TableCell>
    </TableRow>
  );
}

function TaskSummary({ task }: { task: Task }) {
  const config = useMemo(() => {
    try { return JSON.parse(task.config_json || "{}"); } catch { return {}; }
  }, [task.config_json]);
  const result = useMemo(() => {
    try { return JSON.parse(task.result_json || "{}"); } catch { return {}; }
  }, [task.result_json]);

  const accountName = config.account_name || (config.account_id ? `#${config.account_id}` : null);
  const failureHint = taskFailureHint(task, result);

  if (failureHint) {
    return (
      <div className="text-xs leading-tight">
        {accountName && <span className="text-slate-600">{accountName}</span>}
        <span className="text-red-600">
          {accountName ? " · " : ""}{failureHint.title}
        </span>
      </div>
    );
  }

  if (task.type === "tracking-export") {
    const count = result.tracking_numbers?.length;
    return (
      <div className="text-xs text-slate-500 leading-tight">
        {accountName && <span className="text-slate-600">{accountName}</span>}
        {count != null && (
          <span className="text-slate-400">
            {accountName ? " · " : ""}{count} 条单号
          </span>
        )}
        {count == null && !accountName && <span className="text-slate-400">—</span>}
      </div>
    );
  }

  if (task.type === "after-sale-query") {
    const matched = result.total_matched;
    const checked = result.checked;
    return (
      <div className="text-xs text-slate-500 leading-tight">
        {accountName && <span className="text-slate-600">{accountName}</span>}
        {config.keywords?.length > 0 && (
          <span className="text-slate-400">
            {accountName ? " · " : ""}{config.keywords.slice(0, 3).join(" ")}{config.keywords.length > 3 ? "…" : ""}
          </span>
        )}
        {matched != null && (
          <span className="text-slate-400">
            {" · "}匹配{matched}条{checked != null ? `/退款${checked}条` : ""}
          </span>
        )}
        {!accountName && !config.keywords?.length && matched == null && (
          <span className="text-slate-400">—</span>
        )}
      </div>
    );
  }

  return <span className="text-xs text-slate-400">—</span>;
}

interface AfterSaleMatch {
  index: number;
  keywords: string[];
  text: string;
  checked: boolean;
}

interface AfterSaleResult {
  ok: boolean;
  total_matched: number;
  checked: number;
  matched: AfterSaleMatch[];
  keywords: string[];
  error?: string;
}

function AfterSaleResultRow({ resultJson }: { resultJson: string }) {
  const data = useMemo<AfterSaleResult | null>(() => {
    try {
      return JSON.parse(resultJson || "{}") as AfterSaleResult;
    } catch {
      return null;
    }
  }, [resultJson]);

  if (!data) return null;

  // error state
  if (!data.ok || data.error) {
    return (
      <TableRow className="bg-secondary/30 hover:bg-secondary/30">
        <TableCell colSpan={11} className="py-2">
          <p className="text-xs text-danger">{data.error || "执行失败"}</p>
        </TableCell>
      </TableRow>
    );
  }

  if (!data.matched || data.matched.length === 0) {
    return (
      <TableRow className="bg-secondary/30 hover:bg-secondary/30">
        <TableCell colSpan={11} className="py-2">
          <p className="text-xs text-slate-500">未匹配到待退款订单</p>
        </TableCell>
      </TableRow>
    );
  }

  return (
    <TableRow className="bg-secondary/30 hover:bg-secondary/30">
      <TableCell colSpan={11} className="py-2">
        <div className="space-y-2">
          <div className="flex items-center gap-3 text-xs">
            <span className="text-slate-500">
              搜索：<span className="text-slate-700 font-medium">{data.keywords?.join("、") || "—"}</span>
            </span>
            <span className="text-slate-400">|</span>
            <span className="text-slate-500">
              匹配 <span className="text-brand-600 font-semibold">{data.total_matched}</span> 条
            </span>
            <span className="text-slate-400">|</span>
            <span className="text-green-600">
              已退款 <span className="font-semibold">{data.checked}</span> 条
            </span>
          </div>
          <div className="max-h-64 overflow-auto rounded border border-border">
            <table className="w-full text-xs">
              <thead>
                <tr className="bg-slate-100">
                  <th className="text-left px-2 py-1 text-slate-500 font-medium w-8">#</th>
                  <th className="text-left px-2 py-1 text-slate-500 font-medium w-24">匹配关键词</th>
                  <th className="text-left px-2 py-1 text-slate-500 font-medium">订单详情</th>
                  <th className="text-center px-2 py-1 text-slate-500 font-medium w-16">状态</th>
                </tr>
              </thead>
              <tbody>
                {data.matched.map((m) => (
                  <tr key={m.index} className="border-t border-border hover:bg-slate-50">
                    <td className="px-2 py-1 text-slate-400">{m.index}</td>
                    <td className="px-2 py-1">
                      <span className="text-brand-700">{m.keywords.join("、")}</span>
                    </td>
                    <td className="px-2 py-1 text-slate-600 max-w-xs truncate">
                      {m.text || "—"}
                    </td>
                    <td className="px-2 py-1 text-center">
                      {m.checked ? (
                        <span className="text-green-600 font-medium">已退款</span>
                      ) : (
                        <span className="text-slate-400">未处理</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </TableCell>
    </TableRow>
  );
}
