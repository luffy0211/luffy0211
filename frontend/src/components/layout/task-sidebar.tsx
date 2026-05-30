"use client";

import { useState } from "react";
import type { Task, TaskType } from "@/types";
import * as api from "@/lib/api";
import { Plus, Copy, Trash2, Search, Star, List, Loader2 } from "lucide-react";

interface Props {
  tasks: Task[];
  currentId: number | null;
  onSelect: (id: number) => void;
  onRefresh: () => Promise<void>;
  onNewTask: (type: TaskType) => void;
}

export function Sidebar({ tasks, currentId, onSelect, onRefresh, onNewTask }: Props) {
  const [q, setQ] = useState("");
  const [filterType, setFilterType] = useState<"all" | TaskType>("all");
  const [favOnly, setFavOnly] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);

  const filtered = tasks.filter((t) => {
    if (filterType !== "all" && t.type !== filterType) return false;
    if (q && !(t.title || "").toLowerCase().includes(q.toLowerCase())) return false;
    return true;
  });

  return (
    <aside className="w-[300px] bg-white/70 backdrop-blur-sm border-r border-[rgba(199,210,254,0.5)] flex flex-col h-full">
      {/* 新增任务按钮 */}
      <div className="p-3 flex gap-2 relative">
        <button
          onClick={() => setMenuOpen((v) => !v)}
          className="dd-btn-primary flex-1 h-10 rounded-xl flex items-center justify-center gap-1 font-semibold text-white"
        >
          <Plus className="w-4 h-4" />
          新增任务
        </button>
        <button className="w-10 h-10 rounded-xl border border-[rgba(199,210,254,0.6)] bg-white flex items-center justify-center hover:bg-neutral-50">
          <List className="w-4 h-4 text-neutral-500" />
        </button>

        {menuOpen && (
          <div className="absolute left-3 right-3 top-14 z-20 bg-white rounded-xl shadow-lg border border-[rgba(199,210,254,0.6)] overflow-hidden">
            {[
              { t: "hero" as const, label: "新增主图任务" },
              { t: "detail" as const, label: "新增详情任务" },
              { t: "replica" as const, label: "新增复刻任务" },
              { t: "video" as const, label: "新增视频任务" },
            ].map((x) => (
              <button
                key={x.t}
                onClick={() => {
                  onNewTask(x.t);
                  setMenuOpen(false);
                }}
                className="w-full px-4 py-3 text-left text-sm hover:bg-[rgba(65,88,208,0.06)] border-b last:border-b-0 border-[rgba(199,210,254,0.4)]"
              >
                {x.label}
              </button>
            ))}
          </div>
        )}
      </div>

      {/* 任务列表 */}
      <div className="flex-1 overflow-y-auto px-3 space-y-2">
        {filtered.length === 0 && (
          <div className="text-center text-xs text-neutral-400 py-12">
            <div className="text-3xl mb-2">📋</div>
            暂无任务
          </div>
        )}
        {filtered.map((t) => (
          <TaskCard
            key={t.id}
            task={t}
            active={t.id === currentId}
            onSelect={() => onSelect(t.id)}
            onCopy={async () => {
              await api.copyTask(t.id);
              onRefresh();
            }}
            onDelete={async () => {
              if (!confirm(`删除任务 "${t.title}"?`)) return;
              await api.deleteTask(t.id);
              onRefresh();
            }}
          />
        ))}
      </div>

      {/* 底部过滤 */}
      <div className="p-3 border-t border-[rgba(199,210,254,0.4)] space-y-2">
        <div className="relative">
          <Search className="w-3.5 h-3.5 absolute left-3 top-2.5 text-neutral-400" />
          <input
            placeholder="搜索任务..."
            value={q}
            onChange={(e) => setQ(e.target.value)}
            className="w-full pl-8 pr-2 h-9 rounded-lg bg-[#f0f2ff] border border-[rgba(65,88,208,0.2)] text-xs focus:outline-none focus:border-[rgba(65,88,208,0.5)]"
          />
        </div>
        <div className="flex items-center gap-2">
          <select
            value={filterType}
            onChange={(e) => setFilterType(e.target.value as any)}
            className="flex-1 h-8 rounded-md border border-[rgba(65,88,208,0.2)] bg-white text-xs px-2"
          >
            <option value="all">全部</option>
            <option value="detail">详情页</option>
            <option value="hero">主图</option>
            <option value="replica">复刻</option>
            <option value="video">视频</option>
          </select>
          <label className="flex items-center gap-1 text-xs text-neutral-600 cursor-pointer">
            <input type="checkbox" checked={favOnly} onChange={(e) => setFavOnly(e.target.checked)} className="accent-[#4158d0]" />
            收藏
          </label>
        </div>
      </div>
    </aside>
  );
}

function TaskCard({
  task,
  active,
  onSelect,
  onCopy,
  onDelete,
}: {
  task: Task;
  active: boolean;
  onSelect: () => void;
  onCopy: () => void;
  onDelete: () => void;
}) {
  const typeBadge: Record<string, { text: string; bg: string }> = {
    hero: { text: "主", bg: "#fabe51" },
    detail: { text: "详", bg: "#f57616" },
    replica: { text: "刻", bg: "#c850c0" },
    video: { text: "频", bg: "#4158d0" },
  };
  const b = typeBadge[task.type] || typeBadge.detail;
  const statusLabel = labelOfStatus(task.status);
  const statusBg = colorOfStatus(task.status);

  return (
    <div
      onClick={onSelect}
      className={`group relative bg-white rounded-2xl p-3 cursor-pointer transition border ${
        active
          ? "border-[#756aff] shadow-[0_4px_20px_rgba(117,106,255,0.2)] bg-gradient-to-br from-[#edeefe] to-[#f6f4ff]"
          : "border-[rgba(199,210,254,0.4)] hover:border-[rgba(117,106,255,0.4)] hover:shadow-md"
      }`}
    >
      <div className="flex items-start gap-2">
        <div className="relative w-11 h-11 flex-shrink-0 rounded-lg bg-neutral-100 overflow-hidden">
          <div className="w-full h-full flex items-center justify-center text-neutral-300 text-xl">📦</div>
          <span
            style={{ background: b.bg }}
            className="absolute -top-0 -left-0 px-1 h-4 text-[10px] font-bold text-white rounded-br-md flex items-center"
          >
            {b.text}
          </span>
        </div>
        <div className="flex-1 min-w-0">
          <div className="text-sm font-medium truncate">{task.title}</div>
          <div className="text-[11px] text-neutral-400 mt-0.5">
            {new Date(task.created_at).toLocaleString("zh-CN", { month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit" })}
          </div>
          <div className="mt-1.5 flex items-center gap-1.5">
            <span className="inline-flex items-center gap-1 h-5 px-2 rounded-full text-[10px] font-semibold" style={{ background: statusBg.bg, color: statusBg.fg }}>
              {task.status === "generating" && <Loader2 className="w-2.5 h-2.5 animate-spin" />}
              {statusLabel}
            </span>
          </div>
        </div>
      </div>

      <div className="absolute top-2 right-2 opacity-0 group-hover:opacity-100 flex gap-0.5">
        <button onClick={(e) => { e.stopPropagation(); onCopy(); }} title="复制" className="p-1 rounded hover:bg-white/70">
          <Copy className="w-3 h-3 text-neutral-500" />
        </button>
        <button onClick={(e) => { e.stopPropagation(); onDelete(); }} title="删除" className="p-1 rounded hover:bg-red-100">
          <Trash2 className="w-3 h-3 text-red-500" />
        </button>
      </div>
    </div>
  );
}

function labelOfStatus(s: string): string {
  return ({
    collecting: "等待输入",
    planning: "方案中",
    confirmed: "已确认",
    generating: "生成中",
    done: "已完成",
    failed: "失败",
  } as any)[s] || s;
}
function colorOfStatus(s: string): { bg: string; fg: string } {
  return ({
    collecting: { bg: "#fef3c7", fg: "#b45309" },
    planning: { bg: "#e0e7ff", fg: "#4158d0" },
    confirmed: { bg: "#ddd6fe", fg: "#6d28d9" },
    generating: { bg: "#fed7aa", fg: "#c2410c" },
    done: { bg: "#d1fae5", fg: "#059669" },
    failed: { bg: "#fecaca", fg: "#b91c1c" },
  } as any)[s] || { bg: "#e5e7eb", fg: "#374151" };
}
