"use client";

import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { CloudDownload, Loader2, Check, XCircle, X, ChevronDown } from "lucide-react";
import { getTasks, createCrawlTask, cancelTask, type Task } from "@/lib/jvlang-api";
import PlatformLoginBar from "./PlatformLoginBar";

export default function CrawlPanel() {
  const [items, setItems] = useState<Task[]>([]);
  const [expandedId, setExpandedId] = useState<number | null>(null);
  const [showScrape, setShowScrape] = useState(false);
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

  useEffect(() => {
    const hasRunning = items.some((t) => t.status === "running" || t.status === "pending");
    if (!hasRunning) return;
    const timer = setInterval(load, 5000);
    return () => clearInterval(timer);
  }, [items, load]);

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
      setShowScrape(false);
      setUrlText("");
      load();
    } catch (err: unknown) {
      toast.error((err as Error).message || "创建失败");
    }
  };

  const handleCancel = async (id: number) => {
    if (!confirm("确定取消该任务？")) return;
    try { await cancelTask(id); toast.success("已取消"); load(); }
    catch (err: unknown) { toast.error((err as Error).message || "取消失败"); }
  };

  const statusBadge = (s: string) => {
    const map: Record<string, { label: string; cls: string; icon: React.ReactNode }> = {
      pending: { label: "等待中", cls: "dd-badge-warning", icon: <Loader2 className="w-3 h-3" /> },
      running: { label: "执行中", cls: "dd-badge-info", icon: <Loader2 className="w-3 h-3 animate-spin" /> },
      done: { label: "已完成", cls: "dd-badge-success", icon: <Check className="w-3 h-3" /> },
      failed: { label: "失败", cls: "dd-badge-danger", icon: <XCircle className="w-3 h-3" /> },
      cancelled: { label: "已取消", cls: "dd-badge-muted", icon: <X className="w-3 h-3" /> },
    };
    const b = map[s] || { label: s, cls: "", icon: null };
    return <span className={`dd-badge text-[11px] ${b.cls}`}>{b.icon}{b.label}</span>;
  };

  return (
    <div className="space-y-4">
      <PlatformLoginBar codes={["taobao", "3e3e"]} />

      <div className="flex items-center gap-2">
        <button onClick={() => setShowScrape(true)} className="dd-button text-xs gap-1.5">
          <CloudDownload className="w-3.5 h-3.5" />新建采集任务
        </button>
      </div>

      <div className="dd-table">
        <table className="w-full text-sm">
          <thead>
            <tr>
              <th className="px-3 py-2 text-left w-8" />
              <th className="px-3 py-2 text-left">类型</th>
              <th className="px-3 py-2 text-left">状态</th>
              <th className="px-3 py-2 text-left">创建时间</th>
              <th className="px-3 py-2 text-left">进度</th>
              <th className="px-3 py-2 text-right">操作</th>
            </tr>
          </thead>
          <tbody>
            {items.length === 0 ? (
              <tr><td colSpan={6} className="px-3 py-10 text-center text-neutral-400 text-xs">暂无采集任务</td></tr>
            ) : items.map((task) => {
              const successCount = (task.items || []).filter((i) => i.status === "success").length;
              const totalCount = (task.items || []).length;
              const pct = totalCount > 0 ? Math.round((successCount / totalCount) * 100) : 0;
              return (
                <>
                  <tr key={task.id} className="cursor-pointer hover:bg-neutral-50" onClick={() => setExpandedId(expandedId === task.id ? null : task.id)}>
                    <td className="px-3 py-2"><ChevronDown className={`w-3.5 h-3.5 transition ${expandedId === task.id ? "rotate-180" : ""}`} /></td>
                    <td className="px-3 py-2"><span className="dd-badge dd-badge-warning text-[11px]">数据采集</span></td>
                    <td className="px-3 py-2">{statusBadge(task.status)}</td>
                    <td className="px-3 py-2 text-xs text-neutral-500">{new Date(task.created_at).toLocaleString("zh-CN")}</td>
                    <td className="px-3 py-2">
                      <div className="flex items-center gap-2">
                        <div className="w-20 h-1.5 rounded-full bg-neutral-100 overflow-hidden">
                          <div className={`h-full rounded-full ${task.status === "done" ? "bg-green-500" : task.status === "failed" ? "bg-red-500" : "bg-blue-500"}`} style={{ width: `${pct}%` }} />
                        </div>
                        <span className="text-[11px] text-neutral-400">{successCount}/{totalCount}</span>
                      </div>
                    </td>
                    <td className="px-3 py-2 text-right">
                      {(task.status === "pending" || task.status === "running") && (
                        <button onClick={(e) => { e.stopPropagation(); handleCancel(task.id); }} className="text-[11px] text-red-500 hover:underline">取消</button>
                      )}
                    </td>
                  </tr>
                  {expandedId === task.id && (
                    <tr><td colSpan={6} className="px-6 py-2 bg-neutral-50 text-xs">
                      <div className="font-medium text-neutral-600 mb-1">执行明细</div>
                      {(task.items || []).length === 0 ? <span className="text-neutral-400">暂无明细</span> :
                        (task.items || []).map((item, i) => (
                          <div key={i} className="flex items-center gap-2 py-0.5">
                            {item.status === "success" ? <Check className="w-3 h-3 text-green-500" /> :
                             item.status === "failed" ? <XCircle className="w-3 h-3 text-red-500" /> :
                             <Loader2 className="w-3 h-3 animate-spin text-neutral-400" />}
                            <span className="text-neutral-500 truncate max-w-[400px]">{item.url || `商品#${item.product_id}`}</span>
                            {item.status === "failed" && item.error_msg && <span className="text-red-400">{item.error_msg}</span>}
                          </div>
                        ))}
                    </td></tr>
                  )}
                </>
              );
            })}
          </tbody>
        </table>
      </div>

      {showScrape && (
        <div className="dd-overlay fixed inset-0 z-50 flex items-center justify-center">
          <div className="dd-modal w-[480px] overflow-hidden">
            <div className="flex items-center justify-between px-5 py-3 border-b bg-gradient-to-r from-[rgba(65,88,208,0.07)] to-[rgba(200,80,192,0.06)]">
              <h3 className="font-bold text-sm text-neutral-700">新建采集任务</h3>
              <button onClick={() => setShowScrape(false)} className="dd-close-button">✕</button>
            </div>
            <div className="p-5 space-y-4">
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
            </div>
            <div className="flex justify-end gap-2 px-5 py-3 border-t">
              <button onClick={() => setShowScrape(false)} className="dd-button-soft text-xs">取消</button>
              <button onClick={handleCreate} className="dd-button text-xs">创建任务</button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
