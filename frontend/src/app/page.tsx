"use client";

import { SkuUploader } from "@/components/SkuUploader";
import { SkuCard } from "@/components/SkuCard";
import { ModelLibrary } from "@/components/ModelLibrary";
import { BackgroundLibrary } from "@/components/BackgroundLibrary";
import { GenerationPanel } from "@/components/GenerationPanel";
import { ResultGallery } from "@/components/ResultGallery";
import { useAppStore } from "@/lib/store";
import { Button } from "@/components/ui/button";
import { Sparkles } from "lucide-react";

export default function Home() {
  const skus = useAppStore((s) => s.skus);
  const clearSkus = useAppStore((s) => s.clearSkus);

  return (
    <div className="min-h-screen bg-slate-50">
      {/* Header */}
      <header className="bg-gradient-to-r from-indigo-600 to-purple-600 px-6 py-4 shadow-lg">
        <div className="flex items-center gap-3">
          <div className="flex items-center justify-center w-9 h-9 rounded-lg bg-white/20">
            <Sparkles className="w-5 h-5 text-white" />
          </div>
          <div>
            <h1 className="text-lg font-bold text-white tracking-wide">
              SKU 图片优化工具
            </h1>
            <p className="text-xs text-white/70">
              上传商品图 → 自动生成白底图、模特上身图、场景主图
            </p>
          </div>
        </div>
      </header>

      <div className="flex h-[calc(100vh-72px)]">
        {/* Left sidebar */}
        <aside className="w-72 border-r border-slate-200 bg-white p-4 overflow-y-auto space-y-5 flex-shrink-0 shadow-sm">
          <ModelLibrary />
          <div className="border-t border-slate-100" />
          <BackgroundLibrary />
          <div className="border-t border-slate-100" />
          <GenerationPanel />
        </aside>

        {/* Main area */}
        <main className="flex-1 p-6 overflow-y-auto space-y-5">
          <SkuUploader />

          {skus.length > 0 && (
            <div className="space-y-3">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-semibold text-slate-700">
                  SKU 列表 ({skus.length})
                </h2>
                <Button
                  variant="ghost"
                  size="sm"
                  className="text-xs text-slate-400 hover:text-red-500"
                  onClick={clearSkus}
                >
                  清空全部
                </Button>
              </div>
              <div className="space-y-2">
                {skus.map((sku) => (
                  <SkuCard key={sku.id} sku={sku} />
                ))}
              </div>
            </div>
          )}

          <ResultGallery />
        </main>
      </div>
    </div>
  );
}
