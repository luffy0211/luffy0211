"use client";

import { useState } from "react";
import { Sparkles } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Badge } from "@/components/ui/badge";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { useCreateSelectionTask } from "@/hooks/use-selection-tasks";
import { useShopAccounts } from "@/hooks/use-shop-accounts";
import { activeAccountsForPlatform } from "@/lib/platform-login";
import { toast } from "@/lib/toast";
import type { SelectionTask } from "@/lib/types";

interface SelectionCreateFormProps {
  onCreated?: (task: SelectionTask) => void;
}

export function SelectionCreateForm({ onCreated }: SelectionCreateFormProps) {
  const [maxItems, setMaxItems] = useState("100");
  const [runInBackground, setRunInBackground] = useState(false);
  const create = useCreateSelectionTask();
  const { data: accounts } = useShopAccounts("3e3e");
  const hasCollectLogin = activeAccountsForPlatform(accounts, "3e3e", "collect").length > 0;

  async function submit() {
    if (!hasCollectLogin) return toast.error("请先在账号管理登录 3e3e 采集账号");
    try {
      const task = await create.mutateAsync({
        max_items: Number(maxItems),
        browser_mode: runInBackground ? "hidden" : "foreground",
      });
      onCreated?.(task);
      toast.success(`选品任务已创建 (上限 ${maxItems} 件)`);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "创建失败");
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2 text-sm">
          <Sparkles className="h-4 w-4 text-brand-500" /> 新建选品任务
        </CardTitle>
      </CardHeader>
      <CardContent>
        <div className="flex flex-wrap items-end gap-3">
          <div className="w-40">
            <Label>采集上限</Label>
            <Select value={maxItems} onValueChange={setMaxItems}>
              <SelectTrigger className="mt-1.5">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="50">50 件</SelectItem>
                <SelectItem value="100">100 件</SelectItem>
                <SelectItem value="200">200 件</SelectItem>
                <SelectItem value="500">500 件</SelectItem>
              </SelectContent>
            </Select>
          </div>
          <Button size="sm" onClick={submit} disabled={create.isPending || !hasCollectLogin}>
            {create.isPending ? "提交中…" : "开始采集"}
          </Button>
          <label className="flex h-8 items-center gap-2 text-xs text-slate-600">
            <Checkbox checked={runInBackground} onCheckedChange={(c) => setRunInBackground(!!c)} />
            后台执行
          </label>
          <Badge tone={runInBackground ? "muted" : "warning"}>
            {runInBackground ? "后台执行" : "前台运行"}
          </Badge>
        </div>
      </CardContent>
    </Card>
  );
}
