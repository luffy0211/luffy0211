import { Sparkles } from "lucide-react";

interface TitleResult {
  id: number;
  original: string;
  optimized: string;
  loading: boolean;
  error?: string;
}

interface Props {
  show: boolean;
  platform: string;
  results: TitleResult[];
  submitting: boolean;
  onClose: () => void;
  onPlatformChange: (platform: string) => void;
  onSubmit: () => void;
}

export default function TitleOptimizeModal({ show, platform, results, submitting, onClose, onPlatformChange, onSubmit }: Props) {
  if (!show) return null;
  return (
    <div className="dd-overlay fixed inset-0 z-50 flex items-center justify-center" onClick={onClose}>
      <div className="dd-modal flex max-h-[85vh] w-[640px] flex-col overflow-hidden" onClick={(e) => e.stopPropagation()}>
        <div className="flex shrink-0 items-center justify-between border-b border-[rgba(199,210,254,0.55)] bg-gradient-to-r from-[rgba(65,88,208,0.07)] to-[rgba(200,80,192,0.06)] px-6 py-4">
          <h3 className="font-bold text-lg flex items-center gap-2">
            <Sparkles size={20} className="text-purple-500" /> AI标题优化
          </h3>
          <button onClick={onClose} className="dd-close-button">✕</button>
        </div>
        <div className="p-6 space-y-4 overflow-y-auto">
          <div>
            <label className="block text-sm font-medium text-gray-700 mb-2">目标平台</label>
            <select value={platform} onChange={(e) => onPlatformChange(e.target.value)} className="dd-select w-full px-4 text-sm">
              <option value="xiaohongshu">小红书</option>
              <option value="doudian">抖音/抖店</option>
              <option value="qianniu">千牛/淘宝</option>
            </select>
            <p className="text-xs text-gray-400 mt-1">切换平台后需重新点击按钮生成</p>
          </div>
          {results.length > 0 && (
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-2">优化结果 ({results.length} 件)</label>
              <div className="max-h-96 overflow-y-auto space-y-3">
                {results.map((r) => (
                  <div key={r.id} className="rounded-xl border border-[rgba(199,210,254,0.5)] bg-white/70 p-4 space-y-2">
                    <div className="text-xs text-gray-400">原标题</div>
                    <div className="text-sm text-gray-600">{r.original || '(无标题)'}</div>
                    <div className="text-xs text-gray-400 mt-2">AI优化标题</div>
                    {r.loading ? (
                      <div className="flex items-center gap-2 text-sm text-purple-500">
                        <div className="h-4 w-4 animate-spin rounded-full border-2 border-purple-400 border-t-transparent" />
                        AI正在分析商品图片...
                      </div>
                    ) : r.optimized ? (
                      <div className="text-sm font-semibold text-purple-700">{r.optimized}</div>
                    ) : (
                      <div className="text-sm text-red-400">{r.error || '优化失败，请重试'}</div>
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
        <div className="flex shrink-0 justify-end gap-3 border-t border-[rgba(199,210,254,0.55)] bg-white/70 px-6 py-4">
          <button onClick={onClose} className="dd-button-soft">取消</button>
          <button onClick={onSubmit} disabled={results.every((r) => !r.optimized) || submitting} className="dd-button disabled:opacity-50">
            {submitting ? "应用中..." : "批量应用优化标题"}
          </button>
        </div>
      </div>
    </div>
  );
}
