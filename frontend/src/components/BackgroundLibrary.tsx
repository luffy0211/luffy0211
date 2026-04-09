"use client";

import { useCallback, useState } from "react";
import Image from "next/image";
import { useDropzone } from "react-dropzone";
import { useAppStore } from "@/lib/store";
import { uploadFile, getFullUrl } from "@/lib/api";
import { ImageIcon, Check, UploadCloud } from "lucide-react";
import type { BackgroundItem } from "@/types";

export function BackgroundLibrary() {
  const backgrounds = useAppStore((s) => s.backgrounds);
  const selectedBgId = useAppStore((s) => s.selectedBgId);
  const addBackground = useAppStore((s) => s.addBackground);
  const selectBackground = useAppStore((s) => s.selectBackground);

  const [isUploading, setIsUploading] = useState(false);

  const onDrop = useCallback(
    async (acceptedFiles: File[]) => {
      setIsUploading(true);
      try {
        for (const file of acceptedFiles) {
          const result = await uploadFile(file, "backgrounds");
          const bg: BackgroundItem = {
            id: `bg-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
            url: result.url,
            label: file.name.replace(/\.[^.]+$/, ""),
            category: "custom",
            isPreset: false,
          };
          addBackground(bg);
        }
      } catch (err) {
        console.error("Background upload failed:", err);
      } finally {
        setIsUploading(false);
      }
    },
    [addBackground]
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
            const isSelected = selectedBgId === bg.id;
            return (
              <div
                key={bg.id}
                className={`relative rounded-lg overflow-hidden cursor-pointer border-2 transition-all duration-200 hover:scale-[1.05] ${
                  isSelected
                    ? "border-indigo-500 ring-2 ring-indigo-200 shadow-md"
                    : "border-slate-200 hover:border-indigo-300"
                }`}
                onClick={() => selectBackground(bg.id)}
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
                </div>
                <div className="absolute bottom-0 inset-x-0 bg-gradient-to-t from-black/60 to-transparent p-1">
                  <p className="text-[10px] text-white truncate text-center">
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
            {isUploading ? "上传中..." : "上传场景参考图"}
          </p>
        </div>
      </div>
    </div>
  );
}
