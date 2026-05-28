"use client";

import { useState } from "react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { useCreateCrawlTask } from "@/hooks/use-tasks";
import { toast } from "@/lib/toast";

export function TaskCrawlForm() {
  const [urls, setUrls] = useState("");
  const [source, setSource] = useState("auto");
  const [scheduleType, setScheduleType] = useState("immediate");
  const [scheduledAt, setScheduledAt] = useState("");
  const create = useCreateCrawlTask();

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    const list = urls.split(/\s+/).map((s) => s.trim()).filter(Boolean);
    if (list.length === 0) return toast.error("请输入至少一个商品 URL");
    try {
      await create.mutateAsync({
        urls: list,
        source: source === "auto" ? undefined : source,
        schedule_type: scheduleType,
        ...(scheduleType === "once" ? { scheduled_at: scheduledAt } : {}),
      });
      toast.success(`已创建采集任务 (${list.length} 条)`);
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
          <Button type="submit" size="sm" disabled={create.isPending}>
            {create.isPending ? "创建中…" : "创建采集任务"}
          </Button>
        </form>
      </CardContent>
    </Card>
  );
}
