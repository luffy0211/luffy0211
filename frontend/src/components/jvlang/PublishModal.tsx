import type { ShopAccount } from "@/lib/jvlang-api";

interface Props {
  show: boolean;
  accounts: ShopAccount[];
  selectedShopIds: Set<number>;
  autoPricing: boolean;
  autoTitle: boolean;
  scheduleMode: string;
  scheduledAt: string;
  selectedCount: number;
  onClose: () => void;
  onToggleShop: (id: number) => void;
  onAutoPricingChange: (v: boolean) => void;
  onAutoTitleChange: (v: boolean) => void;
  onScheduleModeChange: (v: string) => void;
  onScheduledAtChange: (v: string) => void;
  onSubmit: () => void;
}

const PLATFORM_NAMES: Record<string, string> = { shipinhao: "视频号", xhs: "小红书", doudian: "抖店", qianniu: "千牛" };
const SHOP_PLATFORMS = ["shipinhao", "xhs", "doudian", "qianniu"];

function CloudUploadIcon() {
  return <svg xmlns="http://www.w3.org/2000/svg" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" className="text-purple-500"><path d="M12 13v8"/><path d="m4 14.899A7 7 0 1 1 15.71 8h1.79a4.5 4.5 0 0 1 2.5 8.242"/><path d="m8 17 4-4 4 4"/></svg>;
}

export default function PublishModal({ show, accounts, selectedShopIds, autoPricing, autoTitle, scheduleMode, scheduledAt, selectedCount, onClose, onToggleShop, onAutoPricingChange, onAutoTitleChange, onScheduleModeChange, onScheduledAtChange, onSubmit }: Props) {
  if (!show) return null;
  return (
    <div className="dd-overlay fixed inset-0 z-50 flex items-center justify-center">
      <div className="dd-modal w-[500px] overflow-hidden">
        <div className="flex items-center justify-between border-b border-[rgba(199,210,254,0.55)] bg-gradient-to-r from-[rgba(65,88,208,0.07)] to-[rgba(200,80,192,0.06)] px-6 py-4">
          <h3 className="font-bold text-lg flex items-center gap-2">
            <CloudUploadIcon /> 配置上架任务
          </h3>
          <button onClick={onClose} className="dd-close-button">✕</button>
        </div>
        <div className="p-6 space-y-5">
          <div>
            <label className="block text-sm font-medium text-gray-700 mb-3">
              选择目标店铺 ({selectedShopIds.size} 个)
            </label>
            <div className="space-y-3 max-h-64 overflow-y-auto">
              {SHOP_PLATFORMS.map((code) => {
                const platformShops = accounts.filter((a) => a.platform_code === code);
                if (platformShops.length === 0) return null;
                return (
                  <div key={code}>
                    <div className="text-xs font-semibold text-neutral-400 mb-1.5 ml-1">{PLATFORM_NAMES[code] || code}</div>
                    <div className="space-y-1">
                      {platformShops.map((shop) => {
                        const checked = selectedShopIds.has(shop.id);
                        return (
                          <label
                            key={shop.id}
                            className={`flex items-center gap-3 px-3 py-2 rounded-lg border cursor-pointer transition-colors ${
                              !shop.login_active
                                ? 'border-neutral-100 bg-neutral-50/50 text-neutral-400 cursor-not-allowed'
                                : checked
                                  ? 'border-[rgba(117,106,255,0.5)] bg-[rgba(117,106,255,0.06)] text-[#4158d0]'
                                  : 'border-neutral-100 hover:bg-neutral-50 text-neutral-700'
                            }`}
                          >
                            <input
                              type="checkbox"
                              disabled={!shop.login_active}
                              checked={checked}
                              onChange={() => { if (shop.login_active) onToggleShop(shop.id); }}
                              className="w-4 h-4 rounded text-blue-600"
                            />
                            <span className="text-sm flex-1">{shop.account_name}</span>
                            <span className={`w-1.5 h-1.5 rounded-full ${shop.login_active ? 'bg-green-500' : 'bg-red-400'}`} title={shop.login_active ? '已登录' : '未登录'} />
                          </label>
                        );
                      })}
                    </div>
                  </div>
                );
              })}
              {accounts.length === 0 && (
                <p className="text-xs text-neutral-400 text-center py-4">暂无店铺，请先在上方添加并登录店铺</p>
              )}
            </div>
          </div>
          <div className="space-y-3">
            <label className="flex items-center gap-3 cursor-pointer">
              <input type="checkbox" checked={autoPricing} onChange={(e) => onAutoPricingChange(e.target.checked)} className="w-4 h-4 rounded text-blue-600" />
              <div className="flex flex-col">
                <span className="text-sm font-medium text-gray-700">自动定价</span>
                <span className="text-xs text-gray-400">按平台定价规则自动计算售价（.9尾数）</span>
              </div>
            </label>
            <label className="flex items-center gap-3 cursor-pointer">
              <input type="checkbox" checked={autoTitle} onChange={(e) => onAutoTitleChange(e.target.checked)} className="w-4 h-4 rounded text-blue-600" />
              <div className="flex flex-col">
                <span className="text-sm font-medium text-gray-700">自动AI优化标题</span>
                <span className="text-xs text-gray-400">视觉模型识别商品后按平台风格改写标题</span>
              </div>
            </label>
          </div>
          <div>
            <label className="block text-sm font-medium text-gray-700 mb-2">执行调度</label>
            <div className="flex gap-3">
              <select value={scheduleMode} onChange={(e) => onScheduleModeChange(e.target.value)} className="dd-select w-1/2 px-4 text-sm">
                <option value="immediate">立即上架</option>
                <option value="once">定时上架</option>
              </select>
              {scheduleMode === 'once' && (
                <input type="datetime-local" value={scheduledAt} onChange={(e) => onScheduledAtChange(e.target.value)} className="dd-input w-1/2 px-4 text-sm text-gray-600" />
              )}
            </div>
          </div>
        </div>
        <div className="flex justify-end gap-3 border-t border-[rgba(199,210,254,0.55)] bg-white/70 px-6 py-4">
          <button onClick={onClose} className="dd-button-soft">取消</button>
          <button onClick={onSubmit} disabled={selectedShopIds.size === 0} className="dd-button disabled:opacity-50">
            确认上架{selectedShopIds.size > 0 ? ` (${selectedShopIds.size} 个店铺)` : ''}
          </button>
        </div>
      </div>
    </div>
  );
}
