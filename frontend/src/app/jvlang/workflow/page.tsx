"use client";

import { useState } from "react";
import { Sparkles, Eye, Send, BarChart3, ChevronRight } from "lucide-react";
import StepSelection from "@/components/jvlang/workflow/StepSelection";
import StepReview from "@/components/jvlang/workflow/StepReview";
import StepUpload from "@/components/jvlang/workflow/StepUpload";
import StepMonitor from "@/components/jvlang/workflow/StepMonitor";

const STEPS = [
  { key: "selection", label: "选品", icon: Sparkles, desc: "3e3e 自动采集" },
  { key: "review", label: "审核", icon: Eye, desc: "人工筛选商品" },
  { key: "upload", label: "上架", icon: Send, desc: "一键上架抖店" },
  { key: "monitor", label: "监控", icon: BarChart3, desc: "销量与判定" },
];

export default function WorkflowPage() {
  const [step, setStep] = useState(0);

  return (
    <div className="h-full overflow-y-auto">
      <div className="max-w-5xl mx-auto px-5 py-6 space-y-6">
        {/* Header */}
        <div className="flex items-center gap-3">
          <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-[#4158d0] to-[#c850c0] flex items-center justify-center">
            <Sparkles className="w-4 h-4 text-white" />
          </div>
          <div>
            <h1 className="text-lg font-bold text-neutral-800">运营流水线</h1>
            <p className="text-xs text-neutral-500">选品 → 审核 → 上架 → 监控，一站式完成</p>
          </div>
        </div>

        {/* Step indicator */}
        <div className="flex items-center gap-0">
          {STEPS.map((s, i) => (
            <div key={s.key} className="flex items-center gap-0 flex-1">
              <button
                onClick={() => setStep(i)}
                className={`flex items-center gap-2 px-4 py-2.5 rounded-xl text-sm font-semibold transition-all flex-1 justify-center ${
                  i === step
                    ? "bg-gradient-to-r from-[#4158d0] to-[#c850c0] text-white shadow-lg shadow-[rgba(65,88,208,0.25)]"
                    : i < step
                    ? "bg-[rgba(65,88,208,0.08)] text-[#4158d0] hover:bg-[rgba(65,88,208,0.14)]"
                    : "bg-neutral-100 text-neutral-400"
                }`}
              >
                <s.icon className="w-4 h-4" />
                <span className="hidden sm:inline">{s.label}</span>
              </button>
              {i < STEPS.length - 1 && (
                <ChevronRight className={`w-4 h-4 shrink-0 ${i < step ? "text-[#4158d0]" : "text-neutral-300"}`} />
              )}
            </div>
          ))}
        </div>

        {/* Step content */}
        {step === 0 && <StepSelection onDone={() => setStep(1)} />}
        {step === 1 && <StepReview onDone={() => setStep(2)} />}
        {step === 2 && <StepUpload onDone={() => setStep(3)} />}
        {step === 3 && <StepMonitor />}
      </div>
    </div>
  );
}
