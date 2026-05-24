"use client";

import { useCallback, useEffect, useState } from "react";
import { Ban, Sparkles, Loader2, Play, ArrowRight } from "lucide-react";
import { toast } from "sonner";
import { createSelectionTask, getSelectionTasks, cancelSelectionTask } from "@/lib/jvlang-api";

export default function StepSelection({ onDone }: { onDone: () => void }) {
  const [tasks, setTasks] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [creating, setCreating] = useState(false);

  const load = useCallback(() => {
    getSelectionTasks({ page_size: 5 })
      .then(r => {
        setTasks(r.data.items);
        const latest = r.data.items[0];
        if (latest && latest.status === "done" && latest.result_json) {
          try {
            const result = JSON.parse(latest.result_json);
            if (result.total > 0) toast.success(`最近任务完成: ${result.total} 件商品`);
          } catch { /* */ }
        }
      })
      .catch(() => toast.error("加载选品任务失败"))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => { load(); }, [load]);

  useEffect(() => {
    const hasActive = tasks.some(t => t.status === "pending" || t.status === "running");
    if (!hasActive) return;
    const timer = setInterval(load, 3000);
    return () => clearInterval(timer);
  }, [tasks, load]);

  const handleCreate = async () => {
    setCreating(true);
    try {
      await createSelectionTask();
      toast.success("3e3e 选品任务已创建，正在后台采集...");
      load();
    } catch (e: any) {
      toast.error(e.message || "创建失败");
    } finally {
      setCreating(false);
    }
  };

  const handleCancel = async (id: number) => {
    try {
      await cancelSelectionTask(id);
      toast.success("已取消");
      load();
    } catch (e: any) {
      toast.error(e.message || "取消失败");
    }
  };

  const statusBadge = (s: string) => {
    const map: Record<string, { label: string; cls: string }> = {
      pending: { label: "等待中", cls: "bg-amber-100 text-amber-700" },
      running: { label: "采集中", cls: "bg-blue-100 text-blue-700" },
      done: { label: "已完成", cls: "bg-emerald-100 text-emerald-700" },
      failed: { label: "失败", cls: "bg-red-100 text-red-700" },
    };
    const b = map[s] || { label: s, cls: "bg-neutral-100 text-neutral-600" };
    return <span className={`text-[11px] font-semibold px-2 py-0.5 rounded-full ${b.cls}`}>{b.label}</span>;
  };

  const latestDone = tasks.find(t => t.status === "done");
  const hasActive = tasks.some(t => t.status === "pending" || t.status === "running");

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-base font-bold text-neutral-800 flex items-center gap-2">
            <Sparkles className="w-5 h-5 text-[#4158d0]" />
            第一步：3e3e 选品
          </h2>
          <p className="text-xs text-neutral-500 mt-0.5">从 3e3e 平台自动采集女童童装商品（90-140cm）</p>
        </div>
        <div className="flex items-center gap-2">
          {latestDone && (
            <button onClick={onDone} className="dd-button text-xs gap-1.5">
              去审核 <ArrowRight className="w-3.5 h-3.5" />
            </button>
          )}
          <button onClick={handleCreate} disabled={creating || hasActive} className="dd-button text-xs gap-1.5">
            {creating ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Play className="w-3.5 h-3.5" />}
            {creating ? "创建中..." : hasActive ? "任务进行中" : "新建 3e3e 选品"}
          </button>
        </div>
      </div>

      {loading ? (
        <div className="dd-panel p-8 text-center text-sm text-neutral-400">
          <Loader2 className="w-5 h-5 animate-spin mx-auto mb-2" />加载中...
        </div>
      ) : tasks.length === 0 ? (
        <div className="dd-panel p-10 text-center space-y-3">
          <Sparkles className="w-10 h-10 text-neutral-300 mx-auto" />
          <p className="text-sm text-neutral-500">还没有选品任务</p>
          <p className="text-xs text-neutral-400">点击上方按钮，系统将自动从 3e3e 采集商品</p>
        </div>
      ) : (
        <div className="dd-panel overflow-hidden">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-neutral-100 text-xs text-neutral-500">
                <th className="px-4 py-2.5 text-left font-medium">任务</th>
                <th className="px-4 py-2.5 text-left font-medium">状态</th>
                <th className="px-4 py-2.5 text-left font-medium">进度</th>
                <th className="px-4 py-2.5 text-left font-medium">结果</th>
                <th className="px-4 py-2.5 text-left font-medium">时间</th>
                <th className="px-4 py-2.5 w-10"></th>
              </tr>
            </thead>
            <tbody>
              {tasks.map(t => {
                let total = 0;
                try { total = JSON.parse(t.result_json || "{}").total || 0; } catch { /* */ }
                return (
                  <tr key={t.id} className="border-b border-neutral-50 hover:bg-neutral-50/50">
                    <td className="px-4 py-3 font-medium text-xs">#{t.id} 3e3e 选品</td>
                    <td className="px-4 py-3">{statusBadge(t.status)}</td>
                    <td className="px-4 py-3">
                      {t.progress_pct > 0 ? (
                        <div className="flex items-center gap-2">
                          <div className="w-16 h-1.5 bg-neutral-200 rounded-full overflow-hidden">
                            <div className="h-full rounded-full bg-[#4158d0] transition-all" style={{ width: `${t.progress_pct}%` }} />
                          </div>
                          <span className="text-xs text-neutral-500">{t.progress_pct}%</span>
                        </div>
                      ) : <span className="text-xs text-neutral-400">-</span>}
                    </td>
                    <td className="px-4 py-3 text-xs">
                      {t.status === "done" ? (
                        <span className="text-emerald-600 font-semibold">{total} 件商品</span>
                      ) : t.status === "failed" ? (
                        <span className="text-red-500 text-xs max-w-[200px] truncate block" title={t.error_msg}>{t.error_msg || "未知错误"}</span>
                      ) : <span className="text-neutral-400">-</span>}
                    </td>
                    <td className="px-4 py-3 text-xs text-neutral-500">{t.created_at?.slice(0, 16) || "-"}</td>
                    <td className="px-4 py-3">
                      {(t.status === "pending" || t.status === "running") && (
                        <button onClick={() => handleCancel(t.id)} className="text-neutral-300 hover:text-red-500 transition-colors" title="取消任务">
                          <Ban className="w-3.5 h-3.5" />
                        </button>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      {hasActive && (
        <div className="dd-panel p-4 flex items-center gap-3 text-sm text-blue-700 bg-blue-50/50 border border-blue-100">
          <Loader2 className="w-4 h-4 animate-spin shrink-0" />
          正在从 3e3e 采集商品数据，请稍候... 完成后自动显示结果。
        </div>
      )}
    </div>
  );
}
