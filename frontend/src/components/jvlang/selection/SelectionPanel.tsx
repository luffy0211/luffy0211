"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { Sparkles, Plus, ShoppingBag } from "lucide-react";
import { jvlangFetchTasks, type SelectionTask } from "@/lib/jvlang-api";

export function SelectionPanel() {
  const [tasks, setTasks] = useState<SelectionTask[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    jvlangFetchTasks()
      .then(r => { setTasks(r.data.items); })
      .catch(() => { setError("加载失败，请刷新重试"); })
      .finally(() => { setLoading(false); });
  }, []);

  return (
    <div className="h-full overflow-y-auto">
      <div className="max-w-7xl mx-auto px-5 py-6 space-y-6">
        <div className="flex items-center justify-between">
          <h1 className="text-xl font-bold flex items-center gap-2">
            <Sparkles className="w-6 h-6 text-[#4158d0]" />
            AI 选品
          </h1>
          <div className="flex gap-2">
            <Link href="/jvlang/selection/pool" className="py-2 px-4 rounded-xl border border-[rgba(199,210,254,0.5)] text-sm font-bold text-neutral-600 hover:bg-[rgba(65,88,208,0.06)] inline-flex items-center gap-1.5">
              <ShoppingBag className="w-4 h-4" /> 待铺货池
            </Link>
            <Link href="/jvlang/selection/new" className="py-2 px-4 rounded-xl bg-[#4158d0] text-white text-sm font-bold hover:bg-[#3548b8] inline-flex items-center gap-1.5">
              <Plus className="w-4 h-4" /> 新建选品
            </Link>
          </div>
        </div>

        {loading ? (
          <div className="py-16 text-center text-neutral-400">加载中...</div>
        ) : error ? (
          <div className="py-16 text-center text-red-400">{error}</div>
        ) : tasks.length === 0 ? (
          <div className="py-16 text-center text-neutral-400">
            <p>还没有选品任务。</p>
            <Link href="/jvlang/selection/new" className="text-[#4158d0] font-bold mt-2 inline-block">创建第一个</Link>
          </div>
        ) : (
          <div className="space-y-2">
            {tasks.map(t => (
              <Link key={t.id} href={`/jvlang/selection/${t.id}`} className="block bg-white border border-[rgba(199,210,254,0.5)] rounded-xl p-4 hover:border-[#4158d0] hover:shadow-sm transition">
                <div className="flex items-center justify-between">
                  <div>
                    <span className="font-bold">#{t.id}</span>
                    <span className="ml-2 text-sm text-neutral-500">{t.strategy_label}</span>
                    <span className="ml-2 text-xs text-neutral-400">{t.gender} · {t.age_segment === "xiao" ? "小童" : "大童"}</span>
                  </div>
                  <StatusBadge status={t.status} />
                </div>
                <div className="mt-2 flex gap-4 text-xs text-neutral-500">
                  <span>平台: {t.platforms.join(", ")}</span>
                  <span>候选: {t.candidates_top_n}</span>
                  <span>成本: ¥{t.llm_total_cost_rmb.toFixed(2)}</span>
                  <span>{t.created_at.slice(0, 10)}</span>
                </div>
              </Link>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

export function StatusBadge({ status }: { status: string }) {
  const m: Record<string, { l: string; c: string }> = {
    pending:       { l: "排队中",   c: "bg-neutral-200 text-neutral-700" },
    crawling:      { l: "采集中",   c: "bg-blue-100 text-blue-700" },
    scoring:       { l: "评分中",   c: "bg-blue-100 text-blue-700" },
    llm_analyzing: { l: "AI分析中", c: "bg-purple-100 text-purple-700" },
    done:          { l: "已完成",   c: "bg-emerald-100 text-emerald-700" },
    partial:       { l: "部分完成", c: "bg-amber-100 text-amber-700" },
    failed:        { l: "失败",     c: "bg-red-100 text-red-700" },
  };
  const s = m[status] || m.pending;
  return <span className={`px-2 py-0.5 rounded-full text-xs font-bold ${s.c}`}>{s.l}</span>;
}
