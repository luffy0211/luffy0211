"use client";

import { useCallback } from "react";
import { useDropzone } from "react-dropzone";
import { useAppStore } from "@/lib/store";
import { UploadCloud } from "lucide-react";
import type { SkuItem } from "@/types";

export function SkuUploader() {
  const addSku = useAppStore((s) => s.addSku);

  const onDrop = useCallback(
    (acceptedFiles: File[]) => {
      acceptedFiles.forEach((file) => {
        const sku: SkuItem = {
          id: `sku-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
          file,
          previewUrl: URL.createObjectURL(file),
          gender: "female",
          category: "tops",
          status: "pending",
          progress: 0,
        };
        addSku(sku);
      });
    },
    [addSku]
  );

  const { getRootProps, getInputProps, isDragActive } = useDropzone({
    onDrop,
    accept: { "image/*": [".jpg", ".jpeg", ".png", ".webp"] },
    multiple: true,
  });

  return (
    <div
      {...getRootProps()}
      className={`group relative rounded-xl border-2 border-dashed p-10 text-center cursor-pointer transition-all duration-200 ${
        isDragActive
          ? "border-indigo-400 bg-indigo-50 scale-[1.01]"
          : "border-slate-300 hover:border-indigo-300 hover:bg-slate-50"
      }`}
    >
      <input {...getInputProps()} />
      <div className="flex flex-col items-center gap-3">
        <div
          className={`flex items-center justify-center w-14 h-14 rounded-full transition-colors ${
            isDragActive
              ? "bg-indigo-100 text-indigo-600"
              : "bg-slate-100 text-slate-400 group-hover:bg-indigo-50 group-hover:text-indigo-500"
          }`}
        >
          <UploadCloud className="w-7 h-7" />
        </div>
        <div>
          <p className="text-base font-medium text-slate-700">
            {isDragActive ? "放开以上传" : "拖拽 SKU 图片到这里"}
          </p>
          <p className="text-sm text-slate-400 mt-1">
            支持 JPG、PNG、WebP，可同时上传多张
          </p>
        </div>
      </div>
    </div>
  );
}
