"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { jvlangFetchPicks, jvlangRefetchPick, type Pick } from "@/lib/jvlang-api";
import { Sparkles, RefreshCw, Send } from "lucide-react";
import { toast } from "sonner";

const TABS = [
  { value: "all", label: "全部" },
  { value: "picked", label: "数据完整" },
  { value: "details_pending", label: "待补数据" },
  { value: "listing_triggered", label: "已铺货" },
];

export default function PoolPage() {
  const router = useRouter();
  const [tab, setTab] = useState("all");
  const [items, setItems] = useState<Pick[]>([]);
  const [loading, setLoading] = useState(true);

  const reload = async () => {
    setLoading(true);
    try {
      const params = tab === "all" ? {} : { status: tab };
      const r = await jvlangFetchPicks(params);
      setItems(r.data.items);
    } catch {
      toast.error("加载失败，请刷新重试");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { reload(); }, [tab]);

  const refetch = async (pickId: number) => {
    await jvlangRefetchPick(pickId);
    toast.success("已发起补抓，30 秒后刷新");
    setTimeout(reload, 30000);
  };

  return (
    <div className="h-full overflow-y-auto">
      <div className="max-w-7xl mx-auto px-5 py-6">
        <h1 className="text-xl font-bold mb-4">待铺货池</h1>
        <div className="flex gap-2 mb-4 border-b border-neutral-200">
          {TABS.map(t => (
            <button key={t.value} onClick={() => setTab(t.value)}
              className={`px-3 py-2 text-sm font-medium border-b-2 -mb-px transition ${tab === t.value ? "border-[#4158d0] text-[#4158d0]" : "border-transparent text-neutral-500 hover:text-neutral-700"}`}>{t.label}</button>
          ))}
        </div>
        {loading ? (
          <div className="py-16 text-center text-neutral-400">加载中...</div>
        ) : items.length === 0 ? (
          <div className="py-16 text-center text-neutral-400">这里还没有商品。去 <a className="text-[#4158d0]" href="/jvlang/selection">AI 选品</a> 挑几个吧。</div>
        ) : (
          <div className="space-y-2">
            {items.map(p => (
              <div key={p.pick_id} className="bg-white border border-[rgba(199,210,254,0.5)] rounded-xl p-3 flex items-center gap-4">
                <img src={p.snapshot_main_image} alt="" className="w-16 h-16 rounded-lg object-cover" />
                <div className="flex-1">
                  <h3 className="text-sm font-bold line-clamp-1">{p.snapshot_title}</h3>
                  <div className="mt-1 flex items-center gap-3 text-xs text-neutral-500">
                    <span className="inline-flex items-center gap-1"><Sparkles className="w-3 h-3 text-[#4158d0]" />{p.snapshot_total_score?.toFixed(0)} 分</span>
                    <span>¥{p.snapshot_sale_price?.toFixed(2)}</span>
                    {p.needs_detail_fetch && <span className="text-amber-600">数据待补</span>}
                  </div>
                </div>
                <div className="flex gap-1">
                  {p.needs_detail_fetch && (
                    <button onClick={() => refetch(p.pick_id)} className="px-2 py-1.5 rounded-lg text-xs border hover:bg-neutral-50 inline-flex items-center gap-1"><RefreshCw className="w-3 h-3" /> 补抓</button>
                  )}
                  <button onClick={() => router.push("/jvlang?tab=upload")} className="px-2 py-1.5 rounded-lg text-xs bg-[#4158d0] text-white hover:bg-[#3548b8] inline-flex items-center gap-1"><Send className="w-3 h-3" /> 铺货</button>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
