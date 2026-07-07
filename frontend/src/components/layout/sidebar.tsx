"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  Activity,
  BarChart3,
  Eye,
  GitBranch,
  Image as ImageIcon,
  KeyRound,
  LayoutDashboard,
  ListChecks,
  Rocket,
  Shield,
  ShoppingBag,
  Smartphone,
  Sparkles,
  StickyNote,
  Trophy,
  Users as UsersIcon,
  Video,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { useEffectiveAppConfig } from "@/hooks/use-app-config";
import { getVisibleNavGroups } from "@/lib/app-config";
import type { AppConfigNavItem } from "@/lib/types/app-config";
import { useAuth } from "@/providers/auth-provider";
import { cn } from "@/lib/utils";
import { getActiveTab } from "./top-nav";

const ICONS: Record<string, React.ComponentType<{ className?: string }>> = {
  Activity,
  BarChart3,
  Eye,
  GitBranch,
  ImageIcon,
  KeyRound,
  LayoutDashboard,
  ListChecks,
  Rocket,
  Shield,
  ShoppingBag,
  Smartphone,
  Sparkles,
  StickyNote,
  Trophy,
  UsersIcon,
  Video,
};

function iconFor(item: AppConfigNavItem) {
  return ICONS[item.icon] ?? ListChecks;
}

export function Sidebar() {
  const pathname = usePathname();
  const { user } = useAuth();
  const { config } = useEffectiveAppConfig();
  const navGroups = getVisibleNavGroups(config, user?.role);
  const activeTab = getActiveTab(pathname, navGroups);
  const group = navGroups.find((item) => item.key === activeTab);
  const items = group?.items ?? [];

  if (!group) return null;

  return (
    <aside className="hidden w-[200px] shrink-0 flex-col border-r border-border bg-card md:flex">
      <div className="flex-1 overflow-y-auto py-4">
        <div className="px-3 mb-4">
          <div className="px-2 mb-1.5 text-[11px] font-medium uppercase tracking-wider text-slate-400">
            {group.label}
          </div>
          <nav className="flex flex-col gap-0.5">
            {items.map((item) => {
              const Icon = iconFor(item);
              if (item.soon) {
                return (
                  <div
                    key={item.label}
                    className="flex items-center gap-2 h-8 px-2 rounded-md text-sm text-slate-400 cursor-not-allowed select-none"
                  >
                    <Icon className="h-4 w-4 shrink-0" />
                    <span className="truncate">{item.label}</span>
                    <Badge tone="muted" className="h-4 text-[9px] px-1 leading-none ml-auto">
                      即将上线
                    </Badge>
                  </div>
                );
              }
              const active =
                pathname === item.href || pathname.startsWith(item.href + "/");
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  className={cn(
                    "flex items-center gap-2 h-8 px-2 rounded-md text-sm transition-colors",
                    active
                      ? "bg-brand-50 text-brand-700 font-medium"
                      : "text-slate-600 font-normal hover:bg-slate-100",
                  )}
                >
                  <Icon className="h-4 w-4 shrink-0" />
                  <span className="truncate">{item.label}</span>
                </Link>
              );
            })}
          </nav>
        </div>
      </div>
    </aside>
  );
}
