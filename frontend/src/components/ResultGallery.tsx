"use client";

import { useState } from "react";
import Image from "next/image";
import { useAppStore } from "@/lib/store";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogTitle,
} from "@/components/ui/dialog";
import { downloadZip } from "@/lib/api";
import {
  Download,
  PackageOpen,
  ChevronLeft,
  ChevronRight,
  X,
  ZoomIn,
} from "lucide-react";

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

export function ResultGallery() {
  const batchResult = useAppStore((s) => s.batchResult);
  const [previewOpen, setPreviewOpen] = useState(false);
  const [previewIndex, setPreviewIndex] = useState(0);

  if (!batchResult) return null;

  // Build flat list for navigation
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

  const handleDownloadAll = async () => {
    if (allUrls.length === 0) return;
    try {
      const blob = await downloadZip(allUrls);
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

  // Compute flat index offset for each section
  const mainOffset = 0;
  const whiteOffset = batchResult.mainImages.length;
  const skuOffset = whiteOffset + (batchResult.whiteBg ? 1 : 0);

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
                <ImageCard
                  key={`main-${i}`}
                  url={url}
                  label={`主图 ${i + 1}`}
                  onPreview={() => openPreview(mainOffset + i)}
                  onDownload={() =>
                    downloadSingleImage(url, `main_${i + 1}.jpg`)
                  }
                />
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
          {/* Close button */}
          <button
            onClick={() => setPreviewOpen(false)}
            className="absolute top-3 right-3 z-10 text-white/70 hover:text-white transition-colors"
          >
            <X className="w-6 h-6" />
          </button>

          {/* Image */}
          <div className="relative aspect-square">
            {allItems[previewIndex] && (
              <Image
                src={allItems[previewIndex].url}
                alt={allItems[previewIndex].label}
                fill
                className="object-contain"
                unoptimized
              />
            )}
          </div>

          {/* Nav */}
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

          {/* Label */}
          <div className="absolute bottom-3 inset-x-0 text-center">
            <span className="text-sm text-white/80 bg-black/50 px-3 py-1 rounded-full">
              {allItems[previewIndex]?.label} ({previewIndex + 1}/
              {allItems.length})
            </span>
          </div>
        </DialogContent>
      </Dialog>
    </div>
  );
}

function ImageCard({
  url,
  label,
  onPreview,
  onDownload,
}: {
  url: string;
  label: string;
  onPreview: () => void;
  onDownload: () => void;
}) {
  return (
    <div className="group space-y-1.5">
      <div className="aspect-square relative rounded-lg overflow-hidden bg-slate-100 border border-slate-200 shadow-sm">
        <Image
          src={url}
          alt={label}
          fill
          className="object-contain"
          unoptimized
        />
        {/* Hover overlay */}
        <div className="absolute inset-0 bg-black/0 group-hover:bg-black/30 transition-colors flex items-center justify-center gap-2 opacity-0 group-hover:opacity-100">
          <button
            onClick={onPreview}
            className="p-2 rounded-full bg-white/90 text-slate-700 hover:bg-white transition-colors shadow"
          >
            <ZoomIn className="w-4 h-4" />
          </button>
          <button
            onClick={onDownload}
            className="p-2 rounded-full bg-white/90 text-slate-700 hover:bg-white transition-colors shadow"
          >
            <Download className="w-4 h-4" />
          </button>
        </div>
      </div>
      <p className="text-xs text-slate-500 text-center">{label}</p>
    </div>
  );
}
