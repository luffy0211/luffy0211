"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { Bell, Download, LogOut } from "lucide-react";
import { AgentStatusBadge } from "@/components/shared/agent-status-badge";
import { Avatar, AvatarFallback } from "@/components/ui/avatar";
import { Badge } from "@/components/ui/badge";
import { useEffectiveAppConfig } from "@/hooks/use-app-config";
import { getVisibleNavGroups } from "@/lib/app-config";
import { DEFAULT_APP_CONFIG } from "@/lib/app-config-defaults";
import { AGENT_DOWNLOAD_URL } from "@/lib/constants";
import type { AppConfigNavGroup } from "@/lib/types/app-config";
import { useAuth } from "@/providers/auth-provider";
import { cn } from "@/lib/utils";

export const TOP_NAV_TABS: AppConfigNavGroup[] = DEFAULT_APP_CONFIG.nav_groups;

export function getActiveTab(
  pathname: string,
  tabs: AppConfigNavGroup[] = TOP_NAV_TABS,
): string | null {
  for (const tab of tabs) {
    if (tab.paths.some((p) => pathname === p || pathname.startsWith(p + "/"))) {
      return tab.key;
    }
  }
  return null;
}

export function TopNav() {
  const pathname = usePathname();
  const router = useRouter();
  const { user, logout } = useAuth();
  const { config } = useEffectiveAppConfig();
  const tabs = getVisibleNavGroups(config, user?.role);
  const activeTab = getActiveTab(pathname, tabs);
  const brand = config.brand ?? DEFAULT_APP_CONFIG.brand;

  return (
    <header className="h-12 shrink-0 flex items-center justify-between gap-2 border-b border-border bg-card px-3 sm:px-4">
      <div className="flex min-w-0 flex-1 items-center">
        <Link href="/jvlang/dashboard" className="mr-3 flex shrink-0 items-center gap-2 sm:mr-6">
          <div className="h-6 w-6 rounded-md bg-brand-500 flex items-center justify-center text-white text-xs font-semibold">
            {brand.logo_text || "J"}
          </div>
          <span className="text-sm font-semibold text-slate-900">{brand.name || "Jvlang"}</span>
        </Link>
        <nav className="-mb-px flex min-w-0 items-center gap-1 overflow-x-auto">
          {tabs.map((tab) => (
            <button
              key={tab.key}
              type="button"
              onClick={() => router.push(tab.default_path)}
              className={cn(
                "h-12 shrink-0 px-3 text-sm font-medium border-b-2 transition-colors",
                activeTab === tab.key
                  ? "border-brand-600 text-brand-700"
                  : "border-transparent text-slate-500 hover:text-slate-700 hover:bg-slate-50",
              )}
            >
              {tab.label}
            </button>
          ))}
        </nav>
      </div>

      <div className="flex shrink-0 items-center gap-1 sm:gap-2">
        <AgentStatusBadge className="hidden sm:inline-flex" />
        <Link
          href="/jvlang/notifications"
          className="h-8 w-8 rounded-md flex items-center justify-center text-slate-500 hover:text-brand-700 hover:bg-brand-50 transition-colors"
          aria-label="通知中心"
        >
          <Bell className="h-4 w-4" />
        </Link>

        <div className="flex items-center gap-2 pl-1">
          <Avatar>
            <AvatarFallback>
              {user?.username?.charAt(0).toUpperCase() ?? "?"}
            </AvatarFallback>
          </Avatar>
          <div className="hidden sm:block min-w-0">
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
              {user?.email || "-"}
            </div>
          </div>
          <a
            href={AGENT_DOWNLOAD_URL}
            download
            className="h-7 w-7 rounded-md flex items-center justify-center text-slate-400 hover:text-brand-700 hover:bg-brand-50 transition-colors"
            aria-label="下载 Agent"
          >
            <Download className="h-3.5 w-3.5" />
          </a>
          <button
            type="button"
            onClick={logout}
            className="h-7 w-7 rounded-md flex items-center justify-center text-slate-400 hover:text-danger hover:bg-danger-bg transition-colors"
            aria-label="退出登录"
          >
            <LogOut className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>
    </header>
  );
}
