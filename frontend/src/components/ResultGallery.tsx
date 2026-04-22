"use client";

import React, { useState, useEffect } from "react";
import Image from "next/image";
import { useAppStore } from "@/lib/store";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogTitle,
} from "@/components/ui/dialog";
import { downloadZip, regenerateHero, getFullUrl } from "@/lib/api";
import {
  PackageOpen,
  ChevronLeft,
  ChevronRight,
  X,
  Type,
  Loader2,
  RefreshCw,
  Undo2,
} from "lucide-react";
import type { SkuCategory } from "@/types";
import { ImageCard } from "@/components/gallery/ImageCard";
import { TextEditorDialog } from "@/components/gallery/TextEditorDialog";

function downloadSingleImage(url: string, filename: string) {
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.target = "_blank";
  a.click();
}

interface ImageItem {
  url: string;
  label: string;
}

/* ──────────────── Main Component ──────────────── */

export function ResultGallery() {
  const batchResult = useAppStore((s) => s.batchResult);
  const setBatchResult = useAppStore((s) => s.setBatchResult);
  const selectedCategory = useAppStore((s) => s.selectedCategory);

  const [previewOpen, setPreviewOpen] = useState(false);
  const [previewIndex, setPreviewIndex] = useState(0);
  const [zoomed, setZoomed] = useState(false);

  const [textEditorOpen, setTextEditorOpen] = useState(false);
  const [textEditorIndex, setTextEditorIndex] = useState(0);

  const [regeneratingIndex, setRegeneratingIndex] = useState<number | null>(null);

  useEffect(() => {
    if (!previewOpen) return;
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setPreviewOpen(false);
      } else if (e.key === "ArrowLeft") {
        setPreviewIndex((i) => {
          if (!batchResult) return i;
          const total =
            batchResult.mainImages.length +
            (batchResult.whiteBg ? 1 : 0) +
            batchResult.skuImages.length;
          return i > 0 ? i - 1 : total - 1;
        });
      } else if (e.key === "ArrowRight") {
        setPreviewIndex((i) => {
          if (!batchResult) return i;
          const total =
            batchResult.mainImages.length +
            (batchResult.whiteBg ? 1 : 0) +
            batchResult.skuImages.length;
          return i < total - 1 ? i + 1 : 0;
        });
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [previewOpen, batchResult]);

  useEffect(() => {
    setZoomed(false);
  }, [previewIndex, previewOpen]);

  if (!batchResult) return null;

  const allItems: ImageItem[] = [
    ...batchResult.mainImages.map((url, i) => ({
      url,
      label: `主图 ${i + 1}`,
    })),
    ...(batchResult.whiteBg
      ? [{ url: batchResult.whiteBg, label: "白底图" }]
      : []),
    ...batchResult.skuImages.map((url, i) => ({
      url,
      label: `SKU ${i + 1}`,
    })),
  ];

  const allUrls = allItems.map((item) => item.url);
  const allLabels = allItems.map((item) => item.label);

  const handleDownloadAll = async () => {
    if (allUrls.length === 0) return;
    try {
      const blob = await downloadZip(allUrls, allLabels);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `sku-images-${batchResult.batchId}.zip`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      console.error("Download failed:", err);
    }
  };

  const openPreview = (flatIndex: number) => {
    setPreviewIndex(flatIndex);
    setPreviewOpen(true);
  };

  const prevImage = () => {
    setPreviewIndex((i) => (i > 0 ? i - 1 : allItems.length - 1));
  };
  const nextImage = () => {
    setPreviewIndex((i) => (i < allItems.length - 1 ? i + 1 : 0));
  };

  const mainOffset = 0;
  const whiteOffset = batchResult.mainImages.length;
  const skuOffset = whiteOffset + (batchResult.whiteBg ? 1 : 0);

  const openTextEditor = (mainIndex: number) => {
    setTextEditorIndex(mainIndex);
    setTextEditorOpen(true);
  };

  const handleTextApply = (index: number, newUrl: string) => {
    const originals = batchResult.originalMainImages
      ? [...batchResult.originalMainImages]
      : [...batchResult.mainImages];
    const newMainImages = [...batchResult.mainImages];
    newMainImages[index] = newUrl;
    setBatchResult({
      ...batchResult,
      mainImages: newMainImages,
      originalMainImages: originals,
    });
  };

  const handleUndoText = (index: number) => {
    if (!batchResult.originalMainImages) return;
    const original = batchResult.originalMainImages[index];
    if (!original || original === batchResult.mainImages[index]) return;
    const newMainImages = [...batchResult.mainImages];
    newMainImages[index] = original;
    setBatchResult({
      ...batchResult,
      mainImages: newMainImages,
    });
  };

  const hasTextOverlay = (index: number): boolean => {
    if (!batchResult.originalMainImages) return false;
    return batchResult.originalMainImages[index] !== batchResult.mainImages[index];
  };

  const handleRegenerate = async (index: number) => {
    if (!batchResult.heroContext || regeneratingIndex !== null) return;
    setRegeneratingIndex(index);
    try {
      const result = await regenerateHero({
        scene_image_urls: batchResult.heroContext.sceneImageUrls,
        model_image_url: batchResult.heroContext.modelImageUrl,
        clothing_desc: batchResult.heroContext.clothingDesc,
        index,
      });
      const newUrl = getFullUrl(result.url);
      const newMainImages = [...batchResult.mainImages];
      newMainImages[index] = newUrl;
      const originals = batchResult.originalMainImages
        ? [...batchResult.originalMainImages]
        : [...batchResult.mainImages];
      originals[index] = newUrl;
      setBatchResult({
        ...batchResult,
        mainImages: newMainImages,
        originalMainImages: originals,
      });
    } catch (err) {
      console.error("Regenerate failed:", err);
    } finally {
      setRegeneratingIndex(null);
    }
  };

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <h3 className="text-sm font-semibold text-slate-700">
          生成结果 ({allItems.length} 张)
        </h3>
        <Button
          size="sm"
          variant="outline"
          onClick={handleDownloadAll}
          className="gap-1.5"
        >
          <PackageOpen className="w-4 h-4" />
          打包下载 ZIP
        </Button>
      </div>

      {/* Main images */}
      {batchResult.mainImages.length > 0 && (
        <Card className="shadow-sm">
          <CardContent className="p-4">
            <p className="text-sm font-medium text-slate-700 mb-3">
              主图 ({batchResult.mainImages.length} 张)
            </p>
            <div className="grid grid-cols-2 gap-4">
              {batchResult.mainImages.map((url, i) => (
                <div key={`main-${i}`} className="space-y-1.5">
                  <ImageCard
                    url={url}
                    label={`主图 ${i + 1}`}
                    onPreview={() => openPreview(mainOffset + i)}
                    onDownload={() =>
                      downloadSingleImage(url, `main_${i + 1}.jpg`)
                    }
                    isLoading={regeneratingIndex === i}
                  />
                  <div className="flex gap-1">
                    <button
                      onClick={() => openTextEditor(i)}
                      disabled={regeneratingIndex !== null}
                      className="flex-1 flex items-center justify-center gap-1 py-1 rounded-md text-[11px] text-indigo-600 bg-indigo-50 hover:bg-indigo-100 border border-indigo-200 transition-colors disabled:opacity-50"
                    >
                      <Type className="w-3 h-3" />
                      添加文案
                    </button>
                    {hasTextOverlay(i) && (
                      <button
                        onClick={() => handleUndoText(i)}
                        disabled={regeneratingIndex !== null}
                        className="flex items-center justify-center gap-1 px-2 py-1 rounded-md text-[11px] text-rose-600 bg-rose-50 hover:bg-rose-100 border border-rose-200 transition-colors disabled:opacity-50"
                      >
                        <Undo2 className="w-3 h-3" />
                        撤销文案
                      </button>
                    )}
                    {batchResult.heroContext && (
                      <button
                        onClick={() => handleRegenerate(i)}
                        disabled={regeneratingIndex !== null}
                        className="flex items-center justify-center gap-1 px-2 py-1 rounded-md text-[11px] text-amber-600 bg-amber-50 hover:bg-amber-100 border border-amber-200 transition-colors disabled:opacity-50"
                      >
                        {regeneratingIndex === i ? (
                          <Loader2 className="w-3 h-3 animate-spin" />
                        ) : (
                          <RefreshCw className="w-3 h-3" />
                        )}
                        {regeneratingIndex === i ? "重生中" : "重新生成"}
                      </button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          </CardContent>
        </Card>
      )}

      {/* White background */}
      {batchResult.whiteBg && (
        <Card className="shadow-sm">
          <CardContent className="p-4">
            <p className="text-sm font-medium text-slate-700 mb-3">白底图</p>
            <div className="max-w-[200px]">
              <ImageCard
                url={batchResult.whiteBg}
                label="白底图"
                onPreview={() => openPreview(whiteOffset)}
                onDownload={() =>
                  downloadSingleImage(batchResult.whiteBg!, "white_bg.jpg")
                }
              />
            </div>
          </CardContent>
        </Card>
      )}

      {/* SKU images */}
      {batchResult.skuImages.length > 0 && (
        <Card className="shadow-sm">
          <CardContent className="p-4">
            <p className="text-sm font-medium text-slate-700 mb-3">
              SKU 展示图 ({batchResult.skuImages.length} 张)
            </p>
            <div className="grid grid-cols-3 sm:grid-cols-5 gap-3">
              {batchResult.skuImages.map((url, i) => (
                <ImageCard
                  key={`sku-${i}`}
                  url={url}
                  label={`SKU ${i + 1}`}
                  onPreview={() => openPreview(skuOffset + i)}
                  onDownload={() =>
                    downloadSingleImage(url, `sku_${i + 1}.jpg`)
                  }
                />
              ))}
            </div>
          </CardContent>
        </Card>
      )}

      {/* Preview Dialog */}
      <Dialog open={previewOpen} onOpenChange={setPreviewOpen}>
        <DialogContent
          className="sm:max-w-3xl p-0 overflow-hidden bg-black/95"
          showCloseButton={false}
        >
          <DialogTitle className="sr-only">
            {allItems[previewIndex]?.label ?? "图片预览"}
          </DialogTitle>
          <button
            onClick={() => setPreviewOpen(false)}
            className="absolute top-3 right-3 z-10 text-white/70 hover:text-white transition-colors"
          >
            <X className="w-6 h-6" />
          </button>

          <div
            className={`relative aspect-square ${zoomed ? "overflow-auto cursor-zoom-out" : "cursor-zoom-in"}`}
            onClick={() => setZoomed((z) => !z)}
          >
            {allItems[previewIndex] && (
              <Image
                src={allItems[previewIndex].url}
                alt={allItems[previewIndex].label}
                fill
                className={`transition-transform duration-200 ${zoomed ? "scale-200 origin-top-left" : "object-contain"}`}
                style={zoomed ? { objectFit: "cover" } : undefined}
                unoptimized
              />
            )}
          </div>

          <div className="absolute inset-y-0 left-0 flex items-center">
            <button
              onClick={prevImage}
              className="ml-2 p-2 rounded-full bg-black/50 text-white/80 hover:text-white hover:bg-black/70 transition-colors"
            >
              <ChevronLeft className="w-5 h-5" />
            </button>
          </div>
          <div className="absolute inset-y-0 right-0 flex items-center">
            <button
              onClick={nextImage}
              className="mr-2 p-2 rounded-full bg-black/50 text-white/80 hover:text-white hover:bg-black/70 transition-colors"
            >
              <ChevronRight className="w-5 h-5" />
            </button>
          </div>

          <div className="absolute bottom-3 inset-x-0 text-center">
            <span className="text-sm text-white/80 bg-black/50 px-3 py-1 rounded-full">
              {allItems[previewIndex]?.label} ({previewIndex + 1}/
              {allItems.length})
            </span>
          </div>
        </DialogContent>
      </Dialog>

      {/* Per-image text editor dialog */}
      {batchResult.mainImages[textEditorIndex] && (
        <TextEditorDialog
          key={`text-editor-${textEditorIndex}-${textEditorOpen}`}
          open={textEditorOpen}
          onOpenChange={setTextEditorOpen}
          imageUrl={batchResult.mainImages[textEditorIndex]}
          imageIndex={textEditorIndex}
          category={(selectedCategory || "tops") as SkuCategory}
          onApply={handleTextApply}
        />
      )}
    </div>
  );
}
