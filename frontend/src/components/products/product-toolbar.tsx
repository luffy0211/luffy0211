"use client";

import { Search, DollarSign, Sparkles, Send, Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";

interface Props {
  search: string;
  onSearch: (s: string) => void;
  source: string;
  onSource: (s: string) => void;
  status: string;
  onStatus: (s: string) => void;
  total: number;
  selectedCount: number;
  onPublish: () => void;
  onPricing: () => void;
  onTitleOptimize: () => void;
  onBatchDelete: () => void;
}

export function ProductToolbar({
  search,
  onSearch,
  source,
  onSource,
  status,
  onStatus,
  total,
  selectedCount,
  onPublish,
  onPricing,
  onTitleOptimize,
  onBatchDelete,
}: Props) {
  return (
    <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
      <div className="flex flex-wrap items-center gap-2">
        <div className="relative w-48">
          <Search className="absolute left-2.5 top-2 h-4 w-4 text-slate-400" />
          <Input
            value={search}
            onChange={(e) => onSearch(e.target.value)}
            placeholder="搜索商品标题…"
            className="pl-8"
          />
        </div>
        <Select value={source || "all"} onValueChange={(v) => onSource(v === "all" ? "" : v)}>
          <SelectTrigger className="w-28">
            <SelectValue placeholder="来源" />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all">全部来源</SelectItem>
            <SelectItem value="tmall">天猫</SelectItem>
            <SelectItem value="taobao">淘宝</SelectItem>
            <SelectItem value="3e3e">3e3e</SelectItem>
          </SelectContent>
        </Select>
        <Select value={status || "all"} onValueChange={(v) => onStatus(v === "all" ? "" : v)}>
          <SelectTrigger className="w-28">
            <SelectValue placeholder="状态" />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all">全部状态</SelectItem>
            <SelectItem value="pending">待处理</SelectItem>
            <SelectItem value="listed">已上架</SelectItem>
            <SelectItem value="delisted">已下架</SelectItem>
          </SelectContent>
        </Select>
        <span className="text-xs text-slate-500 ml-1">共 {total} 条</span>
      </div>

      <div className="flex items-center gap-2">
        <Button
          variant="outline"
          size="sm"
          disabled={selectedCount === 0}
          onClick={onPricing}
        >
          <DollarSign className="h-3.5 w-3.5" /> 定价
        </Button>
        <Button
          variant="outline"
          size="sm"
          disabled={selectedCount === 0}
          onClick={onTitleOptimize}
        >
          <Sparkles className="h-3.5 w-3.5" /> AI 标题
        </Button>
        <Button
          variant="outline"
          size="sm"
          disabled={selectedCount === 0}
          onClick={onBatchDelete}
          className="text-danger hover:text-danger hover:bg-danger-bg"
        >
          <Trash2 className="h-3.5 w-3.5" /> 删除
        </Button>
        <Button size="sm" disabled={selectedCount === 0} onClick={onPublish}>
          <Send className="h-3.5 w-3.5" /> 上架
        </Button>
      </div>
    </div>
  );
}
