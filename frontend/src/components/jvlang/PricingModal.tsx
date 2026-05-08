import { DollarSign, Sparkles } from "lucide-react";
import type { PricingRule } from "@/lib/jvlang-api";

interface PreviewPrice {
  id: number;
  title: string;
  cost: string;
  sale: number;
}

interface Props {
  show: boolean;
  platform: string;
  rules: PricingRule[];
  previews: PreviewPrice[];
  submitting: boolean;
  onClose: () => void;
  onPlatformChange: (platform: string) => void;
  onCreateRule: () => void;
  onSubmit: () => void;
}

export default function PricingModal({ show, platform, rules, previews, submitting, onClose, onPlatformChange, onCreateRule, onSubmit }: Props) {
  if (!show) return null;
  const platformKey = platform || '';
  const rule = rules.find((r) => r.platform_code === platformKey) || rules.find((r) => r.platform_code === null);

  return (
    <div className="dd-overlay fixed inset-0 z-50 flex items-center justify-center" onClick={onClose}>
      <div className="dd-modal flex max-h-[80vh] w-[520px] flex-col overflow-hidden" onClick={(e) => e.stopPropagation()}>
        <div className="flex shrink-0 items-center justify-between border-b border-[rgba(199,210,254,0.55)] bg-gradient-to-r from-[rgba(65,88,208,0.07)] to-[rgba(200,80,192,0.06)] px-6 py-4">
          <h3 className="font-bold text-lg flex items-center gap-2">
            <DollarSign size={20} className="text-purple-500" /> 批量定价
          </h3>
          <button onClick={onClose} className="dd-close-button">✕</button>
        </div>
        <div className="p-6 space-y-4 overflow-y-auto">
          <div>
            <label className="block text-sm font-medium text-gray-700 mb-2">选择平台规则</label>
            <select value={platform} onChange={(e) => onPlatformChange(e.target.value)} className="dd-select w-full px-4 text-sm">
              <option value="">全局默认</option>
              {rules.filter((r) => r.platform_code).map((r) => (
                <option key={r.id} value={r.platform_code!}>{r.platform_code}</option>
              ))}
            </select>
          </div>
          {rule ? (
            <div className="dd-card p-3 space-y-1 text-sm">
              <div className="flex justify-between"><span className="text-gray-500">目标净利率</span><span className="font-semibold">{(rule.profit_rate * 100).toFixed(0)}%</span></div>
              <div className="flex justify-between"><span className="text-gray-500">平台扣点</span><span className="font-semibold">{(rule.fee_rate * 100).toFixed(1)}%</span></div>
              <div className="flex justify-between"><span className="text-gray-500">发货前退货率</span><span className="font-semibold">{(rule.pre_return_rate * 100).toFixed(0)}%</span></div>
              <div className="flex justify-between"><span className="text-gray-500">发货后退货率</span><span className="font-semibold">{(rule.post_return_rate * 100).toFixed(0)}%</span></div>
              <div className="flex justify-between"><span className="text-gray-500">运费+运费险</span><span className="font-semibold">¥{rule.shipping_cost.toFixed(1)}</span></div>
              <div className="flex justify-between"><span className="text-gray-500">支付手续费</span><span className="font-semibold">{(rule.payment_fee * 100).toFixed(1)}%</span></div>
              <div className="flex justify-between border-t border-[rgba(199,210,254,0.4)] pt-1">
                <span className="text-gray-500">成功率</span>
                <span className="font-semibold">{((1 - rule.pre_return_rate - rule.post_return_rate) * 100).toFixed(0)}%</span>
              </div>
            </div>
          ) : (
            <div className="dd-card p-4 space-y-2 text-sm">
              <p className="text-gray-500 text-center">尚未创建定价规则</p>
              <p className="text-xs text-gray-400 text-center">默认参数：净利率20% / 扣点5% / 发货前35%+发货后15% / 运费¥3.5</p>
              <button onClick={onCreateRule} className="dd-button w-full text-xs gap-1">
                <Sparkles size={14} /> 一键创建默认规则
              </button>
            </div>
          )}
          {previews.length > 0 && (
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-2">价格预览 ({previews.length} 件)</label>
              <div className="max-h-60 overflow-y-auto space-y-1">
                {previews.map((p) => (
                  <div key={p.id} className="flex items-center justify-between rounded-lg border border-[rgba(199,210,254,0.4)] bg-white/60 px-3 py-2 text-sm">
                    <span className="truncate flex-1 mr-2 text-gray-700">{p.title}</span>
                    <span className="text-gray-400 shrink-0">¥{p.cost}</span>
                    <span className="mx-2 text-gray-300">→</span>
                    <span className="font-bold text-red-600 shrink-0">¥{p.sale.toFixed(2)}</span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
        <div className="flex shrink-0 justify-end gap-3 border-t border-[rgba(199,210,254,0.55)] bg-white/70 px-6 py-4">
          <button onClick={onClose} className="dd-button-soft">取消</button>
          <button onClick={onSubmit} disabled={previews.length === 0 || submitting} className="dd-button disabled:opacity-50">
            {submitting ? "计算中..." : `确认定价 (${previews.length} 件)`}
          </button>
        </div>
      </div>
    </div>
  );
}
