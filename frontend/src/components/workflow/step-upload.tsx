"use client";

import { useState } from "react";
import { Send, Loader2, Store } from "lucide-react";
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
import { activeAccountsForPlatform } from "@/lib/platform-login";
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

function accKey(a: { id: number }): string {
  return String(a.id);
}

interface StepUploadProps {
  productIds: number[];
  onSuccess: () => void;
}

export function StepUpload({ productIds, onSuccess }: StepUploadProps) {
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [selectedKeys, setSelectedKeys] = useState<Record<string, string>>({});
  const [runInBackground, setRunInBackground] = useState(false);

  const { data: platforms } = usePlatforms();
  const { data: shopAccounts } = useShopAccounts();
  const createTask = useCreateUploadTask();

  const list = (platforms || []).filter((p) => PUBLISHABLE.includes(p.code));
  const selectedAllLoggedIn =
    selected.size > 0 &&
    Array.from(selected).every((code) => {
      const activeAccounts = activeAccountsForPlatform(shopAccounts, code, "listing");
      const selectedKey = selectedKeys[code];
      if (activeAccounts.length === 0) return false;
      if (!selectedKey) return false;
      return activeAccounts.some((account) => account.id === Number(selectedKey));
    });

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
      const accounts = shopAccounts ?? [];

      for (const pcode of selected) {
        const activeAccounts = activeAccountsForPlatform(accounts, pcode, "listing");
        const key = selectedKeys[pcode];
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
        platforms: [...selected],
        account_ids: Object.keys(accountIds).length > 0 ? accountIds : undefined,
        browser_mode: runInBackground ? "hidden" : "foreground",
        workflow_source: "hot",
        schedule_type: "immediate",
        auto_pricing: false,
        auto_title: false,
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
        <Button size="sm" onClick={submit} disabled={createTask.isPending || !selectedAllLoggedIn}>
          {createTask.isPending ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Send className="w-3.5 h-3.5" />}
          {createTask.isPending ? "创建中…" : "确认上架"}
        </Button>
      </div>

      <label className="flex items-center gap-2 text-xs text-slate-600">
        <Checkbox checked={runInBackground} onCheckedChange={(c) => setRunInBackground(!!c)} />
        后台执行
        <span className="text-slate-400">{runInBackground ? "浏览器将在屏幕外运行" : "默认前台全屏运行"}</span>
      </label>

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
              const disabled = activeAccountsForPlatform(shopAccounts, p.code, "listing").length === 0;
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
                        {disabled ? "未登录" : "已登录"}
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
          const platformAccounts = activeAccountsForPlatform(shopAccounts, platformCode, "listing");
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
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
          );
        })}
      </div>

    </div>
  );
}
