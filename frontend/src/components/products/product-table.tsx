"use client";

import { ChevronLeft, ChevronRight } from "lucide-react";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Checkbox } from "@/components/ui/checkbox";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { ProductImage } from "./product-image";
import { formatPriceYuan, getProductTitle } from "./product-utils";
import { formatDateTime } from "@/lib/format";
import type { Product } from "@/lib/types";

interface Props {
  products: Product[];
  isLoading: boolean;
  selectedIds: Set<number>;
  onToggle: (id: number) => void;
  onToggleAll: () => void;
  onOpenDetail: (p: Product) => void;
  page: number;
  pageSize: number;
  total: number;
  onPageChange: (p: number) => void;
}

export function ProductTable({
  products,
  isLoading,
  selectedIds,
  onToggle,
  onToggleAll,
  onOpenDetail,
  page,
  pageSize,
  total,
  onPageChange,
}: Props) {
  const totalPages = Math.max(1, Math.ceil(total / pageSize));
  const allChecked = products.length > 0 && products.every((p) => selectedIds.has(p.id));
  const someChecked = !allChecked && products.some((p) => selectedIds.has(p.id));

  return (
    <div className="rounded-lg border border-border bg-card overflow-hidden">
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead className="w-10">
              <Checkbox
                checked={allChecked ? true : someChecked ? "indeterminate" : false}
                onCheckedChange={onToggleAll}
              />
            </TableHead>
            <TableHead>商品</TableHead>
            <TableHead className="w-24">来源</TableHead>
            <TableHead className="w-20">颜色</TableHead>
            <TableHead className="w-20">尺码</TableHead>
            <TableHead className="w-24">售价</TableHead>
            <TableHead className="w-24">状态</TableHead>
            <TableHead className="w-44">采集时间</TableHead>
            <TableHead className="w-16">操作</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {isLoading && products.length === 0
            ? Array.from({ length: 6 }).map((_, i) => (
                <TableRow key={i}>
                  <TableCell colSpan={9}>
                    <Skeleton className="h-9" />
                  </TableCell>
                </TableRow>
              ))
            : products.map((p) => (
                <TableRow
                  key={p.id}
                  data-state={selectedIds.has(p.id) ? "selected" : undefined}
                >
                  <TableCell>
                    <Checkbox
                      checked={selectedIds.has(p.id)}
                      onCheckedChange={() => onToggle(p.id)}
                    />
                  </TableCell>
                  <TableCell>
                    <div className="flex items-center gap-3">
                      <ProductImage product={p} size={36} />
                      <div className="min-w-0">
                        <div className="text-sm font-medium text-slate-800 truncate max-w-[420px]">
                          {getProductTitle(p)}
                        </div>
                        {p.style ? (
                          <div className="text-xs text-slate-400 truncate">{p.style}</div>
                        ) : null}
                      </div>
                    </div>
                  </TableCell>
                  <TableCell>
                    <Badge tone="muted">{p.source || "—"}</Badge>
                  </TableCell>
                  <TableCell className="text-xs text-slate-500 truncate max-w-[80px]">
                    {p.color || "—"}
                  </TableCell>
                  <TableCell className="text-xs text-slate-500">{p.height || "—"}</TableCell>
                  <TableCell>
                    {p.sale_price ? (
                      <div>
                        <div className="text-sm font-semibold text-danger">
                          ¥{formatPriceYuan(p.sale_price)}
                        </div>
                        <div className="text-[11px] text-slate-400 line-through">
                          ¥{formatPriceYuan(p.price)}
                        </div>
                      </div>
                    ) : (
                      <span className="text-sm font-semibold text-danger">
                        ¥{formatPriceYuan(p.price)}
                      </span>
                    )}
                  </TableCell>
                  <TableCell>
                    <Badge tone="info">{p.status || "—"}</Badge>
                  </TableCell>
                  <TableCell className="text-xs text-slate-500">
                    {formatDateTime(p.crawled_at)}
                  </TableCell>
                  <TableCell>
                    <Button
                      variant="ghost"
                      size="sm"
                      onClick={() => onOpenDetail(p)}
                    >
                      详情
                    </Button>
                  </TableCell>
                </TableRow>
              ))}
          {!isLoading && products.length === 0 && (
            <TableRow>
              <TableCell colSpan={9} className="h-24 text-center text-xs text-muted-foreground">
                暂无商品
              </TableCell>
            </TableRow>
          )}
        </TableBody>
      </Table>

      {totalPages > 1 && (
        <div className="flex items-center justify-between px-3 py-2 border-t border-border bg-secondary/30">
          <span className="text-xs text-slate-500">
            第 {page} / {totalPages} 页
          </span>
          <div className="flex items-center gap-1">
            <Button
              variant="outline"
              size="icon-sm"
              disabled={page <= 1}
              onClick={() => onPageChange(page - 1)}
            >
              <ChevronLeft className="h-3.5 w-3.5" />
            </Button>
            <Button
              variant="outline"
              size="icon-sm"
              disabled={page >= totalPages}
              onClick={() => onPageChange(page + 1)}
            >
              <ChevronRight className="h-3.5 w-3.5" />
            </Button>
          </div>
        </div>
      )}
    </div>
  );
}
