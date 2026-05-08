"use client";

import { useState } from "react";
import { Check, ChevronDown, Loader2, XCircle, Trash2 } from "lucide-react";
import { cancelTask, batchDeleteTasks, type Task } from "@/lib/jvlang-api";
import { useCheckboxSelection, usePolling } from "@/lib/hooks";
import { statusBadge } from "@/lib/task-utils";
import { toast } from "sonner";

interface TaskTableProps {
  tasks: Task[];
  typeLabel: string;
  typeBadgeCls: string;
  onReload: () => void;
}

export default function TaskTable({ tasks, typeLabel, typeBadgeCls, onReload }: TaskTableProps) {
  const [expandedId, setExpandedId] = useState<number | null>(null);
  const { selected, toggle, toggleAll, isAllSelected, setSelected } = useCheckboxSelection(tasks);

  usePolling(onReload, tasks.some((t) => t.status === "running" || t.status === "pending"));

  const handleCancel = async (id: number) => {
    if (!confirm("确定取消该任务？")) return;
    try { await cancelTask(id); toast.success("已取消"); onReload(); }
    catch (err: unknown) { toast.error((err as Error).message || "取消失败"); }
  };

  const handleBatchDelete = async () => {
    if (selected.size === 0) return;
    if (!confirm(`确认删除 ${selected.size} 个任务？`)) return;
    try {
      await batchDeleteTasks(Array.from(selected));
      toast.success(`已删除 ${selected.size} 个任务`);
      setSelected(new Set());
      onReload();
    } catch {
      toast.error("批量删除失败");
    }
  };

  return (
    <div className="relative">
      <div
        className={`fixed left-1/2 top-20 z-20 flex -translate-x-1/2 items-center gap-4 rounded-full border border-[rgba(199,210,254,0.7)] bg-white/90 px-5 py-3 text-neutral-800 shadow-[0_16px_42px_rgba(65,88,208,0.16)] backdrop-blur transition-all duration-300 ${
          selected.size > 0 ? "translate-y-0 opacity-100" : "pointer-events-none -translate-y-4 opacity-0"
        }`}
      >
        <span className="text-sm font-semibold">已选择 {selected.size} 个任务</span>
        <div className="h-4 w-px bg-indigo-100" />
        <button onClick={handleBatchDelete} className="dd-button-soft gap-1 !text-red-500 hover:!bg-red-50 text-xs">
          <Trash2 size={14} /> 批量删除
        </button>
      </div>

      {tasks.length > 0 ? (
        <div className="dd-table">
          <table className="w-full text-sm">
            <thead>
              <tr>
                <th className="px-3 py-2 w-8">
                  <input type="checkbox" checked={isAllSelected} onChange={toggleAll} className="w-4 h-4 rounded border-gray-300 text-blue-600 cursor-pointer" />
                </th>
                <th className="px-3 py-2 text-left w-8" />
                <th className="px-3 py-2 text-left">类型</th>
                <th className="px-3 py-2 text-left">状态</th>
                <th className="px-3 py-2 text-left">创建时间</th>
                <th className="px-3 py-2 text-left">进度</th>
                <th className="px-3 py-2 text-right">操作</th>
              </tr>
            </thead>
            <tbody>
              {tasks.map((task) => {
                const successCount = (task.items || []).filter((i) => i.status === "success").length;
                const totalCount = (task.items || []).length;
                const pct = totalCount > 0 ? Math.round((successCount / totalCount) * 100) : 0;
                return (
                  <>
                    <tr key={task.id} className="hover:bg-neutral-50">
                      <td className="px-3 py-2">
                        <input type="checkbox" checked={selected.has(task.id)} onChange={() => toggle(task.id)} className="w-4 h-4 rounded border-gray-300 text-blue-600 cursor-pointer" />
                      </td>
                      <td className="px-3 py-2 cursor-pointer" onClick={() => setExpandedId(expandedId === task.id ? null : task.id)}>
                        <ChevronDown className={`w-3.5 h-3.5 transition ${expandedId === task.id ? "rotate-180" : ""}`} />
                      </td>
                      <td className="px-3 py-2"><span className={`dd-badge ${typeBadgeCls} text-[11px]`}>{typeLabel}</span></td>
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
                      <tr><td colSpan={7} className="px-6 py-2 bg-neutral-50 text-xs">
                        <div className="font-medium text-neutral-600 mb-1">执行明细</div>
                        {(task.items || []).length === 0 ? <span className="text-neutral-400">暂无明细</span> :
                          (task.items || []).map((item, i) => (
                            <div key={i} className="flex items-center gap-2 py-0.5">
                              {item.status === "success" ? <Check className="w-3 h-3 text-green-500" /> :
                               item.status === "failed" ? <XCircle className="w-3 h-3 text-red-500" /> :
                               <Loader2 className="w-3 h-3 animate-spin text-neutral-400" />}
                              <span className="text-neutral-500">{item.url || `商品#${item.product_id}`}</span>
                              {item.platform && <span className="text-neutral-400">→ {item.platform}</span>}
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
      ) : (
        <div className="text-center text-neutral-400 text-xs py-10">暂无任务</div>
      )}
    </div>
  );
}
