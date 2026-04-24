"use client";

import { Gift, HelpCircle, MessageSquare, UserRound } from "lucide-react";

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

      {/* 中间 邀请有礼 */}
      <div className="flex-1 flex items-center justify-center gap-3">
        <button
          onClick={onOpenModelLibrary}
          className="h-10 px-5 rounded-full text-sm font-bold text-white flex items-center gap-2 bg-gradient-to-r from-[#4158d0] to-[#c850c0] shadow-[0_6px_18px_rgba(117,106,255,0.28)] hover:shadow-[0_8px_24px_rgba(117,106,255,0.36)] transition"
        >
          <UserRound className="w-4 h-4" />
          我的模特库
        </button>
        <button className="h-9 px-4 rounded-full text-sm font-semibold text-white flex items-center gap-1.5 bg-gradient-to-r from-[#fabe51] to-[#f57616] shadow-[0_4px_14px_rgba(245,118,22,0.35)]">
          <Gift className="w-4 h-4" />
          邀请有礼
        </button>
      </div>

      {/* 右侧指标 */}
      <div className="flex items-center gap-2">
        <div className="flex items-center gap-3 pr-3">
          <Metric label="图像模型" value="gpt-image-2" />
          <Metric label="对话模型" value="Qwen3" />
        </div>
        <button className="h-8 px-3 rounded-lg border border-[rgba(199,210,254,0.6)] bg-white text-xs text-neutral-600 hover:bg-neutral-50 flex items-center gap-1">
          <HelpCircle className="w-3.5 h-3.5" />
          用户手册
        </button>
        <button className="h-8 px-3 rounded-lg border border-[rgba(199,210,254,0.6)] bg-white text-xs text-neutral-600 hover:bg-neutral-50 flex items-center gap-1">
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
