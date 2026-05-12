"use client";

import { useEffect, useState, useCallback } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { LayoutDashboard, Download, Users, LogOut, Monitor, Key, LayoutGrid, Lightbulb, BarChart3, Shield, Bell, Sparkles } from "lucide-react";
import { AGENT_DOWNLOAD_URL, jvlangMe, jvlangRefresh, setToken, clearToken, type UserInfo } from "@/lib/jvlang-api";
import { LoginForm } from "@/components/jvlang/LoginForm";

const jvlangNavs = [
  { href: "/jvlang/dashboard", label: "仪表盘", icon: LayoutDashboard },
  { href: "/jvlang/accounts", label: "账号管理", icon: Key },
  { href: "/jvlang/selection", label: "AI选品", icon: Lightbulb },
];


export default function JvlangLayout({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const [user, setUser] = useState<UserInfo | null>(null);
  const [loading, setLoading] = useState(true);

  const checkAuth = useCallback(async () => {
    try {
      const { data } = await jvlangMe();
      setUser(data);
    } catch {
      const refresh = localStorage.getItem("jvlang_refresh_token");
      if (refresh) {
        try {
          const { data: r } = await jvlangRefresh(refresh);
          setToken(r.access_token);
          const { data: me } = await jvlangMe();
          setUser(me);
          return;
        } catch { /* refresh failed */ }
      }
      clearToken();
      localStorage.removeItem("jvlang_refresh_token");
      setUser(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    const token = localStorage.getItem("jvlang_auth_token");
    if (token) checkAuth();
    else setLoading(false);
  }, [checkAuth]);

  const handleLoginSuccess = useCallback((u: UserInfo) => {
    setUser(u);
    router.push("/jvlang");
  }, [router]);

  const handleLogout = () => {
    clearToken();
    localStorage.removeItem("jvlang_refresh_token");
    localStorage.removeItem("jvlang_saved_user");
    localStorage.removeItem("jvlang_saved_pwd");
    localStorage.removeItem("jvlang_auto_login");
    setUser(null);
  };

  if (loading) {
    return (
      <div className="h-full flex items-center justify-center">
        <div className="h-8 w-8 animate-spin rounded-full border-2 border-[#4158d0] border-t-transparent" />
      </div>
    );
  }

  if (!user) {
    return (
      <div className="h-full overflow-y-auto">
        <div className="max-w-7xl mx-auto px-5 py-6">
          <LoginForm onSuccess={handleLoginSuccess} />
        </div>
      </div>
    );
  }

  return (
    <div className="h-full flex flex-col overflow-hidden">
      <div className="shrink-0 border-b border-[rgba(199,210,254,0.5)] bg-white/70 backdrop-blur-sm px-5 flex items-center gap-1 h-[52px]">
        <Link
          href="/jvlang"
          className={`flex items-center gap-1.5 h-8 rounded-xl px-3 text-sm font-bold transition-colors ${
            pathname === "/jvlang" ? "dd-nav-button-active" : "text-neutral-500 hover:bg-[rgba(65,88,208,0.06)]"
          }`}
        >
          <LayoutGrid className="w-4 h-4 shrink-0" />
          工作台
        </Link>
        <Link
          href="/jvlang/workflow"
          className={`flex items-center gap-1.5 h-8 rounded-xl px-3 text-sm font-bold transition-colors ${
            pathname.startsWith("/jvlang/workflow")
              ? "dd-nav-button-active"
              : "text-neutral-500 hover:bg-[rgba(65,88,208,0.06)]"
          }`}
        >
          <Sparkles className="w-4 h-4 shrink-0" />
          流水线
        </Link>
        {jvlangNavs.map(({ href, label, icon: Icon }) => (
          <Link key={href} href={href} className={`flex items-center gap-2 h-8 rounded-xl px-3 text-sm font-bold transition-colors ${pathname === href ? "dd-nav-button-active" : "text-neutral-500 hover:bg-[rgba(65,88,208,0.06)]"}`}>
            <Icon className="w-4 h-4 shrink-0" />
            {label}
          </Link>
        ))}
        <Link href="/jvlang/platforms" className={`flex items-center gap-2 h-8 rounded-xl px-3 text-sm font-bold transition-colors ${pathname === "/jvlang/platforms" ? "dd-nav-button-active" : "text-neutral-500 hover:bg-[rgba(65,88,208,0.06)]"}`}>
          <Monitor className="w-4 h-4 shrink-0" />
          设备管理
        </Link>
        <Link href="/jvlang/kpi" className={`flex items-center gap-2 h-8 rounded-xl px-3 text-sm font-bold transition-colors ${pathname === "/jvlang/kpi" ? "dd-nav-button-active" : "text-neutral-500 hover:bg-[rgba(65,88,208,0.06)]"}`}>
          <BarChart3 className="w-4 h-4 shrink-0" />
          KPI
        </Link>
        <Link href="/jvlang/monitor" className={`flex items-center gap-2 h-8 rounded-xl px-3 text-sm font-bold transition-colors ${pathname === "/jvlang/monitor" ? "dd-nav-button-active" : "text-neutral-500 hover:bg-[rgba(65,88,208,0.06)]"}`}>
          <Shield className="w-4 h-4 shrink-0" />
          风控
        </Link>
        <Link href="/jvlang/notifications" className={`flex items-center gap-2 h-8 rounded-xl px-3 text-sm font-bold transition-colors ${pathname === "/jvlang/notifications" ? "dd-nav-button-active" : "text-neutral-500 hover:bg-[rgba(65,88,208,0.06)]"}`}>
          <Bell className="w-4 h-4 shrink-0" />
          通知
        </Link>
        {user.role === "admin" && (
          <Link href="/jvlang/users" className={`flex items-center gap-2 h-8 rounded-xl px-3 text-sm font-bold transition-colors ${pathname === "/jvlang/users" ? "dd-nav-button-active" : "text-neutral-500 hover:bg-[rgba(65,88,208,0.06)]"}`}>
            <Users className="w-4 h-4 shrink-0" />
            用户管理
          </Link>
        )}
        <div className="ml-auto flex items-center gap-2 text-xs text-neutral-500">
          <span className="font-medium text-neutral-600">{user.username}</span>
          <span className={`px-1.5 py-0.5 rounded-full text-[10px] font-bold ${user.role === "admin" ? "bg-[rgba(200,80,192,0.12)] text-[#c850c0]" : "bg-[rgba(65,88,208,0.1)] text-[#4158d0]"}`}>
            {user.role === "admin" ? "管理员" : "用户"}
          </span>
          <button onClick={handleLogout} className="inline-flex items-center gap-1 px-1.5 py-1 rounded text-neutral-400 hover:text-red-500 hover:bg-red-50 transition">
            <LogOut className="w-3 h-3" />
          </button>
          <span className="mx-1 text-neutral-300">|</span>
          <a href={AGENT_DOWNLOAD_URL} download className="flex items-center gap-1 h-7 rounded-xl px-2 text-xs font-bold text-[#4158d0] hover:bg-[rgba(65,88,208,0.08)] transition-colors">
            <Download className="w-3.5 h-3.5 shrink-0" />
            下载代理
          </a>
        </div>
      </div>
      <div className="flex-1 overflow-hidden">{children}</div>
    </div>
  );
}
