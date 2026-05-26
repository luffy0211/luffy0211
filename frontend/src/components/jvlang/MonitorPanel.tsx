"use client";

import { useEffect, useRef, useState, useCallback } from "react";
import { Shield, Play, RefreshCw, CheckCircle2, XCircle, AlertTriangle, Clock, Flame, Archive, Loader2, ShoppingBag, Trash2, Eye } from "lucide-react";
import { getRiskAudit, runDailyBatch, getHotProducts, getDelistCandidates, getMonitoredProducts, removeMonitoredProduct, type RiskAudit, type HotProduct, type DelistCandidate, type MonitoredProduct } from "@/lib/jvlang-api";
import { toast } from "@/lib/toast";

const PLATFORM_LABELS: Record<string, string> = {
  doudian: "抖店", xhs: "小红书", pinduoduo: "拼多多", qianniu: "千牛", weixin: "微信",
};

export default function MonitorPanel() {
  const [risk, setRisk] = useState<RiskAudit | null>(null);
  const [hotProducts, setHotProducts] = useState<HotProduct[]>([]);
  const [delistCandidates, setDelistCandidates] = useState<DelistCandidate[]>([]);
  const [monitoredProducts, setMonitoredProducts] = useState<MonitoredProduct[]>([]);
  const [loading, setLoading] = useState(true);
  const [batchRunning, setBatchRunning] = useState(false);
  const [deleting, setDeleting] = useState<number | null>(null);
  const [error, setError] = useState("");
  const mountedRef = useRef(true);

  const loadAll = useCallback(async () => {
    try {
      const [riskRes, hotRes, delistRes, monitoredRes] = await Promise.all([getRiskAudit(), getHotProducts(), getDelistCandidates(), getMonitoredProducts()]);
      if (!mountedRef.current) return;
      setRisk(riskRes.data); setHotProducts(hotRes.data); setDelistCandidates(delistRes.data); setMonitoredProducts(monitoredRes.data);
      setError("");
    } catch (e: unknown) { if (mountedRef.current) setError((e as Error).message || "加载失败"); }
    if (mountedRef.current) setLoading(false);
  }, []);

  useEffect(() => { mountedRef.current = true; loadAll(); return () => { mountedRef.current = false; }; }, [loadAll]);

  const handleDailyBatch = async () => {
    setBatchRunning(true);
    try {
      const { data } = await runDailyBatch();
      toast.success(`批量任务完成: ${data.snapshots.snapshots_count} 快照, ${data.hot_triggered} 爆品, ${data.delisted} 下架, ${data.archived} 归档`);
      await loadAll();
    } catch (e: unknown) { toast.error((e as Error).message || "批量任务失败"); }
    setBatchRunning(false);
  };

  const handleDelete = async (productId: number) => {
    if (!confirm(`确定要从监控中移除商品 #${productId} 吗？`)) return;
    setDeleting(productId);
    try {
      await removeMonitoredProduct(productId);
      toast.success(`已移除 #${productId}`);
      await loadAll();
    } catch (e: unknown) { toast.error((e as Error).message || "移除失败"); }
    setDeleting(null);
  };

  if (loading) return <div className="flex items-center justify-center py-20"><div className="h-8 w-8 animate-spin rounded-full border-2 border-[#4158d0] border-t-transparent" /></div>;
  if (error) return <div className="dd-empty p-10 text-center text-sm text-red-500">{error}</div>;

  return (
    <div className="space-y-6">
      <div className="flex items-center gap-3">
        <button onClick={handleDailyBatch} disabled={batchRunning} className="dd-button flex items-center gap-2 px-5">
          {batchRunning ? <Loader2 size={16} className="animate-spin" /> : <Play size={16} />}执行每日批量任务
        </button>
        <button onClick={loadAll} className="dd-button-soft flex items-center gap-2 px-4"><RefreshCw size={14} /> 刷新数据</button>
      </div>

      <section>
        <div className="flex items-center gap-2 mb-3 text-sm font-bold text-neutral-700"><Eye size={16} className="text-[#4158d0]" /> 监控列表 ({monitoredProducts.length})</div>
        {monitoredProducts.length === 0 ? (
          <div className="dd-card p-6 text-center text-xs text-neutral-400">暂无上架商品被监控</div>
        ) : (
          <div className="dd-card overflow-hidden">
            <table className="w-full text-xs">
              <thead><tr className="text-neutral-500 border-b border-[rgba(199,210,254,0.3)]"><th className="text-left p-3 font-semibold">商品</th><th className="text-left p-3 font-semibold">上线标题</th><th className="text-right p-3 font-semibold">上架日期</th><th className="text-right p-3 font-semibold w-16">操作</th></tr></thead>
              <tbody>
                {monitoredProducts.map((p) => (
                  <tr key={p.product_id} className="border-b border-[rgba(199,210,254,0.15)] hover:bg-[rgba(65,88,208,0.03)]">
                    <td className="p-3 font-medium text-neutral-800">#{p.product_id}</td>
                    <td className="p-3 text-neutral-700 max-w-[300px] truncate">{p.sale_title}</td>
                    <td className="p-3 text-right text-neutral-400">{p.listed_at ? new Date(p.listed_at).toLocaleDateString("zh-CN") : "—"}</td>
                    <td className="p-3 text-right">
                      <button onClick={() => handleDelete(p.product_id)} disabled={deleting === p.product_id} className="text-red-400 hover:text-red-600 disabled:opacity-30" title="从监控中移除">
                        {deleting === p.product_id ? <Loader2 size={14} className="animate-spin" /> : <Trash2 size={14} />}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {risk && (
        <section>
          <div className="flex items-center gap-2 mb-3 text-sm font-bold text-neutral-700"><Shield size={16} className="text-[#4158d0]" /> 风控自检 <span className="text-xs text-neutral-400 font-normal">{risk.timestamp ? new Date(risk.timestamp).toLocaleString("zh-CN") : ""}</span></div>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div className="dd-card p-4">
              <div className="text-xs font-semibold text-neutral-500 mb-2 flex items-center gap-1"><Clock size={12} /> 登录态检测</div>
              <div className="space-y-1.5">
                {Object.entries(risk.login_states).map(([platform, state]) => (
                  <div key={platform} className="flex items-center justify-between text-xs">
                    <span className="text-neutral-600">{PLATFORM_LABELS[platform] || platform}</span>
                    {state.exists && state.healthy ? <span className="text-green-600 flex items-center gap-1"><CheckCircle2 size={11} /> {state.age_hours?.toFixed(1)}h</span>
                      : state.exists ? <span className="text-amber-600 flex items-center gap-1"><AlertTriangle size={11} /> {state.age_hours?.toFixed(1)}h</span>
                        : <span className="text-red-500 flex items-center gap-1"><XCircle size={11} /> 未登录</span>}
                  </div>
                ))}
              </div>
            </div>
            <div className="space-y-4">
              <div className="dd-card p-4">
                <div className="text-xs font-semibold text-neutral-500 mb-2">操作频率</div>
                <div className="space-y-1.5">
                  {Object.entries(risk.operation_frequency).map(([platform, f]) => (
                    <div key={platform} className="flex items-center justify-between text-xs">
                      <span className="text-neutral-600">{PLATFORM_LABELS[platform] || platform}</span>
                      <span className={f.ok ? "text-green-600" : "text-red-500"}>{f.current}{f.limit ? `/${f.limit}` : ""}{f.limit ? "次/小时" : ""}</span>
                    </div>
                  ))}
                </div>
              </div>
              <div className="dd-card p-4">
                <div className="text-xs font-semibold text-neutral-500 mb-2 flex items-center gap-1"><ShoppingBag size={12} /> 拼多多店铺</div>
                <div className={`text-sm font-bold ${risk.store_limit.ok ? "text-green-600" : "text-red-500"}`}>{risk.store_limit.store_count} / {risk.store_limit.limit} 店</div>
              </div>
            </div>
          </div>
        </section>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="dd-panel overflow-hidden">
          <div className="flex items-center gap-2 border-b border-[rgba(199,210,254,0.55)] p-4 font-bold text-neutral-800 text-sm">
            <Flame size={16} className="text-[#c850c0]" /> 爆品 (7日≥100单) {hotProducts.length > 0 && <span className="dd-badge dd-badge-danger text-[10px]">{hotProducts.length}</span>}
          </div>
          <div className="max-h-[360px] overflow-y-auto">
            {hotProducts.length === 0 ? <div className="dd-empty m-4 p-6 text-center text-xs">暂无爆品</div> : (
              <table className="w-full text-xs">
                <thead><tr className="text-neutral-500 border-b border-[rgba(199,210,254,0.3)]"><th className="text-left p-3 font-semibold">商品</th><th className="text-right p-3 font-semibold">7日下单</th><th className="text-right p-3 font-semibold">分平台</th></tr></thead>
                <tbody>
                  {hotProducts.map((h) => (
                    <tr key={h.product_id} className="border-b border-[rgba(199,210,254,0.15)] hover:bg-[rgba(65,88,208,0.03)]">
                      <td className="p-3 font-medium text-neutral-800 max-w-[200px] truncate">#{h.product_id} {h.title}</td>
                      <td className="p-3 text-right font-black text-[#c850c0]">{h.total_7d}</td>
                      <td className="p-3 text-right text-neutral-500">{Object.entries(h.platforms).map(([p, c]) => `${PLATFORM_LABELS[p] || p}:${c}`).join(" ")}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        </div>

        <div className="dd-panel overflow-hidden">
          <div className="flex items-center gap-2 border-b border-[rgba(199,210,254,0.55)] p-4 font-bold text-neutral-800 text-sm">
            <Archive size={16} className="text-[#756aff]" /> 下架候选 (7日&lt;100单)
          </div>
          <div className="max-h-[360px] overflow-y-auto">
            {delistCandidates.length === 0 ? <div className="dd-empty m-4 p-6 text-center text-xs">暂无待下架商品</div> : (
              <table className="w-full text-xs">
                <thead><tr className="text-neutral-500 border-b border-[rgba(199,210,254,0.3)]"><th className="text-left p-3 font-semibold">商品</th><th className="text-right p-3 font-semibold">7日下单</th><th className="text-right p-3 font-semibold">上架日期</th></tr></thead>
                <tbody>
                  {delistCandidates.map((d) => (
                    <tr key={d.product_id} className="border-b border-[rgba(199,210,254,0.15)] hover:bg-[rgba(200,80,192,0.03)]">
                      <td className="p-3 font-medium text-neutral-800 max-w-[200px] truncate">#{d.product_id} {d.title}</td>
                      <td className="p-3 text-right font-black text-red-500">{d.total_7d}</td>
                      <td className="p-3 text-right text-neutral-400">{d.listed_at ? new Date(d.listed_at).toLocaleDateString("zh-CN") : "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
