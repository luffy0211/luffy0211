"use client";

import { useEffect, useMemo, useState } from "react";
import { useSearchParams } from "next/navigation";
import Link from "next/link";
import { Sparkles, ArrowLeft, Send, Trash2, Image as ImageIcon } from "lucide-react";
import { toast } from "sonner";
import { createUploadTask } from "@/lib/api/tasks";
import { batchDeleteProducts, getProductImageBlob } from "@/lib/api/products";
import { usePlatforms } from "@/hooks/use-platforms";
import { useSelectionTask, useSelectionTaskProducts } from "@/hooks/use-selection-tasks";
import { useShopAccounts } from "@/hooks/use-shop-accounts";
import type { Product, Platform, ShopAccount } from "@/lib/types";
import { statusBadge } from "@/lib/task-utils";
import { EmptyState, ErrorState } from "@/components/jvlang/state-views";

const EMPTY_PRODUCTS: Product[] = [];
const EMPTY_PLATFORMS: Platform[] = [];
const EMPTY_SHOP_ACCOUNTS: ShopAccount[] = [];

function firstNonEmptyUrl(urls: string): string {
  return (urls || "").split(";").find((url) => url.trim())?.trim() || "";
}

function SelectionProductImage({ product }: { product: Product }) {
  const productId = product.id;
  const title = product.title || "";
  const mainImages = product.main_images || "";
  const ossImageUrls = product.oss_image_urls || "";
  const [blobState, setBlobState] = useState<{
    productId: number;
    src: string;
    failed: boolean;
  }>({ productId, src: "", failed: false });

  useEffect(() => {
    const ossUrl = firstNonEmptyUrl(ossImageUrls);
    if (ossUrl || !mainImages) {
      return;
    }

    let cancelled = false;
    let objectUrl = "";
    getProductImageBlob(productId)
      .then((blob) => {
        objectUrl = URL.createObjectURL(blob);
        if (cancelled) {
          URL.revokeObjectURL(objectUrl);
          return;
        }
        setBlobState({ productId, src: objectUrl, failed: false });
      })
      .catch(() => {
        if (!cancelled) {
          setBlobState({ productId, src: "", failed: true });
        }
      });

    return () => {
      cancelled = true;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [mainImages, ossImageUrls, productId]);

  const ossUrl = firstNonEmptyUrl(ossImageUrls);
  const src = ossUrl || (blobState.productId === productId ? blobState.src : "");
  const failed = !ossUrl && blobState.productId === productId && blobState.failed;

  return (
    <div className="relative h-10 w-10 overflow-hidden rounded-xl border border-[rgba(199,210,254,0.65)] bg-gradient-to-br from-white to-[#f6f4ff]">
      <div className="absolute inset-0 flex items-center justify-center">
        <ImageIcon size={16} className="text-[#756aff]" />
      </div>
      {src && !failed && (
        // eslint-disable-next-line @next/next/no-img-element
        <img
          src={src}
          alt={title}
          className="relative h-full w-full object-cover"
          onError={() => setBlobState({ productId, src: "", failed: true })}
        />
      )}
    </div>
  );
}

export function SelectionTaskDetailFromSearch() {
  const searchParams = useSearchParams();
  return <SelectionTaskDetail taskId={searchParams.get("taskId")} />;
}

export function SelectionTaskDetail({ taskId }: { taskId?: string | number | null }) {
  const id = Number(taskId);
  const validTaskId = Number.isInteger(id) && id > 0;
  const detailKey = validTaskId ? `task-${id}` : "empty";
  return <SelectionTaskDetailContent key={detailKey} id={id} validTaskId={validTaskId} />;
}

function SelectionTaskDetailContent({
  id,
  validTaskId,
}: {
  id: number;
  validTaskId: boolean;
}) {
  const taskQuery = useSelectionTask(validTaskId ? id : null);
  const task = taskQuery.data ?? null;
  const taskError = taskQuery.error;
  const productsQuery = useSelectionTaskProducts(validTaskId ? id : null, task?.status === "done");
  const products = productsQuery.data ?? EMPTY_PRODUCTS;
  const productsLoading = productsQuery.isLoading || productsQuery.isFetching;
  const platformsQuery = usePlatforms(false);
  const platforms = platformsQuery.data ?? EMPTY_PLATFORMS;
  const shopAccountsQuery = useShopAccounts("doudian");
  const shopAccounts = shopAccountsQuery.data ?? EMPTY_SHOP_ACCOUNTS;

  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [showPublish, setShowPublish] = useState(false);
  const [selectedPlatforms, setSelectedPlatforms] = useState<Set<string>>(new Set());
  const [scheduleMode, setScheduleMode] = useState("immediate");
  const [scheduledAt, setScheduledAt] = useState("");
  const [autoPricing, setAutoPricing] = useState(false);
  const [autoTitle, setAutoTitle] = useState(false);
  const [runInBackground, setRunInBackground] = useState(false);
  const [selectedAccountIds, setSelectedAccountIds] = useState<Set<number>>(new Set());
  const [selectedAccountSourceKey, setSelectedAccountSourceKey] = useState("");
  const shopAccountIdsKey = useMemo(
    () => shopAccounts.map((account) => account.id).join(","),
    [shopAccounts],
  );
  const effectiveSelectedAccountIds = useMemo(
    () =>
      selectedAccountSourceKey === shopAccountIdsKey
        ? selectedAccountIds
        : new Set(shopAccounts.map((account) => account.id)),
    [selectedAccountIds, selectedAccountSourceKey, shopAccountIdsKey, shopAccounts],
  );

  const toggleSelect = (productId: number) => {
    setSelected(prev => {
      const next = new Set(prev);
      if (next.has(productId)) next.delete(productId);
      else next.add(productId);
      return next;
    });
  };

  const toggleShopAccount = (accountId: number) => {
    setSelectedAccountSourceKey(shopAccountIdsKey);
    setSelectedAccountIds(prev => {
      const next =
        selectedAccountSourceKey === shopAccountIdsKey
          ? new Set(prev)
          : new Set(shopAccounts.map((account) => account.id));
      if (next.has(accountId)) next.delete(accountId);
      else next.add(accountId);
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
    const platformCodes = Array.from(selectedPlatforms);
    const doudianSelected = selectedPlatforms.has("doudian");
    const doudianShopIds = doudianSelected ? Array.from(effectiveSelectedAccountIds) : [];
    const nonDoudianPlatforms = platformCodes.filter((platform) => platform !== "doudian");
    if (doudianSelected && doudianShopIds.length === 0) {
      toast.error("Select at least one doudian account.");
      return;
    }
    try {
      const baseTask = {
        product_ids: Array.from(selected),
        schedule_type: scheduleMode,
        ...(scheduleMode === "once" ? { scheduled_at: scheduledAt } : {}),
        browser_mode: runInBackground ? "hidden" as const : "foreground" as const,
        auto_pricing: autoPricing,
        auto_title: autoTitle,
      };
      let createdCount = 0;
      if (nonDoudianPlatforms.length > 0) {
        await createUploadTask({
          ...baseTask,
          platforms: nonDoudianPlatforms,
        });
        createdCount += 1;
      }
      for (const shopId of doudianShopIds) {
        await createUploadTask({
          ...baseTask,
          platforms: ["doudian"],
          account_ids: { doudian: shopId },
        });
        createdCount += 1;
      }
      setShowPublish(false);
      setSelected(new Set());
      setSelectedPlatforms(new Set());
      setSelectedAccountIds(new Set());
      setSelectedAccountSourceKey("");
      setAutoPricing(false);
      setAutoTitle(false);
      setRunInBackground(false);

      toast.success(`Created ${createdCount} publish task(s).`);
    } catch (e: unknown) {
      toast.error(e instanceof Error ? e.message : "Failed to create publish task");
    }
  };

  const handleBatchDelete = async () => {
    if (selected.size === 0) return;
    if (!confirm(`纭鍒犻櫎 ${selected.size} 浠跺晢鍝侊紵`)) return;
    try {
      await batchDeleteProducts(Array.from(selected));
      toast.success(`Deleted ${selected.size} product(s).`);
      setSelected(new Set());
      productsQuery.refetch();
    } catch {
      toast.error("Failed to delete selected products");
    }
  };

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
          <ArrowLeft className="w-4 h-4" /> 杩斿洖閫夊搧鍒楄〃
        </Link>
        <EmptyState
          title="璇烽€夋嫨涓€涓€夊搧浠诲姟"
          description="Open a selection task to review products and publish them in bulk."
          className="min-h-56"
        />
      </div>
    );
  }

  if (taskError) {
    return (
      <div className="mx-auto max-w-5xl space-y-4 px-5 py-6">
        <Link href="/jvlang/selection" className="inline-flex items-center gap-1 text-sm text-neutral-500 hover:text-neutral-700">
          <ArrowLeft className="w-4 h-4" /> 杩斿洖閫夊搧鍒楄〃
        </Link>
        <ErrorState title="閫夊搧浠诲姟鍔犺浇澶辫触" error={taskError} className="min-h-56" />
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
          <ArrowLeft className="w-4 h-4" /> 杩斿洖閫夊搧鍒楄〃
        </Link>

        {/* Task header */}
        <div className="flex items-center gap-3">
          <Sparkles className="w-6 h-6 text-[#4158d0]" />
          <h1 className="text-xl font-bold">3e3e 閫夊搧 #{task.id}</h1>
          {statusBadge(task.status)}
        </div>

        {/* Task status card */}
        <div className="dd-panel p-6 space-y-3">
          <div className="flex items-center gap-6 text-sm">
            <div>
              <span className="text-neutral-400">Status</span>
              <span className="ml-2">{statusBadge(task.status)}</span>
            </div>
            {task.status === "done" && (
              <div>
                <span className="text-neutral-400">浜у嚭鍟嗗搧</span>
                <span className="ml-2 font-semibold text-[#4158d0]">{productCount} item(s)</span>
              </div>
            )}
            <div>
              <span className="text-neutral-400">鍒涘缓鏃堕棿</span>
              <span className="ml-2 text-neutral-600">{task.created_at?.slice(0, 19) || "-"}</span>
            </div>
          </div>
          {task.progress_pct > 0 && task.status !== "done" && (
            <div>
              <div className="text-sm text-neutral-500 mb-1">杩涘害 {task.progress_pct}%</div>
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
              <span className="text-sm font-semibold">Selected {selected.size} product(s)</span>
              <div className="h-4 w-px bg-indigo-100" />
              <button
                aria-label="open publish dialog"
                onClick={() => setShowPublish(true)}
                className="dd-button gap-1"
              >
                <Send size={14} /> 鎵归噺涓婃灦
              </button>
              <button onClick={handleBatchDelete} className="dd-button-soft gap-1 !text-red-500 hover:!bg-red-50 transition-colors">
                <Trash2 size={14} /> 鎵归噺鍒犻櫎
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
                    <th className="p-4 text-xs font-extrabold text-neutral-500 uppercase">鍥剧墖</th>
                    <th className="p-4 text-xs font-extrabold text-neutral-500 uppercase">鍟嗗搧鏍囬</th>
                    <th className="p-4 text-xs font-extrabold text-neutral-500 uppercase">浠锋牸</th>
                    <th className="p-4 text-xs font-extrabold text-neutral-500 uppercase">鏉ユ簮</th>
                    <th className="p-4 text-xs font-extrabold text-neutral-500 uppercase">閲囬泦鏃堕棿</th>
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
                        <div className="dd-empty p-10 text-center text-sm">鏆傛棤鍟嗗搧鏁版嵁</div>
                      </td>
                    </tr>
                  ) : (
                    products.map(item => (
                      <tr key={item.id} className="hover:bg-neutral-50/50 transition-colors">
                        <td className="p-4 text-center">
                          <input
                            type="checkbox"
                            aria-label={`select product ${item.id}`}
                            checked={selected.has(item.id)}
                            onChange={() => toggleSelect(item.id)}
                            className="w-4 h-4 rounded border-gray-300 text-blue-600 cursor-pointer"
                          />
                        </td>
                        <td className="p-4">
                          <SelectionProductImage product={item} />
                        </td>
                        <td className="p-4 max-w-md truncate text-sm font-semibold text-neutral-800">
                          {item.sale_title || item.title || "-"}
                        </td>
                        <td className="p-4 text-sm">
                          {item.sale_price ? (
                            <>
                              <div className="font-bold text-red-600">楼 {item.sale_price}</div>
                              <div className="text-xs text-gray-400 line-through">楼 {item.price}</div>
                            </>
                          ) : (
                            <span className="font-bold text-red-600">¥ {item.price || "-"}</span>
                          )}
                        </td>
                        <td className="p-4">
                          <span className="dd-badge dd-badge-warning">{item.source}</span>
                        </td>
                        <td className="p-4 text-sm text-gray-500">
                          {item.crawled_at ? new Date(item.crawled_at).toLocaleString("zh-CN") : "-"}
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
                  <Send size={18} /> 閰嶇疆涓婃灦浠诲姟
                </h3>
                <button onClick={() => setShowPublish(false)} className="dd-close-button">x</button>
              </div>
              <div className="p-6 space-y-5">
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-3">Target platforms</label>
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
                            aria-label={`select platform ${p.code}`}
                            disabled={disabled}
                            checked={checked}
                            onChange={() => {
                              if (disabled) return;
                              setSelectedPlatforms(prev => {
                                const n = new Set(prev);
                                if (n.has(p.code)) n.delete(p.code);
                                else n.add(p.code);
                                return n;
                              });
                            }}
                            className="w-4 h-4 rounded text-blue-600"
                          />
                          {p.name}
                          {disabled && (
                            <span className="absolute right-0 top-0 bottom-0 bg-red-100 text-red-600 text-xs px-2 flex items-center font-bold">Not logged in</span>
                          )}
                        </label>
                      );
                    })}
                  </div>
                </div>
                {selectedPlatforms.has("doudian") && shopAccounts.length > 0 && (
                  <div>
                    <label className="block text-sm font-medium text-gray-700 mb-2">Doudian accounts</label>
                    <div className="flex flex-wrap gap-2">
                      {shopAccounts.map(s => {
                        const sel = effectiveSelectedAccountIds.has(s.id);
                        return (
                          <button
                            key={s.id}
                            aria-label={`toggle shop account ${s.id}`}
                            onClick={() => toggleShopAccount(s.id)}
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
                      <span className="text-sm font-medium text-gray-700">鑷姩瀹氫环</span>
                      <span className="text-xs text-gray-400">Apply pricing rules automatically.</span>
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
                      <span className="text-sm font-medium text-gray-700">鑷姩AI浼樺寲鏍囬</span>
                      <span className="text-xs text-gray-400">瑙嗚妯″瀷璇嗗埆鍟嗗搧鍚庢寜骞冲彴椋庢牸鏀瑰啓鏍囬</span>
                    </div>
                  </label>
                </div>
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-2">鎵ц璋冨害</label>
                  <div className="flex gap-3">
                    <select
                      value={scheduleMode}
                      onChange={e => setScheduleMode(e.target.value)}
                      className="dd-select w-1/2 px-4 text-sm"
                    >
                      <option value="immediate">绔嬪嵆涓婃灦</option>
                      <option value="once">瀹氭椂涓婃灦</option>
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
                <label className="flex items-center gap-3 cursor-pointer">
                  <input
                    type="checkbox"
                    aria-label="run upload in background"
                    checked={runInBackground}
                    onChange={e => setRunInBackground(e.target.checked)}
                    className="w-4 h-4 rounded text-blue-600"
                  />
                  <div className="flex flex-col">
                    <span className="text-sm font-medium text-gray-700">Background run</span>
                    <span className="text-xs text-gray-400">Use hidden Agent browser mode.</span>
                  </div>
                </label>
              </div>
              <div className="flex justify-end gap-3 border-t border-[rgba(199,210,254,0.55)] bg-white/70 px-6 py-4">
                <button onClick={() => setShowPublish(false)} className="dd-button-soft">鍙栨秷</button>
                <button
                  aria-label="confirm publish"
                  onClick={handlePublish}
                  disabled={selectedPlatforms.size === 0}
                  className="dd-button disabled:opacity-50"
                >
                  纭涓婃灦
                </button>
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
