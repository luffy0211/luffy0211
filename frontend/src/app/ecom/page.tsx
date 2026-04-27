"use client";

import { useCallback, useEffect, useState } from "react";
import { Sidebar } from "@/components/layout/Sidebar";
import { TopBar } from "@/components/layout/TopBar";
import { TaskForm } from "@/components/task/TaskForm";
import { AgentChat } from "@/components/agent/AgentChat";
import { FloorGallery } from "@/components/gallery/FloorGallery";
import { ModelLibrary } from "@/components/model/ModelLibrary";
import { FlatlayLibrary } from "@/components/flatlay/FlatlayLibrary";
import * as api from "@/lib/api";
import { toast } from "sonner";
import { useAppStore } from "@/lib/store";
import type { Task, TaskType, UserAccount } from "@/types";

export default function Home() {
  const { tasks, setTasks, upsertTask, removeTask, currentTaskId, setCurrentTaskId, setCurrentUser } = useAppStore();
  const [draftTaskId, setDraftTaskId] = useState<number | null>(null);
  const [currentTask, setCurrentTask] = useState<Task | null>(null);
  const [pendingType, setPendingType] = useState<TaskType>("detail");
  // 独立状态:是否显示新建表单。与 currentTaskId 解耦,
  // 这样用户在任务生成中也能点"新建",不会干扰后台正在跑的任务
  const [showNewForm, setShowNewForm] = useState(false);
  const [showModelLibrary, setShowModelLibrary] = useState(false);
  const [showFlatlayLibrary, setShowFlatlayLibrary] = useState(false);
  const [authChecked, setAuthChecked] = useState(false);
  const [user, setUser] = useState<UserAccount | null>(null);
  const [loginUsername, setLoginUsername] = useState("");
  const [loginPassword, setLoginPassword] = useState("");
  const [loginLoading, setLoginLoading] = useState(false);
  const [authMode, setAuthMode] = useState<"login" | "register">("login");
  const [regUsername, setRegUsername] = useState("");
  const [regPassword, setRegPassword] = useState("");
  const [regDisplayName, setRegDisplayName] = useState("");
  const [regInviteCode, setRegInviteCode] = useState("");
  const [regLoading, setRegLoading] = useState(false);

  const refreshTasks = useCallback(async () => {
    try {
      const r = await api.listTasks();
      setTasks(r.tasks); // 服务端数据不含草稿，草稿自动被清除
      setDraftTaskId(null);
    } catch (e) { console.error(e); }
  // setDraftTaskId 是稳定的 setState，不需要列为依赖
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [setTasks]);

  const refreshCurrentTask = useCallback(async () => {
    // 草稿任务（负 ID）绝不发请求，并主动清理
    if (!currentTaskId || currentTaskId < 0) { setCurrentTaskId(null); setCurrentTask(null); return; }
    try {
      const t = await api.getTask(currentTaskId);
      setCurrentTask(t);
      upsertTask(t);
    } catch (e) {
      if (e instanceof api.ApiError && (e.status === 404 || e.status === 403)) {
        setCurrentTaskId(null);
        setCurrentTask(null);
        await refreshTasks();
        return;
      }
      if (e instanceof api.ApiError && e.status === 401) return; // 未登录时静默，等 auth 完成后重试
      console.error(e);
    }
  }, [currentTaskId, refreshTasks, setCurrentTaskId]);

  // localStorage 里可能残留负 ID 草稿，启动时立即清理
  useEffect(() => {
    if (currentTaskId !== null && currentTaskId < 0) setCurrentTaskId(null);
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  // 表单关闭时清除草稿占位
  useEffect(() => {
    if (!showNewForm && draftTaskId !== null) {
      removeTask(draftTaskId);
      setDraftTaskId(null);
    }
  }, [showNewForm]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    api.me()
      .then((r) => { setUser(r.user); setCurrentUser(r.user); })
      .catch(() => { setUser(null); setCurrentUser(null); })
      .finally(() => setAuthChecked(true));
  }, []);

  useEffect(() => { if (user) refreshTasks(); }, [user, refreshTasks]);
  // 等 auth 确认后再拉当前任务，避免未登录时用 localStorage 里的旧 id 触发 401
  useEffect(() => { if (user) refreshCurrentTask(); }, [user, refreshCurrentTask]);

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
      setCurrentUser(r.user);
      await refreshTasks();
      toast.success("登录成功");
    } catch (err: any) {
      toast.error("登录失败: " + (err instanceof api.ApiError ? err.friendly : err.message));
    } finally {
      setLoginLoading(false);
    }
  }

  async function handleRegister(e: React.FormEvent) {
    e.preventDefault();
    setRegLoading(true);
    try {
      const r = await api.register(regUsername.trim(), regPassword, regDisplayName.trim(), regInviteCode.trim());
      api.setAuthToken(r.token);
      setUser(r.user);
      setCurrentUser(r.user);
      await refreshTasks();
      toast.success("注册成功，已自动登录");
    } catch (err: any) {
      toast.error("注册失败: " + (err instanceof api.ApiError ? err.friendly : err.message));
    } finally {
      setRegLoading(false);
    }
  }

  async function handleLogout() {
    await api.logout();
    setUser(null);
    setCurrentUser(null);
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
        {authMode === "login" ? (
          <form onSubmit={handleLogin} className="dd-card w-[360px] p-6 space-y-4 bg-white/80">
            <div>
              <div className="text-lg font-bold dd-gradient-text">登录账号</div>
              <div className="text-xs text-neutral-500 mt-1">不同账号会使用各自独立的固定模特库</div>
            </div>
            <input value={loginUsername} onChange={(e) => setLoginUsername(e.target.value)} className="dd-input w-full" placeholder="用户名" autoComplete="username" />
            <input value={loginPassword} onChange={(e) => setLoginPassword(e.target.value)} className="dd-input w-full" placeholder="密码" type="password" autoComplete="current-password" />
            <button disabled={loginLoading} className="dd-btn-primary w-full h-10 rounded-xl text-sm font-bold text-white">
              {loginLoading ? "登录中…" : "登录"}
            </button>
            <div className="text-center text-xs text-neutral-400">
              没有账号？
              <button type="button" onClick={() => setAuthMode("register")} className="text-[#756aff] hover:underline ml-1">
                用邀请码注册
              </button>
            </div>
          </form>
        ) : (
          <form onSubmit={handleRegister} className="dd-card w-[360px] p-6 space-y-4 bg-white/80">
            <div>
              <div className="text-lg font-bold dd-gradient-text">注册账号</div>
              <div className="text-xs text-neutral-500 mt-1">需要管理员提供邀请码</div>
            </div>
            <input value={regDisplayName} onChange={(e) => setRegDisplayName(e.target.value)} className="dd-input w-full" placeholder="昵称（可选）" />
            <input value={regUsername} onChange={(e) => setRegUsername(e.target.value)} className="dd-input w-full" placeholder="用户名" autoComplete="username" required />
            <input value={regPassword} onChange={(e) => setRegPassword(e.target.value)} className="dd-input w-full" placeholder="密码" type="password" autoComplete="new-password" required />
            <input value={regInviteCode} onChange={(e) => setRegInviteCode(e.target.value)} className="dd-input w-full" placeholder="邀请码" required />
            <button disabled={regLoading} className="dd-btn-primary w-full h-10 rounded-xl text-sm font-bold text-white">
              {regLoading ? "注册中…" : "注册并登录"}
            </button>
            <div className="text-center text-xs text-neutral-400">
              已有账号？
              <button type="button" onClick={() => setAuthMode("login")} className="text-[#756aff] hover:underline ml-1">
                返回登录
              </button>
            </div>
          </form>
        )}
      </div>
    );
  }

  return (
    <div className="h-full flex flex-col overflow-hidden">
      <TopBar
        onOpenModelLibrary={() => { setShowNewForm(false); setShowModelLibrary(true); setShowFlatlayLibrary(false); }}
        onOpenFlatlayLibrary={() => { setShowNewForm(false); setShowFlatlayLibrary(true); setShowModelLibrary(false); }}
      />
      <div className="h-8 px-4 border-b border-[rgba(199,210,254,0.5)] bg-white/60 flex items-center justify-end gap-3 text-xs text-neutral-500">
        <span>当前账号：{user.display_name || user.username}</span>
        <button onClick={handleLogout} className="text-[#756aff] hover:underline">退出</button>
      </div>
      <div className="flex-1 flex overflow-hidden">
        <Sidebar
          tasks={tasks.filter((t) => t.type !== "video")}
          currentId={showForm ? null : currentTaskId}
          onSelect={(id) => {
            if (id < 0) return; // 草稿占位，忽略点击
            setShowModelLibrary(false);
            setShowFlatlayLibrary(false);
            setShowNewForm(false);
            setCurrentTaskId(id);
            if (draftTaskId !== null) { removeTask(draftTaskId); setDraftTaskId(null); }
          }}
          onRefresh={refreshTasks}
          onNewTask={(t) => {
            setShowModelLibrary(false);
            setShowFlatlayLibrary(false);
            setPendingType(t);
            setShowNewForm(true);
            // 先清除所有残留草稿（负 ID），避免多次点击堆积
            tasks.filter((task) => task.id < 0).forEach((task) => removeTask(task.id));
            const typeLabel: Record<string, string> = { hero: "主图", detail: "详情", replica: "复刻" };
            const draftId = -Date.now();
            const now = new Date().toISOString();
            const draft: Task = {
              id: draftId,
              type: t,
              title: `新建${typeLabel[t] ?? ""}任务`,
              status: "collecting",
              plan_selected: null,
              upload_ids: [],
              settings: {},
              product_info: null,
              plans: null,
              created_at: now,
              updated_at: now,
            };
            setDraftTaskId(draftId);
            upsertTask(draft);
          }}
        />

        <main className="flex-1 flex overflow-hidden">
          {showModelLibrary ? (
            <ModelLibrary onBack={() => setShowModelLibrary(false)} />
          ) : showFlatlayLibrary ? (
            <FlatlayLibrary onBack={() => setShowFlatlayLibrary(false)} />
          ) : (
            <>
              {/* 中间栏 */}
              <div className="w-[440px] min-w-[440px] border-r border-[rgba(199,210,254,0.5)] bg-white/40">
                {showForm ? (
                  <TaskForm
                    defaultType={pendingType}
                    onCreated={async (id) => {
                      // 移除占位草稿，刷新真实任务列表
                      if (draftTaskId !== null) {
                        removeTask(draftTaskId);
                        setDraftTaskId(null);
                      }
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
