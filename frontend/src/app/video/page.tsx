"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { VideoPanel } from "@/components/gallery/VideoPanel";
import * as api from "@/lib/api";
import { toast } from "sonner";
import { useAppStore } from "@/lib/store";
import { Copy, Trash2, Loader2, Video, Plus } from "lucide-react";
import type { Task } from "@/types";

export default function VideoPage() {
  const { tasks, setTasks, currentTaskId, setCurrentTaskId, setCurrentUser } = useAppStore();
  const [currentTask, setCurrentTask] = useState<Task | null>(null);
  const [showNewForm, setShowNewForm] = useState(false);
  const [authChecked, setAuthChecked] = useState(false);
  const [user, setUser] = useState<any>(null);
  const pollSeqRef = useRef(0);

  const videoTasks = tasks.filter((t) => t.type === "video");

  const refreshTasks = useCallback(async () => {
    try {
      const r = await api.listTasks();
      setTasks(r.tasks);
    } catch (e) { console.error(e); }
  }, [setTasks]);

  const refreshCurrentTask = useCallback(async () => {
    if (!currentTaskId || currentTaskId < 0) { setCurrentTaskId(null); setCurrentTask(null); return; }
    const seq = ++pollSeqRef.current;
    try {
      const t = await api.getTask(currentTaskId);
      if (seq !== pollSeqRef.current) return; // 旧响应丢弃
      setCurrentTask(t);
    } catch (e) {
      if (seq !== pollSeqRef.current) return;
      if (e instanceof api.ApiError && (e.status === 404 || e.status === 403)) {
        setCurrentTaskId(null);
        setCurrentTask(null);
      }
    }
  }, [currentTaskId, setCurrentTaskId]);

  useEffect(() => {
    api.me()
      .then((r) => { setUser(r.user); setCurrentUser(r.user); })
      .catch(() => { setUser(null); })
      .finally(() => setAuthChecked(true));
  }, [setCurrentUser]);

  useEffect(() => { if (user) refreshTasks(); }, [user, refreshTasks]);
  useEffect(() => { if (user) refreshCurrentTask(); }, [user, refreshCurrentTask]);

  // 当前任务生成中时轮询
  useEffect(() => {
    if (currentTask?.status !== "generating") return;
    const t = setInterval(refreshCurrentTask, 3000);
    return () => clearInterval(t);
  }, [currentTask?.status, refreshCurrentTask]);

  const isVideoView = !showNewForm && currentTask?.type === "video";
  const panelMode = isVideoView ? "view" : "new";

  if (!authChecked) {
    return <div className="h-full flex items-center justify-center text-sm text-neutral-400">正在检查登录状态…</div>;
  }
  if (!user) {
    return <div className="h-full flex items-center justify-center text-sm text-neutral-400">请先在「图片优化」页面登录账号</div>;
  }

  return (
    <div className="h-full flex overflow-hidden">
      {/* 左侧:视频任务列表 */}
      <aside className="w-[240px] shrink-0 flex flex-col border-r border-[rgba(199,210,254,0.5)] bg-white/70 backdrop-blur-xl">
        <div className="p-3">
          <button
            onClick={() => { setShowNewForm(true); setCurrentTaskId(null); setCurrentTask(null); }}
            className="dd-button w-full gap-2"
          >
            <Plus className="w-4 h-4" />
            新建视频
          </button>
        </div>

        <div className="flex-1 overflow-y-auto px-3 space-y-2 pb-3">
          {videoTasks.length === 0 && (
            <div className="text-center text-xs text-neutral-400 py-12">
              <div className="text-3xl mb-2">🎬</div>
              暂无视频任务
            </div>
          )}
          {videoTasks.map((t) => (
            <VideoTaskCard
              key={t.id}
              task={t}
              active={!showNewForm && t.id === currentTaskId}
              onSelect={() => {
                setShowNewForm(false);
                setCurrentTaskId(t.id);
              }}
              onDelete={async () => {
                if (!confirm(`删除视频「${t.title}」?`)) return;
                try {
                  await api.deleteTask(t.id);
                  if (currentTaskId === t.id) { setCurrentTaskId(null); setCurrentTask(null); }
                  await refreshTasks();
                } catch (e: any) {
                  toast.error("删除失败: " + (e instanceof api.ApiError ? e.friendly : e.message));
                }
              }}
            />
          ))}
        </div>
      </aside>

      {/* 右侧:VideoPanel */}
      <div className="flex-1 overflow-hidden">
        <VideoPanel
          mode={panelMode}
          task={isVideoView ? currentTask : undefined}
          onCreated={async (id) => {
            setShowNewForm(false);
            setCurrentTaskId(id);
            await refreshTasks();
            try {
              const t = await api.getTask(id);
              setCurrentTask(t);
            } catch (e) { console.error(e); }
          }}
          onNew={() => { setShowNewForm(true); setCurrentTaskId(null); setCurrentTask(null); }}
        />
      </div>
    </div>
  );
}

function VideoTaskCard({ task, active, onSelect, onDelete }: {
  task: Task;
  active: boolean;
  onSelect: () => void;
  onDelete: () => void;
}) {
  const statusLabel: Record<string, string> = {
    generating: "生成中", done: "已完成", failed: "失败", collecting: "等待",
  };
  const statusColor: Record<string, { bg: string; fg: string }> = {
    generating: { bg: "#fed7aa", fg: "#c2410c" },
    done: { bg: "#d1fae5", fg: "#059669" },
    failed: { bg: "#fecaca", fg: "#b91c1c" },
    collecting: { bg: "#e0e7ff", fg: "#4158d0" },
  };
  const sc = statusColor[task.status] || { bg: "#e5e7eb", fg: "#374151" };

  return (
    <div
      onClick={onSelect}
      className={`group relative cursor-pointer rounded-2xl border p-3 transition ${
        active
          ? "border-[#756aff] bg-gradient-to-br from-[#edeefe] to-[#f6f4ff] shadow-[0_8px_24px_rgba(117,106,255,0.2)]"
          : "border-[rgba(199,210,254,0.5)] bg-white/78 hover:border-[rgba(117,106,255,0.45)]"
      }`}
    >
      <div className="flex items-start gap-2">
        <div className="w-10 h-10 rounded-lg bg-gradient-to-br from-[#4158d0]/10 to-[#c850c0]/10 flex items-center justify-center flex-shrink-0">
          <Video className="w-5 h-5 text-[#756aff]" />
        </div>
        <div className="flex-1 min-w-0">
          <div className="text-xs font-medium truncate">{task.title}</div>
          <div className="text-[10px] text-neutral-400 mt-0.5">
            {new Date(task.created_at).toLocaleString("zh-CN", { month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit" })}
          </div>
          <div className="mt-1 flex items-center gap-1">
            <span className="inline-flex items-center gap-1 h-4 px-1.5 rounded-full text-[10px] font-semibold" style={{ background: sc.bg, color: sc.fg }}>
              {task.status === "generating" && <Loader2 className="w-2 h-2 animate-spin" />}
              {statusLabel[task.status] ?? task.status}
            </span>
          </div>
        </div>
      </div>
      <button
        onClick={(e) => { e.stopPropagation(); onDelete(); }}
        className="absolute top-2 right-2 opacity-0 group-hover:opacity-100 p-1 rounded hover:bg-red-100"
      >
        <Trash2 className="w-3 h-3 text-red-500" />
      </button>
    </div>
  );
}
