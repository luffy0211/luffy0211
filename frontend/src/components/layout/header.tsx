"use client";

import { usePathname } from "next/navigation";
import { Bell } from "lucide-react";
import Link from "next/link";
import { AgentStatusBadge } from "@/components/shared/agent-status-badge";

const TITLES: Record<string, string> = {
  "/jvlang/dashboard": "仪表盘",
  "/jvlang/products": "商品管理",
  "/jvlang/tasks": "任务中心",
  "/jvlang/workflow": "工作流",
  "/jvlang/selection": "3e3e 选品",
  "/jvlang/platforms": "设备管理",
  "/jvlang/accounts": "账号管理",
  "/jvlang/platform-monitor": "平台经营监控",
  "/jvlang/monitor": "风控面板",
  "/jvlang/after-sales": "售后工作台",
  "/jvlang/kpi": "KPI 看板",
  "/jvlang/notifications": "通知中心",
  "/jvlang/notes": "笔记发布",
  "/jvlang/batch-image": "批量生图",
  "/jvlang/seedance": "视频生成",
  "/jvlang/users": "用户管理",
};

function getTitle(pathname: string): string {
  for (const [prefix, title] of Object.entries(TITLES)) {
    if (pathname === prefix || pathname.startsWith(prefix + "/")) return title;
  }
  return "Jvlang";
}

export function Header() {
  const pathname = usePathname();
  const title = getTitle(pathname);

  return (
    <header className="h-12 shrink-0 flex items-center justify-between px-6 border-b border-border bg-card">
      <h1 className="text-base font-semibold text-slate-900">{title}</h1>
      <div className="flex items-center gap-2">
        <AgentStatusBadge />
        <Link
          href="/jvlang/notifications"
          className="h-8 w-8 rounded-md flex items-center justify-center text-slate-500 hover:text-brand-700 hover:bg-brand-50 transition-colors"
          aria-label="通知中心"
        >
          <Bell className="h-4 w-4" />
        </Link>
      </div>
    </header>
  );
}
