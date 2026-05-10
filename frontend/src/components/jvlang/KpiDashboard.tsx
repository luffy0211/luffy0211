"use client";

import { useEffect, useRef, useState } from "react";
import { TrendingUp, Target, Store, Package, Flame, Archive, AlertTriangle, CheckCircle2, XCircle } from "lucide-react";
import { getKpi, type KpiData } from "@/lib/jvlang-api";

const PLATFORM_LABELS: Record<string, string> = {
  doudian: "抖店", xhs: "小红书", pinduoduo: "拼多多",
};

export default function KpiDashboard() {
  const [kpi, setKpi] = useState<KpiData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const mountedRef = useRef(true);

  useEffect(() => {
    mountedRef.current = true;
    (async () => {
      try { const { data } = await getKpi(); if (mountedRef.current) setKpi(data); }
      catch (e: unknown) { if (mountedRef.current) setError((e as Error).message || "加载失败"); }
      if (mountedRef.current) setLoading(false);
    })();
    return () => { mountedRef.current = false; };
  }, []);

  if (loading) return <div className="flex items-center justify-center py-20"><div className="h-8 w-8 animate-spin rounded-full border-2 border-[#4158d0] border-t-transparent" /></div>;
  if (error || !kpi) return <div className="dd-empty p-10 text-center text-sm text-red-500">{error || "暂无数据"}</div>;

  const { efficiency, business, platform_health } = kpi;

  const effCards = [
    { label: "商品总数", value: efficiency.total_products, icon: Package },
    { label: "在售数", value: efficiency.listed_count, icon: Store },
    { label: "爆品数", value: efficiency.hot_count, icon: Flame },
    { label: "爆品命中率", value: `${efficiency.hot_rate}%`, sub: `目标 ≥ ${efficiency.hot_rate_target}%`, icon: Target, ok: efficiency.hot_rate >= efficiency.hot_rate_target },
    { label: "已下架", value: efficiency.delisted_count, icon: Archive },
  ];

  const bizCards = [
    { label: "月GMV", value: business.month_gmv > 0 ? `¥${business.month_gmv.toLocaleString()}` : "—", sub: `目标 ¥${business.month_gmv_target.toLocaleString()}`, ok: business.month_gmv >= business.month_gmv_target },
    { label: "退货率", value: business.return_rate > 0 ? `${business.return_rate}%` : "—", sub: `目标 ≤ ${business.return_rate_target}%`, ok: business.return_rate <= business.return_rate_target },
    { label: "客单价", value: business.avg_order_value > 0 ? `¥${business.avg_order_value}` : "—", sub: `目标 ≥ ¥${business.avg_order_value_target}`, ok: business.avg_order_value >= business.avg_order_value_target },
    { label: "动销率", value: business.sell_through_rate > 0 ? `${business.sell_through_rate}%` : "—", sub: `目标 ≥ ${business.sell_through_target}%`, ok: business.sell_through_rate >= business.sell_through_target },
  ];

  return (
    <div className="space-y-6">
      <section>
        <div className="flex items-center gap-2 mb-3 text-sm font-bold text-neutral-700"><TrendingUp size={16} className="text-[#4158d0]" /> 效率指标</div>
        <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-5 gap-3">
          {effCards.map((c) => (
            <div key={c.label} className="dd-card p-4 transition hover:-translate-y-0.5">
              <div className="flex items-center gap-2 text-xs text-neutral-500 mb-1"><c.icon size={14} className="text-[#756aff]" />{c.label}</div>
              <div className="text-2xl font-black text-neutral-900">{c.value}</div>
              {c.sub && <div className={`text-[11px] mt-0.5 ${c.ok ? "text-green-600" : "text-amber-600"}`}>{c.ok ? <CheckCircle2 size={10} className="inline mr-0.5" /> : <AlertTriangle size={10} className="inline mr-0.5" />}{c.sub}</div>}
            </div>
          ))}
        </div>
      </section>

      <section>
        <div className="flex items-center gap-2 mb-3 text-sm font-bold text-neutral-700"><Target size={16} className="text-[#c850c0]" /> 经营指标</div>
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
          {bizCards.map((c) => (
            <div key={c.label} className="dd-card p-4 transition hover:-translate-y-0.5">
              <div className="text-xs text-neutral-500 mb-1">{c.label}</div>
              <div className="text-2xl font-black text-neutral-900">{c.value}</div>
              <div className={`text-[11px] mt-0.5 ${c.ok ? "text-green-600" : c.sub ? "text-neutral-400" : "text-amber-600"}`}>{c.sub}</div>
            </div>
          ))}
        </div>
      </section>

      <section>
        <div className="flex items-center gap-2 mb-3 text-sm font-bold text-neutral-700"><Store size={16} className="text-[#756aff]" /> 平台健康</div>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
          {Object.entries(platform_health).map(([code, h]) => (
            <div key={code} className="dd-card p-4 flex items-center justify-between">
              <div>
                <div className="text-sm font-bold text-neutral-800">{PLATFORM_LABELS[code] || code}</div>
                <div className="text-xs text-neutral-500 mt-0.5">{h.score != null ? `评分 ${h.score}` : "状态"}{h.target != null ? ` / 目标 ${h.target}` : ""}</div>
              </div>
              {h.status === "ok" ? <span className="dd-badge dd-badge-success text-[11px]"><CheckCircle2 size={12} /> 正常</span>
                : h.status === "unknown" ? <span className="dd-badge dd-badge-muted text-[11px]">待检测</span>
                  : <span className="dd-badge dd-badge-danger text-[11px]"><XCircle size={12} /> 异常</span>}
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}
