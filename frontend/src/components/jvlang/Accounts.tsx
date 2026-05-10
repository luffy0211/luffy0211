"use client";

import { useCallback, useEffect, useState } from "react";
import { ChevronDown, RefreshCw, ShoppingCart, Video, Camera, Store } from "lucide-react";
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
  e3e3:     { name: "3e3e 网商园",  icon: Store,        color: "bg-blue-600",   shadow: "shadow-blue-100",   category: "采集" },
  "3e3e":   { name: "3e3e 网商园",  icon: Store,        color: "bg-blue-600",   shadow: "shadow-blue-100",   category: "采集" },
  shipinhao:{ name: "视频号小店",   icon: Store,        color: "bg-green-500",  shadow: "shadow-green-100",  category: "上架" },
  xhs:      { name: "小红书",       icon: Camera,       color: "bg-red-600",    shadow: "shadow-red-100",    category: "上架" },
  xhs_note: { name: "小红书笔记",   icon: Camera,       color: "bg-red-500",    shadow: "shadow-red-100",    category: "上架" },
  qianniu:  { name: "千牛",         icon: Store,        color: "bg-orange-600", shadow: "shadow-orange-100", category: "上架" },
  doudian:  { name: "抖店",         icon: Video,        color: "bg-slate-900",  shadow: "shadow-slate-200",  category: "售后" },
  pinduoduo:{ name: "拼多多",       icon: Store,        color: "bg-red-500",    shadow: "shadow-red-100",    category: "上架" },
};

const CATEGORIES = ["全部", "采集", "上架", "售后"];

function readCache<T>(key: string, fallback: T): T {
  if (typeof window === "undefined") return fallback;
  try {
    const raw = localStorage.getItem(key);
    return raw ? JSON.parse(raw) : fallback;
  } catch { return fallback; }
}

export default function Accounts() {
  const [platforms, setPlatforms] = useState<Platform[]>(() => readCache("jvlang_platforms_cache", []));
  const [accounts, setAccounts] = useState<Record<string, ShopAccount[]>>(() => readCache("jvlang_accounts_cache", {}));
  const [category, setCategory] = useState("全部");
  const [expanded, setExpanded] = useState<Set<string>>(new Set());
  const [acting, setActing] = useState<string | null>(null);
  const [newShopName, setNewShopName] = useState<Record<string, string>>({});

  const handleAddShop = async (platformCode: string) => {
    const name = (newShopName[platformCode] || "").trim();
    if (!name) { toast.error("请输入店铺名称"); return; }
    try {
      await createShopAccount(platformCode, name);
      toast.success("店铺已添加");
      setNewShopName((prev) => ({ ...prev, [platformCode]: "" }));
      loadAccounts();
    } catch (err: unknown) { toast.error((err as Error).message || "添加失败"); }
  };

  const handleDeleteShop = async (id: number, name: string) => {
    if (!confirm(`确认删除店铺"${name}"？`)) return;
    try { await deleteShopAccount(id); toast.success("已删除"); loadAccounts(); }
    catch { toast.error("删除失败"); }
  };

  const loadPlatforms = useCallback(async () => {
    try {
      const { data } = await getPlatforms();
      setPlatforms(data);
      localStorage.setItem("jvlang_platforms_cache", JSON.stringify(data));
    } catch { /* silent */ }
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
    localStorage.setItem("jvlang_accounts_cache", JSON.stringify(map));
  }, []);

  // 后台静默刷新数据（并行）
  useEffect(() => { Promise.all([loadPlatforms(), loadAccounts()]); }, [loadPlatforms, loadAccounts]);

  const toggleExpand = (code: string) => {
    setExpanded((prev) => {
      const next = new Set(prev);
      next.has(code) ? next.delete(code) : next.add(code);
      return next;
    });
  };

  const handleLogin = async (code: string, accountId: number, name: string) => {
    setActing(`${code}-${accountId}`);
    try {
      await loginShopAccount(accountId);
      toast.success(`${name} 登录已启动`);
      setTimeout(loadAccounts, 5000);
    } catch (err: unknown) {
      toast.error((err as Error).message || "登录失败");
    } finally {
      setActing(null);
    }
  };

  const handleLogout = async (code: string, accountId: number, name: string) => {
    setActing(`${code}-${accountId}`);
    try {
      await logoutShopAccount(accountId);
      toast.success(`${name} 已退出`);
      loadAccounts();
    } catch (err: unknown) {
      toast.error((err as Error).message || "退出失败");
    } finally {
      setActing(null);
    }
  };

  // 按分类筛选
  const displayPlatforms = platforms
    .filter((p) => PLATFORM_CONFIG[p.code])
    .filter((p) => category === "全部" || PLATFORM_CONFIG[p.code].category === category);

  return (
    <div className="max-w-3xl mx-auto p-6 space-y-6">
      <div className="text-center">
        <h1 className="text-xl font-bold text-neutral-800">多平台账号管理</h1>
        <p className="text-neutral-500 text-sm mt-1">管理各平台店铺授权登录状态</p>
      </div>

      {/* 分类标签 */}
      <div className="flex justify-center">
        <div className="flex gap-1 bg-neutral-100 rounded-xl p-1">
        {CATEGORIES.map((cat) => (
          <button
            key={cat}
            onClick={() => setCategory(cat)}
            className={`px-4 py-1.5 rounded-lg text-sm font-medium transition-all ${
              category === cat
                ? "bg-white text-neutral-800 shadow-sm"
                : "text-neutral-500 hover:text-neutral-700"
            }`}
          >
            {cat}
          </button>
        ))}
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        {displayPlatforms.map((platform) => {
          const cfg = PLATFORM_CONFIG[platform.code] || { name: platform.name, icon: Store, color: "bg-neutral-500", shadow: "" };
          const Icon = cfg.icon;
          const accts = accounts[platform.code] || [];
          const activeCount = accts.filter((a) => a.login_active).length;
          const isExpanded = expanded.has(platform.code);

          return (
            <div
              key={platform.code}
              className={`bg-white rounded-2xl border border-neutral-200 shadow-sm transition-all duration-300 hover:shadow-md h-fit ${isExpanded ? "ring-1 ring-indigo-200" : ""}`}
            >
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
                      {activeCount > 0 && (
                        <span className="w-1.5 h-1.5 bg-green-500 rounded-full" />
                      )}
                      {activeCount === 0 && accts.length > 0 && (
                        <span className="w-1.5 h-1.5 bg-red-400 rounded-full" />
                      )}
                    </div>
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  {platform.login_active ? (
                    <button
                      onClick={async (e) => {
                        e.stopPropagation();
                        try { await triggerLogout(platform.code); toast.success(`${cfg.name} 已退出`); loadPlatforms(); loadAccounts(); }
                        catch { toast.error("退出失败"); }
                      }}
                      className="text-xs text-red-400 hover:text-red-600 px-2"
                    >
                      退出
                    </button>
                  ) : accts.length === 0 ? (
                    <span className="text-xs text-neutral-400">请先添加店铺</span>
                  ) : (
                    <button
                      onClick={async (e) => {
                        e.stopPropagation();
                        try { await triggerLogin(platform.code); toast.success(`${cfg.name} 登录已启动`); }
                        catch { toast.error("登录失败"); }
                      }}
                      className="text-xs bg-indigo-500 text-white px-3 py-1 rounded-lg hover:bg-indigo-600"
                    >
                      登录
                    </button>
                  )}
                  <ChevronDown
                    className={`text-neutral-300 transition-transform duration-300 ${isExpanded ? "rotate-180" : ""}`}
                  />
                </div>
              </div>

              <div
                className={`overflow-y-auto transition-all duration-300 ${isExpanded ? "max-h-[240px]" : "max-h-0"}`}
              >
                <div className="px-3 pb-3 space-y-1.5">
                  {accts.length > 0 && (
                    <p className="text-xs text-neutral-400">{accts.length} 个店铺，{activeCount} 个已登录</p>
                  )}
                  {accts.length === 0 ? (
                    <p className="text-xs text-neutral-400 py-2">暂无店铺</p>
                  ) : (
                    accts.map((acct) => (
                      <div
                        key={acct.id}
                        className={`p-2 rounded-lg flex justify-between items-center border text-sm ${
                          acct.login_active
                            ? "bg-green-50 border-green-100"
                            : "bg-neutral-50 border-transparent hover:border-neutral-200"
                        }`}
                      >
                        <div>
                          <p className="text-sm font-medium text-neutral-700">{acct.account_name}</p>
                          <p className="text-[11px] text-neutral-400">
                            {acct.login_active ? "已登录" : "未登录"}
                            {acct.last_login ? ` · ${new Date(acct.last_login).toLocaleDateString("zh-CN")}` : ""}
                          </p>
                        </div>
                        <div className="flex gap-2 items-center">
                          {acct.login_active ? (
                            <button
                              onClick={(e) => { e.stopPropagation(); handleLogout(platform.code, acct.id, acct.account_name); }}
                              disabled={acting === `${platform.code}-${acct.id}`}
                              className="text-xs text-red-500 hover:text-red-700 disabled:opacity-50"
                            >
                              退出
                            </button>
                          ) : (
                            <button
                              onClick={(e) => { e.stopPropagation(); handleLogin(platform.code, acct.id, acct.account_name); }}
                              disabled={acting === `${platform.code}-${acct.id}`}
                              className="text-xs bg-indigo-500 text-white px-3 py-1 rounded-lg hover:bg-indigo-600 disabled:opacity-50"
                            >
                              {acting === `${platform.code}-${acct.id}` ? "登录中..." : "登录"}
                            </button>
                          )}
                          <button
                            onClick={(e) => { e.stopPropagation(); handleDeleteShop(acct.id, acct.account_name); }}
                            className="text-xs text-neutral-400 hover:text-red-500"
                          >
                            删除
                          </button>
                        </div>
                      </div>
                    ))
                  )}
                  {/* 添加店铺 */}
                  <div className="flex gap-2 pt-2 border-t border-neutral-100">
                    <input
                      type="text"
                      value={newShopName[platform.code] || ""}
                      onChange={(e) => setNewShopName((prev) => ({ ...prev, [platform.code]: e.target.value }))}
                      onKeyDown={(e) => e.key === "Enter" && handleAddShop(platform.code)}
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
