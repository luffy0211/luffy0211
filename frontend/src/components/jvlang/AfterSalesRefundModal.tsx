"use client";

import { Loader2 } from "lucide-react";
import type { ShopAccount } from "@/lib/jvlang-api";

interface Props {
  accounts: ShopAccount[];
  loggedInCount: number;
  selectedIds: Set<number>;
  submitting: boolean;
  keywords: string[];
  onClose: () => void;
  onToggleShop: (id: number) => void;
  onToggleAll: () => void;
  onAddKeyword: (kw: string) => void;
  onRemoveKeyword: (i: number) => void;
  onSubmit: () => void;
}

export default function AfterSalesRefundModal({
  accounts,
  loggedInCount,
  selectedIds,
  submitting,
  keywords,
  onClose,
  onToggleShop,
  onToggleAll,
  onAddKeyword,
  onRemoveKeyword,
  onSubmit,
}: Props) {
  return (
    <div className="dd-overlay fixed inset-0 z-50 flex items-center justify-center">
      <div className="fixed inset-0 bg-black/30" onClick={onClose} />
      <div className="dd-modal w-[460px] overflow-hidden relative z-10">
        <div className="flex items-center justify-between px-5 py-3 border-b border-neutral-100 bg-gradient-to-r from-[rgba(65,88,208,0.05)] to-[rgba(200,80,192,0.04)]">
          <h3 className="font-bold text-sm text-neutral-700">新建退款任务</h3>
          <button onClick={onClose} className="text-neutral-400 hover:text-neutral-600">✕</button>
        </div>
        <div className="p-5 space-y-4">
          <div className="space-y-2">
            <span className="text-sm font-medium text-neutral-600">关键字 ({keywords.length})</span>
            <div className="flex items-center gap-1">
              <input
                type="text"
                placeholder="输入关键字，回车添加"
                className="flex-1 dd-input !py-1 text-xs"
                onKeyDown={(e) => {
                  if (e.key === "Enter") {
                    e.preventDefault();
                    onAddKeyword((e.target as HTMLInputElement).value);
                    (e.target as HTMLInputElement).value = "";
                  }
                }}
              />
            </div>
            <div className="flex flex-wrap gap-1 min-h-[28px]">
              {keywords.length === 0 ? (
                <span className="text-xs text-neutral-400 py-1">暂无关键字</span>
              ) : (
                keywords.map((kw, i) => (
                  <span key={i} className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-red-50 border border-red-200 text-[11px] font-medium text-red-600">
                    {kw}
                    <button onClick={() => onRemoveKeyword(i)} className="text-red-400 hover:text-red-600 leading-none">×</button>
                  </span>
                ))
              )}
            </div>
          </div>
          <div className="space-y-2">
            <div className="flex items-center justify-between">
              <span className="text-sm font-medium text-neutral-600">选择店铺</span>
              <button onClick={onToggleAll} className="text-xs text-indigo-500 hover:text-indigo-700">
                {selectedIds.size === loggedInCount ? "取消全选" : "全选"}
              </button>
            </div>
            <div className="space-y-1 max-h-60 overflow-y-auto">
              {accounts.filter((a) => a.login_active).length === 0 ? (
                <p className="text-xs text-neutral-400 py-4 text-center">没有已登录的店铺</p>
              ) : (
                accounts.filter((a) => a.login_active).map((a) => (
                  <label key={a.id} className="flex items-center gap-3 px-3 py-2 rounded-lg border border-neutral-100 hover:bg-neutral-50 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={selectedIds.has(a.id)}
                      onChange={() => onToggleShop(a.id)}
                      className="w-4 h-4 rounded border-gray-300 text-blue-600"
                    />
                    <span className="text-sm text-neutral-700">{a.account_name}</span>
                    <span className="w-1.5 h-1.5 rounded-full bg-green-500" title="已登录" />
                  </label>
                ))
              )}
            </div>
          </div>
        </div>
        <div className="flex justify-end gap-3 px-5 py-3 border-t border-neutral-100">
          <button onClick={onClose} className="dd-button-soft text-xs">取消</button>
          <button onClick={onSubmit} disabled={submitting} className="dd-button text-xs gap-1.5 disabled:opacity-50">
            {submitting && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
            创建任务
          </button>
        </div>
      </div>
    </div>
  );
}
