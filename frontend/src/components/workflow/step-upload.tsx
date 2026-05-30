"use client";

import { useState } from "react";
import { Send, Loader2, Store, Package, CheckCircle2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Label } from "@/components/ui/label";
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
import { createShopAccount } from "@/lib/api/shop-accounts";
import { toast } from "@/lib/toast";
import { cn } from "@/lib/utils";

const PLATFORM_LABELS: Record<string, string> = {
  doudian: "抖店",
  xhs: "小红书",
  xiaohongshu: "小红书",
  shipinhao: "视频号",
  qianniu: "千牛",
  pinduoduo: "拼多多",
};

const PUBLISHABLE = ["shipinhao", "xhs", "doudian", "qianniu", "pinduoduo"];

const PLATFORM_COLORS: Record<string, string> = {
  shipinhao: "bg-green-500",
  xhs: "bg-red-500",
  doudian: "bg-slate-800",
  qianniu: "bg-orange-500",
  pinduoduo: "bg-red-600",
};

function accKey(a: { id: number; account_name: string; platform_code: string }): string {
  return a.id !== 0 ? String(a.id) : `v:${a.platform_code}:${a.account_name}`;
}

function parseAccKey(key: string): { id: number; platform_code: string; account_name: string } | null {
  if (key.startsWith("v:")) {
    const parts = key.split(":");
    if (parts.length >= 3) {
      return { id: 0, platform_code: parts[1], account_name: parts.slice(2).join(":") };
    }
    return null;
  }
  const num = Number(key);
  if (isNaN(num)) return null;
  return { id: num, platform_code: "", account_name: "" };
}

interface StepUploadProps {
  productIds: number[];
  onSuccess: () => void;
}

export function StepUpload({ productIds, onSuccess }: StepUploadProps) {
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [selectedKeys, setSelectedKeys] = useState<Record<string, string>>({});
  const [autoPricing, setAutoPricing] = useState(false);
  const [autoTitle, setAutoTitle] = useState(false);
  const [schedule, setSchedule] = useState<"immediate" | "once">("immediate");
  const [scheduledAt, setScheduledAt] = useState("");

  const { data: platforms } = usePlatforms();
  const { data: shopAccounts } = useShopAccounts();
  const createTask = useCreateUploadTask();

  const list = (platforms || []).filter((p) => PUBLISHABLE.includes(p.code));

  function toggle(code: string) {
    setSelected((prev) => {
      const n = new Set(prev);
      if (n.has(code)) {
        n.delete(code);
        setSelectedKeys((prev) => { const a = { ...prev }; delete a[code]; return a; });
      } else n.add(code);
      return n;
    });
  }

  async function submit() {
    if (selected.size === 0) return toast.error("请至少选择一个平台");
    try {
      const accountIds: Record<string, number> = {};

      for (const [pcode, key] of Object.entries(selectedKeys)) {
        const parsed = parseAccKey(key);
        if (!parsed) continue;
        if (parsed.id > 0) {
          accountIds[pcode] = parsed.id;
        } else {
          const created = await createShopAccount(parsed.platform_code, parsed.account_name);
          accountIds[pcode] = created.id;
        }
      }

      await createTask.mutateAsync({
        product_ids: productIds,
        platforms: [...selected],
        account_ids: Object.keys(accountIds).length > 0 ? accountIds : undefined,
        schedule_type: schedule,
        scheduled_at: schedule === "once" ? scheduledAt : undefined,
        auto_pricing: autoPricing,
        auto_title: autoTitle,
      });
      toast.success(`上架任务已创建，共 ${productIds.length} 件商品`);
      onSuccess();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "创建失败");
    }
  }

  return (
    <div className="animate-fade-in-up space-y-4">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-3">
          <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-brand-500 to-brand-700 flex items-center justify-center">
            <Send className="w-4 h-4 text-white" />
          </div>
          <div>
            <h2 className="text-base font-semibold text-slate-800">第三步：上架</h2>
            <p className="text-xs text-muted-foreground mt-0.5">
              已选择 {productIds.length} 件商品，选平台和店铺后一键上架
            </p>
          </div>
        </div>
        <Button size="sm" onClick={submit} disabled={createTask.isPending || selected.size === 0}>
          {createTask.isPending ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Send className="w-3.5 h-3.5" />}
          {createTask.isPending ? "创建中…" : "确认上架"}
        </Button>
      </div>

      {/* Platform selection */}
      <div className="rounded-lg border border-border bg-card p-5">
        <h3 className="text-sm font-semibold text-slate-700 mb-3 flex items-center gap-2">
          <Store className="w-4 h-4 text-brand-500" />
          目标平台
        </h3>

        {list.length === 0 ? (
          <p className="text-xs text-slate-400 py-4 text-center">暂无可用平台</p>
        ) : (
          <div className="grid grid-cols-2 md:grid-cols-3 gap-3">
            {list.map((p) => {
              const checked = selected.has(p.code);
              const disabled = !p.login_active;
              return (
                <label
                  key={p.code}
                  className={cn(
                    "relative flex items-center gap-3 rounded-xl border p-3 cursor-pointer transition-all",
                    disabled && "cursor-not-allowed opacity-50",
                    checked && !disabled
                      ? "border-brand-500 bg-brand-50 ring-1 ring-brand-200"
                      : "border-border bg-card hover:bg-secondary/50",
                  )}
                >
                  <Checkbox
                    checked={checked}
                    disabled={disabled}
                    onCheckedChange={() => !disabled && toggle(p.code)}
                  />
                  <div className="flex items-center gap-2 min-w-0">
                    <div className={cn("w-6 h-6 rounded flex items-center justify-center text-white text-[10px] font-bold shrink-0", PLATFORM_COLORS[p.code] || "bg-slate-500")}>
                      {PLATFORM_LABELS[p.code]?.charAt(0) || p.code.charAt(0)}
                    </div>
                    <div className="min-w-0">
                      <p className="text-sm font-medium text-slate-700 truncate">
                        {PLATFORM_LABELS[p.code] || p.code}
                      </p>
                      <p className="text-[11px] text-slate-400">
                        {p.login_active ? "已登录" : "未登录"}
                      </p>
                    </div>
                  </div>
                </label>
              );
            })}
          </div>
        )}

        {/* Per-platform account selectors */}
        {shopAccounts && shopAccounts.length > 0 && Array.from(selected).map((platformCode) => {
          const platformAccounts = shopAccounts.filter((s) => s.platform_code === platformCode);
          if (platformAccounts.length === 0) return null;
          return (
            <div key={platformCode} className="mt-4 pt-4 border-t border-border">
              <Label className="text-xs">{PLATFORM_LABELS[platformCode] || platformCode} 店铺</Label>
              <Select
                value={selectedKeys[platformCode] || ""}
                onValueChange={(v) => {
                  if (!v) {
                    setSelectedKeys((prev) => { const a = { ...prev }; delete a[platformCode]; return a; });
                  } else {
                    setSelectedKeys((prev) => ({ ...prev, [platformCode]: v }));
                  }
                }}
              >
                <SelectTrigger className="mt-1.5 max-w-xs">
                  <SelectValue placeholder="选择店铺" />
                </SelectTrigger>
                <SelectContent>
                  {platformAccounts.map((a) => (
                    <SelectItem key={accKey(a)} value={accKey(a)}>
                      {a.account_name}
                      {a.login_active ? " ✓" : " (未登录)"}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
          );
        })}
      </div>

      {/* Options */}
      <div className="rounded-lg border border-border bg-card p-5 space-y-3">
        <div className="flex items-center gap-2">
          <Checkbox
            id="auto-pricing"
            checked={autoPricing}
            onCheckedChange={(c) => setAutoPricing(!!c)}
          />
          <Label htmlFor="auto-pricing" className="text-sm cursor-pointer">
            自动定价（按平台规则计算，.9 尾数）
          </Label>
        </div>
        <div className="flex items-center gap-2">
          <Checkbox
            id="auto-title"
            checked={autoTitle}
            onCheckedChange={(c) => setAutoTitle(!!c)}
          />
          <Label htmlFor="auto-title" className="text-sm cursor-pointer">
            自动 AI 优化标题（视觉模型识别并按平台风格改写）
          </Label>
        </div>
        <div className="flex items-center gap-4 pt-1">
          <Label className="text-sm">执行时间</Label>
          <label className="flex items-center gap-1.5 text-sm cursor-pointer">
            <input
              type="radio"
              name="schedule"
              checked={schedule === "immediate"}
              onChange={() => setSchedule("immediate")}
              className="text-brand-500"
            />
            立即执行
          </label>
          <label className="flex items-center gap-1.5 text-sm cursor-pointer">
            <input
              type="radio"
              name="schedule"
              checked={schedule === "once"}
              onChange={() => setSchedule("once")}
              className="text-brand-500"
            />
            定时执行
          </label>
          {schedule === "once" && (
            <input
              type="datetime-local"
              value={scheduledAt}
              onChange={(e) => setScheduledAt(e.target.value)}
              className="rounded-md border border-border px-2 py-1 text-xs"
            />
          )}
        </div>
      </div>
    </div>
  );
}
