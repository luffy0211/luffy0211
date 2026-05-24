"use client";

import { useCallback, useEffect, useState } from "react";
import { Play, BarChart3, TrendingUp, AlertTriangle, Loader2, Package, Search, RefreshCw, ChevronLeft, ChevronRight, X } from "lucide-react";
import { getHotProducts, getDelistCandidates, getProducts, runDailyBatch, type Product } from "@/lib/jvlang-api";
import { toast } from "sonner";

const PAGE_SIZE = 12;

export default function StepMonitor() {
  const [hotProducts, setHotProducts] = useState<any[]>([]);
  const [delistCandidates, setDelistCandidates] = useState<any[]>([]);
  const [listedProducts, setListedProducts] = useState<Product[]>([]);
  const [totalListed, setTotalListed] = useState(0);
  const [loading, setLoading] = useState(true);
  const [tab, setTab] = useState<"listed" | "hot" | "delist">("listed");
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const [autoRefresh, setAutoRefresh] = useState(false);
  const [lastUpdated, setLastUpdated] = useState("");
  const [batchRunning, setBatchRunning] = useState(false);

  const load = useCallback(() => {
    Promise.all([
      getHotProducts().then(r => setHotProducts(r.data || [])).catch(() => {}),
      getDelistCandidates().then(r => setDelistCandidates(r.data || [])).catch(() => {}),
      getProducts({ page_size: PAGE_SIZE, page, status: "listed", ...(search ? { search } : {}) })
        .then(r => { setListedProducts(r.data.items || []); setTotalListed(r.data.total || 0); })
        .catch(() => {}),
    ]).finally(() => {
      setLoading(false);
      setLastUpdated(new Date().toLocaleTimeString("zh-CN", { hour: "2-digit", minute: "2-digit" }));
    });
  }, [page, search]);

  useEffect(() => { load(); setLoading(true); }, [load]);

  useEffect(() => {
    if (!autoRefresh) return;
    const timer = setInterval(load, 30000);
    return () => clearInterval(timer);
  }, [autoRefresh, load]);

  const handleDailyBatch = async () => {
    setBatchRunning(true);
    try {
      const { data } = await runDailyBatch();
      toast.success(`快照 ${data.snapshots.snapshots_count} · 爆品 ${data.hot_triggered} · 下架 ${data.delisted} · 归档 ${data.archived}`);
      load();
      setLoading(true);
    } catch (e: any) {
      toast.error(e.message || "批量任务失败");
    } finally {
      setBatchRunning(false);
    }
  };

  const tabs = [
    { key: "listed" as const, label: "在售", icon: Package, count: totalListed, cls: "text-blue-600 bg-blue-50" },
    { key: "hot" as const, label: "爆品", icon: TrendingUp, count: hotProducts.length, cls: "text-emerald-600 bg-emerald-50" },
    { key: "delist" as const, label: "下架候选", icon: AlertTriangle, count: delistCandidates.length, cls: "text-red-500 bg-red-50" },
  ];

  return (
    <div className="space-y-4">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-base font-bold text-neutral-800 flex items-center gap-2">
            <BarChart3 className="w-5 h-5 text-[#4158d0]" />
            第四步：监控
          </h2>
          <p className="text-xs text-neutral-500 mt-0.5">
            查看已上架商品的销量数据和判定结果
            {lastUpdated && <span className="text-neutral-400 ml-2">· 上次刷新 {lastUpdated}</span>}
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button onClick={handleDailyBatch} disabled={batchRunning} className="dd-button text-xs gap-1.5">
            {batchRunning ? <Loader2 className="w-3 h-3 animate-spin" /> : <Play className="w-3 h-3" />}
            {batchRunning ? "执行中..." : "触发批量"}
          </button>
          <button onClick={() => { load(); setLoading(true); }} className="dd-button-soft text-xs gap-1">
            <RefreshCw className={`w-3 h-3 ${loading ? "animate-spin" : ""}`} />
            刷新
          </button>
          <button
            onClick={() => setAutoRefresh(!autoRefresh)}
            className={`text-xs px-2.5 py-1.5 rounded-lg transition-colors ${
              autoRefresh ? "bg-[rgba(65,88,208,0.1)] text-[#4158d0] font-medium" : "bg-neutral-100 text-neutral-500"
            }`}
          >
            自动刷新{autoRefresh ? "开" : "关"}
          </button>
        </div>
      </div>

      {/* Stats bar */}
      <div className="grid grid-cols-3 gap-3">
        {tabs.map(t => (
          <button
            key={t.key}
            onClick={() => { setTab(t.key); setPage(1); setSearch(""); }}
            className={`dd-panel p-3 flex items-center gap-3 transition-all ${
              tab === t.key ? "ring-2 ring-[rgba(65,88,208,0.3)]" : "hover:shadow-md"
            }`}
          >
            <div className={`w-9 h-9 rounded-lg flex items-center justify-center ${t.cls}`}>
              <t.icon className="w-4.5 h-4.5" />
            </div>
            <div className="text-left">
              <p className="text-lg font-bold text-neutral-800">{t.count}</p>
              <p className="text-[11px] text-neutral-500">{t.label}</p>
            </div>
          </button>
        ))}
      </div>

      {loading ? (
        <div className="dd-panel p-10 text-center">
          <Loader2 className="w-6 h-6 animate-spin mx-auto mb-2 text-neutral-400" />
          <p className="text-sm text-neutral-400">加载监控数据...</p>
        </div>
      ) : (
        <>
          {/* Listed tab */}
          {tab === "listed" && (
            <div className="space-y-3">
              <div className="flex items-center gap-2">
                <div className="relative flex-1 max-w-xs">
                  <Search className="w-3.5 h-3.5 absolute left-2.5 top-1/2 -translate-y-1/2 text-neutral-400" />
                  <input
                    value={search}
                    onChange={e => { setSearch(e.target.value); setPage(1); }}
                    placeholder="搜索商品标题..."
                    className="w-full pl-7.5 pr-3 py-1.5 text-xs rounded-lg border border-neutral-200 focus:outline-none focus:border-[rgba(65,88,208,0.4)]"
                  />
                  {search && (
                    <button onClick={() => setSearch("")} className="absolute right-2 top-1/2 -translate-y-1/2">
                      <X className="w-3 h-3 text-neutral-400 hover:text-neutral-600" />
                    </button>
                  )}
                </div>
              </div>

              {listedProducts.length === 0 ? (
                <div className="dd-panel p-10 text-center space-y-2">
                  <Package className="w-10 h-10 text-neutral-300 mx-auto" />
                  <p className="text-sm text-neutral-500">{search ? "无匹配商品" : "还没有在售商品"}</p>
                  <p className="text-xs text-neutral-400">
                    {search ? "尝试其他关键词" : "完成上架后，系统每日自动拉取销量数据"}
                  </p>
                </div>
              ) : (
                <>
                  <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-2.5">
                    {listedProducts.map(p => (
                      <div key={p.id} className="dd-panel p-0 overflow-hidden hover:shadow-md transition-shadow">
                        <div className="aspect-square bg-neutral-100 relative">
                          {(p.oss_image_urls || p.main_images) ? (
                            <img
                              src={(p.oss_image_urls || p.main_images).split(";")[0]}
                              alt={p.title}
                              className="w-full h-full object-cover"
                              onError={(e) => { (e.target as HTMLImageElement).style.display = "none"; }}
                            />
                          ) : (
                            <div className="w-full h-full flex items-center justify-center">
                              <Package className="w-8 h-8 text-neutral-300" />
                            </div>
                          )}
                          <span className="absolute top-1.5 left-1.5 text-[10px] font-medium px-1.5 py-0.5 rounded bg-white/85 text-neutral-600">
                            {p.source}
                          </span>
                        </div>
                        <div className="p-2.5 space-y-1">
                          <p className="text-xs font-medium text-neutral-800 line-clamp-2 leading-snug" title={p.title}>
                            {p.title || "未命名"}
                          </p>
                          <div className="flex items-center justify-between text-[10px] text-neutral-400">
                            <span>{p.created_at?.slice(0, 10)}</span>
                            {p.price && <span className="font-semibold text-[#c850c0]">¥{(parseFloat(p.price) / 10).toFixed(2)}</span>}
                          </div>
                        </div>
                      </div>
                    ))}
                  </div>

                  {totalListed > PAGE_SIZE && (
                    <div className="flex items-center justify-center gap-2">
                      <button
                        onClick={() => setPage(p => Math.max(1, p - 1))}
                        disabled={page === 1}
                        className="dd-button-soft text-xs px-2 py-1 disabled:opacity-40"
                      >
                        <ChevronLeft className="w-3.5 h-3.5" />
                      </button>
                      <span className="text-xs text-neutral-500">
                        {page} / {Math.ceil(totalListed / PAGE_SIZE)}
                      </span>
                      <button
                        onClick={() => setPage(p => p + 1)}
                        disabled={page >= Math.ceil(totalListed / PAGE_SIZE)}
                        className="dd-button-soft text-xs px-2 py-1 disabled:opacity-40"
                      >
                        <ChevronRight className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  )}
                </>
              )}
            </div>
          )}

          {/* Hot tab */}
          {tab === "hot" && (
            hotProducts.length === 0 ? (
              <div className="dd-panel p-10 text-center space-y-2">
                <TrendingUp className="w-10 h-10 text-neutral-300 mx-auto" />
                <p className="text-sm text-neutral-500">暂无爆品</p>
                <p className="text-xs text-neutral-400">7日累计销量 ≥ 100 单时自动标记</p>
              </div>
            ) : (
              <div className="dd-panel overflow-hidden border-emerald-200">
                <div className="px-4 py-3 bg-emerald-50/50 border-b border-emerald-100">
                  <h3 className="text-sm font-semibold text-emerald-700 flex items-center gap-2">
                    <TrendingUp className="w-4 h-4" />爆品 · 7日累计 ≥ 100 单
                  </h3>
                </div>
                <div className="overflow-x-auto">
                  <table className="w-full text-sm">
                    <thead>
                      <tr className="border-b border-neutral-100 text-xs text-neutral-500">
                        <th className="px-4 py-2.5 text-left font-medium">商品</th>
                        <th className="px-4 py-2.5 text-right font-medium">7日销量</th>
                        <th className="px-4 py-2.5 text-left font-medium">分平台</th>
                      </tr>
                    </thead>
                    <tbody>
                      {hotProducts.map((h: any) => (
                        <tr key={h.product_id} className="border-b border-neutral-50 hover:bg-neutral-50/50">
                          <td className="px-4 py-2.5 text-xs font-medium max-w-[300px] truncate" title={h.title}>
                            {h.title}
                          </td>
                          <td className="px-4 py-2.5 text-right">
                            <span className="text-sm font-bold text-emerald-600">{h.total_7d}</span>
                          </td>
                          <td className="px-4 py-2.5 text-xs text-neutral-500">
                            {Object.entries(h.platforms || {}).map(([k, v]) => (
                              <span key={k} className="mr-2">{k}: {v as number}</span>
                            ))}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )
          )}

          {/* Delist tab */}
          {tab === "delist" && (
            delistCandidates.length === 0 ? (
              <div className="dd-panel p-10 text-center space-y-2">
                <AlertTriangle className="w-10 h-10 text-neutral-300 mx-auto" />
                <p className="text-sm text-neutral-500">暂无下架候选</p>
                <p className="text-xs text-neutral-400">上架超 7 天且累计销量 &lt; 100 单时出现</p>
              </div>
            ) : (
              <div className="dd-panel overflow-hidden border-red-200">
                <div className="px-4 py-3 bg-red-50/50 border-b border-red-100">
                  <h3 className="text-sm font-semibold text-red-600 flex items-center gap-2">
                    <AlertTriangle className="w-4 h-4" />下架候选 · 7日累计 &lt; 100 单
                  </h3>
                </div>
                <div className="overflow-x-auto">
                  <table className="w-full text-sm">
                    <thead>
                      <tr className="border-b border-neutral-100 text-xs text-neutral-500">
                        <th className="px-4 py-2.5 text-left font-medium">商品</th>
                        <th className="px-4 py-2.5 text-right font-medium">7日销量</th>
                        <th className="px-4 py-2.5 text-left font-medium">上架时间</th>
                        <th className="px-4 py-2.5 text-left font-medium">分平台</th>
                      </tr>
                    </thead>
                    <tbody>
                      {delistCandidates.map((d: any) => (
                        <tr key={d.product_id} className="border-b border-neutral-50 hover:bg-neutral-50/50">
                          <td className="px-4 py-2.5 text-xs font-medium max-w-[250px] truncate" title={d.title}>
                            {d.title}
                          </td>
                          <td className="px-4 py-2.5 text-right">
                            <span className="text-sm font-bold text-red-500">{d.total_7d}</span>
                          </td>
                          <td className="px-4 py-2.5 text-xs text-neutral-500">
                            {d.listed_at?.slice(0, 10) || "-"}
                          </td>
                          <td className="px-4 py-2.5 text-xs text-neutral-500">
                            {Object.entries(d.platforms || {}).map(([k, v]) => (
                              <span key={k} className="mr-2">{k}: {v as number}</span>
                            ))}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )
          )}
        </>
      )}
    </div>
  );
}
