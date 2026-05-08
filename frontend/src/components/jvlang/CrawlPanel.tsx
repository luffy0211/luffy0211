"use client";

import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { CloudDownload } from "lucide-react";
import { getTasks, createCrawlTask, type Task } from "@/lib/jvlang-api";
import TaskTable from "./TaskTable";
import PlatformLoginBar from "./PlatformLoginBar";

export default function CrawlPanel() {
  const [items, setItems] = useState<Task[]>([]);
  const [showForm, setShowForm] = useState(false);
  const [urlText, setUrlText] = useState("");
  const [crawlSource, setCrawlSource] = useState("tmall");
  const [scheduleType, setScheduleType] = useState("immediate");
  const [scheduledAt, setScheduledAt] = useState("");

  const load = useCallback(async () => {
    try {
      const { data } = await getTasks({ page_size: 50, type: "crawl" });
      setItems(data.items || []);
    } catch { /* silent */ }
  }, []);

  useEffect(() => { load(); }, [load]);

  const handleCreate = async () => {
    const urls = urlText.split("\n").map((l) => l.trim()).filter((l) => l.startsWith("http"));
    if (!urls.length) { toast.error("请输入至少一个 URL"); return; }
    try {
      await createCrawlTask({
        urls,
        source: crawlSource,
        schedule_type: scheduleType,
        ...(scheduleType === "once" && scheduledAt ? { scheduled_at: scheduledAt } : {}),
      });
      toast.success("采集任务已创建");
      setShowForm(false);
      setUrlText("");
      load();
    } catch (err: unknown) {
      toast.error((err as Error).message || "创建失败");
    }
  };

  return (
    <div className="space-y-4 relative">
      <PlatformLoginBar codes={["taobao", "3e3e"]} />

      <div className="flex items-center gap-2">
        <button
          onClick={() => setShowForm(!showForm)}
          className="dd-button text-xs gap-1.5"
        >
          <CloudDownload className="w-3.5 h-3.5" />{showForm ? "收起表单" : "新建采集任务"}
        </button>
      </div>

      {showForm && (
        <div className="dd-panel p-5 space-y-4">
          <div>
            <label className="block text-xs font-medium text-neutral-500 mb-1">商品链接（每行一个）</label>
            <textarea value={urlText} onChange={(e) => setUrlText(e.target.value)} className="dd-input w-full px-3 py-2 text-sm min-h-[120px] resize-y" placeholder="https://..." />
          </div>
          <div className="flex gap-3">
            <div className="flex-1">
              <label className="block text-xs font-medium text-neutral-500 mb-1">来源</label>
              <select value={crawlSource} onChange={(e) => setCrawlSource(e.target.value)} className="dd-input w-full px-3 py-2 text-sm">
                <option value="tmall">天猫</option>
                <option value="taobao">淘宝</option>
                <option value="3e3e">3e3e</option>
              </select>
            </div>
            <div className="flex-1">
              <label className="block text-xs font-medium text-neutral-500 mb-1">执行方式</label>
              <select value={scheduleType} onChange={(e) => setScheduleType(e.target.value)} className="dd-input w-full px-3 py-2 text-sm">
                <option value="immediate">立即执行</option>
                <option value="once">定时执行</option>
              </select>
            </div>
          </div>
          {scheduleType === "once" && (
            <div>
              <label className="block text-xs font-medium text-neutral-500 mb-1">执行时间</label>
              <input type="datetime-local" value={scheduledAt} onChange={(e) => setScheduledAt(e.target.value)} className="dd-input w-full px-3 py-2 text-sm" />
            </div>
          )}
          <div className="flex justify-end gap-2 pt-2 border-t">
            <button onClick={() => setShowForm(false)} className="dd-button-soft text-xs">取消</button>
            <button onClick={handleCreate} className="dd-button text-xs">创建任务</button>
          </div>
        </div>
      )}

      <TaskTable tasks={items} typeLabel="数据采集" typeBadgeCls="dd-badge-warning" onReload={load} />
    </div>
  );
}
