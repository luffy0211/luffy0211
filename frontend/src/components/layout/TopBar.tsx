"use client";

import { Blocks, HelpCircle, Image as ImageIcon, LayoutGrid, MessageSquare, UserRound } from "lucide-react";

const appNavs = [
  { href: "http://127.0.0.1:3100", label: "工作台", icon: LayoutGrid, active: false },
  { href: "http://127.0.0.1:3200", label: "图片优化", icon: ImageIcon, active: true },
  { href: "http://127.0.0.1:5173", label: "商品分发", icon: Blocks, active: false },
];

interface TopBarProps {
  onOpenModelLibrary?: () => void;
}

export function TopBar({ onOpenModelLibrary }: TopBarProps) {
  return (
    <header className="h-[62px] flex items-center px-5 bg-white/85 backdrop-blur-sm border-b border-[rgba(199,210,254,0.5)]">
      {/* Logo */}
      <div className="flex items-center gap-2 min-w-[260px]">
        <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-[#4158d0] to-[#c850c0] flex items-center justify-center text-white text-sm font-bold">
          叮
        </div>
        <div className="text-[17px] font-bold dd-gradient-text">巨浪童装AI</div>
        <span className="text-[11px] px-1.5 py-0.5 rounded bg-[rgba(200,80,192,0.1)] text-[#c850c0] font-semibold ml-1">BETA</span>
      </div>

      <div className="flex-1 flex items-center justify-center gap-3">
        <nav className="flex items-center gap-2 rounded-full border border-[rgba(199,210,254,0.72)] bg-white/80 px-2 py-2 shadow-[0_8px_22px_rgba(65,88,208,0.08)] backdrop-blur">
          {appNavs.map((item) => {
            const Icon = item.icon;
            return (
              <a
                key={item.label}
                href={item.href}
                className={`dd-nav-button gap-2 transition ${
                  item.active
                    ? "dd-nav-button-active"
                    : "text-neutral-600 hover:bg-[rgba(65,88,208,0.06)]"
                }`}
              >
                <Icon className="h-4 w-4" />
                {item.label}
              </a>
            );
          })}
        </nav>
        <button
          onClick={onOpenModelLibrary}
          className="dd-button gap-2 transition"
        >
          <UserRound className="w-4 h-4" />
          我的模特库
        </button>
      </div>

      {/* 右侧指标 */}
      <div className="flex items-center gap-2">
        <div className="flex items-center gap-3 pr-3">
          <Metric label="图像模型" value="gpt-image-2" />
          <Metric label="对话模型" value="Qwen3" />
        </div>
        <button className="dd-button-soft !h-9 !min-h-9 !min-w-[84px] !px-3 gap-1 !text-xs">
          <HelpCircle className="w-3.5 h-3.5" />
          用户手册
        </button>
        <button className="dd-button-soft !h-9 !min-h-9 !min-w-[84px] !px-3 gap-1 !text-xs">
          <MessageSquare className="w-3.5 h-3.5" />
          咨询
        </button>
        <div className="w-9 h-9 rounded-full bg-gradient-to-br from-[#4158d0] to-[#c850c0] flex items-center justify-center text-white font-semibold text-sm">
          U
        </div>
      </div>
    </header>
  );
}

function Metric({ label, value }: { label: string; value: string }) {
  return (
    <div className="text-[11px] leading-tight">
      <div className="text-neutral-400">{label}</div>
      <div className="font-semibold text-neutral-700">{value}</div>
    </div>
  );
}
