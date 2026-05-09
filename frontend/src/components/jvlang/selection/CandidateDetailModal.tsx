"use client";
import { useEffect, useState } from "react";
import { X, ExternalLink, Plus, Check, Sparkles, AlertTriangle, ThumbsUp } from "lucide-react";
import { jvlangFetchCandidate, jvlangPickCandidate, type CandidateDetail } from "@/lib/jvlang-api";
import { toast } from "sonner";
import { DimensionRadar } from "./DimensionRadar";
import { ProfitFlowChart } from "./ProfitFlowChart";
import { TrendMiniChart } from "./TrendMiniChart";

export function CandidateDetailModal({ candidateId, onClose, onPicked }: { candidateId: number; onClose: () => void; onPicked: (pickId: number) => void }) {
  const [detail, setDetail] = useState<CandidateDetail | null>(null);
  const [picking, setPicking] = useState(false);
  useEffect(() => { jvlangFetchCandidate(candidateId).then(r => setDetail(r.data)); }, [candidateId]);
  if (!detail) return <ModalShell onClose={onClose}><div className="p-12 text-center text-neutral-400">加载中...</div></ModalShell>;
  const pick = async () => { setPicking(true); try { const { data } = await jvlangPickCandidate({ candidate_id: candidateId }); toast.success("已加入待铺货池"); onPicked(data.pick_id); } catch (e: any) { toast.error(e.message || "加入失败"); } finally { setPicking(false); } };
  const d = detail.dimensions;
  const profitMargin = d.profit_potential.breakdown?.profit_margin ?? 0;
  return (
    <ModalShell onClose={onClose}><div className="grid grid-cols-1 md:grid-cols-2 gap-6 p-6 max-h-[90vh] overflow-y-auto">
      <div className="space-y-2">
        <div className="aspect-square rounded-xl bg-neutral-50 overflow-hidden"><img src={detail.snapshot.main_image_oss_url} alt={detail.snapshot.title} className="w-full h-full object-cover" /></div>
        <div className="grid grid-cols-4 gap-2">{(detail.snapshot.sku_image_urls || []).slice(0, 8).map((u, i) => (<div key={i} className="aspect-square rounded-lg bg-neutral-50 overflow-hidden"><img src={u} alt="" className="w-full h-full object-cover" /></div>))}</div>
      </div>
      <div className="space-y-5">
        <div><div className="flex items-start justify-between gap-2 mb-2"><span className="text-xs text-neutral-400">#{detail.rank}</span><span className="px-2 py-0.5 rounded-full text-xs font-bold bg-[#c850c0] text-white">{detail.verdict}</span></div><h2 className="text-lg font-bold leading-snug">{detail.snapshot.title}</h2><div className="mt-2 flex items-center gap-2"><Sparkles className="w-5 h-5 text-[#4158d0]" /><span className="text-3xl font-bold text-[#4158d0]">{detail.total_score.toFixed(1)}</span><span className="text-sm text-neutral-400">/ 100</span></div></div>
        <div className="bg-neutral-50 rounded-xl p-3 grid grid-cols-3 gap-2 text-center"><div><div className="text-[10px] text-neutral-400">货源价</div><div className="text-base font-bold text-neutral-600">¥{detail.snapshot.cost_price?.toFixed(2)}</div></div><div><div className="text-[10px] text-neutral-400">建议终端价</div><div className="text-base font-bold text-[#4158d0]">¥{(detail.snapshot.sale_price ?? detail.snapshot.estimated_price)?.toFixed(2)}</div></div><div><div className="text-[10px] text-neutral-400">单件净利</div><div className="text-base font-bold text-emerald-600">¥{d.profit_potential.breakdown?.net_profit?.toFixed(2)}（{(profitMargin * 100).toFixed(1)}%）</div></div></div>
        <Section title="8 维评分"><DimensionRadar dimensions={d} /></Section>
        {d.profit_potential.breakdown && <Section title="利润全链路"><ProfitFlowChart breakdown={d.profit_potential.breakdown} /></Section>}
        {d.trend_momentum.trend_chart_data && d.trend_momentum.trend_chart_data.length > 0 && <Section title="30 天销量趋势"><TrendMiniChart data={d.trend_momentum.trend_chart_data} /></Section>}
        <Section title="AI 推荐理由" icon={<Sparkles className="w-4 h-4 text-[#4158d0]" />}><p className="text-sm text-neutral-700 leading-relaxed">{detail.ai_reasoning}</p></Section>
        <div className="grid grid-cols-2 gap-3">
          <div className="bg-emerald-50 rounded-xl p-3"><div className="flex items-center gap-1 mb-2 text-xs font-bold text-emerald-700"><ThumbsUp className="w-3.5 h-3.5" /> 优势</div><ul className="space-y-1 text-xs text-emerald-900">{detail.key_strengths.map((s, i) => <li key={i}>• {s}</li>)}</ul></div>
          <div className="bg-amber-50 rounded-xl p-3"><div className="flex items-center gap-1 mb-2 text-xs font-bold text-amber-700"><AlertTriangle className="w-3.5 h-3.5" /> 风险点</div><ul className="space-y-1 text-xs text-amber-900">{detail.key_warnings.length === 0 && <li className="text-amber-500">-- 无明显风险 --</li>}{detail.key_warnings.map((s, i) => <li key={i}>• {s}</li>)}</ul></div>
        </div>
        <div className="flex gap-3 pt-2 border-t border-neutral-100">
          <a href={detail.snapshot.source_url} target="_blank" rel="noopener" className="flex-1 py-2.5 rounded-xl border border-neutral-200 text-sm text-neutral-600 font-medium text-center hover:bg-neutral-50 inline-flex items-center justify-center gap-1.5"><ExternalLink className="w-4 h-4" /> 查看源页面</a>
          <button onClick={pick} disabled={picking || detail.is_picked} className="flex-1 py-2.5 rounded-xl bg-[#4158d0] text-white text-sm font-bold disabled:opacity-50 hover:bg-[#3548b8] inline-flex items-center justify-center gap-1.5">{detail.is_picked ? <><Check className="w-4 h-4" /> 已在待铺货池</> : picking ? "加入中..." : <><Plus className="w-4 h-4" /> 加入待铺货池</>}</button>
        </div>
      </div>
    </div></ModalShell>
  );
}
function Section({ title, icon, children }: { title: string; icon?: React.ReactNode; children: React.ReactNode }) { return <div><div className="flex items-center gap-1.5 mb-2 text-xs font-bold text-neutral-500 uppercase tracking-wider">{icon} {title}</div>{children}</div>; }
function ModalShell({ children, onClose }: { children: React.ReactNode; onClose: () => void }) { return <div className="fixed inset-0 z-50 bg-black/40 backdrop-blur-sm flex items-center justify-center p-4" onClick={onClose}><div className="bg-white rounded-2xl shadow-2xl w-full max-w-5xl relative" onClick={e => e.stopPropagation()}><button onClick={onClose} className="absolute top-3 right-3 z-10 w-8 h-8 rounded-full bg-white/80 hover:bg-neutral-100 flex items-center justify-center"><X className="w-5 h-5" /></button>{children}</div></div>; }
