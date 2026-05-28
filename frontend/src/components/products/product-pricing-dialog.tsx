"use client";

import { useEffect, useMemo, useState } from "react";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Sparkles } from "lucide-react";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { ScrollArea } from "@/components/ui/scroll-area";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { listPricingRules, savePricingRule, applyPricing } from "@/lib/api/pricing";
import { toast } from "@/lib/toast";
import type { Product } from "@/lib/types";

interface Props {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  selectedProducts: Product[];
  onSuccess?: () => void;
}

const DEFAULT_RULE = {
  profit_rate: 0.2,
  fee_rate: 0.05,
  pre_return_rate: 0.35,
  post_return_rate: 0.15,
  shipping_cost: 3.5,
  payment_fee: 0.006,
};

export function ProductPricingDialog({
  open,
  onOpenChange,
  selectedProducts,
  onSuccess,
}: Props) {
  const qc = useQueryClient();
  const [platformCode, setPlatformCode] = useState<string>("default");
  const { data: rules } = useQuery({
    queryKey: ["pricing", "rules"],
    queryFn: () => listPricingRules(),
    enabled: open,
  });

  const create = useMutation({
    mutationFn: () =>
      savePricingRule({
        platform_code: platformCode === "default" ? null : platformCode,
        ...DEFAULT_RULE,
      }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["pricing"] }),
  });

  const apply = useMutation({
    mutationFn: () =>
      applyPricing({
        product_ids: selectedProducts.map((p) => p.id),
        platform_code: platformCode === "default" ? null : platformCode,
      }),
    onSuccess: (data) => {
      toast.success(`已更新 ${data.updated} 件商品售价`);
      qc.invalidateQueries({ queryKey: ["products"] });
      onOpenChange(false);
      onSuccess?.();
    },
    onError: (err) => toast.error(err instanceof Error ? err.message : "定价失败"),
  });

  const rule = useMemo(() => {
    if (!rules) return null;
    if (platformCode === "default") {
      return rules.find((r) => r.platform_code === null) ?? null;
    }
    return rules.find((r) => r.platform_code === platformCode) ?? null;
  }, [rules, platformCode]);

  const previews = useMemo(() => {
    if (!rule) return [];
    const successRate = 1 - rule.pre_return_rate - rule.post_return_rate;
    if (successRate <= 0) return [];
    const shippingTerm = rule.shipping_cost * (1 + rule.post_return_rate / successRate);
    const denom =
      1 -
      rule.fee_rate -
      rule.profit_rate -
      (rule.pre_return_rate / successRate) * rule.payment_fee;
    if (denom <= 0) return [];
    return selectedProducts.map((p) => {
      const cost = parseFloat(p.price || "0") / 10;
      const raw = (cost + shippingTerm) / denom;
      const sale = Math.max(0.9, Math.floor(raw) + 0.9);
      return {
        id: p.id,
        title: p.sale_title || p.title || "未命名",
        cost,
        sale,
      };
    });
  }, [rule, selectedProducts]);

  // re-trigger preview compute when dialog opens
  useEffect(() => {
    if (!open) setPlatformCode("default");
  }, [open]);

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-lg">
        <DialogHeader>
          <DialogTitle>批量定价</DialogTitle>
          <DialogDescription>
            按平台规则自动计算售价（.9 尾数），共 {selectedProducts.length} 件
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-4">
          <div>
            <Label>平台规则</Label>
            <Select value={platformCode} onValueChange={setPlatformCode}>
              <SelectTrigger className="mt-1.5">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="default">全局默认</SelectItem>
                {(rules || [])
                  .filter((r) => r.platform_code)
                  .map((r) => (
                    <SelectItem key={r.id} value={r.platform_code!}>
                      {r.platform_code}
                    </SelectItem>
                  ))}
              </SelectContent>
            </Select>
          </div>

          {rule ? (
            <div className="rounded-md border border-border bg-secondary/40 p-3 text-xs space-y-1">
              <RuleRow label="净利率" value={`${(rule.profit_rate * 100).toFixed(0)}%`} />
              <RuleRow label="平台扣点" value={`${(rule.fee_rate * 100).toFixed(1)}%`} />
              <RuleRow label="发货前退货率" value={`${(rule.pre_return_rate * 100).toFixed(0)}%`} />
              <RuleRow label="发货后退货率" value={`${(rule.post_return_rate * 100).toFixed(0)}%`} />
              <RuleRow label="运费+运费险" value={`¥${rule.shipping_cost.toFixed(1)}`} />
              <RuleRow label="支付手续费" value={`${(rule.payment_fee * 100).toFixed(1)}%`} />
            </div>
          ) : (
            <div className="rounded-md border border-dashed border-border p-4 text-center text-xs text-slate-500 space-y-2">
              <div>该平台尚未创建定价规则</div>
              <Button
                size="sm"
                variant="outline"
                onClick={() => create.mutate()}
                disabled={create.isPending}
              >
                <Sparkles className="h-3.5 w-3.5" />
                {create.isPending ? "创建中…" : "创建默认规则"}
              </Button>
            </div>
          )}

          {previews.length > 0 && (
            <div>
              <Label>价格预览</Label>
              <ScrollArea className="mt-1.5 h-48 rounded-md border border-border">
                <ul className="divide-y divide-border">
                  {previews.map((p) => (
                    <li key={p.id} className="flex items-center justify-between px-3 py-1.5 text-xs">
                      <span className="truncate flex-1 mr-2 text-slate-700">{p.title}</span>
                      <span className="text-slate-400">¥{p.cost.toFixed(2)}</span>
                      <span className="mx-2 text-slate-300">→</span>
                      <span className="font-semibold text-danger">¥{p.sale.toFixed(2)}</span>
                    </li>
                  ))}
                </ul>
              </ScrollArea>
            </div>
          )}
        </div>

        <DialogFooter>
          <Button variant="outline" size="sm" onClick={() => onOpenChange(false)}>
            取消
          </Button>
          <Button
            size="sm"
            onClick={() => apply.mutate()}
            disabled={previews.length === 0 || apply.isPending}
          >
            {apply.isPending ? "应用中…" : `确认定价 (${previews.length})`}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

function RuleRow({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex justify-between">
      <span className="text-slate-500">{label}</span>
      <span className="font-medium text-slate-700">{value}</span>
    </div>
  );
}
