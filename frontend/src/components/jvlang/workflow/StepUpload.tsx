"use client";

import { useEffect, useState } from "react";
import { Send, Loader2, ArrowRight, Package, Store, CheckCircle2, X } from "lucide-react";
import { toast } from "sonner";
import { getProducts, getShopAccounts, getPlatforms, createUploadTask, getTasks, type Product, type ShopAccount, type Platform, type Task } from "@/lib/jvlang-api";

const PLATFORM_CODES = ["doudian", "xhs", "weixin", "shipinhao", "qianniu", "pinduoduo"] as const;

const PLATFORM_LABELS: Record<string, string> = {
  doudian: "抖店",
  xhs: "小红书",
  weixin: "微信小商店",
  shipinhao: "视频号",
  qianniu: "千牛",
  pinduoduo: "拼多多",
};

export default function StepUpload({ onDone }: { onDone: () => void }) {
  const [selectedIds, setSelectedIds] = useState<number[]>([]);
  const [products, setProducts] = useState<Product[]>([]);
  const [platforms, setPlatforms] = useState<Platform[]>([]);
  const [selectedPlatforms, setSelectedPlatforms] = useState<Set<string>>(new Set());
  const [platformAccounts, setPlatformAccounts] = useState<Record<string, ShopAccount[]>>({});
  const [accountIds, setAccountIds] = useState<Record<string, number>>({});
  const [uploading, setUploading] = useState(false);
  const [uploadTask, setUploadTask] = useState<Task | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const raw = sessionStorage.getItem("workflow_selected");
    const ids: number[] = raw ? JSON.parse(raw) : [];
    setSelectedIds(ids);

    if (ids.length > 0) {
      getProducts({ page_size: ids.length > 100 ? ids.length : 100 })
        .then(r => setProducts(r.data.items.filter(p => ids.includes(p.id))))
        .catch(() => {})
        .finally(() => setLoading(false));
    } else {
      setLoading(false);
    }

    getPlatforms().then(r => setPlatforms(r.data || [])).catch(() => {});

    // Load shop accounts for all 5 platforms
    PLATFORM_CODES.forEach(code => {
      getShopAccounts(code).then(r => {
        const accounts = r.data || [];
        setPlatformAccounts(prev => ({ ...prev, [code]: accounts }));
        if (accounts.length > 0) {
          setAccountIds(prev => ({ ...prev, [code]: accounts[0].id }));
        }
      }).catch(() => {});
    });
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
    if (selectedPlatforms.size === 0) { toast.error("请至少选择一个平台"); return; }

    const platformList = [...selectedPlatforms];
    // Check that selected platforms have accounts
    const missingAccounts = platformList.filter(p => platformAccounts[p]?.length > 0 && !accountIds[p]);
    if (missingAccounts.length > 0) {
      toast.error(`${missingAccounts.map(p => PLATFORM_LABELS[p]).join("、")} 未选择店铺`);
      return;
    }

    // Only include platforms that have accounts selected
    const validAccountIds: Record<string, number> = {};
    for (const p of platformList) {
      if (accountIds[p]) validAccountIds[p] = accountIds[p];
    }

    setUploading(true);
    try {
      const { data } = await createUploadTask({
        product_ids: selectedIds,
        platforms: platformList,
        account_ids: Object.keys(validAccountIds).length > 0 ? validAccountIds : undefined,
      });
      setUploadTask(data);
      toast.success(`上架任务已创建 #${data.id}`);
    } catch (e: any) {
      toast.error(e.message || "创建失败");
    } finally {
      setUploading(false);
    }
  };

  const togglePlatform = (code: string) => {
    setSelectedPlatforms(prev => {
      const n = new Set(prev);
      n.has(code) ? n.delete(code) : n.add(code);
      return n;
    });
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

  const getPlatformLoginStatus = (code: string) => {
    return platforms.find(p => p.code === code);
  };

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-base font-bold text-neutral-800 flex items-center gap-2">
            <Send className="w-5 h-5 text-[#4158d0]" />
            第三步：上架
          </h2>
          <p className="text-xs text-neutral-500 mt-0.5">勾选目标平台和店铺，一键上架到多平台</p>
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
            {uploading ? "创建中..." : "一键上架"}
          </button>
        </div>
      </div>

      {/* Platform selection — always visible */}
      <div className="dd-panel p-4">
        <h3 className="text-sm font-semibold text-neutral-700 mb-3 flex items-center gap-2">
          <Store className="w-4 h-4" />
          目标平台与店铺
        </h3>

        <div className="grid grid-cols-2 md:grid-cols-3 gap-3 mb-4">
          {PLATFORM_CODES.map(code => {
            const p = getPlatformLoginStatus(code);
            const disabled = !p?.login_active;
            const checked = selectedPlatforms.has(code);
            return (
              <label
                key={code}
                className={`relative flex items-center gap-2 rounded-xl border p-3 text-sm font-medium transition-colors ${
                  disabled
                    ? "cursor-not-allowed border-neutral-200 bg-neutral-50 text-neutral-400"
                    : checked
                      ? "cursor-pointer border-[rgba(117,106,255,0.5)] bg-[rgba(117,106,255,0.08)] text-[#4158d0]"
                      : "cursor-pointer border-neutral-200 bg-white hover:bg-[rgba(65,88,208,0.04)]"
                }`}
              >
                <input
                  type="checkbox"
                  disabled={disabled}
                  checked={checked}
                  onChange={() => { if (!disabled) togglePlatform(code); }}
                  className="w-4 h-4 rounded text-blue-600"
                />
                {PLATFORM_LABELS[code] || code}
                {disabled && (
                  <span className="absolute -top-0.5 -right-0.5 text-[9px] bg-red-500 text-white px-1.5 py-0.5 rounded-full font-bold">未登录</span>
                )}
              </label>
            );
          })}
        </div>

        {/* Per-platform account selectors */}
        {PLATFORM_CODES.filter(c => selectedPlatforms.has(c) && platformAccounts[c]?.length > 0).map(code => {
          const accounts = platformAccounts[code] || [];
          return (
            <div key={code} className="mb-3 last:mb-0">
              <label className="block text-xs font-medium text-neutral-600 mb-1.5">
                {PLATFORM_LABELS[code]} 店铺
              </label>
              <select
                value={accountIds[code] ?? ""}
                onChange={e => setAccountIds(prev => ({ ...prev, [code]: Number(e.target.value) }))}
                className="dd-input px-3 py-1.5 text-sm w-full max-w-xs"
              >
                {accounts.map(a => (
                  <option key={a.id} value={a.id}>{a.account_name}</option>
                ))}
              </select>
            </div>
          );
        })}

        {/* Platforms with no accounts */}
        {PLATFORM_CODES.filter(c => selectedPlatforms.has(c) && platformAccounts[c]?.length === 0).length > 0 && (
          <p className="text-xs text-amber-600 mt-2">
            部分平台暂无店铺账号，上架时将使用默认登录态。
          </p>
        )}
      </div>

      {loading ? (
        <div className="dd-panel p-8 text-center text-sm text-neutral-400">
          <Loader2 className="w-5 h-5 animate-spin mx-auto mb-2" />加载商品...
        </div>
      ) : products.length === 0 ? (
        <div className="dd-panel p-10 text-center space-y-3">
          <Package className="w-10 h-10 text-neutral-300 mx-auto" />
          <p className="text-sm text-neutral-500">还没有选择商品</p>
          <p className="text-xs text-neutral-400">请先在「审核」步骤勾选要上架的商品</p>
        </div>
      ) : (
        <>
          {/* Product list */}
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
        </>
      )}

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
              <X className="w-4 h-4 text-red-500" />
            )}
            <div>
              <p className="text-sm font-semibold">
                上架任务 #{uploadTask.id} — {statusBadge(uploadTask.status)}
              </p>
              <p className="text-xs text-neutral-500 mt-0.5">
                {uploadTask.status === "done"
                  ? "上架完成！进入下一步查看监控。"
                  : uploadTask.status === "failed"
                  ? `失败: ${uploadTask.result_json || "未知错误"}`
                  : "正在通过本地 Agent 上架商品..."}
              </p>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
