"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Blocks, Image as ImageIcon, LayoutGrid, Video } from "lucide-react";
import { useAppStore } from "@/lib/store";

const mainNavs = [
  { href: "/", label: "工作台", icon: LayoutGrid },
  { href: "/ecom", label: "图片优化", icon: ImageIcon },
  { href: "/video", label: "AI 视频", icon: Video },
  { href: "/luffy", label: "商品分发", icon: Blocks },
];


export function GlobalSidebar() {
  const pathname = usePathname();
  const currentUser = useAppStore((s) => s.currentUser);
  return (
    <aside className="w-56 shrink-0 flex flex-col h-screen bg-white/85 backdrop-blur-xl border-r border-[rgba(199,210,254,0.5)] sticky top-0 z-30">
      {/* Logo */}
      <div className="px-4 py-[18px] flex items-center gap-2 border-b border-[rgba(199,210,254,0.4)]">
        <div className="w-8 h-8 shrink-0 rounded-lg bg-gradient-to-br from-[#4158d0] to-[#c850c0] flex items-center justify-center text-white text-sm font-bold">
          叮
        </div>
        <div className="text-[15px] font-bold dd-gradient-text truncate">巨浪童装AI</div>
        <span className="text-[10px] px-1.5 py-0.5 rounded bg-[rgba(200,80,192,0.1)] text-[#c850c0] font-semibold shrink-0">BETA</span>
      </div>

      {/* Main nav */}
      <nav className="p-3 space-y-0.5">
        {mainNavs.map(({ href, label, icon: Icon }) => {
          const active = href === "/" ? pathname === "/" : pathname.startsWith(href);
          return (
            <Link
              key={href}
              href={href}
              className={`flex items-center gap-3 h-10 rounded-xl px-3 text-sm font-bold transition-colors ${
                active
                  ? "dd-nav-button-active"
                  : "text-neutral-600 hover:bg-[rgba(65,88,208,0.06)]"
              }`}
            >
              <Icon className="w-4 h-4 shrink-0" />
              {label}
            </Link>
          );
        })}
      </nav>



      <div className="flex-1" />

      {/* Bottom user area — only visible after login */}
      {currentUser && (
        <div className="p-3 border-t border-[rgba(199,210,254,0.4)]">
          <div className="flex items-center gap-3 px-2 py-2 rounded-xl hover:bg-[rgba(65,88,208,0.04)] transition-colors cursor-default">
            <div className="w-8 h-8 shrink-0 rounded-full bg-gradient-to-br from-[#4158d0] to-[#c850c0] flex items-center justify-center text-white font-semibold text-sm">
              {(currentUser.display_name || currentUser.username).slice(0, 1).toUpperCase()}
            </div>
            <div className="min-w-0">
              <div className="text-xs font-semibold text-neutral-700 truncate">{currentUser.display_name || currentUser.username}</div>
              <div className="text-[10px] text-neutral-400">内部账号</div>
            </div>
          </div>
        </div>
      )}
    </aside>
  );
}
