"use client";

import { useMemo, useState } from "react";
import { ProductToolbar } from "@/components/products/product-toolbar";
import { ProductTable } from "@/components/products/product-table";
import { ProductDetailSheet } from "@/components/products/product-detail-sheet";
import { ProductPublishDialog } from "@/components/products/product-publish-dialog";
import { ProductPricingDialog } from "@/components/products/product-pricing-dialog";
import { ProductTitleDialog } from "@/components/products/product-title-dialog";
import { ConfirmDialog } from "@/components/shared/confirm-dialog";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { useBatchDeleteProducts, useProducts } from "@/hooks/use-products";
import { toast } from "@/lib/toast";
import type { Product } from "@/lib/types";

const PAGE_SIZE = 20;

export default function ProductsPage() {
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const [source, setSource] = useState("");
  const [status, setStatus] = useState("");
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [detail, setDetail] = useState<Product | null>(null);
  const [showPublish, setShowPublish] = useState(false);
  const [showPricing, setShowPricing] = useState(false);
  const [showTitle, setShowTitle] = useState(false);
  const [showDelete, setShowDelete] = useState(false);

  const { data, isLoading, isError, error } = useProducts({
    page,
    page_size: PAGE_SIZE,
    search: search || undefined,
    source: source || undefined,
    status: status || undefined,
  });
  const batchDelete = useBatchDeleteProducts();

  const items = data?.items ?? [];
  const total = data?.total ?? 0;

  const selectedProducts = useMemo(
    () => items.filter((p) => selected.has(p.id)),
    [items, selected],
  );

  function toggle(id: number) {
    setSelected((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }

  function toggleAll() {
    setSelected((prev) => {
      const visibleIds = items.map((p) => p.id);
      const allChecked = visibleIds.every((id) => prev.has(id));
      const next = new Set(prev);
      if (allChecked) visibleIds.forEach((id) => next.delete(id));
      else visibleIds.forEach((id) => next.add(id));
      return next;
    });
  }

  async function handleConfirmDelete() {
    if (selected.size === 0) return;
    try {
      await batchDelete.mutateAsync(Array.from(selected));
      toast.success(`已删除 ${selected.size} 件商品`);
      setSelected(new Set());
      setShowDelete(false);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "删除失败");
    }
  }

  return (
    <div className="space-y-4">
      <ProductToolbar
        search={search}
        onSearch={(v) => {
          setSearch(v);
          setPage(1);
        }}
        source={source}
        onSource={(v) => {
          setSource(v);
          setPage(1);
        }}
        status={status}
        onStatus={(v) => {
          setStatus(v);
          setPage(1);
        }}
        total={total}
        selectedCount={selected.size}
        onPublish={() => setShowPublish(true)}
        onPricing={() => setShowPricing(true)}
        onTitleOptimize={() => setShowTitle(true)}
        onBatchDelete={() => setShowDelete(true)}
      />

      {isError && (
        <Alert tone="danger">
          <AlertDescription>
            {error instanceof Error ? error.message : "加载失败"}
          </AlertDescription>
        </Alert>
      )}

      <ProductTable
        products={items}
        isLoading={isLoading}
        selectedIds={selected}
        onToggle={toggle}
        onToggleAll={toggleAll}
        onOpenDetail={setDetail}
        page={page}
        pageSize={PAGE_SIZE}
        total={total}
        onPageChange={setPage}
      />

      <ProductDetailSheet
        product={detail}
        onOpenChange={(v) => !v && setDetail(null)}
      />

      <ProductPublishDialog
        open={showPublish}
        onOpenChange={setShowPublish}
        productIds={selectedProducts.map((p) => p.id)}
        onSuccess={() => setSelected(new Set())}
      />

      <ProductPricingDialog
        open={showPricing}
        onOpenChange={setShowPricing}
        selectedProducts={selectedProducts}
        onSuccess={() => setSelected(new Set())}
      />

      <ProductTitleDialog
        open={showTitle}
        onOpenChange={setShowTitle}
        selectedProducts={selectedProducts}
        onSuccess={() => setSelected(new Set())}
      />

      <ConfirmDialog
        open={showDelete}
        onOpenChange={setShowDelete}
        title={`确认删除 ${selected.size} 件商品？`}
        description="此操作不可撤销。"
        destructive
        confirmText="确认删除"
        loading={batchDelete.isPending}
        onConfirm={handleConfirmDelete}
      />
    </div>
  );
}
