"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { Ban, Sparkles, Trash2 } from "lucide-react";
import { toast } from "sonner";
import { createSelectionTask, getSelectionTasks, deleteSelectionTask, cancelSelectionTask, type SelectionTask } from "@/lib/jvlang-api";
import { statusBadge } from "@/lib/task-utils";
import PlatformLoginBar from "../PlatformLoginBar";

export function SelectionPanel() {
  const [tasks, setTasks] = useState<SelectionTask[]>([]);
  const [loading, setLoading] = useState(true);
  const [creating, setCreating] = useState(false);
  const [maxItems, setMaxItems] = useState(0);

  const load = useCallback(() => {
    getSelectionTasks({ page_size: 50 })
      .then(r => setTasks(r.data.items))
      .catch(() => toast.error("加载失败"))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => { load(); }, [load]);

  useEffect(() => {
    const hasActive = tasks.some(t => t.status === "pending" || t.status === "running");
    if (!hasActive) return;
    const t = setInterval(load, 5000);
    return () => clearInterval(t);
  }, [tasks, load]);

  const handleCreate = async () => {
    setCreating(true);
    try {
      await createSelectionTask(maxItems);
      toast.success(`3e3e 选品任务已创建 (上限 ${maxItems} 件)`);
      load();
    } catch (e: any) {
      toast.error(e.message || "创建失败");
    } finally {
      setCreating(false);
    }
  };

  const handleDelete = async (id: number) => {
    try {
      await deleteSelectionTask(id);
      toast.success("已删除");
      load();
    } catch (e: any) {
      toast.error(e.message || "删除失败");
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

  return (
    <div className="space-y-4 p-4">
      <PlatformLoginBar codes={["3e3e"]} />

      <div className="flex items-center gap-3">
        <button onClick={handleCreate} disabled={creating} className="dd-button text-xs gap-1.5">
          <Sparkles className="w-3.5 h-3.5" />
          {creating ? "创建中..." : "新建 3e3e 选品"}
        </button>
        <label className="flex items-center gap-1.5 text-xs text-neutral-400">
          最多采集
          <input
            type="text"
            inputMode="numeric"
            value={maxItems || ""}
            placeholder="不限"
            onChange={e => {
              const v = e.target.value.replace(/\D/g, "");
              setMaxItems(v ? parseInt(v) : 0);
            }}
            className="dd-input w-14 px-2 py-1.5 text-xs text-center"
          />
          件
        </label>
      </div>

      {loading ? (
        <div className="py-16 text-center text-sm text-neutral-400">加载中...</div>
      ) : tasks.length === 0 ? (
        <div className="py-16 text-center text-sm text-neutral-400">
          还没有选品任务，点击上方按钮开始。
        </div>
      ) : (
        <div className="dd-panel overflow-hidden">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-neutral-100 text-xs text-neutral-500">
                <th className="px-4 py-2.5 text-left font-medium">任务</th>
                <th className="px-4 py-2.5 text-left font-medium">状态</th>
                <th className="px-4 py-2.5 text-left font-medium">进度</th>
                <th className="px-4 py-2.5 text-left font-medium">创建时间</th>
                <th className="px-4 py-2.5 w-10"></th>
              </tr>
            </thead>
            <tbody>
              {tasks.map(t => (
                <tr key={t.id} className="border-b border-neutral-50 hover:bg-neutral-50/50 transition-colors">
                  <td className="px-4 py-3">
                    <Link href={`/jvlang/selection/${t.id}`} className="dd-badge dd-badge-gradient text-[11px] mr-2 hover:opacity-80 transition-opacity">3e3e 选品</Link>
                    <Link href={`/jvlang/selection/${t.id}`} className="font-medium text-xs text-[#4158d0] hover:underline">
                      #{t.id}
                    </Link>
                    {t.status === "done" && (() => {
                      try {
                        const r = JSON.parse(t.result_json || "{}");
                        return r.total ? <span className="text-xs text-neutral-400 ml-1">({r.total}件)</span> : null;
                      } catch { return null; }
                    })()}
                  </td>
                  <td className="px-4 py-3">{statusBadge(t.status)}</td>
                  <td className="px-4 py-3">
                    {t.progress_pct > 0 ? (
                      <div className="flex items-center gap-2">
                        <div className="w-20 h-1.5 bg-neutral-100 rounded-full overflow-hidden">
                          <div className="h-full rounded-full bg-[#4158d0] transition-all" style={{ width: `${t.progress_pct}%` }} />
                        </div>
                        <span className="text-xs text-neutral-500">{t.progress_pct}%</span>
                      </div>
                    ) : (
                      <span className="text-xs text-neutral-400">-</span>
                    )}
                  </td>
                  <td className="px-4 py-3 text-xs text-neutral-500">
                    {t.created_at?.slice(0, 16) || "-"}
                  </td>
                  <td className="px-4 py-3">
                    {(t.status === "pending" || t.status === "running") && (
                      <button onClick={() => handleCancel(t.id)} className="text-neutral-300 hover:text-red-500 transition-colors" title="取消任务">
                        <Ban className="w-3.5 h-3.5" />
                      </button>
                    )}
                    {(t.status === "done" || t.status === "failed") && (
                      <button onClick={() => handleDelete(t.id)} className="text-neutral-300 hover:text-red-500 transition-colors">
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
