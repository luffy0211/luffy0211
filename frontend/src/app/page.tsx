"use client";

import { useCallback, useEffect, useState } from "react";
import { Sidebar } from "@/components/layout/Sidebar";
import { TopBar } from "@/components/layout/TopBar";
import { TaskForm } from "@/components/task/TaskForm";
import { AgentChat } from "@/components/agent/AgentChat";
import { FloorGallery } from "@/components/gallery/FloorGallery";
import { VideoPanel } from "@/components/gallery/VideoPanel";
import { ModelLibrary } from "@/components/model/ModelLibrary";
import * as api from "@/lib/api";
import { toast } from "sonner";
import { useAppStore } from "@/lib/store";
import type { Task, TaskType, UserAccount } from "@/types";

export default function Home() {
  const { tasks, setTasks, currentTaskId, setCurrentTaskId } = useAppStore();
  const [currentTask, setCurrentTask] = useState<Task | null>(null);
  const [pendingType, setPendingType] = useState<TaskType>("detail");
  // 独立状态:是否显示新建表单。与 currentTaskId 解耦,
  // 这样用户在任务生成中也能点"新建",不会干扰后台正在跑的任务
  const [showNewForm, setShowNewForm] = useState(false);
  const [showModelLibrary, setShowModelLibrary] = useState(false);
  const [authChecked, setAuthChecked] = useState(false);
  const [user, setUser] = useState<UserAccount | null>(null);
  const [loginUsername, setLoginUsername] = useState("admin");
  const [loginPassword, setLoginPassword] = useState("admin123");
  const [loginLoading, setLoginLoading] = useState(false);

  const refreshTasks = useCallback(async () => {
    try {
      const r = await api.listTasks();
      setTasks(r.tasks);
    } catch (e) { console.error(e); }
  }, [setTasks]);

  const refreshCurrentTask = useCallback(async () => {
    if (!currentTaskId) { setCurrentTask(null); return; }
    try {
      const t = await api.getTask(currentTaskId);
      setCurrentTask(t);
    } catch (e) {
      if (e instanceof api.ApiError && e.status === 404) {
        setCurrentTaskId(null);
        setCurrentTask(null);
        await refreshTasks();
        return;
      }
      console.error(e);
    }
  }, [currentTaskId, refreshTasks, setCurrentTaskId]);

  useEffect(() => {
    api.me()
      .then((r) => setUser(r.user))
      .catch(() => setUser(null))
      .finally(() => setAuthChecked(true));
  }, []);

  useEffect(() => { if (user) refreshTasks(); }, [user, refreshTasks]);
  useEffect(() => { refreshCurrentTask(); }, [refreshCurrentTask]);

  useEffect(() => {
    if (currentTask?.status !== "generating") return;
    const t = setInterval(refreshCurrentTask, 2500);
    return () => clearInterval(t);
  }, [currentTask?.status, refreshCurrentTask]);

  // 全局任务轮询:只要有任意任务在 generating / planning,就刷新列表
  useEffect(() => {
    const hasActive = tasks.some((t) => t.status === "generating" || t.status === "planning");
    if (!hasActive) return;
    const t = setInterval(refreshTasks, 15000);
    return () => clearInterval(t);
  }, [tasks, refreshTasks]);

  async function handleStartGenerate() {
    if (!currentTaskId) return;
    try {
      // 不依赖 React state — 直接拉最新 task,避免 confirmPlan 后的竞态
      const t = await api.getTask(currentTaskId);
      const count = t.settings?.floors_count || (t.type === "hero" ? 5 : 6);
      console.log("[handleStartGenerate] task=", t.id, "status=", t.status, "count=", count);

      await api.planFloors(currentTaskId, count);
      await refreshCurrentTask();

      const r = await api.startGeneration(currentTaskId);
      console.log("[handleStartGenerate] started:", r);
      await refreshCurrentTask();
    } catch (e: any) {
      console.error("[handleStartGenerate] failed:", e);
      const msg = e instanceof api.ApiError ? e.friendly : (e?.message || "未知错误");
      toast.error(`启动生成失败:${msg}`, { description: '任务保持在"已确认"状态,可再次点击"开始生成"重试' });
      await refreshCurrentTask();
    }
  }

  async function handleLogin(e: React.FormEvent) {
    e.preventDefault();
    setLoginLoading(true);
    try {
      const r = await api.login(loginUsername.trim(), loginPassword);
      setUser(r.user);
      await refreshTasks();
      toast.success("登录成功");
    } catch (err: any) {
      toast.error("登录失败: " + (err instanceof api.ApiError ? err.friendly : err.message));
    } finally {
      setLoginLoading(false);
    }
  }

  async function handleLogout() {
    await api.logout();
    setUser(null);
    setTasks([]);
    setCurrentTask(null);
    setCurrentTaskId(null);
  }

  // 中间栏显示什么:新建表单优先,其次当前任务对话,否则空态表单(首次进入)
  const showForm = showNewForm || !currentTask;

  if (!authChecked) {
    return <div className="h-screen flex items-center justify-center bg-[#f6f4ff] text-sm text-neutral-500">正在检查登录状态…</div>;
  }

  if (!user) {
    return (
      <div className="h-screen flex items-center justify-center bg-gradient-to-br from-[#f0f2ff] via-[#eef3ff] to-[#f6f4ff]">
        <form onSubmit={handleLogin} className="dd-card w-[360px] p-6 space-y-4 bg-white/80">
          <div>
            <div className="text-lg font-bold dd-gradient-text">登录账号</div>
            <div className="text-xs text-neutral-500 mt-1">不同账号会使用各自独立的固定模特库</div>
          </div>
          <input value={loginUsername} onChange={(e) => setLoginUsername(e.target.value)} className="dd-input w-full" placeholder="用户名" />
          <input value={loginPassword} onChange={(e) => setLoginPassword(e.target.value)} className="dd-input w-full" placeholder="密码" type="password" />
          <button disabled={loginLoading} className="dd-btn-primary w-full h-10 rounded-xl text-sm font-bold text-white">
            {loginLoading ? "登录中…" : "登录"}
          </button>
          <div className="text-[11px] text-neutral-400 text-center">默认账号：admin / admin123，可用环境变量修改</div>
        </form>
      </div>
    );
  }

  return (
    <div className="h-screen flex flex-col bg-gradient-to-br from-[#f0f2ff] via-[#eef3ff] to-[#f6f4ff]">
      <TopBar onOpenModelLibrary={() => { setShowNewForm(false); setShowModelLibrary(true); }} />
      <div className="h-8 px-4 border-b border-[rgba(199,210,254,0.5)] bg-white/60 flex items-center justify-end gap-3 text-xs text-neutral-500">
        <span>当前账号：{user.display_name || user.username}</span>
        <button onClick={handleLogout} className="text-[#756aff] hover:underline">退出</button>
      </div>
      <div className="flex-1 flex overflow-hidden">
        <Sidebar
          tasks={tasks}
          currentId={showForm ? null : currentTaskId}
          onSelect={(id) => { setShowModelLibrary(false); setShowNewForm(false); setCurrentTaskId(id); }}
          onRefresh={refreshTasks}
          onNewTask={(t) => { setShowModelLibrary(false); setPendingType(t); setShowNewForm(true); }}
        />

        <main className="flex-1 flex overflow-hidden">
          {showModelLibrary ? (
            <ModelLibrary onBack={() => setShowModelLibrary(false)} />
          ) : showForm && pendingType === "video" ? (
            <VideoPanel onBack={() => setShowNewForm(false)} />
          ) : (
            <>
              {/* 中间栏 */}
              <div className="w-[440px] min-w-[440px] border-r border-[rgba(199,210,254,0.5)] bg-white/40">
                {showForm ? (
                  <TaskForm
                    defaultType={pendingType}
                    onCreated={async (id) => {
                      setShowNewForm(false);
                      setCurrentTaskId(id);
                      await refreshTasks();
                      try {
                        const t = await api.getTask(id);
                        setCurrentTask(t);
                      } catch (e) {
                        console.error(e);
                      }
                    }}
                  />
                ) : (
                  <AgentChat
                    task={currentTask!}
                    onTaskUpdate={refreshCurrentTask}
                    onStartGenerate={handleStartGenerate}
                  />
                )}
              </div>

              {/* 右侧 */}
              <div className="flex-1 overflow-hidden">
                {showForm ? (
                  <FloorGalleryEmpty />
                ) : (
                  <FloorGallery task={currentTask!} onRefresh={refreshCurrentTask} />
                )}
              </div>
            </>
          )}
        </main>
      </div>
    </div>
  );
}

function FloorGalleryEmpty() {
  return (
    <div className="h-full flex flex-col">
      <div className="px-5 py-3 border-b border-[rgba(199,210,254,0.5)] bg-white/70 flex items-center gap-3">
        <div className="text-xs font-semibold text-neutral-500">操作引导:</div>
        <div className="flex-1 flex items-center gap-1 text-xs">
          {["输入信息", "定制方案", "确认方案", "生成图片", "打包下载"].map((s, i) => (
            <div key={i} className="flex items-center gap-1">
              <div className={`w-5 h-5 rounded-full flex items-center justify-center text-[10px] font-bold ${
                i === 0 ? "bg-gradient-to-br from-[#4158d0] to-[#c850c0] text-white" : "bg-neutral-200 text-neutral-400"
              }`}>{i + 1}</div>
              <span className={i === 0 ? "text-neutral-700 font-medium" : "text-neutral-400"}>{s}</span>
              {i < 4 && <div className="w-6 h-0.5 mx-1 bg-neutral-200" />}
            </div>
          ))}
        </div>
      </div>
      <div className="flex-1 flex items-center justify-center">
        <div className="text-center text-neutral-400">
          <div className="w-28 h-28 mx-auto mb-3 rounded-full bg-gradient-to-br from-[#edeefe] to-[#f6f4ff] flex items-center justify-center text-4xl">
            📥
          </div>
          <div className="text-sm font-semibold dd-gradient-text">智能详情生成</div>
          <div className="text-xs mt-1.5">请先在左侧填写商品信息表单</div>
        </div>
      </div>
    </div>
  );
}
