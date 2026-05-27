"use client";

import { useEffect, useRef, useState, useCallback } from "react";
import { Bell, Flame, Archive, AlertTriangle, Truck, Package, X as XIcon } from "lucide-react";
import { toast } from "@/lib/toast";

interface NotifyEvent {
  type: string; title: string; message: string; level: string;
  data: Record<string, unknown>; timestamp: string;
}

const EVENT_ICONS: Record<string, typeof Flame> = {
  hot_product: Flame, delist: Archive, error: AlertTriangle, production: Package, inventory: AlertTriangle, dispatch_fallback: Truck,
};
const EVENT_COLORS: Record<string, string> = {
  info: "border-blue-200 bg-blue-50/50", warning: "border-amber-200 bg-amber-50/50",
  error: "border-red-200 bg-red-50/50", success: "border-green-200 bg-green-50/50",
};
const LEVEL_LABELS: Record<string, string> = { info: "信息", warning: "警告", error: "异常", success: "成功" };
const MAX_EVENTS = 50;

export default function NotificationCenter() {
  const [events, setEvents] = useState<NotifyEvent[]>([]);
  const [connected, setConnected] = useState(false);
  const [paused, setPaused] = useState(false);
  const esRef = useRef<EventSource | null>(null);
  const pausedQueue = useRef<NotifyEvent[]>([]);
  const retryRef = useRef(0);

  const connect = useCallback(() => {
    const isDev = window.location.hostname === "localhost" || window.location.hostname === "127.0.0.1";
    const base = isDev ? (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000") : window.location.origin;
    const url = `${base.replace(/\/+$/, "")}/api/jvlang/notify/stream`;
    const es = new EventSource(url);
    esRef.current = es;
    es.onopen = () => { setConnected(true); retryRef.current = 0; };

    const addEvent = (evt: NotifyEvent) => {
      if (paused) { pausedQueue.current = [evt, ...pausedQueue.current].slice(0, MAX_EVENTS); return; }
      setEvents((prev) => [evt, ...prev].slice(0, MAX_EVENTS));
      if (evt.level === "error" || evt.type === "hot_product") toast[evt.level === "error" ? "error" : "success"](evt.title);
    };
    const parse = (e: MessageEvent, type: string): NotifyEvent => {
      try { return JSON.parse(e.data) as NotifyEvent; }
      catch { return { type, title: type, message: e.data, level: "info", data: {}, timestamp: new Date().toISOString() }; }
    };

    const on = (type: string) => es.addEventListener(type, ((e: MessageEvent) => addEvent(parse(e, type))) as EventListener);
    on("hot_product"); on("delist"); on("error"); on("production"); on("inventory"); on("dispatch_fallback");
    es.addEventListener("message", (e: MessageEvent) => {
      try { const evt = JSON.parse(e.data) as NotifyEvent; if (evt.type && evt.type !== "ping") addEvent(evt); } catch { /* */ }
    });
    es.onerror = () => {
      setConnected(false);
      es.close();
      retryRef.current = Math.min(retryRef.current + 1, 8);
      const delay = Math.min(1000 * 2 ** retryRef.current, 60000);
      setTimeout(connect, delay);
    };
  }, []);

  useEffect(() => { connect(); return () => { esRef.current?.close(); }; }, [connect]);

  function resume() {
    setPaused(false);
    if (pausedQueue.current.length > 0) { setEvents((prev) => [...pausedQueue.current, ...prev].slice(0, MAX_EVENTS)); pausedQueue.current = []; }
  }

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2 text-sm font-bold text-neutral-700">
          <Bell size={16} className="text-[#4158d0]" /> 通知中心
          <span className={`inline-block w-2 h-2 rounded-full ${connected ? "bg-green-500" : "bg-red-500"}`} />
          <span className="text-[11px] text-neutral-400 font-normal">{connected ? "已连接" : "重连中..."}</span>
        </div>
        <div className="flex items-center gap-2">
          <button onClick={paused ? resume : () => setPaused(true)} className="dd-badge dd-badge-muted cursor-pointer text-[11px]">{paused ? `恢复 (${pausedQueue.current.length})` : "暂停"}</button>
          <button onClick={() => setEvents([])} className="dd-badge dd-badge-muted cursor-pointer text-[11px]">清空</button>
        </div>
      </div>

      <div className="space-y-2 max-h-[600px] overflow-y-auto">
        {events.length === 0 && <div className="dd-empty p-8 text-center text-xs text-neutral-400">暂无通知，等待事件...</div>}
        {events.map((evt, i) => {
          const Icon = EVENT_ICONS[evt.type] || Bell;
          const colorCls = EVENT_COLORS[evt.level] || EVENT_COLORS.info;
          const iconBg = evt.level === "error" ? "bg-red-100 text-red-600" : evt.level === "success" ? "bg-green-100 text-green-600" : evt.level === "warning" ? "bg-amber-100 text-amber-600" : "bg-blue-100 text-blue-600";
          return (
            <div key={`${evt.timestamp}-${i}`} className={`dd-card p-3 border ${colorCls} transition hover:-translate-y-0.5`}>
              <div className="flex items-start gap-2">
                <div className={`flex h-7 w-7 shrink-0 items-center justify-center rounded-xl ${iconBg}`}><Icon size={14} /></div>
                <div className="flex-1 min-w-0">
                  <div className="flex items-center gap-2">
                    <span className="text-sm font-semibold text-neutral-800 truncate">{evt.title}</span>
                    <span className="dd-badge dd-badge-muted text-[10px] shrink-0">{LEVEL_LABELS[evt.level] || evt.level}</span>
                  </div>
                  <div className="text-xs text-neutral-500 mt-0.5 whitespace-pre-line">{evt.message}</div>
                  <div className="text-[10px] text-neutral-400 mt-1">{new Date(evt.timestamp).toLocaleString("zh-CN")}</div>
                </div>
                <button onClick={() => setEvents((prev) => prev.filter((_, j) => j !== i))} className="shrink-0 text-neutral-300 hover:text-neutral-500"><XIcon size={14} /></button>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
