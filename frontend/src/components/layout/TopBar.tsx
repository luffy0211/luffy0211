"use client";

import { HelpCircle, LayoutGrid, MessageSquare, UserRound } from "lucide-react";

interface EcomSubHeaderProps {
  onOpenModelLibrary?: () => void;
  onOpenFlatlayLibrary?: () => void;
}

export function TopBar({ onOpenModelLibrary, onOpenFlatlayLibrary }: EcomSubHeaderProps) {
  return (
    <header className="h-[48px] shrink-0 flex items-center gap-3 px-4 bg-white/85 backdrop-blur-sm border-b border-[rgba(199,210,254,0.5)]">
      <button
        onClick={onOpenModelLibrary}
        className="dd-button gap-2 !h-8 !min-h-8 !px-3 !text-xs"
      >
        <UserRound className="w-3.5 h-3.5" />
        我的模特库
      </button>
      <button
        onClick={onOpenFlatlayLibrary}
        className="dd-button gap-2 !h-8 !min-h-8 !px-3 !text-xs"
      >
        <LayoutGrid className="w-3.5 h-3.5" />
        平铺模板库
      </button>

      <div className="flex-1" />

      <div className="flex items-center gap-3 pr-2">
        <Metric label="图像引擎" value="巨浪 V1" />
        <Metric label="对话引擎" value="巨浪 R1" />
      </div>
      <div className="flex items-center gap-1.5">
        <button className="dd-button-soft !h-8 !min-h-8 !min-w-0 !px-3 gap-1 !text-xs">
          <HelpCircle className="w-3.5 h-3.5" />
          用户手册
        </button>
        <button className="dd-button-soft !h-8 !min-h-8 !min-w-0 !px-3 gap-1 !text-xs">
          <MessageSquare className="w-3.5 h-3.5" />
          咨询
        </button>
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
