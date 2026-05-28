"use client";

import { useState } from "react";
import {
  CheckCircle2,
  Download,
  Loader2,
  Monitor,
  RefreshCw,
  Smartphone,
  Trash2,
  Wifi,
  WifiOff,
} from "lucide-react";
import { useQueryClient } from "@tanstack/react-query";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Badge } from "@/components/ui/badge";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Skeleton } from "@/components/ui/skeleton";
import { ConfirmDialog } from "@/components/shared/confirm-dialog";
import {
  useAgentStatus,
  useClaimDevice,
  useDeleteDevice,
  useDevices,
} from "@/hooks/use-devices";
import { AGENT_DOWNLOAD_URL } from "@/lib/constants";
import { formatDateTime } from "@/lib/format";
import { toast } from "@/lib/toast";

export default function PlatformsPage() {
  const qc = useQueryClient();
  const { data, isLoading } = useDevices();
  const { data: agentStatus } = useAgentStatus();
  const claim = useClaimDevice();
  const del = useDeleteDevice();
  const [code, setCode] = useState("");
  const [confirmId, setConfirmId] = useState<string | null>(null);
  const [claimMsg, setClaimMsg] = useState<{ ok: boolean; text: string } | null>(null);

  const agentOnline = agentStatus?.connected ?? false;

  async function handleClaim(e: React.FormEvent) {
    e.preventDefault();
    setClaimMsg(null);
    const trimmed = code.trim();
    if (trimmed.length < 4) return toast.error("请输入配对码");
    try {
      const res = await claim.mutateAsync(trimmed);
      setClaimMsg({
        ok: true,
        text: `已绑定「${res.machine_name || res.agent_id}」`,
      });
      toast.success(`已绑定 ${res.machine_name || res.agent_id}`);
      setCode("");
    } catch (err) {
      const msg = err instanceof Error ? err.message : "绑定失败";
      setClaimMsg({ ok: false, text: "配对码无效或已过期，请重试" });
      toast.error(msg);
    }
  }

  function refresh() {
    qc.invalidateQueries({ queryKey: ["devices"] });
    qc.invalidateQueries({ queryKey: ["agent"] });
  }

  return (
    <div className="space-y-5">
      <Alert tone="info">
        <AlertDescription>
          下载并启动 Agent 程序后，会显示一个 6–8 位配对码（如 <code>A3X9K2</code>）。
          在下方输入并绑定，即可让本账号使用该设备执行任务。
        </AlertDescription>
      </Alert>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center justify-between text-sm">
            <span className="flex items-center gap-2">
              <Smartphone className="h-4 w-4 text-brand-500" /> 设备状态
            </span>
            <div className="flex items-center gap-2">
              <Badge tone={agentOnline ? "success" : "warning"}>
                {agentOnline ? (
                  <>
                    <Wifi className="h-3 w-3" /> 本地代理已连接
                  </>
                ) : (
                  <>
                    <WifiOff className="h-3 w-3" /> 本地代理未连接
                  </>
                )}
              </Badge>
              <Button size="sm" variant="ghost" onClick={refresh}>
                <RefreshCw className="h-3 w-3" /> 刷新
              </Button>
              <Button size="sm" variant="outline" asChild>
                <a href={AGENT_DOWNLOAD_URL} download>
                  <Download className="h-3 w-3" /> 下载代理
                </a>
              </Button>
            </div>
          </CardTitle>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleClaim} className="space-y-2">
            <Label>配对码</Label>
            <div className="flex gap-2">
              <Input
                className="max-w-xs font-mono tracking-[0.3em] text-center uppercase"
                value={code}
                onChange={(e) => {
                  setClaimMsg(null);
                  setCode(
                    e.target.value
                      .toUpperCase()
                      .replace(/[^A-Z0-9]/g, "")
                      .slice(0, 8),
                  );
                }}
                placeholder="A3X9K2"
                maxLength={8}
              />
              <Button
                type="submit"
                size="sm"
                disabled={claim.isPending || code.length < 4}
              >
                {claim.isPending ? (
                  <Loader2 className="h-3 w-3 animate-spin" />
                ) : (
                  <CheckCircle2 className="h-3 w-3" />
                )}
                {claim.isPending ? "绑定中…" : "绑定"}
              </Button>
            </div>
            {claimMsg && (
              <div
                className={
                  claimMsg.ok
                    ? "text-xs text-success"
                    : "text-xs text-danger"
                }
              >
                {claimMsg.ok ? "✓ " : "✗ "}
                {claimMsg.text}
              </div>
            )}
          </form>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-sm">
            <Monitor className="h-4 w-4 text-brand-500" /> 已绑定设备
            <span className="text-xs text-slate-400 font-normal">
              ({data?.length ?? 0})
            </span>
          </CardTitle>
        </CardHeader>
        <CardContent>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Agent ID</TableHead>
                <TableHead>机器名</TableHead>
                <TableHead className="w-24">状态</TableHead>
                <TableHead className="w-44">绑定时间</TableHead>
                <TableHead className="w-20" />
              </TableRow>
            </TableHeader>
            <TableBody>
              {isLoading ? (
                <TableRow>
                  <TableCell colSpan={5}>
                    <Skeleton className="h-9" />
                  </TableCell>
                </TableRow>
              ) : (
                (data ?? []).map((d) => (
                  <TableRow key={d.agent_id}>
                    <TableCell className="font-mono text-xs text-slate-500 max-w-[200px] truncate">
                      {d.agent_id}
                    </TableCell>
                    <TableCell className="text-sm font-medium">
                      {d.machine_name || "—"}
                    </TableCell>
                    <TableCell>
                      <Badge tone={d.bound ? "success" : "muted"}>
                        {d.bound ? "已绑定" : "未绑定"}
                      </Badge>
                    </TableCell>
                    <TableCell className="text-xs text-slate-500">
                      {formatDateTime(d.bound_at)}
                    </TableCell>
                    <TableCell>
                      <Button
                        size="sm"
                        variant="ghost"
                        onClick={() => setConfirmId(d.agent_id)}
                        className="text-danger hover:text-danger hover:bg-danger-bg"
                      >
                        <Trash2 className="h-3 w-3" />
                      </Button>
                    </TableCell>
                  </TableRow>
                ))
              )}
              {!isLoading && (data?.length ?? 0) === 0 && (
                <TableRow>
                  <TableCell
                    colSpan={5}
                    className="h-24 text-center text-xs text-muted-foreground"
                  >
                    暂无设备
                  </TableCell>
                </TableRow>
              )}
            </TableBody>
          </Table>

          <ConfirmDialog
            open={confirmId !== null}
            onOpenChange={(v) => !v && setConfirmId(null)}
            title="解绑该设备？"
            description="解绑后该 Agent 将无法替本账号执行任务"
            destructive
            confirmText="解绑"
            loading={del.isPending}
            onConfirm={async () => {
              if (!confirmId) return;
              try {
                await del.mutateAsync(confirmId);
                toast.success("已解绑");
                setConfirmId(null);
              } catch (err) {
                toast.error(err instanceof Error ? err.message : "解绑失败");
              }
            }}
          />
        </CardContent>
      </Card>
    </div>
  );
}
