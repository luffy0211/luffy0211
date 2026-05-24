"use client";

import { useEffect, useState } from "react";
import { Eye, CheckCircle2, Loader2, Package, ArrowRight, X, Sparkles } from "lucide-react";
import { toast } from "sonner";
import { getSelectionTasks, getSelectionTaskProducts, getProducts, startAIProcess, getAIProcessProgress, cancelAIProcess, type Product } from "@/lib/jvlang-api";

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
    { label: "采集价", value: product.price ? `¥${(parseFloat(product.price) / 10).toFixed(2)}` : undefined },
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

export default function StepReview({ onDone }: { onDone: () => void }) {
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

  const [aiModal, setAiModal] = useState(false);
  const [aiScene, setAiScene] = useState<string>("outdoor");
  const [aiPreview, setAiPreview] = useState(true);
  const [aiForce, setAiForce] = useState(false);
  const [aiTaskId, setAiTaskId] = useState<number | null>(null);
  const [aiProgress, setAiProgress] = useState<{
    total_products: number; completed_products: number;
    total_images: number; current_product_title?: string;
  } | null>(null);
  const [aiRunning, setAiRunning] = useState(false);

  const toggle = (id: number) => {
    setSelected(prev => { const n = new Set(prev); n.has(id) ? n.delete(id) : n.add(id); return n; });
  };
  const toggleAll = () => {
    if (selected.size === products.length) setSelected(new Set());
    else setSelected(new Set(products.map(p => p.id)));
  };

  const handleAIProcess = () => {
    if (selected.size === 0) { toast.error("请先勾选商品"); return; }
    setAiModal(true);
  };

  const confirmAIProcess = async () => {
    setAiModal(false);
    setAiRunning(true);
    try {
      const { data } = await startAIProcess([...selected], aiScene, aiPreview, aiForce);
      setAiTaskId(data.task_id);
      pollProgress(data.task_id);
    } catch (e: any) {
      toast.error(e.response?.data?.detail || e.message || "启动失败");
      setAiRunning(false);
    }
  };

  const pollProgress = (tid: number) => {
    const timer = setInterval(async () => {
      try {
        const { data } = await getAIProcessProgress(tid);
        const t = data.task;
        setAiProgress(t.progress);
        if (t.status === "done") {
          clearInterval(timer);
          setAiRunning(false);
          toast.success(`AI 处理完成：成功 ${t.result.success_count} 张，跳过 ${t.result.skipped_count} 张`);
          setAiTaskId(null); setAiProgress(null);
        } else if (t.status === "failed" || t.status === "cancelled") {
          clearInterval(timer);
          setAiRunning(false);
          toast.error(t.status === "cancelled" ? "已取消" : "AI 处理失败");
          setAiTaskId(null); setAiProgress(null);
        }
      } catch { /* 轮询容错 */ }
    }, 3000);
  };

  const handleCancelAI = async () => {
    if (!aiTaskId) return;
    try { await cancelAIProcess(aiTaskId); } catch { /* */ }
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
          <button
            onClick={() => {
              setLoading(true);
              getProducts({ page_size: 50 })
                .then(r => { setProducts(r.data.items || []); setTaskId(null); })
                .catch(() => toast.error("加载失败"))
                .finally(() => setLoading(false));
            }}
            className="dd-button-soft text-xs"
          >
            手动加载
          </button>
          <button onClick={toggleAll} className="dd-button-soft text-xs">
            {selected.size === products.length && products.length > 0 ? "取消全选" : "全选"}
          </button>
          <button
            onClick={handleAIProcess}
            disabled={selected.size === 0 || aiRunning}
            className="dd-button text-xs gap-1.5 bg-gradient-to-r from-[#c850c0] to-[#4158d0]"
          >
            <Sparkles className="w-3.5 h-3.5" />
            AI 处理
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

          {aiRunning && aiProgress && (
            <div className="dd-panel p-4 border-[rgba(65,88,208,0.3)] bg-[rgba(65,88,208,0.02)] flex items-center justify-between">
              <div className="flex items-center gap-3">
                <Loader2 className="w-5 h-5 animate-spin text-[#4158d0]" />
                <div>
                  <p className="text-sm font-semibold text-neutral-800">
                    AI 处理中 {aiProgress.completed_products}/{aiProgress.total_products} 商品
                  </p>
                  <p className="text-xs text-neutral-500">
                    {aiProgress.current_product_title || ""}
                  </p>
                </div>
              </div>
              <button onClick={handleCancelAI} className="dd-button-soft text-xs text-red-500">
                取消
              </button>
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
                      {p.price && <span className="font-semibold text-[#c850c0]">¥{(parseFloat(p.price) / 10).toFixed(2)}</span>}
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

          {aiModal && (
            <div className="fixed inset-0 z-50 flex items-center justify-center p-4" onClick={() => setAiModal(false)}>
              <div className="absolute inset-0 bg-black/40" />
              <div className="relative bg-white rounded-2xl shadow-2xl w-full max-w-md p-5 space-y-4" onClick={e => e.stopPropagation()}>
                <h3 className="text-base font-bold text-neutral-800">选择 AI 场景风格</h3>
                <div className="grid grid-cols-2 gap-2">
                  {[
                    { key: "outdoor", label: "🌿 户外自然", desc: "草地/花园/阳光" },
                    { key: "studio", label: "⬜ 简约白底", desc: "电商标准白底图" },
                    { key: "indoor", label: "🏠 室内生活", desc: "温馨居家场景" },
                    { key: "store", label: "🛍️ 店铺展示", desc: "精致童装店" },
                  ].map(s => (
                    <button
                      key={s.key}
                      onClick={() => setAiScene(s.key)}
                      className={`p-3 rounded-xl border-2 text-left transition-all ${
                        aiScene === s.key ? "border-[#4158d0] bg-[rgba(65,88,208,0.04)]" : "border-neutral-200 hover:border-neutral-300"
                      }`}
                    >
                      <p className="text-sm font-semibold">{s.label}</p>
                      <p className="text-[11px] text-neutral-400 mt-0.5">{s.desc}</p>
                    </button>
                  ))}
                </div>
                <div className="space-y-2">
                  <label className="flex items-center gap-2 text-xs text-neutral-600">
                    <input type="checkbox" checked={aiPreview} onChange={e => setAiPreview(e.target.checked)} className="rounded" />
                    先预览一张（推荐：确认效果后再批量处理）
                  </label>
                  <label className="flex items-center gap-2 text-xs text-neutral-600">
                    <input type="checkbox" checked={aiForce} onChange={e => setAiForce(e.target.checked)} className="rounded" />
                    强制重新生成（忽略已有 AI 图）
                  </label>
                </div>
                <div className="flex gap-2 justify-end">
                  <button onClick={() => setAiModal(false)} className="dd-button-soft text-xs">取消</button>
                  <button onClick={confirmAIProcess} className="dd-button text-xs gap-1.5">
                    <Sparkles className="w-3 h-3" />开始处理
                  </button>
                </div>
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
}
