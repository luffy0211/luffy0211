"use client";

import { AlertCircle, Inbox, Loader2 } from "lucide-react";
import { cn } from "@/lib/utils";

export function errorMessage(error: unknown, fallback = "加载失败，请刷新重试") {
  return error instanceof Error && error.message ? error.message : fallback;
}

export function LoadingState({
  label = "加载中",
  className,
}: {
  label?: string;
  className?: string;
}) {
  return (
    <div
      className={cn(
        "flex min-h-24 flex-col items-center justify-center gap-2 rounded-md border border-dashed border-border bg-secondary/30 px-4 py-8 text-xs text-muted-foreground",
        className,
      )}
    >
      <Loader2 className="h-5 w-5 animate-spin text-brand-500" />
      <span>{label}</span>
    </div>
  );
}

export function EmptyState({
  title,
  description,
  className,
}: {
  title: string;
  description?: string;
  className?: string;
}) {
  return (
    <div
      className={cn(
        "flex min-h-24 flex-col items-center justify-center gap-1 rounded-md border border-dashed border-border bg-secondary/30 px-4 py-8 text-center",
        className,
      )}
    >
      <Inbox className="h-5 w-5 text-slate-300" />
      <div className="text-xs font-medium text-slate-600">{title}</div>
      {description && (
        <div className="max-w-sm text-[11px] leading-relaxed text-muted-foreground">
          {description}
        </div>
      )}
    </div>
  );
}

export function ErrorState({
  title = "加载失败",
  error,
  description,
  className,
}: {
  title?: string;
  error?: unknown;
  description?: string;
  className?: string;
}) {
  return (
    <div
      className={cn(
        "flex min-h-24 items-start gap-3 rounded-md border border-red-200 bg-danger-bg px-4 py-4 text-danger",
        className,
      )}
    >
      <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
      <div className="min-w-0">
        <div className="text-sm font-medium">{title}</div>
        <div className="mt-1 break-words text-xs leading-relaxed">
          {description || errorMessage(error)}
        </div>
      </div>
    </div>
  );
}
