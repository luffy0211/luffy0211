"use client";

import { useEffect, useState } from "react";
import { ArrowLeft, Send } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Skeleton } from "@/components/ui/skeleton";
import { Badge } from "@/components/ui/badge";
import { Progress } from "@/components/ui/progress";
import { TaskStatusBadge } from "@/components/tasks/task-status-badge";
import { ProductImage } from "@/components/products/product-image";
import { ProductPublishDialog } from "@/components/products/product-publish-dialog";
import { formatPriceYuan, getProductTitle } from "@/components/products/product-utils";
import { EmptyState, ErrorState } from "@/components/jvlang/state-views";
import {
  useSelectionTask,
  useSelectionTaskProducts,
} from "@/hooks/use-selection-tasks";

export function SelectionReviewGrid({
  taskId,
  onBack,
}: {
  taskId: number;
  onBack: () => void;
}) {
  const { data: task, isError: taskError, error: taskErr } = useSelectionTask(taskId);
  const isActive = task ? ["pending", "running"].includes(task.status) : true;
  const isDone = task?.status === "done";
  const progressPct = Math.max(0, Math.min(100, Math.round(task?.progress_pct ?? 0)));
  const { data: products, isLoading, isError: productsError, error: productsErr } = useSelectionTaskProducts(taskId, isDone);
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [showPublish, setShowPublish] = useState(false);

  useEffect(() => {
    setSelected(new Set());
  }, [taskId]);

  function toggle(id: number) {
    setSelected((p) => {
      const n = new Set(p);
      if (n.has(id)) n.delete(id);
      else n.add(id);
      return n;
    });
  }

  function selectAll() {
    if (!products) return;
    setSelected(new Set(products.map((p) => p.id)));
  }

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <Button variant="ghost" size="sm" onClick={onBack}>
          <ArrowLeft className="h-3.5 w-3.5" /> 返回任务列表
        </Button>
        {task && (
          <div className="flex items-center gap-2">
            <span className="text-xs text-slate-500">任务 #{task.id}</span>
            <TaskStatusBadge status={task.status} />
          </div>
        )}
      </div>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center justify-between text-sm">
            <span>选品商品</span>
            <div className="flex items-center gap-2">
              <span className="text-xs text-slate-500">
                共 {products?.length ?? 0} 件 · 已选 {selected.size}
              </span>
              <Button size="sm" variant="outline" onClick={selectAll}>
                全选
              </Button>
              <Button
                size="sm"
                disabled={selected.size === 0}
                onClick={() => setShowPublish(true)}
              >
                <Send className="h-3.5 w-3.5" /> 上架选中
              </Button>
            </div>
          </CardTitle>
        </CardHeader>
        <CardContent>
          {taskError || productsError ? (
            <ErrorState
              title="选品商品加载失败"
              error={taskError ? taskErr : productsErr}
            />
          ) : isActive ? (
            <div className="rounded-md border border-border bg-secondary/40 p-4">
              <div className="mb-2 flex items-center justify-between text-xs text-slate-600">
                <span>任务 #{taskId} 正在采集，完成后会显示本次商品</span>
                <span className="tabular-nums">{progressPct}%</span>
              </div>
              <Progress value={progressPct} />
            </div>
          ) : task?.status === "failed" ? (
            <ErrorState
              title="采集失败"
              description={task.error_msg || "该任务没有产出商品，请返回任务列表重试"}
            />
          ) : isLoading ? (
            <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-3">
              {Array.from({ length: 8 }).map((_, i) => (
                <Skeleton key={i} className="h-40" />
              ))}
            </div>
          ) : taskError || productsError ? (
            <ErrorState
              title="选品商品加载失败"
              error={taskError ? taskErr : productsErr}
            />
          ) : !products || products.length === 0 ? (
            <EmptyState title="该任务还没有产出商品" description="任务完成后，合格商品会显示在这里。" />
          ) : (
            <ul className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-3">
              {products.map((p) => {
                const checked = selected.has(p.id);
                return (
                  <li
                    key={p.id}
                    onClick={() => toggle(p.id)}
                    className={`relative rounded-md border p-3 cursor-pointer transition-colors ${
                      checked
                        ? "border-brand-500 bg-brand-50"
                        : "border-border bg-card hover:bg-secondary/50"
                    }`}
                  >
                    <div className="absolute top-2 right-2">
                      <Checkbox checked={checked} onCheckedChange={() => toggle(p.id)} />
                    </div>
                    <ProductImage product={p} size={80} />
                    <div className="mt-2 text-xs font-medium text-slate-700 line-clamp-2">
                      {getProductTitle(p)}
                    </div>
                    <div className="mt-1.5 flex items-center justify-between text-xs">
                      <span className="font-semibold text-danger">
                        ¥{formatPriceYuan(p.price)}
                      </span>
                      <Badge tone="muted" className="text-[10px]">
                        {p.color || "—"}
                      </Badge>
                    </div>
                  </li>
                );
              })}
            </ul>
          )}
        </CardContent>
      </Card>

      <ProductPublishDialog
        open={showPublish}
        onOpenChange={setShowPublish}
        productIds={Array.from(selected)}
        onSuccess={() => setSelected(new Set())}
      />
    </div>
  );
}
