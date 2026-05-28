"use client";

import { useState } from "react";
import { Sparkles } from "lucide-react";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { ScrollArea } from "@/components/ui/scroll-area";
import { applyTitle, optimizeTitle } from "@/lib/api/ai";
import { toast } from "@/lib/toast";
import { useQueryClient } from "@tanstack/react-query";
import type { Product } from "@/lib/types";

interface Props {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  selectedProducts: Product[];
  onSuccess?: () => void;
}

interface Result {
  id: number;
  original: string;
  optimized: string;
  loading: boolean;
  error?: string;
}

export function ProductTitleDialog({
  open,
  onOpenChange,
  selectedProducts,
  onSuccess,
}: Props) {
  const qc = useQueryClient();
  const [platform, setPlatform] = useState("xiaohongshu");
  const [results, setResults] = useState<Result[]>([]);
  const [submitting, setSubmitting] = useState(false);

  async function startOptimize() {
    const initial = selectedProducts.map((p) => ({
      id: p.id,
      original: p.title || "",
      optimized: "",
      loading: true,
    }));
    setResults(initial);
    for (const p of selectedProducts) {
      try {
        const data = await optimizeTitle(p.id, platform);
        setResults((prev) =>
          prev.map((r) =>
            r.id === p.id
              ? { ...r, optimized: data.optimized_title, loading: false }
              : r,
          ),
        );
      } catch (err) {
        setResults((prev) =>
          prev.map((r) =>
            r.id === p.id
              ? {
                  ...r,
                  loading: false,
                  error: err instanceof Error ? err.message : "优化失败",
                }
              : r,
          ),
        );
      }
    }
  }

  async function applyAll() {
    setSubmitting(true);
    let n = 0;
    for (const r of results) {
      if (!r.optimized) continue;
      try {
        await applyTitle(r.id, r.optimized);
        n++;
      } catch {
        /* skip */
      }
    }
    setSubmitting(false);
    if (n > 0) {
      toast.success(`已应用 ${n} 个标题`);
      qc.invalidateQueries({ queryKey: ["products"] });
      onOpenChange(false);
      setResults([]);
      onSuccess?.();
    } else {
      toast.error("没有可应用的标题");
    }
  }

  return (
    <Dialog
      open={open}
      onOpenChange={(v) => {
        onOpenChange(v);
        if (!v) setResults([]);
      }}
    >
      <DialogContent className="max-w-2xl">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <Sparkles className="h-4 w-4 text-brand-500" /> AI 标题优化
          </DialogTitle>
          <DialogDescription>共 {selectedProducts.length} 件，按平台风格改写</DialogDescription>
        </DialogHeader>

        <div className="space-y-3">
          <div className="flex items-end gap-2">
            <div className="flex-1">
              <Label>目标平台</Label>
              <Select value={platform} onValueChange={setPlatform}>
                <SelectTrigger className="mt-1.5">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="xiaohongshu">小红书</SelectItem>
                  <SelectItem value="doudian">抖音/抖店</SelectItem>
                  <SelectItem value="qianniu">千牛/淘宝</SelectItem>
                </SelectContent>
              </Select>
            </div>
            <Button size="sm" onClick={startOptimize}>
              开始优化
            </Button>
          </div>

          {results.length > 0 && (
            <ScrollArea className="h-72 rounded-md border border-border">
              <ul className="divide-y divide-border">
                {results.map((r) => (
                  <li key={r.id} className="px-3 py-2 space-y-1">
                    <div className="text-[11px] text-slate-400">原标题</div>
                    <div className="text-xs text-slate-600 break-all">
                      {r.original || "(无标题)"}
                    </div>
                    <div className="text-[11px] text-slate-400 mt-1">优化标题</div>
                    {r.loading ? (
                      <div className="flex items-center gap-2 text-xs text-brand-500">
                        <div className="h-3 w-3 animate-spin rounded-full border-2 border-brand-500 border-t-transparent" />
                        分析中…
                      </div>
                    ) : r.optimized ? (
                      <div className="text-sm font-medium text-brand-700">{r.optimized}</div>
                    ) : (
                      <div className="text-xs text-danger">{r.error || "优化失败"}</div>
                    )}
                  </li>
                ))}
              </ul>
            </ScrollArea>
          )}
        </div>

        <DialogFooter>
          <Button variant="outline" size="sm" onClick={() => onOpenChange(false)}>
            取消
          </Button>
          <Button
            size="sm"
            onClick={applyAll}
            disabled={submitting || results.every((r) => !r.optimized)}
          >
            {submitting ? "应用中…" : "批量应用"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
