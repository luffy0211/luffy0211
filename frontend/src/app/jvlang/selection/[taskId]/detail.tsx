"use client";

import { useCallback, useEffect, useState } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";
import { Sparkles, ArrowLeft, Send, Trash2, Image } from "lucide-react";
import { toast } from "sonner";
import {
  getSelectionTask, getSelectionTaskProducts,
  getPlatforms, getShopAccounts, createUploadTask, batchDeleteProducts,
  API_BASE,
  type SelectionTask, type Product, type Platform, type ShopAccount,
} from "@/lib/jvlang-api";
import { statusBadge } from "@/lib/task-utils";
import { EmptyState, ErrorState } from "@/components/jvlang/state-views";

export function SelectionTaskDetail() {
  const { taskId } = useParams<{ taskId: string }>();
  const id = Number(taskId);
  const validTaskId = Number.isInteger(id) && id > 0;

  const [task, setTask] = useState<SelectionTask | null>(null);
  const [taskError, setTaskError] = useState<unknown>(null);
  const [products, setProducts] = useState<Product[]>([]);
  const [productsLoading, setProductsLoading] = useState(false);
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [showPublish, setShowPublish] = useState(false);
  const [platforms, setPlatforms] = useState<Platform[]>([]);
  const [selectedPlatforms, setSelectedPlatforms] = useState<Set<string>>(new Set());
  const [scheduleMode, setScheduleMode] = useState("immediate");
  const [scheduledAt, setScheduledAt] = useState("");
  const [autoPricing, setAutoPricing] = useState(false);
  const [autoTitle, setAutoTitle] = useState(false);
  const [shopAccounts, setShopAccounts] = useState<ShopAccount[]>([]);
  const [selectedAccountIds, setSelectedAccountIds] = useState<Set<number>>(new Set());

  const loadTask = useCallback(() => {
    if (!validTaskId) return;
    setTaskError(null);
    getSelectionTask(id)
      .then(r => setTask(r.data))
      .catch((err) => {
        setTaskError(err);
        toast.error("加载任务失败");
      });
  }, [id, validTaskId]);

  const loadProducts = useCallback(() => {
    if (!validTaskId) return;
    setProductsLoading(true);
    getSelectionTaskProducts(id)
      .then(r => setProducts(r.data))
      .catch(() => toast.error("加载商品失败"))
      .finally(() => setProductsLoading(false));
  }, [id, validTaskId]);

  useEffect(() => {
    if (validTaskId) loadTask();
  }, [loadTask, validTaskId]);

  useEffect(() => {
    if (!task) return;
    if (task.status === "pending" || task.status === "running") {
      const t = setInterval(loadTask, 5000);
      return () => clearInterval(t);
    }
    if (task.status === "done") {
      loadProducts();
      getPlatforms().then(r => setPlatforms(r.data)).catch(() => {});
      getShopAccounts("doudian").then(r => {
        const shops = r.data || [];
        setShopAccounts(shops);
        if (shops.length > 0) setSelectedAccountIds(new Set(shops.map(s => s.id)));
      }).catch(() => {});
    }
  }, [task, loadTask, loadProducts]);

  const toggleSelect = (productId: number) => {
    setSelected(prev => {
      const next = new Set(prev);
      next.has(productId) ? next.delete(productId) : next.add(productId);
      return next;
    });
  };

  const toggleAll = () => {
    if (selected.size === products.length) {
      setSelected(new Set());
    } else {
      setSelected(new Set(products.map(p => p.id)));
    }
  };

  const handlePublish = async () => {
    if (selected.size === 0 || selectedPlatforms.size === 0) return;
    const shopIds = selectedPlatforms.has("doudian") ? Array.from(selectedAccountIds) : [undefined];
    if (selectedPlatforms.has("doudian") && shopIds.length === 0) {
      toast.error("请至少选择一个抖店账号");
      return;
    }
    try {
      for (const shopId of shopIds) {
        await createUploadTask({
          product_ids: Array.from(selected),
          platforms: Array.from(selectedPlatforms),
          account_ids: shopId ? { doudian: shopId } : undefined,
          schedule_type: scheduleMode,
          ...(scheduleMode === "once" ? { scheduled_at: scheduledAt } : {}),
          auto_pricing: autoPricing,
          auto_title: autoTitle,
        });
      }
      setShowPublish(false);
      setSelected(new Set());
      setSelectedPlatforms(new Set());
      setSelectedAccountIds(new Set(shopAccounts.map(s => s.id)));
      setAutoPricing(false);
      setAutoTitle(false);
      toast.success(`上架任务已创建！(${shopIds.length} 个店铺)`);
    } catch (e: any) {
      toast.error(e.message || "创建失败");
    }
  };

  const handleBatchDelete = async () => {
    if (selected.size === 0) return;
    if (!confirm(`确认删除 ${selected.size} 件商品？`)) return;
    try {
      await batchDeleteProducts(Array.from(selected));
      toast.success(`已删除 ${selected.size} 件商品`);
      setSelected(new Set());
      loadProducts();
    } catch {
      toast.error("批量删除失败");
    }
  };

  function productImageUrl(item: Product): string {
    if (item.oss_image_urls) return item.oss_image_urls;
    const token = typeof window !== "undefined" ? localStorage.getItem("jvlang_auth_token") : "";
    return `${API_BASE}/api/jvlang/products/images/${item.id}?token=${encodeURIComponent(token || "")}`;
  }

  const productCount = (() => {
    try {
      const r = JSON.parse(task?.result_json || "{}");
      return r.total || 0;
    } catch { return 0; }
  })();

  if (!validTaskId) {
    return (
      <div className="mx-auto max-w-5xl space-y-4 px-5 py-6">
        <Link href="/jvlang/selection" className="inline-flex items-center gap-1 text-sm text-neutral-500 hover:text-neutral-700">
          <ArrowLeft className="w-4 h-4" /> 返回选品列表
        </Link>
        <EmptyState
          title="请选择一个选品任务"
          description="从选品列表进入任务详情后，可以查看产出商品并批量上架。"
          className="min-h-56"
        />
      </div>
    );
  }

  if (taskError) {
    return (
      <div className="mx-auto max-w-5xl space-y-4 px-5 py-6">
        <Link href="/jvlang/selection" className="inline-flex items-center gap-1 text-sm text-neutral-500 hover:text-neutral-700">
          <ArrowLeft className="w-4 h-4" /> 返回选品列表
        </Link>
        <ErrorState title="选品任务加载失败" error={taskError} className="min-h-56" />
      </div>
    );
  }

  if (!task) {
    return (
      <div className="flex items-center justify-center py-20">
        <div className="h-8 w-8 animate-spin rounded-full border-2 border-[#4158d0] border-t-transparent" />
      </div>
    );
  }

  return (
    <div className="h-full overflow-y-auto">
      <div className="max-w-5xl mx-auto px-5 py-6 space-y-6">
        <Link href="/jvlang/selection" className="inline-flex items-center gap-1 text-sm text-neutral-500 hover:text-neutral-700">
          <ArrowLeft className="w-4 h-4" /> 返回选品列表
        </Link>

        {/* Task header */}
        <div className="flex items-center gap-3">
          <Sparkles className="w-6 h-6 text-[#4158d0]" />
          <h1 className="text-xl font-bold">3e3e 选品 #{task.id}</h1>
          {statusBadge(task.status)}
        </div>

        {/* Task status card */}
        <div className="dd-panel p-6 space-y-3">
          <div className="flex items-center gap-6 text-sm">
            <div>
              <span className="text-neutral-400">状态</span>
              <span className="ml-2">{statusBadge(task.status)}</span>
            </div>
            {task.status === "done" && (
              <div>
                <span className="text-neutral-400">产出商品</span>
                <span className="ml-2 font-semibold text-[#4158d0]">{productCount} 件</span>
              </div>
            )}
            <div>
              <span className="text-neutral-400">创建时间</span>
              <span className="ml-2 text-neutral-600">{task.created_at?.slice(0, 19) || "-"}</span>
            </div>
          </div>
          {task.progress_pct > 0 && task.status !== "done" && (
            <div>
              <div className="text-sm text-neutral-500 mb-1">进度 {task.progress_pct}%</div>
              <div className="w-full bg-neutral-100 rounded-full h-2">
                <div className="bg-[#4158d0] h-2 rounded-full transition-all" style={{ width: `${task.progress_pct}%` }} />
              </div>
            </div>
          )}
          {task.error_msg && (
            <p className="text-red-500 text-sm bg-red-50 rounded-lg p-3">{task.error_msg}</p>
          )}
        </div>

        {/* Products section */}
        {task.status === "done" && (
          <div className="space-y-4 relative">
            {/* Floating batch action bar */}
            <div
              className={`fixed left-1/2 top-20 z-20 flex -translate-x-1/2 items-center gap-4 rounded-full border border-[rgba(199,210,254,0.7)] bg-white/90 px-5 py-3 text-neutral-800 shadow-[0_16px_42px_rgba(65,88,208,0.16)] backdrop-blur transition-all duration-300 ${
                selected.size > 0 ? "translate-y-0 opacity-100" : "pointer-events-none -translate-y-4 opacity-0"
              }`}
            >
              <span className="text-sm font-semibold">已选择 {selected.size} 项商品</span>
              <div className="h-4 w-px bg-indigo-100" />
              <button onClick={() => setShowPublish(true)} className="dd-button gap-1">
                <Send size={14} /> 批量上架
              </button>
              <button onClick={handleBatchDelete} className="dd-button-soft gap-1 !text-red-500 hover:!bg-red-50 transition-colors">
                <Trash2 size={14} /> 批量删除
              </button>
            </div>

            {/* Product table */}
            <div className="dd-table">
              <table className="w-full text-left border-collapse">
                <thead>
                  <tr>
                    <th className="p-4 w-12 text-center">
                      <input
                        type="checkbox"
                        checked={selected.size === products.length && products.length > 0}
                        onChange={toggleAll}
                        className="w-4 h-4 rounded border-gray-300 text-blue-600 cursor-pointer"
                      />
                    </th>
                    <th className="p-4 text-xs font-extrabold text-neutral-500 uppercase">图片</th>
                    <th className="p-4 text-xs font-extrabold text-neutral-500 uppercase">商品标题</th>
                    <th className="p-4 text-xs font-extrabold text-neutral-500 uppercase">价格</th>
                    <th className="p-4 text-xs font-extrabold text-neutral-500 uppercase">来源</th>
                    <th className="p-4 text-xs font-extrabold text-neutral-500 uppercase">采集时间</th>
                  </tr>
                </thead>
                <tbody>
                  {productsLoading ? (
                    <tr>
                      <td colSpan={6} className="p-8 text-center">
                        <div className="h-6 w-6 animate-spin rounded-full border-2 border-[#4158d0] border-t-transparent mx-auto" />
                      </td>
                    </tr>
                  ) : products.length === 0 ? (
                    <tr>
                      <td colSpan={6} className="p-8">
                        <div className="dd-empty p-10 text-center text-sm">暂无商品数据</div>
                      </td>
                    </tr>
                  ) : (
                    products.map(item => (
                      <tr key={item.id} className="hover:bg-neutral-50/50 transition-colors">
                        <td className="p-4 text-center">
                          <input
                            type="checkbox"
                            checked={selected.has(item.id)}
                            onChange={() => toggleSelect(item.id)}
                            className="w-4 h-4 rounded border-gray-300 text-blue-600 cursor-pointer"
                          />
                        </td>
                        <td className="p-4">
                          <div className="relative h-10 w-10 overflow-hidden rounded-xl border border-[rgba(199,210,254,0.65)] bg-gradient-to-br from-white to-[#f6f4ff]">
                            <div className="absolute inset-0 flex items-center justify-center">
                              <Image size={16} className="text-[#756aff]" />
                            </div>
                            {item.main_images && (
                              <img
                                src={productImageUrl(item)}
                                alt=""
                                className="relative h-full w-full object-cover"
                                onError={(e) => { (e.target as HTMLImageElement).style.display = "none"; }}
                              />
                            )}
                          </div>
                        </td>
                        <td className="p-4 max-w-md truncate text-sm font-semibold text-neutral-800">
                          {item.sale_title || item.title || "—"}
                        </td>
                        <td className="p-4 text-sm">
                          {item.sale_price ? (
                            <>
                              <div className="font-bold text-red-600">¥ {item.sale_price}</div>
                              <div className="text-xs text-gray-400 line-through">¥ {item.price}</div>
                            </>
                          ) : (
                            <span className="font-bold text-red-600">¥ {item.price || "—"}</span>
                          )}
                        </td>
                        <td className="p-4">
                          <span className="dd-badge dd-badge-warning">{item.source}</span>
                        </td>
                        <td className="p-4 text-sm text-gray-500">
                          {item.crawled_at ? new Date(item.crawled_at).toLocaleString("zh-CN") : "—"}
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {/* Publish Modal */}
        {showPublish && (
          <div className="dd-overlay fixed inset-0 z-50 flex items-center justify-center">
            <div className="dd-modal w-[500px] overflow-hidden">
              <div className="flex items-center justify-between border-b border-[rgba(199,210,254,0.55)] bg-gradient-to-r from-[rgba(65,88,208,0.07)] to-[rgba(200,80,192,0.06)] px-6 py-4">
                <h3 className="font-bold text-lg flex items-center gap-2">
                  <Send size={18} /> 配置上架任务
                </h3>
                <button onClick={() => setShowPublish(false)} className="dd-close-button">✕</button>
              </div>
              <div className="p-6 space-y-5">
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-3">目标分发平台 (多选)</label>
                  <div className="grid grid-cols-2 gap-3">
                    {platforms.filter(p => ["shipinhao", "xhs", "doudian", "qianniu", "pinduoduo"].includes(p.code)).map(p => {
                      const disabled = !p.login_active;
                      const checked = selectedPlatforms.has(p.code);
                      return (
                        <label
                          key={p.code}
                          className={`relative flex items-center gap-2 overflow-hidden rounded-2xl border p-3 text-sm font-semibold transition-colors ${
                            disabled
                              ? "cursor-not-allowed border-[rgba(203,213,225,0.7)] bg-slate-50/70 text-slate-400"
                              : checked
                                ? "cursor-pointer border-[rgba(117,106,255,0.5)] bg-[rgba(117,106,255,0.08)] text-[#4158d0] hover:bg-[rgba(117,106,255,0.12)]"
                                : "cursor-pointer border-[rgba(199,210,254,0.75)] bg-white/80 hover:bg-[rgba(65,88,208,0.04)]"
                          }`}
                        >
                          <input
                            type="checkbox"
                            disabled={disabled}
                            checked={checked}
                            onChange={() => {
                              if (disabled) return;
                              setSelectedPlatforms(prev => {
                                const n = new Set(prev);
                                n.has(p.code) ? n.delete(p.code) : n.add(p.code);
                                return n;
                              });
                            }}
                            className="w-4 h-4 rounded text-blue-600"
                          />
                          {p.name}
                          {disabled && (
                            <span className="absolute right-0 top-0 bottom-0 bg-red-100 text-red-600 text-xs px-2 flex items-center font-bold">未登录</span>
                          )}
                        </label>
                      );
                    })}
                  </div>
                </div>
                {selectedPlatforms.has("doudian") && shopAccounts.length > 0 && (
                  <div>
                    <label className="block text-sm font-medium text-gray-700 mb-2">抖店账号 (多选)</label>
                    <div className="flex flex-wrap gap-2">
                      {shopAccounts.map(s => {
                        const sel = selectedAccountIds.has(s.id);
                        return (
                          <button
                            key={s.id}
                            onClick={() => setSelectedAccountIds(prev => { const n = new Set(prev); n.has(s.id) ? n.delete(s.id) : n.add(s.id); return n; })}
                            className={`px-3 py-1.5 rounded-lg text-xs font-medium transition-all ${
                              sel
                                ? "bg-[rgba(65,88,208,0.12)] text-[#4158d0] ring-1 ring-[rgba(65,88,208,0.3)]"
                                : "bg-neutral-100 text-neutral-500 hover:bg-neutral-200"
                            }`}
                          >
                            {s.account_name}
                          </button>
                        );
                      })}
                    </div>
                  </div>
                )}
                <div className="space-y-3">
                  <label className="flex items-center gap-3 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={autoPricing}
                      onChange={e => setAutoPricing(e.target.checked)}
                      className="w-4 h-4 rounded text-blue-600"
                    />
                    <div className="flex flex-col">
                      <span className="text-sm font-medium text-gray-700">自动定价</span>
                      <span className="text-xs text-gray-400">按平台定价规则自动计算售价（.9尾数）</span>
                    </div>
                  </label>
                  <label className="flex items-center gap-3 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={autoTitle}
                      onChange={e => setAutoTitle(e.target.checked)}
                      className="w-4 h-4 rounded text-blue-600"
                    />
                    <div className="flex flex-col">
                      <span className="text-sm font-medium text-gray-700">自动AI优化标题</span>
                      <span className="text-xs text-gray-400">视觉模型识别商品后按平台风格改写标题</span>
                    </div>
                  </label>
                </div>
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-2">执行调度</label>
                  <div className="flex gap-3">
                    <select
                      value={scheduleMode}
                      onChange={e => setScheduleMode(e.target.value)}
                      className="dd-select w-1/2 px-4 text-sm"
                    >
                      <option value="immediate">立即上架</option>
                      <option value="once">定时上架</option>
                    </select>
                    {scheduleMode === "once" && (
                      <input
                        type="datetime-local"
                        value={scheduledAt}
                        onChange={e => setScheduledAt(e.target.value)}
                        className="dd-input w-1/2 px-4 text-sm text-gray-600"
                      />
                    )}
                  </div>
                </div>
              </div>
              <div className="flex justify-end gap-3 border-t border-[rgba(199,210,254,0.55)] bg-white/70 px-6 py-4">
                <button onClick={() => setShowPublish(false)} className="dd-button-soft">取消</button>
                <button
                  onClick={handlePublish}
                  disabled={selectedPlatforms.size === 0}
                  className="dd-button disabled:opacity-50"
                >
                  确认上架
                </button>
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
