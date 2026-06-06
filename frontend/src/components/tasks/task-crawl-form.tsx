"use client";

import { useState } from "react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Input } from "@/components/ui/input";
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
import { useCreateCrawlTask } from "@/hooks/use-tasks";
import { useShopAccounts } from "@/hooks/use-shop-accounts";
import {
  activeAccountsForPlatform,
  collectLoginPlatformLabel,
  crawlCollectLoginPlatform,
} from "@/lib/platform-login";
import { toast } from "@/lib/toast";

export function TaskCrawlForm() {
  const [urls, setUrls] = useState("");
  const [source, setSource] = useState("auto");
  const [scheduleType, setScheduleType] = useState("immediate");
  const [scheduledAt, setScheduledAt] = useState("");
  const [runInBackground, setRunInBackground] = useState(false);
  const create = useCreateCrawlTask();
  const { data: shopAccounts } = useShopAccounts();
  const urlList = urls.split(/\s+/).map((s) => s.trim()).filter(Boolean);
  const collectLoginPlatform = crawlCollectLoginPlatform(source, urlList);
  const hasCollectLogin =
    !collectLoginPlatform ||
    activeAccountsForPlatform(shopAccounts, collectLoginPlatform, "collect").length > 0;
  const missingCollectLoginLabel = collectLoginPlatform
    ? collectLoginPlatformLabel(collectLoginPlatform)
    : "";

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (urlList.length === 0) return toast.error("请输入至少一个商品 URL");
    if (!hasCollectLogin) {
      return toast.error(`请先在账号管理登录 ${missingCollectLoginLabel} 采集账号`);
    }
    try {
      await create.mutateAsync({
        urls: urlList,
        source: source === "auto" ? undefined : source,
        browser_mode: runInBackground ? "hidden" : "foreground",
        schedule_type: scheduleType,
        ...(scheduleType === "once" ? { scheduled_at: scheduledAt } : {}),
      });
      toast.success(`已创建采集任务 (${urlList.length} 条)`);
      setUrls("");
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "创建失败");
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-sm">创建采集任务</CardTitle>
      </CardHeader>
      <CardContent>
        <form onSubmit={submit} className="space-y-3">
          <div>
            <Label>商品 URL（每行一个）</Label>
            <Textarea
              className="mt-1.5 min-h-[100px] font-mono text-xs"
              value={urls}
              onChange={(e) => setUrls(e.target.value)}
              placeholder="https://detail.tmall.com/item.htm?id=..."
            />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <Label>来源平台</Label>
              <Select value={source} onValueChange={setSource}>
                <SelectTrigger className="mt-1.5">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="auto">自动识别</SelectItem>
                  <SelectItem value="tmall">天猫</SelectItem>
                  <SelectItem value="taobao">淘宝</SelectItem>
                  <SelectItem value="3e3e">3e3e</SelectItem>
                </SelectContent>
              </Select>
            </div>
            <div>
              <Label>执行</Label>
              <Select value={scheduleType} onValueChange={setScheduleType}>
                <SelectTrigger className="mt-1.5">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="immediate">立即执行</SelectItem>
                  <SelectItem value="once">定时执行</SelectItem>
                </SelectContent>
              </Select>
            </div>
          </div>
          {scheduleType === "once" && (
            <div>
              <Label>执行时间</Label>
              <Input
                type="datetime-local"
                className="mt-1.5"
                value={scheduledAt}
                onChange={(e) => setScheduledAt(e.target.value)}
              />
            </div>
          )}
          <label className="flex items-center gap-2 text-xs text-slate-600">
            <Checkbox checked={runInBackground} onCheckedChange={(c) => setRunInBackground(!!c)} />
            后台执行
            <Badge tone={runInBackground ? "muted" : "warning"} className="ml-1">
              {runInBackground ? "后台执行" : "前台运行"}
            </Badge>
          </label>
          <Button type="submit" size="sm" disabled={create.isPending || !hasCollectLogin}>
            {create.isPending ? "创建中…" : "创建采集任务"}
          </Button>
        </form>
      </CardContent>
    </Card>
  );
}
