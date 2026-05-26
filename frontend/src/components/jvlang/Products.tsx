import { useEffect, useRef, useState, useCallback } from 'react';
import { Search, Send, Trash2, Image, ChevronLeft, ChevronRight, ImageIcon, Tag, Ruler, Palette, ShieldCheck, Shirt, Sparkles, Sun, DollarSign } from 'lucide-react';
import { apiUrl, API_BASE, getProducts, createUploadTask, getPlatforms, getShopAccounts, batchDeleteProducts, getPricingRules, applyPricing, savePricingRule, optimizeTitle, applyTitle, type Product, type Platform, type PricingRule, type ShopAccount } from '@/lib/jvlang-api';
import { toast } from '@/lib/toast';

export default function Products({ onTaskCreated }: { onTaskCreated?: () => void }) {
  const [items, setItems] = useState<Product[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState('');
  const [source, setSource] = useState('');
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [showPublish, setShowPublish] = useState(false);
  const [detailProduct, setDetailProduct] = useState<Product | null>(null);
  const [platforms, setPlatforms] = useState<Platform[]>([]);
  const [selectedPlatforms, setSelectedPlatforms] = useState<Set<string>>(new Set());
  const [scheduleMode, setScheduleMode] = useState('immediate');
  const [scheduledAt, setScheduledAt] = useState('');
  const [autoPricing, setAutoPricing] = useState(false);
  const [autoTitle, setAutoTitle] = useState(false);
  const [shopAccounts, setShopAccounts] = useState<ShopAccount[]>([]);
  const [selectedAccountId, setSelectedAccountId] = useState<number | undefined>();
  const [loading, setLoading] = useState(true);
  const [allSources, setAllSources] = useState<string[]>([]);
  const mountedRef = useRef(true);
  const [showPricing, setShowPricing] = useState(false);
  const [pricingRules, setPricingRules] = useState<PricingRule[]>([]);
  const [pricingPlatform, setPricingPlatform] = useState('');
  const [previewPrices, setPreviewPrices] = useState<{id: number; title: string; cost: string; sale: number}[]>([]);
  const [pricingSubmitting, setPricingSubmitting] = useState(false);
  const [showTitleOpt, setShowTitleOpt] = useState(false);
  const [titlePlatform, setTitlePlatform] = useState('xiaohongshu');
  const [titleResults, setTitleResults] = useState<{id: number; original: string; optimized: string; loading: boolean; error?: string}[]>([]);
  const [titleSubmitting, setTitleSubmitting] = useState(false);

  const pageSize = 20;

  const [error, setError] = useState("");

  const load = useCallback(async () => {
    setError("");
    try {
      const res = await Promise.race([
        getProducts({ page, page_size: pageSize, search, source }),
        new Promise<never>((_, reject) => setTimeout(() => reject(new Error("请求超时")), 15000)),
      ]);
      setItems(res.data.items);
      setTotal(res.data.total);
    } catch (err: unknown) {
      setError((err as Error).message || "加载失败");
    }
    setLoading(false);
  }, [page, search, source]);

  useEffect(() => { load(); }, [load]);
  // 动态获取所有来源
  useEffect(() => {
    getProducts({ page_size: 1, search: '' }).then((r) => {
      const seen = new Set(r.data.items.map((i) => i.source).filter(Boolean));
      setAllSources(Array.from(seen));
    }).catch(() => {});
  }, [items.length === 0]);

  useEffect(() => {
    getPlatforms().then((r) => setPlatforms(r.data)).catch(() => {});
    getShopAccounts("doudian").then(r => {
      const shops = r.data || [];
      setShopAccounts(shops);
      if (shops.length > 0) setSelectedAccountId(shops[0].id);
    }).catch(() => {});
  }, []);

  useEffect(() => {
    getPricingRules().then((r) => setPricingRules(r.data)).catch(() => {});
  }, []);

  useEffect(() => {
    if (showPricing) recalcPricing();
  }, [pricingPlatform, pricingRules, showPricing]);

  const toggleSelect = (id: number) => {
    setSelected((prev) => { const n = new Set(prev); n.has(id) ? n.delete(id) : n.add(id); return n; });
  };
  const toggleAll = () => {
    setSelected(selected.size === items.length ? new Set() : new Set(items.map((i) => i.id)));
  };

  const recalcPricing = () => {
    const platformKey = pricingPlatform || '';
    const rule = pricingRules.find((r) => r.platform_code === platformKey) || pricingRules.find((r) => r.platform_code === null);
    if (!rule) { setPreviewPrices([]); return; }
    const successRate = 1 - rule.pre_return_rate - rule.post_return_rate;
    if (successRate <= 0) { setPreviewPrices([]); return; }
    const shippingTerm = rule.shipping_cost * (1 + rule.post_return_rate / successRate);
    const denominator = 1 - rule.fee_rate - rule.profit_rate - (rule.pre_return_rate / successRate) * rule.payment_fee;
    if (denominator <= 0) { setPreviewPrices([]); return; }
    const selectedItems = items.filter((item) => selected.has(item.id));
    const preview = selectedItems.map((item) => {
      const cost = parseFloat(item.price || '0') / 10;
      const raw = (cost + shippingTerm) / denominator;
      const sale = Math.floor(raw) + 0.9;
      return { id: item.id, title: item.title || '未命名', cost: String(cost), sale: Math.max(0.9, sale) };
    });
    setPreviewPrices(preview);
  };

  const openPricingModal = () => {
    if (selected.size === 0) return;
    recalcPricing();
    setShowPricing(true);
  };

  const handleCreateRule = async () => {
    try {
      const res = await savePricingRule({
        platform_code: pricingPlatform || null,
        profit_rate: 0.20,
        fee_rate: 0.05,
        pre_return_rate: 0.35,
        post_return_rate: 0.15,
        shipping_cost: 3.5,
        payment_fee: 0.006,
      });
      setPricingRules((prev) => {
        const next = [...prev.filter((r) => r.id !== res.data.id), res.data];
        const rule = res.data;
        const successRate = 1 - rule.pre_return_rate - rule.post_return_rate;
        if (successRate > 0) {
          const shippingTerm = rule.shipping_cost * (1 + rule.post_return_rate / successRate);
          const denominator = 1 - rule.fee_rate - rule.profit_rate - (rule.pre_return_rate / successRate) * rule.payment_fee;
          if (denominator > 0) {
            const selectedItems = items.filter((item) => selected.has(item.id));
            const preview = selectedItems.map((item) => {
              const cost = parseFloat(item.price || '0') / 10;
              const raw = (cost + shippingTerm) / denominator;
              const sale = Math.floor(raw) + 0.9;
              return { id: item.id, title: item.title || '未命名', cost: String(cost), sale: Math.max(0.9, sale) };
            });
            setPreviewPrices(preview);
          }
        }
        return next;
      });
      toast.success('规则已创建');
    } catch (err: unknown) {
      toast.error(err instanceof Error ? err.message : '创建规则失败');
    }
  };

  const submitPricing = async () => {
    setPricingSubmitting(true);
    try {
      const res = await applyPricing({
        product_ids: Array.from(selected),
        platform_code: pricingPlatform || undefined,
      });
      toast.success(`已更新 ${res.data.updated} 件商品售价`);
      setShowPricing(false);
      setSelected(new Set());
      load();
    } catch (err: unknown) {
      toast.error(err instanceof Error ? err.message : '定价失败');
    }
    setPricingSubmitting(false);
  };

  const openTitleOptimizer = () => {
    if (selected.size === 0) return;
    const selectedItems = items.filter((item) => selected.has(item.id));
    setTitleResults(selectedItems.map((item) => ({
      id: item.id,
      original: item.title || '',
      optimized: '',
      loading: true,
    })));
    setShowTitleOpt(true);
    (async () => {
      for (const item of selectedItems) {
        try {
          const res = await optimizeTitle({ product_id: item.id, platform_code: titlePlatform });
          setTitleResults((prev) => prev.map((r) =>
            r.id === item.id ? { ...r, optimized: res.data.optimized_title, loading: false } : r
          ));
        } catch (err: unknown) {
          const msg = err instanceof Error ? err.message : '未知错误';
          setTitleResults((prev) => prev.map((r) =>
            r.id === item.id ? { ...r, optimized: '', loading: false, error: msg } : r
          ));
        }
      }
    })();
  };

  const submitTitles = async () => {
    setTitleSubmitting(true);
    let applied = 0;
    for (const r of titleResults) {
      if (!r.optimized) continue;
      try {
        await applyTitle({ product_id: r.id, optimized_title: r.optimized });
        applied++;
      } catch { /* skip failed */ }
    }
    setTitleSubmitting(false);
    setShowTitleOpt(false);
    if (applied > 0) {
      toast.success(`已应用 ${applied} 个标题`);
      setSelected(new Set());
      load();
    } else {
      toast.error('没有可应用的标题');
    }
  };

  const handlePublish = async () => {
    if (selected.size === 0 || selectedPlatforms.size === 0) return;
    await createUploadTask({
      product_ids: Array.from(selected),
      platforms: Array.from(selectedPlatforms),
      account_ids: selectedAccountId ? { doudian: selectedAccountId } : undefined,
      schedule_type: scheduleMode,
      ...(scheduleMode === 'once' ? { scheduled_at: scheduledAt } : {}),
      auto_pricing: autoPricing,
      auto_title: autoTitle,
    });
    setShowPublish(false);
    setSelected(new Set());
    setSelectedPlatforms(new Set());
    setAutoPricing(false);
    setAutoTitle(false);
    toast.success('上架任务已创建！');
    onTaskCreated?.();
  };

  const handleBatchDelete = async () => {
    if (selected.size === 0) return;
    if (!confirm(`确认删除 ${selected.size} 件商品？`)) return;
    try {
      await batchDeleteProducts(Array.from(selected));
      toast.success(`已删除 ${selected.size} 件商品`);
      setSelected(new Set());
      load();
    } catch {
      toast.error('批量删除失败');
    }
  };

  const totalPages = Math.ceil(total / pageSize);

  if (loading) {
    return (
      <div className="flex items-center justify-center py-20">
        <div className="h-8 w-8 animate-spin rounded-full border-2 border-[#4158d0] border-t-transparent" />
      </div>
    );
  }

  if (error) {
    return (
      <div className="flex flex-col items-center justify-center py-20 gap-2">
        <span className="text-red-500 text-sm">{error}</span>
        <button onClick={() => { setLoading(true); load(); }} className="dd-button-soft text-xs">重试</button>
      </div>
    );
  }

  return (
    <div className="space-y-4 relative">
      {/* Floating batch action bar */}
      <div
        className={`fixed left-1/2 top-20 z-20 flex -translate-x-1/2 items-center gap-4 rounded-full border border-[rgba(199,210,254,0.7)] bg-white/90 px-5 py-3 text-neutral-800 shadow-[0_16px_42px_rgba(65,88,208,0.16)] backdrop-blur transition-all duration-300 ${
          selected.size > 0 ? 'translate-y-0 opacity-100' : 'pointer-events-none -translate-y-4 opacity-0'
        }`}
      >
        <span className="text-sm font-semibold">已选择 {selected.size} 项商品</span>
        <div className="h-4 w-px bg-indigo-100" />
        <button
          onClick={() => setShowPublish(true)}
          className="dd-button gap-1 transition-colors"
        >
          <Send size={14} /> 批量上架
        </button>
        <button onClick={openPricingModal} className="dd-button gap-1">
          <DollarSign size={14} /> 批量定价
        </button>
        <button onClick={openTitleOptimizer} className="dd-button gap-1">
          <Sparkles size={14} /> AI标题优化
        </button>
        <button
          onClick={handleBatchDelete}
          className="dd-button-soft gap-1 !text-red-500 hover:!bg-red-50 transition-colors"
        >
          <Trash2 size={14} /> 批量删除
        </button>
      </div>

      {/* Toolbar */}
      <div className="dd-panel flex items-center justify-between p-4">
        <div className="flex gap-3">
          <div className="relative">
            <Search size={16} className="absolute left-3 top-3 text-neutral-400" />
            <input
              value={search}
              onChange={(e) => { setSearch(e.target.value); setPage(1); }}
              placeholder="搜索商品标题..."
              className="dd-input w-72 py-2 pl-9 pr-4 text-sm"
            />
          </div>
          <select
            value={source}
            onChange={(e) => { setSource(e.target.value); setPage(1); }}
            className="dd-select px-4 text-sm"
          >
            <option value="">全部来源平台</option>
            {allSources.map((s) => <option key={s} value={s}>{s}</option>)}
          </select>
        </div>
      </div>

      {/* Table */}
      <div className="dd-table">
        <table className="w-full text-left border-collapse">
          <thead>
            <tr>
              <th className="p-4 w-12 text-center">
                <input type="checkbox" checked={selected.size === items.length && items.length > 0} onChange={toggleAll} className="w-4 h-4 rounded border-gray-300 text-blue-600 cursor-pointer" />
              </th>
              <th className="p-4 text-xs font-extrabold text-neutral-500 uppercase">图片</th>
              <th className="p-4 text-xs font-extrabold text-neutral-500 uppercase">商品标题</th>
              <th className="p-4 text-xs font-extrabold text-neutral-500 uppercase">价格</th>
              <th className="p-4 text-xs font-extrabold text-neutral-500 uppercase">来源</th>
              <th className="p-4 text-xs font-extrabold text-neutral-500 uppercase">采集时间</th>
            </tr>
          </thead>
          <tbody>
            {items.map((item) => (
              <tr key={item.id} className="cursor-pointer" onDoubleClick={() => setDetailProduct(item)}>
                <td className="p-4 text-center">
                  <input type="checkbox" checked={selected.has(item.id)} onChange={() => toggleSelect(item.id)} className="w-4 h-4 rounded border-gray-300 text-blue-600 cursor-pointer" />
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
                        onError={(e) => { (e.target as HTMLImageElement).style.display = 'none'; }}
                      />
                    )}
                    {(() => {
                      try {
                        const ai = JSON.parse((item as any).ai_images || "[]");
                        if (ai.filter(Boolean).length > 0) return true;
                      } catch {}
                      return false;
                    })() && (
                      <span className="absolute top-1.5 right-1.5 text-[10px] font-semibold px-1.5 py-0.5 rounded bg-gradient-to-r from-[#c850c0] to-[#4158d0] text-white z-10">
                        AI
                      </span>
                    )}
                  </div>
                </td>
                <td className="p-4 max-w-md truncate text-sm font-semibold text-neutral-800">{item.sale_title || item.title || '—'}</td>
                <td className="p-4 text-sm">
                  {item.sale_price ? (
                    <>
                      <div className="font-bold text-red-600">¥ {(parseFloat(item.sale_price) / 10).toFixed(2)}</div>
                      <div className="text-xs text-gray-400 line-through">¥ {(parseFloat(item.price) / 10).toFixed(2)}</div>
                    </>
                  ) : (
                    <span className="font-bold text-red-600">¥ {(parseFloat(item.price || '0') / 10).toFixed(2)}</span>
                  )}
                </td>
                <td className="p-4">
                  <span className="dd-badge dd-badge-warning">{item.source}</span>
                </td>
                <td className="p-4 text-sm text-gray-500">{item.crawled_at ? new Date(item.crawled_at).toLocaleString('zh-CN') : '—'}</td>
              </tr>
            ))}
            {items.length === 0 && (
              <tr><td colSpan={6} className="p-8"><div className="dd-empty p-10 text-center text-sm">暂无商品数据</div></td></tr>
            )}
          </tbody>
        </table>
      </div>

      {/* Pagination */}
      {totalPages > 1 && (
        <div className="flex items-center justify-between">
          <span className="text-sm font-medium text-neutral-500">共 {total} 条</span>
          <div className="flex gap-2">
            <button disabled={page <= 1} onClick={() => setPage(page - 1)} className="dd-button-soft dd-icon-button disabled:opacity-30">
              <ChevronLeft size={16} />
            </button>
            <span className="inline-flex h-11 min-w-[88px] items-center justify-center rounded-full border border-[rgba(199,210,254,0.68)] bg-white/75 px-4 text-sm font-bold text-neutral-600">{page} / {totalPages}</span>
            <button disabled={page >= totalPages} onClick={() => setPage(page + 1)} className="dd-button-soft dd-icon-button disabled:opacity-30">
              <ChevronRight size={16} />
            </button>
          </div>
        </div>
      )}

      {/* Product Detail Modal */}
      {detailProduct && (
        <div className="dd-overlay fixed inset-0 z-50 flex items-center justify-center" onClick={() => setDetailProduct(null)}>
          <div className="dd-modal flex max-h-[85vh] w-[600px] flex-col overflow-hidden" onClick={(e) => e.stopPropagation()}>
            <div className="flex shrink-0 items-center justify-between border-b border-[rgba(199,210,254,0.55)] bg-gradient-to-r from-[rgba(65,88,208,0.07)] to-[rgba(200,80,192,0.06)] px-6 py-4">
              <h3 className="font-bold text-lg truncate pr-4">{detailProduct.sale_title || detailProduct.title || '未命名商品'}</h3>
              <button onClick={() => setDetailProduct(null)} className="dd-close-button shrink-0">✕</button>
            </div>
            <div className="p-6 space-y-5 overflow-y-auto">
              {/* 基本信息 */}
              <div className="grid grid-cols-2 gap-3 text-sm">
                <div className="flex items-center gap-2">
                  <span className="text-gray-500">成本价</span>
                  <span className="text-gray-700">¥ {(parseFloat(detailProduct.price || '0') / 10).toFixed(2)}</span>
                </div>
                {detailProduct.sale_price && (
                  <div className="flex items-center gap-2">
                    <span className="text-gray-500">售价</span>
                    <span className="text-red-600 font-semibold text-base">¥ {(parseFloat(detailProduct.sale_price) / 10).toFixed(2)}</span>
                  </div>
                )}
                {detailProduct.sale_title && (
                  <div className="col-span-2 flex items-center gap-2">
                    <span className="text-gray-500 shrink-0">优化标题</span>
                    <span className="text-blue-600 text-sm">{detailProduct.sale_title}</span>
                  </div>
                )}
                <div className="flex items-center gap-2">
                  <span className="text-gray-500">来源</span>
                  <span className="dd-badge dd-badge-warning py-0.5">{detailProduct.source}</span>
                </div>
                <div className="flex items-center gap-2">
                  <span className="text-gray-500">状态</span>
                  <span className="dd-badge dd-badge-info py-0.5">{detailProduct.status}</span>
                </div>
                <div className="flex items-center gap-2">
                  <span className="text-gray-500">采集时间</span>
                  <span className="text-gray-700">{detailProduct.crawled_at ? new Date(detailProduct.crawled_at).toLocaleString('zh-CN') : '—'}</span>
                </div>
              </div>
              {detailProduct.url && (
                <div className="text-sm">
                  <span className="text-gray-500 mr-2">商品链接</span>
                  <a href={detailProduct.url} target="_blank" rel="noreferrer" className="text-blue-600 hover:underline break-all">{detailProduct.url.length > 80 ? detailProduct.url.slice(0, 80) + '...' : detailProduct.url}</a>
                </div>
              )}

              {/* 图片统计 */}
              <div>
                <h4 className="mb-3 text-sm font-bold text-neutral-700">图片统计</h4>
                <div className="grid grid-cols-2 gap-3">
                  <div className="dd-card flex items-center gap-3 p-3">
                    <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br from-[rgba(65,88,208,0.14)] to-[rgba(200,80,192,0.14)]">
                      <ImageIcon size={20} className="text-blue-600" />
                    </div>
                    <div>
                      <div className="text-xs text-gray-500">主图</div>
                      <div className="text-lg font-bold text-gray-800">{countImages(detailProduct.main_images)} <span className="text-sm font-normal text-gray-500">张</span></div>
                    </div>
                  </div>
                  <div className="dd-card flex items-center gap-3 p-3">
                    <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br from-[rgba(65,88,208,0.14)] to-[rgba(200,80,192,0.14)]">
                      <Palette size={20} className="text-purple-600" />
                    </div>
                    <div>
                      <div className="text-xs text-gray-500">SKU图</div>
                      <div className="text-lg font-bold text-gray-800">{countImages(detailProduct.sku_images)} <span className="text-sm font-normal text-gray-500">张</span></div>
                    </div>
                  </div>
                </div>
              </div>

              {/* 商品属性 */}
              <div>
                <h4 className="mb-3 text-sm font-bold text-neutral-700">商品属性</h4>
                <div className="grid grid-cols-2 gap-2">
                  {([
                    { icon: Sparkles, label: '风格', value: detailProduct.style },
                    { icon: Palette, label: '颜色分类', value: detailProduct.color },
                    { icon: Sun, label: '适用季节', value: detailProduct.season },
                    { icon: Shirt, label: '面料', value: detailProduct.fabric },
                    { icon: Tag, label: '材质成分', value: detailProduct.material },
                    { icon: ShieldCheck, label: '安全等级', value: detailProduct.safety_level },
                    { icon: Ruler, label: '身高', value: detailProduct.height },
                    { icon: Tag, label: '适用性别', value: detailProduct.gender },
                  ] as const).map(({ icon: Icon, label, value }) => (
                    <div key={label} className="flex items-center gap-2 rounded-xl border border-[rgba(199,210,254,0.45)] bg-white/70 p-2 text-sm">
                      <Icon size={14} className="shrink-0 text-[#756aff]" />
                      <span className="text-gray-500 shrink-0">{label}</span>
                      <span className="text-gray-800 truncate">{value || '—'}</span>
                    </div>
                  ))}
                </div>
              </div>
            </div>
            <div className="flex shrink-0 justify-end border-t border-[rgba(199,210,254,0.55)] bg-white/70 px-6 py-4">
              <button onClick={() => setDetailProduct(null)} className="dd-button-soft">关闭</button>
            </div>
          </div>
        </div>
      )}

      {/* Publish Modal */}
      {showPublish && (
        <div className="dd-overlay fixed inset-0 z-50 flex items-center justify-center">
          <div className="dd-modal w-[500px] overflow-hidden">
            <div className="flex items-center justify-between border-b border-[rgba(199,210,254,0.55)] bg-gradient-to-r from-[rgba(65,88,208,0.07)] to-[rgba(200,80,192,0.06)] px-6 py-4">
              <h3 className="font-bold text-lg flex items-center gap-2">
                <CloudUploadIcon /> 配置上架任务
              </h3>
              <button onClick={() => setShowPublish(false)} className="dd-close-button">✕</button>
            </div>
            <div className="p-6 space-y-5">
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-3">目标分发平台 (多选)</label>
                <div className="grid grid-cols-2 gap-3">
                  {platforms.filter((p) => ["shipinhao", "xhs", "doudian", "qianniu", "pinduoduo"].includes(p.code)).map((p) => {
                    const disabled = !p.login_active;
                    const checked = selectedPlatforms.has(p.code);
                    return (
                      <label
                        key={p.code}
                        className={`relative flex items-center gap-2 overflow-hidden rounded-2xl border p-3 text-sm font-semibold transition-colors ${
                          disabled
                            ? 'cursor-not-allowed border-[rgba(203,213,225,0.7)] bg-slate-50/70 text-slate-400'
                            : checked
                              ? 'cursor-pointer border-[rgba(117,106,255,0.5)] bg-[rgba(117,106,255,0.08)] text-[#4158d0] hover:bg-[rgba(117,106,255,0.12)]'
                              : 'cursor-pointer border-[rgba(199,210,254,0.75)] bg-white/80 hover:bg-[rgba(65,88,208,0.04)]'
                        }`}
                      >
                        <input
                          type="checkbox"
                          disabled={disabled}
                          checked={checked}
                          onChange={() => {
                            if (disabled) return;
                            setSelectedPlatforms((prev) => { const n = new Set(prev); n.has(p.code) ? n.delete(p.code) : n.add(p.code); return n; });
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
                  <label className="block text-sm font-medium text-gray-700 mb-2">抖店账号</label>
                  <select
                    value={selectedAccountId ?? ""}
                    onChange={e => setSelectedAccountId(e.target.value ? Number(e.target.value) : undefined)}
                    className="dd-select w-full px-4 text-sm"
                  >
                    {shopAccounts.map(s => (
                      <option key={s.id} value={s.id}>{s.account_name}</option>
                    ))}
                  </select>
                </div>
              )}
              <div className="space-y-3">
                <label className="flex items-center gap-3 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={autoPricing}
                    onChange={(e) => setAutoPricing(e.target.checked)}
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
                    onChange={(e) => setAutoTitle(e.target.checked)}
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
                    onChange={(e) => setScheduleMode(e.target.value)}
                    className="dd-select w-1/2 px-4 text-sm"
                  >
                    <option value="immediate">立即上架</option>
                    <option value="once">定时上架</option>
                  </select>
                  {scheduleMode === 'once' && (
                    <input
                      type="datetime-local"
                      value={scheduledAt}
                      onChange={(e) => setScheduledAt(e.target.value)}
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

      {/* Pricing Modal */}
      {showPricing && (
        <div className="dd-overlay fixed inset-0 z-50 flex items-center justify-center" onClick={() => setShowPricing(false)}>
          <div className="dd-modal flex max-h-[80vh] w-[520px] flex-col overflow-hidden" onClick={(e) => e.stopPropagation()}>
            <div className="flex shrink-0 items-center justify-between border-b border-[rgba(199,210,254,0.55)] bg-gradient-to-r from-[rgba(65,88,208,0.07)] to-[rgba(200,80,192,0.06)] px-6 py-4">
              <h3 className="font-bold text-lg flex items-center gap-2">
                <DollarSign size={20} className="text-purple-500" /> 批量定价
              </h3>
              <button onClick={() => setShowPricing(false)} className="dd-close-button">✕</button>
            </div>
            <div className="p-6 space-y-4 overflow-y-auto">
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-2">选择平台规则</label>
                <select
                  value={pricingPlatform}
                  onChange={(e) => setPricingPlatform(e.target.value)}
                  className="dd-select w-full px-4 text-sm"
                >
                  <option value="">全局默认</option>
                  {pricingRules.filter((r) => r.platform_code).map((r) => (
                    <option key={r.id} value={r.platform_code!}>{r.platform_code}</option>
                  ))}
                </select>
              </div>
              {(() => {
                const platformKey = pricingPlatform || '';
                const rule = pricingRules.find((r) => r.platform_code === platformKey) || pricingRules.find((r) => r.platform_code === null);
                if (rule) {
                  const successRate = 1 - rule.pre_return_rate - rule.post_return_rate;
                  const shippingTerm = rule.shipping_cost * (1 + rule.post_return_rate / successRate);
                  const denominator = 1 - rule.fee_rate - rule.profit_rate - (rule.pre_return_rate / successRate) * rule.payment_fee;
                  return (
                    <div className="dd-card p-3 space-y-1 text-sm">
                      <div className="flex justify-between"><span className="text-gray-500">目标净利率</span><span className="font-semibold">{(rule.profit_rate * 100).toFixed(0)}%</span></div>
                      <div className="flex justify-between"><span className="text-gray-500">平台扣点</span><span className="font-semibold">{(rule.fee_rate * 100).toFixed(1)}%</span></div>
                      <div className="flex justify-between"><span className="text-gray-500">发货前退货率</span><span className="font-semibold">{(rule.pre_return_rate * 100).toFixed(0)}%</span></div>
                      <div className="flex justify-between"><span className="text-gray-500">发货后退货率</span><span className="font-semibold">{(rule.post_return_rate * 100).toFixed(0)}%</span></div>
                      <div className="flex justify-between"><span className="text-gray-500">运费+运费险</span><span className="font-semibold">¥{rule.shipping_cost.toFixed(1)}</span></div>
                      <div className="flex justify-between"><span className="text-gray-500">支付手续费</span><span className="font-semibold">{(rule.payment_fee * 100).toFixed(1)}%</span></div>
                      <div className="flex justify-between border-t border-[rgba(199,210,254,0.4)] pt-1">
                        <span className="text-gray-500">成功率</span>
                        <span className="font-semibold">{(successRate * 100).toFixed(0)}%</span>
                      </div>
                    </div>
                  );
                }
                return (
                  <div className="dd-card p-4 space-y-2 text-sm">
                    <p className="text-gray-500 text-center">尚未创建定价规则</p>
                    <p className="text-xs text-gray-400 text-center">默认参数：净利率20% / 扣点5% / 发货前35%+发货后15% / 运费¥3.5</p>
                    <button onClick={handleCreateRule} className="dd-button w-full text-xs gap-1">
                      <Sparkles size={14} /> 一键创建默认规则
                    </button>
                  </div>
                );
              })()}
              {previewPrices.length > 0 && (
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-2">价格预览 ({previewPrices.length} 件)</label>
                  <div className="max-h-60 overflow-y-auto space-y-1">
                    {previewPrices.map((p) => (
                      <div key={p.id} className="flex items-center justify-between rounded-lg border border-[rgba(199,210,254,0.4)] bg-white/60 px-3 py-2 text-sm">
                        <span className="truncate flex-1 mr-2 text-gray-700">{p.title}</span>
                        <span className="text-gray-400 shrink-0">¥{parseFloat(p.cost).toFixed(2)}</span>
                        <span className="mx-2 text-gray-300">→</span>
                        <span className="font-bold text-red-600 shrink-0">¥{p.sale.toFixed(2)}</span>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
            <div className="flex shrink-0 justify-end gap-3 border-t border-[rgba(199,210,254,0.55)] bg-white/70 px-6 py-4">
              <button onClick={() => setShowPricing(false)} className="dd-button-soft">取消</button>
              <button
                onClick={submitPricing}
                disabled={previewPrices.length === 0 || pricingSubmitting}
                className="dd-button disabled:opacity-50"
              >
                {pricingSubmitting ? "计算中..." : `确认定价 (${previewPrices.length} 件)`}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Title Optimizer Modal */}
      {showTitleOpt && (
        <div className="dd-overlay fixed inset-0 z-50 flex items-center justify-center" onClick={() => setShowTitleOpt(false)}>
          <div className="dd-modal flex max-h-[85vh] w-[640px] flex-col overflow-hidden" onClick={(e) => e.stopPropagation()}>
            <div className="flex shrink-0 items-center justify-between border-b border-[rgba(199,210,254,0.55)] bg-gradient-to-r from-[rgba(65,88,208,0.07)] to-[rgba(200,80,192,0.06)] px-6 py-4">
              <h3 className="font-bold text-lg flex items-center gap-2">
                <Sparkles size={20} className="text-purple-500" /> AI标题优化
              </h3>
              <button onClick={() => setShowTitleOpt(false)} className="dd-close-button">✕</button>
            </div>
            <div className="p-6 space-y-4 overflow-y-auto">
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-2">目标平台</label>
                <select
                  value={titlePlatform}
                  onChange={(e) => setTitlePlatform(e.target.value)}
                  className="dd-select w-full px-4 text-sm"
                >
                  <option value="xiaohongshu">小红书</option>
                  <option value="doudian">抖音/抖店</option>

                  <option value="qianniu">千牛/淘宝</option>
                </select>
                <p className="text-xs text-gray-400 mt-1">切换平台后需重新点击按钮生成</p>
              </div>
              {titleResults.length > 0 && (
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-2">优化结果 ({titleResults.length} 件)</label>
                  <div className="max-h-96 overflow-y-auto space-y-3">
                    {titleResults.map((r) => (
                      <div key={r.id} className="rounded-xl border border-[rgba(199,210,254,0.5)] bg-white/70 p-4 space-y-2">
                        <div className="text-xs text-gray-400">原标题</div>
                        <div className="text-sm text-gray-600">{r.original || '(无标题)'}</div>
                        <div className="text-xs text-gray-400 mt-2">AI优化标题</div>
                        {r.loading ? (
                          <div className="flex items-center gap-2 text-sm text-purple-500">
                            <div className="h-4 w-4 animate-spin rounded-full border-2 border-purple-400 border-t-transparent" />
                            AI正在分析商品图片...
                          </div>
                        ) : r.optimized ? (
                          <div className="text-sm font-semibold text-purple-700">{r.optimized}</div>
                        ) : (
                          <div className="text-sm text-red-400">{r.error || '优化失败，请重试'}</div>
                        )}
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
            <div className="flex shrink-0 justify-end gap-3 border-t border-[rgba(199,210,254,0.55)] bg-white/70 px-6 py-4">
              <button onClick={() => setShowTitleOpt(false)} className="dd-button-soft">取消</button>
              <button
                onClick={submitTitles}
                disabled={titleResults.every((r) => !r.optimized) || titleSubmitting}
                className="dd-button disabled:opacity-50"
              >
                {titleSubmitting ? "应用中..." : "批量应用优化标题"}
              </button>
            </div>
          </div>
        </div>
      )}

    </div>
  );
}

function roundTo(n: number, decimals: number): number {
  const factor = Math.pow(10, decimals);
  return Math.round(n * factor) / factor;
}

function productImageUrl(item: Product): string {
  if (item.oss_image_urls) return item.oss_image_urls;
  const token = typeof window !== 'undefined' ? localStorage.getItem('jvlang_auth_token') : '';
  return `${API_BASE}/api/jvlang/products/images/${item.id}?token=${encodeURIComponent(token || '')}`;
}

function countImages(imagesStr: string): number {
  if (!imagesStr || !imagesStr.trim()) return 0;
  return imagesStr.split(';').filter(s => s.trim()).length;
}

function CloudUploadIcon() {
  return <svg xmlns="http://www.w3.org/2000/svg" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" className="text-purple-500"><path d="M12 13v8"/><path d="m4 14.899A7 7 0 1 1 15.71 8h1.79a4.5 4.5 0 0 1 2.5 8.242"/><path d="m8 17 4-4 4 4"/></svg>;
}
