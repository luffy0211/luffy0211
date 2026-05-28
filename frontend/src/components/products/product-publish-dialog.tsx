"use client";

import { useState } from "react";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Label } from "@/components/ui/label";
import { Input } from "@/components/ui/input";
import { Badge } from "@/components/ui/badge";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { usePlatforms } from "@/hooks/use-platforms";
import { useShopAccounts } from "@/hooks/use-shop-accounts";
import { useCreateUploadTask } from "@/hooks/use-tasks";
import { toast } from "@/lib/toast";
import { cn } from "@/lib/utils";

const PUBLISHABLE = ["shipinhao", "xiaohongshu", "xhs", "doudian", "qianniu", "pinduoduo"];

export function ProductPublishDialog({
  open,
  onOpenChange,
  productIds,
  onSuccess,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  productIds: number[];
  onSuccess?: () => void;
}) {
  const { data: platforms } = usePlatforms();
  const { data: shopAccounts } = useShopAccounts("doudian");
  const createTask = useCreateUploadTask();

  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [accountId, setAccountId] = useState<string>("");
  const [autoPricing, setAutoPricing] = useState(false);
  const [autoTitle, setAutoTitle] = useState(false);
  const [scheduleMode, setScheduleMode] = useState("immediate");
  const [scheduledAt, setScheduledAt] = useState("");

  const togglePlatform = (code: string) => {
    setSelected((prev) => {
      const next = new Set(prev);
      if (next.has(code)) next.delete(code);
      else next.add(code);
      return next;
    });
  };

  const handleSubmit = async () => {
    if (selected.size === 0) return;
    try {
      await createTask.mutateAsync({
        product_ids: productIds,
        platforms: Array.from(selected),
        account_ids: accountId ? { doudian: Number(accountId) } : undefined,
        schedule_type: scheduleMode,
        ...(scheduleMode === "once" ? { scheduled_at: scheduledAt } : {}),
        auto_pricing: autoPricing,
        auto_title: autoTitle,
      });
      toast.success("上架任务已创建");
      onOpenChange(false);
      setSelected(new Set());
      setAutoPricing(false);
      setAutoTitle(false);
      onSuccess?.();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "创建任务失败");
    }
  };

  const list = (platforms || []).filter((p) => PUBLISHABLE.includes(p.code));

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-md">
        <DialogHeader>
          <DialogTitle>配置上架任务</DialogTitle>
          <DialogDescription>已选 {productIds.length} 件商品</DialogDescription>
        </DialogHeader>

        <div className="space-y-4">
          <div>
            <Label>目标分发平台（多选）</Label>
            <div className="mt-2 grid grid-cols-2 gap-2">
              {list.map((p) => {
                const disabled = !p.login_active;
                const checked = selected.has(p.code);
                return (
                  <label
                    key={p.code}
                    className={cn(
                      "flex items-center gap-2 rounded-md border px-3 py-2 text-sm transition-colors",
                      disabled
                        ? "border-border bg-secondary text-slate-400 cursor-not-allowed"
                        : checked
                        ? "border-brand-500 bg-brand-50 text-brand-700 cursor-pointer"
                        : "border-border bg-card cursor-pointer hover:bg-secondary",
                    )}
                  >
                    <Checkbox
                      checked={checked}
                      disabled={disabled}
                      onCheckedChange={() => !disabled && togglePlatform(p.code)}
                    />
                    <span className="flex-1">{p.name}</span>
                    {disabled && (
                      <Badge tone="danger" className="text-[10px]">未登录</Badge>
                    )}
                  </label>
                );
              })}
            </div>
          </div>

          {selected.has("doudian") && shopAccounts && shopAccounts.length > 0 && (
            <div>
              <Label>抖店账号</Label>
              <Select value={accountId} onValueChange={setAccountId}>
                <SelectTrigger className="mt-1.5">
                  <SelectValue placeholder="选择账号" />
                </SelectTrigger>
                <SelectContent>
                  {shopAccounts.map((s) => (
                    <SelectItem key={s.id} value={String(s.id)}>
                      {s.account_name}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
          )}

          <div className="space-y-2">
            <label className="flex items-start gap-2 text-sm">
              <Checkbox
                checked={autoPricing}
                onCheckedChange={(c) => setAutoPricing(!!c)}
              />
              <div>
                <div className="font-medium text-slate-700">自动定价</div>
                <div className="text-xs text-slate-400">按平台规则计算（.9 尾数）</div>
              </div>
            </label>
            <label className="flex items-start gap-2 text-sm">
              <Checkbox
                checked={autoTitle}
                onCheckedChange={(c) => setAutoTitle(!!c)}
              />
              <div>
                <div className="font-medium text-slate-700">自动 AI 优化标题</div>
                <div className="text-xs text-slate-400">视觉模型识别并按平台风格改写</div>
              </div>
            </label>
          </div>

          <div>
            <Label>执行调度</Label>
            <div className="mt-1.5 flex gap-2">
              <Select value={scheduleMode} onValueChange={setScheduleMode}>
                <SelectTrigger className="flex-1">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="immediate">立即上架</SelectItem>
                  <SelectItem value="once">定时上架</SelectItem>
                </SelectContent>
              </Select>
              {scheduleMode === "once" && (
                <Input
                  type="datetime-local"
                  className="flex-1"
                  value={scheduledAt}
                  onChange={(e) => setScheduledAt(e.target.value)}
                />
              )}
            </div>
          </div>
        </div>

        <DialogFooter>
          <Button variant="outline" size="sm" onClick={() => onOpenChange(false)}>
            取消
          </Button>
          <Button
            size="sm"
            onClick={handleSubmit}
            disabled={selected.size === 0 || createTask.isPending}
          >
            {createTask.isPending ? "提交中…" : "确认上架"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
