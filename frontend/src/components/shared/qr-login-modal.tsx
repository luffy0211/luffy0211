"use client";

import { useEffect } from "react";
import { useQuery } from "@tanstack/react-query";
import { Loader2, QrCode } from "lucide-react";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { listShopAccounts } from "@/lib/api/shop-accounts";
import { toast } from "@/lib/toast";

interface Props {
  accountId: number | null;
  platformCode: string;
  capability?: string;
  onClose: () => void;
}

export function QrLoginModal({ accountId, platformCode, capability, onClose }: Props) {
  const open = accountId !== null;

  const { data } = useQuery({
    queryKey: ["shop-accounts", platformCode],
    queryFn: () => listShopAccounts(platformCode),
    enabled: open,
    refetchInterval: 3_000,
  });

  const target = data?.find((a) => a.id === accountId);
  const loginActive = capability
    ? Boolean(target?.login_capabilities?.[capability])
    : Boolean(target?.login_active);

  useEffect(() => {
    if (loginActive && target) {
      toast.success(`${target.account_name} 登录成功`);
      onClose();
    }
  }, [loginActive, target, onClose]);

  return (
    <Dialog
      open={open}
      onOpenChange={(v) => !v && onClose()}
    >
      <DialogContent className="max-w-sm">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <QrCode className="h-4 w-4 text-brand-500" /> 扫码登录
          </DialogTitle>
          <DialogDescription>
            请在 Agent 端打开的浏览器窗口中扫码完成登录
          </DialogDescription>
        </DialogHeader>

        <div className="py-8 flex flex-col items-center gap-3">
          <Loader2 className="h-8 w-8 animate-spin text-brand-500" />
          <div className="text-sm text-slate-700">{target?.account_name || "—"}</div>
          <div className="text-xs text-slate-400">等待扫码…</div>
        </div>

        <DialogFooter>
          <Button variant="outline" size="sm" onClick={onClose}>
            取消
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
