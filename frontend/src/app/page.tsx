import Link from "next/link";
import {
  ArrowRight,
  Blocks,
  Image as ImageIcon,
  Sparkles,
  Upload,
  MessageSquareText,
  Layers,
  Wand2,
  Package,
  Settings2,
  ListTodo,
  BarChart3,
} from "lucide-react";

const ECOM_STEPS = [
  { icon: Upload,             label: "上传商品图",   desc: "SKU 图视觉识别，自动反推商品描述" },
  { icon: MessageSquareText,  label: "Agent 对话",   desc: "补齐需求，一键生成 3 套差异化方案" },
  { icon: Layers,             label: "规划楼层结构", desc: "按任务类型自动拆分图片楼层" },
  { icon: Wand2,              label: "批量生成出图", desc: "异步生成，支持重生、精修与版本管理" },
];

const ECOM_FEATURES = [
  "支持主图、详情页、高还原复刻三种任务类型",
  "Agent 对话收集需求，生成 3 套差异化方案",
  "楼层结构一键规划，批量异步生成全套图片",
  "重生 · 精修 · 多版本对比，灵活选用最优结果",
];

const LUFFY_STEPS = [
  { icon: Package,    label: "商品库管理",   desc: "统一录入商品信息，批量维护 SKU" },
  { icon: Settings2,  label: "配置平台账号", desc: "多平台账号一站式关联与鉴权" },
  { icon: ListTodo,   label: "创建分发任务", desc: "批量排期，自动调度上架流程" },
  { icon: BarChart3,  label: "实时监控进度", desc: "仪表盘追踪各平台发布状态" },
];

const LUFFY_FEATURES = [
  "商品库与多平台账号统一配置管理",
  "任务调度，批量分发上架至各电商平台",
  "仪表盘实时追踪各平台发布进度与状态",
  "本地代理一键下载安装，无需复杂环境配置",
];

function StepList({
  steps,
  light = false,
}: {
  steps: { icon: React.ElementType; label: string; desc: string }[];
  light?: boolean;
}) {
  return (
    <div className="space-y-3 w-full max-w-[230px]">
      {steps.map((step, i) => {
        const Icon = step.icon;
        return (
          <div
            key={i}
            className="flex items-start gap-3 rounded-xl px-4 py-3 ring-1"
            style={{
              background: "rgba(255,255,255,0.14)",
              backdropFilter: "blur(8px)",
              boxShadow: "inset 0 1px 0 rgba(255,255,255,0.18), 0 0 0 1px rgba(255,255,255,0.22)",
            }}
          >
            <div
              className="w-7 h-7 rounded-full flex items-center justify-center text-xs font-black shrink-0 mt-0.5"
              style={{ background: "rgba(255,255,255,0.22)", color: "#fff" }}
            >
              {i + 1}
            </div>
            <div>
              <div className="text-white text-xs font-bold leading-tight">{step.label}</div>
              <div className="text-white/60 text-[11px] mt-0.5 leading-snug">{step.desc}</div>
            </div>
          </div>
        );
      })}
    </div>
  );
}

function FeatureList({ features }: { features: string[] }) {
  return (
    <ul className="space-y-2.5">
      {features.map((f) => (
        <li key={f} className="flex items-center gap-2.5 text-sm text-neutral-600">
          <span
            className="w-1.5 h-1.5 rounded-full shrink-0"
            style={{ background: "linear-gradient(135deg, #4158d0, #c850c0)" }}
          />
          {f}
        </li>
      ))}
    </ul>
  );
}

export default function HomePage() {
  return (
    <div className="h-full overflow-y-auto">
      <div className="max-w-5xl mx-auto px-6 py-12 flex flex-col gap-10">

        {/* ── Hero ───────────────────────────────────── */}
        <div className="text-center space-y-5 animate-fade-in-up">
          <div className="inline-flex items-center gap-1.5 text-xs font-semibold
              text-[#756aff] bg-[rgba(117,106,255,0.08)]
              border border-[rgba(117,106,255,0.2)] px-3.5 py-1.5 rounded-full">
            <Sparkles className="w-3 h-3" />
            巨浪童装 AI 工作台
          </div>
          <h1 className="text-[2.6rem] font-black leading-[1.2] tracking-tight">
            <span className="dd-gradient-text">让每一张图，都值得被看见</span>
          </h1>
        </div>

        {/* ── Section 1：图片优化工作台 ───────────────── */}
        <section className="dd-panel overflow-hidden grid grid-cols-[1.1fr_1fr] min-h-[400px]">

          {/* 左：文字内容 */}
          <div className="p-10 flex flex-col justify-center gap-6">
            <div>
              <span className="inline-block text-[11px] font-bold px-2.5 py-0.5 rounded-md mb-3
                bg-[rgba(65,88,208,0.07)] text-[#4158d0] border border-[rgba(65,88,208,0.14)]">
                AI 视觉生产
              </span>
              <h2 className="text-2xl font-black text-neutral-900 leading-tight">
                图片优化工作台
              </h2>
              <p className="text-sm text-neutral-500 mt-2.5 leading-relaxed max-w-xs">
                从商品图到成品电商图，全链路 AI 加速。上传即开始，对话即出图。
              </p>
            </div>

            <FeatureList features={ECOM_FEATURES} />

            <Link
              href="/ecom"
              className="dd-button self-start flex items-center gap-2 text-sm"
            >
              进入工作台
              <ArrowRight className="w-4 h-4" />
            </Link>
          </div>

          {/* 右：渐变工作流 */}
          <div
            className="relative flex items-center justify-center p-8"
            style={{ background: "linear-gradient(135deg, #4158d0, #756aff 48%, #c850c0)" }}
          >
            <StepList steps={ECOM_STEPS} />
            <ImageIcon className="absolute right-5 bottom-5 w-20 h-20 text-white/10 pointer-events-none" />
          </div>
        </section>

        {/* ── 第二句引入语 ────────────────────────────── */}
        <h2 className="text-[2.6rem] font-black leading-[1.2] tracking-tight text-center">
          <span className="dd-gradient-text">让每一个商品，都抵达对的平台</span>
        </h2>

        {/* ── Section 2：商品分发中枢（左右互换） ─────── */}
        <section className="dd-panel overflow-hidden grid grid-cols-[1.1fr_1fr] min-h-[400px]">

          {/* 左：文字内容 */}
          <div className="p-10 flex flex-col justify-center gap-6">
            <div>
              <span className="inline-block text-[11px] font-bold px-2.5 py-0.5 rounded-md mb-3
                bg-[rgba(200,80,192,0.07)] text-[#c850c0] border border-[rgba(200,80,192,0.14)]">
                商品运营分发
              </span>
              <h2 className="text-2xl font-black text-neutral-900 leading-tight">
                商品分发中枢
              </h2>
              <p className="text-sm text-neutral-500 mt-2.5 leading-relaxed max-w-xs">
                多平台批量上架与任务调度。统一管理商品、账号和分发流程，一个界面搞定所有平台。
              </p>
            </div>

            <FeatureList features={LUFFY_FEATURES} />

            <Link
              href="/luffy"
              className="dd-button self-start flex items-center gap-2 text-sm"
              style={{
                background: "linear-gradient(135deg, #c850c0, #756aff 48%, #4158d0)",
              }}
            >
              进入系统
              <ArrowRight className="w-4 h-4" />
            </Link>
          </div>

          {/* 右：渐变工作流 */}
          <div
            className="relative flex items-center justify-center p-8"
            style={{ background: "linear-gradient(135deg, #c850c0, #756aff 48%, #4158d0)" }}
          >
            <StepList steps={LUFFY_STEPS} />
            {/* 水印图标 */}
            <Blocks className="absolute right-5 bottom-5 w-20 h-20 text-white/10 pointer-events-none" />
          </div>
        </section>

      </div>
    </div>
  );
}
