"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { LayoutDashboard, ListTodo, Package, Settings } from "lucide-react";

const luffyNavs = [
  { href: "/luffy", label: "任务管理", icon: ListTodo },
  { href: "/luffy/dashboard", label: "仪表盘", icon: LayoutDashboard },
  { href: "/luffy/products", label: "商品管理", icon: Package },
  { href: "/luffy/platforms", label: "平台管理", icon: Settings },
];

export default function LuffyLayout({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();

  return (
    <div className="h-full flex flex-col overflow-hidden">
      {/* 页内 tab 导航 */}
      <div className="shrink-0 border-b border-[rgba(199,210,254,0.5)] bg-white/70 backdrop-blur-sm px-5 flex items-center gap-1 h-[52px]">
        {luffyNavs.map(({ href, label, icon: Icon }) => {
          const active = pathname === href;
          return (
            <Link
              key={href}
              href={href}
              className={`flex items-center gap-2 h-8 rounded-xl px-3 text-sm font-bold transition-colors ${
                active
                  ? "dd-nav-button-active"
                  : "text-neutral-500 hover:bg-[rgba(65,88,208,0.06)]"
              }`}
            >
              <Icon className="w-4 h-4 shrink-0" />
              {label}
            </Link>
          );
        })}
      </div>
      {/* 页面内容 */}
      <div className="flex-1 overflow-hidden">
        {children}
      </div>
    </div>
  );
}
