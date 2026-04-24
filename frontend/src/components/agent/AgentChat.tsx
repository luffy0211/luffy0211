"use client";

import { useEffect, useRef, useState } from "react";
import type { Task, Plan } from "@/types";
import * as api from "@/lib/api";
import { toast } from "sonner";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { Send, Sparkles, CheckCircle2, Loader2, Paperclip, Bot, Star } from "lucide-react";

interface Props {
  task: Task;
  onTaskUpdate: () => Promise<void>;
  onStartGenerate: () => Promise<void>;
}

export function AgentChat({ task, onTaskUpdate, onStartGenerate }: Props) {
  const [messages, setMessages] = useState<{ role: string; content: string }[]>([]);
  const [input, setInput] = useState("");
  const [streaming, setStreaming] = useState(false);
  const [planning, setPlanning] = useState(false);
  const [confirming, setConfirming] = useState<string | null>(null);
  const scrollRef = useRef<HTMLDivElement>(null);

  // 只在切换任务时全量重置,避免流式过程中父组件刷新 task.messages 冲掉正在流的气泡
  useEffect(() => {
    setMessages((task.messages || []).map((m) => ({ role: m.role, content: m.content })));
  }, [task.id]); // eslint-disable-line react-hooks/exhaustive-deps

  // 任务切回来时也刷一次(处理任务后台完成时的最终消息)—— 仅在不在流式时
  useEffect(() => {
    if (streaming) return;
    const server = task.messages || [];
    setMessages((prev) => {
      // 若本地气泡数小于服务端,取服务端(覆盖);否则保留本地(流式中)
      if (server.length >= prev.length) {
        return server.map((m) => ({ role: m.role, content: m.content }));
      }
      return prev;
    });
  }, [task.messages?.length, streaming]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight, behavior: "smooth" });
  }, [messages.length, streaming]);

  const plans: Plan[] = task.plans?.plans || [];
  const locked = task.status === "confirmed" || task.status === "generating" || task.status === "done";

  async function handleSend() {
    if (!input.trim() || streaming) return;
    const userMsg = input.trim();
    setInput("");

    // 智能触发:用户在 collecting 阶段说"继续"/"生成方案",自动生成 3 方案
    // 用正则先筛,命中后再用 getTask() 拉最新状态判断(避免闭包里的 task.status/plans 过期)
    const maybeTrigger = /^(继续|go|生成方案|ok|好|是的|可以|没问题)[\s,。!]*$/i.test(userMsg);

    setMessages((prev) => [...prev, { role: "user", content: userMsg }]);

    let triggerPlan = false;
    if (maybeTrigger) {
      try {
        const fresh = await api.getTask(task.id);
        triggerPlan =
          fresh.status === "collecting" &&
          (fresh.plans?.plans?.length || 0) === 0;
      } catch {
        triggerPlan = task.status === "collecting" && plans.length === 0;
      }
    }

    if (triggerPlan) {
      setPlanning(true);
      try {
        const res = await api.generatePlans(task.id, "");
        await onTaskUpdate();
        if (!res.ready) {
          // 后端已经把 readiness 表格写进 messages,onTaskUpdate 拉回来即可,不再重复弹消息
          console.log("[AgentChat] readiness gate: not ready", res.readiness);
        }
      } catch (e: any) {
        setMessages((prev) => [...prev, { role: "assistant", content: `❌ 方案生成失败: ${e.message}` }]);
      } finally {
        setPlanning(false);
      }
      return;
    }

    // 正常流式对话
    setMessages((prev) => [...prev, { role: "assistant", content: "" }]);
    setStreaming(true);
    let assistantFinal = "";
    try {
      await api.agentChat(task.id, userMsg, (delta) => {
        assistantFinal += delta;
        setMessages((prev) => {
          const copy = [...prev];
          copy[copy.length - 1] = { role: "assistant", content: copy[copy.length - 1].content + delta };
          return copy;
        });
      });
    } catch (e: any) {
      setMessages((prev) => [...prev, { role: "assistant", content: `❌ ${e.message}` }]);
    } finally {
      setStreaming(false);
      onTaskUpdate();
    }

    // 后端 Agent 说"我这就为您生成 3 套创意方案"时,前端自动补调方案生成
    // 避免"信息已齐但用户没输入'继续'"这类卡死场景。用 getTask 拉最新状态判断,防止闭包
    const agentTrigger = /(生成\s*3\s*套(创意)?方案|生成创意方案|进入.*方案生成|开始设计方案|信息已足够)/i;
    if (agentTrigger.test(assistantFinal)) {
      try {
        const fresh = await api.getTask(task.id);
        if (fresh.status !== "collecting" || (fresh.plans?.plans?.length || 0) > 0) return;
      } catch { return; }
      setPlanning(true);
      try {
        const res = await api.generatePlans(task.id, "");
        await onTaskUpdate();
        if (!res.ready) {
          console.log("[AgentChat] agentTrigger readiness gate: not ready", res.readiness);
        }
      } catch (e: any) {
        setMessages((prev) => [...prev, { role: "assistant", content: `❌ 方案生成失败: ${e.message}` }]);
      } finally {
        setPlanning(false);
      }
    }
  }

  async function handleGeneratePlans() {
    setPlanning(true);
    try {
      await api.generatePlans(task.id, input.trim());
      setInput("");
      await onTaskUpdate();
    } catch (e: any) {
      toast.error("方案生成失败: " + (e instanceof api.ApiError ? e.friendly : e.message));
    } finally {
      setPlanning(false);
    }
  }

  async function handleConfirm(planId: string) {
    setConfirming(planId);
    try {
      await api.confirmPlan(task.id, planId);
      await onTaskUpdate();
      // 不依赖父组件的 onStartGenerate 闭包(容易拿到旧 state),
      // 直接在本地用 task.id 触发整条 plan-floors + preflight + 生成链路
      try {
        const count = task.settings?.floors_count || (task.type === "hero" ? 5 : 6);
        console.log("[AgentChat.handleConfirm] start generate task=", task.id, "count=", count);
        await api.planFloors(task.id, count);
        await onTaskUpdate();
        const r = await api.startGeneration(task.id);
        console.log("[AgentChat.handleConfirm] started:", r);
        await onTaskUpdate();
      } catch (ge: any) {
        console.error("[AgentChat.handleConfirm] start-generate failed:", ge);
        toast.error(`启动生成失败: ${ge instanceof api.ApiError ? ge.friendly : ge.message}`, {
          description: '任务保持在"已确认"状态,可点右侧"开始生成"重试',
        });
        await onTaskUpdate();
      }
    } catch (e: any) {
      toast.error("确认失败: " + (e instanceof api.ApiError ? e.friendly : e.message));
    } finally {
      setConfirming(null);
    }
  }

  async function handleAdjust(basePlanId: string, title: string) {
    const fb = window.prompt(
      `基于方案「${title}」调整,请描述你的修改要求:\n\n如:配色换成马卡龙色 / 加入手绘插画元素 / 文案更有节日感`,
      "",
    );
    if (!fb || !fb.trim()) return;
    setPlanning(true);
    try {
      await api.adjustPlans(task.id, basePlanId, fb.trim());
      await onTaskUpdate();
    } catch (e: any) {
      toast.error("方案微调失败: " + (e instanceof api.ApiError ? e.friendly : e.message));
    } finally {
      setPlanning(false);
    }
  }

  return (
    <div className="flex flex-col h-full">
      {/* 顶部 任务标题 */}
      <div className="px-4 py-3 border-b border-[rgba(199,210,254,0.5)] bg-white/60 flex items-center gap-2">
        <div className="w-7 h-7 rounded-full bg-gradient-to-br from-[#4158d0] to-[#c850c0] flex items-center justify-center text-white">
          <Bot className="w-4 h-4" />
        </div>
        <div className="flex-1 min-w-0">
          <div className="font-semibold text-sm truncate">{task.title || "详情任务"}</div>
          <div className="text-[11px] text-neutral-400">
            {task.product_info?.category} · {task.product_info?.age_range} · 状态:{task.status}
          </div>
        </div>
        {!locked && plans.length === 0 && task.product_info && (
          <button onClick={handleGeneratePlans} disabled={planning} className="dd-btn-primary h-8 px-3 rounded-lg text-xs font-semibold flex items-center gap-1">
            {planning ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Sparkles className="w-3.5 h-3.5" />}
            生成方案
          </button>
        )}
      </div>

      <div ref={scrollRef} className="flex-1 overflow-y-auto px-4 py-4 space-y-3">
        {/* 对话消息 */}
        {messages.map((m, i) => {
          const isLast = i === messages.length - 1;
          const isStreamingThis = isLast && streaming && m.role === "assistant";
          if (m.role === "user") {
            return (
              <div key={i} className="flex justify-end">
                <div className="max-w-[88%] dd-chat-bubble-user whitespace-pre-wrap">{m.content}</div>
              </div>
            );
          }
          return (
            <AiBubble key={i}>
              {m.content ? (
                isStreamingThis ? (
                  <div className="md-body whitespace-pre-wrap">{cleanStream(m.content)}</div>
                ) : (
                  <div className="md-body">
                    <ReactMarkdown remarkPlugins={[remarkGfm]}>{cleanStream(m.content)}</ReactMarkdown>
                  </div>
                )
              ) : (
                <div className="text-neutral-400 text-xs flex items-center gap-2">
                  <Loader2 className="w-3.5 h-3.5 animate-spin" />思考中…
                </div>
              )}
            </AiBubble>
          );
        })}

        {/* 3 方案卡片 */}
        {plans.length > 0 && (
          <div className="space-y-2 pt-2">
            <div className="text-xs font-semibold text-neutral-600">🎨 选择方案:</div>
            {plans.map((p, idx) => {
              const selected = task.plan_selected === p.id;
              const isBest = idx === 2; // C 方案标记推荐
              return (
                <div
                  key={p.id}
                  className={`dd-plan-card p-3 relative ${selected ? "selected" : ""} ${locked && !selected ? "opacity-40" : ""}`}
                >
                  {isBest && !locked && (
                    <div className="absolute -top-2.5 left-1/2 -translate-x-1/2 px-3 h-5 rounded-full bg-gradient-to-r from-[#fabe51] to-[#f57616] flex items-center text-white text-[10px] font-bold gap-0.5">
                      <Star className="w-2.5 h-2.5 fill-white" />推荐
                    </div>
                  )}
                  <div className="flex items-start justify-between gap-2">
                    <div className="flex-1 min-w-0">
                      <div className="flex items-center gap-2">
                        <span className="inline-flex w-6 h-6 items-center justify-center rounded-full bg-gradient-to-br from-[#4158d0] to-[#c850c0] text-white text-xs font-bold">
                          {p.id}
                        </span>
                        <span className="font-semibold text-sm">{p.title}</span>
                      </div>
                      <div className="text-xs text-neutral-600 mt-1.5">{p.style_desc}</div>
                      <div className="text-[11px] text-neutral-500 mt-0.5">配色:{p.color_scheme}</div>
                      {p.floor_hints && (
                        <ul className="mt-1.5 text-[11px] text-neutral-500 list-disc pl-4 space-y-0.5">
                          {p.floor_hints.slice(0, 3).map((h, i) => <li key={i}>{h}</li>)}
                        </ul>
                      )}
                    </div>
                    {!locked && (
                      <div className="flex flex-col gap-1 flex-shrink-0">
                        <button
                          onClick={() => handleConfirm(p.id)}
                          disabled={confirming !== null}
                          className="dd-btn-primary h-8 px-3 rounded-lg text-xs font-semibold flex items-center gap-1"
                        >
                          {confirming === p.id ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <CheckCircle2 className="w-3.5 h-3.5" />}
                          选它
                        </button>
                        <button
                          onClick={() => handleAdjust(p.id, p.title)}
                          disabled={planning}
                          className="h-7 px-2 rounded-lg text-[11px] font-semibold border border-[#c7d2fe] text-[#4158d0] bg-white hover:bg-[#eef0ff] flex items-center gap-1"
                          title="基于此方案微调"
                        >
                          {planning ? <Loader2 className="w-3 h-3 animate-spin" /> : "🎛️"} 调整
                        </button>
                      </div>
                    )}
                    {selected && (
                      <div className="text-[#756aff] text-xs font-semibold flex items-center gap-1 flex-shrink-0">
                        <CheckCircle2 className="w-4 h-4" />已选
                      </div>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* 输入框 */}
      <div className="p-3 border-t border-[rgba(199,210,254,0.5)] bg-white/60">
        <div className="bg-white rounded-2xl border border-[rgba(65,88,208,0.2)] shadow-sm p-2 focus-within:border-[#756aff] transition">
          <textarea
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                handleSend();
              }
            }}
            placeholder={locked ? "方案已锁定,生成中…" : "描述想生成的图片,Shift + Enter 换行"}
            disabled={locked || streaming}
            rows={2}
            className="w-full resize-none bg-transparent outline-none text-sm px-2 py-1"
          />
          <div className="flex items-center justify-between pt-1">
            <button className="p-1.5 rounded-md hover:bg-neutral-100 text-neutral-400">
              <Paperclip className="w-4 h-4" />
            </button>
            <button
              onClick={handleSend}
              disabled={!input.trim() || streaming || locked}
              className="dd-btn-primary h-8 px-4 rounded-lg text-xs font-semibold flex items-center gap-1 disabled:opacity-40"
            >
              {streaming ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Send className="w-3.5 h-3.5" />}
              发送
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}

function AiBubble({ children }: { children: React.ReactNode }) {
  return (
    <div className="flex items-start gap-2">
      <div className="w-7 h-7 rounded-full bg-gradient-to-br from-[#4158d0] to-[#c850c0] flex items-center justify-center flex-shrink-0 text-white">
        <Bot className="w-4 h-4" />
      </div>
      <div className="dd-chat-bubble-ai flex-1 min-w-0 text-sm">{children}</div>
    </div>
  );
}

/** 清理 LLM 有时返回的 ```xxx``` 外壳,让渲染更稳定 */
function cleanStream(text: string): string {
  let t = text.trimStart();
  if (t.startsWith("```")) {
    const firstNl = t.indexOf("\n");
    t = firstNl >= 0 ? t.slice(firstNl + 1) : t.slice(3);
  }
  // 如果末尾是 ``` 也去掉
  t = t.trimEnd();
  if (t.endsWith("```")) t = t.slice(0, -3).trimEnd();
  return t;
}
