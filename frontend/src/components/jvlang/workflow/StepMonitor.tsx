"use client";

import { useCallback, useEffect, useState } from "react";
import { BarChart3, TrendingUp, AlertTriangle, Loader2, ShoppingCart, Package } from "lucide-react";
import { getHotProducts, getDelistCandidates, getProducts, type Product } from "@/lib/jvlang-api";

export default function StepMonitor() {
  const [hotProducts, setHotProducts] = useState<any[]>([]);
  const [delistCandidates, setDelistCandidates] = useState<any[]>([]);
  const [listedProducts, setListedProducts] = useState<Product[]>([]);
  const [loading, setLoading] = useState(true);

  const load = useCallback(() => {
    setLoading(true);
    Promise.all([
      getHotProducts().then(r => setHotProducts(r.data || [])).catch(() => {}),
      getDelistCandidates().then(r => setDelistCandidates(r.data || [])).catch(() => {}),
      getProducts({ page_size: 50, status: "listed" })
        .then(r => setListedProducts(r.data.items || []))
        .catch(() => {}),
    ]).finally(() => setLoading(false));
  }, []);

  useEffect(() => { load(); }, [load]);

  return (
    <div className="space-y-4">
      <div>
        <h2 className="text-base font-bold text-neutral-800 flex items-center gap-2">
          <BarChart3 className="w-5 h-5 text-[#4158d0]" />
          第四步：监控
        </h2>
        <p className="text-xs text-neutral-500 mt-0.5">查看已上架商品的销量数据和判定结果</p>
      </div>

      {loading ? (
        <div className="dd-panel p-8 text-center text-sm text-neutral-400">
          <Loader2 className="w-5 h-5 animate-spin mx-auto mb-2" />加载监控数据...
        </div>
      ) : (
        <>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div className="dd-panel p-4 flex items-center gap-3">
              <div className="w-10 h-10 rounded-xl bg-blue-100 flex items-center justify-center">
                <Package className="w-5 h-5 text-blue-600" />
              </div>
              <div>
                <p className="text-2xl font-bold text-neutral-800">{listedProducts.length}</p>
                <p className="text-xs text-neutral-500">在售商品</p>
              </div>
            </div>
            <div className="dd-panel p-4 flex items-center gap-3">
              <div className="w-10 h-10 rounded-xl bg-emerald-100 flex items-center justify-center">
                <TrendingUp className="w-5 h-5 text-emerald-600" />
              </div>
              <div>
                <p className="text-2xl font-bold text-emerald-600">{hotProducts.length}</p>
                <p className="text-xs text-neutral-500">爆品 (7日≥100单)</p>
              </div>
            </div>
            <div className="dd-panel p-4 flex items-center gap-3">
              <div className="w-10 h-10 rounded-xl bg-red-100 flex items-center justify-center">
                <AlertTriangle className="w-5 h-5 text-red-500" />
              </div>
              <div>
                <p className="text-2xl font-bold text-red-500">{delistCandidates.length}</p>
                <p className="text-xs text-neutral-500">下架候选 (7日&lt;100单)</p>
              </div>
            </div>
          </div>

          {hotProducts.length > 0 && (
            <div className="dd-panel overflow-hidden border-emerald-200">
              <div className="px-4 py-3 bg-emerald-50/50 border-b border-emerald-100">
                <h3 className="text-sm font-semibold text-emerald-700 flex items-center gap-2">
                  <TrendingUp className="w-4 h-4" />爆品 (已达阈值，需追加内容+通知工厂)
                </h3>
              </div>
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-neutral-100 text-xs text-neutral-500">
                    <th className="px-4 py-2 text-left font-medium">商品</th>
                    <th className="px-4 py-2 text-right font-medium">7日销量</th>
                    <th className="px-4 py-2 text-left font-medium">分平台</th>
                  </tr>
                </thead>
                <tbody>
                  {hotProducts.map((h: any) => (
                    <tr key={h.product_id} className="border-b border-neutral-50">
                      <td className="px-4 py-2.5 text-xs font-medium">{h.title}</td>
                      <td className="px-4 py-2.5 text-right">
                        <span className="text-sm font-bold text-emerald-600">{h.total_7d}</span>
                      </td>
                      <td className="px-4 py-2.5 text-xs text-neutral-500">
                        {Object.entries(h.platforms || {}).map(([k, v]) => `${k}: ${v}`).join(" / ")}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {delistCandidates.length > 0 && (
            <div className="dd-panel overflow-hidden border-red-200">
              <div className="px-4 py-3 bg-red-50/50 border-b border-red-100">
                <h3 className="text-sm font-semibold text-red-600 flex items-center gap-2">
                  <AlertTriangle className="w-4 h-4" />下架候选 (7日未达100单，建议下架)
                </h3>
              </div>
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-neutral-100 text-xs text-neutral-500">
                    <th className="px-4 py-2 text-left font-medium">商品</th>
                    <th className="px-4 py-2 text-right font-medium">7日销量</th>
                    <th className="px-4 py-2 text-left font-medium">上架时间</th>
                    <th className="px-4 py-2 text-left font-medium">分平台</th>
                  </tr>
                </thead>
                <tbody>
                  {delistCandidates.map((d: any) => (
                    <tr key={d.product_id} className="border-b border-neutral-50">
                      <td className="px-4 py-2.5 text-xs font-medium">{d.title}</td>
                      <td className="px-4 py-2.5 text-right">
                        <span className="text-sm font-bold text-red-500">{d.total_7d}</span>
                      </td>
                      <td className="px-4 py-2.5 text-xs text-neutral-500">{d.listed_at?.slice(0, 10) || "-"}</td>
                      <td className="px-4 py-2.5 text-xs text-neutral-500">
                        {Object.entries(d.platforms || {}).map(([k, v]) => `${k}: ${v}`).join(" / ")}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {listedProducts.length > 0 && (
            <div className="dd-panel overflow-hidden">
              <div className="px-4 py-3 border-b border-neutral-100">
                <h3 className="text-sm font-semibold text-neutral-700 flex items-center gap-2">
                  <ShoppingCart className="w-4 h-4" />所有在售商品 ({listedProducts.length})
                </h3>
              </div>
              <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-2 p-3">
                {listedProducts.map(p => (
                  <div key={p.id} className="flex items-center gap-2 p-2 rounded-lg bg-neutral-50 text-xs">
                    <div className="w-8 h-8 rounded bg-neutral-200 shrink-0 overflow-hidden">
                      {(p.oss_image_urls || p.main_images) ? (
                        <img src={(p.oss_image_urls || p.main_images).split(";")[0]} alt="" className="w-full h-full object-cover"
                          onError={(e) => { (e.target as HTMLImageElement).style.display = "none"; }} />
                      ) : null}
                    </div>
                    <div className="min-w-0 flex-1">
                      <p className="truncate font-medium text-neutral-700">{p.title || "未命名"}</p>
                      <p className="text-[10px] text-neutral-400">{p.status} {p.created_at?.slice(0, 10)}</p>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {hotProducts.length === 0 && delistCandidates.length === 0 && listedProducts.length === 0 && (
            <div className="dd-panel p-10 text-center space-y-3">
              <BarChart3 className="w-10 h-10 text-neutral-300 mx-auto" />
              <p className="text-sm text-neutral-500">还没有在售商品</p>
              <p className="text-xs text-neutral-400">完成上架后，系统会每日自动拉取销量数据</p>
            </div>
          )}
        </>
      )}
    </div>
  );
}
