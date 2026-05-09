"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { Sparkles, TrendingUp, Compass, Coins, Calendar, Sprout } from "lucide-react";
import { toast } from "sonner";
import { jvlangCreateSelectionTask, type SelectionStrategy } from "@/lib/jvlang-api";

const PLATFORMS = [
  { code: "3e3e", label: "3e3e" }, { code: "1688", label: "1688" },
  { code: "tmall", label: "天猫" }, { code: "taobao", label: "淘宝" },
  { code: "pdd", label: "拼多多" }, { code: "douyin", label: "抖店" },
  { code: "xhs", label: "小红书" }, { code: "chanmama", label: "蝉妈妈榜" },
];

const STRATEGIES: { value: SelectionStrategy; label: string; desc: string; icon: any }[] = [
  { value: "trend", label: "趋势动能", desc: "抓正在快速上升的爆品", icon: TrendingUp },
  { value: "blue_ocean", label: "蓝海发现", desc: "竞争未饱和的潜力品", icon: Compass },
  { value: "profit", label: "高利润优先", desc: "利润空间大，能抗降价", icon: Coins },
  { value: "season", label: "季节卡位", desc: "当前季节窗口的爆款", icon: Calendar },
  { value: "new_arrival", label: "新品发现", desc: "14 天内上架且有潜力的款", icon: Sprout },
];

export default function NewSelectionPage() {
  const router = useRouter();
  const [platforms, setPlatforms] = useState<string[]>([]);
  const [gender, setGender] = useState<"male" | "female" | "unisex">("unisex");
  const [ageSegment, setAgeSegment] = useState<"xiao" | "da">("xiao");
  const [strategy, setStrategy] = useState<SelectionStrategy>("blue_ocean");
  const [submitting, setSubmitting] = useState(false);

  const submit = async () => {
    if (platforms.length === 0) { toast.error("至少选 1 个平台"); return; }
    setSubmitting(true);
    try {
      const { data } = await jvlangCreateSelectionTask({ platforms, gender, age_segment: ageSegment, strategy });
      router.push(`/jvlang/selection/${data.task_id}`);
    } catch (e: any) {
      toast.error(e.message || "创建失败");
      setSubmitting(false);
    }
  };

  return (
    <div className="h-full overflow-y-auto">
      <div className="max-w-3xl mx-auto px-5 py-8 space-y-8">
        <h1 className="flex items-center gap-2 text-2xl font-bold"><Sparkles className="w-6 h-6 text-[#4158d0]" />新建选品任务</h1>
        {/* Platforms */}
        <section>
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-sm font-bold">数据源平台</h2>
            <div className="flex gap-2 text-xs">
              <button onClick={() => setPlatforms(PLATFORMS.map(p => p.code))} className="text-[#4158d0] hover:underline">全选</button>
              <button onClick={() => setPlatforms([])} className="text-neutral-400 hover:underline">清空</button>
            </div>
          </div>
          <div className="flex flex-wrap gap-2">
            {PLATFORMS.map(p => {
              const on = platforms.includes(p.code);
              return <button key={p.code} onClick={() => setPlatforms(prev => prev.includes(p.code) ? prev.filter(c => c !== p.code) : [...prev, p.code])}
                className={`px-3 py-1.5 rounded-xl text-sm font-medium transition ${on ? "bg-[#4158d0] text-white shadow" : "bg-white border border-[rgba(199,210,254,0.5)] text-neutral-600 hover:bg-[rgba(65,88,208,0.06)]"}`}>{p.label}</button>;
            })}
          </div>
        </section>
        {/* Gender */}
        <section>
          <h2 className="text-sm font-bold mb-3">性别</h2>
          <div className="flex gap-2">
            {[{ v: "male", l: "男童" }, { v: "female", l: "女童" }, { v: "unisex", l: "通用" }].map(opt => (
              <button key={opt.v} onClick={() => setGender(opt.v as any)}
                className={`flex-1 py-3 rounded-xl text-sm font-bold border transition ${gender === opt.v ? "bg-[#4158d0] text-white border-transparent" : "bg-white border-[rgba(199,210,254,0.5)] text-neutral-600 hover:bg-[rgba(65,88,208,0.06)]"}`}>{opt.l}</button>
            ))}
          </div>
        </section>
        {/* Age */}
        <section>
          <h2 className="text-sm font-bold mb-3">年龄段</h2>
          <div className="flex gap-2">
            {[{ v: "xiao", l: "小童", sub: "0-7 岁" }, { v: "da", l: "大童", sub: "8-14 岁" }].map(opt => (
              <button key={opt.v} onClick={() => setAgeSegment(opt.v as any)}
                className={`flex-1 py-4 rounded-xl border transition ${ageSegment === opt.v ? "bg-[#4158d0] text-white border-transparent" : "bg-white border-[rgba(199,210,254,0.5)] text-neutral-600 hover:bg-[rgba(65,88,208,0.06)]"}`}>
                <div className="text-base font-bold">{opt.l}</div><div className="text-xs opacity-80">{opt.sub}</div></button>
            ))}
          </div>
        </section>
        {/* Strategy */}
        <section>
          <h2 className="text-sm font-bold mb-3">选品策略</h2>
          <div className="grid grid-cols-2 md:grid-cols-3 gap-3">
            {STRATEGIES.map(s => { const on = strategy === s.value; const Icon = s.icon;
              return <button key={s.value} onClick={() => setStrategy(s.value)}
                className={`text-left p-4 rounded-xl border transition ${on ? "bg-[#4158d0] text-white border-transparent shadow-md" : "bg-white border-[rgba(199,210,254,0.5)] text-neutral-700 hover:bg-[rgba(65,88,208,0.06)]"}`}>
                <Icon className="w-5 h-5 mb-2" /><div className="font-bold mb-1">{s.label}</div><div className={`text-xs ${on ? "text-white/80" : "text-neutral-500"}`}>{s.desc}</div></button>;
            })}
          </div>
        </section>
        {/* Submit */}
        <div className="pt-4">
          <button onClick={submit} disabled={submitting || platforms.length === 0}
            className="w-full py-3 rounded-xl bg-[#4158d0] text-white font-bold text-base disabled:opacity-50 disabled:cursor-not-allowed hover:bg-[#3548b8] transition">
            {submitting ? "正在创建任务..." : "开始 AI 选品（约 2-3 分钟）"}
          </button>
          <p className="mt-2 text-xs text-neutral-500 text-center">系统会从你选的平台抓 ~200 个候选，AI 评分后筛 top 20 给你</p>
        </div>
      </div>
    </div>
  );
}
