"use client";

import { useMemo, useState } from "react";
import { FileDown, RotateCcw } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { TaskTable } from "@/components/tasks/task-table";
import { useShopAccounts } from "@/hooks/use-shop-accounts";
import {
  useAfterSaleQuery,
  useExportTracking,
  useTasks,
} from "@/hooks/use-tasks";
import { toast } from "@/lib/toast";

const PAGE_SIZE = 20;

export default function AfterSalesPage() {
  const [accountId, setAccountId] = useState<string>("");
  const [keywordsInput, setKeywordsInput] = useState("");

  const { data: accounts } = useShopAccounts("doudian");
  const exportTracking = useExportTracking();
  const afterSale = useAfterSaleQuery();

  // load both task types in parallel and merge
  const tracking = useTasks({ page: 1, page_size: PAGE_SIZE, type: "tracking-export" });
  const refund = useTasks({ page: 1, page_size: PAGE_SIZE, type: "after-sale-query" });

  const merged = useMemo(() => {
    const items = [
      ...(tracking.data?.items ?? []),
      ...(refund.data?.items ?? []),
    ].sort(
      (a, b) =>
        new Date(b.created_at).getTime() - new Date(a.created_at).getTime(),
    );
    return items.slice(0, PAGE_SIZE);
  }, [tracking.data, refund.data]);

  async function handleExport() {
    if (!accountId) return toast.error("请选择抖店账号");
    try {
      await exportTracking.mutateAsync({ account_id: Number(accountId) });
      toast.success("物流导出任务已创建");
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "创建失败");
    }
  }

  async function handleRefund() {
    if (!accountId) return toast.error("请选择抖店账号");
    const keywords = keywordsInput.split(/\s+/).map((s) => s.trim()).filter(Boolean);
    if (keywords.length === 0) return toast.error("请输入至少一个关键字");
    try {
      await afterSale.mutateAsync({
        account_id: Number(accountId),
        keywords,
      });
      toast.success("售后查询任务已创建");
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "创建失败");
    }
  }

  return (
    <div className="space-y-5">
      <Alert tone="info">
        <AlertDescription>
          抖店售后工作台仅支持抖店账号。物流导出拉取近 30 天订单单号；批量退款按收货人姓名查询待收货订单并处理。
        </AlertDescription>
      </Alert>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-sm">
              <FileDown className="h-4 w-4 text-brand-500" /> 导出单号
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-3">
            <div>
              <Label>抖店账号</Label>
              <Select value={accountId} onValueChange={setAccountId}>
                <SelectTrigger className="mt-1.5">
                  <SelectValue placeholder="选择账号" />
                </SelectTrigger>
                <SelectContent>
                  {(accounts ?? []).map((a) => (
                    <SelectItem key={a.id} value={String(a.id)}>
                      {a.account_name}
                      {a.login_active ? "" : " (未登录)"}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <Button size="sm" onClick={handleExport} disabled={exportTracking.isPending}>
              <FileDown className="h-3.5 w-3.5" />
              {exportTracking.isPending ? "提交中…" : "导出近 30 天物流单号"}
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
              <Input
                className="mt-1.5"
                value={keywordsInput}
                onChange={(e) => setKeywordsInput(e.target.value)}
                placeholder="例如：张三 李四"
              />
            </div>
            <Button size="sm" onClick={handleRefund} disabled={afterSale.isPending}>
              <RotateCcw className="h-3.5 w-3.5" />
              {afterSale.isPending ? "提交中…" : "创建批量退款任务"}
            </Button>
          </CardContent>
        </Card>
      </div>

      <div>
        <h2 className="text-sm font-semibold text-slate-700 mb-3">售后任务列表</h2>
        <TaskTable
          tasks={merged}
          isLoading={tracking.isLoading || refund.isLoading}
          total={merged.length}
          page={1}
          pageSize={PAGE_SIZE}
          onPageChange={() => {}}
        />
      </div>
    </div>
  );
}
