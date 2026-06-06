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
import { activeAccountsForPlatform } from "@/lib/platform-login";
import { toast } from "@/lib/toast";
import { cn } from "@/lib/utils";

const PUBLISHABLE = ["shipinhao", "xiaohongshu", "xhs", "doudian", "qianniu", "pinduoduo"];

function accKey(a: { id: number }): string {
  return String(a.id);
}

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
  const { data: shopAccounts } = useShopAccounts();
  const createTask = useCreateUploadTask();

  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [selectedKeys, setSelectedKeys] = useState<Record<string, string>>({});
  const [autoPricing, setAutoPricing] = useState(false);
  const [autoTitle, setAutoTitle] = useState(false);
  const [scheduleMode, setScheduleMode] = useState("immediate");
  const [scheduledAt, setScheduledAt] = useState("");
  const [runInBackground, setRunInBackground] = useState(false);
  const selectedAllLoggedIn =
    selected.size > 0 &&
    Array.from(selected).every((code) => {
      const activeAccounts = activeAccountsForPlatform(shopAccounts, code, "listing");
      const selectedKey = selectedKeys[code];
      if (activeAccounts.length === 0) return false;
      if (!selectedKey) return false;
      return activeAccounts.some((account) => account.id === Number(selectedKey));
    });

  const togglePlatform = (code: string) => {
    setSelected((prev) => {
      const next = new Set(prev);
      if (next.has(code)) {
        next.delete(code);
        setSelectedKeys((prev) => { const n = { ...prev }; delete n[code]; return n; });
      } else next.add(code);
      return next;
    });
  };

  const handleSubmit = async () => {
    if (selected.size === 0) return;
    try {
      const accountIds: Record<string, number> = {};
      const accounts = shopAccounts ?? [];

      for (const pcode of selected) {
        const key = selectedKeys[pcode];
        const activeAccounts = activeAccountsForPlatform(accounts, pcode, "listing");
        if (!key) {
          toast.error("请选择每个平台的店铺账号");
          return;
        }
        const selectedId = Number(key || 0);
        const selectedAccount = activeAccounts.find((item) => item.id === selectedId);
        const account = selectedAccount;
        if (!account) {
          toast.error("所选店铺登录态已失效，请重新选择");
          return;
        }
        accountIds[pcode] = account.id;
      }

      await createTask.mutateAsync({
        product_ids: productIds,
        platforms: Array.from(selected),
        account_ids: Object.keys(accountIds).length > 0 ? accountIds : undefined,
        schedule_type: scheduleMode,
        ...(scheduleMode === "once" ? { scheduled_at: scheduledAt } : {}),
        browser_mode: runInBackground ? "hidden" : "foreground",
        auto_pricing: autoPricing,
        auto_title: autoTitle,
      });
      toast.success("上架任务已创建");
      onOpenChange(false);
      setSelected(new Set());
      setSelectedKeys({});
      setAutoPricing(false);
      setAutoTitle(false);
      setRunInBackground(false);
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
                const disabled = activeAccountsForPlatform(shopAccounts, p.code, "listing").length === 0;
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

          {shopAccounts && shopAccounts.length > 0 && Array.from(selected).map((platformCode) => {
            const platformAccounts = activeAccountsForPlatform(shopAccounts, platformCode, "listing");
            if (platformAccounts.length === 0) return null;
            const platformName = list.find((p) => p.code === platformCode)?.name || platformCode;
            return (
              <div key={platformCode}>
                <Label>{platformName} 店铺</Label>
                <Select
                  value={selectedKeys[platformCode] || ""}
                  onValueChange={(v) => {
                    if (!v) {
                      setSelectedKeys((prev) => { const n = { ...prev }; delete n[platformCode]; return n; });
                    } else {
                      setSelectedKeys((prev) => ({ ...prev, [platformCode]: v }));
                    }
                  }}
                >
                  <SelectTrigger className="mt-1.5">
                    <SelectValue placeholder="选择店铺" />
                  </SelectTrigger>
                  <SelectContent>
                    {platformAccounts.map((s) => (
                      <SelectItem key={accKey(s)} value={accKey(s)}>
                        {s.account_name}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
            );
          })}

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
          <label className="flex items-center gap-2 text-xs text-slate-600">
            <Checkbox checked={runInBackground} onCheckedChange={(c) => setRunInBackground(!!c)} />
            后台执行
            <Badge tone={runInBackground ? "muted" : "warning"} className="ml-1">
              {runInBackground ? "后台执行" : "前台运行"}
            </Badge>
          </label>
        </div>

        <DialogFooter>
          <Button variant="outline" size="sm" onClick={() => onOpenChange(false)}>
            取消
          </Button>
          <Button
            size="sm"
            onClick={handleSubmit}
            disabled={!selectedAllLoggedIn || createTask.isPending}
          >
            {createTask.isPending ? "提交中…" : "确认上架"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
