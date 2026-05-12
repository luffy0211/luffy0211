"use client";

import { useCallback, useEffect, useState } from "react";
import { ChevronDown, RefreshCw, ShoppingCart, Video, Camera, Store, Loader2 } from "lucide-react";
import { toast } from "sonner";
import { getShopAccounts, getPlatforms, loginShopAccount, logoutShopAccount, createShopAccount, deleteShopAccount, triggerLogin, triggerLogout, type Platform } from "@/lib/jvlang-api";

interface ShopAccount {
  id: number;
  platform_code: string;
  account_name: string;
  login_active: boolean;
  last_login: string | null;
}

const PLATFORM_CONFIG: Record<string, {
  name: string;
  icon: typeof Store;
  color: string;
  shadow: string;
  category: string;
}> = {
  taobao:   { name: "淘宝 / 天猫", icon: ShoppingCart, color: "bg-orange-500", shadow: "shadow-orange-100", category: "采集" },
  "3e3e":   { name: "3e3e 网商园",  icon: Store,        color: "bg-blue-600",   shadow: "shadow-blue-100",   category: "采集" },
  shipinhao:{ name: "视频号小店",   icon: Store,        color: "bg-green-500",  shadow: "shadow-green-100",  category: "上架" },
  xhs:      { name: "小红书",       icon: Camera,       color: "bg-red-600",    shadow: "shadow-red-100",    category: "上架" },
  xhs_note: { name: "小红书笔记",   icon: Camera,       color: "bg-red-500",    shadow: "shadow-red-100",    category: "上架" },
  qianniu:  { name: "千牛",         icon: Store,        color: "bg-orange-600", shadow: "shadow-orange-100", category: "上架" },
  doudian:  { name: "抖店",         icon: Video,        color: "bg-slate-900",  shadow: "shadow-slate-200",  category: "售后" },
  pinduoduo:{ name: "拼多多",       icon: Store,        color: "bg-red-500",    shadow: "shadow-red-100",    category: "上架" },
};

const CATEGORIES = ["全部", "采集", "上架", "售后"];

export default function Accounts() {
  const [platforms, setPlatforms] = useState<Platform[]>([]);
  const [accounts, setAccounts] = useState<Record<string, ShopAccount[]>>({});
  const [category, setCategory] = useState("全部");
  const [expanded, setExpanded] = useState<Set<string>>(new Set());
  const [acting, setActing] = useState<string | null>(null);
  const [newShopName, setNewShopName] = useState<Record<string, string>>({});
  const [loading, setLoading] = useState(true);

  const loadPlatforms = useCallback(async () => {
    try {
      const { data } = await getPlatforms();
      setPlatforms(data);
    } catch { /* agent offline — keep last known state */ }
  }, []);

  const loadAccounts = useCallback(async () => {
    const codes = ["taobao", "doudian", "xhs", "xhs_note", "shipinhao", "qianniu", "3e3e", "pinduoduo"];
    const settled = await Promise.all(
      codes.map(async (code) => {
        try {
          const { data } = await getShopAccounts(code);
          return { code, data };
        } catch {
          return { code, data: [] as ShopAccount[] };
        }
      })
    );
    const map: Record<string, ShopAccount[]> = {};
    settled.forEach(({ code, data }) => { map[code] = data; });
    setAccounts(map);
  }, []);

  const refresh = useCallback(async () => {
    setLoading(true);
    await Promise.all([loadPlatforms(), loadAccounts()]);
    setLoading(false);
  }, [loadPlatforms, loadAccounts]);

  useEffect(() => { refresh(); }, [refresh]);

  /* ── Optimistic updaters ── */

  const setPlatformLogin = (code: string, active: boolean) => {
    setPlatforms(prev => prev.map(p => p.code === code ? { ...p, login_active: active } : p));
  };

  const setAccountLogin = (code: string, accountId: number, active: boolean) => {
    setAccounts(prev => {
      const list = prev[code] || [];
      return { ...prev, [code]: list.map(a => a.id === accountId ? { ...a, login_active: active } : a) };
    });
  };

  /* ── Actions ── */

  const handleAddShop = async (code: string) => {
    const name = (newShopName[code] || "").trim();
    if (!name) { toast.error("请输入店铺名称"); return; }
    try {
      await createShopAccount(code, name);
      toast.success("店铺已添加");
      setNewShopName(prev => ({ ...prev, [code]: "" }));
      await loadAccounts();
    } catch (err: unknown) { toast.error((err as Error).message || "添加失败"); }
  };

  const handleDeleteShop = async (id: number, code: string, name: string) => {
    if (!confirm(`确认删除店铺"${name}"？`)) return;
    try {
      await deleteShopAccount(id);
      toast.success("已删除");
      // optimistic: remove from local state
      setAccounts(prev => {
        const filtered = (prev[code] || []).filter(a => a.id !== id);
        return { ...prev, [code]: filtered };
      });
      // if no logged-in accounts remain, mark platform as inactive
      const remaining = (accounts[code] || []).filter(a => a.id !== id);
      if (!remaining.some(a => a.login_active)) setPlatformLogin(code, false);
    } catch { toast.error("删除失败"); }
  };

  const handleLogin = async (code: string, accountId: number, name: string) => {
    const key = `${code}-${accountId}`;
    setActing(key);
    try {
      await loginShopAccount(accountId);
      toast.success(`${name} 登录已启动，请在 agent 电脑上扫码`);
      // poll for login completion
      let attempts = 0;
      const poll = setInterval(async () => {
        attempts++;
        try {
          const { data } = await getShopAccounts(code);
          const acct = data.find((a: ShopAccount) => a.id === accountId);
          if (acct?.login_active) {
            clearInterval(poll);
            setAccountLogin(code, accountId, true);
            setPlatformLogin(code, true);
            setActing(null);
            toast.success(`${name} 登录成功`);
          } else if (attempts >= 20) {
            clearInterval(poll);
            setActing(null);
            await loadAccounts();
          }
        } catch { /* keep polling */ }
      }, 3000);
    } catch (err: unknown) {
      toast.error((err as Error).message || "登录失败");
      setActing(null);
    }
  };

  const handleLogout = async (code: string, accountId: number, name: string) => {
    const key = `${code}-${accountId}`;
    setActing(key);
    // optimistic: immediately mark logged out
    setAccountLogin(code, accountId, false);
    try {
      await logoutShopAccount(accountId);
      toast.success(`${name} 已退出`);
      await loadAccounts();
      // if no more logged-in accounts, update platform-level
      const freshList = accounts[code] || [];
      const stillActive = freshList.filter(a => a.id !== accountId).some(a => a.login_active);
      if (!stillActive) setPlatformLogin(code, false);
    } catch (err: unknown) {
      // rollback
      setAccountLogin(code, accountId, true);
      toast.error((err as Error).message || "退出失败");
    } finally {
      setActing(null);
    }
  };

  const handlePlatformLogout = async (code: string, name: string) => {
    setActing(`platform-${code}`);
    // optimistic: mark all accounts + platform as logged out
    setPlatformLogin(code, false);
    setAccounts(prev => ({
      ...prev,
      [code]: (prev[code] || []).map(a => ({ ...a, login_active: false })),
    }));
    try {
      await triggerLogout(code);
      toast.success(`${name} 已全部退出`);
      await refresh();
    } catch (err: unknown) {
      await refresh(); // rollback by refreshing from server
      toast.error((err as Error).message || "退出失败");
    } finally {
      setActing(null);
    }
  };

  const toggleExpand = (code: string) => {
    setExpanded(prev => {
      const next = new Set(prev);
      next.has(code) ? next.delete(code) : next.add(code);
      return next;
    });
  };

  const displayPlatforms = platforms
    .filter(p => PLATFORM_CONFIG[p.code])
    .filter(p => category === "全部" || PLATFORM_CONFIG[p.code].category === category);

  return (
    <div className="max-w-3xl mx-auto p-6 space-y-6">
      <div className="text-center">
        <h1 className="text-xl font-bold text-neutral-800">多平台账号管理</h1>
        <p className="text-neutral-500 text-sm mt-1">管理各平台店铺授权登录状态</p>
      </div>

      {/* Category tabs */}
      <div className="flex justify-center">
        <div className="flex gap-1 bg-neutral-100 rounded-xl p-1">
          {CATEGORIES.map(cat => (
            <button
              key={cat}
              onClick={() => setCategory(cat)}
              className={`px-4 py-1.5 rounded-lg text-sm font-medium transition-all ${
                category === cat ? "bg-white text-neutral-800 shadow-sm" : "text-neutral-500 hover:text-neutral-700"
              }`}
            >
              {cat}
            </button>
          ))}
        </div>
      </div>

      {/* Refresh */}
      <div className="flex justify-end">
        <button onClick={refresh} disabled={loading} className="inline-flex items-center gap-1.5 text-xs text-neutral-400 hover:text-neutral-600 disabled:opacity-50">
          <RefreshCw className={`w-3.5 h-3.5 ${loading ? "animate-spin" : ""}`} />
          刷新
        </button>
      </div>

      {/* Loading skeleton */}
      {loading && displayPlatforms.length === 0 && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
          {[1, 2, 3, 4].map(i => (
            <div key={i} className="bg-white rounded-2xl border border-neutral-200 p-4 animate-pulse">
              <div className="flex items-center gap-3">
                <div className="w-8 h-8 bg-neutral-200 rounded-lg" />
                <div className="space-y-2 flex-1">
                  <div className="h-3 bg-neutral-200 rounded w-20" />
                  <div className="h-2 bg-neutral-100 rounded w-12" />
                </div>
              </div>
            </div>
          ))}
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        {displayPlatforms.map(platform => {
          const cfg = PLATFORM_CONFIG[platform.code]!;
          const Icon = cfg.icon;
          const accts = accounts[platform.code] || [];
          const activeCount = accts.filter(a => a.login_active).length;
          const isExpanded = expanded.has(platform.code);

          return (
            <div
              key={platform.code}
              className={`bg-white rounded-2xl border border-neutral-200 shadow-sm transition-all duration-300 hover:shadow-md h-fit ${
                isExpanded ? "ring-1 ring-indigo-200" : ""
              }`}
            >
              {/* Platform header */}
              <div
                className="p-3 cursor-pointer flex items-center justify-between select-none"
                onClick={() => toggleExpand(platform.code)}
              >
                <div className="flex items-center gap-3">
                  <div className={`w-8 h-8 ${cfg.color} rounded-lg flex items-center justify-center text-white shadow ${cfg.shadow}`}>
                    <Icon className="w-4 h-4" />
                  </div>
                  <div>
                    <h3 className="font-bold text-sm text-neutral-800">{cfg.name}</h3>
                    <div className="flex items-center gap-2">
                      <span className="text-xs text-neutral-400">{accts.length} 个店铺</span>
                      {activeCount > 0 && <span className="w-1.5 h-1.5 bg-green-500 rounded-full" />}
                      {activeCount === 0 && accts.length > 0 && <span className="w-1.5 h-1.5 bg-red-400 rounded-full" />}
                    </div>
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  {acting === `platform-${platform.code}` ? (
                    <Loader2 className="w-4 h-4 animate-spin text-neutral-400" />
                  ) : activeCount > 0 ? (
                    <button
                      onClick={e => { e.stopPropagation(); handlePlatformLogout(platform.code, cfg.name); }}
                      className="text-xs text-red-400 hover:text-red-600 px-2"
                    >
                      全部退出
                    </button>
                  ) : accts.length === 0 ? (
                    <span className="text-xs text-neutral-400">请先添加店铺</span>
                  ) : (
                    <button
                      onClick={e => {
                        e.stopPropagation();
                        try { triggerLogin(platform.code); toast.success(`${cfg.name} 登录已启动`); } catch { toast.error("登录失败"); }
                      }}
                      className="text-xs bg-indigo-500 text-white px-3 py-1 rounded-lg hover:bg-indigo-600"
                    >
                      登录
                    </button>
                  )}
                  <ChevronDown className={`text-neutral-300 transition-transform duration-300 w-4 h-4 ${isExpanded ? "rotate-180" : ""}`} />
                </div>
              </div>

              {/* Expanded account list */}
              <div className={`overflow-y-auto transition-all duration-300 ${isExpanded ? "max-h-[260px]" : "max-h-0"}`}>
                <div className="px-3 pb-3 space-y-1.5">
                  {accts.length > 0 && (
                    <p className="text-xs text-neutral-400">{accts.length} 个店铺，{activeCount} 个已登录</p>
                  )}
                  {accts.length === 0 ? (
                    <p className="text-xs text-neutral-400 py-2">暂无店铺，请在下方添加</p>
                  ) : (
                    accts.map(acct => {
                      const isThisActing = acting === `${platform.code}-${acct.id}`;
                      return (
                        <div
                          key={acct.id}
                          className={`p-2 rounded-lg flex justify-between items-center border text-sm ${
                            acct.login_active ? "bg-green-50 border-green-100" : "bg-neutral-50 border-transparent hover:border-neutral-200"
                          }`}
                        >
                          <div className="min-w-0">
                            <p className="text-sm font-medium text-neutral-700 truncate">{acct.account_name}</p>
                            <p className="text-[11px]">
                              {isThisActing ? (
                                <span className="text-neutral-400">处理中...</span>
                              ) : acct.login_active ? (
                                <span className="text-green-600 font-medium">已登录</span>
                              ) : (
                                <span className="text-neutral-400">未登录</span>
                              )}
                            </p>
                          </div>
                          <div className="flex gap-2 items-center shrink-0">
                            {isThisActing ? (
                              <Loader2 className="w-4 h-4 animate-spin text-neutral-400" />
                            ) : acct.login_active ? (
                              <button
                                onClick={e => { e.stopPropagation(); handleLogout(platform.code, acct.id, acct.account_name); }}
                                className="text-xs text-red-500 hover:text-red-700"
                              >
                                退出
                              </button>
                            ) : (
                              <button
                                onClick={e => { e.stopPropagation(); handleLogin(platform.code, acct.id, acct.account_name); }}
                                className="text-xs bg-indigo-500 text-white px-3 py-1 rounded-lg hover:bg-indigo-600"
                              >
                                登录
                              </button>
                            )}
                            <button
                              onClick={e => { e.stopPropagation(); handleDeleteShop(acct.id, platform.code, acct.account_name); }}
                              className="text-xs text-neutral-400 hover:text-red-500"
                            >
                              删除
                            </button>
                          </div>
                        </div>
                      );
                    })
                  )}
                  {/* Add shop */}
                  <div className="flex gap-2 pt-2 border-t border-neutral-100">
                    <input
                      type="text"
                      value={newShopName[platform.code] || ""}
                      onChange={e => setNewShopName(prev => ({ ...prev, [platform.code]: e.target.value }))}
                      onKeyDown={e => e.key === "Enter" && handleAddShop(platform.code)}
                      placeholder="输入店铺名称"
                      className="flex-1 dd-input !py-1 text-xs"
                    />
                    <button onClick={() => handleAddShop(platform.code)} className="dd-button text-xs !py-1 shrink-0">
                      添加
                    </button>
                  </div>
                </div>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
