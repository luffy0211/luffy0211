"use client";

import { useState, useEffect, useCallback } from "react";
import { Sparkles, Eye, Send, BarChart3 } from "lucide-react";
import { StepIndicator, type StepDef } from "@/components/workflow/step-indicator";
import { StepSelection } from "@/components/workflow/step-selection";
import { StepReview } from "@/components/workflow/step-review";
import { StepUpload } from "@/components/workflow/step-upload";
import { StepMonitor } from "@/components/workflow/step-monitor";

const STEPS: StepDef[] = [
  { label: "选品", sublabel: "3e3e 采集", icon: Sparkles },
  { label: "审核", sublabel: "商品筛选", icon: Eye },
  { label: "上架", sublabel: "分发配置", icon: Send },
  { label: "监控", sublabel: "效果追踪", icon: BarChart3 },
];

export default function WorkflowPage() {
  const [currentStep, setCurrentStep] = useState(1);
  const [completedSteps, setCompletedSteps] = useState<Set<number>>(new Set());
  const [activeTaskId, setActiveTaskId] = useState<number | null>(null);
  const [selectedIds, setSelectedIds] = useState<Set<number>>(new Set());

  // Restore from sessionStorage on mount
  useEffect(() => {
    const savedStep = sessionStorage.getItem("workflow_step");
    const savedTaskId = sessionStorage.getItem("workflow_task_id");
    const savedIds = sessionStorage.getItem("workflow_selected_ids");
    if (savedStep) setCurrentStep(Number(savedStep));
    if (savedTaskId) setActiveTaskId(Number(savedTaskId));
    if (savedIds) setSelectedIds(new Set(JSON.parse(savedIds)));
  }, []);

  // Persist to sessionStorage
  useEffect(() => {
    sessionStorage.setItem("workflow_step", String(currentStep));
  }, [currentStep]);
  useEffect(() => {
    if (activeTaskId)
      sessionStorage.setItem("workflow_task_id", String(activeTaskId));
  }, [activeTaskId]);
  useEffect(() => {
    sessionStorage.setItem(
      "workflow_selected_ids",
      JSON.stringify([...selectedIds]),
    );
  }, [selectedIds]);

  const markComplete = useCallback(
    (step: number) =>
      setCompletedSteps((prev) => new Set([...prev, step])),
    [],
  );

  function handleTaskSelected(taskId: number) {
    setActiveTaskId(taskId);
    markComplete(1);
    setCurrentStep(2);
  }

  function handleReviewNext(ids: number[]) {
    setSelectedIds(new Set(ids));
    markComplete(2);
    setCurrentStep(3);
  }

  function handleUploadSuccess() {
    markComplete(3);
    setCurrentStep(4);
  }

  function handleStepClick(step: number) {
    if (completedSteps.has(step) || step <= currentStep + 1) {
      setCurrentStep(step);
    }
  }

  return (
    <div className="space-y-5">
      <StepIndicator
        steps={STEPS}
        currentStep={currentStep}
        completedSteps={completedSteps}
        onStepClick={handleStepClick}
      />

      {currentStep === 1 && (
        <StepSelection onTaskSelected={handleTaskSelected} />
      )}
      {currentStep === 2 && activeTaskId && (
        <StepReview
          taskId={activeTaskId}
          selectedIds={selectedIds}
          onSelectionChange={setSelectedIds}
          onNext={handleReviewNext}
        />
      )}
      {currentStep === 3 && (
        <StepUpload
          productIds={[...selectedIds]}
          onSuccess={handleUploadSuccess}
        />
      )}
      {currentStep === 4 && <StepMonitor />}
    </div>
  );
}
