"use client";

import { useCallback, useState } from "react";
import Image from "next/image";
import { useDropzone } from "react-dropzone";
import { useAppStore } from "@/lib/store";
import { uploadFile, splitScene, getFullUrl } from "@/lib/api";
import { toast } from "@/lib/toast";
import {
  Dialog,
  DialogContent,
  DialogTitle,
} from "@/components/ui/dialog";
import { ImageIcon, Check, UploadCloud, Loader2, Scissors, ZoomIn, X } from "lucide-react";
import type { BackgroundItem } from "@/types";

export function BackgroundLibrary() {
  const backgrounds = useAppStore((s) => s.backgrounds);
  const selectedBgIds = useAppStore((s) => s.selectedBgIds);
  const addBackground = useAppStore((s) => s.addBackground);
  const addBackgrounds = useAppStore((s) => s.addBackgrounds);
  const toggleBackground = useAppStore((s) => s.toggleBackground);

  const [isUploading, setIsUploading] = useState(false);
  const [isSplitting, setIsSplitting] = useState(false);
  const [previewBg, setPreviewBg] = useState<BackgroundItem | null>(null);

  const onDrop = useCallback(
    async (acceptedFiles: File[]) => {
      setIsUploading(true);
      try {
        for (const file of acceptedFiles) {
          console.log(`[BackgroundLibrary] Uploading ${file.name}, size: ${(file.size / 1024).toFixed(0)}KB`);
          const result = await uploadFile(file, "backgrounds");
          console.log(`[BackgroundLibrary] Upload success:`, result);
          const parentId = `bg-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
          const label = file.name.replace(/\.[^.]+$/, "");

          // 添加原图
          const bg: BackgroundItem = {
            id: parentId,
            url: result.url,
            label: label + " (完整)",
            category: "custom",
            isPreset: false,
            sceneGroupId: parentId,
          };
          addBackground(bg);

          // 自动裁切子场景
          setIsSplitting(true);
          try {
            const splitResult = await splitScene({
              image_url: result.url,
              parent_id: parentId,
              parent_label: label,
            });
            if (splitResult.crops.length > 0) {
              const cropBgs: BackgroundItem[] = splitResult.crops.map((crop) => ({
                id: crop.id,
                url: crop.url,
                label: crop.label,
                category: "custom",
                isPreset: false,
                parentId: parentId,
                sceneGroupId: parentId,
                isCrop: true,
              }));
              addBackgrounds(cropBgs);
            }
          } catch (err) {
            console.error("Scene split failed:", err);
            toast.error(`裁切失败: ${err instanceof Error ? err.message : String(err)}`);
          } finally {
            setIsSplitting(false);
          }
        }
      } catch (err) {
        console.error("Background upload failed:", err);
        toast.error(`场景图上传失败: ${err instanceof Error ? err.message : String(err)}`);
      } finally {
        setIsUploading(false);
      }
    },
    [addBackground, addBackgrounds]
  );

  const { getRootProps, getInputProps, isDragActive } = useDropzone({
    onDrop,
    accept: { "image/*": [".jpg", ".jpeg", ".png", ".webp"] },
    multiple: true,
    noClick: false,
  });

  return (
    <div className="space-y-3">
      <div className="flex items-center gap-2">
        <ImageIcon className="w-4 h-4 text-indigo-500" />
        <h3 className="text-sm font-semibold text-slate-700">场景参考图</h3>
      </div>

      {backgrounds.length > 0 && (
        <div className="grid grid-cols-3 gap-2">
          {backgrounds.map((bg) => {
            const isSelected = selectedBgIds.includes(bg.id);
            return (
              <div
                key={bg.id}
                className={`group relative rounded-lg overflow-hidden cursor-pointer border-2 transition-all duration-200 hover:scale-[1.05] ${
                  isSelected
                    ? "border-indigo-500 ring-2 ring-indigo-200 shadow-md"
                    : bg.isCrop
                      ? "border-dashed border-slate-300 hover:border-indigo-300"
                      : "border-slate-200 hover:border-indigo-300"
                }`}
                onClick={() => toggleBackground(bg.id)}
              >
                <div className="aspect-square relative bg-slate-100">
                  <Image
                    src={getFullUrl(bg.url)}
                    alt={bg.label}
                    fill
                    className="object-cover"
                    unoptimized
                  />
                  {isSelected && (
                    <div className="absolute inset-0 bg-indigo-500/15" />
                  )}
                  {/* Zoom button */}
                  <button
                    onClick={(e) => {
                      e.stopPropagation();
                      setPreviewBg(bg);
                    }}
                    className="absolute top-0.5 left-0.5 bg-black/40 text-white rounded-full p-0.5 opacity-0 group-hover:opacity-100 hover:bg-black/60 transition-opacity"
                  >
                    <ZoomIn className="w-3 h-3" />
                  </button>
                </div>
                <div className="absolute bottom-0 inset-x-0 bg-gradient-to-t from-black/60 to-transparent p-1">
                  <p className="text-[10px] text-white truncate text-center">
                    {bg.isCrop && <Scissors className="w-2.5 h-2.5 inline mr-0.5" />}
                    {bg.label}
                  </p>
                </div>
                {isSelected && (
                  <div className="absolute top-0.5 right-0.5 bg-indigo-500 text-white w-4 h-4 flex items-center justify-center rounded-full">
                    <Check className="w-2.5 h-2.5" />
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}

      {isSplitting && (
        <div className="flex items-center gap-1.5 text-xs text-indigo-600">
          <Loader2 className="w-3 h-3 animate-spin" />
          <span>正在裁切子场景...</span>
        </div>
      )}

      {backgrounds.length === 0 && (
        <p className="text-xs text-slate-400">还没有场景图，请上传</p>
      )}

      <div
        {...getRootProps()}
        className={`rounded-lg border-2 border-dashed p-3 text-center cursor-pointer transition-all duration-200 ${
          isDragActive
            ? "border-indigo-400 bg-indigo-50"
            : "border-slate-300 hover:border-indigo-300 hover:bg-slate-50"
        }`}
      >
        <input {...getInputProps()} />
        <div className="flex items-center justify-center gap-2">
          <UploadCloud className="w-4 h-4 text-slate-400" />
          <p className="text-xs text-slate-500">
            {isUploading ? "上传中..." : "上传场景参考图（大场景自动裁切）"}
          </p>
        </div>
      </div>

      {/* Preview Dialog */}
      <Dialog open={!!previewBg} onOpenChange={(open) => !open && setPreviewBg(null)}>
        <DialogContent className="sm:max-w-2xl p-0 overflow-hidden bg-black/95" showCloseButton={false}>
          <DialogTitle className="sr-only">
            {previewBg?.label ?? "预览"}
          </DialogTitle>
          <button
            onClick={() => setPreviewBg(null)}
            className="absolute top-3 right-3 z-10 text-white/70 hover:text-white transition-colors"
          >
            <X className="w-6 h-6" />
          </button>
          {previewBg && (
            <div className="relative aspect-square">
              <Image
                src={getFullUrl(previewBg.url)}
                alt={previewBg.label}
                fill
                className="object-contain"
                unoptimized
              />
            </div>
          )}
          {previewBg && (
            <div className="absolute bottom-3 inset-x-0 text-center">
              <span className="text-sm text-white/80 bg-black/50 px-3 py-1 rounded-full">
                {previewBg.label}
              </span>
            </div>
          )}
        </DialogContent>
      </Dialog>
    </div>
  );
}
