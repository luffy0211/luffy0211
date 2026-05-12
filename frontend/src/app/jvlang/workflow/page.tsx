"use client";

import { useCallback, useEffect, useState } from "react";
import {
  Sparkles, CheckCircle2, ShoppingCart, BarChart3,
  Loader2, AlertCircle, ChevronRight, Play, Send, ArrowRight,
  Eye, Store, Package, TrendingUp, AlertTriangle, X,
} from "lucide-react";
import { toast } from "sonner";
import {
  createSelectionTask, getSelectionTasks, getSelectionTaskProducts,
  createUploadTask, getShopAccounts, getProducts, getTasks,
  getHotProducts, getDelistCandidates,
  type Product, type ShopAccount, type Task,
} from "@/lib/jvlang-api";

const STEPS = [
  { key: "selection", label: "选品", icon: Sparkles, desc: "3e3e 自动采集" },
  { key: "review", label: "审核", icon: Eye, desc: "人工筛选商品" },
  { key: "upload", label: "上架", icon: Send, desc: "一键上架抖店" },
  { key: "monitor", label: "监控", icon: BarChart3, desc: "销量与判定" },
];

export default function WorkflowPage() {
  const [step, setStep] = useState(0);

  return (
    <div className="h-full overflow-y-auto">
      <div className="max-w-5xl mx-auto px-5 py-6 space-y-6">
        {/* Header */}
        <div className="flex items-center gap-3">
          <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-[#4158d0] to-[#c850c0] flex items-center justify-center">
            <Sparkles className="w-4 h-4 text-white" />
          </div>
          <div>
            <h1 className="text-lg font-bold text-neutral-800">运营流水线</h1>
            <p className="text-xs text-neutral-500">选品 → 审核 → 上架 → 监控，一站式完成</p>
          </div>
        </div>

        {/* Step indicator */}
        <div className="flex items-center gap-0">
          {STEPS.map((s, i) => (
            <div key={s.key} className="flex items-center gap-0 flex-1">
              <button
                onClick={() => setStep(i)}
                className={`flex items-center gap-2 px-4 py-2.5 rounded-xl text-sm font-semibold transition-all flex-1 justify-center ${
                  i === step
                    ? "bg-gradient-to-r from-[#4158d0] to-[#c850c0] text-white shadow-lg shadow-[rgba(65,88,208,0.25)]"
                    : i < step
                    ? "bg-[rgba(65,88,208,0.08)] text-[#4158d0] hover:bg-[rgba(65,88,208,0.14)]"
                    : "bg-neutral-100 text-neutral-400"
                }`}
              >
                <s.icon className="w-4 h-4" />
                <span className="hidden sm:inline">{s.label}</span>
              </button>
              {i < STEPS.length - 1 && (
                <ChevronRight className={`w-4 h-4 shrink-0 ${i < step ? "text-[#4158d0]" : "text-neutral-300"}`} />
              )}
            </div>
          ))}
        </div>

        {/* Step content */}
        {step === 0 && <StepSelection onDone={() => setStep(1)} />}
        {step === 1 && <StepReview onDone={() => setStep(2)} />}
        {step === 2 && <StepUpload onDone={() => setStep(3)} />}
        {step === 3 && <StepMonitor />}
      </div>
    </div>
  );
}

/* ══════════════════════════════════════════════════════════
   Step 1 — 选品
   ══════════════════════════════════════════════════════════ */
function StepSelection({ onDone }: { onDone: () => void }) {
  const [tasks, setTasks] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [creating, setCreating] = useState(false);

  const load = useCallback(() => {
    getSelectionTasks({ page_size: 5 })
      .then(r => {
        setTasks(r.data.items);
        const latest = r.data.items[0];
        if (latest && latest.status === "done" && latest.result_json) {
          try {
            const result = JSON.parse(latest.result_json);
            if (result.total > 0) toast.success(`最近任务完成: ${result.total} 件商品`);
          } catch { /* */ }
        }
      })
      .catch(() => toast.error("加载选品任务失败"))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => { load(); }, [load]);

  useEffect(() => {
    const hasActive = tasks.some(t => t.status === "pending" || t.status === "running");
    if (!hasActive) return;
    const timer = setInterval(load, 3000);
    return () => clearInterval(timer);
  }, [tasks, load]);

  const handleCreate = async () => {
    setCreating(true);
    try {
      await createSelectionTask();
      toast.success("3e3e 选品任务已创建，正在后台采集...");
      load();
    } catch (e: any) {
      toast.error(e.message || "创建失败");
    } finally {
      setCreating(false);
    }
  };

  const statusBadge = (s: string) => {
    const map: Record<string, { label: string; cls: string }> = {
      pending: { label: "等待中", cls: "bg-amber-100 text-amber-700" },
      running: { label: "采集中", cls: "bg-blue-100 text-blue-700" },
      done: { label: "已完成", cls: "bg-emerald-100 text-emerald-700" },
      failed: { label: "失败", cls: "bg-red-100 text-red-700" },
    };
    const b = map[s] || { label: s, cls: "bg-neutral-100 text-neutral-600" };
    return <span className={`text-[11px] font-semibold px-2 py-0.5 rounded-full ${b.cls}`}>{b.label}</span>;
  };

  const latestDone = tasks.find(t => t.status === "done");
  const hasActive = tasks.some(t => t.status === "pending" || t.status === "running");

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-base font-bold text-neutral-800 flex items-center gap-2">
            <Sparkles className="w-5 h-5 text-[#4158d0]" />
            第一步：3e3e 选品
          </h2>
          <p className="text-xs text-neutral-500 mt-0.5">从 3e3e 平台自动采集女童童装商品（90-140cm）</p>
        </div>
        <div className="flex items-center gap-2">
          {latestDone && (
            <button onClick={onDone} className="dd-button text-xs gap-1.5">
              去审核 <ArrowRight className="w-3.5 h-3.5" />
            </button>
          )}
          <button onClick={handleCreate} disabled={creating || hasActive} className="dd-button text-xs gap-1.5">
            {creating ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Play className="w-3.5 h-3.5" />}
            {creating ? "创建中..." : hasActive ? "任务进行中" : "新建 3e3e 选品"}
          </button>
        </div>
      </div>

      {loading ? (
        <div className="dd-panel p-8 text-center text-sm text-neutral-400">
          <Loader2 className="w-5 h-5 animate-spin mx-auto mb-2" />加载中...
        </div>
      ) : tasks.length === 0 ? (
        <div className="dd-panel p-10 text-center space-y-3">
          <Sparkles className="w-10 h-10 text-neutral-300 mx-auto" />
          <p className="text-sm text-neutral-500">还没有选品任务</p>
          <p className="text-xs text-neutral-400">点击上方按钮，系统将自动从 3e3e 采集商品</p>
        </div>
      ) : (
        <div className="dd-panel overflow-hidden">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-neutral-100 text-xs text-neutral-500">
                <th className="px-4 py-2.5 text-left font-medium">任务</th>
                <th className="px-4 py-2.5 text-left font-medium">状态</th>
                <th className="px-4 py-2.5 text-left font-medium">进度</th>
                <th className="px-4 py-2.5 text-left font-medium">结果</th>
                <th className="px-4 py-2.5 text-left font-medium">时间</th>
              </tr>
            </thead>
            <tbody>
              {tasks.map(t => {
                let total = 0;
                try { total = JSON.parse(t.result_json || "{}").total || 0; } catch { /* */ }
                return (
                  <tr key={t.id} className="border-b border-neutral-50 hover:bg-neutral-50/50">
                    <td className="px-4 py-3 font-medium text-xs">#{t.id} 3e3e 选品</td>
                    <td className="px-4 py-3">{statusBadge(t.status)}</td>
                    <td className="px-4 py-3">
                      {t.progress_pct > 0 ? (
                        <div className="flex items-center gap-2">
                          <div className="w-16 h-1.5 bg-neutral-200 rounded-full overflow-hidden">
                            <div className="h-full rounded-full bg-[#4158d0] transition-all" style={{ width: `${t.progress_pct}%` }} />
                          </div>
                          <span className="text-xs text-neutral-500">{t.progress_pct}%</span>
                        </div>
                      ) : <span className="text-xs text-neutral-400">-</span>}
                    </td>
                    <td className="px-4 py-3 text-xs">
                      {t.status === "done" ? (
                        <span className="text-emerald-600 font-semibold">{total} 件商品</span>
                      ) : t.status === "failed" ? (
                        <span className="text-red-500 text-xs max-w-[200px] truncate block" title={t.error_msg}>{t.error_msg || "未知错误"}</span>
                      ) : <span className="text-neutral-400">-</span>}
                    </td>
                    <td className="px-4 py-3 text-xs text-neutral-500">{t.created_at?.slice(0, 16) || "-"}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      {hasActive && (
        <div className="dd-panel p-4 flex items-center gap-3 text-sm text-blue-700 bg-blue-50/50 border border-blue-100">
          <Loader2 className="w-4 h-4 animate-spin shrink-0" />
          正在从 3e3e 采集商品数据，请稍候... 完成后自动显示结果。
        </div>
      )}
    </div>
  );
}

/* ══════════════════════════════════════════════════════════
   Step 2 — 审核
   ══════════════════════════════════════════════════════════ */
function ProductDetailModal({ product, onClose }: { product: Product; onClose: () => void }) {
  const fields = [
    { label: "身高", value: (product as any).height },
    { label: "性别", value: (product as any).gender },
    { label: "颜色", value: (product as any).color },
    { label: "季节", value: (product as any).season },
    { label: "材质", value: (product as any).material },
    { label: "面料", value: (product as any).fabric },
    { label: "安全类别", value: (product as any).safety_level },
    { label: "风格", value: (product as any).style },
    { label: "来源", value: (product as any).source },
    { label: "采集价", value: product.price ? `¥${product.price}` : undefined },
  ].filter(f => f.value);

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4" onClick={onClose}>
      <div className="absolute inset-0 bg-black/40" />
      <div
        className="relative bg-white rounded-2xl shadow-2xl w-full max-w-sm overflow-hidden"
        onClick={e => e.stopPropagation()}
      >
        <div className="aspect-[4/3] bg-neutral-100 relative">
          {(product.oss_image_urls || product.main_images) ? (
            <img
              src={(product.oss_image_urls || product.main_images).split(";")[0]}
              alt={product.title}
              className="w-full h-full object-cover"
              onError={(e) => { (e.target as HTMLImageElement).style.display = "none"; }}
            />
          ) : (
            <div className="w-full h-full flex flex-col items-center justify-center gap-1 bg-neutral-100">
              <Package className="w-10 h-10 text-neutral-300" />
              <span className="text-[10px] text-neutral-400">暂无图片</span>
            </div>
          )}
          <button
            onClick={onClose}
            className="absolute top-2 right-2 w-7 h-7 rounded-full bg-black/40 hover:bg-black/60 flex items-center justify-center transition-colors"
          >
            <X className="w-4 h-4 text-white" />
          </button>
        </div>
        <div className="p-4 space-y-3">
          <p className="text-sm font-semibold text-neutral-800 leading-snug">{product.title || "未命名"}</p>
          {fields.length > 0 ? (
            <div className="grid grid-cols-2 gap-x-4 gap-y-1.5">
              {fields.map(f => (
                <div key={f.label} className="flex items-start gap-1.5">
                  <span className="text-[11px] text-neutral-400 shrink-0 pt-px">{f.label}</span>
                  <span className="text-[11px] font-medium text-neutral-700 break-all">{f.value}</span>
                </div>
              ))}
            </div>
          ) : (
            <p className="text-xs text-neutral-400">暂无详细属性（采集时未获取到）</p>
          )}
          {(product as any).url && (
            <a
              href={(product as any).url}
              target="_blank"
              rel="noopener noreferrer"
              className="block text-[11px] text-[#4158d0] hover:underline truncate"
            >
              查看原始链接 →
            </a>
          )}
        </div>
      </div>
    </div>
  );
}

function StepReview({ onDone }: { onDone: () => void }) {
  const [products, setProducts] = useState<Product[]>([]);
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [loading, setLoading] = useState(true);
  const [taskId, setTaskId] = useState<number | null>(null);
  const [detailProduct, setDetailProduct] = useState<Product | null>(null);

  useEffect(() => {
    getSelectionTasks({ page_size: 10 })
      .then(async r => {
        const done = r.data.items.find((t: any) => t.status === "done");
        if (!done) { setLoading(false); return; }
        setTaskId(done.id);
        try {
          const { data } = await getSelectionTaskProducts(done.id);
          setProducts(data || []);
        } catch {
          try {
            const { data } = await getProducts({ page_size: 50, source: "3e3e" });
            setProducts(data.items || []);
          } catch { /* */ }
        }
        setLoading(false);
      })
      .catch(() => {
        getProducts({ page_size: 50 })
          .then(r => setProducts(r.data.items || []))
          .finally(() => setLoading(false));
      });
  }, []);

  const toggle = (id: number) => {
    setSelected(prev => { const n = new Set(prev); n.has(id) ? n.delete(id) : n.add(id); return n; });
  };
  const toggleAll = () => {
    if (selected.size === products.length) setSelected(new Set());
    else setSelected(new Set(products.map(p => p.id)));
  };

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-base font-bold text-neutral-800 flex items-center gap-2">
            <Eye className="w-5 h-5 text-[#c850c0]" />
            第二步：人工审核
          </h2>
          <p className="text-xs text-neutral-500 mt-0.5">
            {taskId ? `选品任务 #${taskId} 的结果，勾选要上架的商品` : "勾选要上架的商品"}
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button onClick={toggleAll} className="dd-button-soft text-xs">
            {selected.size === products.length && products.length > 0 ? "取消全选" : "全选"}
          </button>
          <button
            onClick={() => {
              if (selected.size === 0) { toast.error("请至少选择一件商品"); return; }
              sessionStorage.setItem("workflow_selected", JSON.stringify([...selected]));
              toast.success(`已选择 ${selected.size} 件商品`);
              onDone();
            }}
            disabled={selected.size === 0}
            className="dd-button text-xs gap-1.5"
          >
            确认选品 <ArrowRight className="w-3.5 h-3.5" />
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
          <p className="text-sm text-neutral-500">还没有选品结果</p>
          <p className="text-xs text-neutral-400">请先在「选品」步骤创建并完成一个选品任务</p>
        </div>
      ) : (
        <>
          {selected.size > 0 && (
            <div className="dd-panel p-3 flex items-center gap-3 text-sm bg-[rgba(65,88,208,0.04)] border-[rgba(65,88,208,0.2)]">
              <CheckCircle2 className="w-4 h-4 text-[#4158d0]" />
              <span className="font-semibold text-[#4158d0]">已选择 {selected.size} / {products.length} 件</span>
            </div>
          )}

          <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-3">
            {products.map(p => (
              <div
                key={p.id}
                className={`dd-panel p-0 overflow-hidden text-left transition-all relative ${
                  selected.has(p.id)
                    ? "ring-2 ring-[#4158d0] shadow-lg shadow-[rgba(65,88,208,0.15)]"
                    : "hover:shadow-md"
                }`}
              >
                <button
                  onClick={() => toggle(p.id)}
                  className="w-full text-left"
                >
                  <div className="aspect-square bg-neutral-100 relative">
                    {(p.oss_image_urls || p.main_images) ? (
                      <img
                        src={(p.oss_image_urls || p.main_images).split(";")[0]}
                        alt={p.title}
                        className="w-full h-full object-cover"
                        onError={(e) => { (e.target as HTMLImageElement).style.display = "none"; }}
                      />
                    ) : (
                      <div className="w-full h-full flex flex-col items-center justify-center gap-1">
                        <Package className="w-8 h-8 text-neutral-300" />
                        <span className="text-[10px] text-neutral-400">暂无图片</span>
                      </div>
                    )}
                    <div className={`absolute top-2 right-2 w-5 h-5 rounded-full border-2 flex items-center justify-center transition-all ${
                      selected.has(p.id) ? "bg-[#4158d0] border-[#4158d0]" : "bg-white/80 border-neutral-300"
                    }`}>
                      {selected.has(p.id) && <CheckCircle2 className="w-3.5 h-3.5 text-white" />}
                    </div>
                    {p.status && p.status !== "crawled" && (
                      <span className="absolute top-2 left-2 text-[10px] font-semibold px-1.5 py-0.5 rounded bg-white/80 text-neutral-600">
                        {p.status}
                      </span>
                    )}
                  </div>
                  <div className="p-2.5 pb-1.5 space-y-1">
                    <p className="text-xs font-medium text-neutral-800 line-clamp-2 leading-snug">{p.title || "未命名"}</p>
                    <div className="flex items-center gap-2 text-[11px] text-neutral-500">
                      {p.price && <span className="font-semibold text-[#c850c0]">¥{p.price}</span>}
                      {(p as any).height && <span className="text-neutral-400">{(p as any).height.split(";")[0]}</span>}
                    </div>
                  </div>
                </button>
                <div className="px-2.5 pb-2 flex justify-end">
                  <button
                    onClick={() => setDetailProduct(p)}
                    className="text-[10px] text-neutral-400 hover:text-[#4158d0] flex items-center gap-0.5 transition-colors"
                  >
                    <Eye className="w-3 h-3" />
                    详情
                  </button>
                </div>
              </div>
            ))}
          </div>

          {detailProduct && (
            <ProductDetailModal product={detailProduct} onClose={() => setDetailProduct(null)} />
          )}
        </>
      )}
    </div>
  );
}

/* ══════════════════════════════════════════════════════════
   Step 3 — 上架
   ══════════════════════════════════════════════════════════ */
function StepUpload({ onDone }: { onDone: () => void }) {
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
        if (doudianShops.length > 0) setSelectedShops(new Set(doudianShops.map(s => s.id)));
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
      const { data } = await createUploadTask({
        product_ids: selectedIds,
        platforms: ["doudian"],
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
                    <p className="text-[10px] text-neutral-400">{p.price ? `¥${p.price}` : ""} {p.source}</p>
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

/* ══════════════════════════════════════════════════════════
   Step 4 — 监控
   ══════════════════════════════════════════════════════════ */
function StepMonitor() {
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
