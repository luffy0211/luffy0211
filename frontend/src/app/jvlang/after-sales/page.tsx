"use client";

import { useMemo, useState } from "react";
import { FileDown, RotateCcw, X } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Badge } from "@/components/ui/badge";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { TaskTable } from "@/components/tasks/task-table";
import { useShopAccounts } from "@/hooks/use-shop-accounts";
import { useTasks } from "@/hooks/use-tasks";
import {
  exportTracking as exportTrackingApi,
  exportUnmarkedTracking as exportUnmarkedTrackingApi,
  afterSaleQuery as afterSaleApi,
} from "@/lib/api/tasks";
import { hasCapability } from "@/lib/platform-login";
import { toast } from "@/lib/toast";

const PAGE_SIZE = 20;
const PRESETS_KEY = "after_sale_recipient_presets";

function loadPresets(): string[] {
  try {
    return JSON.parse(localStorage.getItem(PRESETS_KEY) || "[]");
  } catch {
    return [];
  }
}

function savePresets(batches: string[]) {
  localStorage.setItem(PRESETS_KEY, JSON.stringify(batches));
}

function presetLabel(batch: string): string {
  const names = batch.split(/\s+/).filter(Boolean);
  if (names.length <= 2) return names.join(" ");
  return `${names[0]} ${names[1]} 等${names.length}人`;
}

function accKey(a: { id: number }): string {
  return String(a.id);
}

export default function AfterSalesPage() {
  const [selectedKeys, setSelectedKeys] = useState<Set<string>>(new Set());
  const [keywordsInput, setKeywordsInput] = useState("");
  const [presets, setPresets] = useState<string[]>(loadPresets);
  const [submitting, setSubmitting] = useState<"export" | "unmarked" | "refund" | null>(null);
  const [runInBackground, setRunInBackground] = useState(false);

  const { data: accounts } = useShopAccounts("doudian");

  const tracking = useTasks({ page: 1, page_size: PAGE_SIZE, type: "tracking-export" });
  const unmarkedTracking = useTasks({ page: 1, page_size: PAGE_SIZE, type: "tracking-export-unmarked" });
  const refund = useTasks({ page: 1, page_size: PAGE_SIZE, type: "after-sale-query" });

  const merged = useMemo(() => {
    const items = [
      ...(tracking.data?.items ?? []),
      ...(unmarkedTracking.data?.items ?? []),
      ...(refund.data?.items ?? []),
    ].sort(
      (a, b) =>
        new Date(b.created_at).getTime() - new Date(a.created_at).getTime(),
    );
    return items.slice(0, PAGE_SIZE);
  }, [tracking.data, unmarkedTracking.data, refund.data]);

  const accountList = accounts ?? [];
  const activeAccountList = accountList.filter((account) => hasCapability(account, "after_sale"));
  const selectedCount = activeAccountList.filter((account) => selectedKeys.has(accKey(account))).length;

  function toggleAccount(key: string) {
    const account = activeAccountList.find((item) => accKey(item) === key);
    if (!account) return;
    setSelectedKeys((prev) => {
      const next = new Set(prev);
      if (next.has(key)) next.delete(key);
      else next.add(key);
      return next;
    });
  }

  function toggleAll() {
    if (activeAccountList.length === 0) return;
    if (selectedCount === activeAccountList.length) {
      setSelectedKeys(new Set());
    } else {
      setSelectedKeys(new Set(activeAccountList.map((a) => accKey(a))));
    }
  }

  function addPresetBatch(batch: string) {
    const trimmed = batch.trim();
    if (!trimmed) return;
    setPresets((prev) => {
      if (prev.includes(trimmed)) return prev;
      const next = [trimmed, ...prev].slice(0, 15);
      savePresets(next);
      return next;
    });
  }

  function removePreset(batch: string) {
    setPresets((prev) => {
      const next = prev.filter((p) => p !== batch);
      savePresets(next);
      return next;
    });
  }

  function clearPresets() {
    setPresets([]);
    savePresets([]);
  }

  function saveCurrentAsPreset() {
    if (!keywordsInput.trim()) return toast.error("请输入收货人姓名");
    addPresetBatch(keywordsInput);
    toast.success("已保存预设");
  }

  function selectedAccounts(): Array<{ id: number; name: string }> {
    const result: Array<{ id: number; name: string }> = [];
    for (const a of activeAccountList) {
      if (selectedKeys.has(accKey(a))) {
        result.push({ id: a.id, name: a.account_name });
      }
    }
    return result;
  }

  async function handleExport() {
    const selected = selectedAccounts();
    if (selected.length === 0) return toast.error("请选择抖店账号");
    setSubmitting("export");
    try {
      await Promise.all(selected.map((a) =>
        exportTrackingApi({
          account_id: a.id,
          browser_mode: runInBackground ? "hidden" : "foreground",
        })
      ));
      toast.success(`已创建 ${selected.length} 个物流导出任务`);
      tracking.refetch();
      refund.refetch();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "创建失败");
    } finally {
      setSubmitting(null);
    }
  }

  async function handleExportUnmarked() {
    const selected = selectedAccounts();
    if (selected.length === 0) return toast.error("请选择抖店账号");
    setSubmitting("unmarked");
    try {
      await Promise.all(selected.map((a) =>
        exportUnmarkedTrackingApi({
          account_id: a.id,
          browser_mode: runInBackground ? "hidden" : "foreground",
        })
      ));
      toast.success(`已创建 ${selected.length} 个已发货退款单号导出任务`);
      tracking.refetch();
      unmarkedTracking.refetch();
      refund.refetch();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "创建失败");
    } finally {
      setSubmitting(null);
    }
  }

  async function handleRefund() {
    const selected = selectedAccounts();
    if (selected.length === 0) return toast.error("请选择抖店账号");
    const keywords = keywordsInput.split(/\s+/).map((s) => s.trim()).filter(Boolean);
    if (keywords.length === 0) return toast.error("请输入至少一个收货人姓名");

    addPresetBatch(keywordsInput);

    setSubmitting("refund");
    try {
      await Promise.all(selected.map((a) =>
        afterSaleApi({
          account_id: a.id,
          keywords,
          browser_mode: runInBackground ? "hidden" : "foreground",
        })
      ));
      toast.success(`已创建 ${selected.length} 个退款任务`);
      tracking.refetch();
      refund.refetch();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "创建失败");
    } finally {
      setSubmitting(null);
    }
  }

  const allSelected = activeAccountList.length > 0 && selectedCount === activeAccountList.length;

  return (
    <div className="space-y-5">
      <Alert tone="info">
        <AlertDescription>
          抖店售后工作台仅支持抖店账号。物流导出拉取近 30 天订单单号；批量退款按收货人姓名查询待收货订单并处理。
        </AlertDescription>
      </Alert>

      <Card>
        <CardHeader className="pb-3">
          <CardTitle className="flex items-center gap-2 text-sm">
            抖店账号
            {selectedCount > 0 && (
              <span className="text-xs text-brand-600 font-normal">已选 {selectedCount} 个</span>
            )}
          </CardTitle>
        </CardHeader>
        <CardContent className="pt-0">
          <div className="border rounded-md max-h-44 overflow-y-auto">
            {accountList.length === 0 ? (
              <p className="text-xs text-slate-400 p-3">暂无抖店账号</p>
            ) : (
              <>
                <div
                  className="flex items-center gap-2 text-xs px-3 py-1.5 border-b bg-slate-50 cursor-pointer"
                  onClick={toggleAll}
                >
                  <Checkbox checked={allSelected} className="pointer-events-none" />
                  全选
                </div>
                {accountList.map((a) => {
                  const k = accKey(a);
                  const activeAfterSale = hasCapability(a, "after_sale");
                  return (
                    <div
                      key={k}
                      className={`flex items-center gap-2 text-sm px-3 py-1.5 ${
                        activeAfterSale
                          ? "cursor-pointer hover:bg-slate-50"
                          : "cursor-not-allowed opacity-60"
                      }`}
                      onClick={() => toggleAccount(k)}
                    >
                      <Checkbox checked={activeAfterSale && selectedKeys.has(k)} className="pointer-events-none" />
                      <span className="flex-1 truncate">{a.account_name}</span>
                      {!activeAfterSale && (
                        <span className="text-[11px] text-amber-600 shrink-0">未登录</span>
                      )}
                    </div>
                  );
                })}
              </>
            )}
          </div>
        </CardContent>
      </Card>

      <label className="flex items-center gap-2 text-xs text-slate-600">
        <Checkbox checked={runInBackground} onCheckedChange={(c) => setRunInBackground(!!c)} />
        后台执行
        <Badge tone={runInBackground ? "muted" : "warning"} className="ml-1">
          {runInBackground ? "后台执行" : "前台运行"}
        </Badge>
      </label>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-sm">
              <FileDown className="h-4 w-4 text-brand-500" /> 导出单号
            </CardTitle>
          </CardHeader>
          <CardContent>
            <Button
              size="sm"
              onClick={handleExport}
              disabled={submitting !== null || selectedCount === 0}
            >
              <FileDown className="h-3.5 w-3.5" />
              {submitting === "export"
                ? "提交中…"
                : selectedCount > 1
                  ? `为 ${selectedCount} 个账号导出近 30 天物流单号`
                  : "导出近 30 天物流单号"}
            </Button>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-sm">
              <FileDown className="h-4 w-4 text-brand-500" /> 已发货退款单号导出
            </CardTitle>
          </CardHeader>
          <CardContent>
            <Button
              size="sm"
              onClick={handleExportUnmarked}
              disabled={submitting !== null || selectedCount === 0}
            >
              <FileDown className="h-3.5 w-3.5" />
              {submitting === "unmarked"
                ? "提交中..."
                : selectedCount > 1
                  ? `为 ${selectedCount} 个账号导出已发货退款单号`
                  : "导出已发货退款单号"}
            </Button>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-sm">
              <RotateCcw className="h-4 w-4 text-brand-500" /> 批量退款
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-3">
            <div>
              <Label>收货人姓名（空格分隔）</Label>
              <div className="flex gap-1.5 mt-1.5">
                <Input
                  className="flex-1"
                  value={keywordsInput}
                  onChange={(e) => setKeywordsInput(e.target.value)}
                  placeholder="例如：张三 李四"
                />
                <Button
                  size="sm"
                  variant="outline"
                  onClick={saveCurrentAsPreset}
                  className="shrink-0 h-9"
                >
                  保存预设
                </Button>
              </div>
              <div className="flex flex-wrap items-center gap-1 mt-2 min-h-[22px]">
                {presets.length > 0 ? (
                  <>
                    <span className="text-[11px] text-slate-400 mr-1">预设：</span>
                    {presets.map((batch) => (
                      <span
                        key={batch}
                        className="inline-flex items-center gap-0.5 text-xs px-2 py-0.5 rounded-full bg-slate-100 text-slate-600 cursor-pointer hover:bg-brand-50 hover:text-brand-700 transition-colors"
                        onClick={() => setKeywordsInput(batch)}
                      >
                        {presetLabel(batch)}
                        <button
                          type="button"
                          onClick={(e) => {
                            e.stopPropagation();
                            removePreset(batch);
                          }}
                          className="ml-0.5 text-slate-400 hover:text-danger"
                        >
                          <X className="h-2.5 w-2.5" />
                        </button>
                      </span>
                    ))}
                    <button
                      type="button"
                      onClick={clearPresets}
                      className="text-[11px] text-slate-400 hover:text-danger ml-1"
                    >
                      清除全部
                    </button>
                  </>
                ) : (
                  <span className="text-[11px] text-slate-400">输入姓名后点击保存预设，下次可直接点击使用</span>
                )}
              </div>
            </div>
            <Button
              size="sm"
              onClick={handleRefund}
              disabled={submitting !== null || selectedCount === 0}
            >
              <RotateCcw className="h-3.5 w-3.5" />
              {submitting === "refund"
                ? "提交中…"
                : selectedCount > 1
                  ? `为 ${selectedCount} 个账号创建批量退款任务`
                  : "创建批量退款任务"}
            </Button>
          </CardContent>
        </Card>
      </div>

      <div>
        <h2 className="text-sm font-semibold text-slate-700 mb-3">售后任务列表</h2>
        <TaskTable
          tasks={merged}
          isLoading={tracking.isLoading || unmarkedTracking.isLoading || refund.isLoading}
          total={merged.length}
          page={1}
          pageSize={PAGE_SIZE}
          onPageChange={() => {}}
        />
      </div>
    </div>
  );
}
