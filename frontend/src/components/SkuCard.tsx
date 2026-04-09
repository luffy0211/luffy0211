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
      {/* Large image on top */}
      <div className="aspect-square relative bg-slate-100">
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
        {/* Remove button */}
        <Button
          variant="ghost"
          size="sm"
          onClick={() => removeSku(sku.id)}
          className="absolute top-1.5 right-1.5 h-6 w-6 p-0 bg-black/30 hover:bg-red-500 text-white rounded-full"
        >
          <X className="w-3.5 h-3.5" />
        </Button>
        {/* Status badge */}
        <Badge className={`absolute top-1.5 left-1.5 ${color}`} variant="outline">
          {label}
        </Badge>
      </div>

      <CardContent className="p-2.5 space-y-2">
        <p className="text-xs font-medium text-slate-700 truncate">
          {sku.file.name}
        </p>

        {/* Gender toggle */}
        <div className="flex gap-1">
          <button
            onClick={() => updateSku(sku.id, { gender: "female" })}
            className={`flex-1 py-1 text-xs rounded-full border transition-colors ${
              isFemale
                ? "bg-pink-50 border-pink-300 text-pink-700 font-medium"
                : "border-slate-200 text-slate-400 hover:border-slate-300"
            }`}
          >
            女
          </button>
          <button
            onClick={() => updateSku(sku.id, { gender: "male" })}
            className={`flex-1 py-1 text-xs rounded-full border transition-colors ${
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
      </CardContent>
    </Card>
  );
}
