"use client";

import { useEffect, useRef, useState, useCallback } from "react";
import {
  Bell,
  Flame,
  Archive,
  AlertTriangle,
  Truck,
  Package,
  X as XIcon,
  Pause,
  Play,
  Wifi,
  WifiOff,
} from "lucide-react";
import { Card, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { ScrollArea } from "@/components/ui/scroll-area";
import { notifyStreamUrl } from "@/lib/api/notifications";
import { toast } from "@/lib/toast";
import { cn } from "@/lib/utils";

interface NotifyEvent {
  type: string;
  title: string;
  message: string;
  level: string;
  data: Record<string, unknown>;
  timestamp: string;
}

const EVENT_ICONS: Record<string, React.ComponentType<{ className?: string }>> = {
  hot_product: Flame,
  delist: Archive,
  error: AlertTriangle,
  production: Package,
  inventory: AlertTriangle,
  dispatch_fallback: Truck,
};

const LEVEL_LABELS: Record<string, string> = {
  info: "信息",
  warning: "警告",
  error: "异常",
  success: "成功",
};

const LEVEL_TONE: Record<
  string,
  "info" | "warning" | "danger" | "success" | "muted"
> = {
  info: "info",
  warning: "warning",
  error: "danger",
  success: "success",
};

const MAX_EVENTS = 50;
const KNOWN_EVENT_TYPES = [
  "hot_product",
  "delist",
  "error",
  "production",
  "inventory",
  "dispatch_fallback",
];

export default function NotificationsPage() {
  const [events, setEvents] = useState<NotifyEvent[]>([]);
  const [connected, setConnected] = useState(false);
  const [paused, setPaused] = useState(false);
  const esRef = useRef<EventSource | null>(null);
  const pausedQueue = useRef<NotifyEvent[]>([]);
  const retryRef = useRef(0);
  const pausedRef = useRef(paused);
  pausedRef.current = paused;

  const connect = useCallback(() => {
    const es = new EventSource(notifyStreamUrl());
    esRef.current = es;
    es.onopen = () => {
      setConnected(true);
      retryRef.current = 0;
    };

    const addEvent = (evt: NotifyEvent) => {
      if (pausedRef.current) {
        pausedQueue.current = [evt, ...pausedQueue.current].slice(0, MAX_EVENTS);
        return;
      }
      setEvents((prev) => [evt, ...prev].slice(0, MAX_EVENTS));
      if (evt.level === "error") toast.error(evt.title);
      else if (evt.type === "hot_product") toast.success(evt.title);
    };

    const parse = (e: MessageEvent, type: string): NotifyEvent => {
      try {
        return JSON.parse(e.data) as NotifyEvent;
      } catch {
        return {
          type,
          title: type,
          message: String(e.data || ""),
          level: "info",
          data: {},
          timestamp: new Date().toISOString(),
        };
      }
    };

    KNOWN_EVENT_TYPES.forEach((type) => {
      es.addEventListener(type, ((e: MessageEvent) =>
        addEvent(parse(e, type))) as EventListener);
    });

    es.addEventListener("message", (e: MessageEvent) => {
      try {
        const evt = JSON.parse(e.data) as NotifyEvent;
        if (evt.type && evt.type !== "ping") addEvent(evt);
      } catch {
        /* ignore non-json (heartbeat) */
      }
    });

    es.onerror = () => {
      setConnected(false);
      es.close();
      retryRef.current = Math.min(retryRef.current + 1, 8);
      const delay = Math.min(1000 * 2 ** retryRef.current, 60_000);
      setTimeout(connect, delay);
    };
  }, []);

  useEffect(() => {
    connect();
    return () => {
      esRef.current?.close();
    };
  }, [connect]);

  function resume() {
    setPaused(false);
    if (pausedQueue.current.length > 0) {
      setEvents((prev) =>
        [...pausedQueue.current, ...prev].slice(0, MAX_EVENTS),
      );
      pausedQueue.current = [];
    }
  }

  function removeOne(idx: number) {
    setEvents((prev) => prev.filter((_, i) => i !== idx));
  }

  return (
    <Card>
      <CardContent className="p-5 space-y-4">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Bell className="h-4 w-4 text-brand-500" />
            <span className="text-sm font-semibold text-slate-700">通知中心</span>
            <Badge tone={connected ? "success" : "danger"} className="text-[10px]">
              <span
                className={cn(
                  "h-1.5 w-1.5 rounded-full",
                  connected ? "bg-green-500 animate-pulse-dot" : "bg-red-500",
                )}
              />
              {connected ? (
                <>
                  <Wifi className="h-3 w-3" /> 已连接
                </>
              ) : (
                <>
                  <WifiOff className="h-3 w-3" /> 重连中
                </>
              )}
            </Badge>
            <span className="text-xs text-slate-400">
              {events.length}/{MAX_EVENTS}
            </span>
          </div>
          <div className="flex items-center gap-2">
            <Button
              size="sm"
              variant="outline"
              onClick={paused ? resume : () => setPaused(true)}
            >
              {paused ? (
                <>
                  <Play className="h-3 w-3" />
                  恢复
                  {pausedQueue.current.length > 0
                    ? ` (${pausedQueue.current.length})`
                    : ""}
                </>
              ) : (
                <>
                  <Pause className="h-3 w-3" /> 暂停
                </>
              )}
            </Button>
            <Button
              size="sm"
              variant="ghost"
              onClick={() => setEvents([])}
              disabled={events.length === 0}
            >
              清空
            </Button>
          </div>
        </div>

        {events.length === 0 ? (
          <div className="py-12 text-center text-xs text-muted-foreground">
            {paused ? "已暂停接收，点击「恢复」继续" : "暂无通知，等待事件…"}
          </div>
        ) : (
          <ScrollArea className="h-[600px]">
            <ul className="space-y-2 pr-2">
              {events.map((evt, i) => {
                const Icon = EVENT_ICONS[evt.type] || Bell;
                const tone = LEVEL_TONE[evt.level] ?? "muted";
                return (
                  <li
                    key={`${evt.timestamp}-${i}`}
                    className={cn(
                      "rounded-md border px-3 py-2.5 transition-colors",
                      tone === "danger" && "border-red-200 bg-danger-bg",
                      tone === "warning" && "border-amber-200 bg-warning-bg",
                      tone === "success" && "border-green-200 bg-success-bg",
                      tone === "info" && "border-sky-200 bg-info-bg",
                      tone === "muted" && "border-border bg-card",
                    )}
                  >
                    <div className="flex items-start gap-2">
                      <div
                        className={cn(
                          "h-7 w-7 shrink-0 rounded-md flex items-center justify-center",
                          tone === "danger" && "bg-red-100 text-danger",
                          tone === "warning" && "bg-amber-100 text-warning",
                          tone === "success" && "bg-green-100 text-success",
                          tone === "info" && "bg-sky-100 text-info",
                          tone === "muted" && "bg-secondary text-slate-500",
                        )}
                      >
                        <Icon className="h-3.5 w-3.5" />
                      </div>
                      <div className="flex-1 min-w-0">
                        <div className="flex items-center gap-2">
                          <span className="text-sm font-medium text-slate-800 truncate">
                            {evt.title}
                          </span>
                          <Badge tone={tone} className="text-[10px] shrink-0">
                            {LEVEL_LABELS[evt.level] || evt.level}
                          </Badge>
                        </div>
                        {evt.message && (
                          <div className="text-xs text-slate-600 mt-0.5 whitespace-pre-line break-all">
                            {evt.message}
                          </div>
                        )}
                        <div className="text-[10px] text-slate-400 mt-1">
                          {new Date(evt.timestamp).toLocaleString("zh-CN")}
                        </div>
                      </div>
                      <button
                        onClick={() => removeOne(i)}
                        className="shrink-0 text-slate-300 hover:text-slate-600 p-0.5"
                        aria-label="移除"
                      >
                        <XIcon className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  </li>
                );
              })}
            </ul>
          </ScrollArea>
        )}
      </CardContent>
    </Card>
  );
}
