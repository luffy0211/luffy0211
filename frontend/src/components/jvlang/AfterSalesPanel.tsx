"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { Check, ChevronDown, Copy, FileDown, Loader2, Plus, QrCode, RefreshCw, Store, Trash2, Truck, XCircle } from "lucide-react";
import { toast } from "sonner";
import { getTasks, exportTracking, afterSaleQuery, getTask, cancelTask, batchDeleteTasks, getDevices, getShopAccounts, createShopAccount, deleteShopAccount, loginShopAccount, logoutShopAccount, type Task, type ShopAccount } from "@/lib/jvlang-api";

export default function AfterSalesPanel() {
  const [tasks, setTasks] = useState<Task[]>([]);
  const [expandedId, setExpandedId] = useState<number | null>(null);
  const [exporting, setExporting] = useState(false);
  const [copiedId, setCopiedId] = useState<number | null>(null);
  const [agentOnline, setAgentOnline] = useState(false);
  const [selected, setSelected] = useState<Set<number>>(new Set());

  // ── 多账号 ──
  const [accounts, setAccounts] = useState<ShopAccount[]>([]);
  const [selectedAccountId, setSelectedAccountId] = useState<number | null>(null);
  const [showManager, setShowManager] = useState(false);
  const [newAccountName, setNewAccountName] = useState("");
  const [loggingInId, setLoggingInId] = useState<number | null>(null);
  const [loggingOutId, setLoggingOutId] = useState<number | null>(null);
  const [showQrAccountId, setShowQrAccountId] = useState<number | null>(null);
  const [pollingLogin, setPollingLogin] = useState(false);

  const loadAccounts = useCallback(async () => {
    try {
      const { data } = await getShopAccounts("doudian");
      setAccounts(data);
    } catch { /* silent */ }
  }, []);

  useEffect(() => { loadAccounts(); }, [loadAccounts]);

  // 自动选中第一个已登录账号
  useEffect(() => {
    if (accounts.length === 0) { setSelectedAccountId(null); return; }
    if (selectedAccountId && accounts.find((a) => a.id === selectedAccountId)) return;
    const loggedIn = accounts.find((a) => a.login_active);
    setSelectedAccountId(loggedIn ? loggedIn.id : accounts[0].id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [accounts]);

  useEffect(() => {
    if (!pollingLogin || showQrAccountId === null) return;
    const timer = setInterval(async () => {
      try {
        const { data } = await getShopAccounts("doudian");
        setAccounts(data);
        const target = data.find((a) => a.id === showQrAccountId);
        if (target?.login_active) {
          setPollingLogin(false);
          setShowQrAccountId(null);
          toast.success(`${target.account_name} 登录成功`);
        }
      } catch { /* keep polling */ }
    }, 3000);
    return () => clearInterval(timer);
  }, [pollingLogin, showQrAccountId]);

  const handleAddAccount = async () => {
    const name = newAccountName.trim();
    if (!name) { toast.error("请输入店铺名称"); return; }
    try {
      await createShopAccount("doudian", name);
      toast.success("店铺已添加");
      setNewAccountName("");
      loadAccounts();
    } catch (err: unknown) { toast.error((err as Error).message || "添加失败"); }
  };

  const handleAccountLogin = async (id: number) => {
    const acct = accounts.find((a) => a.id === id);
    if (!acct) return;
    if (!agentOnline) { toast.error("代理未连接"); return; }
    setLoggingInId(id);
    setShowQrAccountId(id);
    setPollingLogin(true);
    try {
      await loginShopAccount(id);
    } catch (err: unknown) {
      toast.error((err as Error).message || "启动登录失败");
      setShowQrAccountId(null);
      setPollingLogin(false);
    } finally {
      setLoggingInId(null);
    }
  };

  const handleAccountLogout = async (id: number) => {
    if (!agentOnline) { toast.error("代理未连接"); return; }
    setLoggingOutId(id);
    try {
      await logoutShopAccount(id);
      toast.success("已退出登录");
      loadAccounts();
    } catch (err: unknown) { toast.error((err as Error).message || "退出失败"); }
    finally { setLoggingOutId(null); }
  };

  const handleDeleteAccount = async (id: number) => {
    const acct = accounts.find((a) => a.id === id);
    if (!confirm(`确认删除店铺"${acct?.account_name || id}"？`)) return;
    try {
      await deleteShopAccount(id);
      toast.success("已删除");
      if (selectedAccountId === id) setSelectedAccountId(null);
      loadAccounts();
    } catch (err: unknown) { toast.error((err as Error).message || "删除失败"); }
  };

  const load = useCallback(async () => {
    try {
      const [r1, r2] = await Promise.all([
        getTasks({ page_size: 50, type: "tracking-export" }),
        getTasks({ page_size: 50, type: "after-sale-query" }),
      ]);
      const all = [...(r1.data.items || []), ...(r2.data.items || [])];
      all.sort((a, b) => new Date(b.created_at).getTime() - new Date(a.created_at).getTime());
      setTasks(all.slice(0, 50));
    } catch { /* silent */ }
  }, []);

  const checkAgent = useCallback(async () => {
    try {
      const { data } = await getDevices();
      setAgentOnline(data.length > 0);
    } catch {
      setAgentOnline(false);
    }
  }, []);

  useEffect(() => { load(); checkAgent(); }, [load, checkAgent]);

  // 定期刷新 agent 在线状态（每 30 秒），防止状态过时
  useEffect(() => {
    const timer = setInterval(checkAgent, 30000);
    return () => clearInterval(timer);
  }, [checkAgent]);

  useEffect(() => {
    const hasRunning = tasks.some((t) => t.status === "running" || t.status === "pending");
    if (!hasRunning) return;
    const timer = setInterval(load, 5000);
    return () => clearInterval(timer);
  }, [tasks, load]);

  // ── 批量退款 ──
  const [querying, setQuerying] = useState(false);
  const [refundKeywords, setRefundKeywords] = useState("惠馨 王圣召 王亚威");
  const [showKeywordPopover, setShowKeywordPopover] = useState(false);
  const keywordList = refundKeywords.trim().split(/\s+/).filter(Boolean);

  const addKeyword = (kw: string) => {
    const trimmed = kw.trim();
    if (!trimmed) return;
    const words = refundKeywords.trim().split(/\s+/).filter(Boolean);
    if (!words.includes(trimmed)) words.push(trimmed);
    setRefundKeywords(words.join(" "));
  };

  const removeKeyword = (i: number) => {
    const words = refundKeywords.trim().split(/\s+/).filter(Boolean);
    words.splice(i, 1);
    setRefundKeywords(words.join(" "));
  };

  const handleAfterSaleQuery = async () => {
    let online = agentOnline;
    if (!online) {
      try {
        const { data } = await getDevices();
        online = data.length > 0;
        setAgentOnline(online);
      } catch {
        online = false;
      }
    }
    if (!online) {
      toast.error("代理未连接，请先启动 jvlang-agent.exe 并在设备管理页面完成配对");
      return;
    }
    const keywords = refundKeywords.trim().split(/\s+/).filter(Boolean);
    if (keywords.length === 0) {
      toast.error("请输入至少一个关键字");
      return;
    }
    setQuerying(true);
    try {
      const { data } = await afterSaleQuery({ keywords });
      if (data.status === "done") {
        setQuerying(false);
        load();
        toast.success("批量退款完成");
      } else {
        pollUntilDone(data.id, "refund");
        toast.success("批量退款任务已创建");
      }
    } catch (err: unknown) {
      toast.error((err as Error).message || "退款失败");
      setQuerying(false);
    }
  };

  const handleExport = async () => {
    // 重新检查代理状态（不依赖可能过期的 state）
    let online = agentOnline;
    if (!online) {
      try {
        const { data } = await getDevices();
        online = data.length > 0;
        setAgentOnline(online);
      } catch {
        online = false;
      }
    }
    if (!online) {
      toast.error("代理未连接，请先启动 jvlang-agent.exe 并在设备管理页面完成配对");
      return;
    }
    setExporting(true);
    try {
      const { data } = await exportTracking({ account_id: selectedAccountId ?? undefined });
      if (data.status === "done") {
        setExporting(false);
        load();
        toast.success("导出完成");
      } else {
        pollUntilDone(data.id, "export");
        toast.success("物流导出任务已创建");
      }
    } catch (err: unknown) {
      toast.error((err as Error).message || "导出失败");
      setExporting(false);
    }
  };

  const pollTimersRef = useRef<Set<ReturnType<typeof setInterval>>>(new Set());

  useEffect(() => {
    const timers = pollTimersRef.current;
    return () => { timers.forEach(clearInterval); timers.clear(); };
  }, []);

  const pollUntilDone = (taskId: number, type: "export" | "refund" = "export") => {
    const timer = setInterval(async () => {
      try {
        const { data } = await getTask(taskId);
        if (data.status === "done" || data.status === "failed") {
          clearInterval(timer);
          pollTimersRef.current.delete(timer);
          if (type === "refund") setQuerying(false);
          else setExporting(false);
          load();
          if (data.status === "done") toast.success(type === "refund" ? "批量退款完成" : "导出完成");
          else toast.error(type === "refund" ? "批量退款失败" : "导出失败");
        }
      } catch { /* keep polling */ }
    }, 3000);
    pollTimersRef.current.add(timer);
  };

  const handleCancel = async (id: number) => {
    if (!confirm("确定取消该任务？")) return;
    try { await cancelTask(id); toast.success("已取消"); load(); }
    catch (err: unknown) { toast.error((err as Error).message || "取消失败"); }
  };

  const toggleSelect = (id: number) => {
    setSelected((prev) => { const n = new Set(prev); n.has(id) ? n.delete(id) : n.add(id); return n; });
  };
  const toggleAll = () => {
    setSelected(selected.size === tasks.length && tasks.length > 0 ? new Set() : new Set(tasks.map((t) => t.id)));
  };

  const handleBatchDelete = async () => {
    if (selected.size === 0) return;
    if (!confirm(`确认删除 ${selected.size} 条导出记录？`)) return;
    try {
      await batchDeleteTasks(Array.from(selected));
      toast.success(`已删除 ${selected.size} 条记录`);
      setSelected(new Set());
      load();
    } catch (err: unknown) {
      toast.error((err as Error).message || "批量删除失败");
    }
  };

  const handleBatchExport = async () => {
    if (!agentOnline) { toast.error("代理未连接"); return; }
    const loggedIn = accounts.filter((a) => a.login_active);
    if (loggedIn.length === 0) { toast.error("没有已登录的店铺"); return; }
    if (!confirm(`将依次为 ${loggedIn.length} 个店铺导出物流单号，确认？`)) return;
    for (const acct of loggedIn) {
      try {
        await exportTracking({ account_id: acct.id });
        toast.success(`${acct.account_name} 导出任务已创建`);
      } catch (err: unknown) {
        toast.error(`${acct.account_name}: ${(err as Error).message || "导出失败"}`);
      }
    }
    load();
  };

  const statusBadge = (s: string) => {
    const map: Record<string, { label: string; cls: string }> = {
      pending: { label: "等待中", cls: "dd-badge-warning" },
      running: { label: "执行中", cls: "dd-badge-info" },
      done: { label: "已完成", cls: "dd-badge-success" },
      failed: { label: "失败", cls: "dd-badge-danger" },
      cancelled: { label: "已取消", cls: "dd-badge-muted" },
    };
    const b = map[s] || { label: s, cls: "" };
    return <span className={`dd-badge text-[11px] ${b.cls}`}>{b.label}</span>;
  };

  const parseResult = (resultJson: string) => {
    try { return JSON.parse(resultJson || "{}"); } catch { return {}; }
  };

  const getAccountName = useCallback((configJson: string): string => {
    try {
      const cfg = JSON.parse(configJson || "{}");
      const accountId = cfg.account_id;
      if (accountId == null) return "—";
      const acct = accounts.find((a) => a.id === accountId);
      return acct?.account_name || "—";
    } catch {
      return "—";
    }
  }, [accounts]);

  return (
    <div className="space-y-4 relative">

      {/* Floating batch action bar */}
      <div
        className={`fixed left-1/2 top-20 z-20 flex -translate-x-1/2 items-center gap-4 rounded-full border border-[rgba(199,210,254,0.7)] bg-white/90 px-5 py-3 text-neutral-800 shadow-[0_16px_42px_rgba(65,88,208,0.16)] backdrop-blur transition-all duration-300 ${
          selected.size > 0 ? "translate-y-0 opacity-100" : "pointer-events-none -translate-y-4 opacity-0"
        }`}
      >
        <span className="text-sm font-semibold">已选择 {selected.size} 项导出记录</span>
        <div className="h-4 w-px bg-indigo-100" />
        <button
          onClick={handleBatchDelete}
          className="dd-button-soft gap-1 !text-red-500 hover:!bg-red-50 transition-colors"
        >
          <Trash2 size={14} /> 批量删除
        </button>
      </div>

      {/* ── Agent 状态 + 操作按钮 ── */}
      <div className="flex items-center gap-2 flex-wrap">
        <span className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] ${
          agentOnline ? "bg-green-50 text-green-600" : "bg-red-50 text-red-400"
        }`}>
          <span className={`w-1.5 h-1.5 rounded-full ${agentOnline ? "bg-green-500" : "bg-red-300"}`} />
          {agentOnline ? "代理在线" : "代理离线"}
        </span>

        {/* 导出物流单号 */}
        <button onClick={handleExport} disabled={exporting || querying} className="dd-button text-xs gap-1.5 disabled:opacity-50">
          {exporting ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Truck className="w-3.5 h-3.5" />}
          {exporting ? "导出中..." : "导出物流单号"}
        </button>

        {/* 批量退款 */}
        <button onClick={handleAfterSaleQuery} disabled={exporting || querying} className="dd-button text-xs gap-1.5 disabled:opacity-50 shrink-0">
          {querying ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Store className="w-3.5 h-3.5" />}
          {querying ? "退款中..." : "批量退款"}
        </button>

        {/* 关键字管理 */}
        <div className="relative">
          <button
            onClick={() => setShowKeywordPopover(!showKeywordPopover)}
            className="dd-button-soft text-xs gap-1.5"
          >
            关键字 ({keywordList.length})
          </button>
          {showKeywordPopover && (
            <>
              <div className="fixed inset-0 z-30" onClick={() => setShowKeywordPopover(false)} />
              <div className="absolute top-full left-0 mt-1 z-40 w-64 rounded-xl border border-neutral-200 bg-white shadow-[0_16px_42px_rgba(0,0,0,0.12)] p-3">
                <div className="flex items-center gap-1 mb-2">
                  <input
                    type="text"
                    placeholder="输入关键字，回车添加"
                    className="flex-1 dd-input !py-1 text-xs"
                    onKeyDown={(e) => {
                      if (e.key === "Enter") {
                        e.preventDefault();
                        addKeyword((e.target as HTMLInputElement).value);
                        (e.target as HTMLInputElement).value = "";
                      }
                    }}
                  />
                </div>
                <div className="flex flex-wrap gap-1 min-h-[28px]">
                  {keywordList.length === 0 ? (
                    <span className="text-xs text-neutral-400 py-1">暂无关键字</span>
                  ) : (
                    keywordList.map((kw, i) => (
                      <span key={i} className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-red-50 border border-red-200 text-[11px] font-medium text-red-600">
                        {kw}
                        <button onClick={() => removeKeyword(i)} className="text-red-400 hover:text-red-600 leading-none">×</button>
                      </span>
                    ))
                  )}
                </div>
              </div>
            </>
          )}
        </div>

        {/* 店铺账号选择（导出多账号用） */}
        {accounts.length > 0 && (
          <>
            <span className="text-neutral-300 mx-1">|</span>
            <select
              value={selectedAccountId ?? ""}
              onChange={(e) => setSelectedAccountId(e.target.value ? Number(e.target.value) : null)}
              className="dd-input !w-auto !py-1 text-xs"
            >
              {accounts.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.account_name} {a.login_active ? "●" : "○"}
                </option>
              ))}
            </select>
            {accounts.filter((a) => a.login_active).length > 1 && (
              <button onClick={handleBatchExport} disabled={exporting} className="dd-button-soft text-xs gap-1.5">
                <Truck className="w-3.5 h-3.5" /> 全部导出
              </button>
            )}
          </>
        )}

        <button onClick={() => setShowManager(true)} className="dd-button-soft text-xs gap-1.5">
          <Plus className="w-3.5 h-3.5" />
          {accounts.length > 0 ? "管理店铺" : "添加店铺"}
        </button>

        <button
          onClick={() => setShowManager(!showManager)}
          className={`dd-button-soft text-xs gap-1 ${showManager ? "!bg-indigo-50 !text-indigo-600" : ""}`}
        >
          <Store className="w-3.5 h-3.5" />
          管理店铺{accounts.length > 0 ? ` (${accounts.length})` : ""}
        </button>
      </div>

      {/* ── 店铺管理面板 ── */}
      {showManager && (
        <div className="rounded-xl border border-neutral-100 bg-neutral-50/60 p-4 space-y-3">
          <div className="flex items-center gap-2">
            <input
              value={newAccountName}
              onChange={(e) => setNewAccountName(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && handleAddAccount()}
              placeholder="店铺名称，如：童装旗舰店"
              className="dd-input !py-1 text-xs flex-1"
              maxLength={50}
            />
            <button onClick={handleAddAccount} className="dd-button text-xs gap-1">
              <Plus className="w-3.5 h-3.5" /> 添加
            </button>
          </div>

          {accounts.length === 0 ? (
            <p className="text-xs text-neutral-400">暂无店铺账号，添加后可为每个店铺独立登录并导出物流</p>
          ) : (
            <div className="grid gap-2">
              {accounts.map((a) => (
                <div key={a.id} className="flex items-center justify-between rounded-lg border border-neutral-100 bg-white px-3 py-2">
                  <div className="flex items-center gap-2">
                    <Store className="w-3.5 h-3.5 text-neutral-400" />
                    <span className="text-sm font-medium text-neutral-700">{a.account_name}</span>
                    <span className={`w-1.5 h-1.5 rounded-full ${a.login_active ? "bg-green-500" : "bg-red-400"}`} />
                    <span className="text-[11px] text-neutral-400">{a.login_active ? "已登录" : "未登录"}</span>
                  </div>
                  <div className="flex items-center gap-1">
                    <button
                      onClick={() => handleAccountLogin(a.id)}
                      disabled={loggingInId === a.id || pollingLogin || !agentOnline}
                      className="dd-button-soft gap-1 !h-7 !min-h-7 !text-[11px] !px-2"
                      title={a.login_active ? "重新登录" : "扫码登录"}
                    >
                      {loggingInId === a.id ? (
                        <Loader2 className="w-3 h-3 animate-spin" />
                      ) : a.login_active ? (
                        <RefreshCw className="w-3 h-3" />
                      ) : (
                        <QrCode className="w-3 h-3" />
                      )}
                    </button>
                    {a.login_active && (
                      <button
                        onClick={() => handleAccountLogout(a.id)}
                        disabled={loggingOutId === a.id || !agentOnline}
                        className="dd-button-soft gap-1 !h-7 !min-h-7 !text-[11px] !px-2 !text-red-400 hover:!text-red-600"
                      >
                        {loggingOutId === a.id ? <Loader2 className="w-3 h-3 animate-spin" /> : <XCircle className="w-3 h-3" />}
                      </button>
                    )}
                    <button
                      onClick={() => handleDeleteAccount(a.id)}
                      className="text-[11px] text-neutral-300 hover:text-red-500 px-1"
                      title="删除店铺"
                    >
                      <Trash2 className="w-3 h-3" />
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* ── 扫码登录弹窗 ── */}
      {showQrAccountId !== null && (
        <div className="dd-overlay fixed inset-0 z-50 flex items-center justify-center">
          <div className="dd-modal w-[380px] overflow-hidden">
            <div className="flex items-center justify-between px-5 py-3 border-b border-neutral-100 bg-gradient-to-r from-[rgba(65,88,208,0.05)] to-[rgba(200,80,192,0.04)]">
              <h3 className="font-bold text-sm text-neutral-700">
                扫码登录 · {accounts.find((a) => a.id === showQrAccountId)?.account_name || ""}
              </h3>
              <button onClick={() => { setShowQrAccountId(null); setPollingLogin(false); }} className="text-neutral-400 hover:text-neutral-600">✕</button>
            </div>
            <div className="p-5 text-center space-y-3">
              <div className="h-36 w-36 mx-auto rounded-xl border-2 border-dashed border-neutral-200 flex items-center justify-center">
                <QrCode className="w-14 h-14 text-neutral-300" />
              </div>
              <p className="text-sm text-neutral-500">Edge 浏览器已弹出，请扫码登录</p>
              <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-blue-50 text-blue-600 text-xs">
                <Loader2 className="w-3 h-3 animate-spin" />
                等待扫码...
              </div>
            </div>
          </div>
        </div>
      )}

      <div className="dd-table">
        <table className="w-full text-sm">
          <thead>
            <tr>
              <th className="px-3 py-2 text-center w-8">
                <input type="checkbox" checked={selected.size === tasks.length && tasks.length > 0} onChange={toggleAll} className="w-4 h-4 rounded border-gray-300 text-blue-600 cursor-pointer" />
              </th>
              <th className="px-3 py-2 text-left w-8" />
              <th className="px-3 py-2 text-left">类型</th>
              <th className="px-3 py-2 text-left">店铺</th>
              <th className="px-3 py-2 text-left">状态</th>
              <th className="px-3 py-2 text-left">创建时间</th>
              <th className="px-3 py-2 text-left">结果</th>
              <th className="px-3 py-2 text-right">操作</th>
            </tr>
          </thead>
          <tbody>
            {tasks.length === 0 ? (
              <tr><td colSpan={8} className="px-3 py-10 text-center text-neutral-400 text-xs">暂无导出记录</td></tr>
            ) : tasks.map((task) => {
              const result = parseResult(task.result_json);
              const isRefund = task.type === "after-sale-query";
              const nums = result.tracking_numbers || [];
              const matched = result.matched || [];
              const trackingText = [...nums, "揽收"].join("\n");

              const handleCopy = async () => {
                if (isRefund) {
                  const text = matched.map((m: {keywords: string[], text: string}) =>
                    `#${m.index} [${m.keywords.join(",")}] ${m.text}`
                  ).join("\n");
                  await navigator.clipboard.writeText(text);
                } else {
                  await navigator.clipboard.writeText(trackingText);
                }
                setCopiedId(task.id);
                toast.success("已复制");
                setTimeout(() => setCopiedId(null), 1500);
              };

              const handleDownload = () => {
                const text = isRefund
                  ? matched.map((m: {keywords: string[], text: string}) =>
                      `#${m.index} [${m.keywords.join(",")}] ${m.text}`
                    ).join("\n\n")
                  : trackingText;
                const blob = new Blob([text], { type: "text/plain;charset=utf-8" });
                const url = URL.createObjectURL(blob);
                const a = document.createElement("a");
                a.href = url;
                a.download = `${isRefund ? "批量退款" : "物流单号"}_${task.id}_${new Date(task.created_at).toISOString().slice(0, 10)}.txt`;
                a.click();
                URL.revokeObjectURL(url);
              };

              return (
                <>
                  <tr key={task.id} className="cursor-pointer hover:bg-neutral-50" onClick={() => setExpandedId(expandedId === task.id ? null : task.id)}>
                    <td className="px-3 py-2 text-center" onClick={(e) => e.stopPropagation()}>
                      <input type="checkbox" checked={selected.has(task.id)} onChange={() => toggleSelect(task.id)} className="w-4 h-4 rounded border-gray-300 text-blue-600 cursor-pointer" />
                    </td>
                    <td className="px-3 py-2"><ChevronDown className={`w-3.5 h-3.5 transition ${expandedId === task.id ? "rotate-180" : ""}`} /></td>
                    <td className="px-3 py-2">
                      <span className={`dd-badge text-[11px] ${isRefund ? "dd-badge-danger" : "dd-badge-info"}`}>
                        {isRefund ? "批量退款" : "物流导出"}
                      </span>
                    </td>
                    <td className="px-3 py-2 text-xs text-neutral-600">{getAccountName(task.config_json)}</td>
                    <td className="px-3 py-2">{statusBadge(task.status)}</td>
                    <td className="px-3 py-2 text-xs text-neutral-500">{new Date(task.created_at).toLocaleString("zh-CN")}</td>
                    <td className="px-3 py-2 text-xs text-neutral-500">
                      {task.status === "done"
                        ? (isRefund ? `${matched.length} 条匹配` : `${nums.length} 条单号`)
                        : task.status === "failed" ? result.error || "失败" : "—"}
                    </td>
                    <td className="px-3 py-2 text-right">
                      {(task.status === "pending" || task.status === "running") && (
                        <button onClick={(e) => { e.stopPropagation(); handleCancel(task.id); }} className="text-[11px] text-red-500 hover:underline">取消</button>
                      )}
                    </td>
                  </tr>
                  {expandedId === task.id && (
                    <tr><td colSpan={8} className="px-6 py-2 bg-neutral-50 text-xs">
                      {task.status === "done" ? (
                        isRefund && matched.length > 0 ? (() => {
                            const kwCount: Record<string, number> = {};
                            matched.forEach((m: {keywords: string[]}) => m.keywords.forEach((kw: string) => kwCount[kw] = (kwCount[kw] || 0) + 1));
                            const kwStats = (result.keywords || []).map((kw: string) => `${kw}(${kwCount[kw] || 0}次)`).join(" / ");
                            return (
                          <div className="space-y-2">
                            <div className="flex items-center justify-between">
                              <span className="font-medium text-neutral-600">
                                已退款 {result.refunded || matched.length}/{matched.length} 条 · {kwStats}
                              </span>
                              <div className="flex gap-1.5">
                                <button onClick={handleCopy} className="dd-button-soft gap-1 !h-7 !min-h-7 !text-[11px] !px-2">
                                  {copiedId === task.id ? <Check size={12} /> : <Copy size={12} />}
                                  {copiedId === task.id ? "已复制" : "复制"}
                                </button>
                                <button onClick={handleDownload} className="dd-button gap-1 !h-7 !min-h-7 !text-[11px] !px-2">
                                  <FileDown size={12} /> 下载 TXT
                                </button>
                              </div>
                            </div>
                          </div>
                            );
                          })() : nums.length > 0 ? (
                          <div className="space-y-2">
                            <div className="flex items-center justify-between">
                              <span className="font-medium text-neutral-600">物流单号明细 · 共 {nums.length} 条 · 新增 {result.total_new || 0} 条</span>
                              <div className="flex gap-1.5">
                                <button onClick={handleCopy} className="dd-button-soft gap-1 !h-7 !min-h-7 !text-[11px] !px-2">
                                  {copiedId === task.id ? <Check size={12} /> : <Copy size={12} />}
                                  {copiedId === task.id ? "已复制" : "复制"}
                                </button>
                                <button onClick={handleDownload} className="dd-button gap-1 !h-7 !min-h-7 !text-[11px] !px-2">
                                  <FileDown size={12} /> 下载 TXT
                                </button>
                              </div>
                            </div>
                            <div className="grid grid-cols-3 gap-1.5">
                              {nums.map((num: string, i: number) => (
                                <div key={i} className="rounded border border-neutral-100 bg-white px-2.5 py-1 font-mono text-neutral-700">{num}</div>
                              ))}
                            </div>
                          </div>
                        ) : (
                          <span className="text-neutral-400">暂无明细{isRefund ? "（未匹配到关键字订单）" : ""}</span>
                        )
                      ) : task.status === "failed" ? (
                        <span className="text-red-400">{result.error || "执行失败"}</span>
                      ) : (
                        <span className="text-neutral-400">暂无明细</span>
                      )}
                    </td></tr>
                  )}
                </>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}
