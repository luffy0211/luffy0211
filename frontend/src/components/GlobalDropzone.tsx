"use client";

import { useState, useCallback, useEffect } from "react";
import { UploadCloud } from "lucide-react";

interface GlobalDropzoneProps {
  onDrop: (files: File[]) => void;
  accept?: string[];
}

export function GlobalDropzone({ onDrop, accept }: GlobalDropzoneProps) {
  const [isDragOver, setIsDragOver] = useState(false);
  const dragCounter = { current: 0 };

  const handleDragEnter = useCallback((e: DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    dragCounter.current++;
    if (e.dataTransfer?.types.includes("Files")) {
      setIsDragOver(true);
    }
  }, []);

  const handleDragLeave = useCallback((e: DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    dragCounter.current--;
    if (dragCounter.current === 0) {
      setIsDragOver(false);
    }
  }, []);

  const handleDragOver = useCallback((e: DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
  }, []);

  const handleDrop = useCallback(
    (e: DragEvent) => {
      e.preventDefault();
      e.stopPropagation();
      dragCounter.current = 0;
      setIsDragOver(false);

      // Skip if the drop landed inside a react-dropzone area (it handles its own drop)
      const target = e.target as HTMLElement;
      if (target.closest("[data-rdk-dropzone], [role='presentation']")) {
        return;
      }

      const files = Array.from(e.dataTransfer?.files ?? []);
      if (files.length === 0) return;

      const filtered = accept
        ? files.filter((f) => accept.some((ext) => f.name.toLowerCase().endsWith(ext)))
        : files;

      if (filtered.length > 0) {
        onDrop(filtered);
      }
    },
    [onDrop, accept]
  );

  useEffect(() => {
    document.addEventListener("dragenter", handleDragEnter);
    document.addEventListener("dragleave", handleDragLeave);
    document.addEventListener("dragover", handleDragOver);
    document.addEventListener("drop", handleDrop);

    return () => {
      document.removeEventListener("dragenter", handleDragEnter);
      document.removeEventListener("dragleave", handleDragLeave);
      document.removeEventListener("dragover", handleDragOver);
      document.removeEventListener("drop", handleDrop);
    };
  }, [handleDragEnter, handleDragLeave, handleDragOver, handleDrop]);

  if (!isDragOver) return null;

  return (
    <div className="fixed inset-0 z-[100] bg-indigo-600/10 backdrop-blur-sm flex items-center justify-center pointer-events-none">
      <div className="bg-white dark:bg-slate-800 rounded-2xl border-2 border-dashed border-indigo-400 p-12 shadow-2xl flex flex-col items-center gap-4">
        <div className="w-16 h-16 rounded-full bg-indigo-100 dark:bg-indigo-900 flex items-center justify-center">
          <UploadCloud className="w-8 h-8 text-indigo-500" />
        </div>
        <p className="text-lg font-medium text-slate-700 dark:text-slate-200">
          放开以上传文件
        </p>
        <p className="text-sm text-slate-400">
          支持 JPG、PNG、WebP 图片文件
        </p>
      </div>
    </div>
  );
}
