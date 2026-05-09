"use client";

import { useCallback, useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { Sparkles, ArrowLeft } from "lucide-react";
import Link from "next/link";
import { toast } from "sonner";
import { getSelectionTask, type SelectionTask } from "@/lib/jvlang-api";

export default function TaskDetailPage() {
  const { taskId } = useParams<{ taskId: string }>();
  const [task, setTask] = useState<SelectionTask | null>(null);

  const load = useCallback(() => {
    getSelectionTask(Number(taskId))
      .then(r => setTask(r.data))
      .catch(() => toast.error("加载失败"));
  }, [taskId]);

  useEffect(() => { load(); }, [load]);

  useEffect(() => {
    if (!task || (task.status !== "pending" && task.status !== "running")) return;
    const t = setInterval(load, 5000);
    return () => clearInterval(t);
  }, [task, load]);

  return (
    <div className="h-full overflow-y-auto">
      <div className="max-w-3xl mx-auto px-5 py-6 space-y-6">
        <Link href="/jvlang/selection" className="inline-flex items-center gap-1 text-sm text-neutral-500 hover:text-neutral-700">
          <ArrowLeft className="w-4 h-4" /> 返回
        </Link>
        {!task ? (
          <div className="py-16 text-center text-neutral-400">加载中...</div>
        ) : (
          <>
            <h1 className="text-xl font-bold flex items-center gap-2">
              <Sparkles className="w-6 h-6 text-[#4158d0]" />
              3e3e 选品 #{task.id}
            </h1>
            <div className="bg-white border border-[rgba(199,210,254,0.5)] rounded-xl p-6 space-y-3">
              <div className="flex items-center gap-3">
                <span className="text-sm text-neutral-500">状态</span>
                <StatusBadge status={task.status} />
              </div>
              {task.progress_pct > 0 && (
                <div>
                  <div className="text-sm text-neutral-500 mb-1">进度 {task.progress_pct}%</div>
                  <div className="w-full bg-neutral-100 rounded-full h-2">
                    <div className="bg-[#4158d0] h-2 rounded-full transition-all" style={{ width: `${task.progress_pct}%` }} />
                  </div>
                </div>
              )}
              {task.error_msg && <p className="text-red-500 text-sm">{task.error_msg}</p>}
              <div className="text-xs text-neutral-400">
                创建于 {task.created_at?.slice(0, 19)}
              </div>
            </div>
          </>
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
