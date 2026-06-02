"use client";

import { Eye, CheckCircle, Package } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { Progress } from "@/components/ui/progress";
import { ProductImage } from "@/components/products/product-image";
import { ProductDetailSheet } from "@/components/products/product-detail-sheet";
import { formatPriceYuan, getProductTitle } from "@/components/products/product-utils";
import { useSelectionTask, useSelectionTaskProducts } from "@/hooks/use-selection-tasks";
import { TaskStatusBadge } from "@/components/tasks/task-status-badge";
import { cn } from "@/lib/utils";
import { useState } from "react";
import type { Product } from "@/lib/types";

interface StepReviewProps {
  taskId: number | null;
  selectedIds: Set<number>;
  onSelectionChange: (ids: Set<number>) => void;
  onNext: (ids: number[]) => void;
}

export function StepReview({
  taskId,
  selectedIds,
  onSelectionChange,
  onNext,
}: StepReviewProps) {
  const [detailProduct, setDetailProduct] = useState<Product | null>(null);
  const { data: task } = useSelectionTask(taskId as number | null);
  const isDone = task?.status === "done";
  const isActive = !task || ["pending", "running"].includes(task.status);
  const progressPct = Math.max(0, Math.min(100, Math.round(task?.progress_pct ?? 0)));
  const {
    data: products,
    isLoading,
    isError,
    error,
  } = useSelectionTaskProducts(taskId as number | null, isDone);

  const list = products ?? [];

  function toggle(id: number) {
    const n = new Set(selectedIds);
    if (n.has(id)) n.delete(id);
    else n.add(id);
    onSelectionChange(n);
  }

  function toggleAll() {
    if (selectedIds.size === list.length) onSelectionChange(new Set());
    else onSelectionChange(new Set(list.map((p) => p.id)));
  }

  return (
    <div className="animate-fade-in-up space-y-4">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-3">
          <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-purple-500 to-pink-500 flex items-center justify-center">
            <Eye className="w-4 h-4 text-white" />
          </div>
          <div>
            <h2 className="text-base font-semibold text-slate-800">
              第二步：人工审核
            </h2>
            <p className="text-xs text-muted-foreground mt-0.5">
              选品任务 #{taskId}
              {task && <TaskStatusBadge status={task.status} />}
              {" — "}勾选要上架的商品
            </p>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <Button size="sm" variant="outline" onClick={toggleAll} disabled={!isDone || list.length === 0}>
            {selectedIds.size === list.length && list.length > 0 ? "取消全选" : "全选"}
          </Button>
          <Button
            size="sm"
            onClick={() => onNext([...selectedIds])}
            disabled={!isDone || selectedIds.size === 0}
          >
            上架选中 ({selectedIds.size})
          </Button>
        </div>
      </div>

      {selectedIds.size > 0 && (
        <div className="rounded-lg border border-brand-200 bg-brand-50 p-3 flex items-center gap-2 text-sm text-brand-700">
          <CheckCircle className="w-4 h-4" />
          已选择 {selectedIds.size} / {list.length} 件商品
        </div>
      )}

      {!taskId ? (
        <div className="rounded-lg border border-border bg-card p-10 text-center space-y-3">
          <Package className="w-10 h-10 text-slate-300 mx-auto" />
          <p className="text-sm text-slate-500">请先在「选品」步骤选择一个已完成的任务</p>
          <p className="text-xs text-slate-400">点击任务行即可跳转到审核步骤</p>
        </div>
      ) : isActive ? (
        <div className="rounded-lg border border-border bg-card p-4">
          <div className="mb-2 flex items-center justify-between text-xs text-slate-600">
            <span>选品任务 #{taskId} 正在采集，完成后会显示本次商品</span>
            <span className="tabular-nums">{progressPct}%</span>
          </div>
          <Progress value={progressPct} />
        </div>
      ) : isLoading ? (
        <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-3">
          {Array.from({ length: 8 }).map((_, i) => (
            <Skeleton key={i} className="aspect-[3/4] rounded-lg" />
          ))}
        </div>
      ) : isError ? (
        <div className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-700">
          {error instanceof Error ? error.message : "加载商品失败"}
        </div>
      ) : list.length === 0 ? (
        <div className="rounded-lg border border-border bg-card p-10 text-center space-y-3">
          <Package className="w-10 h-10 text-slate-300 mx-auto" />
          <p className="text-sm text-slate-500">该任务还没有产出商品</p>
          <p className="text-xs text-slate-400">返回上一步选择其他已完成的任务</p>
        </div>
      ) : (
        <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-3">
          {list.map((p) => (
            <div
              key={p.id}
              className={cn(
                "rounded-lg border bg-card overflow-hidden transition-all",
                selectedIds.has(p.id)
                  ? "ring-2 ring-brand-500 border-brand-500 shadow-lg shadow-brand-500/10"
                  : "hover:shadow-md border-border",
              )}
            >
              <div
                className="relative cursor-pointer"
                onClick={() => toggle(p.id)}
              >
                <div className="aspect-square bg-slate-100">
                  <ProductImage
                    product={p}
                    className="w-full h-full object-cover"
                  />
                </div>
                <div
                  className={cn(
                    "absolute top-2 right-2 w-5 h-5 rounded-full border-2 flex items-center justify-center transition-all",
                    selectedIds.has(p.id)
                      ? "bg-brand-500 border-brand-500"
                      : "bg-white/80 border-slate-300",
                  )}
                >
                  {selectedIds.has(p.id) && (
                    <CheckCircle className="w-3.5 h-3.5 text-white" />
                  )}
                </div>
              </div>
              <div className="p-2.5 space-y-1">
                <p className="text-xs font-medium text-slate-800 line-clamp-2 leading-snug">
                  {getProductTitle(p)}
                </p>
                <div className="flex items-center justify-between">
                  <span className="text-[11px] font-semibold text-purple-600">
                    &yen;{formatPriceYuan(p.price)}
                  </span>
                  <button
                    onClick={(e) => {
                      e.stopPropagation();
                      setDetailProduct(p);
                    }}
                    className="text-[11px] text-slate-400 hover:text-brand-600 transition-colors flex items-center gap-0.5"
                  >
                    <Eye className="w-3 h-3" />
                    详情
                  </button>
                </div>
              </div>
            </div>
          ))}
        </div>
      )}

      <ProductDetailSheet
        product={detailProduct}
        onOpenChange={(v) => !v && setDetailProduct(null)}
      />
    </div>
  );
}
