"use client";

import { useCallback, useEffect, useState } from "react";
import { Check, ChevronDown, Copy, FileDown, Loader2, Truck, X, XCircle } from "lucide-react";
import { toast } from "sonner";
import { getTasks, exportTracking, getTask, cancelTask, getDevices, type Task } from "@/lib/luffy-api";
import PlatformLoginBar from "./PlatformLoginBar";

export default function AfterSalesPanel() {
  const [tasks, setTasks] = useState<Task[]>([]);
  const [expandedId, setExpandedId] = useState<number | null>(null);
  const [exporting, setExporting] = useState(false);
  const [copiedId, setCopiedId] = useState<number | null>(null);
  const [agentOnline, setAgentOnline] = useState(false);

  const load = useCallback(async () => {
    try {
      const { data } = await getTasks({ page_size: 50, type: "tracking-export" });
      setTasks(data.items || []);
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

  useEffect(() => {
    const hasRunning = tasks.some((t) => t.status === "running" || t.status === "pending");
    if (!hasRunning) return;
    const timer = setInterval(load, 5000);
    return () => clearInterval(timer);
  }, [tasks, load]);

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
      toast.error("代理未连接，请先启动 luffy-agent.exe 并在设备管理页面完成配对");
      return;
    }
    setExporting(true);
    try {
      const { data } = await exportTracking();
      if (data.status === "done") {
        load();
        toast.success("导出完成");
      } else {
        pollUntilDone(data.id);
        toast.success("物流导出任务已创建");
      }
    } catch (err: unknown) {
      toast.error((err as Error).message || "导出失败");
      setExporting(false);
    }
  };

  const pollUntilDone = (taskId: number) => {
    const timer = setInterval(async () => {
      try {
        const { data } = await getTask(taskId);
        if (data.status === "done" || data.status === "failed") {
          clearInterval(timer);
          setExporting(false);
          load();
          if (data.status === "done") toast.success("导出完成");
          else toast.error("导出失败");
        }
      } catch { /* keep polling */ }
    }, 3000);
  };

  const handleCancel = async (id: number) => {
    if (!confirm("确定取消该任务？")) return;
    try { await cancelTask(id); toast.success("已取消"); load(); }
    catch (err: unknown) { toast.error((err as Error).message || "取消失败"); }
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

  return (
    <div className="space-y-4">
      <PlatformLoginBar codes={["doudian"]} />

      <div className="flex items-center gap-2">
        <button onClick={handleExport} disabled={exporting} className="dd-button text-xs gap-1.5 disabled:opacity-50">
          {exporting ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Truck className="w-3.5 h-3.5" />}
          {exporting ? "导出中..." : "导出物流单号"}
        </button>
      </div>

      <div className="dd-table">
        <table className="w-full text-sm">
          <thead>
            <tr>
              <th className="px-3 py-2 text-left w-8" />
              <th className="px-3 py-2 text-left">类型</th>
              <th className="px-3 py-2 text-left">状态</th>
              <th className="px-3 py-2 text-left">创建时间</th>
              <th className="px-3 py-2 text-left">结果</th>
              <th className="px-3 py-2 text-right">操作</th>
            </tr>
          </thead>
          <tbody>
            {tasks.length === 0 ? (
              <tr><td colSpan={6} className="px-3 py-10 text-center text-neutral-400 text-xs">暂无导出记录</td></tr>
            ) : tasks.map((task) => {
              const result = parseResult(task.result_json);
              const nums = result.tracking_numbers || [];
              const trackingText = [...nums, "揽收"].join("\n");

              const handleCopy = async () => {
                await navigator.clipboard.writeText(trackingText);
                setCopiedId(task.id);
                toast.success("已复制");
                setTimeout(() => setCopiedId(null), 1500);
              };

              const handleDownload = () => {
                const blob = new Blob([trackingText], { type: "text/plain;charset=utf-8" });
                const url = URL.createObjectURL(blob);
                const a = document.createElement("a");
                a.href = url;
                a.download = `物流单号_${task.id}_${new Date(task.created_at).toISOString().slice(0, 10)}.txt`;
                a.click();
                URL.revokeObjectURL(url);
              };

              return (
                <>
                  <tr key={task.id} className="cursor-pointer hover:bg-neutral-50" onClick={() => setExpandedId(expandedId === task.id ? null : task.id)}>
                    <td className="px-3 py-2"><ChevronDown className={`w-3.5 h-3.5 transition ${expandedId === task.id ? "rotate-180" : ""}`} /></td>
                    <td className="px-3 py-2"><span className="dd-badge dd-badge-info text-[11px]">物流导出</span></td>
                    <td className="px-3 py-2">{statusBadge(task.status)}</td>
                    <td className="px-3 py-2 text-xs text-neutral-500">{new Date(task.created_at).toLocaleString("zh-CN")}</td>
                    <td className="px-3 py-2 text-xs text-neutral-500">
                      {task.status === "done" ? `${nums.length} 条单号` : task.status === "failed" ? result.error || "失败" : "—"}
                    </td>
                    <td className="px-3 py-2 text-right">
                      {(task.status === "pending" || task.status === "running") && (
                        <button onClick={(e) => { e.stopPropagation(); handleCancel(task.id); }} className="text-[11px] text-red-500 hover:underline">取消</button>
                      )}
                    </td>
                  </tr>
                  {expandedId === task.id && (
                    <tr><td colSpan={6} className="px-6 py-2 bg-neutral-50 text-xs">
                      {task.status === "done" && nums.length > 0 ? (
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
                      ) : task.status === "failed" ? (
                        <span className="text-red-400">{result.error || "导出失败"}</span>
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
