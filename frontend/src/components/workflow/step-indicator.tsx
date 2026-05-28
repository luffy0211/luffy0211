"use client";

import { CheckCircle, type LucideIcon } from "lucide-react";
import { cn } from "@/lib/utils";

export interface StepDef {
  label: string;
  sublabel: string;
  icon: LucideIcon;
}

interface StepIndicatorProps {
  steps: StepDef[];
  currentStep: number;
  completedSteps: Set<number>;
  onStepClick: (step: number) => void;
}

export function StepIndicator({
  steps,
  currentStep,
  completedSteps,
  onStepClick,
}: StepIndicatorProps) {
  return (
    <div className="flex items-center gap-0">
      {steps.map((s, i) => {
        const n = i + 1;
        const completed = completedSteps.has(n);
        const active = n === currentStep;
        const reachable = completed || n === currentStep || n === currentStep + 1;

        return (
          <div key={n} className="flex items-center gap-0 flex-1">
            <button
              onClick={() => reachable && onStepClick(n)}
              disabled={!reachable}
              className={cn(
                "flex items-center gap-2 px-4 py-2.5 rounded-xl text-sm font-semibold transition-all flex-1 justify-center",
                active &&
                  "bg-gradient-to-r from-brand-500 to-brand-600 text-white shadow-lg shadow-brand-500/25",
                completed && !active && "bg-brand-50 text-brand-700 hover:bg-brand-100",
                !completed && !active && "bg-secondary text-muted-foreground",
                !reachable && "opacity-60 cursor-not-allowed",
              )}
            >
              {completed ? (
                <CheckCircle className="w-4 h-4 text-brand-600" />
              ) : (
                <s.icon className="w-4 h-4" />
              )}
              <span className="hidden sm:inline">{s.label}</span>
            </button>
            {i < steps.length - 1 && (
              <div
                className={cn(
                  "w-6 h-0.5 shrink-0",
                  completed ? "bg-brand-300" : "bg-border",
                )}
              />
            )}
          </div>
        );
      })}
    </div>
  );
}
