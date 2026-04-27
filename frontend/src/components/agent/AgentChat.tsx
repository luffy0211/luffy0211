"use client";

import { useEffect, useRef, useState } from "react";
import type { Task, Plan, Message, SuggestionBundle } from "@/types";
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
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [streaming, setStreaming] = useState(false);
  const [planning, setPlanning] = useState(false);
  const [planningStage, setPlanningStage] = useState<string | null>(null);
  const [confirming, setConfirming] = useState<string | null>(null);
  const scrollRef = useRef<HTMLDivElement>(null);

  // 只在切换任务时全量重置,避免流式过程中父组件刷新 task.messages 冲掉正在流的气泡
  useEffect(() => {
    setMessages(task.messages || []);
  }, [task.id]); // eslint-disable-line react-hooks/exhaustive-deps

  // 任务切回来时也刷一次(处理任务后台完成时的最终消息)—— 仅在不在流式时
  useEffect(() => {
    if (streaming) return;
    const server = task.messages || [];
    setMessages((prev) => {
      // 若本地气泡数小于服务端,取服务端(覆盖);否则保留本地(流式中)
      if (server.length >= prev.length) {
        return server;
      }
      return prev;
    });
  }, [task.messages?.length, streaming]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight, behavior: "smooth" });
  }, [messages.length, streaming]);

  const plans: Plan[] = task.plans?.plans || [];
  const locked = task.status === "confirmed" || task.status === "generating" || task.status === "done";
  const isTemplateHero = task.type === "hero" && task.settings?.hero_mode === "template_reference";
  const isFlatlayMode = task.type === "hero" && (task.settings as any)?.hero_flatlay_mode === "only";

  // 平铺模式：后端已自动确认方案，前端自动触发 planFloors + startGeneration
  const autoStartedRef = useRef(false);
  useEffect(() => {
    if (!isFlatlayMode) return;
    if (task.status !== "confirmed" || !task.plan_selected) return;
    if (task.floors && task.floors.length > 0) return; // 已有楼层，不重复触发
    if (autoStartedRef.current) return;
    autoStartedRef.current = true;
    (async () => {
      try {
        const count = (task.settings as any)?.floors_count || 5;
        await api.planFloors(task.id, count);
        await onTaskUpdate();
        await api.startGeneration(task.id);
        await onTaskUpdate();
      } catch (e: any) {
        toast.error("启动生成失败: " + (e instanceof api.ApiError ? e.friendly : e.message), {
          description: '可点右侧「开始生成」按钮重试',
        });
        autoStartedRef.current = false;
      }
    })();
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [task.id, task.status, task.plan_selected]);

  async function runGeneratePlans(requirements: string) {
    setPlanning(true);
    setPlanningStage(isTemplateHero ? "正在读取参考图文字槽位…" : "正在整理商品信息…");
    try {
      setTimeout(() => {
        setPlanningStage(isTemplateHero ? "正在生成 A / B 两套主图文字方案…" : "正在生成方案对比…");
      }, 400);
      const res = await api.generatePlans(task.id, requirements);
      await onTaskUpdate();
      return res;
    } finally {
      setPlanning(false);
      setPlanningStage(null);
    }
  }

  async function handleSend() {
    if (!input.trim() || streaming) return;
    const userMsg = input.trim();
    setInput("");

    setMessages((prev) => [...prev, { role: "user", content: userMsg }]);

    setMessages((prev) => [...prev, { role: "assistant", content: "" }]);
    setStreaming(true);
    try {
      await api.agentChat(task.id, userMsg, (delta) => {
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
  }

  async function handleGeneratePlans() {
    try {
      await runGeneratePlans(input.trim());
      setInput("");
    } catch (e: any) {
      toast.error("方案生成失败: " + (e instanceof api.ApiError ? e.friendly : e.message));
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
                  <>
                    <div className="md-body">
                      <ReactMarkdown remarkPlugins={[remarkGfm]}>{cleanStream(m.content)}</ReactMarkdown>
                    </div>
                    <SuggestionCards bundle={m.meta?.dynamic_suggestions || m.meta?.plans?.dynamic_suggestions} />
                  </>
                )
              ) : (
                <div className="text-neutral-400 text-xs flex items-center gap-2">
                  <Loader2 className="w-3.5 h-3.5 animate-spin" />思考中…
                </div>
              )}
            </AiBubble>
          );
        })}

        {planning && planningStage && (
          <AiBubble>
            <div className="text-xs text-neutral-500 flex items-center gap-2">
              <Loader2 className="w-3.5 h-3.5 animate-spin text-[#756aff]" />
              <span>{planningStage}</span>
            </div>
          </AiBubble>
        )}

        {plans.length > 0 && !isFlatlayMode && (
          <div className="space-y-2 pt-2">
            <SuggestionCards bundle={task.plans?.dynamic_suggestions} />
            <div className="text-xs font-semibold text-neutral-600">{isTemplateHero ? "选择主图文字方案:" : "🎨 选择方案:"}</div>
            {plans.map((p, idx) => {
              const selected = task.plan_selected === p.id;
              const isBest = Boolean(p.recommended) || (!plans.some((plan) => plan.recommended) && idx === (isTemplateHero ? 0 : 2));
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
                      <div className="text-xs text-neutral-600 mt-1.5">{isTemplateHero ? (p.template_usage || p.style_desc) : p.style_desc}</div>
                      <div className="text-[11px] text-neutral-500 mt-0.5">{isTemplateHero ? `文字方案:${p.hero_image_logic || p.floor_logic || "按参考图文字槽位替换"}` : `配色:${p.color_scheme}`}</div>
                      {isTemplateHero && p.generation_constraints && (
                        <div className="text-[11px] text-neutral-500 mt-0.5">约束:{p.generation_constraints}</div>
                      )}
                      {!isTemplateHero && p.floor_hints && (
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

function SuggestionCards({ bundle }: { bundle?: SuggestionBundle | null }) {
  if (!bundle || !bundle.suggestions?.length) return null;
  const label = bundle.task_type === "hero" ? "主图智能建议" : bundle.task_type === "detail" ? "详情页智能建议" : "AI 智能建议";
  return (
    <div className="mt-2 rounded-xl border border-[#c7d2fe] bg-[#f8f7ff] p-3 text-xs space-y-2">
      <div className="flex items-center justify-between gap-2">
        <div className="font-semibold text-[#4158d0] flex items-center gap-1">
          <Sparkles className="w-3.5 h-3.5" />{label}
        </div>
        <span className="text-[10px] text-neutral-400">{stageLabel(bundle.stage)}</span>
      </div>
      {bundle.summary && <div className="text-neutral-700 leading-relaxed">{bundle.summary}</div>}
      {bundle.focus?.length > 0 && (
        <div className="flex flex-wrap gap-1">
          {bundle.focus.slice(0, 4).map((f, i) => (
            <span key={i} className="px-2 py-0.5 rounded-full bg-white text-[#756aff] border border-[#e0e7ff]">{f}</span>
          ))}
        </div>
      )}
      <div className="space-y-1.5">
        {bundle.suggestions.slice(0, 3).map((s, i) => (
          <div key={s.id || i} className="rounded-lg bg-white/80 border border-white p-2">
            <div className="flex items-center gap-1.5 font-semibold text-neutral-700">
              <span className={`w-1.5 h-1.5 rounded-full ${priorityDot(s.priority)}`} />
              {s.title || "优化建议"}
            </div>
            {s.advice && <div className="mt-1 text-neutral-600 leading-relaxed">{s.advice}</div>}
            {s.reason && <div className="mt-1 text-[11px] text-neutral-400">原因:{s.reason}</div>}
          </div>
        ))}
      </div>
    </div>
  );
}

function priorityDot(priority?: string) {
  if (priority === "high") return "bg-[#ef4444]";
  if (priority === "medium") return "bg-[#f59e0b]";
  return "bg-[#10b981]";
}

function stageLabel(stage?: string) {
  if (stage === "planning") return "方案阶段";
  if (stage === "plan_adjust") return "微调阶段";
  if (stage === "post_generation_summary") return "生成复盘";
  return "动态建议";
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
