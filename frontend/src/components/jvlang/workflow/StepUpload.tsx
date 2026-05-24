"use client";

import { useEffect, useState } from "react";
import { Send, Loader2, ArrowRight, Package, Store, AlertCircle, CheckCircle2, AlertTriangle, X } from "lucide-react";
import { toast } from "sonner";
import { getProducts, getShopAccounts, createUploadTask, getTasks, type Product, type ShopAccount, type Task } from "@/lib/jvlang-api";

export default function StepUpload({ onDone }: { onDone: () => void }) {
  const [selectedIds, setSelectedIds] = useState<number[]>([]);
  const [products, setProducts] = useState<Product[]>([]);
  const [shops, setShops] = useState<ShopAccount[]>([]);
  const [selectedShops, setSelectedShops] = useState<Set<number>>(new Set());
  const [uploading, setUploading] = useState(false);
  const [uploadTask, setUploadTask] = useState<Task | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const raw = sessionStorage.getItem("workflow_selected");
    const ids: number[] = raw ? JSON.parse(raw) : [];
    setSelectedIds(ids);

    if (ids.length > 0) {
      getProducts({ page_size: ids.length > 100 ? ids.length : 100 })
        .then(r => {
          setProducts(r.data.items.filter(p => ids.includes(p.id)));
        })
        .catch(() => {})
        .finally(() => setLoading(false));
    } else {
      setLoading(false);
    }

    getShopAccounts("doudian")
      .then(r => {
        const doudianShops = r.data || [];
        setShops(doudianShops);
        if (doudianShops.length > 0) setSelectedShops(new Set([doudianShops[0].id]));
      })
      .catch(() => {});
  }, []);

  useEffect(() => {
    if (!uploadTask || (uploadTask.status !== "pending" && uploadTask.status !== "running")) return;
    const timer = setInterval(() => {
      getTasks({ page_size: 5, type: "upload" })
        .then(r => {
          const t = r.data.items?.find((item: Task) => item.id === uploadTask.id);
          if (t) setUploadTask(t);
        })
        .catch(() => {});
    }, 3000);
    return () => clearInterval(timer);
  }, [uploadTask]);

  const handleUpload = async () => {
    if (selectedIds.length === 0) { toast.error("没有可上架的商品"); return; }
    if (selectedShops.size === 0) { toast.error("请至少选择一个抖店账号"); return; }
    setUploading(true);
    try {
      const shopId = selectedShops.size === 1 ? [...selectedShops][0] : undefined;
      const { data } = await createUploadTask({
        product_ids: selectedIds,
        platforms: ["doudian"],
        account_id: shopId,
      });
      setUploadTask(data);
      toast.success(`上架任务已创建 #${data.id}`);
    } catch (e: any) {
      toast.error(e.message || "创建失败");
    } finally {
      setUploading(false);
    }
  };

  const toggleShop = (id: number) => {
    setSelectedShops(prev => { const n = new Set(prev); n.has(id) ? n.delete(id) : n.add(id); return n; });
  };

  const removeProduct = (id: number) => {
    setProducts(prev => prev.filter(p => p.id !== id));
    setSelectedIds(prev => {
      const next = prev.filter(pid => pid !== id);
      sessionStorage.setItem("workflow_selected", JSON.stringify(next));
      return next;
    });
  };

  const statusBadge = (s: string) => {
    const map: Record<string, { label: string; cls: string }> = {
      pending: { label: "等待中", cls: "bg-amber-100 text-amber-700" },
      running: { label: "上架中", cls: "bg-blue-100 text-blue-700" },
      done: { label: "已完成", cls: "bg-emerald-100 text-emerald-700" },
      failed: { label: "失败", cls: "bg-red-100 text-red-700" },
    };
    const b = map[s] || { label: s, cls: "bg-neutral-100 text-neutral-600" };
    return <span className={`text-[11px] font-semibold px-2 py-0.5 rounded-full ${b.cls}`}>{b.label}</span>;
  };

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-base font-bold text-neutral-800 flex items-center gap-2">
            <Send className="w-5 h-5 text-[#4158d0]" />
            第三步：上架到抖店
          </h2>
          <p className="text-xs text-neutral-500 mt-0.5">将审核通过的商品一键上架到抖店</p>
        </div>
        <div className="flex items-center gap-2">
          {uploadTask?.status === "done" && (
            <button onClick={onDone} className="dd-button text-xs gap-1.5">
              去监控 <ArrowRight className="w-3.5 h-3.5" />
            </button>
          )}
          <button
            onClick={handleUpload}
            disabled={uploading || uploadTask?.status === "running" || uploadTask?.status === "pending"}
            className="dd-button text-xs gap-1.5"
          >
            {uploading ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Send className="w-3.5 h-3.5" />}
            {uploading ? "创建中..." : "一键上架到抖店"}
          </button>
        </div>
      </div>

      {loading ? (
        <div className="dd-panel p-8 text-center text-sm text-neutral-400">
          <Loader2 className="w-5 h-5 animate-spin mx-auto mb-2" />加载商品...
        </div>
      ) : products.length === 0 ? (
        <div className="dd-panel p-10 text-center space-y-3">
          <Package className="w-10 h-10 text-neutral-300 mx-auto" />
          <p className="text-sm text-neutral-500">还没有选择商品</p>
          <p className="text-xs text-neutral-400">请先在「审核」步骤勾选要上架的商品，确认后再进入此步骤</p>
          <p className="text-xs text-neutral-400">点击上方「审核」标签返回</p>
        </div>
      ) : (
        <>
          <div className="dd-panel p-4">
            <h3 className="text-sm font-semibold text-neutral-700 mb-3 flex items-center gap-2">
              <Store className="w-4 h-4" />
              选择抖店账号
              {shops.length === 0 && (
                <span className="text-xs font-normal text-amber-600">
                  <AlertTriangle className="w-3 h-3 inline mr-0.5" />
                  暂无抖店账号，请先在「账号管理」中添加
                </span>
              )}
            </h3>
            {shops.length > 0 ? (
              <div className="flex flex-wrap gap-2">
                {shops.map(s => (
                  <button
                    key={s.id}
                    onClick={() => toggleShop(s.id)}
                    className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium transition-all ${
                      selectedShops.has(s.id)
                        ? "bg-[rgba(65,88,208,0.12)] text-[#4158d0] ring-1 ring-[rgba(65,88,208,0.3)]"
                        : "bg-neutral-100 text-neutral-500 hover:bg-neutral-200"
                    }`}
                  >
                    <Store className="w-3 h-3" />
                    {s.account_name}
                  </button>
                ))}
              </div>
            ) : (
              <p className="text-xs text-neutral-400">需要先在抖店平台登录，系统会自动创建账号记录。</p>
            )}
          </div>

          <div className="dd-panel p-4">
            <h3 className="text-sm font-semibold text-neutral-700 mb-3 flex items-center gap-2">
              <Package className="w-4 h-4" />
              待上架商品 ({products.length} 件)
            </h3>
            <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-2">
              {products.map(p => (
                <div key={p.id} className="flex items-center gap-2 p-2 rounded-lg bg-neutral-50 text-xs group relative">
                  <div className="w-8 h-8 rounded bg-neutral-200 shrink-0 overflow-hidden flex items-center justify-center">
                    {(p.oss_image_urls || p.main_images) ? (
                      <img src={(p.oss_image_urls || p.main_images).split(";")[0]} alt="" className="w-full h-full object-cover"
                        onError={(e) => { (e.target as HTMLImageElement).style.display = "none"; }} />
                    ) : (
                      <Package className="w-4 h-4 text-neutral-400" />
                    )}
                  </div>
                  <div className="min-w-0 flex-1 pr-5">
                    <p className="truncate font-medium text-neutral-700">{p.title || "未命名"}</p>
                    <p className="text-[10px] text-neutral-400">{p.price ? `¥${(parseFloat(p.price) / 10).toFixed(2)}` : ""} {p.source}</p>
                  </div>
                  <button
                    onClick={() => removeProduct(p.id)}
                    className="absolute top-1 right-1 w-4 h-4 rounded-full bg-white/80 hover:bg-red-50 flex items-center justify-center opacity-0 group-hover:opacity-100 transition-opacity"
                    title="移出上架列表"
                  >
                    <X className="w-3 h-3 text-neutral-400 hover:text-red-500" />
                  </button>
                </div>
              ))}
            </div>
          </div>

          {uploadTask && (
            <div className={`dd-panel p-4 ${
              uploadTask.status === "done" ? "bg-emerald-50/50 border-emerald-200" :
              uploadTask.status === "failed" ? "bg-red-50/50 border-red-200" :
              "bg-blue-50/50 border-blue-200"
            }`}>
              <div className="flex items-center gap-3">
                {uploadTask.status === "running" || uploadTask.status === "pending" ? (
                  <Loader2 className="w-4 h-4 animate-spin text-blue-600" />
                ) : uploadTask.status === "done" ? (
                  <CheckCircle2 className="w-4 h-4 text-emerald-600" />
                ) : (
                  <AlertCircle className="w-4 h-4 text-red-500" />
                )}
                <div>
                  <p className="text-sm font-semibold">
                    上架任务 #{uploadTask.id} — {statusBadge(uploadTask.status)}
                  </p>
                  <p className="text-xs text-neutral-500 mt-0.5">
                    {uploadTask.status === "done"
                      ? "上架完成！商品已发布到抖店，进入下一步查看监控。"
                      : uploadTask.status === "failed"
                      ? `失败: ${uploadTask.result_json || "未知错误"}`
                      : "正在通过本地 Agent 上架商品到抖店..."}
                  </p>
                </div>
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
}

function getImageDirForUpload(product: any): string | null {
  try {
    const aiImages: (string | null)[] = JSON.parse(product.ai_images || "[]");
    const valid = aiImages.filter(Boolean);
    if (valid.length > 0 && valid.length === aiImages.length) {
      const firstPath = valid[0] as string;
      return firstPath.substring(0, firstPath.lastIndexOf("\\"));
    }
  } catch {}
  const main = (product.main_images || "").split(";").filter(Boolean);
  if (main.length > 0) {
    return main[0].substring(0, main[0].lastIndexOf("\\"));
  }
  return null;
}
