"use client";

import React from "react";
import Image from "next/image";
import { Download, ZoomIn, Loader2 } from "lucide-react";

export function ImageCard({
  url,
  label,
  onPreview,
  onDownload,
  isLoading,
}: {
  url: string;
  label: string;
  onPreview: () => void;
  onDownload: () => void;
  isLoading?: boolean;
}) {
  return (
    <div className="group space-y-1.5">
      <div className="aspect-square relative rounded-lg overflow-hidden bg-slate-100 border border-slate-200 shadow-sm hover:translate-y-[-2px] hover:shadow-lg transition-all duration-200">
        <Image
          src={url}
          alt={label}
          fill
          className={`object-contain transition-opacity ${isLoading ? "opacity-30" : ""}`}
          unoptimized
        />
        {isLoading && (
          <div className="absolute inset-0 flex items-center justify-center">
            <Loader2 className="w-8 h-8 text-amber-500 animate-spin" />
          </div>
        )}
        {!isLoading && (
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
        )}
      </div>
      <p className="text-xs text-slate-500 text-center">{label}</p>
    </div>
  );
}
