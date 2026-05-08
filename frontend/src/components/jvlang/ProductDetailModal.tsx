import { ImageIcon, Palette, ShieldCheck, Shirt, Sparkles, Sun, Tag, Ruler } from "lucide-react";
import type { Product } from "@/lib/jvlang-api";

interface Props {
  product: Product;
  onClose: () => void;
}

export default function ProductDetailModal({ product, onClose }: Props) {
  return (
    <div className="dd-overlay fixed inset-0 z-50 flex items-center justify-center" onClick={onClose}>
      <div className="dd-modal flex max-h-[85vh] w-[600px] flex-col overflow-hidden" onClick={(e) => e.stopPropagation()}>
        <div className="flex shrink-0 items-center justify-between border-b border-[rgba(199,210,254,0.55)] bg-gradient-to-r from-[rgba(65,88,208,0.07)] to-[rgba(200,80,192,0.06)] px-6 py-4">
          <h3 className="font-bold text-lg truncate pr-4">{product.sale_title || product.title || '未命名商品'}</h3>
          <button onClick={onClose} className="dd-close-button shrink-0">✕</button>
        </div>
        <div className="p-6 space-y-5 overflow-y-auto">
          <div className="grid grid-cols-2 gap-3 text-sm">
            <div className="flex items-center gap-2">
              <span className="text-gray-500">成本价</span>
              <span className="text-gray-700">{product.price || '—'}</span>
            </div>
            {product.sale_price && (
              <div className="flex items-center gap-2">
                <span className="text-gray-500">售价</span>
                <span className="text-red-600 font-semibold text-base">¥ {product.sale_price}</span>
              </div>
            )}
            {product.sale_title && (
              <div className="col-span-2 flex items-center gap-2">
                <span className="text-gray-500 shrink-0">优化标题</span>
                <span className="text-blue-600 text-sm">{product.sale_title}</span>
              </div>
            )}
            <div className="flex items-center gap-2">
              <span className="text-gray-500">来源</span>
              <span className="dd-badge dd-badge-warning py-0.5">{product.source}</span>
            </div>
            <div className="flex items-center gap-2">
              <span className="text-gray-500">状态</span>
              <span className="dd-badge dd-badge-info py-0.5">{product.status}</span>
            </div>
            <div className="flex items-center gap-2">
              <span className="text-gray-500">采集时间</span>
              <span className="text-gray-700">{product.crawled_at ? new Date(product.crawled_at).toLocaleString('zh-CN') : '—'}</span>
            </div>
          </div>
          {product.url && (
            <div className="text-sm">
              <span className="text-gray-500 mr-2">商品链接</span>
              <a href={product.url} target="_blank" rel="noreferrer" className="text-blue-600 hover:underline break-all">{product.url.length > 80 ? product.url.slice(0, 80) + '...' : product.url}</a>
            </div>
          )}

          <div>
            <h4 className="mb-3 text-sm font-bold text-neutral-700">图片统计</h4>
            <div className="grid grid-cols-2 gap-3">
              <div className="dd-card flex items-center gap-3 p-3">
                <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br from-[rgba(65,88,208,0.14)] to-[rgba(200,80,192,0.14)]">
                  <ImageIcon size={20} className="text-blue-600" />
                </div>
                <div>
                  <div className="text-xs text-gray-500">主图</div>
                  <div className="text-lg font-bold text-gray-800">{countImages(product.main_images)} <span className="text-sm font-normal text-gray-500">张</span></div>
                </div>
              </div>
              <div className="dd-card flex items-center gap-3 p-3">
                <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br from-[rgba(65,88,208,0.14)] to-[rgba(200,80,192,0.14)]">
                  <Palette size={20} className="text-purple-600" />
                </div>
                <div>
                  <div className="text-xs text-gray-500">SKU图</div>
                  <div className="text-lg font-bold text-gray-800">{countImages(product.sku_images)} <span className="text-sm font-normal text-gray-500">张</span></div>
                </div>
              </div>
            </div>
          </div>

          <div>
            <h4 className="mb-3 text-sm font-bold text-neutral-700">商品属性</h4>
            <div className="grid grid-cols-2 gap-2">
              {([
                { icon: Sparkles, label: '风格', value: product.style },
                { icon: Palette, label: '颜色分类', value: product.color },
                { icon: Sun, label: '适用季节', value: product.season },
                { icon: Shirt, label: '面料', value: product.fabric },
                { icon: Tag, label: '材质成分', value: product.material },
                { icon: ShieldCheck, label: '安全等级', value: product.safety_level },
                { icon: Ruler, label: '身高', value: product.height },
                { icon: Tag, label: '适用性别', value: product.gender },
              ] as const).map(({ icon: Icon, label, value }) => (
                <div key={label} className="flex items-center gap-2 rounded-xl border border-[rgba(199,210,254,0.45)] bg-white/70 p-2 text-sm">
                  <Icon size={14} className="shrink-0 text-[#756aff]" />
                  <span className="text-gray-500 shrink-0">{label}</span>
                  <span className="text-gray-800 truncate">{value || '—'}</span>
                </div>
              ))}
            </div>
          </div>
        </div>
        <div className="flex shrink-0 justify-end border-t border-[rgba(199,210,254,0.55)] bg-white/70 px-6 py-4">
          <button onClick={onClose} className="dd-button-soft">关闭</button>
        </div>
      </div>
    </div>
  );
}

function countImages(imagesStr: string): number {
  if (!imagesStr || !imagesStr.trim()) return 0;
  return imagesStr.split(';').filter(s => s.trim()).length;
}
