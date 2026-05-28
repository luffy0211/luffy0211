"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  LayoutDashboard,
  Package,
  ListChecks,
  Sparkles,
  Smartphone,
  KeyRound,
  Shield,
  ShoppingBag,
  BarChart3,
  Bell,
  Users as UsersIcon,
  StickyNote,
  Image as ImageIcon,
  Video,
  LogOut,
  Download,
  GitBranch,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { useAuth } from "@/providers/auth-provider";
import { AGENT_DOWNLOAD_URL } from "@/lib/constants";
import { Avatar, AvatarFallback } from "@/components/ui/avatar";
import { Badge } from "@/components/ui/badge";

interface NavItem {
  href: string;
  label: string;
  icon: React.ComponentType<{ className?: string }>;
}

const NAV_PRIMARY: NavItem[] = [
  { href: "/jvlang/dashboard", label: "仪表盘", icon: LayoutDashboard },
  { href: "/jvlang/workflow", label: "工作流", icon: GitBranch },
  { href: "/jvlang/products", label: "商品管理", icon: Package },
  { href: "/jvlang/tasks", label: "任务中心", icon: ListChecks },
  { href: "/jvlang/selection", label: "3e3e 选品", icon: Sparkles },
];

const NAV_PLATFORM: NavItem[] = [
  { href: "/jvlang/platforms", label: "设备管理", icon: Smartphone },
  { href: "/jvlang/accounts", label: "账号管理", icon: KeyRound },
];

const NAV_MONITOR: NavItem[] = [
  { href: "/jvlang/monitor", label: "风控面板", icon: Shield },
  { href: "/jvlang/after-sales", label: "售后工作台", icon: ShoppingBag },
];

const NAV_DATA: NavItem[] = [
  { href: "/jvlang/kpi", label: "KPI 看板", icon: BarChart3 },
  { href: "/jvlang/notifications", label: "通知中心", icon: Bell },
];

const NAV_AI: NavItem[] = [
  { href: "/jvlang/notes", label: "笔记发布", icon: StickyNote },
  { href: "/jvlang/batch-image", label: "批量生图", icon: ImageIcon },
  { href: "/jvlang/seedance", label: "视频生成", icon: Video },
];

function NavGroup({
  title,
  items,
  pathname,
}: {
  title: string;
  items: NavItem[];
  pathname: string;
}) {
  return (
    <div className="px-3 mb-4">
      <div className="px-2 mb-1.5 text-[11px] font-medium uppercase tracking-wider text-slate-400">
        {title}
      </div>
      <nav className="flex flex-col gap-0.5">
        {items.map(({ href, label, icon: Icon }) => {
          const active = pathname === href || pathname.startsWith(href + "/");
          return (
            <Link
              key={href}
              href={href}
              className={cn(
                "flex items-center gap-2 h-8 px-2 rounded-md text-sm transition-colors",
                active
                  ? "bg-brand-50 text-brand-700 font-medium"
                  : "text-slate-600 font-normal hover:bg-slate-100",
              )}
            >
              <Icon className="h-4 w-4 shrink-0" />
              <span className="truncate">{label}</span>
            </Link>
          );
        })}
      </nav>
    </div>
  );
}

export function Sidebar() {
  const pathname = usePathname();
  const { user, logout } = useAuth();

  return (
    <aside className="w-[236px] shrink-0 h-full flex flex-col bg-card border-r border-border">
      <div className="h-12 px-5 flex items-center border-b border-border">
        <Link href="/jvlang/dashboard" className="flex items-center gap-2">
          <div className="h-6 w-6 rounded-md bg-brand-500 flex items-center justify-center text-white text-xs font-semibold">
            J
          </div>
          <span className="text-sm font-semibold text-slate-900">Jvlang</span>
        </Link>
      </div>

      <div className="flex-1 overflow-y-auto py-4">
        <NavGroup title="主要" items={NAV_PRIMARY} pathname={pathname} />
        <NavGroup title="平台" items={NAV_PLATFORM} pathname={pathname} />
        <NavGroup title="监控" items={NAV_MONITOR} pathname={pathname} />
        <NavGroup title="数据" items={NAV_DATA} pathname={pathname} />
        <NavGroup title="AI 工具" items={NAV_AI} pathname={pathname} />
        {user?.role === "admin" && (
          <NavGroup
            title="系统"
            items={[{ href: "/jvlang/users", label: "用户管理", icon: UsersIcon }]}
            pathname={pathname}
          />
        )}
      </div>

      <div className="border-t border-border p-3">
        <div className="flex items-center gap-2 px-2 py-1.5">
          <Avatar>
            <AvatarFallback>
              {user?.username?.charAt(0).toUpperCase() ?? "?"}
            </AvatarFallback>
          </Avatar>
          <div className="flex-1 min-w-0">
            <div className="flex items-center gap-1">
              <span className="text-sm font-medium text-slate-700 truncate">
                {user?.username}
              </span>
              {user?.role === "admin" && (
                <Badge tone="brand" className="text-[10px] py-0">
                  管理员
                </Badge>
              )}
            </div>
            <div className="text-[11px] text-slate-400 truncate">
              {user?.email || "—"}
            </div>
          </div>
          <button
            type="button"
            onClick={logout}
            className="h-7 w-7 rounded-md flex items-center justify-center text-slate-400 hover:text-danger hover:bg-danger-bg transition-colors"
            aria-label="退出登录"
          >
            <LogOut className="h-3.5 w-3.5" />
          </button>
        </div>
        <a
          href={AGENT_DOWNLOAD_URL}
          download
          className="mt-1 flex items-center gap-1.5 px-2 py-1 rounded-md text-xs text-slate-500 hover:text-brand-700 hover:bg-brand-50 transition-colors"
        >
          <Download className="h-3 w-3" />
          下载 Agent
        </a>
      </div>
    </aside>
  );
}
