"use client";

import { useCallback, useEffect, useState } from "react";
import { Sparkles, Plus, Trash2 } from "lucide-react";
import { toast } from "sonner";
import { createSelectionTask, getSelectionTasks, deleteSelectionTask, type SelectionTask } from "@/lib/jvlang-api";

export function SelectionPanel() {
  const [tasks, setTasks] = useState<SelectionTask[]>([]);
  const [loading, setLoading] = useState(true);
  const [creating, setCreating] = useState(false);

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
      await createSelectionTask();
      toast.success("3e3e 选品任务已创建");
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

  return (
    <div className="h-full overflow-y-auto">
      <div className="max-w-3xl mx-auto px-5 py-6 space-y-6">
        <div className="flex items-center justify-between">
          <h1 className="text-xl font-bold flex items-center gap-2">
            <Sparkles className="w-6 h-6 text-[#4158d0]" />
            3e3e 选品
          </h1>
          <button
            onClick={handleCreate}
            disabled={creating}
            className="py-2 px-4 rounded-xl bg-[#4158d0] text-white text-sm font-bold hover:bg-[#3548b8] disabled:opacity-50 inline-flex items-center gap-1.5"
          >
            <Plus className="w-4 h-4" />
            {creating ? "创建中..." : "新建 3e3e 选品"}
          </button>
        </div>

        {loading ? (
          <div className="py-16 text-center text-neutral-400">加载中...</div>
        ) : tasks.length === 0 ? (
          <div className="py-16 text-center text-neutral-400">
            <p>还没有选品任务，点击上方按钮开始。</p>
          </div>
        ) : (
          <div className="space-y-2">
            {tasks.map(t => (
              <div key={t.id} className="bg-white border border-[rgba(199,210,254,0.5)] rounded-xl p-4 flex items-center justify-between">
                <div>
                  <span className="font-bold">#{t.id} 3e3e 选品</span>
                  <span className="ml-3 text-xs text-neutral-400">{t.created_at?.slice(0, 16)}</span>
                </div>
                <div className="flex items-center gap-3">
                  <StatusBadge status={t.status} />
                  {t.progress_pct > 0 && t.progress_pct < 100 && (
                    <span className="text-xs text-neutral-500">{t.progress_pct}%</span>
                  )}
                  {(t.status === "done" || t.status === "failed") && (
                    <button onClick={() => handleDelete(t.id)} className="text-neutral-400 hover:text-red-500">
                      <Trash2 className="w-4 h-4" />
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

function StatusBadge({ status }: { status: string }) {
  const m: Record<string, { l: string; c: string }> = {
    pending:  { l: "排队中", c: "bg-neutral-200 text-neutral-700" },
    running:  { l: "运行中", c: "bg-blue-100 text-blue-700" },
    done:     { l: "已完成", c: "bg-emerald-100 text-emerald-700" },
    failed:   { l: "失败",   c: "bg-red-100 text-red-700" },
  };
  const s = m[status] || { l: status, c: "bg-neutral-100 text-neutral-600" };
  return <span className={`px-2 py-0.5 rounded-full text-xs font-bold ${s.c}`}>{s.l}</span>;
}
