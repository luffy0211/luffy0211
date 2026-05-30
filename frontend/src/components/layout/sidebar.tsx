"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  ListChecks,
  BarChart3,
  Shield,
  ShoppingBag,
  StickyNote,
  Image as ImageIcon,
  Video,
  Smartphone,
  KeyRound,
  Users as UsersIcon,
  GitBranch,
  Eye,
  Trophy,
  Rocket,
  Sparkles,
  LayoutDashboard,
  PackageSearch,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";
import { useAuth } from "@/providers/auth-provider";
import { getActiveTab } from "./top-nav";

interface NavItem {
  href: string;
  label: string;
  icon: React.ComponentType<{ className?: string }>;
  soon?: boolean;
}

const TAB_ITEMS: Record<string, NavItem[]> = {
  products: [
    { href: "/jvlang/dashboard", label: "经营仪表盘", icon: LayoutDashboard },
    { href: "/jvlang/products", label: "商品管理", icon: PackageSearch },
    { href: "/jvlang/tasks", label: "任务管理", icon: ListChecks },
    { href: "/jvlang/selection", label: "3e3e 选品", icon: Sparkles },
    { href: "/jvlang/workflow", label: "爆品自动化工作流", icon: GitBranch },
    { href: "/jvlang/manual-workflow", label: "手动上品工作流", icon: ListChecks },
    { href: "/jvlang/notes", label: "笔记发布", icon: StickyNote },
  ],
  monitor: [
    { href: "/jvlang/kpi", label: "KPI 看板", icon: BarChart3 },
    { href: "/jvlang/monitor", label: "风控面板", icon: Shield },
    { href: "/jvlang/content-monitor", label: "内容监控", icon: Eye },
    { href: "/jvlang/after-sales", label: "售后工作台", icon: ShoppingBag },
    { href: "", label: "活动自动报名", icon: Trophy, soon: true },
    { href: "", label: "自动投流", icon: Rocket, soon: true },
    { href: "", label: "店铺优化", icon: Sparkles, soon: true },
  ],
  ai: [
    { href: "/jvlang/batch-image", label: "批量生图", icon: ImageIcon },
    { href: "/jvlang/seedance", label: "视频生成", icon: Video },
  ],
  settings: [
    { href: "/jvlang/platforms", label: "设备管理", icon: Smartphone },
    { href: "/jvlang/accounts", label: "账号管理", icon: KeyRound },
    { href: "/jvlang/users", label: "用户管理", icon: UsersIcon },
  ],
};

const TAB_LABELS: Record<string, string> = {
  products: "商品运营",
  monitor: "运营监控",
  ai: "AI 工具",
  settings: "系统设置",
};

export function Sidebar() {
  const pathname = usePathname();
  const { user } = useAuth();
  const activeTab = getActiveTab(pathname);

  const items = activeTab ? TAB_ITEMS[activeTab] ?? [] : [];
  const visibleItems =
    activeTab === "settings" && user?.role !== "admin"
      ? items.filter((item) => item.href !== "/jvlang/users")
      : items;

  return (
    <aside className="hidden w-[200px] shrink-0 flex-col border-r border-border bg-card md:flex">
      <div className="flex-1 overflow-y-auto py-4">
        {activeTab && (
          <div className="px-3 mb-4">
            <div className="px-2 mb-1.5 text-[11px] font-medium uppercase tracking-wider text-slate-400">
              {TAB_LABELS[activeTab]}
            </div>
            <nav className="flex flex-col gap-0.5">
              {visibleItems.map(({ href, label, icon: Icon, soon }) => {
                if (soon) {
                  return (
                    <div
                      key={label}
                      className="flex items-center gap-2 h-8 px-2 rounded-md text-sm text-slate-400 cursor-not-allowed select-none"
                    >
                      <Icon className="h-4 w-4 shrink-0" />
                      <span className="truncate">{label}</span>
                      <Badge tone="muted" className="h-4 text-[9px] px-1 leading-none ml-auto">即将上线</Badge>
                    </div>
                  );
                }
                const active =
                  pathname === href || pathname.startsWith(href + "/");
                return (
                  <Link
                    key={href}
                    href={href}
                    className={cn(
                      "flex items-center gap-2 h-8 px-2 rounded-md text-sm transition-colors",
                      active
                        ? "bg-brand-50 text-brand-700 font-medium"
                        : "text-slate-600 font-normal hover:bg-slate-100"
                    )}
                  >
                    <Icon className="h-4 w-4 shrink-0" />
                    <span className="truncate">{label}</span>
                  </Link>
                );
              })}
            </nav>
          </div>
        )}
      </div>
    </aside>
  );
}
