import type { Task } from "@/lib/types";
import { Badge } from "@/components/ui/badge";

const TASK_STATUS_MAP: Record<
  string,
  { label: string; tone: "muted" | "warning" | "success" | "danger" | "info" }
> = {
  pending: { label: "等待中", tone: "muted" },
  running: { label: "运行中", tone: "warning" },
  completed: { label: "已完成", tone: "success" },
  done: { label: "已完成", tone: "success" },
  failed: { label: "失败", tone: "danger" },
  cancelled: { label: "已取消", tone: "muted" },
  partial: { label: "部分完成", tone: "warning" },
};

export function TaskStatusBadge({ status }: { status: string }) {
  const conf = TASK_STATUS_MAP[status] ?? { label: status, tone: "muted" as const };
  return <Badge tone={conf.tone}>{conf.label}</Badge>;
}

const TASK_TYPE_MAP: Record<string, string> = {
  crawl: "采集",
  upload: "上架",
  "tracking-export": "物流导出",
  "tracking-export-unmarked": "已发货退款单号导出",
  "after-sale-query": "售后查询",
  publish: "发布",
  "ai-process": "AI 处理",
};

export function TaskTypeBadge({ type }: { type: string }) {
  return <Badge tone="muted">{TASK_TYPE_MAP[type] ?? type}</Badge>;
}

export function getTaskProgress(task: Task): number {
  const total = task.items?.length ?? 0;
  if (total === 0) return 0;
  const done = task.items.filter((i) =>
    ["completed", "done", "failed", "cancelled"].includes(i.status),
  ).length;
  return Math.round((done / total) * 100);
}
