"use client";
import { Sparkles, Factory, ShieldCheck, TrendingUp, Compass, AlertTriangle } from "lucide-react";
import type { CandidateSummary } from "@/lib/jvlang-api";

const VERDICT_STYLE: Record<string, string> = { "强推": "bg-[#c850c0] text-white", "推荐": "bg-[#4158d0] text-white", "可选": "bg-amber-500 text-white", "不推荐": "bg-neutral-300 text-neutral-700" };

export function CandidateCard({ c, rank, onOpen }: { c: CandidateSummary; rank: number; onOpen: () => void }) {
  const tags: { icon: any; text: string }[] = [];
  if (c.dimensions_summary.blue_ocean >= 80) tags.push({ icon: Compass, text: "蓝海" });
  if (c.dimensions_summary.supply_stability >= 85) tags.push({ icon: Factory, text: c.snapshot.industry_belt || "源头工厂" });
  if (c.dimensions_summary.compliance_safety >= 80) tags.push({ icon: ShieldCheck, text: `${c.snapshot.safety_class}类合规` });
  if (c.dimensions_summary.trend_momentum >= 80) tags.push({ icon: TrendingUp, text: "高动能" });
  if (c.key_warnings.length > 0) tags.push({ icon: AlertTriangle, text: "有风险" });
  const profit = c.snapshot.cost_price && c.snapshot.sale_price ? (((c.snapshot.sale_price - c.snapshot.cost_price) / c.snapshot.sale_price) * 100).toFixed(0) + "%" : "--";
  return (
    <button onClick={onOpen} className="group relative bg-white rounded-2xl border border-[rgba(199,210,254,0.5)] hover:border-[#4158d0] hover:shadow-lg transition overflow-hidden text-left h-[380px] flex flex-col">
      <div className="absolute top-2 left-2 w-7 h-7 rounded-full bg-white/90 backdrop-blur text-xs font-bold flex items-center justify-center shadow z-10">#{rank}</div>
      <span className={`absolute top-2 right-2 px-2 py-0.5 rounded-full text-[10px] font-bold z-10 ${VERDICT_STYLE[c.verdict] || VERDICT_STYLE["可选"]}`}>{c.verdict}</span>
      <div className="h-[220px] bg-neutral-50 flex items-center justify-center overflow-hidden"><img src={c.snapshot.main_image_oss_url || c.snapshot.main_image_url} alt={c.snapshot.title} className="w-full h-full object-cover group-hover:scale-105 transition" loading="lazy" /></div>
      <div className="flex-1 p-3 flex flex-col gap-2">
        <h3 className="text-sm font-bold line-clamp-2 leading-snug">{c.snapshot.title}</h3>
        <div className="flex flex-wrap gap-1">{tags.slice(0, 3).map((t, i) => { const Icon = t.icon; return <span key={i} className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded bg-[rgba(65,88,208,0.08)] text-[#4158d0] text-[10px] font-medium"><Icon className="w-3 h-3" /> {t.text}</span>; })}</div>
        <div className="mt-auto flex items-end justify-between">
          <div className="flex items-center gap-1"><Sparkles className="w-4 h-4 text-[#4158d0]" /><span className="text-xl font-bold text-[#4158d0]">{c.total_score.toFixed(0)}</span><span className="text-xs text-neutral-400">分</span></div>
          <div className="text-right text-xs"><div className="text-neutral-400 line-through">¥{c.snapshot.cost_price?.toFixed(2) || "--"}</div><div className="text-neutral-700 font-bold text-base">¥{c.snapshot.sale_price?.toFixed(2) || c.snapshot.estimated_price?.toFixed(2) || "--"}</div><div className="text-emerald-600 text-[10px]">毛利 {profit}</div></div>
        </div>
      </div>
    </button>
  );
}
