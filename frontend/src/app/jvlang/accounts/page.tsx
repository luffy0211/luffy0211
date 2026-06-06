"use client";

import { useEffect, useMemo, useState } from "react";
import {
  Camera,
  ChevronDown,
  Loader2,
  RefreshCw,
  ShoppingCart,
  Store,
  Trash2,
  Video,
} from "lucide-react";
import { useQueries, useQueryClient } from "@tanstack/react-query";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Skeleton } from "@/components/ui/skeleton";
import { ConfirmDialog } from "@/components/shared/confirm-dialog";
import { EmptyState, ErrorState } from "@/components/jvlang/state-views";
import {
  usePlatforms,
  useTriggerLogin,
  useTriggerLogout,
} from "@/hooks/use-platforms";
import {
  useCreateShopAccount,
  useDeleteShopAccount,
  useLoginShopAccount,
  useLogoutShopAccount,
} from "@/hooks/use-shop-accounts";
import { useAgentStatus } from "@/hooks/use-devices";
import { useEffectiveAppConfig } from "@/hooks/use-app-config";
import { listShopAccounts, deleteVirtualAccount } from "@/lib/api/shop-accounts";
import { toast } from "@/lib/toast";
import { cn } from "@/lib/utils";
import type { AppConfigPlatform, ShopAccount } from "@/lib/types";

type Category = "全部" | "采集" | "上架" | "售后";

const PLATFORM_CONFIG: Record<
  string,
  {
    name: string;
    icon: React.ComponentType<{ className?: string }>;
    color: string;
    category: Exclude<Category, "全部">;
  }
> = {
  taobao: { name: "淘宝 / 天猫", icon: ShoppingCart, color: "bg-orange-500", category: "采集" },
  "3e3e": { name: "3e3e 网商园", icon: Store, color: "bg-blue-600", category: "采集" },
  shipinhao: { name: "视频号小店", icon: Store, color: "bg-green-500", category: "上架" },
  xhs: { name: "小红书", icon: Camera, color: "bg-red-600", category: "上架" },
  qianniu: { name: "千牛", icon: Store, color: "bg-orange-600", category: "上架" },
  doudian: { name: "抖店", icon: Video, color: "bg-slate-900", category: "售后" },
  pinduoduo: { name: "拼多多", icon: Store, color: "bg-red-500", category: "上架" },
};

const CATEGORIES: Category[] = ["全部", "采集", "上架", "售后"];

function platformCategory(platform: AppConfigPlatform): Exclude<Category, "全部"> {
  if (platform.category === "collect" || platform.category === "采集") return "采集";
  if (
    platform.category === "after_sale" ||
    platform.category === "售后" ||
    platform.capabilities.includes("after_sale")
  ) {
    return "售后";
  }
  return "上架";
}

export default function AccountsPage() {
  const qc = useQueryClient();
  const [category, setCategory] = useState<Category>("全部");
  const [expanded, setExpanded] = useState<Set<string>>(new Set());
  const {
    config: appConfig,
    isConfigReady,
    isLoading: appConfigLoading,
    isError: appConfigError,
    error: appConfigErr,
  } = useEffectiveAppConfig();
  const platformEntries = useMemo(
    () =>
      appConfig.platforms.filter(
        (platform) => platform.enabled && platform.visible && PLATFORM_CONFIG[platform.code],
      ),
    [appConfig.platforms],
  );
  const platformCodes = useMemo(() => {
    return platformEntries.map((platform) => platform.code);
  }, [platformEntries]);
  const canLoadPlatformStatus = Boolean(appConfig.features.platform_login);

  const {
    data: platforms,
    isLoading: platformsLoading,
    isError: platformsError,
    error: platformsErr,
    refetch: refetchPlatforms,
  } = usePlatforms(false, platformCodes, {
    enabled: isConfigReady && canLoadPlatformStatus,
  });
  const { data: agentStatus } = useAgentStatus();
  const agentOnline = agentStatus?.connected ?? false;

  const accountQueries = useQueries({
    queries: isConfigReady
      ? platformCodes.map((code) => ({
          queryKey: ["shop-accounts", code],
          queryFn: () => listShopAccounts(code),
          refetchInterval: 30_000,
        }))
      : [],
  });

  const accountsMap: Record<string, ShopAccount[]> = {};
  const accountLoadingMap: Record<string, boolean> = {};
  platformCodes.forEach((code, i) => {
    accountsMap[code] = accountQueries[i].data ?? [];
    accountLoadingMap[code] = accountQueries[i].isLoading || accountQueries[i].isFetching;
  });

  const accountsLoading = accountQueries.some((q) => q.isLoading);
  const accountsError = accountQueries.find((q) => q.isError)?.error;
  const loading = appConfigLoading || (canLoadPlatformStatus && platformsLoading) || accountsLoading;
  const platformStatusByCode = useMemo(() => {
    return new Map((platforms ?? []).map((platform) => [platform.code, platform]));
  }, [platforms]);

  function refresh() {
    if (canLoadPlatformStatus) refetchPlatforms();
    platformCodes.forEach((code) =>
      qc.invalidateQueries({ queryKey: ["shop-accounts", code] }),
    );
  }

  function toggleExpand(code: string) {
    setExpanded((p) => {
      const n = new Set(p);
      if (n.has(code)) n.delete(code);
      else n.add(code);
      return n;
    });
  }

  const displayPlatforms = platformEntries.filter(
    (platform) => category === "全部" || platformCategory(platform) === category,
  );

  return (
    <div className="space-y-5">
      {!agentOnline && (
        <Alert tone="warning">
          <AlertDescription>
            Agent 离线，登录扫码功能不可用。请到「设备管理」绑定 Agent。
          </AlertDescription>
        </Alert>
      )}

      <div className="flex items-center justify-between">
        <div className="inline-flex items-center gap-1 rounded-md bg-secondary p-1">
          {CATEGORIES.map((cat) => (
            <button
              key={cat}
              onClick={() => setCategory(cat)}
              className={cn(
                "px-3 py-1 rounded-sm text-xs font-medium transition-all",
                category === cat
                  ? "bg-card text-foreground shadow-card"
                  : "text-muted-foreground hover:text-foreground",
              )}
            >
              {cat}
            </button>
          ))}
        </div>
        <Button
          size="sm"
          variant="ghost"
          onClick={refresh}
          disabled={loading}
          className="text-xs text-slate-400 hover:text-slate-700"
        >
          <RefreshCw className={cn("h-3 w-3", loading && "animate-spin")} />
          刷新
        </Button>
      </div>

      {(appConfigError || (canLoadPlatformStatus && platformsError) || accountsError) && (
        <ErrorState
          title={appConfigError ? "客户项目配置加载失败" : "账号数据加载失败"}
          error={
            appConfigError
              ? appConfigErr
              : canLoadPlatformStatus && platformsError
                ? platformsErr
                : accountsError
          }
          className="min-h-16"
        />
      )}

      {loading && displayPlatforms.length === 0 ? (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          {Array.from({ length: 4 }).map((_, i) => (
            <Skeleton key={i} className="h-20" />
          ))}
        </div>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          {displayPlatforms.map((platform) => (
            <PlatformCard
              key={platform.code}
              code={platform.code}
              label={platform.label}
              accounts={accountsMap[platform.code] ?? []}
              accountLoading={accountLoadingMap[platform.code] ?? false}
              platformLoginActive={platformStatusByCode.get(platform.code)?.login_active ?? false}
              expanded={expanded.has(platform.code)}
              onToggle={() => toggleExpand(platform.code)}
              agentOnline={agentOnline}
            />
          ))}
        </div>
      )}

      {!loading && !platformsError && displayPlatforms.length === 0 && (
        <EmptyState title="该分类下暂无平台" description="切换分类或先到设备管理完成平台绑定。" />
      )}
    </div>
  );
}

function PlatformCard({
  code,
  label,
  accounts,
  accountLoading,
  platformLoginActive,
  expanded,
  onToggle,
  agentOnline,
}: {
  code: string;
  label: string;
  accounts: ShopAccount[];
  accountLoading: boolean;
  platformLoginActive: boolean;
  expanded: boolean;
  onToggle: () => void;
  agentOnline: boolean;
}) {
  const cfg = PLATFORM_CONFIG[code];
  const displayName = label || cfg.name;
  const Icon = cfg.icon;
  const activeCount = accounts.filter((a) => a.login_active).length;
  const hasLegacyPlatformLogin = !accountLoading && accounts.length === 0 && platformLoginActive;
  const hasAnyLogin = activeCount > 0 || hasLegacyPlatformLogin;
  const requiresAccountLogin = accounts.length > 0 && activeCount === 0;

  const triggerLogin = useTriggerLogin();
  const triggerLogout = useTriggerLogout();
  const [pollingPlatform, setPollingPlatform] = useState(false);
  const qc = useQueryClient();

  useEffect(() => {
    if (!pollingPlatform) return;
    let attempts = 0;
    const timer = setInterval(async () => {
      attempts++;
      try {
        const fresh = await qc.fetchQuery({
          queryKey: ["shop-accounts", code],
          queryFn: () => listShopAccounts(code),
        });
        const hasActive = fresh.some((a) => a.login_active);
        if (hasActive) {
          clearInterval(timer);
          setPollingPlatform(false);
          toast.success(`${displayName} 登录成功`);
          qc.invalidateQueries({ queryKey: ["platforms"] });
        } else if (attempts >= 40) {
          clearInterval(timer);
          setPollingPlatform(false);
        }
      } catch {
        if (attempts >= 40) { clearInterval(timer); setPollingPlatform(false); }
      }
    }, 3000);
    return () => clearInterval(timer);
  }, [pollingPlatform, qc, code, displayName]);

  async function platformLogin() {
    if (!agentOnline) return toast.error("Agent 未连接");
    try {
      await triggerLogin.mutateAsync(code);
      toast.success(`${displayName} 登录已启动`);
      setPollingPlatform(true);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "登录失败");
    }
  }

  async function platformLogout() {
    if (!agentOnline) return toast.error("Agent 未连接");
    try {
      await triggerLogout.mutateAsync(code);
      toast.success(`${displayName} 已全部退出`);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "退出失败");
    }
  }

  const isPlatformActing =
    (triggerLogin.isPending && triggerLogin.variables === code) ||
    (triggerLogout.isPending && triggerLogout.variables === code);

  return (
    <Card
      className={cn(
        "transition-all overflow-hidden h-fit",
        expanded && "ring-1 ring-brand-200",
      )}
    >
      <div
        className="p-3 cursor-pointer flex items-center justify-between select-none"
        onClick={onToggle}
      >
        <div className="flex items-center gap-3 min-w-0">
          <div
            className={cn(
              "h-8 w-8 rounded-md flex items-center justify-center text-white shrink-0",
              cfg.color,
            )}
          >
            <Icon className="h-4 w-4" />
          </div>
          <div className="min-w-0">
            <h3 className="text-sm font-semibold text-slate-800 truncate">{displayName}</h3>
            <div className="flex items-center gap-2 text-xs text-slate-400">
              <span>{accounts.length} 个店铺</span>
              {accountLoading && accounts.length === 0 ? (
                <span className="flex items-center gap-1 text-slate-400">
                  <Loader2 className="h-3 w-3 animate-spin" />
                  校验中
                </span>
              ) : hasAnyLogin ? (
                <span className="flex items-center gap-1 text-success">
                  <span className="h-1.5 w-1.5 rounded-full bg-green-500" />
                  {activeCount > 0 ? `${activeCount} 已登录` : "旧登录态"}
                </span>
              ) : accounts.length > 0 ? (
                <span className="flex items-center gap-1 text-slate-400">
                  <span className="h-1.5 w-1.5 rounded-full bg-red-400" />
                  未登录
                </span>
              ) : null}
            </div>
          </div>
        </div>
        <div className="flex items-center gap-1 shrink-0">
          {isPlatformActing ? (
            <Loader2 className="h-4 w-4 animate-spin text-slate-400" />
          ) : accountLoading && accounts.length === 0 ? (
            <Loader2 className="h-4 w-4 animate-spin text-slate-400" />
          ) : hasAnyLogin ? (
            <Button
              size="sm"
              variant="ghost"
              onClick={platformLogout}
              className="text-xs text-danger hover:text-danger hover:bg-danger-bg"
            >
              全部退出
            </Button>
          ) : requiresAccountLogin ? (
            <span className="text-xs text-slate-400 mr-1">选择店铺登录</span>
          ) : accounts.length === 0 ? (
            <span className="text-xs text-slate-400 mr-1">请先添加店铺</span>
          ) : (
            <Button size="sm" onClick={platformLogin} disabled={!agentOnline}>
              登录
            </Button>
          )}
          <ChevronDown
            className={cn(
              "h-4 w-4 text-slate-300 transition-transform",
              expanded && "rotate-180",
            )}
          />
        </div>
      </div>

      {expanded && (
        <div className="border-t border-border px-3 py-2 space-y-1.5">
          {accounts.length > 0 ? (
            accounts.map((acct) => (
              <ShopAccountRow
                key={acct.id}
                account={acct}
                platformCode={code}
                agentOnline={agentOnline}
              />
            ))
          ) : (
            <p className="text-xs text-slate-400 py-2">暂无店铺，在下方添加</p>
          )}
          <AddShopForm platformCode={code} />
        </div>
      )}
    </Card>
  );
}

function ShopAccountRow({
  account,
  platformCode,
  agentOnline,
}: {
  account: ShopAccount;
  platformCode: string;
  agentOnline: boolean;
}) {
  const qc = useQueryClient();
  const login = useLoginShopAccount();
  const logout = useLogoutShopAccount();
  const del = useDeleteShopAccount();
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [polling, setPolling] = useState(false);
  const [pollingCapability, setPollingCapability] = useState("");

  // poll login status after triggering login
  useEffect(() => {
    if (!polling) return;
    let attempts = 0;
    const timer = setInterval(async () => {
      attempts++;
      try {
        const fresh = await qc.fetchQuery({
          queryKey: ["shop-accounts", platformCode],
          queryFn: () => listShopAccounts(platformCode),
        });
        const target = fresh.find((a) => a.id === account.id);
        const capabilityActive = pollingCapability
          ? Boolean(target?.login_capabilities?.[pollingCapability])
          : Boolean(target?.login_active);
        if (capabilityActive) {
          clearInterval(timer);
          setPolling(false);
          setPollingCapability("");
          toast.success(`${account.account_name} 登录成功`);
        } else if (attempts >= 20) {
          clearInterval(timer);
          setPolling(false);
          setPollingCapability("");
        }
      } catch {
        // poll failure is non-critical; keep trying until max attempts
        if (attempts >= 20) {
          clearInterval(timer);
          setPolling(false);
          setPollingCapability("");
        }
      }
    }, 3000);
    return () => clearInterval(timer);
  }, [polling, pollingCapability, qc, platformCode, account.id, account.account_name]);

  async function handleLogin(capability = "listing") {
    if (!agentOnline) return toast.error("Agent 未连接");
    try {
      await login.mutateAsync({ id: account.id, capability });
      toast.success(`${account.account_name} 登录已启动，请在 Agent 端扫码`);
      setPollingCapability(capability);
      setPolling(true);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "登录失败");
    }
  }

  async function handleLogout() {
    if (!agentOnline) return toast.error("Agent 未连接");
    try {
      await logout.mutateAsync(account.id);
      toast.success(`${account.account_name} 已退出`);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "退出失败");
    }
  }

  const isVirtual = account.id === 0;
  const capabilities = account.login_capabilities ?? {};
  const capabilityList = account.supported_capabilities?.length
    ? account.supported_capabilities
    : ["listing"];
  const capabilityLabels = account.capability_labels ?? {};
  const activeCapabilities = capabilityList.filter((cap) => Boolean(capabilities[cap]));
  const capabilitySummary = capabilityList
    .map((cap) => `${capabilityLabels[cap] ?? cap}${capabilities[cap] ? "已登录" : "未登录"}`)
    .join(" · ");
  const loginStatusLabel: Record<string, string> = {
    starting: "启动登录中",
    waiting_scan: "等待扫码",
    verifying: "验证店铺中",
    saving: "保存登录态",
    duplicate: "重复店铺",
    mismatch: "店铺错配",
    failed: "登录失败",
    legacy_state: "旧登录态",
  };
  const visibleStatus = account.login_status ? loginStatusLabel[account.login_status] : "";
  const statusInProgress = ["starting", "waiting_scan", "verifying", "saving"].includes(account.login_status ?? "");
  const isActing =
    (login.isPending && login.variables?.id === account.id) ||
    (logout.isPending && logout.variables === account.id) ||
    polling ||
    statusInProgress;

  return (
    <div
      className={cn(
        "flex items-center justify-between rounded-md border px-2.5 py-1.5 text-sm",
        account.login_active
          ? "bg-success-bg border-green-100"
          : "bg-secondary/40 border-transparent hover:border-border",
      )}
    >
      <div className="min-w-0 flex-1">
        <div className="text-sm font-medium text-slate-700 truncate">
          {account.account_name}
          {isVirtual && (
            <span className="text-[10px] text-slate-400 ml-1">(state 文件)</span>
          )}
        </div>
        <div className="text-[11px]">
          {isActing ? (
            <span className="text-slate-400">处理中…</span>
          ) : visibleStatus && !account.login_active ? (
            <span className={cn(account.login_status === "failed" ? "text-danger" : "text-slate-400")}>
              {visibleStatus}{account.last_error ? `：${account.last_error}` : ""}
            </span>
          ) : capabilityList.length > 1 ? (
            <span className={cn(activeCapabilities.length > 0 ? "text-success font-medium" : "text-slate-400")}>
              {capabilitySummary}
            </span>
          ) : account.login_active ? (
            <span className="text-success font-medium">已登录</span>
          ) : (
            <span className="text-slate-400">未登录</span>
          )}
        </div>
      </div>
      <div className="flex items-center gap-1 shrink-0">
        {isVirtual ? (
          <Button
            size="sm"
            variant="ghost"
            onClick={async () => {
              if (!agentOnline) return toast.error("Agent 未连接");
              try {
                await deleteVirtualAccount(platformCode, account.account_name);
                toast.success(`已删除 ${account.account_name} 的 state 文件`);
                window.location.reload();
              } catch (err) {
                toast.error(err instanceof Error ? err.message : "删除失败");
              }
            }}
            className="text-slate-400 hover:text-danger hover:bg-danger-bg"
          >
            <Trash2 className="h-3 w-3" />
          </Button>
        ) : isActing ? (
          <Loader2 className="h-4 w-4 animate-spin text-slate-400" />
        ) : (
          <>
            {capabilityList.map((capabilityName) => (
              <Button
                key={capabilityName}
                size="sm"
                variant={capabilities[capabilityName] ? "outline" : "default"}
                onClick={() => handleLogin(capabilityName)}
                disabled={!agentOnline}
              >
                {capabilityLabels[capabilityName] ?? capabilityName}
              </Button>
            ))}
            {account.login_active && (
              <Button
                size="sm"
                variant="ghost"
                onClick={handleLogout}
                className="text-xs text-danger hover:text-danger hover:bg-danger-bg"
                disabled={!agentOnline}
              >
                退出
              </Button>
            )}
          </>
        )}
        {!isVirtual && (
          <Button
            size="sm"
            variant="ghost"
            onClick={() => setConfirmDelete(true)}
            className="text-slate-400 hover:text-danger hover:bg-danger-bg"
          >
            <Trash2 className="h-3 w-3" />
          </Button>
        )}
      </div>
      <ConfirmDialog
        open={confirmDelete}
        onOpenChange={setConfirmDelete}
        title={`删除店铺"${account.account_name}"？`}
        destructive
        confirmText="确认删除"
        loading={del.isPending}
        onConfirm={async () => {
          try {
            await del.mutateAsync(account.id);
            toast.success("已删除");
            setConfirmDelete(false);
          } catch (err) {
            toast.error(err instanceof Error ? err.message : "删除失败");
          }
        }}
      />
    </div>
  );
}

function AddShopForm({ platformCode }: { platformCode: string }) {
  const [name, setName] = useState("");
  const create = useCreateShopAccount();

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!name.trim()) return toast.error("请输入店铺名称");
    try {
      await create.mutateAsync({ code: platformCode, name: name.trim() });
      toast.success("店铺已添加");
      setName("");
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "添加失败");
    }
  }

  return (
    <form
      onSubmit={submit}
      className="flex gap-2 pt-2 border-t border-border"
    >
      <Input
        value={name}
        onChange={(e) => setName(e.target.value)}
        placeholder="输入店铺名称"
        className="h-7 text-xs"
      />
      <Button
        type="submit"
        size="sm"
        variant="outline"
        disabled={create.isPending}
        className="shrink-0"
      >
        添加
      </Button>
    </form>
  );
}
