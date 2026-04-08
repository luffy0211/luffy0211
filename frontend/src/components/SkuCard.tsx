"use client";

import Image from "next/image";
import { useAppStore } from "@/lib/store";
import { Card, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Progress } from "@/components/ui/progress";
import { X } from "lucide-react";
import type { SkuItem } from "@/types";

const statusConfig: Record<
  SkuItem["status"],
  { label: string; color: string }
> = {
  pending: { label: "待处理", color: "bg-slate-100 text-slate-600" },
  processing: { label: "生成中", color: "bg-blue-100 text-blue-700" },
  done: { label: "已完成", color: "bg-emerald-100 text-emerald-700" },
  error: { label: "出错", color: "bg-red-100 text-red-700" },
};

export function SkuCard({ sku }: { sku: SkuItem }) {
  const updateSku = useAppStore((s) => s.updateSku);
  const removeSku = useAppStore((s) => s.removeSku);

  const { label, color } = statusConfig[sku.status];
  const isFemale = sku.gender === "female";

  return (
    <Card className="overflow-hidden transition-shadow hover:shadow-md">
      <CardContent className="p-3">
        <div className="flex gap-3">
          {/* Thumbnail */}
          <div className="w-20 h-20 relative rounded-lg overflow-hidden bg-slate-100 flex-shrink-0 ring-1 ring-slate-200">
            <Image
              src={sku.previewUrl}
              alt={sku.id}
              fill
              className="object-contain"
              unoptimized
            />
            {sku.status === "processing" && (
              <div className="absolute inset-0 bg-white/60 animate-pulse" />
            )}
          </div>

          {/* Info */}
          <div className="flex-1 space-y-2 min-w-0">
            <div className="flex items-center justify-between">
              <span className="text-sm font-medium text-slate-700 truncate">
                {sku.file.name}
              </span>
              <div className="flex items-center gap-1.5 flex-shrink-0">
                <Badge className={color} variant="outline">
                  {label}
                </Badge>
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={() => removeSku(sku.id)}
                  className="h-6 w-6 p-0 text-slate-300 hover:text-red-500"
                >
                  <X className="w-3.5 h-3.5" />
                </Button>
              </div>
            </div>

            {/* Gender toggle */}
            <div className="flex gap-1">
              <button
                onClick={() => updateSku(sku.id, { gender: "female" })}
                className={`px-3 py-1 text-xs rounded-full border transition-colors ${
                  isFemale
                    ? "bg-pink-50 border-pink-300 text-pink-700 font-medium"
                    : "border-slate-200 text-slate-400 hover:border-slate-300"
                }`}
              >
                女
              </button>
              <button
                onClick={() => updateSku(sku.id, { gender: "male" })}
                className={`px-3 py-1 text-xs rounded-full border transition-colors ${
                  !isFemale
                    ? "bg-blue-50 border-blue-300 text-blue-700 font-medium"
                    : "border-slate-200 text-slate-400 hover:border-slate-300"
                }`}
              >
                男
              </button>
            </div>

            {sku.status === "processing" && (
              <Progress value={sku.progress} className="h-1.5" />
            )}
            {sku.error && (
              <p className="text-xs text-red-500 truncate">{sku.error}</p>
            )}
          </div>
        </div>
      </CardContent>
    </Card>
  );
}
