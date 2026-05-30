"use client";

import { Ban, Trash2 } from "lucide-react";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Button } from "@/components/ui/button";
import { Progress } from "@/components/ui/progress";
import { Skeleton } from "@/components/ui/skeleton";
import { TaskStatusBadge } from "@/components/tasks/task-status-badge";
import { ConfirmDialog } from "@/components/shared/confirm-dialog";
import { formatDateTime } from "@/lib/format";
import {
  useCancelSelectionTask,
  useDeleteSelectionTask,
} from "@/hooks/use-selection-tasks";
import { toast } from "@/lib/toast";
import { useState } from "react";
import type { SelectionTask } from "@/lib/types";

interface ParsedResult {
  total?: number;
  qualified?: number;
  product_ids?: number[];
}

function parseResult(json: string): ParsedResult {
  try {
    return JSON.parse(json || "{}");
  } catch {
    return {};
  }
}

export function SelectionTaskTable({
  tasks,
  isLoading,
  onSelect,
}: {
  tasks: SelectionTask[];
  isLoading: boolean;
  onSelect?: (id: number) => void;
}) {
  const cancel = useCancelSelectionTask();
  const del = useDeleteSelectionTask();
  const [confirmId, setConfirmId] = useState<number | null>(null);

  return (
    <div className="rounded-lg border border-border bg-card overflow-hidden">
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead className="w-16">ID</TableHead>
            <TableHead className="w-32">采集</TableHead>
            <TableHead className="w-32">合格</TableHead>
            <TableHead>进度</TableHead>
            <TableHead className="w-24">状态</TableHead>
            <TableHead className="w-44">创建时间</TableHead>
            <TableHead className="w-44">操作</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {isLoading && tasks.length === 0
            ? Array.from({ length: 4 }).map((_, i) => (
                <TableRow key={i}>
                  <TableCell colSpan={7}>
                    <Skeleton className="h-9" />
                  </TableCell>
                </TableRow>
              ))
            : tasks.map((t) => {
                const r = parseResult(t.result_json);
                const qualifiedCount =
                  r.qualified ?? r.product_ids?.length ?? r.total ?? 0;
                const canCancel = ["pending", "running"].includes(t.status);
                return (
                  <TableRow
                    key={t.id}
                    className={onSelect ? "cursor-pointer" : ""}
                    onClick={() => onSelect?.(t.id)}
                  >
                    <TableCell className="font-mono text-xs text-slate-500">#{t.id}</TableCell>
                    <TableCell className="text-xs text-slate-700 tabular-nums">
                      {r.total ?? 0}
                    </TableCell>
                    <TableCell className="text-xs text-slate-700 tabular-nums">
                      {qualifiedCount}
                    </TableCell>
                    <TableCell>
                      <div className="flex items-center gap-2">
                        <Progress value={t.progress_pct} className="w-32" />
                        <span className="text-xs text-slate-500 tabular-nums w-10">
                          {Math.round(t.progress_pct)}%
                        </span>
                      </div>
                    </TableCell>
                    <TableCell>
                      <TaskStatusBadge status={t.status} />
                    </TableCell>
                    <TableCell className="text-xs text-slate-500">
                      {formatDateTime(t.created_at)}
                    </TableCell>
                    <TableCell onClick={(e) => e.stopPropagation()}>
                      <div className="flex items-center gap-1">
                        {canCancel && (
                          <Button
                            size="sm"
                            variant="outline"
                            onClick={async () => {
                              try {
                                await cancel.mutateAsync(t.id);
                                toast.success("已取消");
                              } catch (err) {
                                toast.error(err instanceof Error ? err.message : "取消失败");
                              }
                            }}
                          >
                            <Ban className="h-3 w-3" /> 取消
                          </Button>
                        )}
                        <Button
                          size="sm"
                          variant="ghost"
                          onClick={() => setConfirmId(t.id)}
                          className="text-danger hover:text-danger hover:bg-danger-bg"
                        >
                          <Trash2 className="h-3 w-3" />
                        </Button>
                      </div>
                    </TableCell>
                  </TableRow>
                );
              })}
          {!isLoading && tasks.length === 0 && (
            <TableRow>
              <TableCell colSpan={7} className="h-24 text-center text-xs text-muted-foreground">
                暂无任务
              </TableCell>
            </TableRow>
          )}
        </TableBody>
      </Table>

      <ConfirmDialog
        open={confirmId !== null}
        onOpenChange={(v) => !v && setConfirmId(null)}
        title="删除该选品任务？"
        description="任务及关联的产品快照将被删除"
        destructive
        confirmText="确认删除"
        loading={del.isPending}
        onConfirm={async () => {
          if (!confirmId) return;
          try {
            await del.mutateAsync(confirmId);
            toast.success("已删除");
            setConfirmId(null);
          } catch (err) {
            toast.error(err instanceof Error ? err.message : "删除失败");
          }
        }}
      />
    </div>
  );
}
