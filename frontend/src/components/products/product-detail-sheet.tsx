"use client";

import { ExternalLink, Image as ImageIcon, Palette } from "lucide-react";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet";
import { Badge } from "@/components/ui/badge";
import { Separator } from "@/components/ui/separator";
import { ProductImage } from "./product-image";
import { countImages, formatPriceYuan, getProductTitle } from "./product-utils";
import { formatDateTime } from "@/lib/format";
import type { Product } from "@/lib/types";

const ATTRS: { key: keyof Product; label: string }[] = [
  { key: "style", label: "风格" },
  { key: "color", label: "颜色" },
  { key: "season", label: "季节" },
  { key: "fabric", label: "面料" },
  { key: "material", label: "材质" },
  { key: "safety_level", label: "安全等级" },
  { key: "height", label: "身高" },
  { key: "gender", label: "性别" },
];

export function ProductDetailSheet({
  product,
  onOpenChange,
}: {
  product: Product | null;
  onOpenChange: (open: boolean) => void;
}) {
  return (
    <Sheet open={!!product} onOpenChange={onOpenChange}>
      <SheetContent>
        {product && (
          <div className="h-full flex flex-col">
            <SheetHeader>
              <SheetTitle className="truncate pr-8">
                {getProductTitle(product)}
              </SheetTitle>
              <SheetDescription>商品 ID #{product.id}</SheetDescription>
            </SheetHeader>

            <div className="flex-1 overflow-auto p-5 space-y-5">
              <div className="flex items-center gap-3">
                <ProductImage product={product} size={64} />
                <div className="flex-1 min-w-0">
                  <div className="flex items-baseline gap-2">
                    {product.sale_price ? (
                      <>
                        <span className="text-xl font-semibold text-danger">
                          ¥{formatPriceYuan(product.sale_price)}
                        </span>
                        <span className="text-sm text-slate-400 line-through">
                          ¥{formatPriceYuan(product.price)}
                        </span>
                      </>
                    ) : (
                      <span className="text-xl font-semibold text-danger">
                        ¥{formatPriceYuan(product.price)}
                      </span>
                    )}
                  </div>
                  <div className="mt-1 flex items-center gap-2">
                    <Badge tone="muted">{product.source}</Badge>
                    <Badge tone="info">{product.status}</Badge>
                  </div>
                </div>
              </div>

              {product.url && (
                <a
                  href={product.url}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1 text-xs text-brand-500 hover:underline break-all"
                >
                  <ExternalLink className="h-3 w-3 shrink-0" />
                  {product.url}
                </a>
              )}

              <Separator />

              <div>
                <div className="text-xs font-medium text-slate-500 mb-2">图片</div>
                <div className="grid grid-cols-2 gap-2">
                  <div className="rounded-md border border-border bg-card p-3 flex items-center gap-2">
                    <ImageIcon className="h-4 w-4 text-brand-500" />
                    <div>
                      <div className="text-xs text-slate-500">主图</div>
                      <div className="text-sm font-semibold">
                        {countImages(product.main_images)} 张
                      </div>
                    </div>
                  </div>
                  <div className="rounded-md border border-border bg-card p-3 flex items-center gap-2">
                    <Palette className="h-4 w-4 text-brand-500" />
                    <div>
                      <div className="text-xs text-slate-500">SKU 图</div>
                      <div className="text-sm font-semibold">
                        {countImages(product.sku_images)} 张
                      </div>
                    </div>
                  </div>
                </div>
              </div>

              <Separator />

              <div>
                <div className="text-xs font-medium text-slate-500 mb-2">商品属性</div>
                <div className="grid grid-cols-2 gap-2">
                  {ATTRS.map(({ key, label }) => (
                    <div
                      key={label}
                      className="rounded-md border border-border bg-card px-3 py-2"
                    >
                      <div className="text-[11px] text-slate-400">{label}</div>
                      <div className="text-xs text-slate-700 truncate">
                        {(product[key] as string) || "—"}
                      </div>
                    </div>
                  ))}
                </div>
              </div>

              <div>
                <div className="text-xs font-medium text-slate-500 mb-1">采集时间</div>
                <div className="text-xs text-slate-700">{formatDateTime(product.crawled_at)}</div>
              </div>
            </div>
          </div>
        )}
      </SheetContent>
    </Sheet>
  );
}
