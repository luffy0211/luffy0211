"use client";

import { useCallback, useEffect, useState } from "react";
import { Loader2, LogOut, QrCode, RefreshCw, ShieldCheck } from "lucide-react";
import { toast } from "sonner";
import { listPlatforms, triggerLogin, triggerLogout } from "@/lib/api/platforms";
import { getDevices } from "@/lib/api/devices";
import { getAgentStatus } from "@/lib/api/devices";
import type { Platform } from "@/lib/types";

const PLATFORM_NAMES: Record<string, string> = {
  taobao: "淘宝/天猫",
  xhs: "小红书",
  xhs_note: "创作中心",
  shipinhao: "视频号",
  doudian: "抖店",
  qianniu: "千牛",
  pinduoduo: "拼多多",
  e3e3: "3e3e",
  "3e3e": "3e3e",
};

interface Props {
  codes: string[];
}

export default function PlatformLoginBar({ codes }: Props) {
  const [platforms, setPlatforms] = useState<Platform[]>([]);
  const [agentOnline, setAgentOnline] = useState(false);
  const [loggingIn, setLoggingIn] = useState<string | null>(null);
  const [loggingOut, setLoggingOut] = useState<string | null>(null);
  const [showQr, setShowQr] = useState<string | null>(null);
  const [polling, setPolling] = useState(false);
  const codesKey = codes.join(",");

  const loadPlatforms = useCallback(async () => {
    try {
      const data = await listPlatforms();
      setPlatforms(data.filter((p) => codes.includes(p.code)));
    } catch { /* silent */ }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [codesKey]);

  const checkAgent = useCallback(async () => {
    try {
      const status = await getAgentStatus();
      setAgentOnline(status.connected);
    } catch {
      setAgentOnline(false);
    }
  }, []);

  useEffect(() => { loadPlatforms(); checkAgent(); }, [loadPlatforms, checkAgent]);

  useEffect(() => {
    if (!polling) return;
    const timer = setInterval(async () => {
      try {
        const data = await listPlatforms();
        const filtered = data.filter((p) => codes.includes(p.code));
        setPlatforms(filtered);
        if (filtered.every((p) => p.login_active)) {
          setPolling(false);
          setShowQr(null);
          toast.success("全部登录成功");
        }
      } catch { /* keep polling */ }
    }, 3000);
    return () => clearInterval(timer);
  }, [polling, codes]);

  const handleLogin = async (code: string) => {
    if (!agentOnline) { toast.error("代理未连接"); return; }
    setLoggingIn(code);
    setShowQr(code);
    try {
      await triggerLogin(code);
      setPolling(true);
    } catch (err: unknown) {
      toast.error((err as Error).message || "启动失败");
      setShowQr(null);
    } finally {
      setLoggingIn(null);
    }
  };

  const handleLogout = async (code: string) => {
    if (!agentOnline) { toast.error("代理未连接"); return; }
    setLoggingOut(code);
    try {
      await triggerLogout(code);
      toast.success(`${PLATFORM_NAMES[code] || code} 已退出登录`);
      loadPlatforms();
    } catch (err: unknown) {
      toast.error((err as Error).message || "退出失败");
    } finally {
      setLoggingOut(null);
    }
  };

  return (
    <>
      <div className="flex items-center gap-3 flex-wrap">
        <span className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] ${
          agentOnline ? "bg-green-50 text-green-600" : "bg-red-50 text-red-400"
        }`}>
          <span className={`w-1.5 h-1.5 rounded-full ${agentOnline ? "bg-green-500" : "bg-red-300"}`} />
          {agentOnline ? "代理在线" : "代理离线"}
        </span>
        {agentOnline && (
          <button
            onClick={async () => {
              try {
                toast.info("正在验证登录状态...");
                const data = await listPlatforms(true);
                setPlatforms(data.filter((p) => codes.includes(p.code)));
                toast.success("验证完成");
              } catch {
                toast.error("验证失败");
              }
            }}
            className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] bg-blue-50 text-blue-600 hover:bg-blue-100"
          >
            <ShieldCheck className="w-3 h-3" /> 验证登录
          </button>
        )}

        {platforms.map((p) => (
          <div key={p.code} className="flex items-center gap-1.5 px-2.5 py-1 rounded-lg border border-neutral-100 bg-white">
            <span className="text-xs font-medium text-neutral-600">{PLATFORM_NAMES[p.code] || p.name}</span>
            <span
              className={`w-1.5 h-1.5 rounded-full ${
                p.login_verified ? "bg-green-500" : p.login_active ? "bg-amber-400" : "bg-red-400"
              }`}
              title={p.login_verified ? "浏览器已验证" : p.login_active ? "已登录(未验证)" : "未登录"}
            />
            {p.login_verified && <ShieldCheck className="w-3 h-3 text-green-500" />}
            <button
              onClick={() => handleLogin(p.code)}
              disabled={loggingIn === p.code || !agentOnline}
              className="text-[11px] text-[#4158d0] hover:underline disabled:text-neutral-300"
              title={p.login_active ? "重新登录" : "扫码登录"}
            >
              {loggingIn === p.code ? (
                <Loader2 className="w-3 h-3 animate-spin" />
              ) : p.login_active ? (
                <RefreshCw className="w-3 h-3" />
              ) : (
                <QrCode className="w-3 h-3" />
              )}
            </button>
            {p.login_active && (
              <button
                onClick={() => handleLogout(p.code)}
                disabled={loggingOut === p.code || !agentOnline}
                className="text-[11px] text-red-400 hover:text-red-600 disabled:text-neutral-300"
                title="退出登录"
              >
                {loggingOut === p.code ? (
                  <Loader2 className="w-3 h-3 animate-spin" />
                ) : (
                  <LogOut className="w-3 h-3" />
                )}
              </button>
            )}
          </div>
        ))}

        {platforms.length === 0 && (
          <span className="text-xs text-neutral-400">加载中...</span>
        )}
      </div>

      {showQr && (
        <div className="dd-overlay fixed inset-0 z-50 flex items-center justify-center">
          <div className="dd-modal w-[380px] overflow-hidden">
            <div className="flex items-center justify-between px-5 py-3 border-b border-neutral-100 bg-gradient-to-r from-[rgba(65,88,208,0.05)] to-[rgba(200,80,192,0.04)]">
              <h3 className="font-bold text-sm text-neutral-700">
                扫码登录 {PLATFORM_NAMES[showQr] || showQr}
              </h3>
              <button onClick={() => { setShowQr(null); setPolling(false); }} className="text-neutral-400 hover:text-neutral-600">✕</button>
            </div>
            <div className="p-5 text-center space-y-3">
              <div className="h-36 w-36 mx-auto rounded-xl border-2 border-dashed border-neutral-200 flex items-center justify-center">
                <QrCode className="w-14 h-14 text-neutral-300" />
              </div>
              <p className="text-sm text-neutral-500">Edge 浏览器已弹出，请扫码登录</p>
              <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-blue-50 text-blue-600 text-xs">
                <Loader2 className="w-3 h-3 animate-spin" />
                {polling ? "等待扫码..." : "启动中..."}
              </div>
            </div>
          </div>
        </div>
      )}
    </>
  );
}
